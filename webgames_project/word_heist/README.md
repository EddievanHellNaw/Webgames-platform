# Word Heist — Crack the Code of Words

Word Heist is a two-crew vocabulary board game in Ludora. A student rolls a die,
commits to an orthogonal move, and answers a challenge from the corresponding axis
before their crew can move. The first crew to land on three unclaimed crowns wins.

## Install and seed

With the project's Django environment active, run from the directory containing
`manage.py`:

```sh
python manage.py migrate word_heist
python manage.py seed_word_heist
python manage.py test word_heist
```

The migration also registers the dashboard card. The seed command is safe to run
again and provides The Royal Vault and two activities: The Market Heist
(English 1, A1–A2) and The Affix Code (English 4, A2–B1).
Use `python manage.py test` for the full regression suite. The concurrency test
needs a file-backed SQLite test database or a row-locking database; Django's
default shared in-memory SQLite test database skips it.

## Classroom smoke test

1. Open **Word Heist → Choose activity** on the teacher dashboard. Show the
   activities for a level, select an activity and The Royal Vault, review the
   setup, and create a session.
2. Copy the join link from the lobby or scan its QR code. Join from two separate
   browser profiles or devices for a duel, or seven for two uneven matches.
   Each student needs their own browser session.
3. Choose **Configure Matches**, distribute the students, and move one manually
   if needed. Start the session, then let the student waiting rooms redirect.
4. Roll and select a square either on the grid or with the direction/distance
   select. Confirm to reveal the challenge. Check that the other crew sees a
   waiting message and only the active player can submit. Reload a student page
   to verify that the current turn is restored.
5. Submit an incorrect answer and request review. Open the match in the teacher
   monitor to accept or reject the alternative before the next turn. Play until
   one crew has three crowns and check that other matches remain playable.

## Architecture

- A **VocabularyActivity** has one **ChallengeCategory** per axis and a bank of
  **VocabularyChallenge** records. Typed answers, multiple choice, true/false,
  completion, transformation, and image challenges use the same normalized
  exact-answer validator and explicit accepted alternatives.
- A **BoardTemplate** defines geometry, starts and **TreasurePlacement** records,
  independently of the selected activity. Both are snapshotted into the
  **WordHeistRun** before students can join. Content edits do not alter an
  existing run's prompts, answers or board coordinates.
- A shared **GameSession** holds student identities and owns one run. The run
  owns independent **HeistMatch** records. Each match has two **HeistCrew**
  records with shared token positions, **HeistCrewMember** assignments, and
  independently claimed **MatchTreasure** records.
- Each **HeistTurn** is an auditable transition, including participant, dice,
  route, challenge, answer, outcome, coordinates, treasure and timestamps.
  **HeistEvent** records intervention and dispute actions. A transactional
  write lock per match and phase checks prevent replay and duplicate movement.
  Enrollment and starting serialize on the shared lobby row.

An incorrect answer leaves the token in place. The active student can pass or
ask the teacher to review before the next turn. A normal correct answer needs
no teacher action. The instructor can also skip a stalled turn or close a
match or session. HTMX refreshes the board and monitor without swapping
unchanged forms. Motion effects are cosmetic.

## Assets and next steps

The reusable [logo partial](templates/word_heist/logo.html) is wired into the
dashboard, lobby and game layout. Its temporary wordmark can be replaced with
an image using the expected static path
`word_heist/static/word_heist/img/word-heist-logo.png` (Django static name
`word_heist/img/word-heist-logo.png`). Optional board backgrounds and challenge
images are uploaded through Django admin. Challenge image alt text should
describe the visible clue without disclosing the solution.

The MVP has one seeded board, two crews per match, and a standard d6. Starter
content uses no images. Teacher analytics are limited to the live monitor,
turn history and a session summary. Useful next steps are a Creator Studio
editor for content, more boards and activity banks, and CSV exports for
response times and accuracy by category.
