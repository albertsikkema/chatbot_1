"""Unit tests for error tracking module."""

from unittest.mock import patch

from core.error_tracking import (
    clear_user_context,
    init_error_tracking,
    is_enabled,
    set_user_context,
)


def test_init_error_tracking_without_dsn(monkeypatch):
    """Test initialization skips when DSN is not set."""
    monkeypatch.setenv("SENTRY_DSN", "")

    # Reload settings to pick up the environment change
    from core.config import Settings

    settings = Settings()

    # Reset module state before testing
    import core.error_tracking

    core.error_tracking._sentry_enabled = False

    with patch("core.error_tracking.settings", settings):
        # Should not raise
        init_error_tracking()

        # Should report as disabled
        assert not is_enabled()


def test_init_error_tracking_with_dsn(monkeypatch):
    """Test initialization configures SDK when DSN is set."""
    monkeypatch.setenv("SENTRY_DSN", "https://abc@example.com/1")
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "test")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")

    # Reload settings to pick up the environment change
    from core.config import Settings

    settings = Settings()

    # Reset module state before testing
    import core.error_tracking

    core.error_tracking._sentry_enabled = False

    with patch("core.error_tracking.settings", settings):
        with patch("core.error_tracking.sentry_sdk.init") as mock_init:
            init_error_tracking()

            # Verify init was called
            mock_init.assert_called_once()

            # Verify DSN was passed
            call_kwargs = mock_init.call_args.kwargs
            assert call_kwargs["dsn"] == "https://abc@example.com/1"
            assert call_kwargs["environment"] == "test"
            assert call_kwargs["traces_sample_rate"] == 0.1

            # Should report as enabled
            assert is_enabled()


def test_filter_sensitive_data_removes_headers():
    """Test sensitive headers are filtered."""
    from core.error_tracking import _filter_sensitive_data

    event = {
        "request": {
            "headers": {
                "authorization": "Bearer secret",
                "cookie": "session=secret",
                "x-api-key": "secret",
                "content-type": "application/json",
            }
        }
    }

    filtered = _filter_sensitive_data(event, {})

    headers = filtered["request"]["headers"]
    assert "authorization" not in headers
    assert "cookie" not in headers
    assert "x-api-key" not in headers
    assert "content-type" in headers  # Non-sensitive preserved


def test_filter_sensitive_data_handles_missing_headers():
    """Test filter handles events without headers gracefully."""
    from core.error_tracking import _filter_sensitive_data

    # Event with no request
    event1 = {}
    filtered1 = _filter_sensitive_data(event1, {})
    assert filtered1 == {}

    # Event with request but no headers
    event2 = {"request": {}}
    filtered2 = _filter_sensitive_data(event2, {})
    assert filtered2 == {"request": {}}


def test_filter_sensitive_data_adds_request_id():
    """Test request ID is added from context."""
    from core.error_tracking import _filter_sensitive_data
    from middleware.logging_middleware import request_id_var

    request_id_var.set("test-123")

    event = {}
    filtered = _filter_sensitive_data(event, {})

    assert "tags" in filtered
    assert filtered["tags"]["request_id"] == "test-123"


def test_filter_sensitive_data_handles_missing_request_id():
    """Test filter handles missing request ID gracefully."""
    from core.error_tracking import _filter_sensitive_data
    from middleware.logging_middleware import request_id_var

    # Clear request ID
    request_id_var.set("")

    event = {}
    filtered = _filter_sensitive_data(event, {})

    # Tags should not be added if request ID is empty
    assert "tags" not in filtered or "request_id" not in filtered.get("tags", {})


def test_set_user_context():
    """Test setting user context doesn't raise."""
    with patch("core.error_tracking.sentry_sdk.set_user") as mock_set:
        set_user_context("user-123", "user@example.com")
        mock_set.assert_called_once_with(
            {"id": "user-123", "email": "user@example.com"}
        )


def test_set_user_context_without_email():
    """Test setting user context without email."""
    with patch("core.error_tracking.sentry_sdk.set_user") as mock_set:
        set_user_context("user-123")
        mock_set.assert_called_once_with({"id": "user-123"})


def test_clear_user_context():
    """Test clearing user context doesn't raise."""
    with patch("core.error_tracking.sentry_sdk.set_user") as mock_set:
        clear_user_context()
        mock_set.assert_called_once_with(None)


def test_is_enabled_default_state():
    """Test is_enabled returns False by default."""
    # Reset the module state
    import core.error_tracking

    core.error_tracking._sentry_enabled = False

    assert not is_enabled()
