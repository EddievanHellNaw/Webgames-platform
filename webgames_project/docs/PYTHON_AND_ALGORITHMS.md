# Python and algorithms in Webgames Platform

This guide is for a Python/data-structures-and-algorithms class. It connects classroom concepts to code that runs in this Django project. Read the [main README](../../README.md) first for the teacher and student workflow. The diagrams below are Mermaid source: paste a fenced `mermaid` block into a Mermaid-compatible Markdown viewer or the Mermaid Live Editor to render it.

The key distinction throughout: Django model objects are persisted database records; Python lists, dictionaries, sets, and counters are temporary in-memory structures used to decide what to save or show. A line that looks cheap in Python may still run a database query.

## 1. The shared game loop: state machine plus routing

The four games share [GameSession and Participant models](../sessions/models.py), the [session views](../sessions/views.py), and a [game code](../games/models.py). A session has `LOBBY`, `ACTIVE`, or `ENDED` status. A join code finds the session; a browser session stores the guest's participant ID. The game-specific views then own the actual play and saved work.

```mermaid
flowchart TD
    A[Teacher chooses game and activity] --> B[Create GameSession in LOBBY]
    B --> C[Share join code or QR link]
    C --> D{Student joins}
    D -->|Existing browser participant| E[Resume participant]
    D -->|New guest allowed| F[Create Participant]
    D -->|Recovery code| G[Validate signed code and nonce]
    G --> E
    F --> H[Waiting room]
    E --> H
    H --> I[Teacher starts session: ACTIVE]
    I --> J{Game code}
    J -->|Role Play| K[Assign roles and rounds]
    J -->|Treasure Hunt| L[Explore and submit report]
    J -->|Adventure| M[Teams, decisions, story stations]
    J -->|Fantasy Roles| N[Characters, parties, dungeon]
    K --> O[Saved game work]
    L --> O
    M --> O
    N --> O
    O --> P[Teacher ends session: ENDED]
    P --> Q[History, analytics, CSV remain]
```

The diagram shows the *conceptual* path, not every URL. New guests may join an active Treasure Hunt, Adventure, or Fantasy Roles session when the game's requirements are met; Role Play closes new joins once active. A returning browser is checked against the same session before being trusted. Recovery codes are signed, expire, and include a nonce that changes after use. See [join_session](../sessions/views.py) and the [session tests](../sessions/tests.py).

Why model status explicitly? It makes invalid transitions easier to reject and allows the same join page to route differently as the class advances. The cost is that every write endpoint must still check status; a UI-only disabled button is not an access rule.

## 2. Python collections: choosing the right shape

| Structure | Real use | Why it fits | Trade-off |
| --- | --- | --- | --- |
| `list` | The role-slot pool repeats a role according to `copies_available` in [role assignment](../roleplay/services.py); Adventure publication keeps a pending list of stations in [story_readiness](../creator/adventure_builder.py). | Preserves order and duplicates; supports shuffling or `pop()`. | Membership checks are linear; copying and shuffling use extra time/memory. |
| `dict` | Adventure `weight_scores` maps weight slug to score in [submit_team_decision](../choose_adventure/services.py). Treasure Hunt `answers` maps question code to text in the [report model](../treasure_hunt/models.py). | Direct lookup by a stable key, average-case O(1) in memory. | Keys must stay stable; a renamed question code or weight can make historical data harder to interpret. |
| `set` | Story traversal tracks visited stations in [story_readiness](../creator/adventure_builder.py); choice availability compares required and forbidden flags in [choice_is_available](../choose_adventure/services.py). | Fast membership and set operations; prevents revisiting a cycle. | Unordered and cannot represent repeated occurrences. |
| `Counter` / `defaultdict(Counter)` | [session_analytics](../sessions/analytics.py) groups answers, roles, choices, and endings. | Compact counting and grouping; `most_common(8)` makes a short report. | A count alone loses each student's context; CSV exports preserve full work. |
| Database relations / querysets | [GameSession](../sessions/models.py) relates teacher, game, and participants; each game has its own run and work records. | Durable, queryable, enforces keys and ownership. | Each query can incur I/O; `select_related`, `prefetch_related`, and bounded result sets matter. |

Approximate complexity here describes the in-memory operation, not the complete HTTP request. For example, `session.participants.count()` is a database count query, not `len()` on an already-loaded Python list.

## 3. Role Play: randomized assignment with constraints

In [assign_roles_to_run](../roleplay/services.py), the service loads participants and active roles, expands each role into one entry per available copy, and checks capacity. It shuffles candidate pools with `secrets.SystemRandom`, trying up to 200 times to avoid assigning a student the role they had in the previous round. If no candidate passes, it uses a valid shuffled assignment anyway. A special Market Match activity selects complete Product/Match pairs, with one extra role for an odd-sized class.

```mermaid
flowchart TD
    A[Load participants and active role cards] --> B[Expand role cards into available slots]
    B --> C{Enough slots?}
    C -->|No| X[Raise RoleAssignmentError]
    C -->|Yes| D{Market Match activity?}
    D -->|Yes| E[Select complete pairs; handle odd class]
    D -->|No| F[Shuffle pool and take N roles]
    E --> G{Different from previous round?}
    F --> G
    G -->|Yes| H[Save one assignment and role snapshot per student]
    G -->|No, attempts remain| D
    G -->|No, 200 tried| I[Accept a valid randomized assignment]
    I --> H
```

The diagram compresses the two separate bounded loops; each attempt re-creates a candidate. The operation is wrapped in `transaction.atomic()` and locks the run row. Existing assignments for a round are returned instead of generated again. `role_snapshot` captures the card text at assignment time, so a later card edit does not silently rewrite what a student saw.

For `n` students and `r` role slots, a standard attempt shuffles O(r) entries and compares O(n) assignments; at most 200 attempts are made, so the bounded in-memory work is O(200 × (r + n)), excluding database writes. This is simple and usually fast for classrooms, but it does **not guarantee** a no-repeat solution even when one exists. A bipartite-matching algorithm would give a stronger feasibility answer but is more complicated to teach and maintain.

## 4. Adventure: a directed graph, weighted edges, and replay

An Adventure story is a directed graph: [StoryStation](../choose_adventure/models.py) is a node; [StoryChoice and AutomaticRoute](../choose_adventure/models.py) link to destination nodes. Choices can modify built-in scores, a `weight_scores` dictionary, and story flags. Automatic routes are checked by descending priority; the first matching route wins. A route may have score bounds, flags, genre, and custom-weight conditions. If no route matches, the team remains at that automatic station. Runtime automatic routing raises an error after more than 20 transitions to limit loops. See [Adventure services](../choose_adventure/services.py).

```mermaid
flowchart TD
    A[Team at choice station] --> B[Load active choice]
    B --> C{Choice belongs here and is available?}
    C -->|No| X[Reject decision]
    C -->|Yes| D[Save TeamDecision]
    D --> E[Apply built-in score deltas, custom weights, flags]
    E --> F[Move to target station]
    F --> G{Ending?}
    G -->|Yes| H[Mark team finished]
    G -->|No| I{Automatic station?}
    I -->|No| J[Show next choice station]
    I -->|Yes| K[Check routes by priority]
    K --> L{First matching route?}
    L -->|Yes| M[Move to target; check ending or another AUTO]
    M --> G
    L -->|No| N[Stay at station for teacher attention]
```

The [publication check](../creator/adventure_builder.py) performs a stack-based graph traversal from the single start station. `pending` is a Python list used as a LIFO stack; `visited` is a set. It checks that **at least one** ending is reachable. This is approximately O(V + E) in graph terms, excluding ORM query costs. It does not prove that *every* branch terminates; cycles may be intentional. The editor also requires an unconditional fallback route for each automatic station. Students' decisions are persisted; [rebuild_team_state](../choose_adventure/services.py) resets the team and replays saved decisions in time/id order, which makes undo possible.

Pros: graph nodes and edges make branching content reusable; score dictionaries let teachers add a new weight without adding a database column; replay reconstructs derived state. Cons: cycles and unreachable nodes are easy to author; route priority changes results; replay depends on saved choice definitions still matching history. This is why used activities are protected from deletion in [Creator Studio](../creator/views.py).

## 5. Fantasy Roles: designed topology, shuffled content

The active [generate_dungeon_run](../fantasy_roles/services.py) reads designed dungeon room slots and connections, shuffles the content rooms, and places randomized content into the fixed slots. It maps original slot IDs to new run-room records in a dictionary, then rebuilds the links using that map. Thus the map's shape stays recognizable while the room contents vary. A transaction keeps the generated rooms and connections together.

```mermaid
flowchart LR
    A[Read designed room slots] --> B[Copy and shuffle room contents]
    B --> C[Create run rooms at original slot positions]
    C --> D[Map source slot ID to run room]
    D --> E[Read designed connections]
    E --> F[Reconnect mapped run rooms]
    F --> G[Playable dungeon run]
```

There is also a [generate_connected_grid_edges helper](../fantasy_roles/services.py) that builds a connected 3×3 grid with a visited set, frontier list, and extra edges. It is a useful *separate* graph-generation exercise, but it is **not called by the current run-generation path**. Do not present it as the algorithm currently deciding live dungeon connections. The designed-map approach is easier for teachers to control; a fully generated graph would offer more variation but need stronger constraints for pacing and content placement.

## 6. Treasure Hunt: dictionaries and validation

An [Exhibition](../treasure_hunt/models.py) has ordered exhibits, sections, and report questions. A [TreasureHuntReport](../treasure_hunt/models.py) stores answers as a JSON dictionary keyed by question code. The [save_report view](../treasure_hunt/views.py) builds that dictionary from current questions, trims answer length, checks required answers, and saves either a draft or a submitted report. It uses a transaction and row lock to prevent two browser tabs from submitting the same report twice.

This data shape is flexible: teachers can choose arbitrary questions without a schema migration. The downside is weaker database-level validation than one row per answer and dependence on stable codes. It is a useful comparison exercise: when would a normalized `ReportAnswer(question, report, text)` table be worth the extra joins?

## 7. Analytics: counting without grading

[session_analytics](../sessions/analytics.py) starts with a common summary shape and branches by game code. Treasure Hunt counts common **submitted** answers after trimming whitespace and folding case for answers up to 100 characters. Adventure counts choices and endings **per team**, not per student. Role Play counts roles across rounds. Fantasy Roles counts room/boss actions. The helper uses `Counter.most_common(8)` for short top-answer lists and caps written examples at 12. The full student record remains in the [CSV reports](../sessions/reporting.py).

```mermaid
flowchart TD
    A[Teacher opens owned session report] --> B[Read game code]
    B --> C{Which game?}
    C --> D[Treasure: submitted answers]
    C --> E[Role Play: roles and record responses]
    C --> F[Adventure: team choices and endings]
    C --> G[Fantasy Roles: room and boss actions]
    D --> H[Counter groups and short examples]
    E --> H
    F --> H
    G --> H
    H --> I[Render dashboard]
    I --> J[Optional full CSV export]
```

Pros: `Counter` and `defaultdict(Counter)` make aggregates compact; a common report format simplifies the UI. Cons: a normalized answer can combine phrasing that means different things, and a top-eight chart hides rare responses. Counts are feedback, not marks. Inspect the [analytics tests](../sessions/test_analytics.py) for examples of expected grouping.

## 8. Teaching prompts and small experiments

1. Trace a guest join from [join_session](../sessions/views.py) to a `Participant` record. Which checks stop a student from creating a duplicate participant? Why is the unique database constraint still needed after the Python check?
2. In [role assignment](../roleplay/services.py), construct a class/role configuration where no-repeat is impossible. Compare the bounded shuffle with a bipartite matching formulation.
3. Draw a story with a reachable ending and one endless branch. Would [story_readiness](../creator/adventure_builder.py) publish it? Explain why the runtime loop cap is a different safeguard.
4. Compare a list and a set for `visited` in the story graph. What happens to membership-check cost as the number of stations grows?
5. In [analytics](../sessions/analytics.py), explain why an Adventure team choice is counted once even if several students are on the team. What would change if the teacher wanted per-student votes?
6. In [Fantasy Roles services](../fantasy_roles/services.py), explain why mapping original slot IDs to generated rooms makes rebuilding edges simpler than searching the new room list each time.

These are descriptions of the current code, not a promise that every operation is optimal. For performance discussions, separate Python collection cost from database round trips, and use tests or measurements before proposing an optimization.
