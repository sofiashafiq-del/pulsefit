"""API tests: permissions and basic responses, using a small temporary database."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db import connect, init_db
from app.service import recalculate_all

TODAY = date.today()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PULSEFIT_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("PULSEFIT_SCHEDULER", "0")
    conn = connect()
    init_db(conn)
    conn.execute("INSERT INTO gym VALUES (1, 'Gym One')")
    conn.execute("INSERT INTO plan VALUES (1, 'Basic', 30)")
    conn.execute("INSERT INTO coach VALUES (1, 'Coach A', 1, 'token-a')")
    conn.execute("INSERT INTO coach VALUES (2, 'Coach B', 1, 'token-b')")
    joined = (TODAY - timedelta(days=300)).isoformat()
    conn.execute("INSERT INTO member VALUES (1, 'Member Of A', 1, 1, 1, ?, 'active')", (joined,))
    conn.execute("INSERT INTO member VALUES (2, 'Member Of B', 2, 1, 1, ?, 'active')", (joined,))
    # Member 1 visited a lot before, nothing in the last 3 weeks -> should be flagged
    for d in range(83, 22, -2):
        t = datetime.combine(TODAY - timedelta(days=d), datetime.min.time()) + timedelta(hours=18)
        conn.execute("INSERT INTO visit (member_id, gym_id, checked_in_at) VALUES (1, 1, ?)", (t.isoformat(),))
    conn.commit()
    recalculate_all(conn)
    conn.close()
    from app.main import app
    with TestClient(app) as c:
        yield c


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_no_token_is_rejected(client):
    assert client.get("/api/members").status_code == 401
    assert client.get("/api/members", headers=auth("wrong")).status_code == 401


def test_coach_sees_only_own_members(client):
    rows = client.get("/api/members", headers=auth("token-a")).json()
    assert [r["name"] for r in rows] == ["Member Of A"]
    rows_b = client.get("/api/members", headers=auth("token-b")).json()
    assert [r["name"] for r in rows_b] == ["Member Of B"]


def test_coach_cannot_open_another_coaches_member(client):
    assert client.get("/api/members/2", headers=auth("token-a")).status_code == 404
    assert client.get("/api/members/1", headers=auth("token-a")).status_code == 200


def test_member_detail_has_reasons_and_action(client):
    d = client.get("/api/members/1", headers=auth("token-a")).json()
    assert d["level"] in ("Medium", "High")
    assert d["reasons"] and d["suggested_action"]
    assert len(d["metrics"]["weekly_visits"]) == 12


def test_list_is_sorted_highest_risk_first(client):
    rows = client.get("/api/members", headers=auth("manager-demo-token")).json()
    assert rows[0]["name"] == "Member Of A"          # the drifting one comes first


def test_only_manager_can_recalculate(client):
    assert client.post("/api/recalculate", headers=auth("token-a")).status_code == 403
    res = client.post("/api/recalculate", headers=auth("manager-demo-token"))
    assert res.status_code == 200 and res.json()["recalculated"] == 2


def test_recalculate_twice_same_day_does_not_duplicate(client):
    for _ in range(2):
        client.post("/api/recalculate", headers=auth("manager-demo-token"))
    conn = connect()
    n = conn.execute("SELECT COUNT(*) FROM risk_score WHERE member_id = 1").fetchone()[0]
    conn.close()
    assert n == 1
