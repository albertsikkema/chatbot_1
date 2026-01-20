from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.unit
async def test_init_db():
    """Test database initialization."""
    mock_client = MagicMock()
    mock_client.admin.command = AsyncMock(return_value={"ok": 1})
    mock_client.__getitem__ = MagicMock(return_value=MagicMock())

    with (
        patch("core.database.AsyncMongoClient", return_value=mock_client),
        patch("core.database.init_beanie", new_callable=AsyncMock) as mock_beanie,
    ):
        # Reset the global client
        import core.database

        core.database.client = None

        from core.database import init_db

        result = await init_db()

        assert result is mock_client
        assert core.database.client is mock_client
        mock_client.admin.command.assert_called_once_with("ping")
        mock_beanie.assert_called_once()


@pytest.mark.unit
async def test_close_db_with_client():
    """Test database close when client exists."""
    mock_client = MagicMock()
    mock_client.close = MagicMock()

    import core.database

    core.database.client = mock_client

    from core.database import close_db

    await close_db()

    mock_client.close.assert_called_once()
    assert core.database.client is None


@pytest.mark.unit
async def test_close_db_without_client():
    """Test database close when client is None."""
    import core.database

    core.database.client = None

    from core.database import close_db

    # Should not raise any errors
    await close_db()

    assert core.database.client is None


@pytest.mark.unit
async def test_init_db_connection_failure():
    """Test database initialization when connection fails."""
    import core.database

    core.database.client = None

    with patch(
        "core.database.AsyncMongoClient",
        side_effect=Exception("Connection failed"),
    ):
        from core.database import init_db

        with pytest.raises(Exception, match="Connection failed"):
            await init_db()

        # Verify client is still None after failure
        assert core.database.client is None


@pytest.mark.unit
async def test_init_db_ping_failure():
    """Test database initialization when ping command fails."""
    mock_client = MagicMock()
    mock_client.admin.command = AsyncMock(side_effect=Exception("Ping failed"))
    mock_client.close = MagicMock()

    import core.database

    core.database.client = None

    with patch("core.database.AsyncMongoClient", return_value=mock_client):
        from core.database import init_db

        with pytest.raises(Exception, match="Ping failed"):
            await init_db()

        # Verify cleanup was called
        mock_client.close.assert_called_once()
        assert core.database.client is None


@pytest.mark.unit
async def test_init_db_beanie_initialization_failure():
    """Test database initialization when Beanie init fails."""
    mock_client = MagicMock()
    mock_client.admin.command = AsyncMock(return_value={"ok": 1})
    mock_client.__getitem__ = MagicMock(return_value=MagicMock())
    mock_client.close = MagicMock()

    import core.database

    core.database.client = None

    with (
        patch("core.database.AsyncMongoClient", return_value=mock_client),
        patch(
            "core.database.init_beanie",
            new_callable=AsyncMock,
            side_effect=Exception("Beanie init failed"),
        ),
    ):
        from core.database import init_db

        with pytest.raises(Exception, match="Beanie init failed"):
            await init_db()

        # Verify cleanup was called
        mock_client.close.assert_called_once()
        assert core.database.client is None
