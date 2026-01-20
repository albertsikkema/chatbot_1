"""Tests for Telegram service."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.telegram.base import TelegramMessage
from services.telegram.bot_provider import BotProvider
from services.telegram.console_provider import ConsoleProvider
from services.telegram.queue import QueuedMessage, TelegramQueue


@pytest.fixture
def telegram_message():
    """Sample telegram message for tests."""
    return TelegramMessage(
        chat_id="-1001234567890",
        text="Test message",
    )


@pytest.fixture
def mock_settings():
    """Mock settings for tests."""
    settings = MagicMock()
    settings.telegram_bot_token = "123456:ABC-DEF-test-token"
    settings.telegram_chat_id = "-1001234567890"
    settings.telegram_provider = "auto"
    return settings


class TestTelegramMessage:
    """Tests for TelegramMessage dataclass."""

    def test_default_values(self):
        """Message has sensible defaults."""
        msg = TelegramMessage(chat_id="123", text="Hello")
        assert msg.chat_id == "123"
        assert msg.text == "Hello"
        assert msg.parse_mode == "HTML"
        assert msg.disable_notification is False

    def test_custom_values(self):
        """Message accepts custom values."""
        msg = TelegramMessage(
            chat_id="456",
            text="Silent message",
            parse_mode="Markdown",
            disable_notification=True,
        )
        assert msg.chat_id == "456"
        assert msg.text == "Silent message"
        assert msg.parse_mode == "Markdown"
        assert msg.disable_notification is True


class TestConsoleProvider:
    """Tests for ConsoleProvider."""

    @pytest.mark.asyncio
    async def test_send_returns_true(self, telegram_message):
        """Console provider always succeeds."""
        provider = ConsoleProvider()
        result = await provider.send(telegram_message)
        assert result is True

    def test_name(self):
        """Console provider has correct name."""
        provider = ConsoleProvider()
        assert provider.name == "console"


class TestBotProvider:
    """Tests for BotProvider."""

    def test_initialization(self, mock_settings):
        """Bot provider initializes with settings."""
        provider = BotProvider(mock_settings)
        assert provider.settings == mock_settings
        assert "123456:ABC-DEF-test-token" in provider.base_url

    def test_name(self, mock_settings):
        """Bot provider has correct name."""
        provider = BotProvider(mock_settings)
        assert provider.name == "bot"

    @pytest.mark.asyncio
    async def test_send_success(self, telegram_message, mock_settings):
        """Bot provider sends message successfully."""
        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is True

    @pytest.mark.asyncio
    async def test_send_rate_limit_returns_false(self, telegram_message, mock_settings):
        """Bot provider returns False on rate limit (retryable)."""
        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 429
            mock_response.json.return_value = {"description": "Too many requests"}
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is False  # Retryable

    @pytest.mark.asyncio
    async def test_send_server_error_returns_false(
        self, telegram_message, mock_settings
    ):
        """Bot provider returns False on server error (retryable)."""
        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 500
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is False  # Retryable

    @pytest.mark.asyncio
    async def test_send_client_error_returns_true(
        self, telegram_message, mock_settings
    ):
        """Bot provider returns True on client error (not retryable)."""
        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 400
            mock_response.text = "Bad request"
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is True  # Not retryable (client error)

    @pytest.mark.asyncio
    async def test_send_timeout_returns_false(self, telegram_message, mock_settings):
        """Bot provider returns False on timeout (retryable)."""
        import httpx

        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=httpx.TimeoutException("Request timeout")
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is False  # Retryable

    @pytest.mark.asyncio
    async def test_send_unexpected_error_returns_true(
        self, telegram_message, mock_settings
    ):
        """Bot provider returns True on unexpected error (not retryable)."""
        with patch("services.telegram.bot_provider.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=Exception("Unexpected error")
            )

            provider = BotProvider(mock_settings)
            result = await provider.send(telegram_message)

            assert result is True  # Not retryable (unknown error)


class TestTelegramFactory:
    """Tests for telegram provider factory."""

    def test_create_bot_provider(self):
        """Factory creates Bot provider when configured."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "bot"
        settings.telegram_bot_token = "123456:ABC"

        provider = create_telegram_provider(settings)

        assert isinstance(provider, BotProvider)

    def test_create_console_provider(self):
        """Factory creates Console provider when configured."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "console"

        provider = create_telegram_provider(settings)

        assert isinstance(provider, ConsoleProvider)

    def test_auto_selects_bot(self):
        """Factory auto-selects Bot when token available."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "auto"
        settings.telegram_bot_token = "123456:ABC"

        provider = create_telegram_provider(settings)

        assert isinstance(provider, BotProvider)

    def test_auto_selects_console_fallback(self):
        """Factory auto-selects Console when no token configured."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "auto"
        settings.telegram_bot_token = None

        provider = create_telegram_provider(settings)

        assert isinstance(provider, ConsoleProvider)

    def test_invalid_provider_raises_error(self):
        """Factory raises error for invalid provider name."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "invalid"

        with pytest.raises(ValueError, match="Unknown telegram provider"):
            create_telegram_provider(settings)

    def test_bot_without_token_raises_error(self):
        """Factory raises error when bot selected without token."""
        from services.telegram.factory import create_telegram_provider

        settings = MagicMock()
        settings.telegram_provider = "bot"
        settings.telegram_bot_token = None

        with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN required"):
            create_telegram_provider(settings)


class TestTelegramQueue:
    """Tests for TelegramQueue."""

    @pytest.mark.asyncio
    async def test_initialization(self):
        """Queue initializes with provider."""
        mock_provider = MagicMock()
        mock_provider.name = "test"

        queue = TelegramQueue(mock_provider)

        assert queue.provider == mock_provider
        assert queue.pending_count == 0
        assert queue._running is False

    @pytest.mark.asyncio
    async def test_enqueue_adds_to_queue(self, telegram_message):
        """Enqueue adds message to internal queue."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        await queue.enqueue(telegram_message)

        assert queue.pending_count == 1

    @pytest.mark.asyncio
    async def test_pending_count(self, telegram_message):
        """Queue tracks pending count."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        queue._queue.put_nowait(QueuedMessage(message=telegram_message))
        queue._queue.put_nowait(QueuedMessage(message=telegram_message))

        assert queue.pending_count == 2

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_start_creates_worker(self):
        """Start creates background worker task."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        await queue.start()

        try:
            assert queue._running is True
            assert queue._worker_task is not None
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_start_twice_is_idempotent(self):
        """Starting queue twice does not create multiple workers."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        await queue.start()
        first_task = queue._worker_task

        await queue.start()  # Should return early
        second_task = queue._worker_task

        try:
            assert first_task is second_task
            assert queue._running is True
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_stop_without_start(self):
        """Stop works when worker was never started."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        await queue.stop()

        assert queue._running is False
        assert queue._worker_task is None

    @pytest.mark.asyncio
    async def test_stop_with_timeout(self, telegram_message):
        """Stop handles timeout when queue doesn't drain."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = TelegramQueue(mock_provider)
        await queue.start()
        await queue.enqueue(telegram_message)

        with patch(
            "services.telegram.queue.asyncio.wait_for", side_effect=TimeoutError
        ):
            await queue.stop()

        assert queue._running is False
        assert queue._worker_task is None

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_processes_message_successfully(self, telegram_message):
        """Worker processes message and marks task as done."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        mock_provider.send = AsyncMock(return_value=True)

        queue = TelegramQueue(mock_provider)
        await queue.start()

        try:
            await queue.enqueue(telegram_message)
            await asyncio.wait_for(queue._queue.join(), timeout=2.0)

            mock_provider.send.assert_called_once()
            assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_retries_on_failure(self, telegram_message):
        """Worker retries failed messages up to max_retries."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        mock_provider.send = AsyncMock(side_effect=[False, True])

        queue = TelegramQueue(mock_provider)
        await queue.start()

        try:
            with patch("services.telegram.queue.asyncio.sleep", new_callable=AsyncMock):
                await queue.enqueue(telegram_message)
                await asyncio.wait_for(queue._queue.join(), timeout=2.0)

                assert mock_provider.send.call_count == 2
                assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_gives_up_after_max_retries(self, telegram_message):
        """Worker gives up after max_retries exceeded."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        mock_provider.send = AsyncMock(return_value=False)

        queue = TelegramQueue(mock_provider)
        await queue.start()

        try:
            with patch("services.telegram.queue.asyncio.sleep", new_callable=AsyncMock):
                await queue.enqueue(telegram_message)
                await asyncio.wait_for(queue._queue.join(), timeout=2.0)

                # Initial + 3 retries = 4 calls
                assert mock_provider.send.call_count == 4
                assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_handles_provider_exception(self, telegram_message):
        """Worker handles provider exceptions without crashing."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        mock_provider.send = AsyncMock(side_effect=Exception("Provider error"))

        queue = TelegramQueue(mock_provider)
        await queue.start()

        try:
            await queue.enqueue(telegram_message)
            await asyncio.wait_for(queue._queue.join(), timeout=2.0)

            assert queue.pending_count == 0
            assert queue._running is True
        finally:
            await queue.stop()


class TestQueuedMessage:
    """Tests for QueuedMessage dataclass."""

    def test_default_values(self, telegram_message):
        """QueuedMessage has sensible defaults."""
        queued = QueuedMessage(message=telegram_message)

        assert queued.message == telegram_message
        assert queued.retries == 0
        assert queued.max_retries == 3

    def test_custom_max_retries(self, telegram_message):
        """QueuedMessage accepts custom max_retries."""
        queued = QueuedMessage(message=telegram_message, max_retries=5)

        assert queued.max_retries == 5

    def test_retry_tracking(self, telegram_message):
        """QueuedMessage tracks retries correctly."""
        queued = QueuedMessage(message=telegram_message, max_retries=3)

        assert queued.retries < queued.max_retries

        queued.retries = 3
        assert queued.retries >= queued.max_retries
