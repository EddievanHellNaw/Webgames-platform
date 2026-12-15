import random
from collections import defaultdict
from secrets import randbelow

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from sessions.models import GameSession

from .models import HeistCrewMember, HeistEvent, HeistMatch, HeistTurn, MatchTreasure
from .rules import CREWS, CREW_SIZES, GameError, destinations, normalize

DICE_SIDES = 6
TREASURES_TO_WIN = 3
MAX_CREW_SIZE = CREW_SIZES[-1][0]
Phase = HeistTurn.Phase


def challenge_snapshot(challenge):
    return {
        "id": challenge.pk, "prompt": challenge.prompt, "instructions": challenge.instructions,
        "format": challenge.get_format_display(), "category": challenge.category.name,
        "image": challenge.image.url if challenge.image else "",
        "image_alt": challenge.image_alt,
        "options": challenge.answer_options, "answers": challenge.accepted_answers,
        "explanation": challenge.explanation, "teacher_notes": challenge.teacher_notes,
    }


def challenge_banks(activity):
    challenges = activity.challenges.filter(is_active=True).select_related("category")
    by_category = defaultdict(list)
    for challenge in challenges:
        try:
            challenge.clean()
        except ValidationError as error:
            raise GameError(f"Fix challenge: {challenge.prompt}") from error
        by_category[challenge.category_id].append(challenge_snapshot(challenge))
    banks = {"vertical": by_category[activity.vertical_id], "horizontal": by_category[activity.horizontal_id]}
    if not all(banks.values()):
        raise GameError("The activity needs an active challenge for each axis.")
    return banks


def snapshot(activity, board):
    starts = [board.raven_start, board.fox_start]
    treasures = list(board.treasures.values_list("row", "column"))
    if not (2 <= board.width <= 26 and 2 <= board.height <= 26):
        raise GameError("Boards must be between 2 and 26 cells per side.")
    if any(not valid_position(position, board) for position in [*starts, *treasures]):
        raise GameError("All starting positions and treasures must be on the board.")
    if len(treasures) != TREASURES_TO_WIN * 2 - 1:
        raise GameError("Use five treasures so a match always has a winner.")
    return {
        "activity": activity.title, "level": activity.level, "student_instructions": activity.student_instructions,
        "board": board.name, "width": board.width, "height": board.height, "starts": starts,
        "treasures": treasures, "theme": board.theme, "background": board.background.url if board.background else "",
        "dice_sides": DICE_SIDES, "win": TREASURES_TO_WIN, "banks": challenge_banks(activity),
    }


def valid_position(position, board):
    return (
        isinstance(position, (list, tuple)) and len(position) == 2
        and all(type(value) is int and 0 <= value < limit
                for value, limit in zip(position, (board.height, board.width)))
    )


def lock_lobby(session_id):
    # Use a first-statement write, just like the shared Rise & Roll lobby.
    return GameSession.objects.filter(pk=session_id, status=GameSession.Status.LOBBY).update(
        current_step=F("current_step"),
    )


def distribute(run, size):
    if size not in dict(CREW_SIZES):
        raise GameError("Select a supported crew size.")
    participants = list(run.session.participants.values_list("pk", flat=True))
    if len(participants) < 2:
        raise GameError("At least two students must join first.")
    random.shuffle(participants)
    count = min(len(participants) // 2, (len(participants) + size) // (2 * size))
    count = max(1, count, (len(participants) + 2 * MAX_CREW_SIZE - 1) // (2 * MAX_CREW_SIZE))
    run.matches.all().delete()
    crews = []
    for number in range(1, count + 1):
        match = run.matches.create(number=number)
        crews.extend(match.crews.create(side=side, position=run.configuration["starts"][side])
                     for side in range(len(CREWS)))
    HeistCrewMember.objects.bulk_create(
        HeistCrewMember(crew=crews[index % len(crews)], participant_id=participant)
        for index, participant in enumerate(participants)
    )


def move(run, participant_id, crew_id):
    participant = run.session.participants.filter(pk=participant_id).first()
    crew = next((crew for match in run.matches.prefetch_related("crews")
                 for crew in match.crews.all() if crew.pk == crew_id), None)
    if participant is None or crew is None:
        raise GameError("Choose a student and a crew from this session.")
    if crew.members.exclude(participant=participant).count() >= MAX_CREW_SIZE:
        raise GameError("That crew already has three students.")
    HeistCrewMember.objects.update_or_create(participant=participant, defaults={"crew": crew})


def start(run):
    matches = list(run.matches.prefetch_related("crews__members"))
    lineups = [list(match.crews.all()) for match in matches]
    if not lineups or any(not valid_lineup(crews) for crews in lineups):
        raise GameError("Every match must have two nonempty crews.")
    assigned = {
        member.participant_id
        for crews in lineups for crew in crews for member in crew.members.all()
    }
    if assigned != set(run.session.participants.values_list("pk", flat=True)):
        raise GameError("Assign every student before starting.")
    now = timezone.now()
    for match, crews in zip(matches, lineups, strict=True):
        MatchTreasure.objects.bulk_create(
            MatchTreasure(match=match, row=row, column=column) for row, column in run.configuration["treasures"]
        )
        match.started_at = now
        match.save(update_fields=["started_at"])
        begin_turn(match, crews[0], 1)
    GameSession.objects.filter(pk=run.session_id).update(
        status=GameSession.Status.ACTIVE, current_step="word_heist", started_at=now,
    )


def valid_lineup(crews):
    return [crew.side for crew in crews] == [0, 1] and all(
        1 <= len(crew.members.all()) <= MAX_CREW_SIZE for crew in crews
    )


def begin_turn(match, crew, number):
    members = list(crew.members.all())
    member = members[crew.next_player]
    crew.next_player = (crew.next_player + 1) % len(members)
    crew.save(update_fields=["next_player"])
    match.turns.create(number=number, crew=crew, member=member, start=crew.position)


def legal_destinations(turn, config):
    return destinations(turn.start, turn.dice, config["width"], config["height"])


def roll(turn, config, _):
    turn.dice = randbelow(config["dice_sides"]) + 1
    turn.rolled_at = timezone.now()
    turn.phase = Phase.DESTINATION
    turn.save(update_fields=["dice", "rolled_at", "phase"])


def select(turn, config, raw_target):
    try:
        target = tuple(map(int, raw_target.split(",")))
        direction, distance = legal_destinations(turn, config)[target]
    except (ValueError, KeyError) as error:
        raise GameError("Select a highlighted destination.") from error
    axis = "vertical" if target[1] == turn.start[1] else "horizontal"
    bank = config["banks"][axis]
    used = set(turn.match.turns.exclude(challenge=None).values_list("challenge__id", flat=True))
    fresh = [challenge for challenge in bank if challenge["id"] not in used]
    turn.challenge = random.choice(fresh or bank)
    turn.destination, turn.direction, turn.distance = target, direction, distance
    turn.selected_at = timezone.now()
    turn.phase = Phase.ANSWER
    turn.save(update_fields=["challenge", "destination", "direction", "distance", "selected_at", "phase"])


def answer(turn, config, text):
    if not normalize(text) or len(text) > 300:
        raise GameError("Enter an answer of 1–300 characters.")
    turn.answer = text.strip()
    turn.correct = normalize(text) in {normalize(value) for value in turn.challenge["answers"]}
    turn.answered_at = timezone.now()
    turn.phase = Phase.RESOLVING
    turn.save(update_fields=["answer", "correct", "answered_at", "phase"])
    if turn.correct:
        complete(turn, config)


def capture(turn):
    row, column = turn.destination
    treasure = turn.match.treasures.filter(row=row, column=column, owner=None).first()
    if treasure:
        treasure.owner = turn.crew
        treasure.save(update_fields=["owner"])
    return treasure


def complete(turn, config):
    turn.final = turn.start
    if turn.correct:
        turn.final = turn.destination
        turn.crew.position = turn.final
        turn.crew.save(update_fields=["position"])
        turn.captured = capture(turn)
    turn.phase = Phase.COMPLETED
    turn.completed_at = timezone.now()
    turn.save(update_fields=["final", "captured", "phase", "completed_at", "correct", "teacher_override"])
    if turn.crew.loot.count() >= config["win"]:
        turn.match.winner = turn.crew
        turn.match.completed_at = turn.completed_at
        turn.match.save(update_fields=["winner", "completed_at"])
    else:
        opponent = turn.match.crews.get(side=1 - turn.crew.side)
        begin_turn(turn.match, opponent, turn.number + 1)


def dispute(turn, _config, _value):
    if turn.disputed:
        raise GameError("Your teacher already has this dispute.")
    turn.disputed = True
    turn.save(update_fields=["disputed"])
    turn.match.events.create(turn=turn, action="Student requested answer review")


def continue_turn(turn, config, _):
    if turn.disputed:
        raise GameError("Wait for your teacher to review the answer.")
    complete(turn, config)


STUDENT_ACTIONS = {
    (Phase.ROLL, "roll"): roll,
    (Phase.DESTINATION, "select"): select,
    (Phase.ANSWER, "answer"): answer,
    (Phase.RESOLVING, "continue"): continue_turn,
    (Phase.RESOLVING, "dispute"): dispute,
}


def teacher_action(turn, config, action):
    if action == "end_match":
        turn.match.completed_at = timezone.now()
        turn.match.save(update_fields=["completed_at"])
        turn.match.events.create(turn=turn, action="Teacher ended match")
        return
    if action == "skip":
        if turn.disputed:
            raise GameError("Resolve the pending dispute before skipping.")
        complete(turn, config)
        turn.match.events.create(turn=turn, action="Teacher skipped turn")
        return
    if turn.phase != Phase.RESOLVING or not turn.disputed or action not in ("approve", "reject"):
        raise GameError("Only a pending dispute can be reviewed.")
    turn.teacher_override = action == "approve"
    turn.correct = turn.teacher_override
    complete(turn, config)
    turn.match.events.create(turn=turn, action="Teacher accepted answer" if turn.correct else "Teacher rejected answer")


@transaction.atomic
def play(match_id, turn_id, action, *, participant_id=None, teacher_id=None, value=""):
    # Match-first write serializes concurrent submissions, including SQLite.
    if not HeistMatch.objects.filter(pk=match_id, winner=None).update(revision=F("revision") + 1):
        raise GameError("This match has finished.")
    match = HeistMatch.objects.select_related("run__session").get(pk=match_id)
    session = match.run.session
    if session.status != GameSession.Status.ACTIVE or match.completed_at:
        raise GameError("This match is not active.")
    turn = match.turns.select_related("crew", "member").first()
    if not turn or turn.pk != turn_id:
        raise GameError("That turn is no longer active.")
    config = match.run.configuration
    if teacher_id == session.teacher_id:
        teacher_action(turn, config, action)
        return
    handler = STUDENT_ACTIONS.get((turn.phase, action))
    if participant_id != turn.member.participant_id or handler is None:
        raise GameError("Only the active student can take the current action.")
    handler(turn, config, value)


@transaction.atomic
def end(session_id):
    now = timezone.now()
    count = GameSession.objects.filter(pk=session_id).exclude(status=GameSession.Status.ENDED).update(
        status=GameSession.Status.ENDED, ended_at=now,
    )
    if count:
        matches = HeistMatch.objects.filter(run__session_id=session_id, completed_at=None, started_at__isnull=False)
        matches.update(completed_at=now)
        HeistEvent.objects.bulk_create(
            HeistEvent(match_id=pk, action="Teacher ended session")
            for pk in HeistMatch.objects.filter(run__session_id=session_id, completed_at=now).values_list("pk", flat=True)
        )
    return count
