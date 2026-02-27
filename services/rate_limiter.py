"""
services/rate_limiter.py — Per-user rate limiting (in-memory).
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Dict

from config import Config
from utils.logger import setup_logger

logger = setup_logger(__name__)


@dataclass
class UserRecord:
    downloads_today: int = 0
    window_start: float = field(default_factory=time.time)
    is_banned: bool = False
    first_seen: float = field(default_factory=time.time)
    total_downloads: int = 0


class RateLimiter:
    def __init__(self) -> None:
        self._records: Dict[int, UserRecord] = {}
        self._lock = asyncio.Lock()
        for uid in Config.BANNED_USERS:
            self._records[uid] = UserRecord(is_banned=True)

    def _get_or_create(self, user_id: int) -> UserRecord:
        rec = self._records.setdefault(user_id, UserRecord())
        if time.time() - rec.window_start >= Config.RATE_WINDOW_SECONDS:
            rec.downloads_today = 0
            rec.window_start = time.time()
        return rec

    async def is_banned(self, user_id: int) -> bool:
        async with self._lock:
            rec = self._records.get(user_id)
            return rec.is_banned if rec else False

    async def can_download(self, user_id: int) -> tuple[bool, str]:
        async with self._lock:
            rec = self._get_or_create(user_id)
            if rec.is_banned:
                return False, "banned"
            if rec.downloads_today >= Config.MAX_DOWNLOADS_PER_DAY:
                remaining = Config.RATE_WINDOW_SECONDS - (time.time() - rec.window_start)
                hours = int(remaining // 3600)
                mins = int((remaining % 3600) // 60)
                return False, f"daily_limit:{hours}h {mins}m"
            return True, ""

    async def record_download(self, user_id: int) -> None:
        async with self._lock:
            rec = self._get_or_create(user_id)
            rec.downloads_today += 1
            rec.total_downloads += 1

    async def get_stats(self, user_id: int) -> dict:
        async with self._lock:
            rec = self._get_or_create(user_id)
            remaining = max(0, Config.RATE_WINDOW_SECONDS - (time.time() - rec.window_start))
            return {
                "downloads_today": rec.downloads_today,
                "downloads_left": max(0, Config.MAX_DOWNLOADS_PER_DAY - rec.downloads_today),
                "total_downloads": rec.total_downloads,
                "reset_in_seconds": int(remaining),
                "is_banned": rec.is_banned,
            }

    async def ban_user(self, user_id: int) -> None:
        async with self._lock:
            rec = self._get_or_create(user_id)
            rec.is_banned = True

    async def unban_user(self, user_id: int) -> None:
        async with self._lock:
            rec = self._get_or_create(user_id)
            rec.is_banned = False

    async def total_users(self) -> int:
        async with self._lock:
            return len(self._records)

    async def all_stats(self) -> list[dict]:
        async with self._lock:
            return [{"user_id": uid, **rec.__dict__} for uid, rec in self._records.items()]


rate_limiter = RateLimiter()
