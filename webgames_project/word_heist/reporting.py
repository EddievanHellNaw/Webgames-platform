"""Saved turn and answer data shared by the Word Heist report and CSV."""

from sessions.reporting import report_csv, write_report_row

from .models import HeistCrewMember, HeistTurn
from .rules import coordinate, normalize


TURN_COLUMNS = (
    "Turn", "Phase", "Start", "Roll", "Destination", "Final square", "Crown captured",
    "Teacher override", "Disputed", "Attempt", "Category", "Prompt", "Answer", "Correct",
    "Turn completed at",
)


def report_turns(run):
    return HeistTurn.objects.filter(match__run=run).select_related(
        "match__winner", "member__participant", "crew", "captured",
    )


def answer_attempts(turn):
    if turn.attempts:
        return turn.attempts
    if turn.answer:
        challenge = turn.challenge or {}
        answers = challenge.get("answers")
        correct = normalize(turn.answer) in {normalize(answer) for answer in answers} if answers else None
        return [{"challenge": challenge, "answer": turn.answer, "correct": correct}]
    return []


def square(position):
    return coordinate(position) if position is not None else ""


def export(run):
    response, writer = report_csv("word_heist", run.session.join_code, (
        "Student", "Match", "Crew", "Activity", "Match winner", *TURN_COLUMNS,
    ))
    activity = run.configuration["activity"]
    empty_turn = ("",) * len(TURN_COLUMNS)
    with_turns = set()
    for turn in report_turns(run).order_by("match__number", "number").iterator():
        with_turns.add(turn.member.participant_id)
        prefix = (
            turn.member.participant.display_name, turn.match.number, turn.crew, activity,
            turn.match.winner, turn.number, turn.get_phase_display(), square(turn.start),
            turn.dice, square(turn.destination), square(turn.final),
            square((turn.captured.row, turn.captured.column)) if turn.captured else "",
            "Yes" if turn.teacher_override else "No", "Yes" if turn.disputed else "No",
        )
        attempts = answer_attempts(turn)
        for number, attempt in enumerate(attempts or [{}], 1):
            challenge = attempt.get("challenge") or turn.challenge or {}
            correct = attempt.get("correct")
            write_report_row(writer, (
                *prefix, number if attempts else "", challenge.get("category", ""),
                challenge.get("prompt", ""), attempt.get("answer", ""),
                {True: "Yes", False: "No"}.get(correct, ""), turn.completed_at,
            ))

    members = {
        member.participant_id: member
        for member in HeistCrewMember.objects.filter(crew__match__run=run).select_related("crew__match__winner")
    }
    for participant in run.session.participants.exclude(pk__in=with_turns).order_by("joined_at", "pk"):
        member = members.get(participant.pk)
        match = member.crew.match if member else None
        write_report_row(writer, (
            participant.display_name, match.number if match else "",
            member.crew if member else "Not assigned", activity, match.winner if match else "",
            *empty_turn,
        ))
    return response
