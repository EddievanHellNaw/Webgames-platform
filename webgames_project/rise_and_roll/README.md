# Rise & Roll — Climb the Trail

Run these from the Django project directory with its virtual environment active:

```sh
python manage.py migrate
python manage.py seed_rise_and_roll
python manage.py test rise_and_roll
```

## Classroom smoke test

1. Sign in as a teacher and choose **Rise & Roll → English 4 → Gerunds & Infinitives**. Review the activity, then create a session.
2. Join using the lobby code or QR in three separate browser profiles or on three devices. Reusing the same browser session resumes the same student.
3. In the lobby, configure teams, distribute the students, and start. With six students you can make two teams of three and verify that both can play at once.
4. Roll as the active player. Check that the token's destination is provisional and the Position tab opens. Type an answer, refresh to check the draft, then submit it.
5. Vote from both other browsers. Two approvals confirm movement; splitting the votes rejects it. On the teacher monitor, inspect the team's history and try overriding a pending answer or skipping a stalled turn.
6. Confirm the first player to reach the finish wins only their team's game. End the classroom session from the monitor.

## Content and state

Create new activities, challenge banks, and reusable boards in Django admin. Sessions snapshot their content so later edits cannot alter active games or historical reviews. With the exception of unsent drafts and cosmetic animations, gameplay state lives in the database. The Position tab is the language challenge and peer-review view; a confirmed position is the last space the player earned, while a provisional position is the space they are trying to earn.

The dashboard and game use a text wordmark until artwork is available. Store the future logo at `static/rise_and_roll/img/rise-and-roll-logo.png` within this app, and reference it with Django's static tag once it exists. The monitor and history are available now; CSV export and a dedicated analytics dashboard are outside the MVP.
