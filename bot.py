"""
╔══════════════════════════════════════════════════════════════════╗
║       Instagram Downloader Bot — Production-Ready               ║
║       Force-join channel | Welcome UI | Stats | Admin           ║
╚══════════════════════════════════════════════════════════════════╝
"""

import logging

from telegram import BotCommand
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from config import Config
from handlers.admin_handler import cmd_ban, cmd_unban, cmd_broadcast, cmd_adminstat
from handlers.callback_handler import handle_callback
from handlers.message_handler import handle_url, handle_unknown
from handlers.start_handler import cmd_start, cmd_help, cmd_stats
from keep_alive import keep_alive
from utils.logger import setup_logger

logger = setup_logger(__name__)


async def post_init(application: Application) -> None:
    commands = [
        BotCommand("start", "Welcome & main menu"),
        BotCommand("help",  "How to use the bot"),
        BotCommand("stats", "Your download stats"),
    ]
    await application.bot.set_my_commands(commands)
    logger.info("Bot commands registered.")


def build_app() -> Application:
    app = (
        Application.builder()
        .token(Config.BOT_TOKEN)
        .concurrent_updates(True)
        .post_init(post_init)
        .build()
    )

    # ── User commands ─────────────────────────────────────────────
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help",  cmd_help))
    app.add_handler(CommandHandler("stats", cmd_stats))

    # ── Admin commands ────────────────────────────────────────────
    app.add_handler(CommandHandler("ban",       cmd_ban))
    app.add_handler(CommandHandler("unban",     cmd_unban))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
    app.add_handler(CommandHandler("adminstat", cmd_adminstat))

    # ── URL messages ──────────────────────────────────────────────
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))

    # ── All inline button callbacks ───────────────────────────────
    app.add_handler(CallbackQueryHandler(handle_callback))

    # ── Fallback ──────────────────────────────────────────────────
    app.add_handler(MessageHandler(filters.ALL, handle_unknown))

    return app


def main() -> None:
    logger.info("Starting Instagram Downloader Bot…")

    # HTTP health server — required for Koyeb health checks
    keep_alive(port=8000)

    Config.validate()
    app = build_app()

    if Config.WEBHOOK_URL:
        logger.info(f"Webhook mode → {Config.WEBHOOK_URL}")
        app.run_webhook(
            listen="0.0.0.0",
            port=Config.PORT,
            webhook_url=Config.WEBHOOK_URL,
            secret_token=Config.WEBHOOK_SECRET,
        )
    else:
        logger.info("Polling mode started.")
        app.run_polling(
            poll_interval=1,
            timeout=30,
            drop_pending_updates=True,
            allowed_updates=["message", "callback_query"],
        )


if __name__ == "__main__":
    main()
