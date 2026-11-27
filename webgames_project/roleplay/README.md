# Role Play

Role Play gives each student a private role in a shared situation. Students use their objectives and information to talk, negotiate, or solve a problem. A teacher can run several rounds, changing roles while retaining previous work. For the platform-wide join process and recovery help, see the [main README](../../README.md).

## For teachers

### Prepare an activity

1. In Creator Studio, create a Role Play situation. Write the student briefing and language target, then add role cards with objectives and the number of copies available. At least two active role slots and an objective for each active role are needed to publish. See the [Creator Studio editor](../creator/views.py).
2. Decide what information everyone may know and what each role should see privately. A card can include a public description, private briefing, secret information, and useful language.
3. If you want structured written records, set up record templates and fields in Django admin; the Creator Studio builder does **not** edit those yet. Students can still play without a record template. The [record models](models.py) define this optional work.
4. Publish the situation, choose Role Play from the game dashboard, and select it. Share the lobby's code or QR link. Students join with a display name before the game starts.

### Run the class

Start the session when enough students have joined. The system checks available role slots and assigns one card per student. A student opens their private card, marks it viewed, and can save or submit a record if the activity has one. The teacher monitor shows current-round roles, who has viewed them, and record submission progress. You can open an individual student's report and add feedback. Use **New round** to reassign roles; older round assignments and work remain available. See the [teacher monitor and round controls](views.py).

Role Play does **not** accept new guests after a session starts. An existing student who loses browser state can ask you for a temporary recovery code from the session lobby. End the session when class is over; the report and CSV remain in Session history. The CSV includes students who have not been assigned and saved drafts, but excludes private role briefings and secrets. See the [CSV exporter](views.py).

### A useful classroom pattern

Give students a speaking goal before they open their card, let them converse, then ask them to save a short record. After a round, use the monitor to identify who still needs to submit. Before starting another round, tell students their cards will change.

## For Python and algorithms classes

### Data model and structures

The [RolePlaySituation, RoleCard, RolePlayRun, and RoleAssignment models](models.py) separate reusable content from one class session. The role pool is a Python `list` with a role repeated for each available copy; a `dict` maps each participant ID to their previous role ID. An assignment also stores a `role_snapshot` dictionary so later card edits do not change the text originally assigned.

### Assignment algorithm

The [assignment service](services.py) checks capacity, shuffles the expanded pool with `secrets.SystemRandom`, and takes one slot per participant. It tries at most 200 shuffled candidates to avoid repeating the previous round's role, then falls back to a valid randomized allocation. The Market Match activity has a special pairing rule: Product and Match roles must be selected together, with one role duplicated for an odd-sized class. A transaction and run-row lock protect round creation; an existing round is returned rather than assigned twice.

```mermaid
flowchart TD
    A[Students join lobby] --> B[Check active role slots]
    B --> C{Enough slots?}
    C -->|No| X[Show setup error]
    C -->|Yes| D[Shuffle role candidates]
    D --> E{Avoids previous roles?}
    E -->|Yes| F[Save assignments and card snapshots]
    E -->|No, attempts remain| D
    E -->|No after 200 tries| G[Use a valid shuffled allocation]
    G --> F
    F --> H[Students see private cards]
    H --> I{Another round?}
    I -->|Yes| D
    I -->|No| J[Review work and end session]
```

With `r` role slots and `n` students, a standard attempt costs roughly O(r + n) in memory; the loop is capped at 200 attempts, plus database writes. Lists are convenient for duplicates and shuffling, but a randomized search cannot guarantee a no-repeat assignment even if one exists. This makes a good comparison with bipartite matching. Round changes are atomic so students do not see a new round before its assignments exist.

### Try it in class

- Build a three-student example with only two role types. Which repeat-free second rounds are possible?
- Compare `role_snapshot` with reading the current RoleCard row after a teacher edits it. What should a past report show?
- Read the [Role Play tests](tests.py) and add a case where role capacity is smaller than attendance.

For a cross-game comparison of collections and algorithms, see the [teaching guide](../docs/PYTHON_AND_ALGORITHMS.md).
