from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from fantasy_roles.models import (
    AdventuringParty, CharacterClass, Dungeon, DungeonRoom, PartyDungeonRun,
    PartyEnrollment, PlayerCharacter,
)
from fantasy_roles.views import update_run_status_after_room_result
from games.models import GameTemplate
from rise_and_roll.models import Activity, Space
from rise_and_roll.services import shuffled_spaces
from sessions.models import GameSession, Participant


class ClassroomBuilderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = get_user_model().objects.create_user("builder")
        cls.other = get_user_model().objects.create_user("another-teacher")

    def setUp(self):
        self.client.force_login(self.teacher)

    def test_fantasy_builders_publish_playable_rooms_and_exclusive_character(self):
        url = reverse("creator:create", args=["fantasy-roles"])
        self.assertContains(self.client.get(url), "Add a room")
        details = {
            "name": "The Library Ruins", "play_style": Dungeon.PlayStyle.BALANCED,
            "rooms-TOTAL_FORMS": 1, "rooms-INITIAL_FORMS": 0,
            "rooms-0-name": "Archive", "rooms-0-room_type": DungeonRoom.RoomType.TREASURE,
            "rooms-0-difficulty": 3, "action": "publish",
        }
        response = self.client.post(url, details)
        self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
        dungeon = Dungeon.objects.get(name=details["name"], is_active=True)
        room = dungeon.rooms.get()
        self.assertEqual(room.name, "Archive")
        self.assertEqual(dungeon.room_count, 1)
        self.assertContains(self.client.get(response.url), "Published for your classes")
        edit = response.url
        self.assertContains(self.client.post(edit, details), "The room list changed")
        details.update({"rooms-INITIAL_FORMS": 1, "rooms-0-id": room.pk, "rooms-0-name": "Grand Archive"})
        self.assertEqual(self.client.post(edit, details).status_code, 302)
        room.refresh_from_db()
        self.assertEqual(room.name, "Grand Archive")
        other_dungeon = Dungeon.objects.create(name="Other dungeon", slug="other-dungeon", created_by=self.other)
        character_url = reverse("creator:create", args=["fantasy-character"])
        character = {
            "name": "Archivist", "max_life": 12, "action_points": 4, "attack": 2,
            "exclusive_dungeons": [other_dungeon.pk], "action": "publish",
        }
        self.assertContains(self.client.post(character_url, character), "Select a valid choice")
        character["exclusive_dungeons"] = [dungeon.pk]
        self.assertEqual(self.client.post(character_url, character).status_code, 302)
        archivist = CharacterClass.objects.get(name="Archivist", is_active=True)
        self.assertEqual(list(archivist.exclusive_dungeons.all()), [dungeon])
        self.assertContains(self.client.get(reverse("creator:dashboard")), "Archivist")

        game, _ = GameTemplate.objects.get_or_create(
            code=GameTemplate.GameCode.FANTASY_ROLES, defaults={"title": "Fantasy Roles"},
        )
        session = GameSession.objects.create(
            teacher=self.teacher, game_template=game, title="Class",
            status=GameSession.Status.ACTIVE, current_step="party_setup",
        )
        party = AdventuringParty.objects.create(session=session, name="Explorers")
        participant = Participant.objects.create(session=session, display_name="Ava")
        PartyEnrollment.objects.create(party=party, participant=participant)
        guest = Client()
        browser = guest.session
        browser["participant_id"] = participant.pk
        browser.save()
        vote = reverse("fantasy_roles:student_dungeon_select", args=[session.join_code])
        self.assertContains(guest.get(vote), dungeon.name)
        self.assertNotContains(guest.get(vote), other_dungeon.name)
        self.assertEqual(guest.post(vote, {"dungeon_id": other_dungeon.pk}).status_code, 404)
        guest.post(vote, {"dungeon_id": dungeon.pk})
        select_character = reverse("fantasy_roles:character_create", args=[session.join_code])
        self.assertContains(guest.get(select_character), archivist.name)
        run = PartyDungeonRun.objects.get(party=party)
        other_public_dungeon = Dungeon.objects.create(name="Public dungeon", slug="public-dungeon")
        run.dungeon = other_public_dungeon
        run.save(update_fields=["dungeon"])
        student_details = {
            "character_class": archivist.pk, "visual_variant": PlayerCharacter.VisualVariant.FEMALE,
            "character_name": "The Hero", "english_level": PlayerCharacter.EnglishLevel.LEVEL_2,
            "backstory": "First idea. Second idea. Third idea. Fourth idea. Fifth idea.",
        }
        self.assertNotContains(guest.get(select_character), archivist.name)
        self.assertEqual(guest.post(select_character, student_details).status_code, 200)
        self.assertFalse(PlayerCharacter.objects.exists())

        run.dungeon = dungeon
        run.save(update_fields=["dungeon"])
        self.assertEqual(guest.post(select_character, student_details).status_code, 302)
        self.assertEqual(PlayerCharacter.objects.get().current_life, 12)
        run.refresh_from_db()
        self.assertEqual(run.status, PartyDungeonRun.Status.ACTIVE)
        run.generated_rooms.update(is_cleared=True)
        update_run_status_after_room_result(run)
        self.assertEqual(run.status, PartyDungeonRun.Status.CLEARED)
        self.assertContains(self.client.get(edit), "Finish the session to edit it")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(edit).status_code, 404)

    def test_rise_builder_validates_board_and_runtime_uses_published_configuration(self):
        create = reverse("creator:create", args=["rise-and-roll"])
        self.assertContains(self.client.get(create), "Board and special spaces")
        details = {
            "title": "Ocean Expedition", "focus": "Ocean habitats", "level": 2,
            "size": 7, "advance": 2, "advance_steps": 3, "setback": 1, "setback_steps": 2,
            "shortcut": 1, "trap": 1, "skip_turn": 2,
            "prompts": "Describe a coral reef.\nExplain why tides change.", "action": "publish",
        }
        self.assertContains(self.client.post(create, details), "Leave the finish free")
        self.assertFalse(Activity.objects.filter(title=details["title"]).exists())
        details.update(skip_turn=1, action="draft")
        response = self.client.post(create, details)
        self.assertEqual(response.status_code, 302)
        activity = Activity.objects.get(title=details["title"])
        self.assertEqual(activity.board.created_by, self.teacher)
        self.assertFalse(activity.is_active)
        self.assertContains(self.client.get(response.url), "Ocean habitats")
        game = GameTemplate.objects.get(code=GameTemplate.GameCode.RISE_AND_ROLL)
        setup = reverse("sessions:create_session", args=[game.pk])
        self.assertEqual(self.client.post(setup, {"activity": activity.slug}).status_code, 404)

        details["action"] = "publish"
        self.assertEqual(self.client.post(response.url, details).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(setup, {"activity": activity.slug}).status_code, 404)
        self.assertEqual(self.client.get(response.url).status_code, 404)
        activity.is_shared = True
        activity.save(update_fields=["is_shared"])
        self.assertContains(self.client.get(setup, {"activity": activity.slug}), "Ocean Expedition")
        self.assertEqual(self.client.get(response.url).status_code, 404)
        activity.is_shared = False
        activity.save(update_fields=["is_shared"])
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(setup, {"activity": activity.slug}).status_code, 302)
        run = GameSession.objects.get(teacher=self.teacher).rise_run
        self.assertEqual(run.configuration["size"], 7)
        spaces = shuffled_spaces(run.configuration)
        self.assertCountEqual(
            [space["kind"] for space in spaces.values()],
            [Space.Kind.ADVANCE, Space.Kind.ADVANCE, Space.Kind.SETBACK, Space.Kind.SHORTCUT,
             Space.Kind.TRAP, Space.Kind.SKIP_TURN, Space.Kind.FINISH],
        )
        self.assertEqual({space["effect"] for space in spaces.values() if space["kind"] == Space.Kind.ADVANCE}, {3})
        self.assertEqual(len(run.configuration["challenges"]), 2)
        details.update(size=12, prompts="Describe a whale.")
        self.assertEqual(self.client.post(response.url, details).status_code, 302)
        activity.refresh_from_db()
        self.assertEqual(activity.board.size, 12)
        run.refresh_from_db()
        self.assertEqual(run.configuration["size"], 7)
        self.assertEqual(len(run.configuration["challenges"]), 2)
