from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from games.models import GameTemplate
from sessions.models import GameSession, Participant
from .models import Exhibition, Exhibit, ReportQuestion, TreasureHuntRun, TreasureHuntReport
from .views import _csv_safe


class TreasureHuntFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = get_user_model().objects.create_user(
            username="museum_teacher", password="safe-test-password"
        )
        cls.other_teacher = get_user_model().objects.create_user(
            username="other_teacher", password="safe-test-password"
        )
        cls.game = GameTemplate.objects.create(
            title="Treasure Hunt", code=GameTemplate.GameCode.TREASURE_HUNT, is_active=True
        )
        cls.exhibition = Exhibition.objects.create(slug="test-gallery", title="Test Gallery")
        Exhibit.objects.create(exhibition=cls.exhibition, slug="test-job", title="Test Job")
        cls.question = ReportQuestion.objects.create(
            exhibition=cls.exhibition, code="test_question", prompt="What is the job?", required=True
        )
        cls.session = GameSession.objects.create(
            teacher=cls.teacher, game_template=cls.game, title="Test museum",
            status=GameSession.Status.ACTIVE, current_step="museum_gallery",
        )
        cls.treasure_run = TreasureHuntRun.objects.create(
            game_session=cls.session, exhibition=cls.exhibition
        )
        cls.student = Participant.objects.create(session=cls.session, display_name="Student 1")

    def _as_student(self):
        session = self.client.session
        session["participant_id"] = self.student.pk
        session.save()

    def test_student_must_have_joined_session(self):
        url = reverse("treasure_hunt:student_gallery", args=[self.session.join_code])
        self.assertEqual(self.client.get(url).status_code, 404)
        self._as_student()
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_student_can_save_draft_and_submit_once(self):
        self._as_student()
        save_url = reverse("treasure_hunt:save_report", args=[self.session.join_code])
        self.client.post(save_url, {"action": "save", "answer_test_question": "A teacher"})
        report = TreasureHuntReport.objects.get(run=self.treasure_run, participant=self.student)
        self.assertEqual(report.answers["test_question"], "A teacher")
        self.assertIsNone(report.submitted_at)
        self.client.post(save_url, {"action": "submit", "answer_test_question": "A researcher"})
        report.refresh_from_db()
        self.assertIsNotNone(report.submitted_at)
        self.client.post(save_url, {"action": "save", "answer_test_question": "Changed"})
        report.refresh_from_db()
        self.assertEqual(report.answers["test_question"], "A researcher")

    def test_submit_requires_answers_and_keeps_draft(self):
        self._as_student()
        save_url = reverse("treasure_hunt:save_report", args=[self.session.join_code])
        self.client.post(save_url, {"action": "submit", "answer_test_question": ""})
        report = TreasureHuntReport.objects.get(run=self.treasure_run, participant=self.student)
        self.assertIsNone(report.submitted_at)

    def test_teacher_monitor_is_private(self):
        url = reverse("treasure_hunt:teacher_monitor", args=[self.session.join_code])
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_csv_injection_guard(self):
        self.assertEqual(_csv_safe("=1+1"), "'=1+1")
        self.assertEqual(_csv_safe("Ordinary answer"), "Ordinary answer")

    def test_existing_job_fields_still_render_in_general_gallery(self):
        Exhibit.objects.filter(exhibition=self.exhibition).update(
            salary="MXN 500", requirements="Read maps\nWrite notes",
        )
        self._as_student()
        response = self.client.get(reverse("treasure_hunt:student_gallery", args=[self.session.join_code]))
        self.assertContains(response, "Pay")
        self.assertContains(response, "MXN 500")
        self.assertContains(response, "Read maps")
