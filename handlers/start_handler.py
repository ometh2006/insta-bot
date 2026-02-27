"""
handlers/start_handler.py — /start command with welcome message and menu buttons.
Also handles the /help and /stats button callbacks.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import Config
from services.channel_guard import check_membership, send_join_prompt
from services.rate_limiter import rate_limiter
from utils.logger import setup_logger

logger = setup_logger(__name__)

WELCOME_TEXT = """
🎉 *Welcome to Instagram Downloader Bot!*

Hi {name}! I can download any public Instagram content straight to your Telegram\\.

━━━━━━━━━━━━━━━━━━
📥 *What I can download:*
• 🎬 Reels & Videos
• 🖼 Photos & Carousels
• 📺 IGTV Videos
• 🎵 Audio \\(MP3\\)

━━━━━━━━━━━━━━━━━━
🚀 *How to use:*
Just paste any Instagram link and choose your format\\!

━━━━━━━━━━━━━━━━━━
📊 *Your daily limit:* `{limit} downloads/day`
━━━━━━━━━━━━━━━━━━

👇 Use the menu below or just send a link\\!
"""

HELP_TEXT = """
📖 *How to use Instagram Downloader Bot*

━━━━━━━━━━━━━━━━━━
*Step 1* — Copy an Instagram link
*Step 2* — Paste it in this chat
*Step 3* — Choose your format \\(Video / Audio / Photos\\)
*Step 4* — Done\\! Your file is sent 🎉

━━━━━━━━━━━━━━━━━━
✅ *Supported link types:*
• `instagram\\.com/reel/…` — Reels
• `instagram\\.com/p/…` — Posts / Carousels
• `instagram\\.com/tv/…` — IGTV
• `instagram\\.com/stories/…` — Stories

━━━━━━━━━━━━━━━━━━
⚠️ *Limitations:*
• Only *public* accounts are supported
• Max file size: 50 MB \\(Telegram limit\\)
• {limit} downloads per day per user

━━━━━━━━━━━━━━━━━━
❓ Having issues? Contact the admin\\.
"""


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Main menu shown on /start."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 My Stats", callback_data="menu:stats"),
            InlineKeyboardButton("❓ Help", callback_data="menu:help"),
        ],
        [
            InlineKeyboardButton("📢 Our Channel", url=Config.FORCE_JOIN_CHANNEL_LINK),
        ],
    ])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user

    # Force-join check
    if not await check_membership(user.id, context.bot):
        await send_join_prompt(update, context)
        return

    text = WELCOME_TEXT.format(
        name=_esc(user.first_name),
        limit=Config.MAX_DOWNLOADS_PER_DAY,
    )

    await update.message.reply_text(
        text,
        parse_mode="MarkdownV2",
        reply_markup=main_menu_keyboard(),
    )
    logger.info(f"User {user.id} (@{user.username}) started the bot.")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user

    if not await check_membership(user.id, context.bot):
        await send_join_prompt(update, context)
        return

    await update.message.reply_text(
        HELP_TEXT.format(limit=Config.MAX_DOWNLOADS_PER_DAY),
        parse_mode="MarkdownV2",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🏠 Main Menu", callback_data="menu:start")]
        ]),
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user

    if not await check_membership(user.id, context.bot):
        await send_join_prompt(update, context)
        return

    await _send_stats(update.message.reply_text, user.id)


async def handle_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button taps from the main menu."""
    query = update.callback_query
    user = query.from_user
    await query.answer()

    data = query.data

    # ── Check-membership button ───────────────────────────────────
    if data == "check_membership":
        if await check_membership(user.id, context.bot):
            # They joined — show welcome
            text = WELCOME_TEXT.format(
                name=_esc(user.first_name),
                limit=Config.MAX_DOWNLOADS_PER_DAY,
            )
            await query.edit_message_text(
                text,
                parse_mode="MarkdownV2",
                reply_markup=main_menu_keyboard(),
            )
        else:
            await query.answer("❌ You haven't joined yet! Please join first.", show_alert=True)
        return

    # ── Main menu buttons ─────────────────────────────────────────
    if not await check_membership(user.id, context.bot):
        await send_join_prompt(update, context)
        return

    if data == "menu:stats":
        await _send_stats(query.edit_message_text, user.id, back_button=True)

    elif data == "menu:help":
        await query.edit_message_text(
            HELP_TEXT.format(limit=Config.MAX_DOWNLOADS_PER_DAY),
            parse_mode="MarkdownV2",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🏠 Main Menu", callback_data="menu:start")]
            ]),
        )

    elif data == "menu:start":
        text = WELCOME_TEXT.format(
            name=_esc(user.first_name),
            limit=Config.MAX_DOWNLOADS_PER_DAY,
        )
        await query.edit_message_text(
            text,
            parse_mode="MarkdownV2",
            reply_markup=main_menu_keyboard(),
        )


async def _send_stats(send_fn, user_id: int, back_button: bool = False) -> None:
    """Shared stats renderer used by /stats command and inline button."""
    stats = await rate_limiter.get_stats(user_id)
    reset_h = stats["reset_in_seconds"] // 3600
    reset_m = (stats["reset_in_seconds"] % 3600) // 60

    # Progress bar (10 segments)
    used = stats["downloads_today"]
    total = Config.MAX_DOWNLOADS_PER_DAY
    filled = int((used / total) * 10) if total else 0
    bar = "█" * filled + "░" * (10 - filled)

    text = (
        f"📊 *Your Download Stats*\n\n"
        f"📥 Today: `{used} / {total}`\n"
        f"`[{bar}]`\n\n"
        f"✅ Remaining: `{stats['downloads_left']}`\n"
        f"🏆 All-time: `{stats['total_downloads']}`\n"
        f"⏰ Resets in: `{reset_h}h {reset_m}m`"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🏠 Main Menu", callback_data="menu:start")]
    ]) if back_button else None

    await send_fn(text, parse_mode="Markdown", reply_markup=keyboard)


def _esc(text: str) -> str:
    """Escape MarkdownV2 special characters."""
    for ch in r"\_*[]()~`>#+-=|{}.!":
        text = text.replace(ch, f"\\{ch}")
    return text
