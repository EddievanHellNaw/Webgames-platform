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

## Phase 2: Heist Events and Crew Abilities

Run the same migration and seed commands above to add the six global events,
two abilities, and Royal Vault placements. Older runs have no mode or special
spaces and remain Classic. The teacher chooses one mode while reviewing a new
session and can disable individual features in that mode's pool.

| Mode | What to verify |
| ---- | -------------- |
| Classic | The board has no special spaces; the original crown race still works. |
| Fixed Events | Inspect a marked square, then land on it with a correct answer. The named event activates once; merely passing through it does nothing. |
| Mystery Events | The square shows no event name before activation. Both crews see the same server-selected event after a correct landing. |
| Supply Spaces | Earn Inside Information at C2 or Skeleton Key at H9. Only the collecting crew sees its ability card and inventory. |

To check duration, land on C2 in Fixed Events to trigger Security Lockdown.
The landing uses normal rules. Watch the next two completed turns **per crew**,
including a wrong answer or teacher skip: no roll, refresh, or retry consumes a
turn. An event square landed on while Lockdown is active remains unconsumed.

To test Inside Information, earn it in Supply Spaces and use the category
selector when committing a later move. The direction and destination do not
change. To test Skeleton Key, earn it, then miss a later challenge. Decline
once to keep it; on a later miss use it to get a different prompt without a
reroll. A second wrong answer ends the turn even if another key remains.

### Effect architecture

- `HeistFeature` and `BoardSpecialSpace` define reusable content.
  `WordHeistRun.configuration` freezes mode, coordinates, enabled pool, and
  feature parameters before enrollment.
- `HeistMatch.special_state` holds space claims, mystery history, per-crew
  ability counts and one temporary effect with two counters. The existing
  match write lock protects all of these together with movement and capture.
- `HeistTurn` preserves raw dice, allowance, category and both challenge
  attempts. Coded `HeistEvent` entries hold effect, supply and intervention
  details. Notifications are derived from those entries; a browser dismisses
  its own cards without making a gameplay request.
- Teacher match tools can cancel the active event, disable future special
  activations, or end a pending retry. These do not undo completed turns.
  Relocated crowns keep their original classroom dominion marker even though
  their position changes on the match board.

Instant swaps and relocations update the match board without a dedicated
animation. The monitor provides event and attempt history, not a full
analytics dashboard. The seed uses text icons; dedicated artwork is optional.
Upload card art through the feature's Django admin field
(`MEDIA_ROOT/word_heist/features/`). If bundling artwork in the app, reserve
`word_heist/static/word_heist/img/features/` for event and supply art.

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
