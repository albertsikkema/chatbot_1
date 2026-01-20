"""Tests for rate limiting functionality."""

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client() -> TestClient:
    """Create test client.

    Returns:
        Configured TestClient instance
    """
    return TestClient(app)


@pytest.fixture
def low_rate_limit(monkeypatch):
    """Fixture that temporarily sets a very low rate limit.

    Sets rate limit to 1/minute for testing rate limit exceeded scenarios.
    Automatically restores original configuration after test.

    Args:
        monkeypatch: Pytest monkeypatch fixture

    Yields:
        The test limiter instance with low rate limit
    """
    import main
    from core.config import settings
    from core.rate_limiting import create_limiter

    # Set low limit for testing (monkeypatch handles restoration)
    monkeypatch.setattr(settings, "rate_limit_default", "1/minute")

    # Recreate limiter with new settings
    new_limiter = create_limiter()
    monkeypatch.setattr(main, "limiter", new_limiter)
    app.state.limiter = new_limiter

    yield new_limiter

    # Cleanup happens automatically via monkeypatch


class TestRateLimiting:
    """Test rate limiting behavior."""

    def test_proxy_header_ip_extraction(self, client: TestClient) -> None:
        """Verify rate limiting uses client IP from X-Forwarded-For header.

        This test ensures rate limiting works correctly behind reverse proxies
        like Caddy or nginx that set X-Forwarded-For headers.

        Args:
            client: The test client fixture
        """

        from core.rate_limiting import get_real_ip

        # Create mock request with X-Forwarded-For header
        # Simulate Caddy forwarding a request from client 192.168.1.100
        response = client.get("/", headers={"X-Forwarded-For": "192.168.1.100"})
        assert response.status_code == 200

        # Verify the function extracts the correct IP
        class MockRequest:
            def __init__(self):
                self.headers = {"X-Forwarded-For": "192.168.1.100, 10.0.0.1"}
                self.client = type("obj", (object,), {"host": "10.0.0.1"})

        mock_req = MockRequest()
        extracted_ip = get_real_ip(mock_req)
        # Should get first IP in chain (original client), not proxy IP
        assert extracted_ip == "192.168.1.100"

    def test_rate_limit_headers_present(self, client: TestClient) -> None:
        """Verify rate limit headers are included in responses.

        Args:
            client: The test client fixture
        """
        response = client.get("/")

        # Check for rate limit headers
        assert "x-ratelimit-limit" in response.headers
        assert "x-ratelimit-remaining" in response.headers
        assert "x-ratelimit-reset" in response.headers

    def test_health_endpoint_exempt(self, client: TestClient) -> None:
        """Verify health endpoint is exempt from rate limiting.

        Args:
            client: The test client fixture
        """
        response = client.get("/health")

        # Health endpoint should not have rate limit headers
        assert "x-ratelimit-limit" not in response.headers
        assert response.status_code == 200

    def test_rate_limit_exceeded_response(
        self, client: TestClient, low_rate_limit
    ) -> None:
        """Verify rate limit exceeded returns proper 429 response.

        Tests that after exceeding the rate limit, the API returns a 429 status
        with proper error message and Retry-After header.

        Args:
            client: The test client fixture
            low_rate_limit: Fixture that sets rate limit to 1/minute
        """
        # First request should succeed
        response1 = client.get("/")
        assert response1.status_code == 200

        # Second request should be rate limited
        response2 = client.get("/")
        assert response2.status_code == 429

        # SlowAPI middleware returns error in 'error' field (not custom 'type'/'detail')
        # This is the actual behavior after the middleware processes the rate limit
        assert "error" in response2.json()
        assert "Rate limit exceeded" in response2.json()["error"]
        assert "Retry-After" in response2.headers
