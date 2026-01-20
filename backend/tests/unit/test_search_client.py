"""Unit tests for search client initialization."""

from unittest.mock import MagicMock, patch

import pytest


def test_get_meilisearch_client():
    """Test getting Meilisearch client."""
    # Reset the global client first
    import services.search.client as client_module
    from services.search.client import get_meilisearch_client

    client_module._client = None

    with patch("services.search.client.meilisearch.Client") as mock_client_class:
        mock_instance = MagicMock()
        mock_client_class.return_value = mock_instance

        # First call creates client
        result = get_meilisearch_client()
        assert result == mock_instance
        mock_client_class.assert_called_once()

        # Second call returns same client
        result2 = get_meilisearch_client()
        assert result2 == mock_instance
        # Should still only be called once (cached)
        mock_client_class.assert_called_once()


@pytest.mark.asyncio
async def test_init_meilisearch_creates_index():
    """Test Meilisearch initialization creates index."""
    import meilisearch.errors

    from services.search.client import init_meilisearch

    with (
        patch("services.search.client.get_meilisearch_client") as mock_get_client,
        patch("services.search.client.settings") as mock_settings,
    ):
        mock_client = MagicMock()
        mock_index = MagicMock()

        # Create proper mock response for MeilisearchApiError
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = '{"message": "Index not found"}'
        mock_response.json.return_value = {"message": "Index not found"}

        mock_client.get_index.side_effect = meilisearch.errors.MeilisearchApiError(
            "Index not found", mock_response
        )
        mock_client.create_index.return_value = None
        mock_client.index.return_value = mock_index
        mock_get_client.return_value = mock_client
        mock_settings.openai_api_key = None

        await init_meilisearch()

        # Should try to get index (fails), then create it
        mock_client.get_index.assert_called_once_with("documents")
        mock_client.create_index.assert_called_once_with(
            "documents", {"primaryKey": "id"}
        )
        mock_index.update_settings.assert_called_once()


@pytest.mark.asyncio
async def test_init_meilisearch_index_exists():
    """Test Meilisearch initialization when index already exists."""
    from services.search.client import init_meilisearch

    with (
        patch("services.search.client.get_meilisearch_client") as mock_get_client,
        patch("services.search.client.settings") as mock_settings,
    ):
        mock_client = MagicMock()
        mock_index = MagicMock()
        mock_client.get_index.return_value = mock_index
        mock_client.index.return_value = mock_index
        mock_get_client.return_value = mock_client
        mock_settings.openai_api_key = None

        await init_meilisearch()

        # Should get index and NOT create it
        mock_client.get_index.assert_called_once_with("documents")
        mock_client.create_index.assert_not_called()
        mock_index.update_settings.assert_called_once()


@pytest.mark.asyncio
async def test_init_meilisearch_with_openai_key():
    """Test Meilisearch initialization with OpenAI embedder."""
    from services.search.client import init_meilisearch

    with (
        patch("services.search.client.get_meilisearch_client") as mock_get_client,
        patch("services.search.client.settings") as mock_settings,
    ):
        mock_client = MagicMock()
        mock_index = MagicMock()
        mock_client.get_index.return_value = mock_index
        mock_client.index.return_value = mock_index
        mock_get_client.return_value = mock_client
        mock_settings.openai_api_key = "sk-test-key"
        mock_settings.embedding_model = "text-embedding-3-small"

        await init_meilisearch()

        # Verify embedder was configured in settings
        call_args = mock_index.update_settings.call_args[0][0]
        assert "embedders" in call_args
        assert call_args["embedders"]["default"]["source"] == "openAi"


@pytest.mark.asyncio
async def test_init_meilisearch_communication_error():
    """Test graceful failure when Meilisearch is unavailable."""
    from services.search.client import init_meilisearch

    with patch("services.search.client.get_meilisearch_client") as mock_get_client:
        import meilisearch.errors

        mock_get_client.side_effect = meilisearch.errors.MeilisearchCommunicationError(
            "Connection refused"
        )

        # Should not raise, just log warning
        await init_meilisearch()


def test_close_meilisearch():
    """Test closing Meilisearch client."""
    import services.search.client as client_module
    from services.search.client import close_meilisearch

    # Set a mock client
    client_module._client = MagicMock()

    close_meilisearch()

    # Should reset to None
    assert client_module._client is None
