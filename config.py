"""
config.py — Central configuration loader.
All settings loaded from environment variables.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── Core ──────────────────────────────────────────────────────
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    ADMIN_IDS: list[int] = [
        int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()
    ]

    # ── Force Join Channel ────────────────────────────────────────
    # The channel username (without @) or numeric ID users must join
    FORCE_JOIN_CHANNEL: str = os.getenv("FORCE_JOIN_CHANNEL", "sigmadevbots")
    FORCE_JOIN_CHANNEL_LINK: str = os.getenv("FORCE_JOIN_CHANNEL_LINK", "https://t.me/sigmadevbots")

    # ── Webhook ───────────────────────────────────────────────────
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")
    WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "supersecret")
    PORT: int = int(os.getenv("PORT", "8000"))

    # ── Rate limiting ─────────────────────────────────────────────
    MAX_DOWNLOADS_PER_DAY: int = int(os.getenv("MAX_DOWNLOADS_PER_DAY", "10"))
    RATE_WINDOW_SECONDS: int = 86_400

    # ── Queue ─────────────────────────────────────────────────────
    MAX_CONCURRENT_DOWNLOADS: int = int(os.getenv("MAX_CONCURRENT", "4"))
    MAX_QUEUE_SIZE: int = int(os.getenv("MAX_QUEUE_SIZE", "20"))
    DOWNLOAD_TIMEOUT: int = int(os.getenv("DOWNLOAD_TIMEOUT", "120"))

    # ── File limits ───────────────────────────────────────────────
    MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "50"))
    TEMP_DIR: str = os.getenv("TEMP_DIR", "/tmp/instagram_bot")

    # ── Logging ───────────────────────────────────────────────────
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = os.getenv("LOG_FILE", "bot.log")

    # ── Banned users ──────────────────────────────────────────────
    BANNED_USERS: set[int] = {
        int(x) for x in os.getenv("BANNED_USERS", "").split(",") if x.strip()
    }

    @classmethod
    def validate(cls) -> None:
        if not cls.BOT_TOKEN:
            raise EnvironmentError("BOT_TOKEN is not set.")
