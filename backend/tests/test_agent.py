import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest


def test_customer_tool_security(application, monkeypatch):
    from app.services import llm_service

    lookup = Mock()
    monkeypatch.setattr(llm_service, "get_transactions", lookup)
    result = application.llm_service.execute_tool(
        "get_transactions", {"customer_id": "other"}, "owner"
    )
    assert result["success"] is False
    lookup.assert_not_called()


def test_customer_tool_uses_authenticated_id(application, monkeypatch):
    from tools.support_tools import TRANSACTIONS

    monkeypatch.setitem(TRANSACTIONS, "owner", [{"transaction_id": "mine"}])
    monkeypatch.setitem(TRANSACTIONS, "other", [{"transaction_id": "private"}])
    result = application.llm_service.execute_tool("get_transactions", {}, "owner")
    assert result == {"success": True, "transactions": [{"transaction_id": "mine"}]}


def test_unknown_tool(application):
    result = application.llm_service.execute_tool("unknown_tool", {}, "owner")
    assert result == {"success": False, "error": "Unknown tool."}


@pytest.mark.parametrize(
    "error, attempts, delays",
    [
        ("503 UNAVAILABLE", 3, [call(2), call(4)]),
        ("400 INVALID_ARGUMENT", 1, []),
    ],
)
def test_provider_failure_has_bounded_retries_and_safe_reply(
    application, monkeypatch, error, attempts, delays
):
    from app.services import llm_service

    service = application.llm_service
    generate = AsyncMock(side_effect=RuntimeError(error))
    sleep = AsyncMock()
    monkeypatch.setattr(service.client.aio.models, "generate_content", generate)
    monkeypatch.setattr(llm_service, "asyncio", SimpleNamespace(sleep=sleep))

    result = asyncio.run(service.generate_response("owner", "Where is my refund?"))
    assert generate.await_count == attempts
    assert sleep.await_args_list == delays
    assert result["actions"] == []
    assert "temporarily unable" in result["response"]
    assert error not in result["response"]
