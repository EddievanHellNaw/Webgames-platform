from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from games.models import GameTemplate
from sessions.models import GameSession
from sessions.reporting import report_csv, write_report_row

from . import services
from .models import Activity, Player, Run, Space, Team, Turn


def select_activity(request, game_template, *, lobby=None):
    teacher = lobby.teacher if lobby else request.user
    activities = Activity.objects.filter(
        Q(created_by__isnull=True) | Q(created_by=teacher) | Q(is_shared=True), is_active=True,
    ).select_related("board")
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
                activity = get_object_or_404(activities.select_for_update(), pk=activity.pk)
                configuration = services.snapshot(activity)
                title = f"{activity.title} — Rise & Roll"
                if lobby is None:
                    session = GameSession.objects.create(
                        teacher=request.user, game_template=game_template, title=title,
                    )
                else:
                    if not services.lock_lobby(lobby.pk) or Run.objects.filter(session=lobby).exists():
                        return redirect("sessions:teacher_lobby", join_code=lobby.join_code)
                    session = lobby
                    session.title = title
                    session.save(update_fields=["title"])
                Run.objects.create(session=session, activity=activity, configuration=configuration)
        except services.GameError as error:
            messages.error(request, str(error))
        else:
            return redirect("sessions:teacher_lobby", join_code=session.join_code)
    return render(request, "rise_and_roll/select.html", {
        "levels": [(value, label) for value, label in Activity._meta.get_field("level").choices if value in available],
        "level": level, "activities": activities.filter(level=level), "activity": activity, "lobby": lobby,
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


PATH_DIRECTIONS = {(0, 1): "right", (1, 0): "down", (0, -1): "left", (-1, 0): "up"}


def spiral_positions(width):
    """Follow the edge inward, leaving a blank strip between loops."""
    steps = tuple(PATH_DIRECTIONS)
    trail = [(1, 1)]
    visited = set(trail)
    heading = 0
    while True:
        row, column = trail[-1]
        for direction in (heading, (heading + 1) % len(steps)):
            dr, dc = steps[direction]
            next_row, next_column = row + dr, column + dc
            candidate = (next_row, next_column)
            if not (1 <= next_row <= width and 1 <= next_column <= width) or candidate in visited:
                continue
            if any(
                (next_row + r, next_column + c) in visited
                and (next_row + r, next_column + c) != trail[-1]
                for r, c in steps
            ):
                continue
            trail.append(candidate)
            visited.add(candidate)
            heading = direction
            break
        else:
            return trail


def board(config, players, turn, *, preview_tokens=True):
    size = config["size"]
    width = 2
    trail = spiral_positions(width)
    while len(trail) <= size:
        width += 1
        trail = spiral_positions(width)
    spaces = []
    for position in range(size + 1):
        row, column = trail[position]
        direction = ""
        if position < size:
            next_row, next_column = trail[position + 1]
            direction = PATH_DIRECTIONS[next_row - row, next_column - column]
        space = config["spaces"].get(str(position), {})
        kind = space.get("kind", Space.Kind.NORMAL)
        special = kind not in (Space.Kind.NORMAL, Space.Kind.FINISH)
        label = "Start" if position == 0 else "Finish" if position == size else "Special" if special else ""
        spaces.append({
            "position": position, "row": row, "column": column,
            "label": label, "direction": direction,
        })
    for index, player in enumerate(players):
        player.token = index + 1
        player.marker = index % 5
        player.provisional = (
            turn is not None and turn.player_id == player.pk
            and turn.phase in (Turn.Phase.ANSWER, Turn.Phase.REVIEW)
        )
        player.pending_position = turn.destination if player.provisional else None
        position = turn.destination if player.provisional and preview_tokens else player.position
        player.cell = spaces[position]
    return spaces


def special_notice(config, turn):
    if not turn or turn.outcome != Turn.Outcome.APPROVED:
        return None
    _, kind = services.effect_for(config, turn.destination)
    if kind == Space.Kind.SKIP_TURN:
        return {"tone": "skip", "title": f"{turn.player} skips their next turn!"}
    if kind not in (Space.Kind.ADVANCE, Space.Kind.SHORTCUT, Space.Kind.SETBACK, Space.Kind.TRAP):
        return None
    change = turn.final_position - turn.destination
    count = abs(change)
    spaces = "space" if count == 1 else "spaces"
    if kind in (Space.Kind.ADVANCE, Space.Kind.SHORTCUT):
        return {"tone": "advance", "title": f"{turn.player} advances {count} {spaces}!"}
    return {"tone": "setback", "title": f"{turn.player} moves back {count} {spaces}!"}


def student_context(session, player):
    team = player.team
    turn = team.turns.select_related("player__participant", "answer").first()
    completed = team.turns.filter(phase=Turn.Phase.COMPLETED).select_related("player__participant")
    last = completed.exclude(outcome=Turn.Outcome.SKIPPED).first()
    skip = completed.filter(outcome=Turn.Outcome.SKIPPED).first()
    players = list(team.players.select_related("participant"))
    is_active = turn and turn.player_id == player.pk
    is_open = session.status == GameSession.Status.ACTIVE and not team.winner_id
    awaiting_answer = is_open and turn and turn.phase == Turn.Phase.ANSWER
    reviewing = is_open and turn and turn.phase == Turn.Phase.REVIEW
    votes = list(turn.votes.values_list("reviewer_id", "approved")) if reviewing else []
    config = team.configuration
    return {
        "session": session, "team": team, "activity": config["title"],
        "players": players, "turn": turn,
        "last": last, "skip": skip, "mine": is_active, "open": is_open,
        "special": special_notice(config, last),
        "spaces": board(config, players, turn if is_open else None, preview_tokens=False),
        "awaiting_roll": is_open and turn and turn.phase == Turn.Phase.ROLL,
        "awaiting_answer": awaiting_answer, "reviewing": reviewing, "eligible": len(players) - 1,
        "voted": any(reviewer == player.pk for reviewer, _ in votes),
        "votes": len(votes), "approvals": sum(approved for _, approved in votes),
        "rejections": sum(not approved for _, approved in votes),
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
    turns = team.turns.select_related("player__participant", "answer")
    turn = turns.first()
    players = list(team.players.select_related("participant"))
    lead_position = max((player.position for player in players), default=0)
    return {
        "team": team, "turn": turn, "players": players, "eligible": len(players) - 1,
        "leaders": [player for player in players if player.position == lead_position],
        "lead_position": lead_position,
        "latest_answer": turn if turn and hasattr(turn, "answer") else turns.filter(answer__isnull=False).first(),
        "votes": turn.votes.count() if turn else 0, "events": team.events.all()[:8],
        "spaces": board(team.configuration, players, turn) if detail else None,
        "history": team.turns.select_related("player__participant", "answer").prefetch_related(
            "votes__reviewer__participant"
        ) if detail else None,
    }


TURN_COLUMNS = (
    "Turn", "Phase", "Start space", "Die roll", "Landed space", "Final space",
    "Challenge", "Written response", "Approvals", "Rejections", "Outcome",
    "Special effect", "Submitted at", "Completed at",
)


def turn_export_row(turn, config):
    answer = getattr(turn, "answer", None)
    effect = ""
    if turn.outcome == Turn.Outcome.APPROVED:
        _, kind = services.effect_for(config, turn.destination)
        if kind and kind not in (Space.Kind.NORMAL, Space.Kind.FINISH):
            effect = Space.Kind(kind).label
    return (
        turn.number, turn.get_phase_display(), turn.start, turn.dice, turn.destination, turn.final_position,
        (turn.challenge or {}).get("prompt", ""), answer.text if answer else "", turn.approvals, turn.rejections,
        turn.get_outcome_display(), effect, answer.submitted_at if answer else None, turn.completed_at,
    )


@never_cache
@login_required
@require_http_methods(["GET"])
def export_reports(request, join_code):
    run = owned_run(request, join_code)
    response, writer = report_csv("rise_and_roll", join_code, (
        "Student", "Team", "Activity", "Current space", "Team winner", *TURN_COLUMNS,
    ))
    turns = Turn.objects.filter(team__run=run).select_related("answer").annotate(
        approvals=Count("votes", filter=Q(votes__approved=True)),
        rejections=Count("votes", filter=Q(votes__approved=False)),
    ).order_by("number")
    teams = run.teams.select_related("run", "winner__participant").prefetch_related(
        "players__participant", Prefetch("players__turns", queryset=turns),
    )
    activity = run.configuration["title"]
    empty_turn = ("",) * len(TURN_COLUMNS)
    assigned = set()
    for team in teams:
        config = team.configuration
        for player in team.players.all():
            assigned.add(player.participant_id)
            student = (player, team, activity, player.position, team.winner)
            for turn in list(player.turns.all()) or [None]:
                details = empty_turn if turn is None else turn_export_row(turn, config)
                write_report_row(writer, (*student, *details))
    for participant in run.session.participants.exclude(pk__in=assigned).order_by("joined_at", "pk"):
        write_report_row(writer, (participant.display_name, "Not assigned", activity, "", "", *empty_turn))
    return response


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
