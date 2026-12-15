from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from choose_adventure.models import (
    AdventureCharacter, AdventureRun, AdventureStory, AdventureTeam,
    AdventureTeamMembership, AutomaticRoute, AutomaticRouteWeight, StoryChoice,
    StoryChoiceWeight, StoryStation, StoryWeight,
)
from choose_adventure.services import rebuild_team_state, submit_team_decision, undo_last_team_decision
from games.models import GameTemplate
from roleplay.models import RoleCard, RolePlayRun, RolePlaySituation
from sessions.models import GameSession, Participant
from treasure_hunt.models import Exhibit, ExhibitSection, Exhibition, ReportQuestion, TreasureHuntRun


class CreatorStudioTests(TestCase):
    def setUp(self):
        self.teacher = get_user_model().objects.create_user(
            username="creator-teacher", password="test-password"
        )
        self.other_teacher = get_user_model().objects.create_user(
            username="other-creator", password="test-password"
        )

    def test_dashboard_requires_login_and_shows_all_three_builders(self):
        url = reverse("creator:dashboard")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.teacher)
        response = self.client.get(url)
        self.assertContains(response, "Role Play")
        self.assertContains(response, "Treasure Hunt")
        self.assertContains(response, "Choose Your Own Adventure")
        self.assertContains(response, reverse("creator:create", args=["role-play"]))

    def test_create_drafts_for_each_game(self):
        self.client.force_login(self.teacher)
        examples = (
            ("role-play", RolePlaySituation, {"title": "Market Conversation"}),
            ("treasure-hunt", Exhibition, {"title": "Careers Museum"}),
            ("adventure", AdventureStory, {"title": "Lost Signal", "english_level": 2}),
        )
        for kind, model, data in examples:
            with self.subTest(kind=kind):
                response = self.client.post(
                    reverse("creator:create", args=[kind]),
                    {**data, "is_active": "on", "created_by": self.other_teacher.pk},
                )
                activity = model.objects.get(title=data["title"])
                self.assertRedirects(
                    response, reverse("creator:edit", args=[kind, activity.pk]),
                    fetch_redirect_response=False,
                )
                self.assertEqual(activity.created_by, self.teacher)
                self.assertFalse(activity.is_active)
                self.assertTrue(activity.slug)

    def test_teacher_can_edit_only_their_own_activity(self):
        own = RolePlaySituation.objects.create(
            title="My Activity", slug="my-activity", created_by=self.teacher,
            is_active=False,
        )
        another = RolePlaySituation.objects.create(
            title="Their Activity", slug="their-activity", created_by=self.other_teacher,
        )
        legacy = RolePlaySituation.objects.create(
            title="Platform Activity", slug="platform-activity",
        )
        self.client.force_login(self.teacher)
        dashboard = self.client.get(reverse("creator:dashboard"))
        self.assertContains(dashboard, "My Activity")
        self.assertNotContains(dashboard, "Their Activity")
        self.assertNotContains(dashboard, "Platform Activity")

        response = self.client.post(
            reverse("creator:edit", args=["role-play", own.pk]),
            {"title": "Revised Activity", "is_active": "on"},
        )
        self.assertEqual(response.status_code, 302)
        own.refresh_from_db()
        self.assertEqual(own.title, "Revised Activity")
        self.assertEqual(own.slug, "my-activity")
        self.assertFalse(own.is_active)
        for activity in (another, legacy):
            self.assertEqual(
                self.client.get(reverse("creator:edit", args=["role-play", activity.pk])).status_code,
                404,
            )

    def test_delete_unused_owned_activities_and_builder_content(self):
        situation = RolePlaySituation.objects.create(
            title="Discard role play", slug="discard-role-play", created_by=self.teacher,
        )
        role = RoleCard.objects.create(situation=situation, name="Speaker")
        exhibition = Exhibition.objects.create(
            title="Discard hunt", slug="discard-hunt", created_by=self.teacher,
        )
        exhibit = Exhibit.objects.create(exhibition=exhibition, title="Clue", slug="clue")
        question = ReportQuestion.objects.create(exhibition=exhibition, code="answer", prompt="What?")
        story = AdventureStory.objects.create(
            title="Discard story", slug="discard-story", english_level=2, created_by=self.teacher,
        )
        start = StoryStation.objects.create(story=story, title="Start", slug="start", story_text="Go")
        finish = StoryStation.objects.create(story=story, title="End", slug="end", story_text="Done")
        choice = StoryChoice.objects.create(station=start, next_station=finish, text="Continue")
        route = AutomaticRoute.objects.create(station=start, target_station=finish)
        self.client.force_login(self.teacher)
        for kind, activity in (("role-play", situation), ("treasure-hunt", exhibition), ("adventure", story)):
            with self.subTest(kind=kind):
                url = reverse("creator:delete", args=[kind, activity.pk])
                self.assertContains(self.client.get(url), "Yes, delete activity")
                self.assertRedirects(self.client.post(url), reverse("creator:dashboard"))
                self.assertFalse(type(activity).objects.filter(pk=activity.pk).exists())
        self.assertFalse(RoleCard.objects.filter(pk=role.pk).exists())
        self.assertFalse(Exhibit.objects.filter(pk=exhibit.pk).exists())
        self.assertFalse(ReportQuestion.objects.filter(pk=question.pk).exists())
        self.assertFalse(StoryChoice.objects.filter(pk=choice.pk).exists())
        self.assertFalse(AutomaticRoute.objects.filter(pk=route.pk).exists())

    def test_delete_is_owner_only_and_preserves_used_activity(self):
        situation = RolePlaySituation.objects.create(
            title="Used role play", slug="used-role-play", created_by=self.teacher,
        )
        other = RolePlaySituation.objects.create(
            title="Not mine", slug="not-mine", created_by=self.other_teacher,
        )
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.ROLE_PLAY, title="Role Play")
        session = GameSession.objects.create(
            teacher=self.teacher, game_template=game, title="Past class", status=GameSession.Status.ENDED,
        )
        RolePlayRun.objects.create(game_session=session, situation=situation)
        self.client.force_login(self.teacher)
        other_url = reverse("creator:delete", args=["role-play", other.pk])
        self.assertEqual(self.client.get(other_url).status_code, 404)
        self.assertEqual(self.client.post(other_url).status_code, 404)
        used_url = reverse("creator:delete", args=["role-play", situation.pk])
        self.assertContains(self.client.get(used_url), "cannot be deleted")
        self.assertNotContains(self.client.get(used_url), "Yes, delete activity")
        self.assertRedirects(self.client.post(used_url), reverse("creator:edit", args=["role-play", situation.pk]))
        self.assertTrue(RolePlaySituation.objects.filter(pk=situation.pk).exists())
        self.assertTrue(RolePlayRun.objects.filter(game_session=session).exists())

    def test_delete_preserves_treasure_and_adventure_with_past_runs(self):
        hunt = Exhibition.objects.create(
            title="Used hunt", slug="used-hunt", created_by=self.teacher,
        )
        story = AdventureStory.objects.create(
            title="Used story", slug="used-story", english_level=2, created_by=self.teacher,
        )
        for code, kind, activity in (
            (GameTemplate.GameCode.TREASURE_HUNT, "treasure-hunt", hunt),
            (GameTemplate.GameCode.CHOOSE_ADVENTURE, "adventure", story),
        ):
            game = GameTemplate.objects.create(code=code, title=code)
            session = GameSession.objects.create(
                teacher=self.teacher, game_template=game, title=code,
                status=GameSession.Status.ENDED,
            )
            if kind == "treasure-hunt":
                TreasureHuntRun.objects.create(game_session=session, exhibition=activity)
            else:
                AdventureRun.objects.create(session=session, story=activity)
            self.client.force_login(self.teacher)
            with self.subTest(kind=kind):
                url = reverse("creator:delete", args=[kind, activity.pk])
                self.assertContains(self.client.get(url), "cannot be deleted")
                self.assertEqual(self.client.post(url).status_code, 302)
                self.assertTrue(type(activity).objects.filter(pk=activity.pk).exists())

    def test_slug_collision_gets_stable_unique_suffix(self):
        RolePlaySituation.objects.create(title="Existing", slug="market-conversation")
        self.client.force_login(self.teacher)
        self.client.post(
            reverse("creator:create", args=["role-play"]),
            {"title": "Market Conversation"},
        )
        self.assertEqual(
            RolePlaySituation.objects.get(title="Market Conversation").slug,
            "market-conversation-2",
        )

    def test_future_student_role_cannot_access_studio(self):
        student = get_user_model().objects.create_user(
            username="student-test", password="test-password", role="STUDENT"
        )
        self.client.force_login(student)
        self.assertEqual(self.client.get(reverse("creator:dashboard")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("creator:create", args=["role-play"]), {"title": "No"}).status_code,
            403,
        )

    def test_role_play_builder_creates_edits_and_publishes_playable_cards(self):
        self.client.force_login(self.teacher)
        situation = RolePlaySituation.objects.create(
            title="At the cafe", slug="at-the-cafe", created_by=self.teacher,
            student_briefing="Discuss an incorrect order.", is_active=False,
        )
        builder_url = reverse("creator:edit", args=["role-play", situation.pk])
        publish_url = reverse("creator:role_play_publish", args=[situation.pk])
        self.assertContains(self.client.get(builder_url), "Add at least two active role slots")
        self.client.post(publish_url, {"action": "publish"})
        situation.refresh_from_db()
        self.assertFalse(situation.is_active)

        create_url = reverse("creator:role_card_create", args=[situation.pk])
        response = self.client.post(create_url, {
            "name": "Customer", "objective": "Get the correct order",
            "copies_available": 2, "sort_order": 0, "is_active": "on",
        })
        self.assertRedirects(response, builder_url, fetch_redirect_response=False)
        card = RoleCard.objects.get(situation=situation)
        self.assertEqual(card.copies_available, 2)
        self.assertContains(self.client.get(builder_url), "Publish situation")

        self.client.post(publish_url, {"action": "publish"})
        situation.refresh_from_db()
        self.assertTrue(situation.is_active)
        self.assertEqual(self.client.get(create_url).status_code, 403)
        edit_url = reverse("creator:role_card_edit", args=[situation.pk, card.pk])
        self.assertContains(self.client.get(builder_url), edit_url)
        edit_data = {
            "name": "Customer", "objective": "Request an exchange",
            "copies_available": 2, "sort_order": 0, "is_active": "on",
        }
        self.assertRedirects(self.client.post(edit_url, edit_data), builder_url)
        card.refresh_from_db()
        self.assertEqual(card.objective, "Request an exchange")
        self.assertContains(
            self.client.post(edit_url, {**edit_data, "copies_available": 1}),
            "Add at least two active role slots",
        )
        card.refresh_from_db()
        self.assertEqual(card.copies_available, 2)

        self.client.post(publish_url, {"action": "unpublish"})
        self.client.post(edit_url, {
            "name": "Customer", "objective": "Request a refund",
            "copies_available": 1, "sort_order": 0, "is_active": "on",
        })
        card.refresh_from_db()
        self.assertEqual(card.objective, "Request a refund")
        situation.refresh_from_db()
        self.assertFalse(situation.is_active)
        self.assertContains(self.client.get(builder_url), "Add at least two active role slots")

    def test_role_card_validation_and_ownership(self):
        situation = RolePlaySituation.objects.create(
            title="My situation", slug="my-situation", created_by=self.teacher,
            is_active=False,
        )
        card = RoleCard.objects.create(situation=situation, name="Guide", copies_available=2)
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("creator:role_card_create", args=[situation.pk]),
            {"name": "Visitor", "copies_available": 0, "is_active": "on"},
        )
        self.assertContains(response, "at least one available copy")
        self.assertEqual(situation.roles.count(), 1)
        self.assertEqual(self.client.get(reverse("creator:role_play_publish", args=[situation.pk])).status_code, 405)

        self.client.force_login(self.other_teacher)
        for url in (
            reverse("creator:role_card_create", args=[situation.pk]),
            reverse("creator:role_card_edit", args=[situation.pk, card.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("creator:role_play_publish", args=[situation.pk]), {"action": "publish"}).status_code,
            404,
        )

    def test_published_builder_content_appears_in_role_play_setup(self):
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.ROLE_PLAY, title="Role Play")
        situation = RolePlaySituation.objects.create(
            title="Market visit", slug="market-visit", created_by=self.teacher,
            student_briefing="Visit the market.", is_active=False,
        )
        RoleCard.objects.create(
            situation=situation, name="Shopper", objective="Buy fruit", copies_available=2,
        )
        self.client.force_login(self.teacher)
        setup_url = reverse("sessions:create_session", args=[game.pk])
        self.assertNotContains(self.client.get(setup_url), "Market visit")
        self.client.post(reverse("creator:role_play_publish", args=[situation.pk]), {"action": "publish"})
        self.assertContains(self.client.get(setup_url), "Market visit")
        self.client.post(reverse("creator:role_play_publish", args=[situation.pk]), {"action": "unpublish"})
        self.assertNotContains(self.client.get(setup_url), "Market visit")

    def test_live_session_locks_role_and_briefing_edits(self):
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.ROLE_PLAY, title="Role Play")
        situation = RolePlaySituation.objects.create(
            title="Market visit", slug="market-visit", created_by=self.teacher,
            student_briefing="Visit the market.", is_active=False,
        )
        card = RoleCard.objects.create(situation=situation, name="Shopper", objective="Buy fruit")
        session = GameSession.objects.create(teacher=self.teacher, game_template=game, title="Live visit")
        RolePlayRun.objects.create(game_session=session, situation=situation)
        self.client.force_login(self.teacher)
        edit_url = reverse("creator:role_card_edit", args=[situation.pk, card.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        Participant.objects.create(session=session, display_name="Waiting shopper")
        self.assertEqual(
            self.client.post(reverse("creator:edit", args=["role-play", situation.pk]), {"title": "Changed"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("creator:role_card_edit", args=[situation.pk, card.pk])).status_code,
            403,
        )
        session.status = GameSession.Status.ENDED
        session.save(update_fields=["status"])
        self.assertEqual(
            self.client.get(reverse("creator:role_card_edit", args=[situation.pk, card.pk])).status_code,
            200,
        )

    def test_treasure_builder_creates_content_and_publishes_for_setup(self):
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.TREASURE_HUNT, title="Treasure Hunt")
        exhibition = Exhibition.objects.create(
            title="City careers", slug="city-careers", created_by=self.teacher, is_active=False,
        )
        self.client.force_login(self.teacher)
        builder_url = reverse("creator:edit", args=["treasure-hunt", exhibition.pk])
        publish_url = reverse("creator:treasure_hunt_publish", args=[exhibition.pk])
        setup_url = reverse("sessions:create_session", args=[game.pk])
        self.assertContains(self.client.get(builder_url), "Add at least one active exhibit")
        self.client.post(publish_url, {"action": "publish"})
        exhibition.refresh_from_db()
        self.assertFalse(exhibition.is_active)

        exhibit_url = reverse("creator:exhibit_create", args=[exhibition.pk])
        response = self.client.post(exhibit_url, {
            "title": "Museum guide", "introduction": "Meet visitors",
            "organization": "City museum", "icon": "🔎", "position": 1, "is_active": "on",
        })
        exhibit = Exhibit.objects.get(exhibition=exhibition)
        self.assertRedirects(
            response, reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(exhibit.slug, "museum-guide")
        self.assertContains(self.client.get(builder_url), "Add at least one report question")
        self.client.post(publish_url, {"action": "publish"})
        exhibition.refresh_from_db()
        self.assertFalse(exhibition.is_active)

        question_url = reverse("creator:report_question_create", args=[exhibition.pk])
        response = self.client.post(question_url, {
            "prompt": "What does the guide do?", "hint": "Read the poster",
            "position": 1, "required": "on",
        })
        self.assertRedirects(response, builder_url, fetch_redirect_response=False)
        question = ReportQuestion.objects.get(exhibition=exhibition)
        self.assertEqual(question.code, "what-does-the-guide-do")
        self.assertNotContains(self.client.get(setup_url), "City careers")
        self.client.post(publish_url, {"action": "publish"})
        exhibition.refresh_from_db()
        self.assertTrue(exhibition.is_active)
        self.assertContains(self.client.get(setup_url), "City careers")
        self.assertEqual(self.client.get(exhibit_url).status_code, 403)
        self.assertEqual(self.client.get(question_url).status_code, 403)
        edit_url = reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk])
        self.assertContains(self.client.get(builder_url), edit_url)
        edit_data = {
            "title": "Museum docent", "introduction": "Welcome visitors", "position": 1, "icon": exhibit.icon,
        }
        self.assertRedirects(self.client.post(edit_url, {**edit_data, "is_active": "on"}), builder_url)
        self.assertContains(self.client.post(edit_url, edit_data), "Add at least one active exhibit")
        exhibit.refresh_from_db()
        self.assertEqual(exhibit.title, "Museum docent")
        self.assertTrue(exhibit.is_active)

        response = self.client.post(setup_url, {"exhibition_id": exhibition.pk})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TreasureHuntRun.objects.filter(exhibition=exhibition).exists())
        self.client.post(publish_url, {"action": "unpublish"})
        self.assertNotContains(self.client.get(setup_url), "City careers")

    def test_treasure_child_keys_stay_stable_and_scope_is_owned(self):
        exhibition = Exhibition.objects.create(
            title="My museum", slug="my-museum", created_by=self.teacher, is_active=False,
        )
        other = Exhibition.objects.create(
            title="Other museum", slug="other-museum", created_by=self.other_teacher, is_active=False,
        )
        self.client.force_login(self.teacher)
        exhibit_create_url = reverse("creator:exhibit_create", args=[exhibition.pk])
        question_create_url = reverse("creator:report_question_create", args=[exhibition.pk])
        for _ in range(2):
            self.client.post(exhibit_create_url, {
                "title": "Same exhibit", "icon": "🔎", "position": 0, "is_active": "on",
            })
            self.client.post(question_create_url, {
                "prompt": "Same question?", "position": 0, "required": "on",
            })
        exhibit = Exhibit.objects.get(exhibition=exhibition, slug="same-exhibit")
        question = ReportQuestion.objects.get(exhibition=exhibition, code="same-question")
        self.assertTrue(Exhibit.objects.filter(exhibition=exhibition, slug="same-exhibit-2").exists())
        self.assertTrue(ReportQuestion.objects.filter(exhibition=exhibition, code="same-question-2").exists())
        self.client.post(reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk]), {
            "title": "Renamed exhibit", "icon": "🔎", "position": 0,
        })
        self.client.post(reverse("creator:report_question_edit", args=[exhibition.pk, question.pk]), {
            "prompt": "Renamed question?", "position": 0, "required": "on",
        })
        exhibit.refresh_from_db()
        question.refresh_from_db()
        self.assertEqual(exhibit.slug, "same-exhibit")
        self.assertFalse(exhibit.is_active)
        self.assertEqual(question.code, "same-question")
        self.client.post(reverse("creator:treasure_hunt_publish", args=[exhibition.pk]), {"action": "publish"})
        exhibition.refresh_from_db()
        self.assertTrue(exhibition.is_active)  # The second exhibit is still active.

        self.client.force_login(self.other_teacher)
        for url in (
            exhibit_create_url, question_create_url,
            reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk]),
            reverse("creator:report_question_edit", args=[exhibition.pk, question.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("creator:treasure_hunt_publish", args=[exhibition.pk]), {"action": "unpublish"}).status_code,
            404,
        )
        self.client.force_login(self.teacher)
        self.assertEqual(
            self.client.get(reverse("creator:exhibit_edit", args=[other.pk, exhibit.pk])).status_code,
            404,
        )

    def test_treasure_live_session_locks_content_and_details(self):
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.TREASURE_HUNT, title="Treasure Hunt")
        exhibition = Exhibition.objects.create(
            title="Live museum", slug="live-museum", created_by=self.teacher, is_active=False,
        )
        exhibit = Exhibit.objects.create(exhibition=exhibition, slug="a", title="Artifact")
        question = ReportQuestion.objects.create(exhibition=exhibition, code="q", prompt="What is it?")
        session = GameSession.objects.create(teacher=self.teacher, game_template=game, title="Live hunt")
        TreasureHuntRun.objects.create(game_session=session, exhibition=exhibition)
        self.client.force_login(self.teacher)
        edit_url = reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        Participant.objects.create(session=session, display_name="Waiting visitor")
        self.assertEqual(
            self.client.post(reverse("creator:edit", args=["treasure-hunt", exhibition.pk]), {"title": "Changed"}).status_code,
            403,
        )
        for url in (
            reverse("creator:exhibit_create", args=[exhibition.pk]),
            reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk]),
            reverse("creator:report_question_create", args=[exhibition.pk]),
            reverse("creator:report_question_edit", args=[exhibition.pk, question.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 403)
        session.status = GameSession.Status.ENDED
        session.save(update_fields=["status"])
        self.assertEqual(
            self.client.get(reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk])).status_code,
            200,
        )

    def test_generic_treasure_exhibit_sections_render_for_students(self):
        game = GameTemplate.objects.create(code=GameTemplate.GameCode.TREASURE_HUNT, title="Treasure Hunt")
        self.client.force_login(self.teacher)
        self.client.post(reverse("creator:create", args=["treasure-hunt"]), {
            "title": "Mystery at the museum", "introduction": "Find out what happened.",
            "gallery_heading": "Meet the witnesses",
            "report_instructions": "Compare the witnesses and explain your conclusion.",
        })
        exhibition = Exhibition.objects.get(title="Mystery at the museum")
        self.client.post(reverse("creator:exhibit_create", args=[exhibition.pk]), {
            "title": "Witness A", "category": "People", "caption": "At the entrance",
            "introduction": "I saw a red bag.", "icon": "?", "position": 1,
            "is_active": "on", "salary": "not a job field",
        })
        exhibit = Exhibit.objects.get(exhibition=exhibition)
        self.assertEqual(exhibit.category, "People")
        self.assertEqual(exhibit.caption, "At the entrance")
        self.assertFalse(exhibit.salary)  # Job-only fields are not accepted by this builder.
        section_create_url = reverse("creator:exhibit_section_create", args=[exhibition.pk, exhibit.pk])
        self.assertContains(
            self.client.get(reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk])),
            section_create_url,
        )
        self.client.post(section_create_url, {
            "heading": "Clues", "body": "Red bag\nBlue hat",
            "display_style": "BULLETS", "position": 2,
        })
        self.client.post(section_create_url, {
            "heading": "What happened", "body": "Someone left a bag by the door.",
            "display_style": "PARAGRAPH", "position": 1,
        })
        self.assertEqual(list(exhibit.sections.values_list("heading", flat=True)), ["What happened", "Clues"])
        self.client.post(reverse("creator:report_question_create", args=[exhibition.pk]), {
            "prompt": "What color was the bag?", "position": 1, "required": "on",
        })
        self.client.post(reverse("creator:treasure_hunt_publish", args=[exhibition.pk]), {
            "action": "publish",
        })
        exhibition.refresh_from_db()
        self.assertTrue(exhibition.is_active)

        session = GameSession.objects.create(
            teacher=self.teacher, game_template=game, title="Mystery class",
            status=GameSession.Status.ACTIVE, current_step="museum_gallery",
        )
        TreasureHuntRun.objects.create(game_session=session, exhibition=exhibition)
        participant = Participant.objects.create(session=session, display_name="Investigator")
        browser_session = self.client.session
        browser_session["participant_id"] = participant.pk
        browser_session.save()
        response = self.client.get(reverse("treasure_hunt:student_gallery", args=[session.join_code]))
        for text in (
            "Meet the witnesses", "Compare the witnesses", "People", "At the entrance",
            "What happened", "Someone left a bag", "Clues", "Red bag", "Blue hat",
        ):
            self.assertContains(response, text)
        self.assertNotContains(response, "These are not real job ads")

    def test_exhibit_section_edit_remove_and_access_guards(self):
        exhibition = Exhibition.objects.create(
            title="My hunt", slug="my-hunt", created_by=self.teacher, is_active=False,
        )
        exhibit = Exhibit.objects.create(exhibition=exhibition, slug="clue", title="Clue")
        other_exhibit = Exhibit.objects.create(exhibition=exhibition, slug="other", title="Other")
        section = ExhibitSection.objects.create(exhibit=exhibit, heading="Evidence", body="A note")
        edit_url = reverse("creator:exhibit_section_edit", args=[exhibition.pk, exhibit.pk, section.pk])
        remove_url = reverse("creator:exhibit_section_remove", args=[exhibition.pk, exhibit.pk, section.pk])
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(edit_url).status_code, 404)
        self.assertEqual(self.client.post(remove_url).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(remove_url).status_code, 405)
        self.assertEqual(
            self.client.get(reverse("creator:exhibit_section_edit", args=[exhibition.pk, other_exhibit.pk, section.pk])).status_code,
            404,
        )
        self.client.post(edit_url, {
            "heading": "New evidence", "body": "A map", "display_style": "PARAGRAPH",
            "position": 2,
        })
        section.refresh_from_db()
        self.assertEqual(section.heading, "New evidence")
        exhibition.is_active = True
        exhibition.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        exhibition.is_active = False
        exhibition.save(update_fields=["is_active"])
        self.assertEqual(self.client.post(remove_url).status_code, 302)
        self.assertFalse(ExhibitSection.objects.filter(pk=section.pk).exists())

    def test_older_creator_job_exhibit_fields_remain_editable(self):
        exhibition = Exhibition.objects.create(
            title="Career hunt", slug="career-hunt", created_by=self.teacher, is_active=False,
        )
        exhibit = Exhibit.objects.create(
            exhibition=exhibition, slug="editor", title="Editor",
            organization="Newsroom", salary="MXN 1000", requirements="Read carefully",
        )
        self.client.force_login(self.teacher)
        url = reverse("creator:exhibit_edit", args=[exhibition.pk, exhibit.pk])
        form = self.client.get(url).context["form"]
        self.assertEqual(form["organization"].value(), "Newsroom")
        self.assertEqual(form["salary"].value(), "MXN 1000")
        response = self.client.post(url, {
            "title": "Editor", "category": "Jobs", "icon": "?", "position": 1,
            "is_active": "on", "organization": "Publisher", "salary": "MXN 1200",
            "requirements": "Read carefully",
        })
        self.assertEqual(response.status_code, 302)
        exhibit.refresh_from_db()
        self.assertEqual(exhibit.organization, "Publisher")
        self.assertEqual(exhibit.salary, "MXN 1200")

    def test_adventure_builder_custom_weights_drive_ending(self):
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.CHOOSE_ADVENTURE, title="Choose Adventure",
        )
        self.client.force_login(self.teacher)
        self.client.post(reverse("creator:create", args=["adventure"]), {
            "title": "The Lost Signal", "english_level": 2,
            "introduction": "Find the missing signal.",
        })
        story = AdventureStory.objects.get(title="The Lost Signal")
        builder_url = reverse("creator:edit", args=["adventure", story.pk])
        publish_url = reverse("creator:adventure_publish", args=[story.pk])
        self.assertFalse(story.is_active)
        self.assertContains(self.client.get(builder_url), "Add at least one active character")
        self.client.post(publish_url, {"action": "publish"})
        story.refresh_from_db()
        self.assertFalse(story.is_active)

        self.client.post(reverse("creator:adventure_weight_create", args=[story.pk]), {
            "name": "Trust", "description": "How much the team trusts the signal", "sort_order": 1,
        })
        weight = StoryWeight.objects.get(story=story)
        self.assertEqual(weight.slug, "trust")
        self.client.post(reverse("creator:adventure_character_create", args=[story.pk]), {
            "name": "Engineer", "role": "Technician", "sort_order": 1, "is_active": "on",
        })
        self.assertTrue(AdventureCharacter.objects.filter(story=story, name="Engineer").exists())

        station_data = (
            ("Opening", "STORY", "CHOICE", True),
            ("Resolver", "SYSTEM", "AUTO", False),
            ("Trusted ending", "ENDING", "TERMINAL", False),
            ("Cautious ending", "ENDING", "TERMINAL", False),
        )
        for index, (title, station_type, mode, is_start) in enumerate(station_data):
            self.client.post(reverse("creator:station_create", args=[story.pk]), {
                "title": title, "story_text": f"Scene: {title}",
                "station_type": station_type, "advance_mode": mode,
                "sort_order": index, **({"is_start": "on"} if is_start else {}),
            })
        opening = StoryStation.objects.get(story=story, title="Opening")
        resolver = StoryStation.objects.get(story=story, title="Resolver")
        trusted = StoryStation.objects.get(story=story, title="Trusted ending")
        cautious = StoryStation.objects.get(story=story, title="Cautious ending")
        choice_url = reverse("creator:choice_create", args=[story.pk, opening.pk])
        for text in ("Trust the signal", "Investigate first"):
            response = self.client.post(choice_url, {
                "text": text, "next_station": resolver.pk, "sort_order": 0,
                "is_active": "on",
            })
            self.assertEqual(response.status_code, 302, response.context["form"].errors if response.context else "")
        trust_choice = StoryChoice.objects.get(station=opening, text="Trust the signal")
        cautious_choice = StoryChoice.objects.get(station=opening, text="Investigate first")
        effect_url = reverse("creator:choice_weight_create", args=[story.pk, opening.pk, trust_choice.pk])
        self.client.post(effect_url, {"weight": weight.pk, "value": 3})
        self.assertEqual(StoryChoiceWeight.objects.get(choice=trust_choice).value, 3)
        self.assertFalse(cautious_choice.weight_effects.exists())

        route_url = reverse("creator:route_create", args=[story.pk, resolver.pk])
        self.client.post(route_url, {
            "target_station": trusted.pk, "label": "Trust wins", "priority": 10,
        })
        high_route = AutomaticRoute.objects.get(station=resolver, target_station=trusted)
        self.client.post(reverse("creator:route_weight_create", args=[story.pk, resolver.pk, high_route.pk]), {
            "weight": weight.pk, "minimum": 2,
        })
        self.assertEqual(AutomaticRouteWeight.objects.get(route=high_route).minimum, 2)
        self.assertContains(
            self.client.get(reverse("creator:route_edit", args=[story.pk, resolver.pk, high_route.pk])),
            "Minimum 2",
        )
        self.client.post(route_url, {
            "target_station": cautious.pk, "label": "Fallback", "priority": 0,
        })
        builder = self.client.get(builder_url)
        self.assertContains(builder, "Ready to publish")
        self.assertContains(builder, "Story graph")
        self.assertContains(builder, "Trust +3")
        self.assertContains(builder, "Trust ≥ 2")
        self.assertContains(builder, "Priority 10")
        self.assertContains(builder, "Unconditional")
        self.client.post(publish_url, {"action": "publish"})
        story.refresh_from_db()
        self.assertTrue(story.is_active)
        self.assertContains(self.client.get(reverse("choose_adventure:story_setup")), story.title)
        self.assertEqual(self.client.get(choice_url).status_code, 403)

        session = GameSession.objects.create(
            teacher=self.teacher, game_template=game, title="Lost Signal class",
            status=GameSession.Status.ACTIVE,
        )
        run = AdventureRun.objects.create(session=session, story=story)
        student = Participant.objects.create(session=session, display_name="Player")
        first_team = AdventureTeam.objects.create(adventure_run=run, name="Team One", current_station=opening)
        AdventureTeamMembership.objects.create(team=first_team, participant=student)
        submit_team_decision(team_id=first_team.pk, choice_id=trust_choice.pk, participant=student)
        first_team.refresh_from_db()
        self.assertEqual(first_team.weight_scores, {"trust": 3})
        self.assertEqual(first_team.ending_station, trusted)
        detail = self.client.get(reverse("choose_adventure:teacher_team_detail", args=[session.join_code, first_team.pk]))
        self.assertContains(detail, "Story Weights")
        self.assertContains(detail, "Trust")
        rebuilt = rebuild_team_state(first_team.pk)
        self.assertEqual(rebuilt.weight_scores, {"trust": 3})
        self.assertEqual(rebuilt.ending_station, trusted)
        undone, _, _ = undo_last_team_decision(first_team.pk)
        self.assertEqual(undone.weight_scores, {})
        self.assertEqual(undone.current_station, opening)

        other_student = Participant.objects.create(session=session, display_name="Player Two")
        second_team = AdventureTeam.objects.create(adventure_run=run, name="Team Two", current_station=opening)
        AdventureTeamMembership.objects.create(team=second_team, participant=other_student)
        submit_team_decision(team_id=second_team.pk, choice_id=cautious_choice.pk, participant=other_student)
        second_team.refresh_from_db()
        self.assertEqual(second_team.weight_scores, {})
        self.assertEqual(second_team.ending_station, cautious)

    def test_adventure_builder_rejects_foreign_targets_and_other_teacher(self):
        story = AdventureStory.objects.create(
            title="My story", slug="my-story", english_level=2,
            created_by=self.teacher, is_active=False,
        )
        foreign = AdventureStory.objects.create(
            title="Other story", slug="other-story", english_level=2,
            created_by=self.other_teacher, is_active=False,
        )
        station = StoryStation.objects.create(
            story=story, title="Start", slug="start", story_text="Begin", is_start=True,
        )
        foreign_station = StoryStation.objects.create(
            story=foreign, title="Foreign", slug="foreign", story_text="Elsewhere",
        )
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("creator:choice_create", args=[story.pk, station.pk]), {
            "text": "Jump away", "next_station": foreign_station.pk, "sort_order": 0,
            "is_active": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        self.assertFalse(StoryChoice.objects.filter(station=station).exists())
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(reverse("creator:edit", args=["adventure", story.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("creator:station_edit", args=[story.pk, station.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("creator:adventure_publish", args=[story.pk]), {"action": "publish"}).status_code,
            404,
        )

    def test_adventure_builder_requires_conditional_routes_above_fallback(self):
        from creator.adventure_builder import story_readiness

        story = AdventureStory.objects.create(
            title="Priority story", slug="priority-story", english_level=2,
            created_by=self.teacher, is_active=False,
        )
        AdventureCharacter.objects.create(story=story, name="Explorer", is_active=True)
        start = StoryStation.objects.create(
            story=story, title="Start", slug="start", story_text="Begin",
            station_type="SYSTEM", advance_mode="AUTO", is_start=True,
        )
        ending = StoryStation.objects.create(
            story=story, title="End", slug="end", story_text="Done",
            station_type="ENDING", advance_mode="TERMINAL",
        )
        fallback = AutomaticRoute.objects.create(station=start, target_station=ending, priority=10)
        conditional = AutomaticRoute.objects.create(
            station=start, target_station=ending, priority=0, min_knowledge=1,
        )
        self.assertTrue(any("higher priority" in issue for issue in story_readiness(story)))
        conditional.priority = 11
        conditional.save(update_fields=["priority"])
        self.assertEqual(story_readiness(story), [])
        fallback.refresh_from_db()

    def test_adventure_publish_requires_a_playable_opening(self):
        story = AdventureStory.objects.create(
            title="Opening story", slug="opening-story", english_level=2,
            created_by=self.teacher, is_active=False,
        )
        AdventureCharacter.objects.create(story=story, name="Explorer", is_active=True)
        start = StoryStation.objects.create(
            story=story, title="Start", slug="start", story_text="Begin",
            station_type="SYSTEM", advance_mode="AUTO", is_start=True,
        )
        decision = StoryStation.objects.create(
            story=story, title="Decision", slug="decision", story_text="Choose",
        )
        ending = StoryStation.objects.create(
            story=story, title="End", slug="end", story_text="Done",
            station_type="ENDING", advance_mode="TERMINAL",
        )
        AutomaticRoute.objects.create(station=start, target_station=decision)
        loop = AutomaticRoute.objects.create(
            station=start, target_station=start, priority=1, min_knowledge=0,
        )
        choice = StoryChoice.objects.create(
            station=decision, text="Continue", next_station=ending,
            required_flags=["key"],
        )
        self.client.force_login(self.teacher)
        url = reverse("creator:adventure_publish", args=[story.pk])

        for problem in ("automatic routes loop", "no available choice"):
            with self.subTest(problem=problem):
                response = self.client.post(url, {"action": "publish"}, follow=True)
                story.refresh_from_db()
                self.assertFalse(story.is_active)
                self.assertContains(response, problem)
            if problem == "automatic routes loop":
                loop.delete()

        choice.required_flags = []
        choice.save(update_fields=["required_flags"])
        self.client.post(url, {"action": "publish"})
        story.refresh_from_db()
        self.assertTrue(story.is_active)

    def test_published_role_play_keeps_its_student_briefing(self):
        situation = RolePlaySituation.objects.create(
            title="Published situation", slug="published-situation",
            student_briefing="Talk to your partner.", is_active=True, created_by=self.teacher,
        )
        self.client.force_login(self.teacher)
        url = reverse("creator:edit", args=["role-play", situation.pk])
        details = {"title": situation.title, "student_briefing": "  "}
        response = self.client.post(url, details)
        self.assertContains(response, "Unpublish this situation before clearing its student briefing.")
        situation.refresh_from_db()
        self.assertEqual(situation.student_briefing, "Talk to your partner.")
        self.assertTrue(situation.is_active)

        self.client.post(reverse("creator:role_play_publish", args=[situation.pk]), {"action": "unpublish"})
        self.assertRedirects(self.client.post(url, details), url)
        situation.refresh_from_db()
        self.assertEqual(situation.student_briefing, "")

    def test_adventure_builder_preserves_inactive_card_on_edit(self):
        story = AdventureStory.objects.create(
            title="Inactive story", slug="inactive-story", english_level=2,
            created_by=self.teacher, is_active=False,
        )
        character = AdventureCharacter.objects.create(story=story, name="Observer", is_active=False)
        station = StoryStation.objects.create(
            story=story, title="Start", slug="start", story_text="Begin", is_start=True,
        )
        ending = StoryStation.objects.create(
            story=story, title="End", slug="end", story_text="Done",
            station_type="ENDING", advance_mode="TERMINAL",
        )
        choice = StoryChoice.objects.create(station=station, text="Wait", next_station=ending, is_active=False)
        self.client.force_login(self.teacher)
        character_form = self.client.get(reverse("creator:adventure_character_edit", args=[story.pk, character.pk])).context["form"]
        choice_form = self.client.get(reverse("creator:choice_edit", args=[story.pk, station.pk, choice.pk])).context["form"]
        self.assertFalse(character_form["is_active"].value())
        self.assertFalse(choice_form["is_active"].value())
