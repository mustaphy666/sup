"""Refunds and disputes: proposed by the model, submitted only by the customer."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.test_policy_selection import pick, run


def test_question_about_a_refund_never_creates_one(client, application, monkeypatch):
    from tools.support_tools import get_customer_refunds
    reply, _ = run(application, monkeypatch, "Una go refund am?",
                   [("get_transactions", {})], [("request_refund", {"transaction_id": "TXN1002", "reason": "x"})],
                   [pick("refund_policy:3")])
    assert reply["confirm"] == "Confirm refund TXN1002"
    assert "possible duplicate of TXN1001" in reply["response"]
    assert "Nothing has been submitted yet" in reply["response"]
    assert get_customer_refunds("CUST001")["refunds"] == []


def test_ineligible_refund_gets_no_offer(client, application, monkeypatch):
    reply, _ = run(application, monkeypatch, "Refund TXN1004",
                   [("request_refund", {"transaction_id": "TXN1004", "reason": "x"})])
    assert "confirm" not in reply and "window for this payment has passed" in reply["response"]


@pytest.fixture
def tunde(client):
    token = client.post("/auth/register", json={
        "email": "tunde@example.com", "password": "StrongPassword123!"}).json()["access_token"]

    def send(message):
        return client.post("/chat", headers={"Authorization": f"Bearer {token}"},
                           json={"conversation_id": "one", "message": message}).json()
    return send


def test_customer_confirms_refund_once(tunde, application):
    first, again = tunde("confirm refund txn1001"), tunde("Confirm refund TXN1001")
    assert "REFUND-" in first["response"] and "no money has been returned" in first["response"]
    assert "already exists" in again["response"]
    assert "genuine purchase" in tunde("Confirm refund TXN1002")["response"]
    application.llm_service.generate_response.assert_not_called()


def test_customer_cannot_confirm_for_someone_else(tunde):
    assert "not found" in tunde("Confirm refund TXN2001")["response"]
    assert "not found" in tunde("Confirm dispute TXN2001")["response"]


def test_confirmation_must_be_the_whole_message(tunde, application):
    tunde("Should I say Confirm refund TXN1001?")
    application.llm_service.generate_response.assert_awaited_once()


@pytest.mark.parametrize("transfer, state, can_dispute", [
    ("TXN1005", "waiting", False), ("TXN1006", "overdue", True),
    ("TXN1007", "reversed", False), ("TXN1008", "pending", False),
])
def test_transfer_states(client, transfer, state, can_dispute):
    from tools.support_tools import check_failed_transfer, check_refund_eligibility
    result = check_failed_transfer("CUST001", transfer)
    assert (result["state"], result["can_dispute"]) == (state, can_dispute)
    assert check_refund_eligibility("CUST001", transfer)["eligible"] is False
    assert check_failed_transfer("CUST002", transfer)["success"] is False


def test_overdue_transfer_is_offered_and_disputed_once(client, tunde, application, monkeypatch):
    from tools.support_tools import check_failed_transfer, open_transfer_dispute
    reply, _ = run(application, monkeypatch, "Dem debit me but the transfer fail",
                   [("get_transactions", {})], [("check_failed_transfer", {"transaction_id": "TXN1006"})])
    assert "TXN1001" not in reply["response"]  # the checked transfer, not the whole list
    assert reply["confirm"] == "Confirm dispute TXN1006" and "Invented" not in reply["response"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: open_transfer_dispute("CUST001", "TXN1006"), range(3)))
    assert sum(r["success"] for r in results) == 1
    assert check_failed_transfer("CUST001", "TXN1006")["state"] == "disputed"
    assert "couldn't submit" in tunde("Confirm dispute TXN1006")["response"]
    assert "couldn't submit" in tunde("Confirm dispute TXN1005")["response"]


def test_written_transfer_policy_matches_the_rule():
    from tools.support_tools import REVERSAL_DAYS
    text = (Path(__file__).resolve().parents[1] / "data/knowledge/transfer_policy.txt").read_text(encoding="utf-8")
    assert f"within {REVERSAL_DAYS} days" in text and f"after {REVERSAL_DAYS} days" in text
