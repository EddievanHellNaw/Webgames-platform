"""Read-only, game-specific summaries for a teacher's session report."""

from collections import Counter, defaultdict

from django.db.models import Count
from django.urls import reverse

from choose_adventure.models import AdventureRun, AdventureWrittenResponse, TeamDecision
from fantasy_roles.models import BossActionLog, PartyDungeonRun, PlayerCharacter, RoomAttempt
from games.models import GameTemplate
from rise_and_roll.models import Answer, Turn, Vote
from roleplay.models import RoleAssignment, RolePlayRecordResponse, RolePlayRecordSubmission, RolePlayRun
from treasure_hunt.models import TreasureHuntRun
from word_heist.models import HeistTurn, MatchTreasure
from word_heist.reporting import answer_attempts, report_turns


def _group(title, counts, *, denominator=None):
    """Keep dashboards brief; full individual answers belong in the CSV."""
    total = denominator if denominator is not None else sum(counts.values())
    return {
        "title": title,
        "rows": [
            {"label": label, "count": count, "percent": round(100 * count / total) if total else 0}
            for label, count in counts.most_common(8)
        ],
    }


def _excerpt(student, context, text):
    return {"student": student, "context": context, "text": text}


def _word_heist_analytics(session, run, data):
    data["activity"] = run.configuration["activity"]
    data["export_url"] = reverse("word_heist:export_reports", args=[session.join_code])
    data["monitor_url"] = reverse("word_heist:monitor", args=[session.join_code])
    matches = run.matches.count()
    won = run.matches.filter(winner__isnull=False).count()
    crowns = MatchTreasure.objects.filter(match__run=run, owner__isnull=False).count()
    outcomes = Counter()
    categories = defaultdict(Counter)
    answered = completed = 0
    for turn in report_turns(run).order_by("-number", "-pk").iterator():
        completed += turn.phase == HeistTurn.Phase.COMPLETED
        for attempt in answer_attempts(turn):
            answered += 1
            challenge = attempt.get("challenge") or {}
            category = challenge.get("category") or "Uncategorized"
            if attempt.get("correct") is not None:
                correct = attempt["correct"]
                outcomes["Correct" if correct else "Incorrect"] += 1
                categories[category][correct] += 1
            if len(data["examples"]) < 12 and attempt.get("answer"):
                data["examples"].append(_excerpt(
                    turn.member.participant.display_name, challenge.get("prompt", ""), attempt["answer"],
                ))
    data["metrics"] += [
        ("Matches", matches), ("Matches with a winner", won), ("Completed turns", completed),
        ("Answer attempts", answered), ("Crowns captured", crowns),
    ]
    data["summary"] = f"{answered} answer attempts recorded. {won} of {matches} matches have a winner."
    data["note"] = (
        "Retries count as separate attempts. Answer correctness reflects the submitted answer, "
        "not a teacher override of the move."
    )
    if outcomes:
        data["groups"].append(_group("Answer outcomes", outcomes))
        data["groups"].append({
            "title": "Correct attempts by category",
            "rows": [
                {"label": f"{category} (of {sum(counts.values())})", "count": counts[True],
                 "percent": round(100 * counts[True] / sum(counts.values()))}
                for category, counts in sorted(categories.items())
            ],
        })


def session_analytics(session):
    """Return only aggregates and short samples; the full work remains in each CSV."""
    code = session.game_template.code
    data = {
        "activity": session.game_template.title,
        "metrics": [("Students joined", session.participants.count())],
        "groups": [], "examples": [], "export_url": None, "monitor_url": None,
        "summary": "This session has no saved game activity yet.",
        "note": "Counts reflect saved work in this session. Download the CSV to review every response.",
    }
    if code == GameTemplate.GameCode.TREASURE_HUNT:
        run = TreasureHuntRun.objects.select_related("exhibition").filter(game_session=session).first()
        if not run:
            return data
        data["activity"] = run.exhibition.title
        data["export_url"] = reverse("treasure_hunt:export_reports", args=[session.join_code])
        data["monitor_url"] = reverse("treasure_hunt:teacher_monitor", args=[session.join_code])
        reports = list(run.reports.select_related("participant"))
        # Draft answers are visible to the teacher but not counted as final
        # common answers in the class summary.
        submitted = [report for report in reports if report.submitted_at]
        data["summary"] = f"{len(submitted)} of {data['metrics'][0][1]} students submitted a report."
        data["metrics"] += [("Reports submitted", len(submitted)), ("Draft reports", len(reports) - len(submitted))]
        for question in run.exhibition.questions.all():
            normalized_counts = Counter()
            labels = {}
            for report in submitted:
                answer = str((report.answers or {}).get(question.code, "")).strip()
                if not answer:
                    continue
                if len(answer) <= 100:
                    compact = " ".join(answer.split())
                    key = compact.casefold()
                    labels.setdefault(key, compact)
                    normalized_counts[key] += 1
                if len(data["examples"]) < 12:
                    data["examples"].append(_excerpt(report.participant.display_name, question.prompt, answer))
            if normalized_counts:
                counts = Counter({labels[key]: count for key, count in normalized_counts.items()})
                data["groups"].append(_group(f"Common submitted answers: {question.prompt}", counts))
    elif code == GameTemplate.GameCode.ROLE_PLAY:
        run = RolePlayRun.objects.select_related("situation").filter(game_session=session).first()
        if not run:
            return data
        data["activity"] = run.situation.title
        data["export_url"] = reverse("roleplay:export_reports", args=[session.join_code])
        data["monitor_url"] = reverse("roleplay:teacher_monitor", args=[session.join_code])
        assignments = RoleAssignment.objects.filter(run=run).select_related("role")
        submissions = RolePlayRecordSubmission.objects.filter(assignment__run=run)
        data["metrics"] += [
            ("Role assignments", assignments.count()),
            ("Records submitted", submissions.filter(is_submitted=True).count()),
            ("Draft records", submissions.filter(is_submitted=False).count()),
        ]
        data["summary"] = (
            f"{submissions.filter(is_submitted=True).count()} submitted records across "
            f"{assignments.count()} role assignments."
        )
        role_counts = Counter(assignment.role.name for assignment in assignments)
        if role_counts:
            data["groups"].append(_group("Roles assigned (all rounds)", role_counts))
        choice_counts = defaultdict(Counter)
        answers = RolePlayRecordResponse.objects.filter(
            submission__assignment__run=run,
        ).select_related("field", "submission__assignment__participant")
        for answer in answers:
            value = answer.value.strip()
            if not value:
                continue
            if answer.field.field_type in {"CHOICE", "CHECKBOX"}:
                choice_counts[answer.field.label][value] += 1
            elif len(data["examples"]) < 12:
                data["examples"].append(_excerpt(
                    answer.submission.assignment.participant.display_name,
                    answer.field.label, value,
                ))
        data["groups"] += [_group(f"{label} (saved answers)", counts) for label, counts in choice_counts.items()]
    elif code == GameTemplate.GameCode.CHOOSE_ADVENTURE:
        run = AdventureRun.objects.select_related("story").filter(session=session).first()
        if not run:
            return data
        data["activity"] = run.story.title
        data["export_url"] = reverse("choose_adventure:export_reports", args=[session.join_code])
        data["monitor_url"] = reverse("choose_adventure:teacher_adventure_monitor", args=[session.join_code])
        teams = list(run.teams.select_related("ending_station"))
        data["metrics"] += [
            ("Teams", len(teams)), ("Teams at an ending", sum(bool(team.ending_station_id) for team in teams)),
        ]
        data["summary"] = f"{sum(bool(team.ending_station_id) for team in teams)} of {len(teams)} teams reached an ending."
        endings = Counter(team.ending_station.title for team in teams if team.ending_station_id)
        if endings:
            data["groups"].append(_group("Endings reached (teams)", endings))
        choice_counts = defaultdict(Counter)
        decisions = TeamDecision.objects.filter(team__adventure_run=run).select_related("station", "selected_choice")
        for decision in decisions:
            if decision.selected_choice:
                choice_counts[decision.station.title][decision.selected_choice.text] += 1
        data["groups"] += [
            _group(f"Choices at {station} (teams)", counts) for station, counts in choice_counts.items()
        ]
        answers = AdventureWrittenResponse.objects.filter(team__adventure_run=run).select_related(
            "participant", "station",
        ).order_by("created_at", "pk")
        data["metrics"].append(("Written responses", answers.count()))
        data["examples"] = [
            _excerpt(answer.participant.display_name, answer.station.title, answer.text)
            for answer in answers[:12]
        ]
    elif code == GameTemplate.GameCode.WORD_HEIST:
        run = getattr(session, "word_heist_run", None)
        if not run:
            return data
        _word_heist_analytics(session, run, data)
    elif code == GameTemplate.GameCode.RISE_AND_ROLL:
        run = getattr(session, "rise_run", None)
        if not run:
            return data
        data["activity"] = run.configuration["title"]
        data["export_url"] = reverse("rise_and_roll:export_reports", args=[session.join_code])
        data["monitor_url"] = reverse("rise_and_roll:monitor", args=[session.join_code])
        teams = list(run.teams.select_related("winner__participant"))
        winners = [f"{team}: {team.winner}" for team in teams if team.winner_id]
        turns = Turn.objects.filter(team__run=run)
        answers = Answer.objects.filter(turn__team__run=run)
        votes = Vote.objects.filter(turn__team__run=run)
        outcomes = Counter({
            Turn.Outcome(row["outcome"]).label: row["total"]
            for row in turns.exclude(outcome="").values("outcome").annotate(total=Count("pk")).order_by()
        })
        vote_counts = Counter({
            "Approve" if row["approved"] else "Reject": row["total"]
            for row in votes.values("approved").annotate(total=Count("pk")).order_by()
        })
        submitted = answers.count()
        data["metrics"] += [
            ("Teams", len(teams)), ("Teams with a winner", len(winners)),
            ("Answers submitted", submitted), ("Peer votes", sum(vote_counts.values())),
        ]
        data["summary"] = f"{submitted} answers submitted. {len(winners)} of {len(teams)} teams reached the finish."
        if winners:
            data["summary"] += " Winners: " + "; ".join(winners) + "."
        if outcomes:
            data["groups"].append(_group("Resolved turn outcomes", outcomes))
        if vote_counts:
            data["groups"].append(_group("Peer votes", vote_counts))
        data["examples"] = [
            _excerpt(answer.turn.player.participant.display_name, (answer.turn.challenge or {}).get("prompt", ""), answer.text)
            for answer in answers.select_related("turn__player__participant").order_by("-submitted_at", "-pk")[:12]
        ]
    elif code == GameTemplate.GameCode.FANTASY_ROLES:
        data["export_url"] = reverse("fantasy_roles:export_reports", args=[session.join_code])
        data["monitor_url"] = reverse("fantasy_roles:teacher_dungeon_setup", args=[session.join_code])
        characters = PlayerCharacter.objects.filter(session=session)
        runs = PartyDungeonRun.objects.filter(party__session=session)
        attempts = RoomAttempt.objects.filter(
            character__session=session, room__run__party__session=session,
        ).select_related("character__participant", "room").order_by("created_at", "pk")
        boss_actions = BossActionLog.objects.filter(
            actor_type=BossActionLog.ActorType.PLAYER,
            character__session=session, encounter__run__party__session=session,
        ).select_related("character__participant", "encounter__boss").order_by("created_at", "pk")
        data["metrics"] += [
            ("Characters created", characters.count()), ("Dungeon parties", runs.count()),
            ("Room actions", attempts.count()), ("Player boss actions", boss_actions.count()),
        ]
        data["summary"] = f"Students made {attempts.count()} room actions and {boss_actions.count()} boss actions."
        counts = Counter(attempt.get_action_type_display() for attempt in attempts)
        if counts:
            data["groups"].append(_group("Room actions by type", counts))
        for attempt in attempts:
            written = attempt.production_response or attempt.action_text
            if written and len(data["examples"]) < 12:
                data["examples"].append(_excerpt(
                    attempt.character.participant.display_name, attempt.room.name, written,
                ))
        for action in boss_actions:
            if action.production_response and len(data["examples"]) < 12:
                data["examples"].append(_excerpt(
                    action.character.participant.display_name,
                    action.encounter.boss.normal_name, action.production_response,
                ))
    return data
