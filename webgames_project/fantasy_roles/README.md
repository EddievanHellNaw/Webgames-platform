# Fantasy Roles

Fantasy Roles combines character creation, small parties, dungeon exploration, room challenges, and boss fights. Students practice language while describing actions and responding to prompts. Unlike the other three games, its classes, dungeons, and related content are not yet built in Creator Studio. The [main README](../../README.md) explains shared joining and Session history.

## For teachers

### Prepare and start

Check that active character classes and dungeons have been configured through Django admin or the project's existing content setup. Choose Fantasy Roles on the game dashboard, share the join code or QR link, and start the session. Students create characters after the session starts. The [character and party views](views.py) show this flow.

Open the teacher character list and party setup. Create parties, assign characters (up to four per party), and choose a current DM for each party. The DM is the party member allowed to select a dungeon and move between rooms. Students can join after the session starts; new arrivals still need a character and party assignment. If a returning student loses browser state, use the session's recovery-code flow.

### During play

The current DM selects an active dungeon for the party. The run copies the designed map positions and connections while shuffling room content. Students take turns acting in rooms, use class skills or inventory items when available, and write responses to language prompts. A party can move only after clearing its current room, and the destination must be connected. Boss fights have their own turns, abilities, and effects. The teacher dungeon screen shows party progress and recent actions; see the [dungeon views](views.py).

Before class, decide how much game explanation students need. A simple instruction is: *create a character, wait for a party, follow your DM, and explain your actions in English.* The teacher may need to help with party assignment, a missed turn, or a failed run. End the session when play is over; the history report and CSV remain available.

### Review student work

Use the teacher dungeon view's CSV export. It includes a row for each authored room attempt or player boss action, with student, character, party, dungeon, action, language prompt/response, and result. Students with no actions still appear. The past-session summary counts room and boss actions and shows short language samples; it is not a grade. See the [CSV exporter](views.py) and [session analytics](../sessions/analytics.py).

## For Python and algorithms classes

### Designed graph, randomized contents

A dungeon is a graph of room slots and connections in the [models](models.py). The active [generate_dungeon_run](services.py) reads designed slots, copies and shuffles the list of content rooms, creates run rooms in the original positions, and stores a dictionary from source slot ID to generated room. It then reconstructs each designed connection with that mapping. The topology stays fixed while challenges vary.

```mermaid
flowchart TD
    A[Designed rooms and connections] --> B[Copy and shuffle content list]
    B --> C[Create run rooms at designed positions]
    C --> D[Map source slot IDs to new rooms]
    D --> E[Recreate connections from ID map]
    E --> F[Party selects next connected room]
    F --> G{Current room cleared and target connected?}
    G -->|No| H[Keep party in current room]
    G -->|Yes| I[Move party]
    I --> J[Take turns and resolve challenges]
```

For `v` designed rooms and `e` connections, the in-memory copying/shuffling/mapping is roughly O(v + e), apart from database queries and writes. A dictionary makes looking up the generated counterpart of a source room average-case O(1); searching a list for every edge would be slower. The [move_to_room view](views.py) checks the connection in either direction before moving.

The [generate_connected_grid_edges helper](services.py) is a separate example of randomized graph construction with a frontier list and visited/edge sets. It is **not called by the current dungeon-run generator**. Use it as a comparison: a generated graph guarantees connectivity in a 3×3 grid, but a designed graph gives teachers tighter control over pacing and content.

### Turn and resource state

The [game views](views.py) track current turn, action points, life, inventory, room attempts, boss effects, and results in database models. Room actions reject an out-of-turn character. The [CSV export](views.py) groups action records by character ID in a dictionary, sorts each character's events by time, and writes a row even for a character with no actions. This is a practical example of joining and ordering heterogeneous event streams.

The benefit of keeping run state in the database is that several students can refresh and see the same party state. The trade-off is more transitions and edge cases: a turn must not be applied twice, and every action needs server-side validation. Game randomness also makes tests harder unless inputs or random choices are controlled.

### Try it in class

- Compare the designed dungeon graph with the unused connected-grid helper. Which gives more teacher control? Which gives more variation?
- Why does the connection check consider both `from_room → to_room` and `to_room → from_room`?
- Read the [Fantasy Roles tests](tests.py) and design a test for moving to a room with no connection.

See the [cross-game algorithms guide](../docs/PYTHON_AND_ALGORITHMS.md) for more data-structure examples.
