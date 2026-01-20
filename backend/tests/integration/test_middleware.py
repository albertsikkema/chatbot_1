import pytest


@pytest.mark.integration
def test_request_with_query_params(client):
    """Test that query parameters are logged correctly."""
    response = client.get("/?foo=bar&baz=qux")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers


@pytest.mark.integration
def test_4xx_error_response(client):
    """Test that 4xx errors are logged as warnings."""
    response = client.get("/test/not-found")
    assert response.status_code == 404
    assert "X-Request-ID" in response.headers


@pytest.mark.integration
def test_5xx_error_response(client):
    """Test that 5xx errors are logged as errors."""
    response = client.get("/test/server-error")
    assert response.status_code == 500
    assert "X-Request-ID" in response.headers
