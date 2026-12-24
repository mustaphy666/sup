"""The model may only point at policy passages; the backend supplies the words."""
import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import types


def run(application, monkeypatch, message, *turns, final="Invented prose."):
    replies = [SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(
        role="model",
        parts=[types.Part.from_function_call(name=name, args=args) for name, args in calls],
    ))]) for calls in turns]
    replies.append(SimpleNamespace(candidates=[], text=final))
    service = application.llm_service
    generate = AsyncMock(side_effect=replies)
    monkeypatch.setattr(service.client.aio.models, "generate_content", generate)
    reply = asyncio.run(type(service).generate_response(service, "CUST001", message))
    return reply, generate


def pick(*ids, finished=True, answers=True):
    return ("answer_from_policy", {
        "detail_asked": "x", "passage_ids": list(ids), "answers_question": answers, "finished": finished,
    })


def test_selected_passage_is_quoted_with_one_model_call(application, monkeypatch):
    reply, generate = run(application, monkeypatch, "Can I talk to a human agent?", [pick("account_policy:4")])
    assert reply["response"].endswith("[account_policy:4]") and "human assistance" in reply["response"]
    assert not reply.get("review_offered")
    assert generate.await_count == 1


@pytest.mark.parametrize("ids", [[], ["refund_policy:99"], ["refund_policy:4", "made_up:1"]])
def test_empty_or_invented_ids_are_refused(application, monkeypatch, ids):
    from app.rag.policy import REFUSAL
    reply, _ = run(application, monkeypatch, "Do you charge a refund fee?", [pick(*ids)])
    assert reply["response"] == REFUSAL and reply["review_offered"]


@pytest.mark.parametrize("answers", [False, None, "true"])
def test_related_passage_is_labelled_and_offers_review(application, monkeypatch, answers):
    from app.rag.policy import CLOSEST
    reply, _ = run(application, monkeypatch, "Do you charge a refund fee?",
                   [pick("refund_policy:4", answers=answers)])
    assert reply["response"].startswith(CLOSEST) and "[refund_policy:4]" in reply["response"]
    assert reply["review_offered"]


def test_model_prose_never_replaces_the_passage(application, monkeypatch):
    reply, generate = run(application, monkeypatch, "Why is my refund pending?",
                          [pick("refund_policy:4", finished=False)])
    assert generate.await_count == 2
    assert "Invented" not in reply["response"] and "[refund_policy:4]" in reply["response"]


def test_double_debit_combines_records_and_policy(client, application, monkeypatch):
    reply, generate = run(application, monkeypatch, "Abeg una don debit me two times",
                          [("get_transactions", {})], [pick("refund_policy:3")])
    assert "possible duplicate of TXN1002" in reply["response"]
    assert "[refund_policy:3]" in reply["response"]
    assert generate.await_count == 2


def test_parallel_tool_results_share_one_turn(client, application, monkeypatch):
    _, generate = run(application, monkeypatch, "Show my account",
                      [("check_customer", {}), ("get_transactions", {})])
    parts = generate.await_args.kwargs["contents"][-1].parts
    assert [p.function_response.name for p in parts] == ["check_customer", "get_transactions"]


def test_prompt_lists_current_policies_and_model_is_configurable(application, monkeypatch):
    from app.services.llm_service import DEFAULT_MODEL, LLMService
    _, generate = run(application, monkeypatch, "Hello")
    sent = generate.await_args.kwargs
    assert "[refund_policy:9]" in sent["config"].system_instruction
    assert sent["model"] == application.llm_service.model
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert LLMService().model == DEFAULT_MODEL
    monkeypatch.setenv("GEMINI_MODEL", "another-model")
    assert LLMService().model == "another-model"


@pytest.mark.parametrize("age, eligible", [(0, True), (14, True), (15, False), (None, False)])
def test_refund_window(client, monkeypatch, age, eligible):
    from tools import support_tools as tools
    transaction = {"transaction_id": "T", "amount": 5.0, "currency": "$", "status": "completed"}
    if age is not None:
        transaction["date"] = (date.today() - timedelta(days=age)).isoformat()
    monkeypatch.setitem(tools.TRANSACTIONS, "CUST001", [transaction])
    assert tools.check_refund_eligibility("CUST001", "T")["eligible"] is eligible
    assert tools.request_refund("CUST001", "T", "x")["success"] is eligible


def test_written_policy_matches_the_enforced_window():
    from pathlib import Path
    from tools.support_tools import REFUND_WINDOW_DAYS
    text = (Path(__file__).resolve().parents[1] / "data/knowledge/refund_policy.txt").read_text()
    assert f"within {REFUND_WINDOW_DAYS} days" in text
