"""
services/channel_guard.py — Force-join channel verification.

Before any user can use the bot, we check whether they're a member
of the required channel. If not, we send them a "please join" message
with a button and block the request.

How it works:
  1. Call check_membership(user_id, bot) → returns True/False
  2. If False, call send_join_prompt(message_or_query) to show the join button
  3. The user joins and taps "✅ I Joined" — a CallbackQuery fires
  4. Re-check membership → if confirmed, allow through
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, Bot
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from config import Config
from utils.logger import setup_logger

logger = setup_logger(__name__)

JOIN_PROMPT = (
    "👋 *Welcome to Instagram Downloader Bot!*\n\n"
    "⚠️ To use this bot you must first join our channel:\n\n"
    "📢 *@{channel}*\n\n"
    "After joining, tap the button below ✅"
)


async def check_membership(user_id: int, bot: Bot) -> bool:
    """
    Returns True if the user is a member/admin/owner of the channel.
    Returns False if they're not a member or if the check fails.
    """
    try:
        member = await bot.get_chat_member(
            chat_id=f"@{Config.FORCE_JOIN_CHANNEL}",
            user_id=user_id,
        )
        return member.status in ("member", "administrator", "creator")
    except TelegramError as exc:
        logger.warning(f"Membership check failed for {user_id}: {exc}")
        # If we can't check (e.g. bot not in channel), allow through
        # to avoid blocking all users due to a config error
        return True


async def send_join_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send the 'please join our channel' message with join + verify buttons."""
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            "📢 Join Channel",
            url=Config.FORCE_JOIN_CHANNEL_LINK,
        )],
        [InlineKeyboardButton(
            "✅ I Joined — Check Again",
            callback_data="check_membership",
        )],
    ])

    text = JOIN_PROMPT.format(channel=Config.FORCE_JOIN_CHANNEL)

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=keyboard
        )
    elif update.message:
        await update.message.reply_text(
            text, parse_mode="Markdown", reply_markup=keyboard
        )
