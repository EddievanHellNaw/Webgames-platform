# Treasure Hunt

Treasure Hunt is an exploration-and-report activity. Students read a collection of exhibits, then answer the teacher's questions. The subject is flexible: an exhibition can be about jobs, patients, places, clues, or another topic. For joining, recovery, and ending sessions, see the [main README](../../README.md).

## For teachers

### Build the exhibition

1. In Creator Studio, create a Treasure Hunt exhibition. Write a title, introduction, optional gallery heading, and report instructions.
2. Add at least one active exhibit. Exhibits have a category, short caption, introduction, and optional named sections; sections can display paragraphs or bullet lists. Arrange them in the order students should explore.
3. Add at least one report question. Mark questions required when students must answer them before submission. Publish once the checklist passes. The [builder](../creator/views.py) covers these steps.

Old job-hunt exhibits still have their legacy fields. New exhibits can use general categories and sections. The seeded health-clinic exhibition has a special gallery presentation; other exhibitions use the general gallery. See [gallery selection](views.py).

### Run the class

Choose Treasure Hunt from the game dashboard, select a published exhibition, and share the join code or QR link. Start the session when ready. Students browse exhibits, open the report, save drafts, and submit when all required questions have answers. The teacher monitor shows each student's answered count and whether the report is submitted. See the [student and teacher views](views.py).

New students can join after the session starts. Students who lose their browser state can use a teacher-issued recovery code. Download **Export answers (CSV)** to review one row per student with submission status and a column for each question; unstarted students also appear. End the session when the activity is complete. The saved reports remain available in Session history.

### Feedback idea

Ask groups to compare evidence from different exhibits before they write individual reports. Use the monitor to find students with unanswered required questions, then review common submitted answers in the session report. The summary is for discussion, not automatic grading.

## For Python and algorithms classes

### Data model and structures

The [models](models.py) separate reusable `Exhibition`, ordered `Exhibit` and `ExhibitSection`, `ReportQuestion`, and one `TreasureHuntRun` per class session. A `TreasureHuntReport` stores `answers` as a JSON-backed Python dictionary: question code → answer text. This lets teachers create new questions without adding columns. The cost is that stable question codes matter and the database cannot validate each answer's meaning as strongly as a dedicated answer row would.

### Saving and reporting

The [save_report view](views.py) builds an answer dictionary from the exhibition's current questions, trims input, limits length, and checks required questions. A transaction and row lock prevent double submission from two tabs. Missing required answers leave a draft rather than a submitted report. The teacher monitor builds a dictionary keyed by participant ID to join reports with the roster efficiently. The [analytics function](../sessions/analytics.py) uses `Counter` to group short submitted answers after trimming and case-folding; drafts do not enter common-answer counts.

```mermaid
flowchart TD
    A[Student reads exhibits] --> B[Opens report questions]
    B --> C[Save answer dictionary]
    C --> D{Submit now?}
    D -->|No| E[Keep draft]
    D -->|Yes| F{Required answers present?}
    F -->|No| E
    F -->|Yes| G[Mark report submitted]
    E --> B
    G --> H[Teacher monitor and CSV]
    H --> I[Common-answer summary from submitted reports]
```

Building a single report dictionary for `q` questions is O(q) in Python, excluding database operations. Dictionary lookup by question code is average-case O(1). The monitor's participant-ID map avoids repeatedly scanning every report for every student. A normalized answer table could make per-question queries easier, but would create more rows and joins.

### Try it in class

- Compare the current dictionary with a list of `(question, answer)` pairs. How would you find one answer in each?
- Explain why `" Red "` and `"red"` can share a common-answer bucket while their CSV cells remain distinct.
- Inspect the [Treasure Hunt tests](tests.py) and design a test for submitting with one required answer missing.

See the [cross-game teaching guide](../docs/PYTHON_AND_ALGORITHMS.md) for more on dictionaries, counters, and session lifecycle.
