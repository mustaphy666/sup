"""Regression tests for the problems found in the December review."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

POLICIES = Path(__file__).resolve().parents[1] / "data" / "knowledge"


def ask(application, monkeypatch, message, *tools, final="Model prose."):
    """Run one turn with a scripted model that calls the given tools."""
    from google.genai import types

    turns = [
        SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(
            role="model", parts=[types.Part.from_function_call(name=name, args=args)]
        ))]) for name, args in tools
    ]
    turns.append(SimpleNamespace(candidates=[], text=final))
    service = application.llm_service
    monkeypatch.setattr(service.client.aio.models, "generate_content", AsyncMock(side_effect=turns))
    # Bypass the client fixture's canned reply and run the real agent loop.
    return asyncio.run(type(service).generate_response(service, "CUST001", message))


SEARCH = ("search_knowledge_base", {"query": "refund"})


def test_named_policy_is_quoted_in_full(application, monkeypatch):
    reply = ask(application, monkeypatch, "What is your refund policy?")
    assert all(f"[refund_policy:{n}]" in reply["response"] for n in range(1, 10))
    assert not reply.get("review_offered")


@pytest.mark.parametrize("message", ["What is your shipping policy?", "What is your subscription policy?"])
def test_unknown_policy_is_still_refused(application, monkeypatch, message):
    assert ask(application, monkeypatch, message)["review_offered"]


@pytest.mark.parametrize("tools", [[], [SEARCH]])
def test_plan_question_is_answered_from_the_account(client, application, monkeypatch, tools):
    reply = ask(application, monkeypatch, "What subscription am I currently on?",
                ("check_customer", {}), *tools)
    assert reply["response"] == "You are on the Premium plan and your account is active."
    assert not reply.get("review_offered")


def test_account_lookup_cannot_unlock_unsupported_claims(client, application, monkeypatch):
    reply = ask(application, monkeypatch, "What plan am I on and how much does it cost?",
                ("check_customer", {}), SEARCH, final="It costs $10.")
    assert "$10" not in reply["response"] and reply["review_offered"]


def test_double_debit_reply_keeps_the_transactions(client, application, monkeypatch):
    reply = ask(application, monkeypatch, "Abeg dem debit me two times, I wan collect my money back",
                ("get_transactions", {}))
    assert "TXN1001" in reply["response"] and "possible duplicate of TXN1002" in reply["response"]
    assert "[refund_policy:3]" in reply["response"]


def test_refund_request_is_not_followed_by_a_refusal(client, application, monkeypatch):
    reply = ask(application, monkeypatch, "Can I get a refund for TXN1001?",
                SEARCH, ("check_refund_eligibility", {"transaction_id": "TXN1001"}))
    assert reply["response"] == (
        "TXN1001: Transaction is eligible for refund review. It is a possible duplicate of TXN1002.")


def test_history_returns_latest_messages_in_order(client, application):
    memory = application.conversation_memory
    for n in range(1, 31):
        memory.save_message("long", "owner", "user" if n % 2 else "assistant", str(n))
    assert [m["content"] for m in memory.get_history("long", "owner", 20)] == [str(n) for n in range(11, 31)]


def test_only_one_copy_of_a_duplicate_can_be_refunded(client):
    from tools import support_tools as tools

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda t: tools.request_refund("CUST001", t, "twice"), ["TXN1001", "TXN1002"]))
    assert sorted(r["success"] for r in results) == [False, True]
    left = "TXN1002" if results[0]["success"] else "TXN1001"
    assert tools.check_refund_eligibility("CUST001", left)["eligible"] is False
    assert tools.request_refund("CUST001", "TXN1003", "unused")["success"] is True
