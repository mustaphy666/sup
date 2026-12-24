import importlib
import socket
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture(scope="session")
def application(tmp_path_factory):
    # Patch before importing any application module or singleton.
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_PATH", str(tmp_path_factory.mktemp("bootstrap") / "test.db"))
        patch.setenv("SECRET_KEY", "offline-test-secret-not-for-production-123456")
        patch.setenv("GEMINI_API_KEY", "offline-test-key")
        # Set explicitly so a developer's own .env cannot change the results.
        patch.setenv("STAFF_EMAIL", "")
        patch.setenv("STAFF_PASSWORD", "")
        patch.setenv("DEMO_ENABLED", "true")
        patch.setenv("GEMINI_MODEL", "")

        def forbidden(*args, **kwargs):
            raise AssertionError("External network/API access is forbidden in tests")

        def local_only(original):
            # Windows event loops connect to themselves over 127.0.0.1 at startup.
            def guarded(sock, address):
                if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
                    return original(sock, address)
                return forbidden()
            return guarded

        def offline_gemini(**kwargs):
            client = Mock()
            client.models.embed_content = Mock(side_effect=forbidden)
            client.models.generate_content = Mock(side_effect=forbidden)
            client.aio.models.generate_content = AsyncMock(side_effect=forbidden)
            return client

        patch.setattr(socket.socket, "connect", local_only(socket.socket.connect))
        patch.setattr(socket.socket, "connect_ex", local_only(socket.socket.connect_ex))
        from google import genai
        import qdrant_client

        patch.setattr(genai, "Client", offline_gemini)
        qdrant = Mock()
        qdrant.get_collections.return_value.collections = []
        qdrant.query_points.side_effect = forbidden
        patch.setattr(qdrant_client, "QdrantClient", Mock(return_value=qdrant))
        yield importlib.import_module("app.main")


@pytest.fixture
def client(application, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import database
    from memory.conversation_memory import ConversationMemory
    path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(application, "conversation_memory", ConversationMemory(path))
    monkeypatch.setattr(application.llm_service, "generate_response",
                        AsyncMock(return_value={"response": "Offline reply", "actions": []}))
    application.request_tracker.clear()
    try:
        with TestClient(application.app) as test_client:
            yield test_client
    finally:
        application.request_tracker.clear()


@pytest.fixture
def account(client, monkeypatch):
    from tools.support_tools import CUSTOMERS, TRANSACTIONS
    def create(customer_id="TEST001"):
        email = f"{customer_id.lower()}@example.test"
        monkeypatch.setitem(CUSTOMERS, customer_id, {
            "customer_id": customer_id, "email": email, "name": "Test Customer",
            "plan": "Basic", "status": "active",
        })
        monkeypatch.setitem(TRANSACTIONS, customer_id, [])
        credentials = {"email": email, "password": "StrongPassword123!"}
        assert client.post("/auth/register", json=credentials).status_code == 200
        login = client.post("/auth/login", json=credentials)
        assert login.status_code == 200
        return credentials, {"Authorization": "Bearer " + login.json()["access_token"]}
    return create