"""
handlers/callback_handler.py — Routes all CallbackQuery events.

Routes:
  • "ig:*"          → download actions (video, audio, carousel)
  • "menu:*"        → main menu navigation (delegated to start_handler)
  • "check_membership" → channel join verification (delegated to start_handler)
"""

import asyncio

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from config import Config
from services.downloader import download_video, download_audio, download_carousel, DownloadResult
from services.queue_manager import download_queue
from services.rate_limiter import rate_limiter
from utils.file_utils import temp_directory, human_size
from utils.logger import setup_logger

logger = setup_logger(__name__)

ERROR_MESSAGES = {
    "private":        "🔒 This content is *private*. Only public Instagram accounts are supported.",
    "removed":        "🗑 This post has been *deleted* or is no longer available.",
    "geo_blocked":    "🌍 This content is *geo-restricted* in the bot's region.",
    "rate_limited":   "🚦 Instagram is *rate-limiting* requests. Try again in a few minutes.",
    "network_error":  "🌐 A *network error* occurred. Please try again.",
    "timeout":        "⏱ Download *timed out*. The file may be too large.",
    "file_not_found": "❓ File not found after download. Please try again.",
    "download_failed":"❌ Download failed. Please check the link and try again.",
}


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Master callback router."""
    query = update.callback_query
    data = query.data or ""

    # ── Delegate menu / membership callbacks ─────────────────────
    if data.startswith("menu:") or data == "check_membership":
        from handlers.start_handler import handle_menu_callback
        await handle_menu_callback(update, context)
        return

    # ── Download callbacks ────────────────────────────────────────
    if not data.startswith("ig:"):
        await query.answer()
        return

    await query.answer()

    parts = data.split(":", 2)
    if len(parts) != 3:
        return

    _, dl_type, url_key = parts
    user = query.from_user

    # Resolve URL from store
    url_store = context.bot_data.get("url_store", {})
    url = url_store.get(url_key)
    if not url:
        await query.edit_message_text("❌ Session expired. Please send the Instagram link again.")
        return

    # Re-check ban + rate limit
    if await rate_limiter.is_banned(user.id):
        await query.edit_message_text("🚫 You have been banned.")
        return

    allowed, reason = await rate_limiter.can_download(user.id)
    if not allowed:
        await query.edit_message_text("⏳ Daily download limit reached. Try again tomorrow.")
        return

    await query.edit_message_text("⬇️ Downloading… please wait.")

    try:
        await download_queue.run(
            _execute_download(query, user.id, url, dl_type)
        )
    except asyncio.QueueFull:
        await query.edit_message_text(
            "😔 Bot is very busy right now. Please try again in a moment."
        )


async def _execute_download(query, user_id: int, url: str, dl_type: str) -> None:
    is_audio    = dl_type == "audio"
    is_carousel = dl_type == "carousel"

    async with temp_directory() as tmpdir:
        # ── Perform download ──────────────────────────────────────
        if is_audio:
            result: DownloadResult = await download_audio(url, tmpdir)
        elif is_carousel:
            result = await download_carousel(url, tmpdir)
        else:
            result = await download_video(url, tmpdir)

        # ── Handle errors ─────────────────────────────────────────
        if not result.success:
            err_code = result.error.split(":")[0]
            err_msg = ERROR_MESSAGES.get(err_code, ERROR_MESSAGES["download_failed"])
            if result.error.startswith("too_large:"):
                size_str = result.error.split(":", 1)[1]
                err_msg = (
                    f"📦 File is *too large* ({size_str}).\n"
                    f"Telegram bots are limited to {Config.MAX_FILE_SIZE_MB} MB."
                )
            await query.edit_message_text(err_msg, parse_mode="Markdown")
            return

        # ── Build caption ─────────────────────────────────────────
        await query.edit_message_text("📤 Sending to you…")
        meta = result.metadata
        caption = ""
        if meta:
            emoji = "🎵" if is_audio else "🎬"
            caption = f"{emoji} *{meta.title[:80]}*\n👤 @{meta.author}"
            if meta.description:
                caption += f"\n\n_{meta.description[:200]}_"

        chat_id = query.message.chat_id
        bot = query.get_bot()

        try:
            if result.is_carousel and result.photo_paths:
                # Send photo album
                from telegram import InputMediaPhoto
                media = [
                    InputMediaPhoto(
                        media=open(str(p), "rb"),
                        caption=(caption if i == 0 else ""),
                        parse_mode="Markdown",
                    )
                    for i, p in enumerate(result.photo_paths[:10])
                ]
                await bot.send_media_group(chat_id=chat_id, media=media)

            elif is_audio and result.file_path:
                with open(result.file_path, "rb") as f:
                    await bot.send_audio(
                        chat_id=chat_id,
                        audio=f,
                        caption=caption,
                        parse_mode="Markdown",
                        title=meta.title if meta else "Instagram Audio",
                        performer=meta.author if meta else "Instagram",
                    )

            elif result.file_path:
                with open(result.file_path, "rb") as f:
                    size_str = human_size(result.file_size_bytes)
                    await bot.send_video(
                        chat_id=chat_id,
                        video=f,
                        caption=caption + f"\n\n📦 `{size_str}`",
                        parse_mode="Markdown",
                        supports_streaming=True,
                    )

        except TelegramError as exc:
            logger.error(f"Send failed for user {user_id}: {exc}")
            await query.edit_message_text(f"❌ Couldn't send file: {exc}")
            return

        # ── Record + cleanup ──────────────────────────────────────
        await rate_limiter.record_download(user_id)

        try:
            await query.delete_message()
        except TelegramError:
            pass

        logger.info(f"✅ Sent {dl_type} to {user_id} ({human_size(result.file_size_bytes)})")
