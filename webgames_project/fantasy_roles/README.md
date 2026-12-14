# Fantasy Roles

Fantasy Roles combines character creation, small parties, dungeon exploration, room challenges, and boss fights. Students practice language while describing actions and responding to prompts. Unlike the other three games, its classes, dungeons, and related content are not yet built in Creator Studio. The [main README](../../README.md) explains shared joining and Session history.

## For teachers

### Prepare and start

Check that active character classes and dungeons have been configured through Django admin or the project's existing content setup. Choose Fantasy Roles on the game dashboard, share the join code or QR link, and start the session. Students join as guests, are assigned to parties, vote for a dungeon, and then create characters. The [character and party views](views.py) implement this order.

Open party setup to create parties and assign students (up to four per party). Each assigned student gets one dungeon vote and may change it until all party members vote. The dungeon with the most votes wins; a tie clears ballots for a new round. Then students create characters, which are attached to their preassigned parties. The first character created becomes the initial **leader**; the teacher can change the leader in party setup. Once every party member has a character, dungeon exploration starts. A teacher can add a late joiner to a party with an open slot even after its vote or dungeon run has started; the new student creates a character and joins that run without a new vote. Removing members after a completed vote remains restricted. If a returning student loses browser state, use the session's recovery-code flow.

### During play

The party's vote selects an active dungeon. Its run copies the designed room slots while shuffling room content. Students take turns acting in rooms, use class skills or inventory items when available, and write responses to language prompts. A colored progression rail shows the ordered rooms and their state. After clearing a room, the leader presses **Continue to Next Room**; the server advances to the next numbered slot. The leader still starts the boss encounter after all rooms are cleared. Boss fights have their own turns, abilities, and effects. The teacher dungeon screen shows party progress and recent actions; see the [dungeon views](views.py).

If a party fails, the teacher can retry the selected dungeon. Retry creates a new run for the same party and dungeon, restores character life and action points, clears inventory and temporary effects (including boss status effects), and reshuffles room content. When there is more than one room, the new room order differs from the failed attempt. The failed attempt's rooms, boss encounter, and action records are removed from the active run.

Before class, decide how much game explanation students need. A simple instruction is: *join your party, vote for a dungeon, create a character, follow your leader, and explain your actions in English.* The teacher may need to help with party assignment, a missed turn, or a failed run. End the session when play is over; the history report and CSV remain available.

### Review student work

Use the teacher dungeon view's CSV export. It includes a row for each authored room attempt or player boss action, with student, character, party, dungeon, action, language prompt/response, and result. Students with no actions still appear. The past-session summary counts room and boss actions and shows short language samples; it is not a grade. See the [CSV exporter](views.py) and [session analytics](../sessions/analytics.py).

## For Python and algorithms classes

### Designed slots, randomized contents

A dungeon stores room slots and connections in the [models](models.py). The active [generate_dungeon_run](services.py) reads designed slots, copies and shuffles the list of content rooms, creates run rooms in the original numbered positions, and stores a dictionary from source slot ID to generated room. It still reconstructs designed connections for legacy data, but player navigation now follows numbered slots, not graph edges. The progression order stays fixed while challenges vary.

```mermaid
flowchart TD
    A[Designed rooms and connections] --> B[Copy and shuffle content list]
    B --> C[Create run rooms at designed positions]
    C --> D[Map source slot IDs to new rooms]
    D --> E[Recreate connections from ID map]
    E --> F[Leader presses Continue]
    F --> G{Current room cleared and next slot exists?}
    G -->|No| H[Keep party in current room]
    G -->|Yes| I[Move party]
    I --> J[Take turns and resolve challenges]
```

For `v` designed rooms and `e` connections, the in-memory copying/shuffling/mapping is roughly O(v + e), apart from database queries and writes. A dictionary makes looking up the generated counterpart of a source room average-case O(1); searching a list for every edge would be slower. The [continue_to_next_room view](views.py) selects the lowest-numbered uncleared slot after the current room and verifies leader authorization and room completion.

The [generate_connected_grid_edges helper](services.py) is a separate example of randomized graph construction with a frontier list and visited/edge sets. It is **not called by the current dungeon-run generator**. The current student flow uses a linear progression, so this graph helper is useful for comparison rather than navigation.

### Turn and resource state

The [game views](views.py) track current turn, action points, life, inventory, room attempts, boss effects, and results in database models. Room actions reject an out-of-turn character. The [CSV export](views.py) groups action records by character ID in a dictionary, sorts each character's events by time, and writes a row even for a character with no actions. This is a practical example of joining and ordering heterogeneous event streams.

The benefit of keeping run state in the database is that several students can refresh and see the same party state. The trade-off is more transitions and edge cases: a turn must not be applied twice, and every action needs server-side validation. Game randomness also makes tests harder unless inputs or random choices are controlled.

### Try it in class

- Compare the designed dungeon graph with the unused connected-grid helper. Which gives more teacher control? Which gives more variation?
- Why is it useful to shuffle room content once at run creation rather than on every page refresh?
- Read the [Fantasy Roles tests](tests.py) and design a test that prevents skipping a room by posting to the Continue action early.

See the [cross-game algorithms guide](../docs/PYTHON_AND_ALGORITHMS.md) for more data-structure examples.
