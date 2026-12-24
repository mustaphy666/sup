import pytest


@pytest.fixture(autouse=True)
def reset(application):
    from app import demo
    demo._used.clear()


def start(client):
    token = client.post("/auth/demo").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    return headers, client.get("/auth/me", headers=headers).json()["customer_id"]


def say(client, headers, message):
    return client.post("/chat", headers=headers, json={"conversation_id": headers["Authorization"][-20:], "message": message}).json()


def as_staff(client, headers):
    return {"Authorization": "Bearer " + client.post("/auth/demo/staff", headers=headers).json()["access_token"]}


def test_each_visitor_gets_a_separate_account(client):
    (one, one_id), (two, two_id) = start(client), start(client)
    assert one_id != two_id
    account = client.get(f"/customers/{one_id}", headers=one).json()
    assert account["customer"]["customer"]["name"] == "Tunde Bello"
    assert len(account["transactions"]["transactions"]) == 8
    assert "was sent to our team" in say(client, one, "Confirm dispute TXN1006")["response"]
    assert client.get(f"/customers/{two_id}/tickets", headers=two).json()["tickets"] == []
    assert client.get(f"/customers/{one_id}/tickets", headers=two).status_code == 403
    assert "was sent to our team" in say(client, two, "Confirm dispute TXN1006")["response"]


def test_demo_staff_only_reach_their_own_visitor(client):
    from tools.support_tools import get_customer_refunds, request_refund
    (one, one_id), (two, _) = start(client), start(client)
    say(client, one, "Confirm refund TXN1001")
    real = request_refund("CUST001", "TXN1001", "x")["refund"]["refund_id"]
    mine = get_customer_refunds(one_id)["refunds"][0]["refund_id"]
    body = {"decision": "approved", "note": "Looks right"}
    other = as_staff(client, two)
    assert client.get("/staff/queue", headers=other).json() == {"refunds": [], "tickets": [], "demo": True}
    for refund_id in (mine, real):
        assert client.post(f"/staff/refunds/{refund_id}/decision", json=body, headers=other).status_code == 404
    own = as_staff(client, one)
    assert [r["refund_id"] for r in client.get("/staff/queue", headers=own).json()["refunds"]] == [mine]
    assert client.post(f"/staff/refunds/{mine}/decision", json=body, headers=own).status_code == 200
    assert client.get("/auth/me", headers=own).status_code == 401  # staff token is not a customer token


def test_ordinary_customers_cannot_become_staff(client, account):
    _, headers = account()
    assert client.post("/auth/demo/staff", headers=headers).status_code == 403


def test_real_staff_queue_hides_demo_records(client):
    from app.database import decide, staff_queue
    from tools.support_tools import get_customer_refunds
    headers, customer = start(client)
    say(client, headers, "Confirm refund TXN1001")
    assert staff_queue()["refunds"] == []
    with pytest.raises(LookupError):
        decide("refund", get_customer_refunds(customer)["refunds"][0]["refund_id"], "approved", "note", "a")


def test_message_limits_protect_the_model(client, application, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "DEMO_MESSAGES_PER_VISITOR", 2)
    monkeypatch.setattr(config, "DEMO_MESSAGES_PER_DAY", 3)
    (one, _), (two, _) = start(client), start(client)
    replies = [say(client, one, "Hi")["response"] for _ in range(3)]
    assert "used all the messages" in replies[2]
    say(client, two, "Hi")
    assert "today's message limit" in say(client, two, "Hi")["response"]
    assert application.llm_service.generate_response.await_count == 3


def test_old_demos_are_deleted_and_others_kept(client, account):
    from app import database
    account("CUST002")
    headers, customer = start(client)
    say(client, headers, "Confirm dispute TXN1006")
    assert database.delete_old_demos("2000-01-01") == 0
    assert database.delete_old_demos("2999-01-01") == 1
    assert database.get_tickets(customer) == []
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert database.get_user_by_email("cust002@example.test")


def test_demo_can_be_switched_off(client, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "DEMO_ENABLED", False)
    assert client.post("/auth/demo").status_code == 404


def test_page_loads_are_limited_per_session_but_sign_in_is_not_bypassed(client):
    one, _ = start(client)
    two, _ = start(client)
    for _ in range(59):
        client.get("/auth/me", headers=one)
    assert client.get("/auth/me", headers=one).status_code == 429
    assert client.get("/auth/me", headers=two).status_code == 200
    login = {"email": "x@example.test", "password": "StrongPassword123!"}
    codes = [client.post("/auth/login", json=login, headers={"Authorization": f"Bearer {n}"}).status_code for n in range(11)]
    assert codes[-1] == 429


def test_rate_limit_reply_can_be_read_by_the_website(client):
    origin = {"Origin": "https://sup-frontend-three.vercel.app"}
    for _ in range(11):
        reply = client.post("/auth/login", json={"email": "x@example.test", "password": "x"}, headers=origin)
    assert reply.status_code == 429
    assert reply.headers["access-control-allow-origin"] == origin["Origin"]
