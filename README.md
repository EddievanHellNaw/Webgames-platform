# Webgames Platform

A Django classroom platform for live, teacher-led games. Teachers sign in, choose an activity, open a session, and share its join code or QR link. Students join as guests with a display name; no student account is required. The teacher monitors progress and can download a CSV of classroom work.

The four games are Role Play, Treasure Hunt, Choose Your Own Adventure, and Fantasy Roles. Creator Studio currently builds reusable activities for the first three; Fantasy Roles content is configured outside Creator Studio.

This repository is a classroom/development project, not a production-ready student-data service. The interface is branded **Ludora**; app names in the code use `webgames_project` and the individual game names.

## Documentation map

- New teacher: start with [Teach a session](#teach-a-session), then the relevant game guide: [Role Play](webgames_project/roleplay/README.md), [Treasure Hunt](webgames_project/treasure_hunt/README.md), [Choose Your Own Adventure](webgames_project/choose_adventure/README.md), or [Fantasy Roles](webgames_project/fantasy_roles/README.md).
- Activity author: use [Creator Studio](#creator-studio). It covers Role Play, Treasure Hunt, and Adventure; Fantasy Roles content is configured outside the Studio.
- Python student or developer: use the [algorithms and data structures guide](webgames_project/docs/PYTHON_AND_ALGORITHMS.md), then the technical section of a game guide.
- Maintainer: see [Project structure](#project-structure), [Tests and checks](#tests-and-checks), and [Development and deployment boundaries](#development-and-deployment-boundaries).
- Maintainer deciding what to keep: see [Seed content and safe cleanup](#seed-content-and-safe-cleanup) and [Architecture audit](#architecture-audit).

## Run locally

The Django project and `manage.py` are inside [webgames_project/](webgames_project). Use a Python interpreter compatible with the pinned [requirements](webgames_project/requirements.txt). From the **repository root**, on Windows PowerShell:

```powershell
cd webgames_project
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

On macOS/Linux, replace the activation line with `source .venv/bin/activate`. Keep the remaining commands the same. If PowerShell blocks activation, call `.\.venv\Scripts\python.exe` in place of `python` for the subsequent commands.

Open `http://127.0.0.1:8000/accounts/login/`. A superuser can use Django admin at `/admin/`. The app does **not** create Game Template rows automatically: in admin, add one active **Game Template** for each code `ROLE_PLAY`, `TREASURE_HUNT`, `CHOOSE_ADVENTURE`, and `FANTASY_ROLES`, with a title. The dashboard lists these rows and disables inactive games. Create a teacher account in admin if you do not want to use the superuser for teaching. Teachers sign in; students join sessions as guests rather than signing up for accounts.

For the first playable class, publish or select suitable content for Role Play, Treasure Hunt, or Adventure. Fantasy Roles also needs active classes and dungeons configured through its existing admin/content setup. See the game guides above for prerequisites; a Game Template alone does not supply an activity.

Apply migrations after pulling schema changes with `python manage.py migrate`. The commands above operate in the project directory, alongside [manage.py](webgames_project/manage.py).

## Teach a session

1. Sign in and open the game dashboard at `/games/dashboard/`.
2. Select a game. For Role Play and Treasure Hunt, select a published situation or exhibition first. For Choose Your Own Adventure, select a published story in its story setup screen. Fantasy Roles opens a session directly.
3. In the teacher lobby, share the join link, QR code, or session code. Students enter their names on the join page. A student ID is optional; if used, it must be unique within that session.
4. Start the session and follow the game-specific teacher screen. Role Play assigns roles; Choose Your Own Adventure requires team setup and character selection before the story begins. For Fantasy Roles, organize students into parties; each party votes for a dungeon before its members create characters.
5. Use the monitor's **Export student work (CSV)** link when you want feedback or review data. Treasure Hunt calls the link **Export answers (CSV)**.

From the dashboard, open **Session history** to revisit any session you ran. Each report shows participation, common structured choices or answers where available, and a short written-work preview. Download the game's CSV for every response. When class is over, open that session's report and choose **End session**; the report and CSV remain available afterward. Ending closes joining and game access; it does not delete the session's records.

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

Students join teacher-organized parties, vote for a dungeon, create characters, and explore together. Each member has one changeable vote until everyone votes; a tie triggers a revote. The first created character becomes the initial **leader**, whom the teacher can change. A colored room-progression rail shows the randomized challenges in numbered slots; after each room is cleared, the leader presses Continue to advance and still controls boss start. The leader does not choose the dungeon alone. Teachers review characters, manage parties, and watch dungeon progress and room attempts. The CSV has one row per student's room attempt or player boss action, including the action, language prompt and response, and result. Students who have not started or have no actions also appear. Fantasy Roles is not yet editable in Creator Studio; its classes, dungeons, and related content use the existing admin/content setup. See the [Fantasy Roles guide](webgames_project/fantasy_roles/README.md) for party management and dungeon algorithms.

## Creator Studio

Open `/creator/` while signed in as a teacher. **My Content** lists only activities you own; published activities can be selected by other teachers in game setup. New activities are drafts and do not appear in game setup until published. The editor lists missing requirements in its **Publication** section. Publish when the checklist is clear. Unpublish before changing child content. Editing is locked while a session using that activity is in the lobby or active; end that session first.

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

The session report is a live summary, not a frozen gradebook. It shows up to eight common-answer/choice buckets per group and short written examples; the game-specific CSV is the fuller review format. Saved guest display names, optional student IDs, written work, and downloaded CSVs should be treated as classroom data. A recovery code grants access to one guest's place for a short time, so share it privately.

## Project structure

The Django URL configuration in [webgames_project/urls.py](webgames_project/webgames_project/urls.py) connects these apps:

| Area | Responsibility |
| --- | --- |
| [accounts/](webgames_project/accounts) | Teacher/admin user model and authentication integration. |
| [games/](webgames_project/games) | Available game templates and teacher dashboard. |
| [sessions/](webgames_project/sessions) | Join codes, guest participants, lobby, recovery, history, analytics, and CSV helpers. |
| [creator/](webgames_project/creator) | Teacher-owned activity builders, publication checks, and deletion safeguards. |
| [roleplay/](webgames_project/roleplay), [treasure_hunt/](webgames_project/treasure_hunt), [choose_adventure/](webgames_project/choose_adventure), [fantasy_roles/](webgames_project/fantasy_roles) | Game models, views, templates, and game-specific behavior. |
| [templates/](webgames_project/templates), [static/](webgames_project/static) | Shared interface templates and assets; game apps also include their own templates/static files. |

The reusable activity (situation, exhibition, or story) is distinct from the **session** that a particular class plays. A session belongs to a teacher and has a status (`LOBBY`, `ACTIVE`, or `ENDED`); its participants and game-specific run hold the class's progress. See the [session models](webgames_project/sessions/models.py) and [algorithms guide](webgames_project/docs/PYTHON_AND_ALGORITHMS.md) for the flow and data structures.

## Architecture audit

### Request and data flow

1. [manage.py](webgames_project/manage.py) loads [settings](webgames_project/webgames_project/settings.py); the [root URLconf](webgames_project/webgames_project/urls.py) dispatches to the shared apps and four game apps. Django templates render server-side pages, and the ORM persists state in SQLite. There is no separate API service or task queue in this repository.
2. A signed-in teacher sees [GameTemplate](webgames_project/games/models.py) records on the dashboard. [create_session](webgames_project/sessions/views.py) creates a `GameSession` in `LOBBY`; Role Play and Treasure Hunt create their game-specific run with a selected activity immediately, Adventure configures its story/teams in its setup flow, and Fantasy Roles begins party setup and voting after start.
3. The join-code URL resolves a session. [join_session](webgames_project/sessions/views.py) resumes a browser-bound guest, validates a one-use signed recovery code, or creates a [Participant](webgames_project/sessions/models.py). A nonblank student ID is unique *within* a session. Active late joining is game-dependent; ended sessions reject access. Teacher start changes the shared status to `ACTIVE` and sets `current_step`, which routes participants to a game screen.
4. Game views validate actions and persist game-specific state: [Role Play](webgames_project/roleplay/models.py) has rounds, assignments, and record responses; [Treasure Hunt](webgames_project/treasure_hunt/models.py) has per-participant reports; [Adventure](webgames_project/choose_adventure/models.py) has teams, decisions, scores, and written responses; [Fantasy Roles](webgames_project/fantasy_roles/models.py) has characters, parties, dungeon runs, attempts, and boss actions. Ending a shared session preserves those rows. [Analytics](webgames_project/sessions/analytics.py) calculates a live summary, while game-specific CSV exporters provide detailed records.
5. [Creator Studio](webgames_project/creator/views.py) is the authoring side for three games: draft content, child editors, publication checks, then public selection by teachers. It locks edits during lobby/active use and blocks deletion once any run references an activity. Fantasy Roles and Role Play record templates still depend on admin/content setup outside the Studio.

### Data structures and algorithms in the live paths

| Structure / algorithm | Where it is used | Consequence |
| --- | --- | --- |
| Relational rows, foreign keys, one-to-one runs, uniqueness constraints | [Session](webgames_project/sessions/models.py) and game models | Durable shared state; database constraints backstop duplicate guest IDs, reports, memberships, and decisions. ORM query count matters more than Python lookup cost for many requests. |
| `list` plus shuffle/sample and a bounded retry | [Role assignment](webgames_project/roleplay/services.py) expands role copies into slots and tries up to 200 shuffles to avoid last round's role. | Preserves capacity and yields a valid random allocation, but the retry heuristic does not prove that a no-repeat allocation is impossible. Market Match has a slug-specific pair/trio rule tied to the seeded role order and names. |
| Directed graph, LIFO list, visited `set` | [Adventure publication](webgames_project/creator/adventure_builder.py) checks reachability from the start station. | Roughly O(V + E) in-memory traversal; at least one ending being reachable does not prove that every path terminates. |
| Ordered route scan, score `dict`, flag `set`, replayed decision log | [Adventure services](webgames_project/choose_adventure/services.py) select the first matching automatic route, apply score/flag deltas, and rebuild state for undo/rewind. | Flexible branching without new columns for each weight; route order, stable keys, and preserved choice definitions affect historical replay. A 20-transition guard limits automatic loops. |
| Source-ID-to-run-room `dict` and shuffled room `list` | [Dungeon generation](webgames_project/fantasy_roles/services.py) keeps authored connections but changes room content. | Average O(1) lookup while rebuilding edges; approximate O(V + E) in-memory mapping, plus database I/O. The separate connected-grid helper is not the active generation path. |
| JSON answer `dict`, `Counter`, bounded top-N | [Treasure reports](webgames_project/treasure_hunt/models.py) key answers by question code; [analytics](webgames_project/sessions/analytics.py) groups common responses and choices. | Flexible questions and compact summaries, but JSON keys and live labels depend on stable source content; the top-eight summary is not a full archive or gradebook. |

The [algorithms guide](webgames_project/docs/PYTHON_AND_ALGORITHMS.md) has diagrams, examples, and per-game trade-offs. Complexity estimates above exclude ORM queries, database writes, and template rendering.

### Maintainability and correctness findings

| Priority | Finding | Practical next step |
| --- | --- | --- |
| High before real deployment | [Development settings](webgames_project/webgames_project/settings.py) use `DEBUG=True`, a committed secret, local SQLite/media, and development/tunnel hosts. | Introduce environment-specific settings, secret management, HTTPS and media handling, backups, and a data-retention policy before using real student data on a public server. |
| Medium | The shared [session views](webgames_project/sessions/views.py) branch on game code for creation, start, join, and routing. [Fantasy Roles views](webgames_project/fantasy_roles/views.py) contain many thousands of lines of UI orchestration and game rules. | Extract small game-specific lifecycle handlers and testable domain services as new behavior is added; keep ownership/status checks at each endpoint. Avoid a broad rewrite without a behavioral test baseline. |
| Medium | Historical reports read current activity labels and some game state is rebuilt from current story definitions. [Role assignment](webgames_project/roleplay/services.py) snapshots cards, but that protection is not universal. | Preserve immutable activity versions or response-time labels if stable historical evidence is required; CSV downloads are the current fixed archive. |
| Medium | Several seed scripts update or delete child rows, and the custom Market Match assignment rule relies on a specific seeded slug/order/name convention. | Treat seeds as maintained content with explicit ownership and execution order; test special-case content after edits. Prefer stable identifiers over display-name prefixes for future rules. |
| Validate when scaling/concurrent use | Transactions and `select_for_update()` appear in joins and game actions, but the configured SQLite backend does not provide the same row-locking guarantees as a production database. | Before multi-worker deployment, exercise simultaneous joins, decisions, and turns against the intended database and verify constraints and idempotency there. |

This is a code-structure and flow audit, not a claim that every endpoint has been load-tested or security-reviewed. The modular app split and database constraints are useful foundations; the main pressure points are cross-game branching, large gameplay view modules, mutable source content, and development-only deployment configuration.

## Tests and checks

From [webgames_project/](webgames_project), run:

```powershell
python manage.py check
python manage.py test
```

The test command creates a separate test database; it is not a way to reset the local classroom database. For focused changes, run a Django test label such as `python manage.py test creator` or `python manage.py test sessions`. Game-specific tests live alongside each app. Documentation-only changes can be checked by reviewing Markdown links; no migration is required.

## Development and deployment boundaries

The current [settings](webgames_project/webgames_project/settings.py) use a local SQLite database and local uploaded media, with `DEBUG=True` and a hard-coded development secret. The configured hosts and trusted origins include development/tunnel entries. **Do not deploy these settings as-is or upload real student data to an exposed instance.** Production use needs separate configuration for secrets, hosts, HTTPS, static/media serving, storage and backups, access control, and data-retention policy. This repository does not currently provide a production deployment recipe or environment-variable configuration for those settings.

Creator Studio does not yet build Fantasy Roles content or Role Play record templates. Students are guests, not persistent student accounts. Historical reports depend on their source activities, so activities used by a session cannot be deleted through Creator Studio; unpublish them instead.

## For Python and algorithms classes

See [Python and algorithms in Webgames Platform](webgames_project/docs/PYTHON_AND_ALGORITHMS.md) for code-backed data-structure examples, trade-offs, classroom prompts, and Mermaid flowcharts of the session lifecycle and game systems.
