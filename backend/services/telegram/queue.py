"""Async Telegram queue with background worker."""

import asyncio
from dataclasses import dataclass

from loguru import logger

from .base import TelegramMessage, TelegramProvider


@dataclass
class QueuedMessage:
    """Message queued for sending."""

    message: TelegramMessage
    retries: int = 0
    max_retries: int = 3


class TelegramQueue:
    """Async Telegram queue with background worker."""

    def __init__(self, provider: TelegramProvider):
        self.provider = provider
        self._queue: asyncio.Queue[QueuedMessage] = asyncio.Queue()
        self._worker_task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        """Start the background worker."""
        if self._running:
            return
        self._running = True
        self._worker_task = asyncio.create_task(self._worker())
        logger.info(f"Telegram queue started with {self.provider.name} provider")

    async def stop(self) -> None:
        """Stop the background worker gracefully."""
        self._running = False
        if self._worker_task:
            try:
                await asyncio.wait_for(self._queue.join(), timeout=30.0)
            except TimeoutError:
                logger.warning(
                    "Telegram queue drain timeout, some messages may be lost"
                )
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None
        logger.info("Telegram queue stopped")

    async def enqueue(self, message: TelegramMessage) -> None:
        """Add a message to the queue."""
        await self._queue.put(QueuedMessage(message=message))
        logger.debug(f"Telegram message queued for chat {message.chat_id}")

    async def _worker(self) -> None:
        """Background worker that processes the queue."""
        while self._running:
            try:
                try:
                    item = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                except TimeoutError:
                    continue

                try:
                    success = await self.provider.send(item.message)

                    if success:
                        logger.debug(
                            f"Telegram message delivered to {item.message.chat_id}"
                        )
                    elif item.retries < item.max_retries:
                        item.retries += 1
                        delay = 2**item.retries
                        logger.warning(
                            f"Telegram send failed, retry {item.retries}/{item.max_retries} in {delay}s"
                        )
                        await asyncio.sleep(delay)
                        await self._queue.put(item)
                    else:
                        logger.error(
                            f"Telegram message to {item.message.chat_id} failed after {item.max_retries} retries"
                        )
                except Exception as e:
                    logger.error(f"Telegram send error: {e}")

                self._queue.task_done()

            except asyncio.CancelledError:
                break

    @property
    def pending_count(self) -> int:
        """Number of messages pending in queue."""
        return self._queue.qsize()
