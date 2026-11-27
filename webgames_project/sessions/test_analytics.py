"""Past-session visibility, ownership, and game-specific analytics."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from choose_adventure.models import (
    AdventureRun, AdventureStory, AdventureTeam, AdventureWrittenResponse,
    StoryChoice, StoryStation, TeamDecision,
)
from fantasy_roles.models import (
    AdventuringParty, CharacterClass, Dungeon, DungeonRunRoom, PartyDungeonRun,
    PartyMember, PlayerCharacter, RoomAttempt,
)
from games.models import GameTemplate
from roleplay.models import (
    RoleAssignment, RoleCard, RolePlayRecordField, RolePlayRecordResponse,
    RolePlayRecordSubmission, RolePlayRecordTemplate, RolePlayRun, RolePlaySituation,
)
from sessions.models import GameSession, Participant
from treasure_hunt.models import Exhibition, ReportQuestion, TreasureHuntReport, TreasureHuntRun


class SessionAnalyticsTests(TestCase):
    def setUp(self):
        user = get_user_model()
        self.teacher = user.objects.create_user(username="history-owner", password="test")
        self.other = user.objects.create_user(username="other-history-owner", password="test")

    def make_session(self, code, title="History class"):
        game = GameTemplate.objects.create(code=code, title=code)
        return GameSession.objects.create(
            teacher=self.teacher, game_template=game, title=title,
            status=GameSession.Status.ACTIVE,
        )

    def test_history_and_report_are_private_and_end_is_post_only(self):
        session = self.make_session(GameTemplate.GameCode.FANTASY_ROLES)
        Participant.objects.create(session=session, display_name="Learner")
        history = reverse("sessions:teacher_session_history")
        report = reverse("sessions:teacher_session_report", args=[session.join_code])
        end = reverse("sessions:teacher_end_session", args=[session.join_code])
        self.assertEqual(self.client.get(history).status_code, 302)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(history), session.title)
        self.assertEqual(self.client.get(report).status_code, 404)
        self.assertEqual(self.client.post(end).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(history), session.title)
        self.assertContains(self.client.get(reverse("games:teacher_dashboard")), "Session history")
        self.assertEqual(self.client.get(end).status_code, 405)
        self.assertEqual(self.client.post(end).status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.status, GameSession.Status.ENDED)
        self.assertIsNotNone(session.ended_at)
        page = self.client.get(report)
        self.assertContains(page, "Students joined")
        self.assertContains(page, "Download full student work")
        self.assertEqual(
            self.client.get(reverse("fantasy_roles:export_reports", args=[session.join_code])).status_code,
            200,
        )
        first_end = session.ended_at
        self.client.post(end)
        session.refresh_from_db()
        self.assertEqual(session.ended_at, first_end)

    def test_history_is_paginated(self):
        session = self.make_session(GameTemplate.GameCode.FANTASY_ROLES, title="Oldest class")
        for number in range(20):
            GameSession.objects.create(
                teacher=self.teacher, game_template=session.game_template,
                title=f"Newer class {number}", status=GameSession.Status.ENDED,
            )
        self.client.force_login(self.teacher)
        url = reverse("sessions:teacher_session_history")
        self.assertNotContains(self.client.get(url), "Oldest class")
        self.assertContains(self.client.get(url + "?page=2"), "Oldest class")

    def test_end_all_closes_only_own_active_sessions_across_games(self):
        active = [
            self.make_session(GameTemplate.GameCode.FANTASY_ROLES),
            self.make_session(GameTemplate.GameCode.TREASURE_HUNT),
            self.make_session(GameTemplate.GameCode.ROLE_PLAY),
            self.make_session(GameTemplate.GameCode.CHOOSE_ADVENTURE),
        ]
        lobby = GameSession.objects.create(
            teacher=self.teacher, game_template=active[0].game_template,
            title="Waiting class", status=GameSession.Status.LOBBY,
        )
        ended = GameSession.objects.create(
            teacher=self.teacher, game_template=active[0].game_template,
            title="Finished class", status=GameSession.Status.ENDED,
        )
        other = GameSession.objects.create(
            teacher=self.other, game_template=active[0].game_template,
            title="Other teacher", status=GameSession.Status.ACTIVE,
        )
        url = reverse("sessions:teacher_end_all_sessions")
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.teacher)
        history = self.client.get(reverse("sessions:teacher_session_history"))
        self.assertContains(history, "End all my active sessions")
        self.assertEqual(history.context["active_count"], 4)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("sessions:teacher_session_history"))
        for session in active:
            session.refresh_from_db()
            self.assertEqual(session.status, GameSession.Status.ENDED)
            self.assertIsNotNone(session.ended_at)
        for session, status in ((lobby, GameSession.Status.LOBBY), (ended, GameSession.Status.ENDED), (other, GameSession.Status.ACTIVE)):
            session.refresh_from_db()
            self.assertEqual(session.status, status)
            self.assertIsNone(session.ended_at)
        first_ended_at = active[0].ended_at
        self.client.post(url)
        active[0].refresh_from_db()
        self.assertEqual(active[0].ended_at, first_ended_at)

    def test_treasure_report_counts_submitted_answers_only(self):
        session = self.make_session(GameTemplate.GameCode.TREASURE_HUNT)
        exhibition = Exhibition.objects.create(title="Clues", slug="clues")
        question = ReportQuestion.objects.create(exhibition=exhibition, code="color", prompt="Which color?")
        run = TreasureHuntRun.objects.create(game_session=session, exhibition=exhibition)
        for name, submitted in (("One", True), ("Two", True), ("Three", False)):
            participant = Participant.objects.create(session=session, display_name=name)
            answer = " red " if name == "Two" else "Red"
            report = TreasureHuntReport.objects.create(run=run, participant=participant, answers={question.code: answer})
            if submitted:
                from django.utils import timezone
                report.submitted_at = timezone.now()
                report.save(update_fields=["submitted_at"])
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("sessions:teacher_session_report", args=[session.join_code]))
        groups = response.context["analytics"]["groups"]
        self.assertEqual(groups[0]["rows"][0], {"label": "Red", "count": 2, "percent": 100})
        self.assertContains(response, "Reports submitted")

    def test_ended_treasure_gallery_does_not_create_new_draft(self):
        session = self.make_session(GameTemplate.GameCode.TREASURE_HUNT)
        exhibition = Exhibition.objects.create(title="Clues", slug="clues")
        run = TreasureHuntRun.objects.create(game_session=session, exhibition=exhibition)
        participant = Participant.objects.create(session=session, display_name="Late reader")
        browser_session = self.client.session
        browser_session["participant_id"] = participant.pk
        browser_session.save()
        session.status = GameSession.Status.ENDED
        session.save(update_fields=["status"])
        response = self.client.get(reverse("treasure_hunt:student_gallery", args=[session.join_code]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(TreasureHuntReport.objects.filter(run=run).exists())

    def test_roleplay_report_counts_roles_across_rounds(self):
        session = self.make_session(GameTemplate.GameCode.ROLE_PLAY)
        participant = Participant.objects.create(session=session, display_name="One")
        situation = RolePlaySituation.objects.create(title="Interview", slug="interview")
        role = RoleCard.objects.create(situation=situation, name="Applicant")
        run = RolePlayRun.objects.create(game_session=session, situation=situation)
        assignment = RoleAssignment.objects.create(run=run, participant=participant, role=role, round_number=1)
        RoleAssignment.objects.create(run=run, participant=participant, role=role, round_number=2)
        template = RolePlayRecordTemplate.objects.create(situation=situation, title="Review")
        field = RolePlayRecordField.objects.create(
            template=template, label="Best approach?", field_type=RolePlayRecordField.FieldType.CHOICE,
        )
        submission = RolePlayRecordSubmission.objects.create(assignment=assignment, template=template, is_submitted=True)
        RolePlayRecordResponse.objects.create(submission=submission, field=field, value="Ask questions")
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("sessions:teacher_session_report", args=[session.join_code]))
        self.assertEqual(response.context["analytics"]["groups"][0]["rows"][0]["count"], 2)
        self.assertEqual(response.context["analytics"]["groups"][1]["rows"][0]["label"], "Ask questions")
        self.assertContains(response, "Roles assigned")

    def test_adventure_report_counts_team_choices_and_endings(self):
        session = self.make_session(GameTemplate.GameCode.CHOOSE_ADVENTURE)
        participant = Participant.objects.create(session=session, display_name="Writer")
        story = AdventureStory.objects.create(title="Signal", slug="signal", english_level=2)
        start = StoryStation.objects.create(story=story, title="Start", slug="start", story_text="Go")
        ending = StoryStation.objects.create(
            story=story, title="Safe end", slug="safe-end", story_text="Safe",
            station_type="ENDING", advance_mode="TERMINAL",
        )
        choice = StoryChoice.objects.create(station=start, next_station=ending, text="Wait")
        run = AdventureRun.objects.create(session=session, story=story)
        team = AdventureTeam.objects.create(adventure_run=run, name="Team One", ending_station=ending)
        TeamDecision.objects.create(team=team, station=start, selected_choice=choice, selected_by=participant)
        AdventureWrittenResponse.objects.create(team=team, participant=participant, station=start, text="We waited.")
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("sessions:teacher_session_report", args=[session.join_code]))
        analytics = response.context["analytics"]
        self.assertEqual(analytics["groups"][0]["rows"][0]["label"], "Safe end")
        self.assertEqual(analytics["groups"][1]["rows"][0]["label"], "Wait")
        self.assertContains(response, "We waited.")

    def test_ended_adventure_rejects_new_student_work(self):
        session = self.make_session(GameTemplate.GameCode.CHOOSE_ADVENTURE)
        session.status = GameSession.Status.ENDED
        session.save(update_fields=["status"])
        self.assertEqual(
            self.client.post(reverse("choose_adventure:student_submit_choice", args=[session.join_code]), {"choice_id": 1}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("choose_adventure:student_save_written_response", args=[session.join_code, 1]), {"response_text": "Late"}).status_code,
            404,
        )

    def test_fantasy_report_counts_actions_and_shows_language_sample(self):
        session = self.make_session(GameTemplate.GameCode.FANTASY_ROLES)
        participant = Participant.objects.create(session=session, display_name="Singer")
        character_class = CharacterClass.objects.create(name="Bard", slug="bard")
        character = PlayerCharacter.objects.create(
            session=session, participant=participant, character_class=character_class,
            character_name="Solo", backstory="Traveler",
        )
        party = AdventuringParty.objects.create(session=session, name="Party")
        PartyMember.objects.create(party=party, character=character)
        dungeon = Dungeon.objects.create(name="Cave", slug="cave")
        run = PartyDungeonRun.objects.create(party=party, dungeon=dungeon)
        room = DungeonRunRoom.objects.create(run=run, room_number=1, name="Gate", room_type="TRAP")
        RoomAttempt.objects.create(
            room=room, character=character, action_type=RoomAttempt.ActionType.TRAP_ACTION,
            production_response="I search for a hidden switch.",
        )
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("sessions:teacher_session_report", args=[session.join_code]))
        self.assertEqual(response.context["analytics"]["groups"][0]["rows"][0]["count"], 1)
        self.assertContains(response, "I search for a hidden switch.")
