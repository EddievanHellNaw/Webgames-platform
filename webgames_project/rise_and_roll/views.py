from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from games.models import GameTemplate
from sessions.models import GameSession

from . import services
from .models import Activity, Player, Run, Space, Team, Turn


def select_activity(request, game_template):
    activities = Activity.objects.filter(is_active=True).select_related("board")
    available = set(activities.values_list("level", flat=True))
    selected_level = request.GET.get("level", "")
    level = next((value for value in available if str(value) == selected_level), None)
    selected = request.POST.get("activity") if request.method == "POST" else request.GET.get("activity")
    activity = get_object_or_404(activities, slug=selected) if selected else None
    if activity:
        level = activity.level
    if request.method == "POST":
        if activity is None:
            return HttpResponseBadRequest("Choose an activity.")
        try:
            with transaction.atomic():
                configuration = services.snapshot(activity)
                session = GameSession.objects.create(
                    teacher=request.user, game_template=game_template,
                    title=f"{activity.title} — Rise & Roll",
                )
                Run.objects.create(session=session, activity=activity, configuration=configuration)
        except services.GameError as error:
            messages.error(request, str(error))
        else:
            return redirect("sessions:teacher_lobby", join_code=session.join_code)
    return render(request, "rise_and_roll/select.html", {
        "levels": [(value, label) for value, label in Activity._meta.get_field("level").choices if value in available],
        "level": level, "activities": activities.filter(level=level), "activity": activity,
    })


def owned_run(request, join_code):
    return get_object_or_404(
        Run.objects.select_related("session", "activity"), session__join_code=join_code,
        session__teacher=request.user, session__game_template__code=GameTemplate.GameCode.RISE_AND_ROLL,
    )


def posted_int(request, field):
    try:
        value = int(request.POST.get(field, ""))
        if 0 < value <= 2**63 - 1:
            return value
    except ValueError:
        pass
    raise services.GameError("Invalid selection.")


@login_required
@require_http_methods(["GET", "POST"])
def teams(request, join_code):
    run = owned_run(request, join_code)
    session = run.session
    if request.method == "POST":
        try:
            with transaction.atomic():
                if not services.lock_lobby(session.pk):
                    raise services.GameError("Team membership is locked.")
                action = request.POST.get("action")
                if action == "distribute":
                    services.distribute(run, posted_int(request, "size"))
                elif action == "move":
                    services.move(run, posted_int(request, "participant"), posted_int(request, "team"))
                elif action == "start":
                    services.start(run)
                    return redirect("rise_and_roll:monitor", join_code=join_code)
                else:
                    return HttpResponseBadRequest("Unknown team action.")
        except services.GameError as error:
            messages.error(request, str(error))
        return redirect("rise_and_roll:teams", join_code=join_code)
    if session.status != GameSession.Status.LOBBY:
        return redirect("rise_and_roll:monitor", join_code=join_code)
    return render(request, "rise_and_roll/teams.html", {
        "run": run, "session": session,
        "teams": run.teams.prefetch_related("players__participant"),
        "participants": session.participants.select_related("player__team").order_by("joined_at", "pk"),
    })


def tile(position):
    row, column = divmod(position, 5)
    return row, (4 - column if row % 2 else column) + 1


def board(config, players, turn):
    size = config["size"]
    top, _ = tile(size)
    spaces = []
    for position in range(size + 1):
        row, column = tile(position)
        space = config["spaces"].get(str(position), {})
        kind = space.get("kind", Space.Kind.NORMAL)
        label = "Start" if position == 0 else "Finish" if position == size else Space.Kind(kind).label
        effect = space.get("effect", 0)
        description = ""
        if kind in (Space.Kind.ADVANCE, Space.Kind.SETBACK):
            description = f"{effect:+d} spaces"
        elif kind in (Space.Kind.SHORTCUT, Space.Kind.TRAP):
            description = f"move to space {effect}"
        elif kind == Space.Kind.SKIP_TURN:
            description = "miss your next personal turn"
        spaces.append({
            "position": position, "row": top - row + 1, "column": column,
            "label": label, "effect_description": description,
        })
    for index, player in enumerate(players):
        player.token = index + 1
        player.marker = index % 5
        player.provisional = (
            turn is not None and turn.player_id == player.pk
            and turn.phase in (Turn.Phase.ANSWER, Turn.Phase.REVIEW)
        )
        position = turn.destination if player.provisional else player.position
        player.cell = spaces[position]
    return spaces


def student_context(session, player):
    team = player.team
    turn = team.turns.select_related("player__participant", "answer").first()
    completed = team.turns.filter(phase=Turn.Phase.COMPLETED).select_related("player__participant")
    last = completed.exclude(outcome=Turn.Outcome.SKIPPED).first()
    skip = completed.filter(outcome=Turn.Outcome.SKIPPED).first()
    players = list(team.players.select_related("participant"))
    is_active = turn and turn.player_id == player.pk
    is_open = session.status == GameSession.Status.ACTIVE and not team.winner_id
    reviewing = is_open and turn and turn.phase == Turn.Phase.REVIEW
    config = team.run.configuration
    return {
        "session": session, "team": team, "activity": config["title"],
        "instructions": config["student_instructions"], "players": players, "turn": turn,
        "last": last, "skip": skip, "mine": is_active, "open": is_open, "spaces": board(config, players, turn),
        "reviewing": reviewing, "eligible": len(players) - 1,
        "voted": reviewing and turn.votes.filter(reviewer=player).exists(),
        "votes": turn.votes.count() if reviewing else 0,
    }


@never_cache
@require_http_methods(["GET", "POST"])
def student(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code, rise_run__isnull=False)
    participant_id = request.session.get("participant_id")
    if not session.participants.filter(pk=participant_id).exists():
        return redirect("sessions:join_session", join_code=join_code)
    if session.status == GameSession.Status.LOBBY:
        return redirect("sessions:student_waiting_room", join_code=join_code)
    player = get_object_or_404(
        Player.objects.select_related("team__run", "team__winner__participant"),
        participant_id=participant_id, team__run__session=session,
    )
    if request.method == "POST":
        try:
            services.play(
                player.team_id, posted_int(request, "turn"), request.POST.get("action"),
                participant_id=participant_id, text=request.POST.get("answer", ""),
            )
        except services.GameError as error:
            messages.error(request, str(error))
        return redirect("rise_and_roll:student", join_code=join_code)
    fragment = request.headers.get("HX-Request") == "true"
    template = "live.html" if fragment else "student.html"
    context = student_context(session, player)
    return render(request, f"rise_and_roll/{template}", {**context, "fragment": fragment})


def team_summary(team, detail):
    turn = team.turns.select_related("player__participant", "answer").first()
    players = list(team.players.select_related("participant"))
    return {
        "team": team, "turn": turn, "players": players, "eligible": len(players) - 1,
        "votes": turn.votes.count() if turn else 0, "events": team.events.all()[:8],
        "spaces": board(team.run.configuration, players, turn) if detail else None,
        "history": team.turns.select_related("player__participant", "answer").prefetch_related(
            "votes__reviewer__participant"
        ) if detail else None,
    }


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def monitor(request, join_code, team_id=None):
    run = owned_run(request, join_code)
    session = run.session
    if session.status == GameSession.Status.LOBBY:
        return redirect("rise_and_roll:teams", join_code=join_code)
    selected = get_object_or_404(run.teams, pk=team_id) if team_id else None
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            if action == "end":
                services.end_sessions(GameSession.objects.filter(pk=session.pk))
            else:
                team = get_object_or_404(run.teams, pk=posted_int(request, "team"))
                services.play(team.pk, posted_int(request, "turn"), action, teacher_id=request.user.pk)
        except services.GameError as error:
            messages.error(request, str(error))
        return redirect(request.path)
    queryset = run.teams.select_related("winner__participant", "run")
    if selected:
        queryset = queryset.filter(pk=selected.pk)
    summaries = [team_summary(team, bool(selected)) for team in queryset]
    fragment = request.headers.get("HX-Request") == "true"
    template = "monitor_live.html" if fragment else "monitor.html"
    return render(request, f"rise_and_roll/{template}", {
        "session": session, "selected": selected, "summaries": summaries, "run": run, "fragment": fragment,
    })
