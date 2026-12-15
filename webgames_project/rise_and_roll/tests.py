import csv
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from games.models import GameTemplate
from sessions.models import GameSession

from .models import Activity, Answer, Board, Event, Player, Turn, Vote
from .services import effect_for


class RegistrationTests(TestCase):
    def test_registered_game(self):
        self.assertTrue(GameTemplate.objects.filter(code="RISE_AND_ROLL", is_active=True).exists())
        self.assertEqual(reverse("rise_and_roll:student", args=["DEMO"]), "/rise-and-roll/DEMO/play/")


class ClassroomTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = get_user_model().objects.create_user("teacher")
        cls.other = get_user_model().objects.create_user("unrelated")
        cls.game = GameTemplate.objects.get(code="RISE_AND_ROLL")
        call_command("seed_rise_and_roll", stdout=StringIO())
        cls.activity = Activity.objects.get()

    def setUp(self):
        self.client.force_login(self.teacher)
        self.creation = reverse("sessions:create_session", args=[self.game.pk])
        self.client.post(self.creation, {"activity": self.activity.slug})
        self.session = GameSession.objects.get()
        self.run = self.session.rise_run

    def url(self, name, *extra):
        return reverse(f"rise_and_roll:{name}", args=[self.session.join_code, *extra])

    def shared(self, name):
        return reverse(f"sessions:{name}", args=[self.session.join_code])

    def join(self, count):
        browsers = {}
        for index in range(count):
            guest = Client()
            result = guest.post(self.shared("join_session"), {"display_name": f"Student {index}"})
            self.assertRedirects(result, self.shared("student_waiting_room"))
            browsers[guest.session["participant_id"]] = guest
        return browsers

    def setup_game(self, count, size=3):
        self.browsers = self.join(count)
        self.client.post(self.url("teams"), {"action": "distribute", "size": size})
        with patch("rise_and_roll.services.shuffled_spaces", return_value=self.run.configuration["spaces"]):
            self.assertRedirects(self.client.post(self.url("teams"), {"action": "start"}), self.url("monitor"))
        return self.run.teams.first()

    def test_new_teams_get_distinct_persisted_mystery_boards(self):
        browsers = self.join(6)
        self.client.post(self.url("teams"), {"action": "distribute", "size": 3})
        first = self.run.teams.first()
        self.assertEqual(first.configuration, self.run.configuration)
        self.assertRedirects(self.client.post(self.url("teams"), {"action": "start"}), self.url("monitor"))
        first, second = self.run.teams.all()
        self.assertNotEqual(first.spaces, second.spaces)
        original_kinds = sorted(space["kind"] for space in self.run.configuration["spaces"].values())
        self.assertEqual(sorted(space["kind"] for space in first.spaces.values()), original_kinds)
        first_player = first.players.first()
        response = browsers[first_player.participant_id].get(self.url("student"))
        self.assertContains(response, "<small>Special</small>")
        self.assertNotContains(response, "<small>Trap</small>")
        self.assertEqual(self.run.teams.get(pk=first.pk).spaces, first.spaces)

    def current(self, team):
        return team.turns.first()

    def send(self, player, turn, action, **data):
        return self.browsers[player.participant_id].post(
            self.url("student"), {"turn": turn.pk, "action": action, **data}
        )

    def roll(self, turn, dice=4):
        with patch("rise_and_roll.services.random.randint", return_value=dice):
            self.send(turn.player, turn, "roll")
        turn.refresh_from_db()

    def answer(self, turn):
        self.send(turn.player, turn, "answer", answer="My response")
        turn.refresh_from_db()

    def review(self, turn, votes):
        reviewers = turn.team.players.exclude(pk=turn.player_id)
        for reviewer, value in zip(reviewers, votes, strict=True):
            self.send(reviewer, turn, "approve" if value else "reject")
        turn.refresh_from_db()

    def teacher_action(self, turn, action):
        return self.client.post(self.url("monitor"), {
            "team": turn.team_id, "turn": turn.pk, "action": action,
        })

    def test_selection_lobby_and_immutable_content(self):
        self.assertContains(self.client.get(self.creation), "English 4")
        review = self.client.get(self.creation, {"activity": self.activity.slug})
        self.assertContains(review, "Gerunds Trail")
        self.assertContains(review, "30 language challenges")
        lobby = self.client.get(self.shared("teacher_lobby"))
        self.assertContains(lobby, "Configure Teams")
        self.assertContains(lobby, self.session.join_code)
        self.assertContains(lobby, "data:image/png")
        self.activity.challenges.all().delete()
        self.assertEqual(len(self.run.configuration["challenges"]), 30)
        self.activity.is_active = False
        self.activity.save()
        self.assertEqual(self.client.post(self.creation, {"activity": self.activity.slug}).status_code, 404)

    def test_incomplete_lobby_can_choose_activity_without_losing_join_code(self):
        self.run.delete()
        lobby = self.shared("teacher_lobby")
        setup = self.client.get(lobby, {"activity": self.activity.slug})
        self.assertContains(setup, "Finish session setup")
        self.assertRedirects(self.client.post(lobby, {"activity": self.activity.slug}), lobby)
        self.assertEqual(GameSession.objects.count(), 1)
        self.assertEqual(GameSession.objects.get(pk=self.session.pk).rise_run.activity_id, self.activity.pk)
        self.assertContains(self.client.get(lobby), "Configure Teams")

    def test_seed_twice_keeps_existing_ids(self):
        ids = set(self.activity.challenges.values_list("pk", flat=True))
        call_command("seed_rise_and_roll", stdout=StringIO())
        self.assertEqual(Activity.objects.count(), 1)
        self.assertEqual(Board.objects.count(), 1)
        self.assertEqual(set(self.activity.challenges.values_list("pk", flat=True)), ids)
        self.assertEqual(self.activity.board.spaces.count(), 10)

    def test_team_configuration_and_late_join_lock(self):
        guests = self.join(5)
        self.client.post(self.url("teams"), {"action": "start"})
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, GameSession.Status.LOBBY)
        self.client.post(self.url("teams"), {"action": "distribute", "size": 3})
        first, second = self.run.teams.all()
        self.assertEqual([first.players.count(), second.players.count()], [3, 2])
        moved = first.players.first()
        self.client.post(self.url("teams"), {"action": "move", "participant": moved.participant_id, "team": second.pk})
        moved.refresh_from_db()
        self.assertEqual(moved.team_id, second.pk)
        self.assertRedirects(self.client.post(self.url("teams"), {"action": "start"}), self.url("monitor"))
        self.client.post(self.url("teams"), {"action": "move", "participant": moved.participant_id, "team": first.pk})
        moved.refresh_from_db()
        self.assertEqual(moved.team_id, second.pk)
        late = Client().post(self.shared("join_session"), {"display_name": "Late"})
        self.assertContains(late, "already started")
        self.assertEqual(self.session.participants.count(), 5)
        self.assertRedirects(guests[moved.participant_id].get(self.shared("student_waiting_room")), self.url("student"))

    def test_independent_teams_and_authorization(self):
        first = self.setup_game(6)
        second = self.run.teams.last()
        turn, other_turn = self.current(first), self.current(second)
        foreign = self.browsers[other_turn.player.participant_id]
        self.assertNotContains(foreign.get(self.url("student")), turn.player.participant.display_name)
        self.send(other_turn.player, turn, "roll")
        turn.refresh_from_db()
        self.assertIsNone(turn.dice)
        self.roll(turn)
        other_turn.refresh_from_db()
        self.assertIsNone(other_turn.dice)
        self.assertRedirects(Client().get(self.url("student")), self.shared("join_session"))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url("monitor")).status_code, 404)
        self.assertEqual(self.client.post(self.url("teams"), {"action": "start"}).status_code, 404)
        self.assertEqual(self.teacher_action(turn, "skip").status_code, 404)

    def test_provisional_roll_persists_and_review_shows_only_submission(self):
        team = self.setup_game(3)
        turn = self.current(team)
        peer = team.players.exclude(pk=turn.player_id).first()
        self.send(peer, turn, "roll")
        self.send(turn.player, turn, "answer", answer="Too soon")
        turn.refresh_from_db()
        self.assertIsNone(turn.dice)
        self.roll(turn)
        self.assertEqual((turn.dice, turn.destination, turn.player.position), (4, 4, 0))
        self.roll(turn, 6)
        self.assertEqual(turn.dice, 4)
        guest = self.browsers[turn.player.participant_id]
        self.assertRedirects(guest.get(self.shared("join_session")), self.url("student"))
        reconnect = guest.get(self.url("student"))
        self.assertContains(reconnect, turn.challenge["prompt"])
        self.assertContains(reconnect, "pending 4")
        self.assertEqual(reconnect.context["players"][0].cell["position"], 0)
        self.assertNotContains(reconnect, "Review guidance:")
        peer_browser = self.browsers[peer.participant_id]
        waiting = peer_browser.get(self.url("student"))
        self.assertContains(waiting, "Awaiting answer")
        self.assertNotContains(waiting, turn.challenge["prompt"])
        self.answer(turn)
        self.send(turn.player, turn, "answer", answer="Duplicate")
        self.assertEqual(Answer.objects.get(turn=turn).text, "My response")
        self.assertNotContains(guest.get(self.url("student")), "Review guidance:")
        review = peer_browser.get(self.url("student"))
        self.assertContains(review, "My response")
        self.assertContains(review, 'value="approve"')
        self.assertContains(review, 'value="reject"')
        self.assertNotContains(review, "Review guidance:")
        self.assertNotContains(review, "Example:")
        fragment = guest.get(self.url("student"), HTTP_HX_REQUEST="true")
        self.assertContains(fragment, "0 of 2 reviews received")
        self.assertContains(fragment, 'id="rr-vote-progress"')
        self.assertNotContains(fragment, "<!DOCTYPE html>")
        recovery = self.client.post(reverse(
            "sessions:teacher_recovery_code", args=[self.session.join_code, turn.player.participant_id]
        ))
        new_browser = Client()
        self.assertRedirects(new_browser.post(self.shared("join_session"), {
            "action": "recover", "recovery_code": recovery.context["recovery_code"],
        }), self.url("student"))
        self.assertContains(new_browser.get(self.url("student")), "My response")

    def test_duplicate_and_self_votes_are_rejected_and_tie_rolls_back(self):
        team = self.setup_game(3)
        turn = self.current(team)
        first, second = team.players.exclude(pk=turn.player_id)
        self.roll(turn)
        self.answer(turn)
        self.send(turn.player, turn, "approve")
        self.assertFalse(turn.votes.exists())
        self.send(first, turn, "approve")
        self.send(first, turn, "reject")
        self.assertTrue(Vote.objects.get(turn=turn, reviewer=first).approved)
        turn.refresh_from_db()
        self.assertEqual(turn.phase, Turn.Phase.REVIEW)
        self.send(second, turn, "reject")
        self.send(second, turn, "approve")
        turn.refresh_from_db()
        self.assertEqual((turn.outcome, turn.final_position, turn.player.position), ("rejected", 0, 0))
        self.assertEqual(team.turns.count(), 2)
        self.assertEqual(turn.votes.count(), 2)

    def test_majority_waits_for_every_review_and_confirms_effect(self):
        team = self.setup_game(4, 4)
        turn = self.current(team)
        first, second, third = team.players.exclude(pk=turn.player_id)
        self.roll(turn)
        self.answer(turn)
        self.send(first, turn, "approve")
        self.send(second, turn, "approve")
        turn.refresh_from_db()
        self.assertEqual(turn.phase, Turn.Phase.REVIEW)
        self.send(third, turn, "reject")
        turn.refresh_from_db()
        self.assertEqual((turn.outcome, turn.final_position), ("approved", 6))
        self.assertTrue(Event.objects.filter(turn=turn, kind="effect").exists())
        response = self.browsers[first.participant_id].get(self.url("student"))
        self.assertContains(response, f"{turn.player} advances 2 spaces!")
        self.assertContains(response, 'data-outcome-notice="advance"')
        monitor = self.client.get(self.url("monitor"))
        self.assertContains(monitor, f"Latest answer · {turn.player}")
        self.assertContains(monitor, "My response")
        self.assertContains(monitor, "Space 6")
        self.assertContains(monitor, "Team details")

    def test_setback_popup_shows_the_effect_distance(self):
        team = self.setup_game(2)
        turn = self.current(team)
        Player.objects.filter(pk=turn.player_id).update(position=13)
        Turn.objects.filter(pk=turn.pk).update(start=13)
        self.roll(turn)
        self.answer(turn)
        self.review(turn, [True])
        response = self.browsers[turn.player.participant_id].get(self.url("student"))
        self.assertContains(response, f"{turn.player} moves back 3 spaces!")
        self.assertContains(response, 'data-outcome-notice="setback"')

    def test_teacher_rejection_does_not_award_movement_or_reuse_challenge(self):
        team = self.setup_game(2)
        turn = self.current(team)
        self.roll(turn)
        self.answer(turn)
        self.teacher_action(turn, "reject")
        turn.refresh_from_db()
        self.assertEqual((turn.outcome, turn.final_position), ("rejected", 0))
        self.teacher_action(self.current(team), "skip")
        next_turn = self.current(team)
        self.assertEqual(next_turn.player_id, turn.player_id)
        self.roll(next_turn)
        self.assertNotEqual(next_turn.challenge["key"], turn.challenge["key"])

    def test_teacher_report_and_csv_include_saved_turns_and_are_owner_only(self):
        team = self.setup_game(3)
        turn = self.current(team)
        self.roll(turn)
        self.send(turn.player, turn, "answer", answer="=1+2\nWritten practice")
        self.review(turn, [True, True])
        self.client.post(self.url("monitor"), {"action": "end"})
        report = self.shared("teacher_session_report")
        export = self.url("export_reports")
        summary = self.client.get(report)
        self.assertContains(summary, "Resolved turn outcomes")
        self.assertContains(summary, "Written practice")
        self.assertContains(summary, export)
        self.assertEqual(dict(summary.context["analytics"]["metrics"])["Peer votes"], 2)
        download = self.client.get(export)
        self.assertEqual(download["Content-Type"], "text/csv; charset=utf-8")
        rows = list(csv.DictReader(StringIO(download.content.decode("utf-8-sig"))))
        saved = next(row for row in rows if row["Written response"])
        self.assertEqual(saved["Written response"], "'=1+2\nWritten practice")
        self.assertEqual((saved["Outcome"], saved["Approvals"], saved["Final space"]), ("Approved", "2", "6"))
        self.assertEqual(saved["Special effect"], "Advance")
        self.assertEqual({row["Student"] for row in rows}, {str(player) for player in team.players.all()})
        self.assertEqual(self.browsers[turn.player.participant_id].get(export).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(report).status_code, 404)
        self.assertEqual(self.client.get(export).status_code, 404)

    def test_lobby_export_includes_unassigned_students(self):
        self.join(1)
        download = self.client.get(self.url("export_reports"))
        row, = csv.DictReader(StringIO(download.content.decode("utf-8-sig")))
        self.assertEqual((row["Student"], row["Team"], row["Turn"]), ("Student 0", "Not assigned", ""))

    def test_board_effects_are_single_step_and_bounded(self):
        config = self.run.configuration
        for start, end in [(4, 6), (7, 3), (10, 16), (17, 14), (20, 22), (24, 18), (27, 23), (30, 30)]:
            with self.subTest(start=start):
                self.assertEqual(effect_for(config, start)[0], end)
        config["spaces"]["4"]["effect"] = 6  # 4 lands on shortcut 10, but must not chain.
        self.assertEqual(effect_for(config, 4)[0], 10)
        config["spaces"]["4"]["effect"] = 99
        self.assertEqual(effect_for(config, 4)[0], 30)

    def test_skip_penalty_consumes_exactly_one_personal_turn(self):
        team = self.setup_game(2)
        turn = self.current(team)
        Player.objects.filter(pk=turn.player_id).update(position=9)
        Turn.objects.filter(pk=turn.pk).update(start=9)
        self.roll(turn)
        self.answer(turn)
        self.review(turn, [True])
        self.assertTrue(turn.player.skip_next)
        response = self.browsers[turn.player.participant_id].get(self.url("student"))
        self.assertContains(response, f"{turn.player} skips their next turn!")
        self.assertContains(response, 'data-outcome-notice="skip"')
        peer_turn = self.current(team)
        self.assertNotEqual(peer_turn.player_id, turn.player_id)
        self.teacher_action(peer_turn, "skip")
        next_turn = self.current(team)
        self.assertEqual(next_turn.player_id, peer_turn.player_id)
        self.assertFalse(Player.objects.get(pk=turn.player_id).skip_next)
        penalty = team.turns.get(number=3)
        self.assertEqual((penalty.outcome, penalty.player_id), ("skipped", turn.player_id))
        self.teacher_action(next_turn, "skip")
        self.assertEqual(self.current(team).player_id, turn.player_id)

    def test_victory_teacher_override_and_end(self):
        team = self.setup_game(6)
        second = self.run.teams.last()
        turn = self.current(team)
        Player.objects.filter(pk=turn.player_id).update(position=29)
        Turn.objects.filter(pk=turn.pk).update(start=29)
        self.roll(turn, 6)
        self.assertEqual(turn.destination, 30)
        self.teacher_action(turn, "approve")  # No answer yet.
        self.assertIsNone(team_winner(team))
        self.answer(turn)
        self.teacher_action(turn, "approve")
        self.teacher_action(turn, "reject")
        self.assertEqual(team_winner(team), turn.player_id)
        self.assertContains(self.browsers[turn.player.participant_id].get(self.url("student")), f"{turn.player} wins!")
        self.assertIsNone(team_winner(second))
        self.assertEqual(self.current(second).phase, Turn.Phase.ROLL)
        self.assertContains(self.client.get(self.url("team_detail", team.pk)), "Turn history")
        self.assertTrue(team.events.filter(kind="teacher").exists())
        self.client.post(self.url("monitor"), {"action": "end"})
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, GameSession.Status.ENDED)
        self.assertTrue(second.events.filter(message="Teacher ended the session.").exists())
        next_turn = self.current(second)
        self.roll(next_turn)
        self.assertIsNone(next_turn.dice)


def team_winner(team):
    team.refresh_from_db()
    return team.winner_id
