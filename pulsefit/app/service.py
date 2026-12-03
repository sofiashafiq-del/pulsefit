"""Recalculation: reads data, calls the pure scoring function, saves results."""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from .scoring import BASELINE_DAYS, RECENT_DAYS, score_member


def recalculate_all(conn, today: date | None = None) -> int:
    """Recompute risk for every active member. Safe to run many times a day."""
    today = today or date.today()
    # Look back far enough for the windows (+ some margin for the usual-gap maths)
    since = (today - timedelta(days=RECENT_DAYS + BASELINE_DAYS + 7)).isoformat()

    visits = defaultdict(list)
    for r in conn.execute("SELECT member_id, checked_in_at FROM visit WHERE checked_in_at >= ?", (since,)):
        visits[r["member_id"]].append(datetime.fromisoformat(r["checked_in_at"]))

    bookings = defaultdict(list)
    for r in conn.execute("SELECT member_id, class_type, class_at, status FROM class_booking "
                          "WHERE class_at >= ?", (since,)):
        bookings[r["member_id"]].append({"class_type": r["class_type"],
                                         "class_at": datetime.fromisoformat(r["class_at"]),
                                         "status": r["status"]})

    members = conn.execute(
        "SELECT m.id, m.joined_on, p.name AS plan FROM member m "
        "JOIN plan p ON p.id = m.plan_id WHERE m.status = 'active'").fetchall()

    for m in members:
        res = score_member(joined_on=date.fromisoformat(m["joined_on"]),
                           visits=visits[m["id"]], bookings=bookings[m["id"]],
                           today=today, plan_name=m["plan"])
        conn.execute(
            "INSERT OR REPLACE INTO risk_score (member_id, calculated_on, score, level, reasons, "
            "metrics, suggested_action, upgrade_candidate) VALUES (?,?,?,?,?,?,?,?)",
            (m["id"], today.isoformat(), res["score"], res["level"], json.dumps(res["reasons"]),
             json.dumps(res["metrics"]), res["suggested_action"], int(res["upgrade_candidate"])))
    conn.commit()
    return len(members)
