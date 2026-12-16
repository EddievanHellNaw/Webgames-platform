import csv
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from games.models import GameTemplate
from sessions.models import GameSession

from . import effects, services
from .models import BoardTemplate, GameplayMode, HeistCrewMember, HeistFeature, VocabularyActivity, VocabularyChallenge, WordHeistRun
from .rules import GameError

Phase = services.Phase


class ClassroomTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user("heist-teacher")
        cls.game = GameTemplate.objects.get(code="WORD_HEIST")
        call_command("seed_word_heist", stdout=StringIO())
        cls.activity = VocabularyActivity.objects.get(level="English 1")
        cls.board = BoardTemplate.objects.get(name="The Royal Vault")

    def setUp(self):
        self.client.force_login(self.owner)
        self.setup_url = reverse("sessions:create_session", args=[self.game.pk])
        self.selection = {"level": self.activity.level, "activity": self.activity.pk, "board": self.board.pk}

    def create(self):
        self.client.post(self.setup_url, self.selection)
        self.session = GameSession.objects.get()
        self.run = self.session.word_heist_run

    def url(self, name, *args):
        return reverse(f"word_heist:{name}", args=[self.session.join_code, *args])

    def shared(self, name):
        return reverse(f"sessions:{name}", args=[self.session.join_code])

    def join(self, count):
        self.guests = {}
        for index in range(count):
            browser = Client()
            joined = browser.post(self.shared("join_session"), {"display_name": f"Student {index}"})
            self.assertRedirects(joined, self.shared("student_waiting_room"))
            self.guests[browser.session["participant_id"]] = browser

    def teams(self, action, **data):
        return self.client.post(self.url("teams"), {"action": action, **data})

    def start(self, students=2, size=2):
        self.create()
        self.join(students)
        self.teams("distribute", size=size)
        self.assertRedirects(self.teams("start"), self.url("monitor"))
        return self.run.matches.first()

    def act(self, turn, action, *, participant=None, **data):
        browser = self.guests[participant or turn.member.participant_id]
        result = browser.post(self.url("student"), {"turn": turn.pk, "action": action, **data})
        self.assertRedirects(result, self.url("student"), fetch_redirect_response=False)
        turn.refresh_from_db()

    def roll(self, turn, value=6):
        with patch("word_heist.services.randbelow", return_value=value - 1) as roller:
            self.act(turn, "roll")
        roller.assert_called_once_with(6)
        self.assertEqual(turn.dice, value)

    def commit_move(self, turn, target):
        self.roll(turn)
        self.act(turn, "select", destination=target)
        self.assertEqual(turn.phase, Phase.ANSWER)

    def correct(self, turn):
        self.act(turn, "answer", answer=turn.challenge["answers"][0])
        self.assertTrue(turn.correct)

    def intervene(self, turn, action, browser=None):
        browser = browser or self.client
        return browser.post(self.url("monitor"), {"match": turn.match_id, "turn": turn.pk, "action": action})

    def test_registration_create_review_and_roster(self):
        self.assertTrue(self.game.is_active)
        self.assertContains(self.client.get(reverse("games:teacher_dashboard")), "Word Heist")
        self.assertContains(self.client.get(self.setup_url), "English 4")
        self.assertContains(self.client.get(self.setup_url, self.selection), "The Royal Vault")
        self.client.post(self.setup_url, {**self.selection, "level": "English 4"})
        self.assertFalse(GameSession.objects.exists())
        self.create()
        self.assertContains(self.client.get(self.shared("teacher_lobby")), "Configure Matches")
        self.assertEqual(self.client.get(self.shared("session_qr_code")).status_code, 200)
        self.join(7)
        self.assertContains(self.client.get(self.url("teams")), "Student 6")
        self.teams("distribute", size=2)
        self.assertEqual(self.run.matches.count(), 2)
        self.assertEqual(HeistCrewMember.objects.filter(crew__match__run=self.run).count(), 7)
        self.assertEqual(sorted(crew.members.count() for match in self.run.matches.all() for crew in match.crews.all()), [1, 2, 2, 2])

    def test_manual_move_and_start_validation(self):
        self.create()
        self.join(3)
        self.teams("distribute", size=2)
        first, second = self.run.matches.get().crews.all()
        self.teams("move", participant=second.members.get().participant_id, crew=first.pk)
        self.assertEqual(first.members.count(), 3)
        self.assertRedirects(self.teams("start"), self.url("teams"), fetch_redirect_response=False)
        self.assertContains(self.client.get(self.url("teams")), "nonempty crews")
        self.teams("move", participant=first.members.first().participant_id, crew=second.pk)
        newcomer = Client()
        newcomer.post(self.shared("join_session"), {"display_name": "Late arrival"})
        self.assertRedirects(self.teams("start"), self.url("teams"), fetch_redirect_response=False)
        self.assertContains(self.client.get(self.url("teams")), "Assign every student")
        self.teams("move", participant=newcomer.session["participant_id"], crew=second.pk)
        self.assertRedirects(self.teams("start"), self.url("monitor"))
        self.teams("move", participant=first.members.first().participant_id, crew=second.pk)
        self.assertEqual(first.members.count(), 2)
        self.assertContains(Client().post(self.shared("join_session"), {"display_name": "Too late"}), "already started")

    def test_move_validation_reveal_visibility_and_reload(self):
        match = self.start(students=4, size=2)
        turn = match.turns.get()
        opponent = match.crews.last().members.first().participant_id
        teammate = turn.crew.members.exclude(pk=turn.member_id).get().participant_id
        self.act(turn, "roll", participant=teammate)
        self.assertEqual(turn.phase, Phase.ROLL)
        self.roll(turn, 3)
        for target in ["-1,0", "1,10", "2,1", "1,4", "1,0", "bad"]:
            self.act(turn, "select", destination=target)
            self.assertEqual(turn.phase, Phase.DESTINATION)
        self.act(turn, "select", destination="0,0")
        prompt = turn.challenge["prompt"]
        self.assertEqual(turn.challenge["category"], "Vocabulary Recognition")
        self.assertEqual(turn.distance, 1)
        for participant in [turn.member.participant_id, teammate, opponent]:
            page = self.guests[participant].get(self.url("student"))
            if participant == opponent:
                self.assertNotContains(page, prompt)
            else:
                self.assertContains(page, prompt)
                self.assertNotContains(page, turn.challenge["explanation"])
            if participant != turn.member.participant_id:
                self.assertNotContains(page, "Submit answer")
        self.act(turn, "select", destination="1,3")
        self.act(turn, "roll")
        self.assertEqual(turn.destination, [0, 0])
        self.assertEqual(turn.dice, 3)
        self.assertEqual(turn.challenge["prompt"], prompt)
        self.correct(turn)
        self.act(turn, "answer", answer="duplicate")
        self.assertEqual(turn.answer, turn.challenge["answers"][0])
        self.assertEqual(match.turns.count(), 2)
        self.assertRedirects(self.guests[opponent].get(self.shared("student_waiting_room")), self.url("student"))

    def test_wrong_answer_dispute_and_crew_rotation(self):
        match = self.start(students=3)
        first = match.turns.get()
        self.commit_move(first, "1,2")
        self.assertEqual(first.challenge["category"], "Vocabulary Recall")
        self.act(first, "answer", answer="not accepted")
        self.assertEqual(first.phase, Phase.RESOLVING)
        self.assertFalse(first.correct)
        self.assertEqual(first.crew.position, first.start)
        self.assertFalse(match.treasures.filter(owner__isnull=False).exists())
        self.act(first, "dispute")
        self.act(first, "continue")
        self.assertEqual(first.phase, Phase.RESOLVING)
        self.assertEqual(self.intervene(first, "approve", self.guests[first.member.participant_id]).status_code, 302)
        first.refresh_from_db()
        self.assertFalse(first.correct)
        self.intervene(first, "approve")
        first.refresh_from_db()
        self.assertEqual(first.final, [1, 2])
        self.assertTrue(first.teacher_override)
        second = match.turns.first()
        self.assertNotEqual(second.crew_id, first.crew_id)
        self.intervene(second, "skip")
        third = match.turns.first()
        self.assertEqual(third.crew_id, first.crew_id)
        self.assertNotEqual(third.member_id, first.member_id)
        self.assertEqual(match.events.count(), 3)
        self.assertContains(self.client.get(self.url("match_detail", match.pk)), "Teacher accepted answer")
        self.intervene(first, "approve")
        self.assertEqual(match.turns.count(), 3)

    @patch("word_heist.services.random.sample", return_value=[(0, 5), (2, 7), (4, 4), (7, 3), (9, 2)])
    def test_treasure_pass_capture_once_victory_and_independent_match(self, _sample):
        match = self.start(students=4, size=1)
        other = self.run.matches.last()
        ravens = match.crews.first()
        route = ["0,0", "0,6", "0,5", "4,5", "4,4", "7,4", "7,3"]
        for target in route:
            turn = match.turns.first()
            self.commit_move(turn, target)
            self.correct(turn)
            if target == "0,6":
                self.assertEqual(ravens.loot.count(), 0)  # Passed through F1.
            if target == "0,5":
                self.assertEqual(ravens.loot.count(), 1)
                # The rival can land on F1 but cannot recapture its crown.
                rival = match.turns.first()
                rival.crew.position = [0, 9]
                rival.crew.save(update_fields=["position"])
                rival.start = [0, 9]
                rival.save(update_fields=["start"])
                self.commit_move(rival, "0,5")
                self.correct(rival)
                self.assertEqual(rival.crew.loot.count(), 0)
            elif target != route[-1]:
                self.intervene(match.turns.first(), "skip")
        match.refresh_from_db()
        self.assertEqual(match.winner, ravens)
        monitor = self.client.get(self.url("monitor"), HTTP_HX_REQUEST="true")
        self.assertContains(monitor, "Crimson Ravens captured a crown", count=3)
        self.assertContains(monitor, f'data-wh-celebration="winner-{match.pk}"')
        browser = self.guests[turn.member.participant_id]
        student = browser.get(self.url("student"))
        self.assertContains(student, 'data-wh-path="E8 D8"')
        self.assertContains(student, f'data-wh-celebration="winner-{match.pk}"')
        self.assertEqual(ravens.loot.count(), 3)
        self.assertEqual(other.treasures.filter(owner=None).count(), 5)
        self.assertEqual(other.turns.get().phase, Phase.ROLL)
        self.intervene(other.turns.get(), "end_match")
        other.refresh_from_db()
        self.assertIsNotNone(other.completed_at)
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, GameSession.Status.ACTIVE)
        self.client.post(self.url("monitor"), {"action": "end"})
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, GameSession.Status.ENDED)

    def test_seed_is_idempotent_and_session_content_is_frozen(self):
        call_command("seed_word_heist", stdout=StringIO())
        self.assertEqual(BoardTemplate.objects.count(), 1)
        self.assertEqual(VocabularyChallenge.objects.count(), 48)
        self.assertEqual(set(self.activity.challenges.values_list("category_id", flat=True)), {
            self.activity.vertical_id, self.activity.horizontal_id,
        })
        affix = VocabularyActivity.objects.get(level="English 4")
        self.assertEqual(services.snapshot(affix, self.board)["board"], self.board.name)
        match = self.start()
        original_title = self.run.configuration["activity"]
        VocabularyActivity.objects.filter(pk=self.activity.pk).update(title="Edited")
        self.board.treasures.all().delete()
        self.assertContains(self.client.get(self.url("monitor")), original_title)
        self.assertEqual(match.treasures.count(), 5)

    def test_bank_uses_fresh_challenges_and_reuses_when_exhausted(self):
        self.activity.challenges.filter(category=self.activity.horizontal).exclude(
            pk__in=list(self.activity.challenges.filter(category=self.activity.horizontal).values_list("pk", flat=True)[:2]),
        ).update(is_active=False)
        match = self.start()
        ids = []
        for target in ("1,1", "1,0", "1,1"):
            turn = match.turns.first()
            self.commit_move(turn, target)
            ids.append(turn.challenge["id"])
            self.correct(turn)
            self.intervene(match.turns.first(), "skip")
        self.assertNotEqual(ids[0], ids[1])
        self.assertIn(ids[2], ids[:2])

    @patch("word_heist.services.random.sample", return_value=[(0, 5), (2, 7), (4, 4), (7, 3), (9, 2)])
    def test_wrong_answer_cannot_capture_a_crown_or_act_in_another_match(self, _sample):
        match = self.start(students=4, size=1)
        other = self.run.matches.last()
        outsider = other.turns.get().member.participant_id
        start = match.turns.get()
        self.act(start, "roll", participant=outsider)
        self.assertEqual(start.phase, Phase.ROLL)
        self.commit_move(start, "0,0")
        self.correct(start)
        self.intervene(match.turns.first(), "skip")
        landing = match.turns.first()
        self.commit_move(landing, "0,5")
        self.assertNotContains(self.guests[outsider].get(self.url("student")), landing.challenge["prompt"])
        self.act(landing, "answer", answer="definitely not an accepted answer")
        self.act(landing, "continue")
        self.assertEqual(landing.phase, Phase.COMPLETED)
        self.assertEqual(landing.final, [0, 0])
        self.assertIsNone(match.treasures.get(row=0, column=5).owner_id)
        self.assertEqual(match.turns.first().crew.side, 1)

    def test_true_false_and_normalized_alternatives(self):
        self.activity.challenges.all().update(is_active=False)
        VocabularyChallenge.objects.create(
            activity=self.activity, category=self.activity.vertical, format=VocabularyChallenge.Format.BOOLEAN,
            prompt="A butcher sells meat.", accepted_answers=["True"],
        )
        VocabularyChallenge.objects.create(
            activity=self.activity, category=self.activity.horizontal, format=VocabularyChallenge.Format.SHORT,
            prompt="What do cows produce?", accepted_answers=["milk", "cow's milk"],
        )
        match = self.start()
        turn = match.turns.first()
        self.commit_move(turn, "0,0")
        self.assertEqual(turn.challenge["options"], ["True", "False"])
        self.act(turn, "answer", answer=" TRUE ")
        self.assertTrue(turn.correct)
        next_turn = match.turns.first()
        self.commit_move(next_turn, "8,8")
        self.act(next_turn, "answer", answer=" Cow's    MILK ")
        self.assertTrue(next_turn.correct)

    def test_mode_selection_disables_features_and_seeds_idempotently(self):
        call_command("seed_word_heist", stdout=StringIO())
        self.assertEqual(HeistFeature.objects.count(), 9)
        self.assertEqual(self.board.special_spaces.count(), 19)
        self.assertContains(self.client.get(self.setup_url, self.selection), "Gameplay Mode")
        self.client.post(self.setup_url, {**self.selection, "mode": GameplayMode.FIXED,
                                        "disabled": sorted(effects.GLOBAL)})
        self.assertFalse(GameSession.objects.exists())
        self.selection.update(mode=GameplayMode.FIXED, disabled=[effects.LOCKDOWN])
        self.create()
        self.assertNotIn("1,2", self.run.configuration["spaces"])
        self.assertEqual(self.run.configuration["mode"], GameplayMode.FIXED)

    def test_fixed_lockdown_counts_failed_and_skipped_turns_per_crew(self):
        self.selection["mode"] = GameplayMode.FIXED
        match = self.start(students=4, size=1)
        other = self.run.matches.last()
        trigger = match.turns.first()
        page = self.guests[trigger.member.participant_id].get(self.url("student"))
        self.assertContains(page, "Security Lockdown")
        self.commit_move(trigger, "1,3")  # Passes the event at 1,2.
        self.correct(trigger)
        self.assertFalse(match.events.filter(code="GLOBAL_EVENT_ACTIVATED").exists())
        self.intervene(match.turns.first(), "skip")
        trigger = match.turns.first()
        self.commit_move(trigger, "1,2")
        self.act(trigger, "answer", answer="wrong")
        self.act(trigger, "continue")
        self.assertFalse(match.events.filter(code="GLOBAL_EVENT_ACTIVATED").exists())
        self.intervene(match.turns.first(), "skip")
        trigger = match.turns.first()
        self.commit_move(trigger, "1,2")
        self.correct(trigger)
        match.refresh_from_db()
        self.assertEqual(effects.active(match)["remaining"], [2, 2])
        other.refresh_from_db()
        self.assertFalse(effects.active(other))
        fox = match.turns.first()
        self.roll(fox, 5)
        self.assertEqual((fox.dice, fox.allowance), (5, 2))
        self.act(fox, "select", destination="8,6")
        self.assertEqual(fox.phase, Phase.DESTINATION)
        self.act(fox, "select", destination="8,7")
        self.correct(fox)  # The blackout space is blocked by lockdown.
        match.refresh_from_db()
        self.assertEqual(effects.active(match)["remaining"], [2, 1])
        self.assertNotIn("8,7", match.special_state["consumed"])
        for _ in range(3):
            self.intervene(match.turns.first(), "skip")
        match.refresh_from_db()
        self.assertFalse(effects.active(match))
        self.assertEqual(match.events.filter(code="GLOBAL_EVENT_EXPIRED").count(), 1)
        restored = match.turns.first()
        self.roll(restored, 5)
        self.assertEqual(restored.allowance, 5)

    def test_mystery_draw_is_hidden_until_success_and_shared_with_both_crews(self):
        self.selection.update(mode=GameplayMode.MYSTERY, disabled=sorted(effects.GLOBAL - {effects.FORTUNE}))
        match = self.start()
        turn = match.turns.first()
        self.commit_move(turn, "1,2")
        for guest in self.guests.values():
            self.assertNotContains(guest.get(self.url("student")), "Fortune")
        self.correct(turn)
        for guest in self.guests.values():
            self.assertContains(guest.get(self.url("student")), "Fortune")
        self.assertEqual(match.events.filter(code="MYSTERY_EVENT_DRAWN").count(), 1)
        next_turn = match.turns.first()
        with patch("word_heist.services.randbelow", side_effect=[1, 4]):
            self.act(next_turn, "roll")
        self.assertEqual((next_turn.dice_results, next_turn.dice), ([2, 5], 5))
        self.intervene(next_turn, "cancel_effect")
        self.intervene(next_turn, "disable_spaces")
        match.refresh_from_db()
        self.assertFalse(effects.active(match))
        self.assertTrue(match.special_state["disabled"])

    def test_inside_information_is_private_and_consumed_on_commit(self):
        self.selection["mode"] = GameplayMode.SUPPLY
        match = self.start()
        initial = match.turns.first()
        self.commit_move(initial, "1,2")
        self.correct(initial)
        self.intervene(match.turns.first(), "skip")
        turn = match.turns.first()
        mine = self.guests[turn.member.participant_id]
        other = next(browser for browser in self.guests.values() if browser is not mine)
        self.assertContains(mine.get(self.url("student")), 'data-wh-event-card="feature-')
        self.assertNotContains(other.get(self.url("student")), 'data-wh-event-card="feature-')
        self.roll(turn)
        self.act(turn, "select", destination="1,3", category="vertical")
        self.assertEqual(turn.challenge["category"], "Vocabulary Recognition")
        self.assertEqual(turn.distance, 1)
        self.act(turn, "select", destination="1,4", category="horizontal")
        self.assertEqual(turn.destination, [1, 3])
        match.refresh_from_db()
        self.assertEqual(effects.inventory(match, turn.crew.side)[effects.INSIDE], 0)

    def test_skeleton_key_decline_retry_and_replay(self):
        self.selection["mode"] = GameplayMode.SUPPLY
        match = self.start()
        self.intervene(match.turns.first(), "skip")
        collect = match.turns.first()
        self.commit_move(collect, "8,7")
        self.correct(collect)
        self.intervene(match.turns.first(), "skip")
        turn = match.turns.first()
        self.commit_move(turn, "8,6")
        self.act(turn, "answer", answer="wrong")
        self.assertEqual(turn.phase, Phase.RETRY)
        self.act(turn, "continue")
        match.refresh_from_db()
        self.assertEqual(effects.inventory(match, turn.crew.side)[effects.KEY], 1)
        self.intervene(match.turns.first(), "skip")
        retry = match.turns.first()
        self.commit_move(retry, "8,6")
        original = retry.challenge
        self.act(retry, "answer", answer="wrong")
        opponent = next(pid for pid in self.guests if pid != retry.member.participant_id)
        self.act(retry, "retry", participant=opponent)
        self.assertEqual(retry.phase, Phase.RETRY)
        self.act(retry, "retry")
        self.assertNotEqual(retry.challenge["id"], original["id"])
        self.assertEqual(retry.challenge["category"], original["category"])
        self.assertEqual(retry.destination, [8, 6])
        detail = self.client.get(self.url("match_detail", match.pk))
        self.assertContains(detail, f"Retry awaiting an answer: {retry.challenge['prompt']}")
        self.assertContains(detail, "Submitted: wrong · Incorrect")
        self.act(retry, "answer", answer="stale submission")
        self.assertEqual(retry.phase, Phase.ANSWER)
        self.act(retry, "answer", answer=retry.challenge["answers"][0], attempt=2)
        self.assertEqual(retry.final, [8, 6])
        self.assertEqual([attempt["correct"] for attempt in retry.attempts], [False, True])
        match.refresh_from_db()
        self.assertEqual(effects.inventory(match, retry.crew.side)[effects.KEY], 0)

    def position_turn(self, turn, point):
        turn.start = point
        turn.save(update_fields=["start"])
        turn.crew.position = point
        turn.crew.save(update_fields=["position"])

    def test_blackout_and_cipher_apply_to_actual_moves_and_activity_categories(self):
        self.selection.update(mode=GameplayMode.FIXED)
        match = self.start()
        first = match.turns.first()
        self.position_turn(first, [3, 0])
        self.commit_move(first, "3,3")
        self.correct(first)
        fox = match.turns.first()
        self.roll(fox, 2)
        self.act(fox, "select", destination="8,8")
        self.assertEqual(fox.challenge["category"], "Vocabulary Recognition")
        self.correct(fox)
        for _ in range(3):
            self.intervene(match.turns.first(), "skip")
        fox = match.turns.first()
        self.commit_move(fox, "8,7")
        self.correct(fox)
        next_turn = match.turns.first()
        self.roll(next_turn, 4)
        self.assertEqual(next_turn.allowance, 6)
        self.act(next_turn, "select", destination="3,9")
        self.assertEqual(next_turn.distance, 6)

    def test_transfer_relocates_only_an_unclaimed_crown_to_an_empty_square(self):
        self.selection["mode"] = GameplayMode.FIXED
        match = self.start()
        turn = match.turns.first()
        claimed = match.treasures.first()
        claimed.owner = turn.crew
        claimed.save(update_fields=["owner"])
        previous = (claimed.row, claimed.column)
        self.position_turn(turn, [5, 0])
        self.commit_move(turn, "5,1")
        self.correct(turn)
        moved = match.treasures.exclude(origin=None).get()
        self.assertIsNone(moved.owner)
        self.assertNotIn(f"{moved.row},{moved.column}", self.run.configuration["spaces"])
        self.assertNotIn([moved.row, moved.column], [*self.run.configuration["starts"], [5, 1], [8, 9]])
        self.assertNotEqual([moved.row, moved.column], moved.origin)
        claimed.refresh_from_db()
        self.assertEqual((claimed.row, claimed.column), previous)
        self.assertEqual(match.treasures.count(), 5)
        self.assertEqual(match.events.filter(code="TREASURE_RELOCATED").count(), 1)

    def test_matches_sample_independent_crown_layouts(self):
        self.selection["mode"] = GameplayMode.FIXED
        with patch("word_heist.services.random.sample",
                   side_effect=[[(0, col) for col in range(5)], [(9, col) for col in range(5)]]) as sample:
            first = self.start(students=4, size=1)
        second = self.run.matches.last()
        self.assertEqual(set(first.treasures.values_list("row", flat=True)), {0})
        self.assertEqual(set(second.treasures.values_list("row", flat=True)), {9})
        candidates, count = sample.call_args.args
        self.assertEqual(count, 5)
        self.assertNotIn((5, 5), candidates)
        self.assertNotIn((1, 0), candidates)

    def test_reporting_keeps_attempts_separate_and_requires_session_owner(self):
        match = self.start(students=3)
        turn = match.turns.first()
        turn.attempts = [
            {"challenge": {"category": "Vocabulary", "prompt": "Name a fruit."},
             "answer": "=1+1", "correct": False},
            {"challenge": {"category": "Vocabulary", "prompt": "Name another fruit."},
             "answer": "apple", "correct": True},
        ]
        turn.save(update_fields=["attempts"])
        report = self.client.get(self.shared("teacher_session_report"))
        self.assertEqual(dict(report.context["analytics"]["metrics"])["Answer attempts"], 2)
        self.assertContains(report, "Correct attempts by category")
        download = self.client.get(self.url("export_reports"))
        self.assertEqual(download["Content-Type"], "text/csv; charset=utf-8")
        rows = list(csv.DictReader(StringIO(download.content.decode("utf-8-sig"))))
        attempts = [row for row in rows if row["Attempt"]]
        self.assertEqual([(row["Answer"], row["Correct"]) for row in attempts],
                         [("'=1+1", "No"), ("apple", "Yes")])
        self.assertEqual(len(rows), 4)  # Two attempts and two classmates without turns.
        self.client.force_login(get_user_model().objects.create_user("other-heist-teacher"))
        self.assertEqual(self.client.get(self.url("export_reports")).status_code, 404)
        self.assertEqual(self.client.get(self.shared("teacher_session_report")).status_code, 404)

    def test_crown_shuffle_moves_unclaimed_crowns_and_preserves_score(self):
        self.selection["mode"] = GameplayMode.FIXED
        match = self.start()
        turn = match.turns.first()
        before = set(match.treasures.values_list("row", "column"))
        claimed = match.treasures.first()
        claimed.owner = turn.crew
        claimed.save(update_fields=["owner"])
        self.position_turn(turn, [5, 0])
        self.commit_move(turn, "5,5")
        self.correct(turn)
        after = set(match.treasures.values_list("row", "column"))
        self.assertEqual(before & after, {(claimed.row, claimed.column)})
        self.assertEqual(len(after), 5)
        self.assertEqual(turn.crew.loot.count(), 1)
        monitor = self.client.get(self.url("monitor"))
        self.assertEqual(monitor.context["dominion"]["scores"][0]["crowns"], 1)
        self.assertContains(monitor, "All unclaimed crowns moved to new squares.")

    def test_escape_swaps_crews_without_activating_a_landing_zone(self):
        self.selection["mode"] = GameplayMode.FIXED
        match = self.start()
        turn = match.turns.first()
        rival = match.crews.last()
        rival.position = [8, 7]
        rival.save(update_fields=["position"])
        self.position_turn(turn, [4, 6])
        self.commit_move(turn, "4,8")
        self.correct(turn)
        match.refresh_from_db()
        turn.crew.refresh_from_db()
        rival.refresh_from_db()
        self.assertEqual((turn.crew.position, rival.position), ([8, 7], [4, 8]))
        self.assertEqual(set(match.special_state["consumed"]), {"4,8"})
        self.assertFalse(effects.active(match))
        self.assertFalse(match.treasures.filter(owner__isnull=False).exists())

    def test_unavailable_escape_leaves_the_space_unconsumed(self):
        self.selection["mode"] = GameplayMode.FIXED
        match = self.start()
        turn = match.turns.first()
        rival = match.crews.last()
        rival.position = [4, 8]
        rival.save(update_fields=["position"])
        self.position_turn(turn, [4, 6])
        self.commit_move(turn, "4,8")
        self.correct(turn)
        match.refresh_from_db()
        self.assertFalse(match.special_state.get("consumed"))
        self.assertTrue(match.events.filter(code="GLOBAL_EVENT_UNAVAILABLE").exists())
        next_turn = match.turns.first()
        self.assertEqual(next_turn.start, [4, 8])

    def test_failed_skeleton_key_retry_ends_turn_even_with_another_key(self):
        self.selection["mode"] = GameplayMode.SUPPLY
        match = self.start()
        self.intervene(match.turns.first(), "skip")
        for target in ("8,7", "6,7", "6,6"):
            turn = match.turns.first()
            self.commit_move(turn, target)
            self.correct(turn)
            self.intervene(match.turns.first(), "skip")
        turn = match.turns.first()
        self.commit_move(turn, "6,5")
        self.act(turn, "answer", answer="wrong")
        self.act(turn, "retry")
        self.act(turn, "answer", answer="wrong again", attempt=2)
        self.assertEqual(turn.phase, Phase.COMPLETED)
        self.assertEqual(turn.final, [6, 6])
        self.assertEqual([attempt["correct"] for attempt in turn.attempts], [False, False])
        self.act(turn, "retry")
        match.refresh_from_db()
        self.assertEqual(effects.inventory(match, turn.crew.side)[effects.KEY], 1)


class SimultaneousActionTests(TransactionTestCase):
    def test_two_roll_requests_only_advance_once(self):
        if connection.vendor == "sqlite" and connection.creation.is_in_memory_db(connection.settings_dict["NAME"]):
            self.skipTest("Use a file-backed SQLite test database to exercise writer waiting.")
        call_command("seed_word_heist", stdout=StringIO())
        game, _ = GameTemplate.objects.get_or_create(code="WORD_HEIST", defaults={"title": "Word Heist"})
        owner = get_user_model().objects.create_user("concurrent-heist")
        session = GameSession.objects.create(teacher=owner, game_template=game)
        config = services.snapshot(VocabularyActivity.objects.first(), BoardTemplate.objects.get())
        run = WordHeistRun.objects.create(session=session, configuration=config)
        for name in ("A", "B"):
            session.participants.create(display_name=name)
        services.distribute(run, 1)
        services.start(run)
        match = run.matches.get()
        turn = match.turns.get()
        barrier = Barrier(2)

        def attempt():
            try:
                barrier.wait(timeout=5)
                services.play(match.pk, turn.pk, "roll", participant_id=turn.member.participant_id)
            except GameError:
                return False
            finally:
                connections.close_all()
            return True

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: attempt(), range(2))), [False, True])
        turn.refresh_from_db()
        self.assertEqual(turn.phase, Phase.DESTINATION)
        self.assertIn(turn.dice, range(1, 7))
        self.assertEqual(match.turns.count(), 1)
