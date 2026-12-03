"""Demo data: 4 gyms, 5 coaches, 300 members, 6 months of visits and bookings.

Run:  python seed.py          (deletes and recreates the database)

Member mix (so the feature is visible straight away):
  loyal ~50%   fading ~20%   shift workers ~12%   low-activity ~8%   new ~10%
Dates are relative to TODAY, so the demo always looks "fresh".
"""
import os
import random
import secrets
from datetime import date, datetime, timedelta

from app.db import connect, init_db, DB_PATH
from app.service import recalculate_all

RNG = random.Random(42)                 # fixed seed = same demo data every time
TODAY = date.today()
HISTORY_DAYS = 182                      # about 6 months
CLASS_TYPES = ["yoga", "spin", "strength", "boxing", "pilates"]
FIRST = ["Ali", "Sara", "Ahmed", "Fatima", "Bilal", "Ayesha", "Usman", "Hina", "Hamza", "Zainab",
         "Omar", "Maryam", "Hassan", "Noor", "Imran", "Sana", "Faisal", "Iqra", "Daniyal", "Mehwish",
         "Talha", "Rabia", "Saad", "Laiba", "Kamran", "Amna", "Junaid", "Hira", "Asad", "Mahnoor"]
LAST = ["Khan", "Malik", "Sheikh", "Butt", "Raza", "Qureshi", "Siddiqui", "Hussain", "Javed",
        "Ansari", "Mirza", "Chaudhry", "Farooq", "Iqbal", "Yousaf", "Shah", "Baig", "Nadeem"]


def make_profile(kind: str) -> dict:
    """What a member of this type looks like."""
    p = {"kind": kind, "types": RNG.sample(CLASS_TYPES, RNG.choice([2, 3, 3])),
         "visits_per_week": RNG.uniform(2.2, 4.5), "cancel_rate": RNG.uniform(0.03, 0.15),
         "class_share": 0.6, "joined_ago": RNG.randint(150, 700), "fade_start": None}
    if kind == "fading":
        p["types"] = RNG.sample(CLASS_TYPES, 3)
        p["visits_per_week"] = RNG.uniform(3.0, 4.5)
        p["fade_start"] = RNG.randint(30, 60)            # days ago the fade begins
        p["end_factor"] = RNG.choice([0.0, 0.15, 0.25, 0.4])
    elif kind == "shift":
        p["types"] = RNG.sample(CLASS_TYPES, RNG.choice([1, 2]))
        p["class_share"] = 0.3
    elif kind == "low":
        p["visits_per_week"] = RNG.uniform(0.7, 1.2)
        p["types"] = RNG.sample(CLASS_TYPES, 1)
    elif kind == "new":
        p["joined_ago"] = RNG.randint(8, 40)
        p["visits_per_week"] = RNG.uniform(0.5, 3.5)
    return p


def activity_factor(p: dict, days_ago: int) -> float:
    """1.0 = normal. Fading members slide down towards `end_factor` over 30 days."""
    if p["kind"] != "fading" or days_ago > p["fade_start"]:
        return 1.0
    progress = min(1.0, (p["fade_start"] - days_ago) / 30)
    return 1.0 - progress * (1.0 - p["end_factor"])


def build_member_rows(member_id, p, home_gym, all_gyms):
    visits, bookings = [], []
    start_ago = min(p["joined_ago"], HISTORY_DAYS)

    def add_visit(days_ago):
        gym = home_gym if RNG.random() < 0.85 else RNG.choice(all_gyms)
        t = datetime.combine(TODAY - timedelta(days=days_ago),
                             datetime.min.time()) + timedelta(hours=RNG.randint(6, 21),
                                                              minutes=RNG.randint(0, 59))
        visits.append((member_id, gym, t.isoformat()))
        return gym, t

    def add_booking(gym, t, factor):
        # Fading members drop all but their first class type
        types = p["types"] if factor > 0.8 or p["kind"] != "fading" else p["types"][:1]
        if RNG.random() < p["class_share"]:
            cls = RNG.choice(types)
            bookings.append((member_id, gym, cls, t.isoformat(), "attended"))
        # Cancels / no-shows. Fading members get worse.
        rate = p["cancel_rate"] + (0.35 * (1 - factor) if p["kind"] == "fading" else 0)
        if RNG.random() < rate:
            cls = RNG.choice(types)
            bookings.append((member_id, gym, cls, (t + timedelta(hours=1)).isoformat(),
                             RNG.choice(["cancelled", "no_show"])))

    if p["kind"] == "shift":                  # irregular gaps, but steady over time
        day = start_ago
        while day >= 0:
            gym, t = add_visit(day)
            add_booking(gym, t, 1.0)
            day -= RNG.randint(4, 10)
    else:
        for days_ago in range(start_ago, -1, -1):
            factor = activity_factor(p, days_ago)
            if RNG.random() < p["visits_per_week"] / 7 * factor:
                gym, t = add_visit(days_ago)
                add_booking(gym, t, factor)
    return visits, bookings


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = connect()
    init_db(conn)

    gym_names = ["PulseFit Downtown", "PulseFit Riverside", "PulseFit Uptown", "PulseFit Lakeside"]
    conn.executemany("INSERT INTO gym (id, name) VALUES (?,?)", list(enumerate(gym_names, 1)))
    conn.executemany("INSERT INTO plan (id, name, monthly_price) VALUES (?,?,?)",
                     [(1, "Basic", 30), (2, "Plus", 50), (3, "Premium", 80)])
    gym_ids = [1, 2, 3, 4]

    coaches = []
    for i, name in enumerate(["Coach Omar", "Coach Nadia", "Coach Bilal", "Coach Sana", "Coach Rizwan"], 1):
        token = secrets.token_urlsafe(12)
        conn.execute("INSERT INTO coach (id, name, gym_id, api_token) VALUES (?,?,?,?)",
                     (i, name, gym_ids[(i - 1) % 4], token))
        coaches.append((i, name, token))

    kinds = ["loyal"] * 150 + ["fading"] * 60 + ["shift"] * 36 + ["low"] * 24 + ["new"] * 30
    RNG.shuffle(kinds)

    used = set()
    all_visits, all_bookings = [], []
    for n, kind in enumerate(kinds, 1):
        while True:
            name = f"{RNG.choice(FIRST)} {RNG.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        coach_id = (n - 1) % 5 + 1                      # 60 members per coach
        home_gym = gym_ids[(coach_id - 1) % 4] if RNG.random() < 0.8 else RNG.choice(gym_ids)
        plan_id = RNG.choices([1, 2, 3], weights=[50, 35, 15])[0]
        p = make_profile(kind)
        joined = TODAY - timedelta(days=p["joined_ago"])
        conn.execute("INSERT INTO member (id, name, coach_id, plan_id, home_gym_id, joined_on) "
                     "VALUES (?,?,?,?,?,?)", (n, name, coach_id, plan_id, home_gym, joined.isoformat()))
        v, b = build_member_rows(n, p, home_gym, gym_ids)
        all_visits += v
        all_bookings += b

    conn.executemany("INSERT INTO visit (member_id, gym_id, checked_in_at) VALUES (?,?,?)", all_visits)
    conn.executemany("INSERT INTO class_booking (member_id, gym_id, class_type, class_at, status) "
                     "VALUES (?,?,?,?,?)", all_bookings)
    conn.commit()

    recalculate_all(conn, TODAY)

    print(f"Created {len(gym_names)} gyms, {len(coaches)} coaches, {len(kinds)} members, "
          f"{len(all_visits)} visits, {len(all_bookings)} bookings.")
    for level, cnt in conn.execute("SELECT level, COUNT(*) FROM risk_score GROUP BY level"):
        print(f"  {level:7s} {cnt}")
    # Sanity check for the demo: how did each member TYPE score? (fading should be High/Medium,
    # shift workers should mostly stay Low = the scoring is fair to irregular schedules)
    print("\nSanity check, member type vs level:")
    levels = {r["member_id"]: r["level"] for r in conn.execute("SELECT member_id, level FROM risk_score")}
    for kind in ["loyal", "fading", "shift", "low", "new"]:
        counts = {}
        for n, k in enumerate(kinds, 1):
            if k == kind:
                counts[levels[n]] = counts.get(levels[n], 0) + 1
        print(f"  {kind:7s} {counts}")
    print("\nCoach tokens (demo):")
    for _, name, token in coaches:
        print(f"  {name:14s} {token}")
    print("Manager token: manager-demo-token")


if __name__ == "__main__":
    main()
