"""Unit tests for the scoring logic (pure functions, no database)."""
from datetime import date, datetime, timedelta

from app.scoring import level_for, score_member, weekly_visits

TODAY = date(2026, 6, 30)
OLD_JOIN = TODAY - timedelta(days=300)


def at(days_ago, hour=18):
    d = TODAY - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, hour)


def visits_every(step, start_ago, end_ago):
    """A visit every `step` days, from start_ago down to end_ago days before today."""
    return [at(d) for d in range(start_ago, end_ago - 1, -step)]


def booking(days_ago, cls, status="attended"):
    return {"class_type": cls, "class_at": at(days_ago), "status": status}


def run(visits, bookings=(), joined=OLD_JOIN, plan="Basic"):
    return score_member(joined_on=joined, visits=visits, bookings=list(bookings),
                        today=TODAY, plan_name=plan)


def test_steady_member_is_low_risk():
    res = run(visits_every(2, 83, 0))          # a visit every 2 days, all the way to today
    assert res["level"] == "Low"
    assert res["score"] == 0
    assert res["reasons"] == [] or all(r["points"] == 0 for r in res["reasons"])


def test_visit_drop_gives_points_and_reason():
    # ~3 visits/week before, 1 per 2 weeks now
    before = visits_every(2, 83, 30)
    now = [at(20), at(6)]
    res = run(before + now)
    reasons = {r["signal"]: r for r in res["reasons"]}
    assert "visit_drop" in reasons
    assert "visits down" in reasons["visit_drop"]["text"]
    assert reasons["visit_drop"]["points"] > 20


def test_small_drop_is_ignored():
    # 10% drop or less must give zero points
    before = visits_every(2, 83, 29)           # ~14 visits per 28 days
    now = visits_every(2, 27, 0)               # 14 visits
    res = run(before + now)
    assert "visit_drop" not in {r["signal"] for r in res["reasons"]}


def test_lost_class_variety_three_to_one():
    visits = visits_every(2, 83, 0)
    bookings = [booking(60, "spin"), booking(55, "yoga"), booking(50, "strength"),
                booking(10, "yoga")]            # only yoga left in the recent window
    res = run(visits, bookings)
    variety = next(r for r in res["reasons"] if r["signal"] == "variety")
    assert variety["points"] == 20
    assert "spin" in variety["text"] and "strength" in variety["text"]
    assert res["metrics"]["lost_classes"] == ["spin", "strength"]


def test_variety_needs_two_types_in_baseline():
    visits = visits_every(2, 83, 0)
    bookings = [booking(60, "spin"), booking(10, "yoga")]   # baseline had just 1 type
    res = run(visits, bookings)
    assert "variety" not in {r["signal"] for r in res["reasons"]}


def test_irregular_schedule_is_not_punished():
    # Shift worker: always visits every ~7 days. 8 days since last visit is normal for them.
    visits = [at(8 + 7 * k) for k in range(11)]   # every 7 days, last visit 8 days ago
    res = run(visits)
    assert "gap" not in {r["signal"] for r in res["reasons"]}


def test_long_silence_for_regular_member_is_flagged():
    # Visited every 2 days, then nothing for 14 days.
    visits = visits_every(2, 83, 16)
    res = run(visits)
    gap = next(r for r in res["reasons"] if r["signal"] == "gap")
    assert gap["points"] == 25                 # ratio 7+, so capped at the maximum
    assert "days since last visit" in gap["text"]


def test_booking_reliability_needs_three_bookings():
    visits = visits_every(2, 83, 0)
    two = [booking(5, "yoga", "no_show"), booking(3, "yoga", "cancelled")]
    assert "reliability" not in {r["signal"] for r in run(visits, two)["reasons"]}
    four = two + [booking(2, "spin", "no_show"), booking(1, "spin", "attended")]
    assert "reliability" in {r["signal"] for r in run(visits, four)["reasons"]}


def test_new_member_is_not_scored():
    joined = TODAY - timedelta(days=20)
    res = run([at(18), at(15)], joined=joined)
    assert res["level"] == "New"
    assert res["score"] is None


def test_new_member_with_no_visit_is_flagged():
    joined = TODAY - timedelta(days=25)
    res = run([], joined=joined)
    assert res["level"] == "New"
    assert any(r["signal"] == "new_no_visit" for r in res["reasons"])
    assert "Welcome call" in res["suggested_action"]


def test_no_baseline_does_not_crash_or_score():
    res = run([at(3)])                          # barely ever visited: nothing to compare
    assert res["level"] == "Low"
    assert res["score"] == 0


def test_member_with_no_visits_at_all_does_not_crash():
    res = run([])
    assert res["level"] == "Low"


def test_fading_member_reaches_high_with_combined_reasons():
    visits = visits_every(2, 83, 30) + [at(20)]
    bookings = [booking(60, "spin"), booking(55, "yoga"), booking(50, "strength"),
                booking(15, "yoga", "cancelled"), booking(12, "yoga", "no_show"),
                booking(9, "yoga", "cancelled")]
    res = run(visits, bookings)
    assert res["level"] == "High"
    assert res["score"] >= 60
    assert res["reasons"][0]["points"] >= res["reasons"][-1]["points"]   # sorted, strongest first
    assert res["suggested_action"]


def test_score_never_above_100():
    visits = visits_every(2, 83, 40)
    bookings = [booking(60, "spin"), booking(55, "yoga"), booking(50, "strength"),
                booking(5, "yoga", "no_show"), booking(4, "yoga", "no_show"),
                booking(3, "yoga", "cancelled")]
    assert run(visits, bookings)["score"] <= 100


def test_upgrade_candidate_only_for_active_low_risk_basic_or_plus():
    visits = visits_every(2, 83, 0)             # 14 visits per 28 days
    assert run(visits, plan="Basic")["upgrade_candidate"] is True
    assert run(visits, plan="Premium")["upgrade_candidate"] is False


def test_level_boundaries():
    assert level_for(29) == "Low" and level_for(30) == "Medium"
    assert level_for(59) == "Medium" and level_for(60) == "High"


def test_weekly_visits_counts_and_length():
    days = [TODAY - timedelta(days=d) for d in (0, 1, 2, 8)]
    weeks = weekly_visits(days, TODAY, weeks=4)
    assert len(weeks) == 4
    assert weeks[-1] == 3 and weeks[-2] == 1     # last week 3 visits, the week before 1
