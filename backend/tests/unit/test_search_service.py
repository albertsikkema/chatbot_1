"""Unit tests for search service."""

from unittest.mock import MagicMock

import pytest

from services.search.service import SearchService


@pytest.fixture
def mock_meili_client():
    """Mock Meilisearch client."""
    mock_client = MagicMock()
    mock_index = MagicMock()

    # Mock index operations
    mock_index.add_documents.return_value = MagicMock(task_uid="task_123")
    mock_index.search.return_value = {
        "hits": [
            {"id": "doc1", "title": "Test", "content": "Content"},
        ],
        "estimatedTotalHits": 1,
    }
    mock_index.get_documents.return_value = MagicMock(
        results=[{"id": "doc1", "title": "Test"}]
    )
    mock_index.delete_document.return_value = None

    mock_client.index.return_value = mock_index
    return mock_client


def test_sanitize_filter_value():
    """Test filter value sanitization."""
    # Should escape single quotes
    result = SearchService._sanitize_filter_value("user's input")
    assert result == "user''s input"

    # Should handle multiple quotes
    result = SearchService._sanitize_filter_value("test'foo'bar")
    assert result == "test''foo''bar"

    # Should handle no quotes
    result = SearchService._sanitize_filter_value("normal_input")
    assert result == "normal_input"


@pytest.mark.asyncio
async def test_index_document(mock_meili_client, monkeypatch):
    """Test indexing a document."""
    # Patch the client getter
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    doc_id = await service.index_document(
        user_id="user123",
        title="Test Document",
        content="This is test content",
        doc_type="text",
    )

    assert doc_id is not None
    assert len(doc_id) == 36  # UUID format
    mock_meili_client.index.assert_called_with("documents")


@pytest.mark.asyncio
async def test_search(mock_meili_client, monkeypatch):
    """Test searching documents."""
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    results = await service.search(
        user_id="user123",
        query="test query",
        limit=10,
        semantic_ratio=0.5,
    )

    assert len(results) == 1
    assert results[0]["id"] == "doc1"


@pytest.mark.asyncio
async def test_search_with_filter(mock_meili_client, monkeypatch):
    """Test searching with type filter."""
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    await service.search(
        user_id="user123",
        query="test",
        doc_type="markdown",
    )

    # Verify filter was applied
    mock_index = mock_meili_client.index.return_value
    assert mock_index.search.called
    # Check that search was called with query and params
    args, kwargs = mock_index.search.call_args
    assert args[0] == "test"  # query
    assert "filter" in args[1]  # params dict
    assert "type = 'markdown'" in args[1]["filter"]


@pytest.mark.asyncio
async def test_search_for_context(mock_meili_client, monkeypatch):
    """Test searching for RAG context."""
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    context = await service.search_for_context(
        user_id="user123",
        query="python tutorial",
        limit=3,
    )

    assert isinstance(context, str)
    assert "Relevant documents:" in context or context == ""


@pytest.mark.asyncio
async def test_list_documents(mock_meili_client, monkeypatch):
    """Test listing user documents."""
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    docs = await service.list_documents(
        user_id="user123",
        limit=50,
        offset=0,
    )

    assert len(docs) == 1
    assert docs[0]["id"] == "doc1"


@pytest.mark.asyncio
async def test_delete_document_found(mock_meili_client, monkeypatch):
    """Test deleting an existing document."""
    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    result = await service.delete_document("doc1", "user123")

    assert result is True


@pytest.mark.asyncio
async def test_delete_document_not_found(mock_meili_client, monkeypatch):
    """Test deleting a non-existent document."""
    # Mock no results
    mock_index = mock_meili_client.index.return_value
    mock_index.search.return_value = {"hits": []}

    monkeypatch.setattr(
        "services.search.service.get_meilisearch_client",
        lambda: mock_meili_client,
    )

    service = SearchService()
    result = await service.delete_document("nonexistent", "user123")

    assert result is False
