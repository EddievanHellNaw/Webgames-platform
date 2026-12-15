"""Shared session lifecycle, teacher history, and temporary guest recovery."""

import base64
import uuid
from io import BytesIO

import qrcode

from django.core import signing
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.core.paginator import Paginator
from django.http import JsonResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache

from choose_adventure.models import AdventureTeam, AdventureTeamMembership
from games.models import GameTemplate
from roleplay.models import RolePlayRun, RolePlaySituation
from roleplay.services import RoleAssignmentError, assign_roles_to_run
from rise_and_roll import services as rise_services, views as rise_views
from word_heist import services as heist_services, views as heist_views
from treasure_hunt.models import Exhibition, TreasureHuntRun

from .models import GameSession, Participant
from .analytics import session_analytics

RECOVERY_SALT = "student-guest-recovery-v1"
RECOVERY_MAX_AGE_SECONDS = 15 * 60


@login_required
def teacher_session_history(request):
    active_count = GameSession.objects.filter(
        teacher=request.user, status=GameSession.Status.ACTIVE,
    ).count()
    sessions_queryset = (
        GameSession.objects.filter(teacher=request.user)
        .select_related("game_template")
        .annotate(student_count=Count("participants"))
        .order_by("-created_at", "-pk")
    )
    sessions = Paginator(sessions_queryset, 20).get_page(request.GET.get("page"))
    return render(request, "sessions/teacher_session_history.html", {
        "sessions": sessions, "active_count": active_count,
    })


@login_required
@require_POST
def teacher_end_all_sessions(request):
    """Close only this teacher's active runs, preserving lobby and historical data."""
    owned = GameSession.objects.filter(teacher=request.user)
    rise = owned.filter(game_template__code=GameTemplate.GameCode.RISE_AND_ROLL)
    ended_count = rise_services.end_sessions(rise)
    heists = owned.filter(game_template__code=GameTemplate.GameCode.WORD_HEIST, status=GameSession.Status.ACTIVE)
    ended_count += sum(heist_services.end(pk) for pk in list(heists.values_list("pk", flat=True)))
    ended_count += owned.filter(status=GameSession.Status.ACTIVE).exclude(
        game_template__code__in=(GameTemplate.GameCode.RISE_AND_ROLL, GameTemplate.GameCode.WORD_HEIST),
    ).update(status=GameSession.Status.ENDED, ended_at=timezone.now())
    messages.success(request, f"Ended {ended_count} active session{'s' if ended_count != 1 else ''}. Reports and student work remain available.")
    return redirect("sessions:teacher_session_history")


@login_required
def teacher_session_report(request, join_code):
    session = get_object_or_404(
        GameSession.objects.select_related("game_template"),
        join_code=join_code, teacher=request.user,
    )
    return render(request, "sessions/teacher_session_report.html", {
        "session": session, "analytics": session_analytics(session),
    })


@login_required
@require_POST
def teacher_end_session(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code, teacher=request.user)
    if session.game_template.code == GameTemplate.GameCode.WORD_HEIST:
        heist_services.end(session.pk)
        return redirect("word_heist:monitor", join_code=join_code)
    if session.game_template.code == GameTemplate.GameCode.RISE_AND_ROLL:
        rise_services.end_sessions(GameSession.objects.filter(pk=session.pk), include_lobby=True)
        return redirect("rise_and_roll:monitor", join_code=join_code)
    if session.status != GameSession.Status.ENDED:
        session.status = GameSession.Status.ENDED
        session.ended_at = timezone.now()
        session.save(update_fields=["status", "ended_at"])
        messages.success(request, "Session ended. Its report and student work remain available here.")
    return redirect("sessions:teacher_session_report", join_code=join_code)


@login_required
def teacher_recovery(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code, teacher=request.user)
    return render(
        request,
        "sessions/teacher_recovery.html",
        {"session": session, "participants": session.participants.order_by("joined_at", "pk")},
    )


@login_required
@require_POST
@never_cache
def teacher_recovery_code(request, join_code, participant_id):
    session = get_object_or_404(GameSession, join_code=join_code, teacher=request.user)
    participant = get_object_or_404(Participant, pk=participant_id, session=session)
    if session.status == GameSession.Status.ENDED:
        return redirect("sessions:teacher_lobby", join_code=join_code)
    # Issuing a new code invalidates any older code for this participant.
    participant.recovery_nonce = uuid.uuid4()
    participant.save(update_fields=["recovery_nonce"])
    code = signing.dumps(
        {"session": session.pk, "participant": participant.pk, "nonce": str(participant.recovery_nonce)},
        salt=RECOVERY_SALT,
    )
    return render(
        request,
        "sessions/teacher_recovery_code.html",
        {"session": session, "participant": participant, "recovery_code": code},
    )



@login_required
def create_session(request, game_id):
    game_template = get_object_or_404(
        GameTemplate,
        id=game_id,
        is_active=True,
    )

    # -----------------------------------------------
    # ROLE PLAY
    # Teacher must choose a situation before the
    # GameSession is created.
    # -----------------------------------------------
    if game_template.code == GameTemplate.GameCode.RISE_AND_ROLL:
        return rise_views.select_activity(request, game_template)
    if game_template.code == GameTemplate.GameCode.WORD_HEIST:
        return heist_views.select_activity(request, game_template)

    if game_template.code == GameTemplate.GameCode.ROLE_PLAY:

        situations = (
            RolePlaySituation.objects
            .filter(is_active=True)
            .prefetch_related("roles")
            .order_by("title")
        )

        if request.method == "POST":
            situation_id = request.POST.get("situation_id")

            situation = get_object_or_404(
                RolePlaySituation,
                id=situation_id,
                is_active=True,
            )

            with transaction.atomic():
                session = GameSession.objects.create(
                    teacher=request.user,
                    game_template=game_template,
                    title=f"{situation.title} - Role Play",
                    current_step="waiting",
                )

                RolePlayRun.objects.create(
                    game_session=session,
                    situation=situation,
                )

            return redirect(
                "sessions:teacher_lobby",
                join_code=session.join_code,
            )

        return render(
            request,
            "roleplay/select_situation.html",
            {
                "game_template": game_template,
                "situations": situations,
            },
        )

    # -----------------------------------------------
    # TREASURE HUNT: teacher chooses an exhibition.
    # -----------------------------------------------
    if game_template.code == GameTemplate.GameCode.TREASURE_HUNT:
        exhibitions = (
            Exhibition.objects.filter(is_active=True)
            .prefetch_related("exhibits", "questions")
        )
        if request.method == "POST":
            exhibition = get_object_or_404(
                Exhibition, pk=request.POST.get("exhibition_id"), is_active=True
            )
            if not exhibition.exhibits.filter(is_active=True).exists() or not exhibition.questions.exists():
                messages.error(request, "That exhibition needs exhibits and report questions.")
                return redirect("sessions:create_session", game_id=game_template.pk)
            with transaction.atomic():
                session = GameSession.objects.create(
                    teacher=request.user,
                    game_template=game_template,
                    title=f"{exhibition.title} - Treasure Hunt",
                    current_step="waiting",
                )
                TreasureHuntRun.objects.create(game_session=session, exhibition=exhibition)
            return redirect("sessions:teacher_lobby", join_code=session.join_code)
        return render(
            request,
            "treasure_hunt/select_exhibition.html",
            {"game_template": game_template, "exhibitions": exhibitions},
        )

    # -----------------------------------------------
    # OTHER GAMES
    # Keep the existing behavior.
    # -----------------------------------------------

    session = GameSession.objects.create(
        teacher=request.user,
        game_template=game_template,
        title=f"{game_template.title} Session",
    )

    return redirect(
        "sessions:teacher_lobby",
        join_code=session.join_code,
    )

@login_required
def teacher_lobby(request, join_code):
    session = get_object_or_404(
        GameSession,
        join_code=join_code,
        teacher=request.user,
    )

    # ============================================================
    # Active-game redirects
    # ============================================================
    if session.game_template.code == GameTemplate.GameCode.WORD_HEIST and session.status != GameSession.Status.LOBBY:
        return redirect("word_heist:monitor", join_code=join_code)
    if session.game_template.code == GameTemplate.GameCode.RISE_AND_ROLL:
        if session.status == GameSession.Status.LOBBY and not hasattr(session, "rise_run"):
            return rise_views.select_activity(request, session.game_template, lobby=session)
        if session.status != GameSession.Status.LOBBY:
            return redirect("rise_and_roll:monitor", join_code=join_code)

    if (
        session.game_template.code
        == GameTemplate.GameCode.ROLE_PLAY
        and session.status
        == GameSession.Status.ACTIVE
    ):
        return redirect(
            "roleplay:teacher_monitor",
            join_code=session.join_code,
        )

    if (
            session.game_template.code
            == GameTemplate.GameCode.CHOOSE_ADVENTURE
            and session.status
            == GameSession.Status.ACTIVE
        ):
            if session.current_step == "character_selection":
                return redirect(
                    "choose_adventure:teacher_team_setup",
                    join_code=session.join_code,
                )

            if session.current_step == "story_station":
                return redirect(
                    "choose_adventure:teacher_adventure_monitor",
                    join_code=session.join_code,
                )


    if (
        session.game_template.code == GameTemplate.GameCode.TREASURE_HUNT
        and session.status == GameSession.Status.ACTIVE
    ):
        return redirect("treasure_hunt:teacher_monitor", join_code=session.join_code)

    # ============================================================
    # Shared join information
    # ============================================================

    join_url = request.build_absolute_uri(
        reverse(
            "sessions:join_session",
            args=[session.join_code],
        )
    )

    qr_image = generate_qr_code(join_url)


    # ============================================================
    # Game-specific lobby data
    # ============================================================

    roleplay_run = None
    adventure_run = None
    treasure_run = None


    # ------------------------------------------------------------
    # Role Play
    # ------------------------------------------------------------

    if (
        session.game_template.code
        == GameTemplate.GameCode.ROLE_PLAY
    ):
        roleplay_run = (
            RolePlayRun.objects
            .select_related("situation")
            .filter(game_session=session)
            .first()
        )


    # ------------------------------------------------------------
    # Choose Your Own Adventure
    # ------------------------------------------------------------

    elif (
        session.game_template.code
        == GameTemplate.GameCode.CHOOSE_ADVENTURE
    ):
        adventure_run = getattr(
            session,
            "adventure_run",
            None,
        )

    elif session.game_template.code == GameTemplate.GameCode.TREASURE_HUNT:
        treasure_run = (
            TreasureHuntRun.objects.select_related("exhibition")
            .filter(game_session=session)
            .first()
        )

    # ============================================================
    # Render shared lobby
    # ============================================================

    return render(
        request,
        "sessions/teacher_lobby.html",
        {
            "session": session,
            "join_url": join_url,
            "qr_image": qr_image,

            # Game-specific context
            "roleplay_run": roleplay_run,
            "adventure_run": adventure_run,
            "treasure_run": treasure_run,
        },
    )

@login_required
def start_session(request, join_code):
    session = get_object_or_404(
        GameSession,
        join_code=join_code,
        teacher=request.user,
    )

    if request.method != "POST":
        return redirect(
            "sessions:teacher_lobby",
            join_code=session.join_code,
        )

    if session.game_template.code == GameTemplate.GameCode.RISE_AND_ROLL:
        return redirect('rise_and_roll:teams', join_code=join_code)
    if session.game_template.code == GameTemplate.GameCode.WORD_HEIST:
        return redirect("word_heist:teams", join_code=join_code)

    # Don't start an already finished session.
    if session.status == GameSession.Status.ENDED:
        messages.error(
            request,
            "This session has already ended.",
        )

        return redirect(
            "sessions:teacher_lobby",
            join_code=session.join_code,
        )

    # ------------------------------------------------
    # FANTASY ROLES
    # ------------------------------------------------

    if session.game_template.code == GameTemplate.GameCode.FANTASY_ROLES:

        session.status = GameSession.Status.ACTIVE
        session.current_step = "party_setup"

        if not session.started_at:
            session.started_at = timezone.now()

        session.save(
            update_fields=[
                "status",
                "current_step",
                "started_at",
            ]
        )

    # ------------------------------------------------
    # ROLE PLAY
    # ------------------------------------------------

    elif session.game_template.code == GameTemplate.GameCode.ROLE_PLAY:

        try:
            run = session.roleplay_run

        except RolePlayRun.DoesNotExist:
            messages.error(
                request,
                "This Role Play session does not have a situation assigned.",
            )

            return redirect(
                "sessions:teacher_lobby",
                join_code=session.join_code,
            )

        try:
            with transaction.atomic():

                assign_roles_to_run(run)

                run.status = RolePlayRun.Status.IN_PROGRESS

                if not run.started_at:
                    run.started_at = timezone.now()

                run.save(
                    update_fields=[
                        "status",
                        "started_at",
                    ]
                )

                session.status = GameSession.Status.ACTIVE
                session.current_step = "role_card"

                if not session.started_at:
                    session.started_at = timezone.now()

                session.save(
                    update_fields=[
                        "status",
                        "current_step",
                        "started_at",
                    ]
                )

        except RoleAssignmentError as exc:
            messages.error(
                request,
                str(exc),
            )

            return redirect(
                "sessions:teacher_lobby",
                join_code=session.join_code,
            )

    # ------------------------------------------------
    # TREASURE HUNT
    # ------------------------------------------------
    elif session.game_template.code == GameTemplate.GameCode.TREASURE_HUNT:
        if not TreasureHuntRun.objects.filter(game_session=session).exists():
            messages.error(request, "Choose an exhibition before starting.")
            return redirect("sessions:teacher_lobby", join_code=session.join_code)
        session.status = GameSession.Status.ACTIVE
        session.current_step = "museum_gallery"
        if not session.started_at:
            session.started_at = timezone.now()
        session.save(update_fields=["status", "current_step", "started_at"])

    # ------------------------------------------------
    # CHOOSE YOUR OWN ADVENTURE
    # ------------------------------------------------

    elif (
        session.game_template.code
        == GameTemplate.GameCode.CHOOSE_ADVENTURE
    ):
        # CYOA does not use the generic Start Session flow.
        # Teams must be configured before character selection begins.
        return redirect(
            "choose_adventure:teacher_team_setup",
            join_code=session.join_code,
        )


    # ------------------------------------------------
    # OTHER GAMES
    # ------------------------------------------------

    else:

        session.status = GameSession.Status.ACTIVE
        session.current_step = "intro"

        if not session.started_at:
            session.started_at = timezone.now()

        session.save(
            update_fields=[
                "status",
                "current_step",
                "started_at",
            ]
        )

    return redirect(
        "sessions:teacher_lobby",
        join_code=session.join_code,
    )

@login_required
def teacher_lobby_participants(request, join_code):
    session = get_object_or_404(
        GameSession,
        join_code=join_code,
        teacher=request.user,
    )

    participants = (
        Participant.objects
        .filter(session=session)
        .order_by("joined_at")
    )

    return render(
        request,
        "sessions/partials/_lobby_participants.html",
        {
            "session": session,
            "participants": participants,
        },
    )

def join_session(request, join_code):
    """Resume, recover, or create a guest according to this game's join policy."""
    session = get_object_or_404(
        GameSession,
        join_code=join_code,
    )

    # A browser that already joined may return without creating another player.
    # Scope the saved participant ID to this session before trusting it.
    participant_id = request.session.get("participant_id")
    if participant_id and Participant.objects.filter(
        id=participant_id, session=session
    ).exists():
        if session.status == GameSession.Status.LOBBY:
            return redirect("sessions:student_waiting_room", join_code=join_code)
        if session.status == GameSession.Status.ACTIVE:
            return redirect_to_game_step(session)

    join_error = None

    if request.method == "POST" and request.POST.get("action") == "recover":
        try:
            payload = signing.loads(
                request.POST.get("recovery_code", "").strip(),
                salt=RECOVERY_SALT,
                max_age=RECOVERY_MAX_AGE_SECONDS,
            )
        except signing.BadSignature:
            join_error = "That recovery code is invalid or has expired. Ask your teacher for a new one."
        else:
            if not isinstance(payload, dict) or payload.get("session") != session.pk:
                join_error = "That recovery code does not belong to this game."
            elif session.status == GameSession.Status.ENDED:
                join_error = "This game has ended."
            else:
                with transaction.atomic():
                    participant = Participant.objects.select_for_update().filter(
                        pk=payload.get("participant"), session=session
                    ).first()
                    if participant is None or payload.get("nonce") != str(participant.recovery_nonce):
                        join_error = "That recovery code has already been used or replaced. Ask your teacher for a new one."
                    else:
                        # Rotate after use so a copied recovery code cannot be replayed.
                        participant.recovery_nonce = uuid.uuid4()
                        participant.save(update_fields=["recovery_nonce"])
                if not join_error:
                    request.session["participant_id"] = participant.pk
                    if session.status == GameSession.Status.ACTIVE:
                        return redirect_to_game_step(session)
                    return redirect("sessions:student_waiting_room", join_code=join_code)

    allow_new_join = session.status == GameSession.Status.LOBBY or (
        session.status == GameSession.Status.ACTIVE
        and session.game_template.code in {
            GameTemplate.GameCode.FANTASY_ROLES,
            GameTemplate.GameCode.TREASURE_HUNT,
            GameTemplate.GameCode.CHOOSE_ADVENTURE,
        }
    )

    if session.status == GameSession.Status.ACTIVE and not allow_new_join:
        join_error = join_error or "This game has already started. Ask your teacher for a recovery code if you joined earlier."
    elif session.status == GameSession.Status.ENDED:
        join_error = join_error or "This game has ended."

    # An Adventure player must have a team before reaching the game screen.
    if allow_new_join and session.game_template.code == GameTemplate.GameCode.CHOOSE_ADVENTURE and session.status == GameSession.Status.ACTIVE:
        if not AdventureTeam.objects.filter(adventure_run__session=session).exists():
            allow_new_join = False
            join_error = join_error or "Ask your teacher to set up teams before joining."

    # -----------------------------------------------
    # ROLE PLAY CAPACITY
    # -----------------------------------------------

    if session.game_template.code == GameTemplate.GameCode.ROLE_PLAY and session.status == GameSession.Status.LOBBY:

        try:
            run = session.roleplay_run

            role_capacity = run.situation.total_role_slots
            participant_count = session.participants.count()

            if participant_count >= role_capacity:
                allow_new_join = False
                join_error = (
                    "All available roles for this situation "
                    "have already been claimed."
                )

        except RolePlayRun.DoesNotExist:
            allow_new_join = False
            join_error = (
                "This Role Play session is not configured correctly."
            )

    if request.method == "POST" and request.POST.get("action") != "recover" and allow_new_join and not join_error:

        display_name = request.POST.get(
            "display_name",
            "",
        ).strip()

        student_id = request.POST.get(
            "student_id",
            "",
        ).strip()

        if not display_name:
            join_error = "Please enter your name."
        elif student_id and Participant.objects.filter(
            session=session, student_id=student_id
        ).exists():
            join_error = (
                "This Student ID is already in the game. Reopen it in the "
                "same browser or ask your teacher for help."
            )
        else:
            try:
                # The unique constraint also protects against concurrent joins.
                with transaction.atomic():
                    if session.game_template.code == GameTemplate.GameCode.RISE_AND_ROLL and not rise_services.lock_lobby(session.pk):
                        raise ValueError('This game has already started. Ask your teacher for help rejoining.')
                    if session.game_template.code == GameTemplate.GameCode.WORD_HEIST and not heist_services.lock_lobby(session.pk):
                        raise ValueError("This game has already started. Ask your teacher for help rejoining.")
                    participant = Participant.objects.create(
                        session=session,
                        display_name=display_name,
                        student_id=student_id,
                    )
                    if session.status == GameSession.Status.ACTIVE and session.game_template.code == GameTemplate.GameCode.CHOOSE_ADVENTURE:
                        # Late arrivals join the smallest existing team; the tie-breakers
                        # keep the choice stable when several teams have equal size.
                        team = (
                            AdventureTeam.objects.select_for_update()
                            .filter(adventure_run__session=session)
                            .annotate(member_count=Count("memberships"))
                            .order_by("member_count", "sort_order", "pk")
                            .first()
                        )
                        if team is None:
                            raise ValueError("No team is available for this game.")
                        AdventureTeamMembership.objects.create(team=team, participant=participant)
            except IntegrityError:
                join_error = "That Student ID is already in use in this game."
            except ValueError as exc:
                join_error = str(exc)
            else:
                request.session["participant_id"] = participant.id
                if session.status == GameSession.Status.ACTIVE:
                    return redirect_to_game_step(session)
                return redirect(
                    "sessions:student_waiting_room",
                    join_code=session.join_code,
                )

    return render(
        request,
        "sessions/join_session.html",
        {
            "session": session,
            "join_error": join_error,
            "join_closed": not allow_new_join,
        },
    )


def student_waiting_room(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code)
    participant_id = request.session.get("participant_id")

    if not participant_id:
        return redirect("sessions:join_session", join_code=session.join_code)

    participant = get_object_or_404(
        Participant,
        id=participant_id,
        session=session,
    )

    if session.status == GameSession.Status.ENDED:
        return redirect("sessions:join_session", join_code=join_code)

    if session.status == GameSession.Status.ACTIVE:
        return redirect_to_game_step(session)

    return render(
        request,
        "sessions/student_waiting_room.html",
        {
            "session": session,
            "participant": participant,
        },
    )


def session_status(request, join_code):
    session = get_object_or_404(
        GameSession,
        join_code=join_code,
    )

    redirect_url = None

    if session.status == GameSession.Status.ACTIVE:
        redirect_url = get_game_step_url(session)

    return JsonResponse(
        {
            "status": session.status,
            "current_step": session.current_step,
            "redirect_url": redirect_url,
        }
    )


def redirect_to_game_step(session):
    return redirect(get_game_step_url(session))


def get_game_step_url(session):
    if session.game_template.code == GameTemplate.GameCode.WORD_HEIST:
        return reverse("word_heist:student", kwargs={"join_code": session.join_code})
    if session.game_template.code == GameTemplate.GameCode.RISE_AND_ROLL:
        return reverse('rise_and_roll:student', kwargs={'join_code': session.join_code})

    # -----------------------------------------------
    # FANTASY ROLES
    # -----------------------------------------------

    if session.game_template.code == GameTemplate.GameCode.FANTASY_ROLES:

        if session.current_step == "party_setup":
            return reverse(
                "fantasy_roles:party_lobby",
                args=[session.join_code],
            )

        if session.current_step == "character_creation":
            return reverse(
                "fantasy_roles:character_create",
                args=[session.join_code],
            )

    # -----------------------------------------------
    # ROLE PLAY
    # -----------------------------------------------

    if session.game_template.code == GameTemplate.GameCode.ROLE_PLAY:

        if session.current_step == "role_card":
            return reverse(
                "roleplay:student_role",
                args=[session.join_code],
            )
    # -----------------------------------------------
    # CYOA
    # -----------------------------------------------

    if (
        session.game_template.code
        == GameTemplate.GameCode.CHOOSE_ADVENTURE
    ):
        if session.current_step == "character_selection":
            return reverse(
                "choose_adventure:student_character_selection",
                args=[session.join_code],
            )

        if session.current_step == "story_station":
            return reverse(
                "choose_adventure:student_story_station",
                args=[session.join_code],
            )

    # -----------------------------------------------
    # TREASURE HUNT
    # -----------------------------------------------
    if session.game_template.code == GameTemplate.GameCode.TREASURE_HUNT:
        if session.current_step == "museum_gallery":
            return reverse("treasure_hunt:student_gallery", args=[session.join_code])

    # -----------------------------------------------
    # FALLBACK
    # -----------------------------------------------

    return reverse(
        "sessions:placeholder_game_started",
        args=[session.join_code],
    )


def placeholder_game_started(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code)

    return render(
        request,
        "sessions/game_started_placeholder.html",
        {
            "session": session,
        },
    )


def generate_qr_code(data):
    qr = qrcode.make(data)
    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    image_png = buffer.getvalue()
    encoded = base64.b64encode(image_png).decode("utf-8")
    return f"data:image/png;base64,{encoded}"

def session_qr_code(request, join_code):
    """
    Generate a QR code that directs students
    to the session's joining page.
    """

    session = get_object_or_404(
        GameSession,
        join_code=join_code
    )

    join_url = request.build_absolute_uri(
        reverse(
            "sessions:join_session",
            args=[session.join_code]
        )
    )

    qr = qrcode.make(join_url)

    buffer = BytesIO()
    qr.save(buffer, format="PNG")

    return HttpResponse(
        buffer.getvalue(),
        content_type="image/png"
    )

