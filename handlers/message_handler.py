"""
handlers/message_handler.py — Processes Instagram URLs from users.

Flow:
  1. Force-join check
  2. URL extraction & validation
  3. Rate limit check
  4. Quick metadata probe
  5. Store URL with short key, show format buttons
"""

import asyncio
import uuid

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import Config
from services.channel_guard import check_membership, send_join_prompt
from services.downloader import fetch_metadata
from services.rate_limiter import rate_limiter
from utils.logger import setup_logger
from utils.validators import extract_url, is_instagram_url

logger = setup_logger(__name__)

MSG_NOT_INSTAGRAM = (
    "🔗 Please send a valid *Instagram* link\\.\n\n"
    "_Supported:_\n"
    "• `instagram\\.com/reel/…`\n"
    "• `instagram\\.com/p/…`\n"
    "• `instagram\\.com/tv/…`\n\n"
    "Use /help for instructions\\."
)
MSG_BANNED = "🚫 You have been banned from using this bot."
MSG_RATE_LIMIT = (
    "⏳ You've reached your *daily limit* of {limit} downloads\\.\n"
    "⏰ Resets in *{reset}*\\."
)
MSG_FETCHING = "🔍 Fetching post info…"
MSG_META_ERROR = (
    "❌ *Couldn't retrieve post info*\n\n"
    "Possible reasons:\n"
    "• Account is private\n"
    "• Post was deleted\n"
    "• Invalid or expired link\n\n"
    "Only *public* Instagram content is supported\\."
)


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    message = update.message
    text = (message.text or "").strip()

    # 1. Force-join check
    if not await check_membership(user.id, context.bot):
        await send_join_prompt(update, context)
        return

    # 2. Extract URL
    url = extract_url(text)
    if not url:
        if is_instagram_url(text):
            url = text
        else:
            await message.reply_text(MSG_NOT_INSTAGRAM, parse_mode="MarkdownV2")
            return

    logger.info(f"User {user.id} (@{user.username}) → {url}")

    # 3. Ban check
    if await rate_limiter.is_banned(user.id):
        await message.reply_text(MSG_BANNED)
        return

    # 4. Rate limit check
    allowed, reason = await rate_limiter.can_download(user.id)
    if not allowed:
        if reason.startswith("daily_limit:"):
            reset_str = reason.split(":", 1)[1]
            await message.reply_text(
                MSG_RATE_LIMIT.format(
                    limit=Config.MAX_DOWNLOADS_PER_DAY,
                    reset=reset_str,
                ),
                parse_mode="MarkdownV2",
            )
        return

    # 5. Fetch metadata
    status_msg = await message.reply_text(MSG_FETCHING)
    try:
        meta = await asyncio.wait_for(fetch_metadata(url), timeout=25)
    except Exception as exc:
        logger.warning(f"Metadata probe failed: {exc}")
        await status_msg.edit_text(MSG_META_ERROR, parse_mode="MarkdownV2")
        return

    # 6. Store URL with short key (Telegram limits callback_data to 64 bytes)
    url_key = str(uuid.uuid4())[:8]
    if "url_store" not in context.bot_data:
        context.bot_data["url_store"] = {}
    context.bot_data["url_store"][url_key] = url

    # 7. Build format buttons
    is_carousel = meta.media_type == "carousel"

    keyboard_rows = [
        [
            InlineKeyboardButton("🎬 Video / Reel", callback_data=f"ig:video:{url_key}"),
            InlineKeyboardButton("🎵 Audio (MP3)", callback_data=f"ig:audio:{url_key}"),
        ],
    ]
    if is_carousel:
        keyboard_rows.append([
            InlineKeyboardButton("🖼 All Photos", callback_data=f"ig:carousel:{url_key}"),
        ])

    reply_markup = InlineKeyboardMarkup(keyboard_rows)

    # 8. Show info card
    type_emoji = {"video": "🎬", "photo": "🖼", "carousel": "🎠", "story": "📱"}.get(
        meta.media_type, "📎"
    )
    duration_str = _fmt_duration(meta.duration)

    caption = (
        f"{type_emoji} *{_esc(meta.title[:80])}*\n"
        f"👤 `@{_esc(meta.author)}`\n"
    )
    if meta.duration:
        caption += f"⏱ Duration: `{duration_str}`\n"
    if meta.description:
        caption += f"\n_{_esc(meta.description[:150])}_\n"
    caption += "\n👇 Choose a format:"

    await status_msg.edit_text(caption, parse_mode="Markdown", reply_markup=reply_markup)


async def handle_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "👋 Send me an Instagram link and I'll download it\\!\n"
            "Use /help for instructions\\.",
            parse_mode="MarkdownV2",
        )


def _fmt_duration(seconds: int) -> str:
    if seconds <= 0:
        return ""
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"


def _esc(text: str) -> str:
    for ch in r"_*[]()~`>#+-=|{}.!":
        text = text.replace(ch, f"\\{ch}")
    return text
