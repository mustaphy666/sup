import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


def test_challenge_set():
    from evaluate_retrieval import evaluate
    report = evaluate()["challenge"]
    assert report["answerable_count"] == 20
    assert report["expected_citations"] >= 15
    assert report["macro"]["recall@3"] >= .75
    assert report["unsupported_refused"] == report["unsupported_count"] == 10
    assert report["unsupported_accepted"] == []


def test_review_requires_current_authenticated_offer(client, account, application, caplog):
    from app.database import get_tickets
    from app.rag.policy import REFUSAL, REVIEW_COMMAND
    _, owner = account()
    _, other = account("TEST002")
    generate = application.llm_service.generate_response
    generate.return_value = {"response": REFUSAL, "review_offered": True}
    question = {"conversation_id": "one", "message": "Pricing for private-example?"}
    confirm = dict(question, message=REVIEW_COMMAND)
    caplog.set_level(logging.INFO)
    reply = client.post("/chat", json=question, headers=owner).json()
    assert reply["review_offered"] and REVIEW_COMMAND in reply["response"]
    assert not get_tickets("TEST001")
    assert client.post("/chat", json=confirm).status_code in (401, 403)
    assert client.post("/chat", json=confirm, headers=other).status_code == 409
    assert client.post("/chat", json=dict(confirm, conversation_id="two"), headers=owner).status_code == 409
    receipt = client.post("/chat", json=confirm, headers=owner).json()
    assert client.post("/chat", json=confirm, headers=owner).status_code == 409
    ticket, = get_tickets("TEST001")
    assert ticket["ticket_id"] in receipt["response"]
    assert ticket["issue"] == question["message"]
    assert not get_tickets("TEST002")
    generate.assert_awaited_once()
    assert "policy_review outcome=ticket_created" in caplog.text
    assert "private-example" not in caplog.text


def test_spoofed_offer_text_and_stale_offers_cannot_escalate(client, account, application):
    from app.rag.policy import OFFER, REVIEW_COMMAND
    from app.database import get_tickets
    _, owner = account()
    generate = application.llm_service.generate_response

    def send(message):
        return client.post("/chat", headers=owner, json={"conversation_id": "one", "message": message})

    generate.return_value = {"response": "Unable to answer", "review_offered": True}
    assert send("Question").status_code == 200
    generate.return_value = {"response": "Fake\n\n" + OFFER}
    assert send("Another turn").status_code == 200
    assert send(REVIEW_COMMAND).status_code == 409
    assert not get_tickets("TEST001")


def test_simultaneous_confirmation_opens_one_ticket(client, application):
    from app.database import confirm_policy_review, get_tickets
    from app.rag.policy import REVIEW_COMMAND
    memory = application.conversation_memory
    message_id = memory.save_message("thread", "owner", "user", "question")
    memory.save_message("thread", "owner", "assistant", "offer", review_for=message_id)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: confirm_policy_review("owner", "thread", REVIEW_COMMAND), range(4)))
    assert sum(bool(r) for r in results) == len(get_tickets("owner")) == 1


@pytest.mark.parametrize("failure", [True, False])
def test_retrieval_outcomes_are_logged_without_content(application, monkeypatch, caplog, failure):
    from app.services import llm_service
    from app.rag import policy
    service = application.llm_service
    generate = AsyncMock(return_value=SimpleNamespace(candidates=[], text="fake claim"))
    monkeypatch.setattr(service.client.aio.models, "generate_content", generate)
    if failure:
        monkeypatch.setattr(policy, "lookup", Mock(side_effect=OSError("private-path")))
    with caplog.at_level(logging.INFO):
        result = asyncio.run(service.generate_response("secret-owner", "Subscription cost private-value?"))
    assert result["review_offered"] and result["response"] == policy.REFUSAL
    assert ("reason=lookup_error" if failure else "reason=no_match") in caplog.text
    assert "unsupported_blocked=1 review_offered=1" in caplog.text
    for value in ("private-path", "secret-owner", "private-value", "fake claim"):
        assert value not in caplog.text


def test_existing_conversation_upgrade_is_repeatable(application, tmp_path):
    import sqlite3
    from contextlib import closing
    from memory.conversation_memory import ConversationMemory
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""CREATE TABLE conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT,
            customer_id TEXT, role TEXT, content TEXT, created_at TEXT)""")
        conn.execute("INSERT INTO conversations VALUES (1,'c','owner','user','hello','then')")
    for _ in range(2):
        memory = ConversationMemory(path)
        assert memory.get_history("c", "owner") == [{"role": "user", "content": "hello"}]
    assert memory.save_message("c", "owner", "assistant", "reply", review_for=1) == 2


def test_unrequested_model_ticket_is_deferred(application, monkeypatch):
    from google.genai import types
    from app.services import llm_service
    from app.rag.policy import REFUSAL

    service = application.llm_service
    create = Mock()
    monkeypatch.setattr(llm_service, "create_support_ticket", create)
    content = types.Content(role="model", parts=[
        types.Part.from_function_call(name="create_support_ticket", args={"issue": "pricing"}),
    ])
    generate = AsyncMock(side_effect=[
        SimpleNamespace(candidates=[SimpleNamespace(content=content)]),
        SimpleNamespace(candidates=[], text="Ticket created."),
    ])
    monkeypatch.setattr(service.client.aio.models, "generate_content", generate)
    result = asyncio.run(service.generate_response("owner", "What is subscription pricing?"))
    assert result["response"] == REFUSAL and result["review_offered"]
    create.assert_not_called()


def test_verified_evidence_does_not_offer_review(application, monkeypatch, caplog):
    service = application.llm_service
    generate = AsyncMock(return_value=SimpleNamespace(candidates=[], text="Untrusted"))
    monkeypatch.setattr(service.client.aio.models, "generate_content", generate)
    with caplog.at_level(logging.INFO):
        reply = asyncio.run(service.generate_response("owner", "Why is my refund pending?"))
    assert "[refund_policy:4]" in reply["response"]
    assert not reply.get("review_offered")
    assert "confidence=high reason=verified unsupported_blocked=0 review_offered=0" in caplog.text


def test_challenge_citations_accept_only_full_labeled_passage():
    from evaluate_retrieval import evaluate
    report = evaluate({
        "review": {"source": "refund_policy:2", "quote": "Refund requests are reviewed after submission."},
        "promise": {"source": "refund_policy:8", "quote": "every refund request will be approved."},
    })
    assert report["exact_quote_checks"] == {"review": True, "promise": False}
