# Webgames Platform

A Django classroom platform for live, teacher-led games. Teachers sign in, choose an activity, open a session, and share its join code or QR link. Students join as guests with a display name; no student account is required. The teacher monitors progress and can download a CSV of classroom work.

The four games are Role Play, Treasure Hunt, Choose Your Own Adventure, and Fantasy Roles. Creator Studio currently builds reusable activities for the first three; Fantasy Roles content is configured outside Creator Studio.

## Run locally

Requires Python and the packages in [requirements.txt](webgames_project/requirements.txt). From the `webgames_project` directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/`. A superuser can use Django admin at `/admin/`. If the teacher dashboard has no games, add active **Game Template** records in admin for the codes `ROLE_PLAY`, `TREASURE_HUNT`, `CHOOSE_ADVENTURE`, and `FANTASY_ROLES`. Give each a title. Create a teacher user in admin if you do not want to use the superuser for teaching.

This checkout uses SQLite and local uploaded media. The checked-in development settings have `DEBUG=True` and a development secret key; **do not deploy them as-is**. Configure production secrets, hosts, storage, and static/media serving before using real student data outside a local environment.

Run the test suite with `python manage.py test`. Apply migrations after pulling changes with `python manage.py migrate`.

## Teach a session

1. Sign in and open the game dashboard at `/games/dashboard/`.
2. Select a game. For Role Play and Treasure Hunt, select a published situation or exhibition first. For Choose Your Own Adventure, select a published story in its story setup screen. Fantasy Roles opens a session directly.
3. In the teacher lobby, share the join link, QR code, or session code. Students enter their names on the join page. A student ID is optional; if used, it must be unique within that session.
4. Start the session and follow the game-specific teacher screen. Role Play assigns roles; Choose Your Own Adventure requires team setup and character selection before the story begins.
5. Use the monitor's **Export student work (CSV)** link when you want feedback or review data. Treasure Hunt calls the link **Export answers (CSV)**.

From the dashboard, open **Session history** to revisit any session you ran. Each report shows participation, common structured choices or answers where available, and a short written-work preview. Download the game's CSV for every response. When class is over, open that session's report and choose **End session**; the report and CSV remain available afterward. Ending prevents new student joins and stops new game work.

To clean up several classes at once, use **End all my active sessions** on Session history and confirm. This ends only your active sessions across all four games. It leaves lobby sessions, already-ended sessions, and other teachers' sessions unchanged. Past reports and CSV downloads remain available.

The analytics page counts saved work, not grades. Treasure Hunt's common-answer counts use submitted reports; CYOA choice and ending counts are per team; Role Play role counts cover all rounds. Open the detailed game monitor for individual progress, or download the CSV when you need the full record.

Reports are calculated from the saved session records; they are not frozen snapshots. Editing or removing an underlying activity later can change the labels shown for older sessions, so download a CSV when you need a fixed archive of a class.

Guests returning in the same browser normally resume their place. If they lose browser state, the teacher can use **Help a student rejoin** to generate a temporary recovery code. Fantasy Roles, Treasure Hunt, and Choose Your Own Adventure also admit new students after a session starts, where the game state permits it. Role Play does not admit new students once started; existing players can recover their session. Recovery codes should be shared only with the intended student.

### Role Play

Students receive private role cards, practice a situation, and may complete assigned records. The teacher monitor shows role viewing and record submission; the teacher can review a student's report and leave feedback. Starting a new round reassigns roles while retaining earlier reports. The CSV contains student, round, role, record, status, prompt/field, answer, and teacher feedback. It includes drafts and students who were not assigned a role. Private role briefings and secrets are not exported. See the [Role Play guide](webgames_project/roleplay/README.md) for teacher instructions and the assignment algorithm.

### Treasure Hunt

Students explore an exhibition of exhibits, then answer its report questions. Categories are teacher-defined, so an exhibition can cover jobs, patients, clues, or another topic. The teacher monitor tracks report status. Its CSV has one row per student, with submission status and one column per report question. See the [Treasure Hunt guide](webgames_project/treasure_hunt/README.md) for classroom steps and report data structures.

### Choose Your Own Adventure

Students join teams, select a character, read stations, make team decisions, and write individual responses. Choice cards can change built-in scores or custom teacher-defined weights; automatic routes test those scores, flags, or genre to choose the next station or ending. The teacher monitor shows team progress and written work, with controls to undo, rewind, or restart a team. The CSV has one row per student's written response (or a blank response row), along with team, character, ending, and the team's choice path. Team choices are shared context, not individual answers. See the [Adventure guide](webgames_project/choose_adventure/README.md) for story-building, teaching, and graph algorithms.

### Fantasy Roles

Students create characters, join parties, and explore dungeons together. Teachers review characters, manage parties, and watch dungeon progress and room attempts. The CSV has one row per student's room attempt or player boss action, including the action, language prompt and response, and result. Students who have not started or have no actions also appear. Fantasy Roles is not yet editable in Creator Studio; its classes, dungeons, and related content use the existing admin/content setup. See the [Fantasy Roles guide](webgames_project/fantasy_roles/README.md) for party management and dungeon algorithms.

## Creator Studio

Open `/creator/` while signed in as a teacher. Your activities are private to your Creator Studio library. New activities are drafts and do not appear in game setup until published. The editor lists missing requirements in its **Publication** section. Publish when the checklist is clear. Unpublish before changing child content. Editing is locked while a session using that activity is in the lobby or active; end that session first.

To remove an activity, choose **Delete** in **My Content** (or **Review deletion** in its editor), review the warning, and confirm. Only activities you created can be deleted. Deleting an unused activity permanently removes its builder content. An activity used by any session, even an ended one, cannot be deleted because past reports and student work depend on it; unpublish it instead to keep it out of future game setup. Fantasy Roles content is managed outside Creator Studio.

### Build a Role Play situation

1. Choose **New Role Play**. Enter a title, student briefing, language target, and optional summary or teacher notes.
2. Add role cards. Give each an objective, public information, optional private information and language support, and a number of available copies.
3. Ensure active roles provide at least two student slots and every active role has an objective.
4. Publish the situation, then select it when creating a Role Play session.

Role Play record templates, their fields, and role applicability are part of the game model but are **not yet editable in Creator Studio**. If you need students to submit structured records, configure those through Django admin before class. Role cards alone are sufficient for a role-playing session.

### Build a Treasure Hunt exhibition

1. Choose **New Treasure Hunt**. Enter its title, introduction, optional gallery heading, and report instructions.
2. Add exhibits. Each can have a category, caption, introduction, icon, and display order. Add named content sections to an exhibit; sections may be paragraphs or bullet lists.
3. Add report questions and mark important questions required.
4. Ensure there is at least one active exhibit and one question, then publish the exhibition.

Older job-hunt exhibits retain their job-specific fields when edited. New exhibits use general categories and sections, so the subject is not limited to jobs.

### Build a Choose Your Own Adventure story

1. Choose **New Choose Your Own Adventure**. Enter a title, English level, introduction, and optional cover, grammar focus, and description.
2. Add at least one active character for teams to select.
3. Add exactly one **start station**. A choice station presents decision cards; an automatic station follows routes; an ending station is terminal. Write scene text for each station.
4. For each choice station, add active choice cards and link each card to its next station. Built-in score changes and flags are optional.
5. To use custom weighted outcomes, add named weights such as *Trust*. Each team's weight starts at zero. Edit a choice card and **Assign weight** with a signed value: positive adds points, negative subtracts points. Cards can have no custom weights or several.
6. At an automatic station, add conditional routes. For a custom weight, edit the route and add a minimum, maximum, or both. Routes are checked in descending priority. Add an unconditional fallback route with lower priority so every team has a path.
7. Connect the start to at least one ending. Review the publication checklist and publish. The story then appears in Adventure setup.

An optional weight does nothing until a choice changes it or a route tests it. A route can combine multiple conditions; all must match. Test both high- and low-score paths before using a new story in class.

## CSV reports and privacy

CSV downloads are available only to the teacher who owns the session. They are UTF-8 with an Excel-compatible BOM, and student-written cells are escaped when they begin with spreadsheet formula characters. Exports reflect the current database when downloaded; download again after more work or feedback. Treat the files as student data and store or share them according to your school's policy.

## For Python and algorithms classes

See [Python and algorithms in Webgames Platform](webgames_project/docs/PYTHON_AND_ALGORITHMS.md) for code-backed data-structure examples, trade-offs, classroom prompts, and Mermaid flowcharts of the session lifecycle and game systems.
