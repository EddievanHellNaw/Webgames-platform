"""Transactional commands for Rise & Roll. Views never advance turns themselves."""
import random

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from sessions.models import GameSession

from .models import Answer, Event, Player, Space, Team, Turn, Vote


class GameError(ValueError):
    pass


def snapshot(activity):
    board = activity.board
    spaces = list(board.spaces.values("position", "kind", "effect"))
    challenges = list(activity.challenges.values(
        "key", "kind", "prompt", "support", "example", "reviewer_guidance"
    ))
    if not 2 <= board.size <= 200 or not challenges:
        raise GameError("The activity needs a valid board and at least one challenge.")
    for space in spaces:
        position, kind, effect = space["position"], space["kind"], space["effect"]
        valid = (
            0 <= position <= board.size and kind in Space.Kind.values
            and (kind != Space.Kind.FINISH or position == board.size)
            and (position not in (0, board.size) or kind in (Space.Kind.NORMAL, Space.Kind.FINISH))
            and (kind not in (Space.Kind.SHORTCUT, Space.Kind.TRAP) or 0 <= effect <= board.size)
            and (kind != Space.Kind.ADVANCE or effect > 0)
            and (kind != Space.Kind.SETBACK or effect < 0)
        )
        if not valid:
            raise GameError(f"Invalid effect at board space {position}.")
    return {
        "title": activity.title, "level": activity.get_level_display(), "size": board.size,
        "spaces": {str(space["position"]): space for space in spaces},
        "challenges": challenges, "student_instructions": activity.student_instructions,
    }


def lock_lobby(session_id):
    # A first-statement write acquires SQLite's writer lock before any read;
    # row-locking backends serialize lobby changes on this session row.
    return GameSession.objects.filter(pk=session_id, status=GameSession.Status.LOBBY).update(
        current_step=F("current_step")
    )


@transaction.atomic
def end_sessions(sessions, *, include_lobby=False):
    """Close matching Rise & Roll sessions and keep an audit event per team."""
    statuses = [GameSession.Status.ACTIVE]
    if include_lobby:
        statuses.append(GameSession.Status.LOBBY)
    ended_at = timezone.now()
    count = sessions.filter(status__in=statuses).update(
        status=GameSession.Status.ENDED, ended_at=ended_at
    )
    if count:
        teams = Team.objects.filter(run__session__in=sessions, run__session__ended_at=ended_at)
        teams.update(revision=F("revision") + 1)
        Event.objects.bulk_create(
            Event(team_id=pk, kind="teacher", message="Teacher ended the session.")
            for pk in teams.values_list("pk", flat=True)
        )
    return count


def distribute(run, size):
    participants = list(run.session.participants.values_list("pk", flat=True))
    if len(participants) < 2:
        raise GameError("At least two students must join first.")
    if size not in (3, 4, 5):
        raise GameError("Choose a target team size from 3 to 5.")
    count = min((len(participants) + size - 1) // size, len(participants) // 2)
    random.shuffle(participants)
    run.teams.all().delete()
    teams = [run.teams.create(number=number) for number in range(1, count + 1)]
    Player.objects.bulk_create(
        Player(team=teams[index % count], participant_id=pk, order=index)
        for index, pk in enumerate(participants)
    )


def move(run, participant_id, team_id):
    participant = run.session.participants.filter(pk=participant_id).first()
    team = run.teams.filter(pk=team_id).first()
    if not participant or not team:
        raise GameError("Choose a student and a team from this session.")
    Player.objects.update_or_create(
        participant=participant, defaults={"team": team, "order": participant.pk}
    )


def shuffled_spaces(config):
    size = config["size"]
    fixed, effects = {}, []
    for key, space in config["spaces"].items():
        if space["position"] in (0, size):
            fixed[key] = space
        elif space["kind"] != Space.Kind.NORMAL:
            effects.append(space)
    for position, space in zip(random.sample(range(1, size), len(effects)), effects, strict=True):
        kind = space["kind"]
        effect = space["effect"]
        if kind == Space.Kind.SHORTCUT:
            effect = random.randint(position + 1, size)
        elif kind == Space.Kind.TRAP:
            effect = random.randint(0, position - 1)
        fixed[str(position)] = {"position": position, "kind": kind, "effect": effect}
    return fixed


def start(run):
    session = run.session
    teams = list(run.teams.prefetch_related("players"))
    if not teams or any(len(team.players.all()) < 2 for team in teams):
        raise GameError("Every team needs at least two students.")
    if sum(len(team.players.all()) for team in teams) != session.participants.count():
        raise GameError("Assign every student to a team before starting.")
    used_layouts = [run.configuration["spaces"]]
    for team in teams:
        # Small/custom boards may run out of distinct arrangements.
        for _ in range(20):
            team.spaces = shuffled_spaces(run.configuration)
            if team.spaces not in used_layouts:
                break
        used_layouts.append(team.spaces)
        team.save(update_fields=["spaces"])
        new_turn(team, team.players.all()[0], 1)
    session.status = GameSession.Status.ACTIVE
    session.started_at = timezone.now()
    session.current_step = "rise_and_roll"
    session.save(update_fields=["status", "started_at", "current_step"])


def new_turn(team, player, number):
    return Turn.objects.create(team=team, player=player, number=number, start=player.position)


def log(turn, kind, message):
    Event.objects.create(team=turn.team, turn=turn, kind=kind, message=message)


def roll(turn, config):
    turn.dice = random.randint(1, 6)
    turn.destination = min(config["size"], turn.start + turn.dice)
    used = {
        entry["key"] for entry in turn.player.turns.exclude(challenge=None)
        .values_list("challenge", flat=True)
    }
    bank = config["challenges"]
    turn.challenge = random.choice([item for item in bank if item["key"] not in used] or bank)
    turn.phase = Turn.Phase.ANSWER
    turn.rolled_at = timezone.now()
    turn.save(update_fields=["dice", "destination", "challenge", "phase", "rolled_at"])
    log(turn, "roll", f"{turn.player} rolled {turn.dice}: space {turn.destination} pending.")


def submit(turn, text):
    text = text.strip()
    if not 1 <= len(text) <= 2000:
        raise GameError("Enter an answer between 1 and 2,000 characters.")
    Answer.objects.create(turn=turn, text=text)
    turn.phase = Turn.Phase.REVIEW
    turn.save(update_fields=["phase"])
    log(turn, "answer", f"{turn.player} submitted an answer.")


def effect_for(config, destination):
    space = config["spaces"].get(str(destination), {})
    kind, effect = space.get("kind"), space.get("effect", 0)
    if kind in (Space.Kind.ADVANCE, Space.Kind.SETBACK):
        destination += effect
    elif kind in (Space.Kind.SHORTCUT, Space.Kind.TRAP):
        destination = effect
    return max(0, min(config["size"], destination)), kind


def complete(turn, outcome, position):
    turn.phase = Turn.Phase.COMPLETED
    turn.outcome = outcome
    turn.final_position = position
    turn.completed_at = timezone.now()
    turn.save(update_fields=["phase", "outcome", "final_position", "completed_at"])
    log(turn, outcome, f"{turn.player}: {turn.get_outcome_display().lower()} at space {position}.")


def advance(turn):
    players = list(turn.team.players.select_related("participant"))
    index = next(i for i, player in enumerate(players) if player.pk == turn.player_id)
    number = turn.number + 1
    for player in players[index + 1:] + players[:index + 1]:
        following = new_turn(turn.team, player, number)
        if not player.skip_next:
            return
        player.skip_next = False
        player.save(update_fields=["skip_next"])
        complete(following, Turn.Outcome.SKIPPED, player.position)
        number += 1
    # All players consumed their pending penalties during the rotation.
    new_turn(turn.team, players[(index + 1) % len(players)], number)


def resolve(turn, outcome, config):
    turn.phase = Turn.Phase.RESOLVING
    turn.save(update_fields=["phase"])
    player = turn.player
    if outcome == Turn.Outcome.APPROVED:
        player.position, kind = effect_for(config, turn.destination)
        player.skip_next = kind == Space.Kind.SKIP_TURN
        player.save(update_fields=["position", "skip_next"])
        if kind and kind not in (Space.Kind.NORMAL, Space.Kind.FINISH):
            log(turn, "effect", f"{Space.Kind(kind).label}: {turn.destination} → {player.position}.")
    complete(turn, outcome, player.position)
    if player.position == config["size"]:
        turn.team.winner = player
        turn.team.save(update_fields=["winner"])
        log(turn, "victory", f"{player} won {turn.team}.")
    else:
        advance(turn)


def vote(turn, reviewer, approved, config):
    _, created = Vote.objects.get_or_create(turn=turn, reviewer=reviewer, defaults={"approved": approved})
    if not created:
        raise GameError("You already voted on this turn.")
    log(turn, "vote", f"{reviewer} voted.")
    eligible = turn.team.players.count() - 1
    if turn.votes.count() == eligible:
        outcome = Turn.Outcome.APPROVED if turn.votes.filter(approved=True).count() * 2 > eligible else Turn.Outcome.REJECTED
        resolve(turn, outcome, config)


@transaction.atomic
def play(team_id, turn_id, command, *, participant_id=None, teacher_id=None, text=""):
    # The team update is the first SQL statement in this transaction. It gives
    # SQLite a writer reservation and locks only this team on row-locking DBs.
    if not Team.objects.filter(pk=team_id, winner=None).update(revision=F("revision") + 1):
        raise GameError("This team has finished.")
    team = Team.objects.select_related("run__session").get(pk=team_id)
    session = team.run.session
    if session.status != GameSession.Status.ACTIVE:
        raise GameError("This session is not active.")
    turn = team.turns.select_related("player__participant").first()
    if turn is None or turn.pk != turn_id or turn.phase == Turn.Phase.COMPLETED:
        raise GameError("That turn has already changed.")
    config = team.configuration
    if teacher_id is not None and teacher_id == session.teacher_id:
        intervene(turn, command, config)
        return

    actor = team.players.select_related("participant").filter(participant_id=participant_id).first()
    if actor is None:
        raise GameError("You are not on this team.")
    is_active = actor.pk == turn.player_id
    if command == "roll" and is_active and turn.phase == Turn.Phase.ROLL:
        roll(turn, config)
    elif command == "answer" and is_active and turn.phase == Turn.Phase.ANSWER:
        submit(turn, text)
    elif command in ("approve", "reject") and not is_active and turn.phase == Turn.Phase.REVIEW:
        vote(turn, actor, command == "approve", config)
    else:
        raise GameError("That action is not available to you on this turn.")


def intervene(turn, command, config):
    if command == "skip":
        outcome = Turn.Outcome.SKIPPED
    elif command in ("approve", "reject") and turn.phase == Turn.Phase.REVIEW:
        outcome = Turn.Outcome.APPROVED if command == "approve" else Turn.Outcome.REJECTED
    else:
        raise GameError("There is no pending answer to override.")
    log(turn, "teacher", f"Teacher intervention: {outcome}.")
    resolve(turn, outcome, config)
