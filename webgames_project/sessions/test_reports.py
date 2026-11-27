"""Teacher CSV exports contain classroom work and never cross session ownership."""

import csv
import io

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from choose_adventure.models import (
    AdventureRun, AdventureStory, AdventureTeam, AdventureTeamMembership,
    AdventureWrittenResponse, StoryStation, TeamDecision,
)
from fantasy_roles.models import (
    AdventuringParty, BossActionLog, BossEncounter, BossTemplate, CharacterClass, Dungeon, DungeonRunRoom,
    PartyDungeonRun, PartyMember, PlayerCharacter, RoomAttempt,
)
from games.models import GameTemplate
from roleplay.models import (
    RoleAssignment, RoleCard, RolePlayRecordField, RolePlayRecordResponse,
    RolePlayRecordSubmission, RolePlayRecordTemplate, RolePlayRun, RolePlaySituation,
)
from sessions.models import GameSession, Participant
from sessions.reporting import csv_safe


class TeacherCsvReportTests(TestCase):
    def setUp(self):
        self.teacher = get_user_model().objects.create_user(username="report-teacher", password="test")
        self.other_teacher = get_user_model().objects.create_user(username="other-report-teacher", password="test")

    def session_for(self, code):
        game = GameTemplate.objects.create(code=code, title=code)
        return GameSession.objects.create(teacher=self.teacher, game_template=game, title="Class")

    def rows(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))

    def test_role_play_answers_and_drafts(self):
        session = self.session_for(GameTemplate.GameCode.ROLE_PLAY)
        participant = Participant.objects.create(session=session, display_name="=Formula")
        Participant.objects.create(session=session, display_name="Waiting")
        situation = RolePlaySituation.objects.create(title="Interview", slug="interview")
        role = RoleCard.objects.create(situation=situation, name="Candidate")
        run = RolePlayRun.objects.create(game_session=session, situation=situation)
        assignment = RoleAssignment.objects.create(run=run, participant=participant, role=role)
        template = RolePlayRecordTemplate.objects.create(situation=situation, title="Reflection")
        field = RolePlayRecordField.objects.create(template=template, label="What happened?")
        submission = RolePlayRecordSubmission.objects.create(assignment=assignment, template=template)
        RolePlayRecordResponse.objects.create(submission=submission, field=field, value="+Unexpected")
        url = reverse("roleplay:export_reports", args=[session.join_code])
        self.client.force_login(self.teacher)
        rows = self.rows(url)
        self.assertEqual(rows[1][0], "'=Formula")
        self.assertEqual(rows[1][6], "'+Unexpected")
        self.assertEqual(rows[1][4], "Draft")
        self.assertEqual(rows[2][4], "Not assigned")
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_adventure_written_responses_and_team_path(self):
        session = self.session_for(GameTemplate.GameCode.CHOOSE_ADVENTURE)
        participant = Participant.objects.create(session=session, display_name="Student")
        story = AdventureStory.objects.create(title="Signal", slug="signal", english_level=2)
        station = StoryStation.objects.create(story=story, title="Start", slug="start", story_text="Begin")
        run = AdventureRun.objects.create(session=session, story=story)
        team = AdventureTeam.objects.create(adventure_run=run, name="Team A", current_station=station)
        AdventureTeamMembership.objects.create(team=team, participant=participant)
        TeamDecision.objects.create(team=team, station=station, selected_by=participant)
        AdventureWrittenResponse.objects.create(
            team=team, participant=participant, station=station, text="@Read carefully",
        )
        url = reverse("choose_adventure:export_reports", args=[session.join_code])
        self.client.force_login(self.teacher)
        rows = self.rows(url)
        self.assertEqual(rows[1][0:2], ["Student", "Team A"])
        self.assertEqual(rows[1][5:7], ["Start", "'@Read carefully"])
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_fantasy_room_language_work_and_unstarted_student(self):
        session = self.session_for(GameTemplate.GameCode.FANTASY_ROLES)
        participant = Participant.objects.create(session=session, display_name="Player")
        Participant.objects.create(session=session, display_name="Waiting")
        character_class = CharacterClass.objects.create(name="Bard", slug="bard")
        character = PlayerCharacter.objects.create(
            session=session, participant=participant, character_class=character_class,
            character_name="Singer", backstory="A traveling bard",
        )
        party = AdventuringParty.objects.create(session=session, name="Party A")
        PartyMember.objects.create(party=party, character=character)
        dungeon = Dungeon.objects.create(name="Cave", slug="cave")
        run = PartyDungeonRun.objects.create(party=party, dungeon=dungeon)
        room = DungeonRunRoom.objects.create(
            run=run, room_number=1, name="Gate", room_type=DungeonRunRoom.RoomType.TRAP,
        )
        RoomAttempt.objects.create(
            room=room, character=character, action_type=RoomAttempt.ActionType.TRAP_ACTION,
            action_text="I inspect the gate", production_prompt="What do you see?",
            production_response="=A secret mark", result_text="Success",
        )
        boss = BossTemplate.objects.create(dungeon=dungeon, normal_name="Guardian")
        encounter = BossEncounter.objects.create(run=run, boss=boss, current_life=20)
        BossActionLog.objects.create(
            encounter=encounter, actor_type=BossActionLog.ActorType.PLAYER,
            action_type=BossActionLog.ActionType.BASIC_ATTACK, character=character,
            production_prompt="What do you say?", production_response="I challenge the guardian",
        )
        url = reverse("fantasy_roles:export_reports", args=[session.join_code])
        self.client.force_login(self.teacher)
        rows = self.rows(url)
        self.assertEqual(rows[1][0:5], ["Player", "Singer", "Party A", "Cave", "Gate"])
        self.assertEqual(rows[1][8], "'=A secret mark")
        self.assertEqual(rows[2][4:6], ["Guardian", "Boss: Basic Attack"])
        self.assertEqual(rows[2][8], "I challenge the guardian")
        self.assertEqual(rows[3][5], "Not started")
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_csv_safe_keeps_zero_and_escapes_formulas(self):
        self.assertEqual(csv_safe(0), "0")
        self.assertEqual(csv_safe("  -SUM(A1)"), "'  -SUM(A1)")
