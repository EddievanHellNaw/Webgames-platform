# Choose Your Own Adventure

Choose Your Own Adventure is a collaborative branching story. Students belong to teams, choose a character, make decisions together, and write individual responses. Decisions can change scores and flags, which may lead different teams to different endings. See the [main README](../../README.md) for the shared session and guest-recovery process.

## For teachers

### Build a story

1. In Creator Studio, create a story and add at least one active character.
2. Add exactly one start station and at least one ending. Choice stations show cards; automatic stations use routes; endings stop the story. Connect choice cards and routes to destinations within the same story.
3. Optionally define custom weights such as Trust. Give a choice card a positive or negative value for a weight. Automatic routes can test minimum and maximum values. Routes are checked by priority, so give conditional routes higher priority than an unconditional fallback.
4. Review the publication checklist, test several paths—including a low-score path—and publish. The [story builder](../creator/adventure_builder.py) checks for at least one reachable ending; it does not prove every possible branch ends.

### Run a session

Choose a published story from Adventure setup and share the lobby code. In the team setup screen, assign every student to a team or use automatic team generation. The automatic option accepts a target size of 2–8 and distributes shuffled students across teams. Begin character selection only after everyone has a team. Each team chooses a character; then begin the adventure once every team has one. See the [setup views](views.py).

Students read the current station together. One team decision advances the whole team; teammates cannot make a second decision for that same station. Students can also save their own written responses where the story provides a prompt. The teacher monitor shows team progress and individual writing. If a team makes a mistake, the teacher can undo the last decision, rewind, or restart the team's story using the controls in the [monitor views](views.py).

New students may join an active session once teams exist; they are assigned to a team with fewest members. A teacher can also provide a recovery code to an existing student. The session report summarizes endings and choices per **team**, not per student. The CSV includes each student's writing plus the team's character, path, and ending; a student without writing still gets a row. End the session when class is over.

### Facilitation idea

Pause before an important choice. Ask each team to justify its decision in English, then compare how different choices affect later scenes. Use the written-response export for individual feedback rather than assuming that one team choice represents every member's reasoning.

## For Python and algorithms classes

### Graph and traversal

The [story models](models.py) form a directed graph: `StoryStation` is a node; `StoryChoice` and `AutomaticRoute` point to destination nodes. The [publication check](../creator/adventure_builder.py) uses a `list` as a LIFO stack and a `set` of visited station IDs to search from the start for an ending. This is approximately O(V + E) in graph terms before database costs. A reachable ending is necessary, but one branch may still cycle forever.

### Weighted decisions and state

The [decision service](services.py) validates an active choice, prevents duplicate team decisions at a station, saves the choice, then updates built-in scores, custom `weight_scores` (a dictionary keyed by weight slug), and flags. Automatic routes are sorted by descending priority; the first one whose constraints match wins. Required/forbidden flags are compared with sets. If no route matches, the team stays at that station; if more than 20 automatic transitions occur, the service raises a loop error. Transactions and row locks protect team-state changes.

```mermaid
flowchart TD
    A[Team at station] --> B{Station type}
    B -->|Choice| C[Validate one available card]
    C --> D[Save TeamDecision]
    D --> E[Update scores, weights, flags]
    E --> F[Move to card destination]
    B -->|Automatic| G[Read routes by priority]
    F --> H{New station type}
    H -->|Automatic| G
    H -->|Ending| I[Finish team]
    H -->|Choice| A
    G --> J{Matching route?}
    J -->|Yes| K[Move to route destination]
    K --> H
    J -->|No| L[Remain here]
```

Saved `TeamDecision` rows are also an event history. The [rebuild service](services.py) resets derived state and replays decisions in order after an undo. This is easier to reason about than manually subtracting every score and flag effect, but replay assumes the saved choices and routes remain meaningful. Creator Studio therefore prevents deletion of a story used in a session. A priority-ordered scan is simple to teach; with `r` routes, it may test up to `r` routes per automatic station, plus related database work.

### Try it in class

- Draw a graph with one reachable ending and one endless loop. Why can it pass publication but fail at runtime?
- Give two matching routes different priorities. Which one wins, and what happens if priorities are reversed?
- Inspect the [Adventure tests](tests.py); add a case in which undo restores a custom weight and flag.

For comparison with the other games, read the [algorithms guide](../docs/PYTHON_AND_ALGORITHMS.md).
