import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

LOGIN = {"email": "agent@example.com", "password": "correct-horse-battery"}


@pytest.fixture
def staff(client, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "STAFF_EMAIL", LOGIN["email"])
    monkeypatch.setattr(config, "STAFF_PASSWORD", LOGIN["password"])
    token = client.post("/auth/staff/login", json=LOGIN).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def customer(client):
    token = client.post("/auth/register", json={
        "email": "tunde@example.com", "password": "StrongPassword123!"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def refund(transaction="TXN1001"):
    from tools.support_tools import request_refund
    return request_refund("CUST001", transaction, "x")


def test_sign_in_is_off_until_configured(client):
    assert client.post("/auth/staff/login", json=LOGIN).status_code == 503


@pytest.mark.parametrize("change", [{"email": "other@example.com"}, {"password": "wrong"}, {"password": ""}])
def test_wrong_details_are_rejected(client, staff, change):
    assert client.post("/auth/staff/login", json=LOGIN | change).status_code == 401


def test_customer_and_staff_tokens_are_not_interchangeable(client, staff, customer):
    refund_id = refund()["refund"]["refund_id"]
    body = {"decision": "approved", "note": "Looks right"}
    assert client.get("/staff/queue", headers=customer).status_code == 401
    assert client.post(f"/staff/refunds/{refund_id}/decision", json=body, headers=customer).status_code == 401
    assert client.get("/staff/queue").status_code in (401, 403)
    assert client.get("/auth/me", headers=staff).status_code == 401


def test_removing_the_staff_account_ends_sessions(client, staff, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "STAFF_EMAIL", "new@example.com")
    assert client.get("/staff/queue", headers=staff).status_code == 401


def test_queue_explains_each_refund(client, staff):
    refund()
    row, = client.get("/staff/queue", headers=staff).json()["refunds"]
    assert row["customer_name"] == "Tunde Bello" and row["status"] == "pending"
    assert row["possible_duplicates"] == ["TXN1002"] and row["description"] == "Premium Subscription"


def test_customer_sees_the_decision_and_note(client, staff, customer):
    refund_id = refund()["refund"]["refund_id"]
    url = f"/staff/refunds/{refund_id}/decision"
    assert client.post(url, json={"decision": "approved", "note": " "}, headers=staff).status_code == 422
    assert client.post(url, json={"decision": "paid", "note": "note"}, headers=staff).status_code == 422
    assert client.post(url, json={"decision": "approved", "note": "Duplicate confirmed"}, headers=staff).status_code == 200
    assert client.post(url, json={"decision": "rejected", "note": "Changed mind"}, headers=staff).status_code == 409
    assert client.post("/staff/refunds/nope/decision", json={"decision": "approved", "note": "note"},
                       headers=staff).status_code == 404
    seen, = client.get("/customers/CUST001/refunds", headers=customer).json()["refunds"]
    assert (seen["status"], seen["staff_note"]) == ("approved", "Duplicate confirmed")
    assert "decided_by" not in seen


def test_two_agents_cannot_both_decide(client):
    from app.database import decide
    refund_id = refund()["refund"]["refund_id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda s: decide("refund", refund_id, s, "note", "a"), ["approved", "rejected"] * 2))
    assert results.count(True) == 1


def test_rejecting_one_copy_frees_the_other(client):
    from app.database import decide
    first = refund("TXN1001")["refund"]["refund_id"]
    assert not refund("TXN1002")["success"]
    decide("refund", first, "rejected", "This one is the real purchase", "a")
    assert refund("TXN1002")["success"]
    assert not refund("TXN1001")["success"]


def test_resolved_dispute_reaches_the_customer(client, staff):
    from tools.support_tools import check_failed_transfer, open_transfer_dispute
    ticket = open_transfer_dispute("CUST001", "TXN1006")["ticket"]
    url = f"/staff/tickets/{ticket['ticket_id']}/decision"
    assert client.post(url, json={"decision": "resolved", "note": "Reversed today"}, headers=staff).status_code == 200
    result = check_failed_transfer("CUST001", "TXN1006")
    assert result["state"] == "dispute_closed" and "Reversed today" in result["message"]
    assert not open_transfer_dispute("CUST001", "TXN1006")["success"]


def test_older_database_gains_staff_columns(tmp_path, client, monkeypatch):
    from app import database
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""CREATE TABLE refunds (id INTEGER PRIMARY KEY, refund_id TEXT, customer_id TEXT,
            transaction_id TEXT, amount REAL, currency TEXT, reason TEXT, status TEXT, created_at TEXT)""")
        conn.execute("INSERT INTO refunds VALUES (1,'R','CUST001','TXN1001',1,'$','x','pending','then')")
    monkeypatch.setattr(database, "DB_PATH", path)
    for _ in range(2):
        database.init_database()
    assert database.decide("refund", "R", "approved", "note", "a")
    assert database.get_refunds("CUST001")[0]["staff_note"] == "note"
