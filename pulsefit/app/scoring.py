"""Risk scoring: PURE logic, no database, no web. Easy to unit test.

Idea: compare a member's recent behaviour (last 28 days) with THEIR OWN
earlier behaviour (the 56 days before that). Four signals add up to 0-100.
Every signal that adds points also stores a reason in plain English.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import median

RECENT_DAYS = 28
BASELINE_DAYS = 56
NEW_MEMBER_DAYS = 42          # fewer days than this since joining = "New"
NEW_MEMBER_CHECKIN_DAYS = 14  # new member with no visit in this long gets flagged
MIN_BASELINE_VISITS = 4       # fewer than this in baseline = nothing to compare with
HIGH, MEDIUM = 60, 30

# Max points per signal (they add up to 100)
MAX_VISIT_DROP, MAX_GAP, MAX_VARIETY, MAX_RELIABILITY = 40, 25, 20, 15

NEXT_PLAN = {"Basic": "Plus", "Plus": "Premium"}


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _d(value) -> date:
    return value.date() if isinstance(value, datetime) else value


def _names(types: list[str]) -> str:
    types = [t.lower() for t in types]
    if len(types) == 1:
        return types[0]
    return ", ".join(types[:-1]) + " and " + types[-1]


def level_for(score: int) -> str:
    if score >= HIGH:
        return "High"
    if score >= MEDIUM:
        return "Medium"
    return "Low"


def weekly_visits(visit_days: list[date], today: date, weeks: int = 12) -> list[int]:
    """Visit count for each of the last `weeks` weeks, oldest first."""
    counts = []
    for i in range(weeks - 1, -1, -1):
        end = today - timedelta(days=7 * i)
        start = end - timedelta(days=7)
        counts.append(sum(1 for d in visit_days if start < d <= end))
    return counts


def score_member(*, joined_on: date, visits: list, bookings: list[dict],
                 today: date, plan_name: str | None = None) -> dict:
    """Return {score, level, reasons, metrics, suggested_action, upgrade_candidate}.

    visits   : list of datetimes (or dates)
    bookings : list of {"class_type", "class_at", "status"}
    """
    recent_start = today - timedelta(days=RECENT_DAYS)
    baseline_start = recent_start - timedelta(days=BASELINE_DAYS)

    visit_days = sorted(d for d in (_d(v) for v in visits) if d <= today)
    tenure = (today - joined_on).days
    last_visit = visit_days[-1] if visit_days else None
    days_since = (today - last_visit).days if last_visit else tenure

    recent_visits = sum(1 for d in visit_days if d > recent_start)
    baseline_visits = sum(1 for d in visit_days if baseline_start < d <= recent_start)
    baseline_rate = baseline_visits * RECENT_DAYS / BASELINE_DAYS  # per 28 days

    def attended_types(lo: date, hi: date) -> set[str]:
        return {b["class_type"] for b in bookings
                if b["status"] == "attended" and lo < _d(b["class_at"]) <= hi}

    classes_before = attended_types(baseline_start, recent_start)
    classes_now = attended_types(recent_start, today)

    metrics = {
        "tenure_days": tenure,
        "recent_visits": recent_visits,
        "baseline_visits_per_4_weeks": round(baseline_rate, 1),
        "days_since_last_visit": days_since,
        "weekly_visits": weekly_visits(visit_days, today),
        "classes_before": sorted(classes_before),
        "classes_now": sorted(classes_now),
    }

    # ---- Case 1: new member, not enough history ----
    if tenure < NEW_MEMBER_DAYS:
        reasons = []
        action = "New member. Too early to judge, keep welcoming them."
        if tenure >= NEW_MEMBER_CHECKIN_DAYS and days_since >= NEW_MEMBER_CHECKIN_DAYS:
            reasons.append({"signal": "new_no_visit", "points": 0,
                            "text": f"New member, no visit in {days_since} days"})
            action = "Welcome call: ask how it is going and help them book a first session."
        return _result(None, "New", reasons, metrics, action, False)

    # ---- Case 2: no real baseline to compare with ----
    if baseline_visits < MIN_BASELINE_VISITS:
        return _result(0, "Low", [], metrics,
                       "Rarely visited before, so there is no clear drop to act on.", False)

    reasons = []

    # ---- Signal 1: visit drop (0-40) ----
    drop = max(0.0, 1 - recent_visits / baseline_rate)
    pts = MAX_VISIT_DROP * _clamp01((drop - 0.10) / 0.60)
    if pts > 0:
        reasons.append({"signal": "visit_drop", "points": round(pts),
                        "text": f"visits down {round(drop * 100)}% "
                                f"({recent_visits} vs usual {round(baseline_rate)} per 4 weeks)"})

    # ---- Signal 2: time since last visit vs the member's OWN rhythm (0-25) ----
    # Using the member's own typical gap keeps irregular-schedule members fair.
    unique_days = sorted(set(d for d in visit_days if d > baseline_start))
    gaps = [(b - a).days for a, b in zip(unique_days, unique_days[1:])]
    usual_gap = max(2.0, median(gaps)) if len(gaps) >= 2 else 7.0
    ratio = days_since / usual_gap
    pts = MAX_GAP * _clamp01((ratio - 1.5) / 2.5)
    metrics["usual_gap_days"] = usual_gap
    if pts > 0:
        reasons.append({"signal": "gap", "points": round(pts),
                        "text": f"{days_since} days since last visit "
                                f"(usually every {round(usual_gap)} days)"})

    # ---- Signal 3: class variety lost (0-20) ----
    lost = sorted(classes_before - classes_now)
    metrics["lost_classes"] = lost
    if len(classes_before) >= 2 and lost:
        pts = min(MAX_VARIETY, 10 * len(lost))
        reasons.append({"signal": "variety", "points": pts,
                        "text": f"stopped {_names(lost)}"})

    # ---- Signal 4: booking reliability (0-15) ----
    recent_bookings = [b for b in bookings
                       if recent_start < _d(b["class_at"]) <= today
                       and b["status"] in ("attended", "cancelled", "no_show")]
    if len(recent_bookings) >= 3:
        bad = sum(1 for b in recent_bookings if b["status"] in ("cancelled", "no_show"))
        rate = bad / len(recent_bookings)
        metrics["bad_booking_rate"] = round(rate, 2)
        pts = MAX_RELIABILITY * _clamp01((rate - 0.25) / 0.50)
        if pts > 0:
            reasons.append({"signal": "reliability", "points": round(pts),
                            "text": f"{round(rate * 100)}% of recent class bookings "
                                    f"cancelled or missed"})

    score = min(100, sum(r["points"] for r in reasons))
    level = level_for(score)
    reasons.sort(key=lambda r: -r["points"])

    upgrade = (level == "Low" and plan_name in NEXT_PLAN and recent_visits >= 12)
    if upgrade:
        reasons.append({"signal": "upgrade", "points": 0,
                        "text": f"very active ({recent_visits} visits in 4 weeks)"})
    return _result(score, level, reasons, metrics, _action(reasons, lost, plan_name, level), upgrade)


def _action(reasons, lost, plan_name, level) -> str:
    if not reasons:
        return "Doing well. A quick word of encouragement is enough."
    top = reasons[0]["signal"]
    if top == "upgrade":
        return f"Great engagement. Mention the benefits of {NEXT_PLAN[plan_name]}."
    if top == "visit_drop":
        return "Call them this week: ask how training is going and offer to adjust their plan."
    if top == "gap":
        return "Send a friendly message today: 'We have not seen you in a while, is everything OK?'"
    if top == "variety":
        return f"Invite them to try {lost[0].lower()} again this week."
    if top == "reliability":
        return "Ask whether class times still suit them and offer other time slots."
    return "Check in with the member."


def _result(score, level, reasons, metrics, action, upgrade):
    return {"score": score, "level": level, "reasons": reasons, "metrics": metrics,
            "suggested_action": action, "upgrade_candidate": upgrade}
