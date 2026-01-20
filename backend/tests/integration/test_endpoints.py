from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.integration
def test_read_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"Hello": "World"}


@pytest.mark.integration
def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


@pytest.mark.integration
def test_health_check_db_error(client):
    """Test health check when database ping fails."""
    import core.database

    # Create a mock client that raises an exception on ping
    mock_client = MagicMock()
    mock_client.admin.command = AsyncMock(side_effect=Exception("Connection lost"))
    original_client = core.database.client
    core.database.client = mock_client

    try:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "unhealthy"}
    finally:
        core.database.client = original_client


@pytest.mark.integration
def test_health_check_db_timeout(client):
    """Test health check when database ping times out."""

    import core.database

    # Create a mock client that raises TimeoutError on ping
    mock_client = MagicMock()
    mock_client.admin.command = AsyncMock(side_effect=TimeoutError())
    original_client = core.database.client
    core.database.client = mock_client

    try:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "unhealthy"}
    finally:
        core.database.client = original_client
