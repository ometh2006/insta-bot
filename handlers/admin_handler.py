"""
handlers/admin_handler.py — Admin-only commands.
/ban, /unban, /broadcast, /adminstat
"""

from telegram import Update
from telegram.ext import ContextTypes

from config import Config
from services.queue_manager import download_queue
from services.rate_limiter import rate_limiter
from utils.logger import setup_logger

logger = setup_logger(__name__)


def _is_admin(user_id: int) -> bool:
    return user_id in Config.ADMIN_IDS


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /ban <user_id>")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return
    await rate_limiter.ban_user(uid)
    await update.message.reply_text(f"✅ User `{uid}` banned.", parse_mode="Markdown")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /unban <user_id>")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return
    await rate_limiter.unban_user(uid)
    await update.message.reply_text(f"✅ User `{uid}` unbanned.", parse_mode="Markdown")


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    text = " ".join(context.args)
    all_stats = await rate_limiter.all_stats()
    user_ids = [r["user_id"] for r in all_stats if not r.get("is_banned")]
    sent = failed = 0
    for uid in user_ids:
        try:
            await context.bot.send_message(chat_id=uid, text=f"📢 {text}")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"📣 Sent: {sent} | Failed: {failed}")


async def cmd_adminstat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    total = await rate_limiter.total_users()
    q = download_queue.status()
    await update.message.reply_text(
        f"📊 *Bot Stats*\n\n"
        f"👥 Total users: `{total}`\n"
        f"⚡ Active downloads: `{q['active']}`\n"
        f"⏳ Queued: `{q['waiting']}`\n"
        f"✅ Total served: `{q['total_served']}`",
        parse_mode="Markdown",
    )
