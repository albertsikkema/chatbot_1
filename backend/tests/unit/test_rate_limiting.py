"""Unit tests for rate limiting utilities."""

from unittest.mock import Mock

from core.rate_limiting import get_real_ip


class TestGetRealIP:
    """Test get_real_ip function for proxy header extraction."""

    def test_extracts_from_x_forwarded_for(self) -> None:
        """Test extraction from X-Forwarded-For header."""
        mock_request = Mock()
        mock_request.headers.get.side_effect = lambda key: {
            "X-Forwarded-For": "203.0.113.195, 10.0.0.1"
        }.get(key)
        mock_request.client.host = "10.0.0.1"

        ip = get_real_ip(mock_request)
        assert ip == "203.0.113.195"

    def test_extracts_from_x_real_ip(self) -> None:
        """Test extraction from X-Real-IP header when X-Forwarded-For absent."""
        mock_request = Mock()
        mock_request.headers.get.side_effect = lambda key: {
            "X-Real-IP": "198.51.100.42"
        }.get(key)
        mock_request.client.host = "10.0.0.1"

        ip = get_real_ip(mock_request)
        assert ip == "198.51.100.42"

    def test_fallback_to_client_host(self) -> None:
        """Test fallback to request.client.host when no proxy headers."""
        mock_request = Mock()
        mock_request.headers.get.return_value = None
        mock_request.client.host = "192.168.1.100"

        ip = get_real_ip(mock_request)
        assert ip == "192.168.1.100"

    def test_returns_unknown_when_no_client(self) -> None:
        """Test returns 'unknown' when no headers and no client."""
        mock_request = Mock()
        mock_request.headers.get.return_value = None
        mock_request.client = None

        ip = get_real_ip(mock_request)
        assert ip == "unknown"

    def test_x_forwarded_for_priority_over_x_real_ip(self) -> None:
        """Test X-Forwarded-For takes priority over X-Real-IP."""
        mock_request = Mock()
        mock_request.headers.get.side_effect = lambda key: {
            "X-Forwarded-For": "203.0.113.195",
            "X-Real-IP": "198.51.100.42",
        }.get(key)
        mock_request.client.host = "10.0.0.1"

        ip = get_real_ip(mock_request)
        assert ip == "203.0.113.195"
