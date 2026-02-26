#!/usr/bin/env python3
"""Точка входа: python -m bot"""

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters,
)
from telegram.request import HTTPXRequest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .config import (
    TELEGRAM_BOT_TOKEN, ADMIN_USER_IDS,
    DAILY_SUMMARY_HOUR, WEEKLY_REPORT_DAY, WEEKLY_REPORT_HOUR,
    logger,
)
from .database import setup_database, close_db, cleanup_old_messages
from .handlers import (
    start_command, mychats_cmd, callback_handler,
    summary_cmd, stats_cmd, export_cmd, report_cmd,
    send_auto_summary, message_handler,
)
from . import history

scheduler: AsyncIOScheduler = None


async def _post_init(application):
    await setup_database()


async def _post_shutdown(application):
    global scheduler
    if scheduler:
        scheduler.shutdown(wait=False)
        logger.info("Планировщик остановлен.")
    await history.disconnect()
    await close_db()
    logger.info("БД закрыта.")


def main():
    global scheduler

    request = HTTPXRequest(connect_timeout=20.0, read_timeout=30.0, write_timeout=30.0)
    application = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .request(request)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )

    # Commands
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("mychats", mychats_cmd))
    application.add_handler(CommandHandler("summary", summary_cmd))
    application.add_handler(CommandHandler("stats", stats_cmd))
    application.add_handler(CommandHandler("export", export_cmd))
    application.add_handler(CommandHandler("report", report_cmd))

    # Inline buttons
    application.add_handler(CallbackQueryHandler(callback_handler))

    # All non-command messages
    application.add_handler(MessageHandler(~filters.COMMAND, message_handler))

    # Scheduler
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    scheduler.add_job(
        send_auto_summary, "cron",
        hour=DAILY_SUMMARY_HOUR, minute=0,
        args=[application.bot, 1],
    )
    scheduler.add_job(
        send_auto_summary, "cron",
        day_of_week=WEEKLY_REPORT_DAY, hour=WEEKLY_REPORT_HOUR, minute=0,
        args=[application.bot, 7],
    )
    scheduler.add_job(
        cleanup_old_messages, "cron",
        day_of_week=0, hour=4, minute=0,
    )
    scheduler.start()

    logger.info("Бот запущен. Админов: %d", len(ADMIN_USER_IDS))
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
