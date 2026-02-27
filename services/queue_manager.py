"""
services/queue_manager.py — Async download queue (concurrency limiter).
"""

import asyncio
from config import Config
from utils.logger import setup_logger

logger = setup_logger(__name__)


class DownloadQueue:
    def __init__(self, max_concurrent: int = Config.MAX_CONCURRENT_DOWNLOADS) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._waiting = 0
        self._active = 0
        self._total_served = 0

    @property
    def waiting(self) -> int:
        return self._waiting

    @property
    def active(self) -> int:
        return self._active

    async def run(self, coro):
        if self._waiting >= Config.MAX_QUEUE_SIZE:
            raise asyncio.QueueFull("Queue is full. Try again later.")

        self._waiting += 1
        async with self._semaphore:
            self._waiting -= 1
            self._active += 1
            try:
                result = await coro
                self._total_served += 1
                return result
            finally:
                self._active -= 1

    def status(self) -> dict:
        return {
            "active": self._active,
            "waiting": self._waiting,
            "total_served": self._total_served,
        }


download_queue = DownloadQueue()
