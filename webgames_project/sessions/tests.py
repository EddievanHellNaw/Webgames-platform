from django.contrib.auth import get_user_model
from django.core import signing
from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

from choose_adventure.models import AdventureRun, AdventureStory, AdventureTeam, AdventureTeamMembership
from games.models import GameTemplate

from .models import GameSession, Participant
from .views import RECOVERY_SALT


class StudentRejoinTests(TestCase):
    def setUp(self):
        teacher = get_user_model().objects.create_user(
            username="teacher", password="test-password"
        )
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.FANTASY_ROLES,
            title="Fantasy Roles",
        )
        self.game_session = GameSession.objects.create(
            teacher=teacher,
            game_template=game,
            title="Class game",
            current_step="character_creation",
        )
        self.participant = Participant.objects.create(
            session=self.game_session,
            display_name="Alice",
            student_id="ST-1",
        )
        self.join_url = reverse(
            "sessions:join_session", args=[self.game_session.join_code]
        )

    def remember_participant(self, participant):
        browser_session = self.client.session
        browser_session["participant_id"] = participant.pk
        browser_session.save()

    def test_existing_student_returns_to_active_game_without_new_participant(self):
        self.game_session.status = GameSession.Status.ACTIVE
        self.game_session.save(update_fields=["status"])
        self.remember_participant(self.participant)

        response = self.client.get(self.join_url)

        self.assertRedirects(
            response,
            reverse("fantasy_roles:character_create", args=[self.game_session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.game_session.participants.count(), 1)
        self.assertEqual(self.client.session["participant_id"], self.participant.pk)

    def test_existing_student_returns_to_lobby_without_new_participant(self):
        self.remember_participant(self.participant)

        response = self.client.post(
            self.join_url, {"display_name": "Alice", "student_id": "ST-1"}
        )

        self.assertRedirects(
            response,
            reverse("sessions:student_waiting_room", args=[self.game_session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.game_session.participants.count(), 1)

    def test_other_browsers_cannot_claim_existing_student_id(self):
        self.game_session.status = GameSession.Status.ACTIVE
        self.game_session.save(update_fields=["status"])

        response = self.client.post(
            self.join_url, {"display_name": "Alice", "student_id": "ST-1"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already in the game")
        self.assertEqual(self.game_session.participants.count(), 1)
        self.assertNotIn("participant_id", self.client.session)

    def test_duplicate_student_id_in_lobby_shows_error_without_crashing(self):
        response = self.client.post(
            self.join_url, {"display_name": "Another student", "student_id": "ST-1"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already in the game")
        self.assertContains(response, "Join Session")
        self.assertContains(response, 'value="Another student"')
        self.assertContains(response, 'value="ST-1"')
        self.assertEqual(self.game_session.participants.count(), 1)
        self.assertNotIn("participant_id", self.client.session)

    def test_ended_game_does_not_reopen_for_existing_student(self):
        self.game_session.status = GameSession.Status.ENDED
        self.game_session.save(update_fields=["status"])
        self.remember_participant(self.participant)

        response = self.client.get(self.join_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "has ended")
        self.assertEqual(self.game_session.participants.count(), 1)

    def test_new_student_can_join_active_fantasy_game(self):
        self.game_session.status = GameSession.Status.ACTIVE
        self.game_session.save(update_fields=["status"])

        response = self.client.post(
            self.join_url, {"display_name": "Bob", "student_id": "ST-2"}
        )

        self.assertRedirects(
            response,
            reverse("fantasy_roles:character_create", args=[self.game_session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.game_session.participants.count(), 2)

    def test_teacher_code_restores_existing_player_once(self):
        self.game_session.status = GameSession.Status.ACTIVE
        self.game_session.save(update_fields=["status"])
        code_url = reverse(
            "sessions:teacher_recovery_code",
            args=[self.game_session.join_code, self.participant.pk],
        )
        self.assertEqual(self.client.post(code_url).status_code, 302)
        self.client.force_login(self.game_session.teacher)
        code_response = self.client.post(code_url)
        self.assertEqual(code_response.status_code, 200)
        code = code_response.context["recovery_code"]
        self.client.logout()

        response = self.client.post(
            self.join_url, {"action": "recover", "recovery_code": code}
        )
        self.assertRedirects(
            response,
            reverse("fantasy_roles:character_create", args=[self.game_session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.session["participant_id"], self.participant.pk)
        self.assertEqual(self.game_session.participants.count(), 1)

        self.client.session.flush()
        replay = self.client.post(
            self.join_url, {"action": "recover", "recovery_code": code}
        )
        self.assertContains(replay, "already been used")
        self.assertNotIn("participant_id", self.client.session)

    def test_recovery_code_for_another_session_is_rejected(self):
        other_session = GameSession.objects.create(
            teacher=self.game_session.teacher,
            game_template=self.game_session.game_template,
            title="Other game",
        )
        code = signing.dumps(
            {"session": other_session.pk, "participant": self.participant.pk,
             "nonce": str(self.participant.recovery_nonce)},
            salt=RECOVERY_SALT,
        )
        response = self.client.post(
            self.join_url, {"action": "recover", "recovery_code": code}
        )
        self.assertContains(response, "does not belong to this game")
        self.assertNotIn("participant_id", self.client.session)

    def test_active_adventure_late_join_gets_an_existing_team(self):
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.CHOOSE_ADVENTURE,
            title="Adventure",
        )
        session = GameSession.objects.create(
            teacher=self.game_session.teacher,
            game_template=game,
            title="Adventure class",
            status=GameSession.Status.ACTIVE,
            current_step="character_selection",
        )
        story = AdventureStory.objects.create(
            title="The Quest", slug="the-quest", english_level=1
        )
        run = AdventureRun.objects.create(session=session, story=story)
        full_team = AdventureTeam.objects.create(adventure_run=run, name="Team 1", sort_order=1)
        empty_team = AdventureTeam.objects.create(adventure_run=run, name="Team 2", sort_order=2)
        AdventureTeamMembership.objects.create(team=full_team, participant=Participant.objects.create(session=session, display_name="First"))

        response = self.client.post(
            reverse("sessions:join_session", args=[session.join_code]),
            {"display_name": "Late student", "student_id": "LATE-1"},
        )

        self.assertRedirects(
            response,
            reverse("choose_adventure:student_character_selection", args=[session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            AdventureTeamMembership.objects.get(participant_id=self.client.session["participant_id"]).team,
            empty_team,
        )

    def test_active_treasure_hunt_accepts_new_student(self):
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.TREASURE_HUNT, title="Treasure Hunt"
        )
        session = GameSession.objects.create(
            teacher=self.game_session.teacher,
            game_template=game,
            title="Museum",
            status=GameSession.Status.ACTIVE,
            current_step="museum_gallery",
        )
        response = self.client.post(
            reverse("sessions:join_session", args=[session.join_code]),
            {"display_name": "New visitor"},
        )
        self.assertRedirects(
            response,
            reverse("treasure_hunt:student_gallery", args=[session.join_code]),
            fetch_redirect_response=False,
        )
        self.assertEqual(session.participants.count(), 1)

    def test_active_role_play_does_not_accept_new_student(self):
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.ROLE_PLAY, title="Role Play"
        )
        session = GameSession.objects.create(
            teacher=self.game_session.teacher,
            game_template=game,
            title="Roles",
            status=GameSession.Status.ACTIVE,
            current_step="role_card",
        )
        response = self.client.post(
            reverse("sessions:join_session", args=[session.join_code]),
            {"display_name": "Late student"},
        )
        self.assertContains(response, "already started")
        self.assertEqual(session.participants.count(), 0)

    def test_recovery_code_expires_after_fifteen_minutes(self):
        with patch("django.core.signing.time.time", return_value=1000):
            code = signing.dumps(
                {"session": self.game_session.pk, "participant": self.participant.pk,
                 "nonce": str(self.participant.recovery_nonce)},
                salt=RECOVERY_SALT,
            )
        with patch("django.core.signing.time.time", return_value=1901):
            response = self.client.post(
                self.join_url, {"action": "recover", "recovery_code": code}
            )
        self.assertContains(response, "invalid or has expired")
        self.assertNotIn("participant_id", self.client.session)

    def test_another_teacher_cannot_generate_recovery_code(self):
        other_teacher = get_user_model().objects.create_user(
            username="other-teacher", password="test-password"
        )
        self.client.force_login(other_teacher)
        code_url = reverse(
            "sessions:teacher_recovery_code",
            args=[self.game_session.join_code, self.participant.pk],
        )
        self.assertEqual(self.client.post(code_url).status_code, 404)
