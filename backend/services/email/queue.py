"""Async email queue with background worker."""

import asyncio
from dataclasses import dataclass

from loguru import logger

from .base import EmailMessage, EmailProvider


@dataclass
class QueuedEmail:
    """Email queued for sending."""

    message: EmailMessage
    retries: int = 0
    max_retries: int = 3


class EmailQueue:
    """Async email queue with background worker."""

    def __init__(self, provider: EmailProvider):
        self.provider = provider
        self._queue: asyncio.Queue[QueuedEmail] = asyncio.Queue()
        self._worker_task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        """Start the background worker."""
        if self._running:
            return
        self._running = True
        self._worker_task = asyncio.create_task(self._worker())
        logger.info(f"Email queue started with {self.provider.name} provider")

    async def stop(self) -> None:
        """Stop the background worker gracefully."""
        self._running = False
        if self._worker_task:
            # Wait for queue to drain (with timeout)
            try:
                await asyncio.wait_for(self._queue.join(), timeout=30.0)
            except TimeoutError:
                logger.warning("Email queue drain timeout, some emails may be lost")
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None
        logger.info("Email queue stopped")

    async def enqueue(self, message: EmailMessage) -> None:
        """Add an email to the queue."""
        await self._queue.put(QueuedEmail(message=message))
        logger.info(f"Email queued for {message.to}")

    async def _worker(self) -> None:
        """Background worker that processes the queue."""
        while self._running:
            item = None
            try:
                # Wait for an item with timeout to allow graceful shutdown
                try:
                    item = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                except TimeoutError:
                    continue

                try:
                    success = await self.provider.send(item.message)

                    if success:
                        logger.info(f"Email delivered to {item.message.to} via queue")
                    elif not success and item.retries < item.max_retries:
                        item.retries += 1
                        delay = 2**item.retries
                        logger.warning(
                            f"Email send failed, requeueing (retry {item.retries}/{item.max_retries}) in {delay}s"
                        )
                        await asyncio.sleep(delay)
                        await self._queue.put(item)
                    elif not success:
                        logger.error(
                            f"Email to {item.message.to} failed after {item.max_retries} retries"
                        )
                except Exception as e:
                    # Provider raised exception - log but don't crash worker
                    logger.error(f"Email send error for {item.message.to}: {e}")

                # Always mark task as done, even if send raised exception
                self._queue.task_done()

            except asyncio.CancelledError:
                break

    @property
    def pending_count(self) -> int:
        """Number of emails pending in queue."""
        return self._queue.qsize()
