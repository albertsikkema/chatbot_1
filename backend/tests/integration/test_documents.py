"""Integration tests for documents endpoints."""

import pytest


@pytest.fixture
def auth_headers(client):
    """Get authentication headers."""
    # Create a test user and get token
    response = client.post(
        "/auth/login",
        json={"email": "testdoc@example.com"},
    )
    assert response.status_code == 200

    # Simulate token verification
    from auth import create_magic_token

    token = create_magic_token("testdoc@example.com")
    response = client.get(f"/auth/verify?token={token}")
    assert response.status_code == 200

    access_token = response.json()["access_token"]
    return {"Authorization": f"Bearer {access_token}"}


def test_create_document(client, auth_headers):
    """Test creating a document."""
    response = client.post(
        "/documents",
        json={
            "title": "Test Document",
            "content": "This is test content",
            "doc_type": "text",
        },
        headers=auth_headers,
    )
    # Should work with mocked Meilisearch
    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert data["title"] == "Test Document"


def test_create_document_validation_error(client, auth_headers):
    """Test document creation with invalid data."""
    response = client.post(
        "/documents",
        json={
            "title": "",  # Empty title
            "content": "Content",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_create_document_invalid_type(client, auth_headers):
    """Test document creation with invalid doc_type."""
    response = client.post(
        "/documents",
        json={
            "title": "Test",
            "content": "Content",
            "doc_type": "invalid_type",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_search_documents(client, auth_headers):
    """Test searching documents."""
    response = client.post(
        "/documents/search",
        json={"query": "test query"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert isinstance(data["results"], list)


def test_search_documents_with_params(client, auth_headers):
    """Test search with all parameters."""
    response = client.post(
        "/documents/search",
        json={
            "query": "test",
            "limit": 5,
            "semantic_ratio": 0.7,
            "doc_type": "markdown",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200


def test_search_validation_error(client, auth_headers):
    """Test search with invalid parameters."""
    response = client.post(
        "/documents/search",
        json={
            "query": "",  # Empty query
        },
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_list_documents(client, auth_headers):
    """Test listing documents."""
    response = client.get("/documents", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "documents" in data
    assert isinstance(data["documents"], list)


def test_list_documents_with_pagination(client, auth_headers):
    """Test listing with pagination."""
    response = client.get(
        "/documents?limit=10&offset=0",
        headers=auth_headers,
    )
    assert response.status_code == 200


def test_delete_document(client, auth_headers):
    """Test deleting a document."""
    # Mock will return False (not found) since we didn't actually create one
    response = client.delete("/documents/test_doc_id", headers=auth_headers)
    assert response.status_code == 404


def test_documents_require_auth(client):
    """Test that document endpoints require authentication."""
    response = client.post(
        "/documents",
        json={"title": "Test", "content": "Content"},
    )
    assert response.status_code == 401

    response = client.post("/documents/search", json={"query": "test"})
    assert response.status_code == 401

    response = client.get("/documents")
    assert response.status_code == 401

    response = client.delete("/documents/test_id")
    assert response.status_code == 401
