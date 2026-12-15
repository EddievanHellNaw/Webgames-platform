from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from games.models import GameTemplate
from sessions.models import GameSession

from . import services
from .dominion import dominion_map
from .models import BoardTemplate, HeistCrewMember, HeistTurn, MatchTreasure, VocabularyActivity, WordHeistRun
from .rules import CREW_SIZES, GameError, coordinate

Phase = services.Phase


class SetupForm(forms.Form):
    level = forms.ChoiceField()
    activity = forms.ModelChoiceField(queryset=VocabularyActivity.objects.none())
    board = forms.ModelChoiceField(queryset=BoardTemplate.objects.filter(is_active=True))

    def __init__(self, data=None, *, level):
        super().__init__(data)
        activities = VocabularyActivity.objects.filter(is_active=True)
        levels = activities.order_by("level").values_list("level", flat=True).distinct()
        self.fields["level"].choices = [("", "Choose a level"), *((item, item) for item in levels)]
        self.fields["activity"].queryset = activities.filter(level=level)


@login_required
@require_http_methods(["GET", "POST"])
def select_activity(request, game_template=None):
    if game_template is None:
        game_template = get_object_or_404(GameTemplate, code=GameTemplate.GameCode.WORD_HEIST, is_active=True)
    query = request.POST if request.method == "POST" else request.GET
    form = SetupForm(query or None, level=query.get("level"))
    activity = board = None
    if request.method == "GET":
        form = SetupForm(level=query.get("level"))
        form.initial = {key: query.get(key, "") for key in ("level", "activity", "board")}
        activity = form.fields["activity"].queryset.filter(pk=safe_choice(query.get("activity"))).first()
        board = form.fields["board"].queryset.filter(pk=safe_choice(query.get("board"))).first()
    if request.method == "POST" and form.is_valid():
        activity, board = form.cleaned_data["activity"], form.cleaned_data["board"]
        try:
            with transaction.atomic():
                config = services.snapshot(activity, board)
                session = GameSession.objects.create(
                    teacher=request.user, game_template=game_template, title=f"{activity.title} — Word Heist",
                )
                WordHeistRun.objects.create(session=session, configuration=config)
        except GameError as error:
            messages.error(request, str(error))
        else:
            return redirect("sessions:teacher_lobby", join_code=session.join_code)
    return render(request, "word_heist/select.html", {
        "form": form, "activity": activity, "board": board, "level": query.get("level"),
        "dice_sides": services.DICE_SIDES, "win": services.TREASURES_TO_WIN,
    })


def safe_choice(raw):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if 0 < value <= 2**63 - 1 else None


def owned_run(request, join_code):
    return get_object_or_404(
        WordHeistRun.objects.select_related("session"),
        session__join_code=join_code, session__teacher=request.user,
    )


def posted_int(request, name):
    value = safe_choice(request.POST.get(name))
    if value is not None:
        return value
    raise GameError("Invalid selection.")


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def teams(request, join_code):
    run = owned_run(request, join_code)
    session = run.session
    if session.status != GameSession.Status.LOBBY:
        return redirect("word_heist:monitor", join_code=join_code)
    if request.method == "POST":
        try:
            configure_teams(run, request)
        except GameError as error:
            messages.error(request, str(error))
        else:
            if request.POST.get("action") == "start":
                return redirect("word_heist:monitor", join_code=join_code)
        return redirect("word_heist:teams", join_code=join_code)
    matches = list(run.matches.prefetch_related("crews__members__participant"))
    return render(request, "word_heist/teams.html", {
        "session": session, "run": run, "matches": matches, "sizes": CREW_SIZES,
        "participants": session.participants.select_related("heist_member").order_by("joined_at", "pk"),
    })


@transaction.atomic
def configure_teams(run, request):
    if not services.lock_lobby(run.session_id):
        raise GameError("Crew membership is locked.")
    match request.POST.get("action"):
        case "distribute":
            services.distribute(run, posted_int(request, "size"))
        case "move":
            services.move(run, posted_int(request, "participant"), posted_int(request, "crew"))
        case "start":
            services.start(run)
        case _:
            raise GameError("Unknown crew action.")


def cell_rows(config, crews, treasures, legal):
    tokens = {}
    for crew in crews:
        tokens.setdefault(tuple(crew.position), []).append(crew)
    rows = []
    for row in range(config["height"]):
        cells = []
        for column in range(config["width"]):
            point = row, column
            cells.append({
                "coordinate": coordinate(point), "value": f"{row},{column}", "tokens": tokens.get(point, []),
                "treasure": point in treasures, "legal": point in legal,
            })
        rows.append(cells)
    return rows


def public_challenge(challenge):
    if challenge:
        return {key: challenge[key] for key in ("prompt", "instructions", "format", "category", "image", "image_alt", "options")}
    return None


def feedback(turn):
    if turn is None or turn.correct is None:
        return None
    path = []
    if turn.correct:
        row, column = turn.start
        end_row, end_column = turn.destination
        path = [
            coordinate((row + (end_row - row) * step // turn.distance,
                        column + (end_column - column) * step // turn.distance))
            for step in range(turn.distance + 1)
        ]
    return {
        "number": turn.number, "student": turn.member.participant.display_name, "correct": turn.correct,
        "destination": coordinate(turn.destination), "captured": bool(turn.captured_id),
        "accepted": ", ".join(turn.challenge["answers"]), "explanation": turn.challenge["explanation"],
        "crew_id": turn.crew_id, "path": path,
    }


def match_context(match, member=None):
    config = match.run.configuration
    turn = match.turns.select_related("crew", "member__participant").first()
    crews = list(match.crews.all())
    unclaimed = set()
    scores = dict.fromkeys((crew.pk for crew in crews), 0)
    for treasure in match.treasures.all():
        if treasure.owner_id:
            scores[treasure.owner_id] += 1
        else:
            unclaimed.add((treasure.row, treasure.column))
    for crew in crews:
        crew.score = scores[crew.pk]
        crew.location = coordinate(crew.position)
    playing = match.run.session.status == GameSession.Status.ACTIVE and not match.completed_at
    mine = bool(playing and turn and member and turn.member_id == member.pk)
    legal = services.legal_destinations(turn, config) if mine and turn.phase == Phase.DESTINATION else {}
    moves = {}
    for point, (direction, distance) in legal.items():
        moves.setdefault(direction, []).append((f"{point[0]},{point[1]}", distance, coordinate(point)))
    latest = turn if turn and turn.correct is not None else match.turns.filter(
        phase=Phase.COMPLETED, answered_at__isnull=False,
    ).select_related("member__participant").first()
    teammate_turn = bool(turn and member and member.crew_id == turn.crew_id)
    challenge_visible = turn and (member is None or teammate_turn)
    return {
        "match": match, "turn": turn, "crews": crews, "mine": mine, "playing": playing,
        "challenge": public_challenge(turn.challenge) if challenge_visible else None,
        "teammate_turn": teammate_turn,
        "destination": coordinate(turn.destination) if turn and turn.destination else "",
        "feedback": feedback(latest), "rows": cell_rows(config, crews, unclaimed, legal),
        "moves": moves, "remaining": [coordinate(point) for point in sorted(unclaimed)],
        "width": config["width"], "activity": config["activity"], "board": config["board"],
        "student_instructions": config["student_instructions"], "background": config["background"],
        "theme": config["theme"], "vertical": config["banks"]["vertical"][0]["category"],
        "horizontal": config["banks"]["horizontal"][0]["category"],
    }


@never_cache
@require_http_methods(["GET", "POST"])
def student(request, join_code):
    session = get_object_or_404(GameSession, join_code=join_code, word_heist_run__isnull=False)
    participant_id = request.session.get("participant_id")
    if not session.participants.filter(pk=participant_id).exists():
        return redirect("sessions:join_session", join_code=join_code)
    if session.status == GameSession.Status.LOBBY:
        return redirect("sessions:student_waiting_room", join_code=join_code)
    member = HeistCrewMember.objects.select_related("crew__match__run__session", "crew__match__winner").filter(
        participant_id=participant_id, crew__match__run__session=session,
    ).first()
    if member is None:
        return render(request, "word_heist/closed.html")
    match = member.crew.match
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            value = request.POST.get("destination" if action == "select" else "answer", "")
            services.play(match.pk, posted_int(request, "turn"), action, participant_id=participant_id, value=value)
        except GameError as error:
            messages.error(request, str(error))
        return redirect("word_heist:student", join_code=join_code)
    context = match_context(match, member)
    context.update({"session": session, "member": member, "celebrations": celebrations([match])})
    template = "live" if request.headers.get("HX-Request") == "true" else "student"
    return render(request, f"word_heist/{template}.html", context)


def celebrations(matches):
    by_match = {match.pk: match for match in matches}
    captures = HeistTurn.objects.filter(match_id__in=by_match, captured__isnull=False).select_related("crew")
    for turn in captures.order_by("completed_at", "pk"):
        match = by_match[turn.match_id]
        yield {"key": f"crown-{turn.pk}", "title": f"{turn.crew} captured a crown",
               "tone": "gold", "match": match.number, "time": turn.completed_at}
        if match.winner_id == turn.crew_id and match.completed_at == turn.completed_at:
            yield {"key": f"winner-{match.pk}", "title": f"{turn.crew} win!",
                   "tone": f"side-{turn.crew.side}", "match": match.number, "time": turn.completed_at}


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def monitor(request, join_code, match_id=None):
    run = owned_run(request, join_code)
    session = run.session
    if session.status == GameSession.Status.LOBBY:
        return redirect("word_heist:teams", join_code=join_code)
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            if action == "end":
                services.end(session.pk)
            else:
                match = get_object_or_404(run.matches, pk=posted_int(request, "match"))
                services.play(match.pk, posted_int(request, "turn"), action, teacher_id=request.user.pk)
        except GameError as error:
            messages.error(request, str(error))
        return redirect(request.path)
    matches = run.matches.select_related("run__session", "winner").prefetch_related("crews__members__participant")
    if match_id is not None:
        matches = [get_object_or_404(matches, pk=match_id)]
    summaries = []
    for match in matches:
        summary = match_context(match)
        if match_id is not None:
            summary["history"] = match.turns.select_related("member__participant", "crew", "captured")
            for turn in summary["history"]:
                turn.from_square = coordinate(turn.start)
                turn.to_square = coordinate(turn.destination) if turn.destination else ""
                turn.final_square = coordinate(turn.final) if turn.final else ""
            summary["events"] = match.events.select_related("turn")[:20]
        summaries.append(summary)
    dominion = None
    if match_id is None:
        captures = MatchTreasure.objects.filter(match__run=run, owner__isnull=False).values_list(
            "row", "column", "owner__side",
        )
        dominion = dominion_map(run.configuration, len(summaries), captures)
    template = "monitor_live" if request.headers.get("HX-Request") == "true" else "monitor"
    return render(request, f"word_heist/{template}.html", {
        "session": session, "summaries": summaries, "run": run,
        "detail": match_id is not None, "monitor_url": request.path, "dominion": dominion,
        "celebrations": celebrations([summary["match"] for summary in summaries]),
    })
