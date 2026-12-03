# PulseFit Member Retention Tracker

Coaches see which of their members are drifting away, why, and what to do about it.
Python 3.10+, FastAPI, SQLite, and one plain HTML page (no build step).

Documents: [SPEC.md](SPEC.md) (Part 1), [ANSWERS.md](ANSWERS.md) (Part 3).

## Setup

```bash
pip install -r requirements.txt
python seed.py                              # creates pulsefit.db with demo data
uvicorn app.main:app --port 8000            # then open http://localhost:8000
python -m pytest                            # run the tests
```

`seed.py` creates 4 gyms, 5 coaches, 300 members and about 6 months of visits and bookings, then runs the
scoring, so the app is useful immediately. It prints a check of member type vs level (fading members come
out High/Medium, shift workers stay Low). Re-running it deletes and recreates the database. The random seed
is fixed, so the data is the same each time (dates are relative to today).

Use the dropdown at the top of the page to switch coach. This is a **demo-only** shortcut instead of a login
screen. "Manager" sees everyone and has a "Recalculate now" button.

## How it works

| File | Job |
|---|---|
| `app/scoring.py` | Pure function `score_member()`: four signals, 0-100, with a stored reason for each. No DB, so it is easy to test. |
| `app/service.py` | `recalculate_all()`: loads data, scores every active member, saves a `risk_score` row. Safe to re-run (same day replaces the row). |
| `app/main.py` | API and permissions. A background thread recalculates every night at 03:00. |
| `app/recalc.py` | `python -m app.recalc`: manual run from the command line (or from cron). |
| `app/db.py` | Schema (plain `sqlite3`). |
| `static/index.html` | Mobile-first "My Members" and member detail pages. |
| `seed.py` | Demo data. |

**API** (header `Authorization: Bearer <token>`)

- `GET /api/members?level=High`: coach gets only their own members (manager gets all), highest risk first
- `GET /api/members/{id}`: reasons, visit trend, classes before and now, suggested action, score history
- `POST /api/recalculate`: manager only
- `GET /api/demo/coaches`: demo only, set `PULSEFIT_DEMO=0` to turn it off

**Permissions** are checked on the server in SQL (`WHERE coach_id = ?`). A coach asking for another coach's
member gets 404, not 403, so existence is not leaked. Tested in `tests/test_api.py`.

## Main decisions and trade-offs

- **Compare each member with themselves**, not with others. It is fairer for irregular schedules and easy to explain.
- **Rules instead of machine learning.** There is no churn history to train on, and a coach needs a plain reason. Weights are guesses (see Open questions in SPEC.md) and live as constants at the top of `scoring.py`.
- **Reasons are stored with the score**, so a score can be explained later and history is kept.
- **Plain sqlite3, no ORM, no scheduler library.** Fewer moving parts to explain. The in-process nightly thread is fine for one server. With several servers it would need a proper job runner (cron or a queue) so it does not run twice.
- **Tokens instead of login.** One token per coach, stored in the DB in plain text. Fine for a demo, not for production.
- **Manager dashboard, notifications, follow-up logging** are left out (see SPEC.md section 5).

## What I would build next

1. Validate the score against real cancellations, then tune the weights.
2. Seasonality: compare with gym-wide trends and last year (see ANSWERS.md question 1).
3. Let coaches log a follow-up and mark "known schedule change", then measure which actions actually retain members.
4. Real authentication, hashed tokens, audit log.
5. Manager view: churn by gym and coach, false-flag rate.
6. Pause and freeze handling, coach reassignment.

## Where I used AI

AI (Claude) was used to help draft the spec, the code, the tests and the demo data script. I reviewed it and
can explain and change any part of it. *(Edit this section so it describes what you actually did.)*
