"""Integration tests for chat endpoints."""

from unittest.mock import patch

import pytest


@pytest.fixture
def auth_headers(client):
    """Get authentication headers."""
    # Create a test user and get token
    response = client.post(
        "/auth/login",
        json={"email": "testchat@example.com"},
    )
    assert response.status_code == 200

    # Simulate token verification
    from auth import create_magic_token

    token = create_magic_token("testchat@example.com")
    response = client.get(f"/auth/verify?token={token}")
    assert response.status_code == 200

    access_token = response.json()["access_token"]
    return {"Authorization": f"Bearer {access_token}"}


@pytest.fixture
def client_with_openai_key(mock_db):
    """Test client with OpenAI key configured (mocked agent)."""
    # Import the mock functions from tests.conftest module
    import sys
    from pathlib import Path
    from unittest.mock import AsyncMock

    # Add tests directory to path
    tests_dir = Path(__file__).parent.parent
    if str(tests_dir) not in sys.path:
        sys.path.insert(0, str(tests_dir))

    # Import directly from conftest module in tests directory
    import conftest

    from models.chat import TokenUsage

    with (
        patch("main.init_db", new_callable=AsyncMock),
        patch("main.close_db", new_callable=AsyncMock),
        patch("main.init_meilisearch", conftest.mock_init_meilisearch),
        # Patch where get_meilisearch_client is USED, not where it's defined
        patch(
            "services.search.service.get_meilisearch_client",
            conftest.mock_get_meilisearch_client,
        ),
        patch("services.chat.service.get_chat_agent", conftest.mock_get_chat_agent),
        patch("services.email.send_magic_link_email", conftest.mock_send_email),
        patch("services.admin_notify.telegram", conftest.mock_admin_notify_telegram),
        patch("services.admin_notify.email", conftest.mock_admin_notify_email),
        # Set openai_api_key to a mock value so endpoints proceed
        patch("routers.chat.settings.openai_api_key", "mock-api-key"),
        patch.object(TokenUsage, "aggregate", conftest.mock_token_usage_aggregate),
    ):
        from fastapi.testclient import TestClient

        from core.rate_limiting import limiter
        from main import app

        limiter.reset()

        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client


def test_chat_stream_without_openai_key(client, auth_headers):
    """Test chat stream endpoint returns 503 when OpenAI key not configured."""
    response = client.post(
        "/chat/stream",
        json={"prompt": "Hello"},
        headers=auth_headers,
    )
    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"].lower()


def test_chat_complete_without_openai_key(client, auth_headers):
    """Test chat complete endpoint returns 503 when OpenAI key not configured."""
    response = client.post(
        "/chat",
        json={"prompt": "Hello"},
        headers=auth_headers,
    )
    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"].lower()


def test_chat_stream_validation_error(client, auth_headers):
    """Test chat stream with invalid input."""
    response = client.post(
        "/chat/stream",
        json={"prompt": "  "},  # Whitespace only
        headers=auth_headers,
    )
    assert response.status_code == 422  # Validation error


def test_chat_complete_validation_error(client, auth_headers):
    """Test chat complete with invalid input."""
    response = client.post(
        "/chat",
        json={"prompt": ""},  # Empty prompt
        headers=auth_headers,
    )
    assert response.status_code == 422  # Validation error


def test_chat_invalid_session_id(client, auth_headers):
    """Test chat with invalid session ID format."""
    response = client.post(
        "/chat",
        json={"prompt": "Hello", "session_id": "invalid"},
        headers=auth_headers,
    )
    assert response.status_code == 422  # Validation error


def test_list_sessions(client, auth_headers):
    """Test listing chat sessions."""
    response = client.get("/chat/sessions", headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_list_sessions_with_pagination(client, auth_headers):
    """Test listing sessions with pagination."""
    response = client.get(
        "/chat/sessions?limit=10&offset=0",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_usage_stats(client, auth_headers):
    """Test getting token usage statistics."""
    response = client.get("/chat/usage", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "prompt_tokens" in data
    assert "completion_tokens" in data
    assert "total_tokens" in data
    assert "request_count" in data


def test_chat_complete_success(client_with_openai_key):
    """Test successful non-streaming chat with mocked agent."""
    # Get auth headers using the client_with_openai_key
    response = client_with_openai_key.post(
        "/auth/login",
        json={"email": "testchat2@example.com"},
    )
    assert response.status_code == 200

    from auth import create_magic_token

    token = create_magic_token("testchat2@example.com")
    response = client_with_openai_key.get(f"/auth/verify?token={token}")
    assert response.status_code == 200
    access_token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    # Test chat complete
    response = client_with_openai_key.post(
        "/chat",
        json={"prompt": "Hello, how are you?"},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "session_id" in data
    assert "usage" in data
    assert data["response"] == "This is a mock response from the AI."


def test_chat_stream_success(client_with_openai_key):
    """Test successful streaming chat with mocked agent."""
    # Get auth headers
    response = client_with_openai_key.post(
        "/auth/login",
        json={"email": "testchat3@example.com"},
    )
    assert response.status_code == 200

    from auth import create_magic_token

    token = create_magic_token("testchat3@example.com")
    response = client_with_openai_key.get(f"/auth/verify?token={token}")
    assert response.status_code == 200
    access_token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    # Test chat stream
    response = client_with_openai_key.post(
        "/chat/stream",
        json={"prompt": "Tell me a story"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"

    # Read stream content
    content = response.text
    assert "data:" in content
    assert "[DONE]" in content


def test_get_session(client_with_openai_key):
    """Test getting session details."""
    # Get auth headers
    response = client_with_openai_key.post(
        "/auth/login",
        json={"email": "testchat4@example.com"},
    )
    assert response.status_code == 200

    from auth import create_magic_token

    token = create_magic_token("testchat4@example.com")
    response = client_with_openai_key.get(f"/auth/verify?token={token}")
    assert response.status_code == 200
    access_token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    # Create a chat session
    response1 = client_with_openai_key.post(
        "/chat",
        json={"prompt": "First message"},
        headers=headers,
    )
    assert response1.status_code == 200
    session_id = response1.json()["session_id"]

    # Get session details
    response2 = client_with_openai_key.get(
        f"/chat/sessions/{session_id}",
        headers=headers,
    )
    assert response2.status_code == 200
    data = response2.json()
    assert data["id"] == session_id
    assert "messages" in data
    assert len(data["messages"]) == 2  # user + assistant


def test_chat_requires_auth(client):
    """Test that chat endpoints require authentication."""
    response = client.post("/chat", json={"prompt": "Hello"})
    assert response.status_code == 401


def test_chat_stream_requires_auth(client):
    """Test that chat stream requires authentication."""
    response = client.post("/chat/stream", json={"prompt": "Hello"})
    assert response.status_code == 401


def test_sessions_require_auth(client):
    """Test that session endpoints require authentication."""
    response = client.get("/chat/sessions")
    assert response.status_code == 401
