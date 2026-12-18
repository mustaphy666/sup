import pytest


@pytest.mark.parametrize("suffix", ["", "/refunds", "/tickets"])
def test_cross_customer_access(client, account, suffix):
    _, headers = account()
    account("TEST002")
    assert client.get("/customers/TEST001" + suffix, headers=headers).status_code == 200
    assert client.get("/customers/TEST002" + suffix, headers=headers).status_code == 403


def test_authentication(client, account):
    credentials, headers = account()
    assert client.get("/auth/me", headers=headers).json()["customer_id"] == "TEST001"
    assert client.post("/auth/register", json=credentials).status_code == 409
    assert client.post("/auth/login", json={**credentials, "password": "WrongPassword123!"}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/auth/me").status_code in (401, 403)
    from app.database import get_user_by_email
    from app.core.security import verify_password
    stored = get_user_by_email(credentials["email"])["password_hash"]
    assert stored != credentials["password"]
    assert verify_password(credentials["password"], stored)


def test_unknown_customer(client):
    assert client.post("/auth/register", json={
        "email": "unknown@example.test", "password": "StrongPassword123!"
    }).status_code == 403


def test_conversation_isolation(client, account):
    _, owner = account()
    _, other = account("TEST002")
    payload = {"conversation_id": "shared-id", "message": "private message"}
    assert client.post("/chat", json=payload, headers=owner).status_code == 200
    url = "/conversations/shared-id"
    assert client.get(url, headers=other).json()["messages"] == []
    assert client.delete(url, headers=other).status_code == 200
    assert client.get(url, headers=owner).json()["messages"] == [
        {"role": "user", "content": "private message"},
        {"role": "assistant", "content": "Offline reply"},
    ]


@pytest.mark.parametrize("tool", ["check_customer", "get_transactions",
    "check_refund_eligibility", "request_refund", "create_support_ticket",
    "get_customer_refunds", "get_customer_tickets"])
def test_tool_rejects_spoofed_customer(client, application, tool):
    result = application.llm_service.execute_tool(tool, {"customer_id": "TEST002"}, "TEST001")
    assert result == {"success": False, "error": "Unauthorized customer access."}


def test_rate_limit(client):
    for _ in range(10):
        assert client.post("/auth/login", json={
            "email": "unknown@example.test", "password": "StrongPassword123!"
        }).status_code == 401
    assert client.post("/auth/login", json={
        "email": "unknown@example.test", "password": "StrongPassword123!"
    }).status_code == 429
