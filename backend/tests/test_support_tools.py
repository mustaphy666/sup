import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta
from functools import partial

import pytest


@pytest.fixture
def support(client, monkeypatch):
    # The client starts the app against a fresh SQLite database before imports.
    from tools import support_tools

    completed = {
        "transaction_id": "shared",
        "amount": 12.50,
        "currency": "USD",
        "date": date.today().isoformat(),
        "status": "completed",
    }
    transactions = {
        "alice": [
            completed,
            {**completed, "transaction_id": "pending", "status": "pending"},
        ],
        "bob": [
            {**completed, "amount": 9.00},
            {**completed, "transaction_id": "bob-only"},
        ],
    }
    monkeypatch.setattr(support_tools, "TRANSACTIONS", transactions)
    return support_tools


def test_refund_eligibility_and_duplicates_are_customer_scoped(support):
    assert support.check_refund_eligibility("alice", "shared")["eligible"] is True
    first = support.request_refund("alice", "shared", "Duplicate charge")
    assert first["success"] is True
    refund = first["refund"]
    assert refund["status"] == "pending"
    assert refund["amount"] == 12.50
    assert datetime.fromisoformat(refund["created_at"]).utcoffset() == timedelta(0)

    assert support.check_refund_eligibility("alice", "shared")["eligible"] is False
    duplicate = support.request_refund("alice", "shared", "Retry")
    assert duplicate["success"] is False
    assert support.get_customer_refunds("alice")["refunds"] == [refund]

    assert support.check_refund_eligibility("bob", "shared")["eligible"] is True
    second = support.request_refund("bob", "shared", "Wrong plan")
    assert second["success"] is True
    assert second["refund"]["amount"] == 9.00
    assert support.get_customer_refunds("bob")["refunds"] == [second["refund"]]


def test_simultaneous_refund_retries_create_one_request(support):
    request = partial(support.request_refund, "alice", "shared")
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(request, ["Initial request", "Retry 1", "Retry 2"]))

    accepted = [result["refund"] for result in results if result["success"]]
    assert len(accepted) == 1
    assert support.get_customer_refunds("alice")["refunds"] == accepted
    for result in results:
        if not result["success"]:
            assert "already exists" in result["error"]


@pytest.mark.parametrize("transaction_id", ["bob-only", "missing", "pending"])
def test_ineligible_transactions_never_create_refunds(support, transaction_id):
    check = support.check_refund_eligibility("alice", transaction_id)
    assert check["eligible"] is False
    assert support.request_refund("alice", transaction_id, "Review")["success"] is False
    assert support.get_customer_refunds("alice")["refunds"] == []
    assert support.get_customer_refunds("bob")["refunds"] == []


def test_ticket_ids_are_unique_and_lists_are_private(support):
    first = support.create_support_ticket("alice", "Delivery")["ticket"]
    other = support.create_support_ticket("bob", "Billing")["ticket"]
    again = support.create_support_ticket("alice", "Account")["ticket"]
    ids = {ticket["ticket_id"] for ticket in (first, other, again)}
    assert len(ids) == 3
    assert all(ticket_id.startswith("TICKET-") for ticket_id in ids)
    assert support.get_customer_tickets("alice")["tickets"] == [again, first]
    assert support.get_customer_tickets("bob")["tickets"] == [other]
    assert first["status"] == "open"
    assert datetime.fromisoformat(first["created_at"]).utcoffset() == timedelta(0)


def test_concurrent_tickets_preserve_existing_ids(support):
    from app.database import create_ticket

    legacy = create_ticket("TICKET-0001", "bob", "Existing ticket")
    issues = [f"Issue {i}" for i in range(6)]
    create = partial(support.create_support_ticket, "alice")
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(create, issues))

    tickets = support.get_customer_tickets("alice")["tickets"]
    assert len(tickets) == len(issues)
    assert {t["issue"] for t in tickets} == set(issues)
    issued = {result["ticket"]["ticket_id"] for result in results}
    assert len(issued) == len(issues)
    assert {ticket["ticket_id"] for ticket in tickets} == issued
    assert support.get_customer_tickets("bob")["tickets"] == [legacy]


def test_rejected_ticket_insert_releases_write_lock(client):
    from app.database import create_ticket, get_tickets

    original = create_ticket("TICKET-0001", "alice", "First")
    with pytest.raises(sqlite3.IntegrityError) as collision:
        create_ticket("TICKET-0001", "bob", "Duplicate")

    # Keep the exception alive while a different connection writes.
    next_ticket = create_ticket("TICKET-0002", "bob", "Retry")
    assert collision.value.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE"
    assert get_tickets("alice") == [original]
    assert get_tickets("bob") == [next_ticket]


def test_conversation_stores_utc_timestamp(client, application):
    from app.database import get_connection

    application.conversation_memory.save_message("thread", "alice", "user", "Hello")
    with closing(get_connection()) as db:
        row = db.execute("SELECT created_at FROM conversations").fetchone()
    assert datetime.fromisoformat(row["created_at"]).utcoffset() == timedelta(0)
