"""Tests for email service."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.email.base import EmailMessage
from services.email.console_provider import ConsoleProvider
from services.email.queue import EmailQueue, QueuedEmail
from services.email.resend_provider import ResendProvider
from services.email.smtp_provider import SMTPProvider


@pytest.fixture
def email_message():
    """Sample email message for tests."""
    return EmailMessage(
        to="test@example.com",
        subject="Test Subject",
        html_body="<p>Test body</p>",
        text_body="Test body",
    )


@pytest.fixture
def mock_settings():
    """Mock settings for tests."""
    settings = MagicMock()
    settings.email_from = "noreply@test.com"
    settings.resend_api_key = "re_test_key"
    settings.smtp_hostname = "smtp.test.com"
    settings.smtp_port = 587
    settings.smtp_username = "user@test.com"
    settings.smtp_password = "password"
    settings.smtp_use_tls = False
    settings.smtp_start_tls = True
    return settings


class TestConsoleProvider:
    """Tests for ConsoleProvider."""

    @pytest.mark.asyncio
    async def test_send_logs_email(self, email_message, caplog):
        """Console provider logs email details."""
        provider = ConsoleProvider()
        assert provider.name == "console"

        result = await provider.send(email_message)

        assert result is True

    @pytest.mark.asyncio
    async def test_always_succeeds(self, email_message):
        """Console provider always returns True."""
        provider = ConsoleProvider()
        result = await provider.send(email_message)
        assert result is True


class TestResendProvider:
    """Tests for ResendProvider."""

    @pytest.mark.asyncio
    async def test_send_success(self, email_message, mock_settings):
        """Resend provider sends email successfully."""
        with patch("services.email.resend_provider.resend") as mock_resend:
            mock_resend.Emails.send.return_value = {"id": "test-id"}

            provider = ResendProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is True
            mock_resend.Emails.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_failure(self, email_message, mock_settings):
        """Resend provider handles send failure."""
        from resend.exceptions import ResendError

        with patch("services.email.resend_provider.resend") as mock_resend:
            mock_resend.Emails.send.side_effect = ResendError(
                401, "validation_error", "Invalid API key", "Check your API key"
            )

            provider = ResendProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is False

    @pytest.mark.asyncio
    async def test_retry_on_rate_limit(self, email_message, mock_settings):
        """Resend provider retries on rate limit."""
        from resend.exceptions import ResendError

        with patch("services.email.resend_provider.resend") as mock_resend:
            with patch(
                "services.email.resend_provider.asyncio.sleep", new_callable=AsyncMock
            ):
                # First call fails with rate limit, second succeeds
                mock_resend.Emails.send.side_effect = [
                    ResendError(
                        429, "rate_limit", "rate_limit_exceeded", "Wait and retry"
                    ),
                    {"id": "test-id"},
                ]

                provider = ResendProvider(mock_settings)
                result = await provider.send(email_message)

                assert result is True
                assert mock_resend.Emails.send.call_count == 2


class TestSMTPProvider:
    """Tests for SMTPProvider."""

    @pytest.mark.asyncio
    async def test_send_success(self, email_message, mock_settings):
        """SMTP provider sends email successfully."""
        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            provider = SMTPProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is True
            mock_send.assert_called_once()

    @pytest.mark.asyncio
    async def test_auth_failure_no_retry(self, email_message, mock_settings):
        """SMTP provider does not retry auth failures."""
        from aiosmtplib.errors import SMTPAuthenticationError

        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = SMTPAuthenticationError(535, "Auth failed")

            provider = SMTPProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is False
            assert mock_send.call_count == 1  # No retry


class TestResendProviderErrors:
    """Tests for Resend provider error handling."""

    @pytest.mark.asyncio
    async def test_domain_not_verified_no_retry(self, email_message, mock_settings):
        """Resend provider does not retry domain verification errors."""
        from resend.exceptions import ResendError

        with patch("services.email.resend_provider.resend") as mock_resend:
            mock_resend.Emails.send.side_effect = ResendError(
                403, "domain_error", "The domain is not verified", "Verify domain"
            )

            provider = ResendProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is False
            assert mock_resend.Emails.send.call_count == 1  # No retry

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self, email_message, mock_settings):
        """Resend provider gives up after max retries."""
        from resend.exceptions import ResendError

        with patch("services.email.resend_provider.resend") as mock_resend:
            with patch(
                "services.email.resend_provider.asyncio.sleep", new_callable=AsyncMock
            ):
                # All attempts fail with rate limit
                mock_resend.Emails.send.side_effect = ResendError(
                    429, "rate_limit", "rate_limit_exceeded", "Wait"
                )

                provider = ResendProvider(mock_settings)
                result = await provider.send(email_message)

                assert result is False
                assert mock_resend.Emails.send.call_count == 3  # Initial + 2 retries


class TestSMTPProviderErrors:
    """Tests for SMTP provider error handling."""

    @pytest.mark.asyncio
    async def test_sender_refused_no_retry(self, email_message, mock_settings):
        """SMTP provider does not retry sender refused errors."""
        from aiosmtplib.errors import SMTPSenderRefused

        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = SMTPSenderRefused(
                553, "Sender refused", "noreply@test.com"
            )

            provider = SMTPProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is False
            assert mock_send.call_count == 1  # No retry

    @pytest.mark.asyncio
    async def test_recipient_refused_no_retry(self, email_message, mock_settings):
        """SMTP provider does not retry recipient refused errors."""
        from aiosmtplib.errors import SMTPRecipientsRefused

        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = SMTPRecipientsRefused(
                {"test@example.com": (550, "No such user")}
            )

            provider = SMTPProvider(mock_settings)
            result = await provider.send(email_message)

            assert result is False
            assert mock_send.call_count == 1  # No retry

    @pytest.mark.asyncio
    async def test_connection_error_with_retry(self, email_message, mock_settings):
        """SMTP provider retries connection errors."""
        from aiosmtplib.errors import SMTPConnectError

        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            with patch(
                "services.email.smtp_provider.asyncio.sleep", new_callable=AsyncMock
            ):
                # First call fails, second succeeds
                mock_send.side_effect = [
                    SMTPConnectError("Connection failed"),
                    None,  # Success
                ]

                provider = SMTPProvider(mock_settings)
                result = await provider.send(email_message)

                assert result is True
                assert mock_send.call_count == 2

    @pytest.mark.asyncio
    async def test_max_retries_connection_error(self, email_message, mock_settings):
        """SMTP provider gives up after max connection retries."""
        from aiosmtplib.errors import SMTPConnectError

        with patch(
            "services.email.smtp_provider.aiosmtplib.send", new_callable=AsyncMock
        ) as mock_send:
            with patch(
                "services.email.smtp_provider.asyncio.sleep", new_callable=AsyncMock
            ):
                # All attempts fail
                mock_send.side_effect = SMTPConnectError("Connection failed")

                provider = SMTPProvider(mock_settings)
                result = await provider.send(email_message)

                assert result is False
                assert mock_send.call_count == 3  # Initial + 2 retries


class TestEmailFactory:
    """Tests for email provider factory."""

    def test_create_resend_provider(self):
        """Factory creates Resend provider when configured."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "resend"
        settings.resend_api_key = "re_test"

        provider = create_email_provider(settings)

        assert isinstance(provider, ResendProvider)

    def test_create_smtp_provider(self):
        """Factory creates SMTP provider when configured."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "smtp"
        settings.smtp_hostname = "smtp.test.com"
        settings.smtp_username = "user@test.com"

        provider = create_email_provider(settings)

        assert isinstance(provider, SMTPProvider)

    def test_create_console_provider(self):
        """Factory creates Console provider when configured."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "console"

        provider = create_email_provider(settings)

        assert isinstance(provider, ConsoleProvider)

    def test_auto_selects_resend(self):
        """Factory auto-selects Resend when API key available."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "auto"
        settings.resend_api_key = "re_test"
        settings.smtp_hostname = None
        settings.smtp_username = None

        provider = create_email_provider(settings)

        assert isinstance(provider, ResendProvider)

    def test_auto_selects_smtp(self):
        """Factory auto-selects SMTP when configured."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "auto"
        settings.resend_api_key = None
        settings.smtp_hostname = "smtp.test.com"
        settings.smtp_username = "user@test.com"

        provider = create_email_provider(settings)

        assert isinstance(provider, SMTPProvider)

    def test_auto_selects_console_fallback(self):
        """Factory auto-selects Console when nothing configured."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "auto"
        settings.resend_api_key = None
        settings.smtp_hostname = None
        settings.smtp_username = None

        provider = create_email_provider(settings)

        assert isinstance(provider, ConsoleProvider)

    def test_invalid_provider_raises_error(self):
        """Factory raises error for invalid provider name."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "invalid"

        with pytest.raises(ValueError, match="Unknown email provider"):
            create_email_provider(settings)

    def test_resend_without_api_key_raises_error(self):
        """Factory raises error when Resend selected without API key."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "resend"
        settings.resend_api_key = None

        with pytest.raises(ValueError, match="RESEND_API_KEY required"):
            create_email_provider(settings)

    def test_smtp_without_hostname_raises_error(self):
        """Factory raises error when SMTP selected without hostname."""
        from services.email.factory import create_email_provider

        settings = MagicMock()
        settings.email_provider = "smtp"
        settings.smtp_hostname = None
        settings.smtp_username = "user@test.com"

        with pytest.raises(
            ValueError, match="SMTP_HOSTNAME and SMTP_USERNAME required"
        ):
            create_email_provider(settings)


class TestEmailServiceIntegration:
    """Tests for email service package integration."""

    @pytest.mark.asyncio
    async def test_send_magic_link_without_queue(self):
        """Magic link email sends directly when queue not started."""
        from services import email

        # Reset queue to None
        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_provider.send = AsyncMock(return_value=True)
            mock_create.return_value = mock_provider

            result = await email.send_magic_link_email(
                "test@example.com", "https://link.com"
            )

            assert result is True
            mock_provider.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_magic_link_creates_correct_message(self):
        """Magic link email creates message with correct content."""
        from services import email

        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_provider.send = AsyncMock(return_value=True)
            mock_create.return_value = mock_provider

            await email.send_magic_link_email(
                "test@example.com", "https://test.com/verify?token=abc"
            )

            # Check the message was created correctly
            call_args = mock_provider.send.call_args
            message = call_args[0][0]

            assert message.to == "test@example.com"
            assert message.subject == "Your login link"
            assert "https://test.com/verify?token=abc" in message.html_body
            assert "https://test.com/verify?token=abc" in message.text_body

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_start_email_queue_initializes_queue(self):
        """start_email_queue creates and starts the queue."""
        from services import email

        # Reset module state
        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_create.return_value = mock_provider

            await email.start_email_queue()

            # Verify queue was created and started
            assert email._email_queue is not None
            assert email._email_queue.provider == mock_provider

            # Clean up
            await email.stop_email_queue()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_start_email_queue_twice_does_nothing(self):
        """start_email_queue is idempotent."""
        from services import email

        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_create.return_value = mock_provider

            await email.start_email_queue()
            first_queue = email._email_queue

            await email.start_email_queue()
            second_queue = email._email_queue

            # Should be the same instance
            assert first_queue is second_queue

            # Clean up
            await email.stop_email_queue()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_stop_email_queue_clears_queue(self):
        """stop_email_queue stops and clears the queue."""
        from services import email

        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_create.return_value = mock_provider

            await email.start_email_queue()
            assert email._email_queue is not None

            await email.stop_email_queue()
            assert email._email_queue is None

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_send_magic_link_with_queue_enqueues(self):
        """send_magic_link_email enqueues when queue is started."""
        from services import email

        email._email_queue = None

        with patch("services.email.create_email_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.name = "mock"
            mock_provider.send = AsyncMock(return_value=True)
            mock_create.return_value = mock_provider

            await email.start_email_queue()

            try:
                result = await email.send_magic_link_email(
                    "test@example.com", "https://link.com"
                )

                # Should return True immediately (queued)
                assert result is True
                # Should have one item in queue
                assert email._email_queue.pending_count == 1
            finally:
                await email.stop_email_queue()


class TestEmailQueue:
    """Tests for EmailQueue."""

    @pytest.mark.asyncio
    async def test_enqueue_adds_to_queue(self, email_message):
        """Enqueue adds email to internal queue."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = EmailQueue(mock_provider)

        await queue.enqueue(email_message)

        assert queue.pending_count == 1

    @pytest.mark.asyncio
    async def test_pending_count(self, email_message):
        """Queue tracks pending count."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = EmailQueue(mock_provider)

        queue._queue.put_nowait(QueuedEmail(message=email_message))
        queue._queue.put_nowait(QueuedEmail(message=email_message))

        assert queue.pending_count == 2

    @pytest.mark.asyncio
    async def test_queue_initialization(self):
        """Queue can be initialized with a provider."""
        mock_provider = MagicMock()
        mock_provider.name = "test-provider"

        queue = EmailQueue(mock_provider)

        assert queue.provider == mock_provider
        assert queue.pending_count == 0
        assert queue._running is False

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_start_twice_does_nothing(self):
        """Starting queue twice does not create multiple workers."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = EmailQueue(mock_provider)

        await queue.start()
        first_task = queue._worker_task

        await queue.start()  # Should return early
        second_task = queue._worker_task

        assert first_task is second_task
        assert queue._running is True

        # Clean up
        await queue.stop()

    @pytest.mark.asyncio
    async def test_stop_with_timeout(self, email_message):
        """Stop handles timeout when queue doesn't drain."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = EmailQueue(mock_provider)
        await queue.start()

        # Add item but don't process
        await queue.enqueue(email_message)

        # Mock wait_for to timeout immediately
        with patch("services.email.queue.asyncio.wait_for", side_effect=TimeoutError):
            await queue.stop()

        assert queue._running is False
        assert queue._worker_task is None

    @pytest.mark.asyncio
    async def test_stop_without_worker(self):
        """Stop works when worker was never started."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"

        queue = EmailQueue(mock_provider)

        # Stop without starting
        await queue.stop()

        assert queue._running is False
        assert queue._worker_task is None

    @pytest.mark.asyncio
    async def test_queue_max_retries_configuration(self, email_message):
        """QueuedEmail respects max_retries configuration."""
        queued = QueuedEmail(message=email_message, max_retries=5)

        assert queued.retries == 0
        assert queued.max_retries == 5

        # Simulate retries
        queued.retries = 3
        assert queued.retries < queued.max_retries

        queued.retries = 5
        assert queued.retries >= queued.max_retries

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_processes_email_successfully(self, email_message):
        """Worker processes email and marks task as done."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        mock_provider.send = AsyncMock(return_value=True)

        queue = EmailQueue(mock_provider)
        await queue.start()

        try:
            await queue.enqueue(email_message)

            # Wait for worker to process (with timeout)
            await asyncio.wait_for(queue._queue.join(), timeout=2.0)

            # Verify email was sent
            mock_provider.send.assert_called_once()
            assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_retries_on_failure(self, email_message):
        """Worker retries failed emails up to max_retries."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        # Fail once, then succeed
        mock_provider.send = AsyncMock(side_effect=[False, True])

        queue = EmailQueue(mock_provider)
        await queue.start()

        try:
            with patch("services.email.queue.asyncio.sleep", new_callable=AsyncMock):
                await queue.enqueue(email_message)

                # Wait for both attempts
                await asyncio.wait_for(queue._queue.join(), timeout=2.0)

                # Should have tried twice
                assert mock_provider.send.call_count == 2
                assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_gives_up_after_max_retries(self, email_message):
        """Worker gives up after max_retries exceeded."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        # Always fail
        mock_provider.send = AsyncMock(return_value=False)

        queue = EmailQueue(mock_provider)
        await queue.start()

        try:
            with patch("services.email.queue.asyncio.sleep", new_callable=AsyncMock):
                await queue.enqueue(email_message)

                # Wait for all attempts (initial + 3 retries = 4 total)
                await asyncio.wait_for(queue._queue.join(), timeout=2.0)

                # Should have tried 4 times (initial + 3 retries)
                assert mock_provider.send.call_count == 4
                assert queue.pending_count == 0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_worker_handles_provider_exception(self, email_message):
        """Worker handles provider exceptions without crashing."""
        mock_provider = MagicMock()
        mock_provider.name = "mock"
        # Raise exception instead of returning False
        mock_provider.send = AsyncMock(side_effect=Exception("Provider error"))

        queue = EmailQueue(mock_provider)
        await queue.start()

        try:
            await queue.enqueue(email_message)

            # Wait for processing - should complete despite exception
            await asyncio.wait_for(queue._queue.join(), timeout=2.0)

            # Verify task_done() was called (queue is empty)
            assert queue.pending_count == 0
            # Worker should still be running
            assert queue._running is True
        finally:
            await queue.stop()
