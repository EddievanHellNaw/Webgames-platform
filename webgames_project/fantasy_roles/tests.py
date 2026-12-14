from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from unittest.mock import patch

from games.models import GameTemplate
from sessions.models import GameSession, Participant

from .models import (
    AdventuringParty, BossActionLog, BossCombatEffect, BossEncounter, BossTemplate,
    CharacterClass, ClassSkill, Dungeon, DungeonRoom, DungeonVote,
    DungeonRunRoom, ItemRunEffect, ItemTemplate, PartyDungeonRun,
    PartyEnrollment, PartyInventoryItem, PartyMember, PlayerCharacter, RoomAttempt,
)
from .language import normalized_sentences, repeats_previous_sentence


class PartyFirstFlowTests(TestCase):
    def setUp(self):
        teacher = get_user_model().objects.create_user(
            username="teacher", password="test-password",
        )
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.FANTASY_ROLES, title="Fantasy Roles",
        )
        self.session = GameSession.objects.create(
            teacher=teacher, game_template=game, title="Class",
            status=GameSession.Status.ACTIVE, current_step="party_setup",
        )
        self.teacher = teacher
        self.party = AdventuringParty.objects.create(session=self.session, name="Team One")
        self.students = [
            Participant.objects.create(session=self.session, display_name=name)
            for name in ("Ava", "Ben")
        ]
        self.dungeons = []
        for number in (1, 2):
            dungeon = Dungeon.objects.create(
                name=f"Dungeon {number}", slug=f"dungeon-{number}",
            )
            DungeonRoom.objects.create(
                dungeon=dungeon, number=1, room_type=DungeonRoom.RoomType.TRAP,
                difficulty=2,
            )
            self.dungeons.append(dungeon)
        self.character_class = CharacterClass.objects.create(
            name="Scout", slug="scout",
        )

    def guest(self, participant):
        client = Client()
        browser_session = client.session
        browser_session["participant_id"] = participant.pk
        browser_session.save()
        return client

    def test_teacher_assigns_guests_before_character_creation(self):
        client = Client()
        client.force_login(self.teacher)
        url = reverse("fantasy_roles:teacher_party_setup", args=[self.session.join_code])
        self.assertContains(client.get(url), "Waiting for assignment")
        response = client.post(url, {
            "action": "add_member", "party_id": self.party.pk,
            "participant_id": self.students[0].pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(PartyEnrollment.objects.filter(
            party=self.party, participant=self.students[0],
        ).exists())
        self.assertFalse(PlayerCharacter.objects.exists())
        self.assertContains(client.get(url), "Ava")

    def test_teacher_adds_late_joiner_to_in_progress_party_with_open_slot(self):
        PartyEnrollment.objects.create(party=self.party, participant=self.students[0])
        first_character = PlayerCharacter.objects.create(
            session=self.session, participant=self.students[0],
            character_class=self.character_class, character_name="Ava Hero",
            backstory="An early explorer.",
        )
        PartyMember.objects.create(party=self.party, character=first_character)
        PartyDungeonRun.objects.create(
            party=self.party, dungeon=self.dungeons[0],
            status=PartyDungeonRun.Status.ACTIVE,
        )
        teacher_client = Client()
        teacher_client.force_login(self.teacher)
        setup_url = reverse("fantasy_roles:teacher_party_setup", args=[self.session.join_code])
        self.assertContains(teacher_client.get(setup_url), "Add to party")
        response = teacher_client.post(setup_url, {
            "action": "add_member", "party_id": self.party.pk,
            "participant_id": self.students[1].pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(PartyEnrollment.objects.filter(
            party=self.party, participant=self.students[1],
        ).exists())

        create_url = reverse("fantasy_roles:character_create", args=[self.session.join_code])
        student_client = self.guest(self.students[1])
        self.assertRedirects(
            student_client.get(reverse(
                "fantasy_roles:party_lobby", args=[self.session.join_code],
            )), create_url, fetch_redirect_response=False,
        )
        self.assertEqual(student_client.get(create_url).status_code, 200)
        student_client.post(create_url, {
            "character_class": self.character_class.pk,
            "visual_variant": PlayerCharacter.VisualVariant.FEMALE,
            "character_name": "Ben Hero",
            "english_level": PlayerCharacter.EnglishLevel.LEVEL_2,
            "backstory": "First idea. Second idea. Third idea. Fourth idea. Fifth idea.",
        })
        self.assertTrue(PartyMember.objects.filter(
            party=self.party, character__participant=self.students[1],
        ).exists())

    def test_teacher_cannot_add_late_joiner_to_full_party(self):
        participants = self.students + [
            Participant.objects.create(session=self.session, display_name=name)
            for name in ("Cleo", "Diego", "Eli")
        ]
        for participant in participants[:4]:
            PartyEnrollment.objects.create(party=self.party, participant=participant)
        PartyDungeonRun.objects.create(
            party=self.party, dungeon=self.dungeons[0],
            status=PartyDungeonRun.Status.ACTIVE,
        )
        client = Client()
        client.force_login(self.teacher)
        setup_url = reverse("fantasy_roles:teacher_party_setup", args=[self.session.join_code])
        self.assertNotContains(client.get(setup_url), "Add to party")
        response = client.post(setup_url, {
            "action": "add_member", "party_id": self.party.pk,
            "participant_id": participants[4].pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(PartyEnrollment.objects.filter(
            participant=participants[4],
        ).exists())

    def test_every_member_votes_and_tie_requires_revote(self):
        for student in self.students:
            PartyEnrollment.objects.create(party=self.party, participant=student)
        url = reverse("fantasy_roles:student_dungeon_select", args=[self.session.join_code])
        clients = [self.guest(student) for student in self.students]
        self.assertContains(clients[0].get(url), "Vote for your dungeon")
        clients[0].post(url, {"dungeon_id": self.dungeons[0].pk})
        self.assertFalse(PartyDungeonRun.objects.exists())
        clients[1].post(url, {"dungeon_id": self.dungeons[1].pk})
        self.assertFalse(PartyDungeonRun.objects.exists())
        self.assertEqual(DungeonVote.objects.count(), 0)
        clients[0].post(url, {"dungeon_id": self.dungeons[0].pk})
        clients[1].post(url, {"dungeon_id": self.dungeons[0].pk})
        run = PartyDungeonRun.objects.get(party=self.party)
        self.assertEqual(run.dungeon, self.dungeons[0])
        self.assertEqual(run.status, PartyDungeonRun.Status.SELECTED)

    def test_characters_follow_vote_and_last_character_starts_run(self):
        for student in self.students:
            PartyEnrollment.objects.create(party=self.party, participant=student)
        vote_url = reverse("fantasy_roles:student_dungeon_select", args=[self.session.join_code])
        create_url = reverse("fantasy_roles:character_create", args=[self.session.join_code])
        clients = [self.guest(student) for student in self.students]
        self.assertRedirects(
            clients[0].get(create_url),
            reverse("fantasy_roles:party_lobby", args=[self.session.join_code]),
            fetch_redirect_response=False,
        )
        for client in clients:
            client.post(vote_url, {"dungeon_id": self.dungeons[0].pk})
        for index, client in enumerate(clients):
            response = client.post(create_url, {
                "character_class": self.character_class.pk,
                "visual_variant": PlayerCharacter.VisualVariant.FEMALE,
                "character_name": f"Hero {index}",
                "english_level": PlayerCharacter.EnglishLevel.LEVEL_2,
                "backstory": "First idea. Second idea. Third idea. Fourth idea. Fifth idea.",
            })
            self.assertEqual(response.status_code, 302)
            run = PartyDungeonRun.objects.get(party=self.party)
            self.assertEqual(run.status, (
                PartyDungeonRun.Status.SELECTED if index == 0 else PartyDungeonRun.Status.ACTIVE
            ))
        self.assertEqual(PartyMember.objects.filter(party=self.party).count(), 2)
        self.party.refresh_from_db()
        self.assertIsNotNone(self.party.current_dm_id)


class ConsecutiveWritingTests(TestCase):
    def setUp(self):
        teacher = get_user_model().objects.create_user(username="writing-teacher")
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.FANTASY_ROLES, title="Fantasy Roles",
        )
        self.session = GameSession.objects.create(
            teacher=teacher, game_template=game, title="Writing test",
            status=GameSession.Status.ACTIVE,
        )
        self.participant = Participant.objects.create(
            session=self.session, display_name="Ava",
        )
        self.character_class = CharacterClass.objects.create(name="Scout", slug="scout")
        self.character = PlayerCharacter.objects.create(
            session=self.session, participant=self.participant,
            character_class=self.character_class, character_name="Ava Hero",
            backstory="A brave explorer.",
        )
        self.party = AdventuringParty.objects.create(session=self.session, name="Team")
        PartyMember.objects.create(party=self.party, character=self.character)
        self.dungeon = Dungeon.objects.create(name="Test Dungeon", slug="test-dungeon")
        self.run = PartyDungeonRun.objects.create(
            party=self.party, dungeon=self.dungeon, status=PartyDungeonRun.Status.ACTIVE,
            current_turn_character=self.character,
        )
        self.room = DungeonRunRoom.objects.create(
            run=self.run, room_number=1, room_type=DungeonRunRoom.RoomType.COMBAT,
        )
        self.run.current_room = self.room
        self.run.save(update_fields=["current_room"])

    def test_sentence_matching_ignores_case_punctuation_and_spacing(self):
        self.assertEqual(normalized_sentences("I can attack!  We move now."), {
            "i can attack", "we move now",
        })
        self.assertEqual(normalized_sentences("I can attack!"),
                         normalized_sentences("  i CAN   attack. "))

    def test_repeated_sentence_is_rejected_before_room_action_is_saved(self):
        RoomAttempt.objects.create(
            room=self.room, character=self.character,
            action_type=RoomAttempt.ActionType.BASIC_ATTACK,
            production_response="I can attack. We move now.",
        )
        client = Client()
        browser_session = client.session
        browser_session["participant_id"] = self.participant.pk
        browser_session.save()
        response = client.post(
            reverse("fantasy_roles:submit_room_action", args=[self.session.join_code]),
            {"action_type": RoomAttempt.ActionType.BASIC_ATTACK,
             "production_response": "I CAN attack! Then I run."},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(RoomAttempt.objects.filter(room=self.room).count(), 1)
        self.character.refresh_from_db()
        self.assertEqual(self.character.current_action_points,
                         self.character_class.action_points)

    def test_new_sentence_is_allowed_after_previous_action(self):
        RoomAttempt.objects.create(
            room=self.room, character=self.character,
            action_type=RoomAttempt.ActionType.BASIC_ATTACK,
            production_response="I can attack.",
        )
        self.assertFalse(repeats_previous_sentence(
            self.character, "I can defend the party.",
        ))

    def test_room_attempt_records_actual_resource_change_for_animation(self):
        life_before = self.character.current_life
        ap_before = self.character.current_action_points
        client = Client()
        browser_session = client.session
        browser_session["participant_id"] = self.participant.pk
        browser_session.save()

        response = client.post(
            reverse("fantasy_roles:submit_room_action", args=[self.session.join_code]),
            {"action_type": RoomAttempt.ActionType.BASIC_ATTACK,
             "production_response": "I strike the enemy with my sword."},
        )

        self.assertEqual(response.status_code, 302)
        attempt = RoomAttempt.objects.get(room=self.room)
        self.character.refresh_from_db()
        self.assertEqual(attempt.resource_snapshot, {
            "life_before": life_before,
            "life_after": self.character.current_life,
            "ap_before": ap_before,
            "ap_after": self.character.current_action_points,
        })

    def test_room_skill_attempt_records_ap_cost_for_animation(self):
        skill = ClassSkill.objects.create(
            character_class=self.character_class,
            name="Opening Strike",
            ap_cost=1,
            effect_code=ClassSkill.EffectCode.ROOM_REDUCE_DIFFICULTY,
            effect_value=1,
        )
        ap_before = self.character.current_action_points
        client = Client()
        browser_session = client.session
        browser_session["participant_id"] = self.participant.pk
        browser_session.save()

        response = client.post(
            reverse("fantasy_roles:submit_room_action", args=[self.session.join_code]),
            {"action_type": RoomAttempt.ActionType.SKILL,
             "skill_id": skill.pk,
             "production_response": "I use my skill to strike the enemy."},
        )

        self.assertEqual(response.status_code, 302)
        attempt = RoomAttempt.objects.get(room=self.room)
        self.character.refresh_from_db()
        self.assertEqual(attempt.resource_snapshot["ap_before"], ap_before)
        self.assertEqual(attempt.resource_snapshot["ap_after"], ap_before - skill.ap_cost)
        self.assertEqual(attempt.resource_snapshot["ap_after"],
                         self.character.current_action_points)

    def test_party_item_records_every_ap_gain_for_animation(self):
        second_participant = Participant.objects.create(
            session=self.session, display_name="Ben",
        )
        second_character = PlayerCharacter.objects.create(
            session=self.session, participant=second_participant,
            character_class=self.character_class, character_name="Ben Hero",
            backstory="Another explorer.",
        )
        PartyMember.objects.create(party=self.party, character=second_character)
        self.character.current_action_points = 1
        self.character.save(update_fields=["current_action_points"])
        second_character.current_action_points = 0
        second_character.save(update_fields=["current_action_points"])
        item = ItemTemplate.objects.create(
            name="Energy Flask", effect_text="Restores party AP",
            effect_code=ItemTemplate.EffectCode.RESTORE_AP_PARTY,
            effect_value=2,
        )
        inventory = PartyInventoryItem.objects.create(
            party=self.party, item=item, quantity=1,
        )
        client = Client()
        browser_session = client.session
        browser_session["participant_id"] = self.participant.pk
        browser_session.save()

        response = client.post(
            reverse("fantasy_roles:use_room_item", args=[self.session.join_code]),
            {"inventory_item_id": inventory.pk},
        )

        self.assertEqual(response.status_code, 302)
        attempt = RoomAttempt.objects.get(room=self.room)
        gains = {entry["name"]: entry for entry in attempt.resource_snapshot["party"]}
        self.assertEqual(gains["Ava Hero"]["ap_before"], 1)
        self.assertEqual(gains["Ava Hero"]["ap_after"], 3)
        self.assertEqual(gains["Ben Hero"]["ap_before"], 0)
        self.assertEqual(gains["Ben Hero"]["ap_after"], 2)

    def test_latest_boss_response_supersedes_earlier_room_response(self):
        RoomAttempt.objects.create(
            room=self.room, character=self.character,
            action_type=RoomAttempt.ActionType.BASIC_ATTACK,
            production_response="I can attack.",
        )
        boss = BossTemplate.objects.create(
            dungeon=self.dungeon, normal_name="Dragon",
        )
        encounter = BossEncounter.objects.create(
            run=self.run, boss=boss, current_life=30,
        )
        BossActionLog.objects.create(
            encounter=encounter, actor_type=BossActionLog.ActorType.PLAYER,
            action_type=BossActionLog.ActionType.BASIC_ATTACK,
            character=self.character, production_response="I shield my friend.",
        )
        self.assertTrue(repeats_previous_sentence(
            self.character, "I SHIELD my friend!",
        ))
        self.assertFalse(repeats_previous_sentence(
            self.character, "I can attack.",
        ))


class SequentialRoomNavigationTests(TestCase):
    def setUp(self):
        teacher = get_user_model().objects.create_user(username="navigation-teacher")
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.FANTASY_ROLES, title="Fantasy Roles",
        )
        self.session = GameSession.objects.create(
            teacher=teacher, game_template=game, title="Navigation test",
            status=GameSession.Status.ACTIVE,
        )
        self.party = AdventuringParty.objects.create(session=self.session, name="Team")
        character_class = CharacterClass.objects.create(name="Scout", slug="scout")
        self.characters = []
        self.clients = []
        for name in ("Ava", "Ben"):
            participant = Participant.objects.create(session=self.session, display_name=name)
            character = PlayerCharacter.objects.create(
                session=self.session, participant=participant,
                character_class=character_class, character_name=name,
                backstory="An explorer.",
            )
            PartyMember.objects.create(party=self.party, character=character)
            client = Client()
            browser_session = client.session
            browser_session["participant_id"] = participant.pk
            browser_session.save()
            self.characters.append(character)
            self.clients.append(client)
        self.party.current_dm = self.characters[0]
        self.party.save(update_fields=["current_dm"])
        dungeon = Dungeon.objects.create(name="Route Dungeon", slug="route-dungeon")
        self.run = PartyDungeonRun.objects.create(
            party=self.party, dungeon=dungeon, status=PartyDungeonRun.Status.ACTIVE,
        )
        self.rooms = [
            DungeonRunRoom.objects.create(
                run=self.run, room_number=number,
                room_type=DungeonRunRoom.RoomType.COMBAT,
            )
            for number in (1, 2, 3)
        ]
        self.run.current_room = self.rooms[0]
        self.run.save(update_fields=["current_room"])
        self.url = reverse(
            "fantasy_roles:continue_to_next_room", args=[self.session.join_code],
        )

    def test_only_leader_can_continue_after_room_is_cleared(self):
        self.assertEqual(self.clients[0].post(self.url).status_code, 302)
        self.run.refresh_from_db()
        self.assertEqual(self.run.current_room, self.rooms[0])

        self.rooms[0].is_cleared = True
        self.rooms[0].save(update_fields=["is_cleared"])
        self.assertEqual(self.clients[1].post(self.url).status_code, 302)
        self.run.refresh_from_db()
        self.assertEqual(self.run.current_room, self.rooms[0])

        self.assertEqual(self.clients[0].post(self.url).status_code, 302)
        self.run.refresh_from_db()
        self.assertEqual(self.run.current_room, self.rooms[1])

    def test_continue_uses_next_numbered_room_and_cannot_skip_it(self):
        self.rooms[0].is_cleared = True
        self.rooms[0].save(update_fields=["is_cleared"])
        self.clients[0].post(self.url)
        self.clients[0].post(self.url)
        self.run.refresh_from_db()
        self.assertEqual(self.run.current_room, self.rooms[1])

    def test_progress_rail_renders_and_only_leader_sees_continue(self):
        self.rooms[0].is_cleared = True
        self.rooms[0].save(update_fields=["is_cleared"])
        page_url = reverse(
            "fantasy_roles:student_dungeon_detail", args=[self.session.join_code],
        )
        leader_page = self.clients[0].get(page_url)
        self.assertContains(leader_page, "Dungeon Journey")
        self.assertContains(leader_page, "Continue to Next Room")
        self.assertContains(leader_page, "Final encounter")
        self.assertNotContains(leader_page, "Open dungeon map")
        follower_page = self.clients[1].get(page_url)
        self.assertContains(follower_page, "Waiting for the Leader to continue.")
        self.assertNotContains(follower_page, "Continue to Next Room")


class DungeonRetryTests(TestCase):
    def test_retry_creates_clean_run_and_changes_room_shuffle(self):
        teacher = get_user_model().objects.create_user(username="retry-teacher")
        game = GameTemplate.objects.create(
            code=GameTemplate.GameCode.FANTASY_ROLES, title="Fantasy Roles",
        )
        session = GameSession.objects.create(
            teacher=teacher, game_template=game, title="Retry test",
            status=GameSession.Status.ACTIVE,
        )
        participant = Participant.objects.create(session=session, display_name="Ava")
        character_class = CharacterClass.objects.create(name="Scout", slug="scout")
        character = PlayerCharacter.objects.create(
            session=session, participant=participant,
            character_class=character_class, character_name="Ava Hero",
            backstory="An explorer.",
        )
        party = AdventuringParty.objects.create(session=session, name="Team")
        PartyMember.objects.create(party=party, character=character)
        dungeon = Dungeon.objects.create(name="Retry Dungeon", slug="retry-dungeon")
        source_rooms = [
            DungeonRoom.objects.create(
                dungeon=dungeon, number=number,
                room_type=DungeonRoom.RoomType.COMBAT,
            )
            for number in (1, 2, 3)
        ]
        run = PartyDungeonRun.objects.create(
            party=party, dungeon=dungeon, status=PartyDungeonRun.Status.FAILED,
        )
        previous_order = [source_rooms[1], source_rooms[2], source_rooms[0]]
        old_rooms = [
            DungeonRunRoom.objects.create(
                run=run, room_number=number, source_room=source_room,
                room_type=DungeonRunRoom.RoomType.COMBAT,
            )
            for number, source_room in enumerate(previous_order, 1)
        ]
        run.current_room = old_rooms[0]
        run.save(update_fields=["current_room"])
        RoomAttempt.objects.create(
            room=old_rooms[0], character=character,
            action_type=RoomAttempt.ActionType.BASIC_ATTACK,
            production_response="I attack.",
        )
        boss = BossTemplate.objects.create(dungeon=dungeon, normal_name="Dragon")
        encounter = BossEncounter.objects.create(
            run=run, boss=boss, current_life=0, status=BossEncounter.Status.LOST,
        )
        BossCombatEffect.objects.create(
            encounter=encounter, target_type=BossCombatEffect.TargetType.PLAYER,
            target_character=character,
            effect_code=BossCombatEffect.EffectCode.PLAYER_SKIP_TURN,
        )
        item = ItemTemplate.objects.create(
            name="Shield", effect_text="Protection",
            effect_code=ItemTemplate.EffectCode.RUN_DAMAGE_REDUCTION,
        )
        ItemRunEffect.objects.create(
            run=run, item=item, effect_code=item.effect_code, value=2,
        )
        PartyInventoryItem.objects.create(party=party, item=item)
        character.current_life = 0
        character.current_action_points = 0
        character.room_skill_ap_penalty = 2
        character.save(update_fields=[
            "current_life", "current_action_points", "room_skill_ap_penalty",
        ])

        client = Client()
        client.force_login(teacher)
        retry_url = reverse("fantasy_roles:retry_dungeon_run", args=[session.join_code, run.pk])
        with patch("fantasy_roles.services.random.shuffle"):
            response = client.post(retry_url)
        self.assertEqual(response.status_code, 302)
        new_run = PartyDungeonRun.objects.get(party=party)
        new_order = list(new_run.generated_rooms.order_by("room_number").values_list(
            "source_room_id", flat=True,
        ))
        self.assertNotEqual(new_run.pk, run.pk)
        self.assertEqual(new_run.dungeon, dungeon)
        self.assertNotEqual(new_order, [room.pk for room in previous_order])
        self.assertEqual(new_run.status, PartyDungeonRun.Status.ACTIVE)
        self.assertFalse(BossEncounter.objects.filter(run=new_run).exists())
        self.assertFalse(BossCombatEffect.objects.exists())
        self.assertFalse(ItemRunEffect.objects.exists())
        self.assertFalse(PartyInventoryItem.objects.filter(party=party).exists())
        self.assertFalse(RoomAttempt.objects.filter(room__run=new_run).exists())
        character.refresh_from_db()
        self.assertEqual(character.current_life, character_class.max_life)
        self.assertEqual(character.current_action_points, character_class.action_points)
        self.assertEqual(character.room_skill_ap_penalty, 0)
