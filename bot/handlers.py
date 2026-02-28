import html
import time
import asyncio
import shutil
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict

from telegram import Update, Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ChatType

from .config import (
    SUPER_ADMIN_ID, RATE_LIMIT_SECONDS, TG_MAX_MSG_LEN,
    MAX_EXPORT_DAYS, MAX_EXPORT_MESSAGES, logger,
)
from .database import (
    store_message, get_messages, get_messages_full,
    get_active_chats, get_db, link_admin_chat,
    unlink_admin_chat, get_unlinked_chats, register_chat,
    log_action, is_admin, is_super_admin, add_admin,
    remove_admin, list_admins, get_admin_role,
)
from .ai import (
    SYSTEM_SUMMARY, SYSTEM_FEEDBACK, SYSTEM_REPORT,
    summarize_chat,
)
from .excel_builder import build_data_excel_by_chats
from .word_builder import build_word_report
from . import history

INSTRUCTION_PATH = Path(__file__).parent / "instruction.txt"

# --- Rate Limiting ---
_rate_limit_map: Dict[int, float] = {}
_command_count_map: Dict[int, list] = {}  # user_id -> [timestamps]

MAX_COMMANDS_PER_MINUTE = 5


def _is_rate_limited(user_id: int) -> bool:
    """Простой rate limiter (старый)."""
    now = time.time()
    if now - _rate_limit_map.get(user_id, 0) < RATE_LIMIT_SECONDS:
        return True
    _rate_limit_map[user_id] = now
    stale = [uid for uid, t in _rate_limit_map.items() if now - t > 300]
    for uid in stale:
        del _rate_limit_map[uid]
    return False


def _check_command_rate_limit(user_id: int) -> bool:
    """
    Проверка: не более MAX_COMMANDS_PER_MINUTE команд в минуту.
    Возвращает True если лимит превышен.
    """
    now = time.time()
    minute_ago = now - 60

    # Получаем timestamps команд за последнюю минуту
    if user_id not in _command_count_map:
        _command_count_map[user_id] = []

    # Очищаем старые записи
    _command_count_map[user_id] = [t for t in _command_count_map[user_id] if t > minute_ago]

    # Проверяем лимит
    if len(_command_count_map[user_id]) >= MAX_COMMANDS_PER_MINUTE:
        logger.warning("Rate limit exceeded for user_id=%s: %d commands in last minute",
                      user_id, len(_command_count_map[user_id]))
        return True

    # Добавляем текущую команду
    _command_count_map[user_id].append(now)

    # Очистка старых пользователей
    stale = [uid for uid, timestamps in _command_count_map.items()
            if not timestamps or max(timestamps) < now - 300]
    for uid in stale:
        del _command_count_map[uid]

    return False


# --- Helpers ---

async def _send_long(bot: Bot, chat_id: int, text: str, **kwargs):
    for i in range(0, len(text), TG_MAX_MSG_LEN):
        try:
            await bot.send_message(chat_id, text[i: i + TG_MAX_MSG_LEN], **kwargs)
        except Exception as e:
            logger.error("Ошибка отправки: %s", e)


async def _check_admin(update: Update) -> bool:
    """Проверяет права админа асинхронно."""
    if await is_admin(update.effective_user.id):
        return True
    if update.effective_chat.type == ChatType.PRIVATE:
        await update.message.reply_text("У вас нет прав для выполнения этой команды.")
    return False


async def _send_file_and_cleanup(bot: Bot, chat_id: int, file_path: str, filename: str):
    try:
        with open(file_path, "rb") as f:
            await bot.send_document(chat_id, f, filename=filename)
    finally:
        tmp_dir = os.path.dirname(file_path)
        if tmp_dir.startswith(tempfile.gettempdir()):
            shutil.rmtree(tmp_dir, ignore_errors=True)


def _chat_menu_kb(chat_id: int):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Саммари 24ч", callback_data=f"s1:{chat_id}"),
         InlineKeyboardButton("Саммари неделя", callback_data=f"s7:{chat_id}")],
        [InlineKeyboardButton("Excel 7д", callback_data=f"e7:{chat_id}"),
         InlineKeyboardButton("Excel 30д", callback_data=f"e30:{chat_id}")],
        [InlineKeyboardButton("AI Отчёт", callback_data=f"rp:{chat_id}"),
         InlineKeyboardButton("Статистика", callback_data=f"st:{chat_id}")],
        [InlineKeyboardButton("Импорт 7д", callback_data=f"i7:{chat_id}"),
         InlineKeyboardButton("Импорт 30д", callback_data=f"i30:{chat_id}")],
        [InlineKeyboardButton("Отвязать чат", callback_data=f"ul:{chat_id}"),
         InlineKeyboardButton("<< Назад", callback_data="bk")],
    ])


# ===================== /start =====================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    user_id = update.effective_user.id

    # Логируем попытку доступа
    if not await is_admin(user_id):
        username = update.effective_user.username or "no_username"
        full_name = update.effective_user.full_name or "Unknown"

        await log_action(user_id, "unauthorized_access_attempt", details=f"{username} ({full_name})")
        logger.warning("Неавторизованная попытка доступа: user_id=%s username=%s name=%s",
                      user_id, username, full_name)

        # Уведомляем супер-админа
        try:
            await context.bot.send_message(
                SUPER_ADMIN_ID,
                f"⚠️ ПОПЫТКА ДОСТУПА\n\n"
                f"User ID: {user_id}\n"
                f"Username: @{username}\n"
                f"Имя: {full_name}\n\n"
                f"Используйте /add_admin {user_id} для добавления."
            )
        except Exception as e:
            logger.error("Не удалось отправить уведомление супер-админу: %s", e)

        await update.message.reply_text(
            "У вас нет доступа к этому боту.\n\n"
            "Обратитесь к администратору для получения доступа."
        )
        return

    role = await get_admin_role(user_id)
    is_super = (role == "super_admin")

    welcome = (
        "Привет! Я бот для аналитики групповых чатов.\n\n"
        "Как начать:\n"
        "1. Добавьте меня в нужную группу\n"
        "2. Напишите мне /mychats\n"
        "3. Нажмите «Привязать чат» и выберите группу\n\n"
        "После привязки вы сможете получать саммари, "
        "Excel-экспорт и AI-отчёты по каждому чату.\n\n"
        "Команды:\n"
        "/mychats — управление чатами\n"
        "/summary — саммари по всем чатам за 24ч\n"
        "/export — Excel по всем чатам\n"
        "/report — полный AI-отчёт (Excel + Word)\n"
        "/stats — статистика\n"
        "/list_admins — список администраторов\n"
    )

    if is_super:
        welcome += (
            "\n👑 Команды супер-админа:\n"
            "/add_admin <user_id> [role] — добавить админа\n"
            "/remove_admin <user_id> — удалить админа\n"
        )

    welcome += "\nПодробная инструкция — в файле ниже."
    await update.message.reply_text(welcome)

    if INSTRUCTION_PATH.exists():
        with open(INSTRUCTION_PATH, "rb") as f:
            await update.message.reply_document(f, filename="instruction.txt")


# ===================== /mychats =====================

async def mychats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return
    await _show_my_chats_msg(update.effective_user.id, update.message)


async def _show_my_chats_msg(admin_id: int, message):
    """Отправляет НОВОЕ сообщение со списком чатов."""
    chats = await get_active_chats(admin_id)

    if not chats:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("+ Привязать чат", callback_data="ll")],
        ])
        await message.reply_text("У вас пока нет привязанных чатов.", reply_markup=kb)
        return

    buttons = []
    for chat_id, title in chats:
        label = title[:40] if len(title) > 40 else title
        buttons.append([InlineKeyboardButton(label, callback_data=f"c:{chat_id}")])
    buttons.append([InlineKeyboardButton("+ Привязать чат", callback_data="ll")])

    await message.reply_text("Ваши чаты:", reply_markup=InlineKeyboardMarkup(buttons))


async def _show_my_chats_edit(admin_id: int, query):
    """Редактирует существующее сообщение со списком чатов."""
    chats = await get_active_chats(admin_id)

    if not chats:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("+ Привязать чат", callback_data="ll")],
        ])
        await query.edit_message_text("У вас пока нет привязанных чатов.", reply_markup=kb)
        return

    buttons = []
    for chat_id, title in chats:
        label = title[:40] if len(title) > 40 else title
        buttons.append([InlineKeyboardButton(label, callback_data=f"c:{chat_id}")])
    buttons.append([InlineKeyboardButton("+ Привязать чат", callback_data="ll")])

    await query.edit_message_text("Ваши чаты:", reply_markup=InlineKeyboardMarkup(buttons))


# ===================== CALLBACK HANDLER =====================

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id

    if not await is_admin(user_id):
        await query.answer("Нет доступа.")
        return

    await query.answer()
    data = query.data

    # --- Навигация ---
    if data == "bk":
        await _show_my_chats_edit(user_id, query)
        return

    if data == "ll":
        await _show_link_list(user_id, query)
        return

    # --- Разбор callback_data ---
    if ":" not in data:
        return

    action, raw_id = data.split(":", 1)
    try:
        chat_id = int(raw_id)
    except ValueError:
        return

    # --- Привязка / отвязка ---
    if action == "ln":
        await link_admin_chat(user_id, chat_id)
        await log_action(user_id, "link_chat", chat_id)
        await query.edit_message_text("Чат привязан!")
        await asyncio.sleep(0.5)
        await _show_my_chats_edit(user_id, query)
        return

    if action == "ul":
        await unlink_admin_chat(user_id, chat_id)
        await log_action(user_id, "unlink_chat", chat_id)
        await query.edit_message_text("Чат отвязан.")
        await asyncio.sleep(0.5)
        await _show_my_chats_edit(user_id, query)
        return

    # --- Меню чата ---
    if action == "c":
        await _show_chat_menu(query, chat_id, user_id)
        return

    # --- Действия (долгие операции) ---
    if _is_rate_limited(user_id):
        await query.edit_message_text("Подождите немного перед следующей командой.")
        return

    bot = context.bot
    private_chat_id = query.message.chat_id

    if action in ("s1", "s7"):
        days = 1 if action == "s1" else 7
        await log_action(user_id, f"summary_{days}d", chat_id)
        await _do_summary(bot, private_chat_id, chat_id, days)
    elif action in ("e7", "e30"):
        days = 7 if action == "e7" else 30
        await log_action(user_id, f"export_{days}d", chat_id)
        await _do_export(bot, private_chat_id, chat_id, days)
    elif action == "rp":
        await log_action(user_id, "report", chat_id)
        await _do_report(bot, private_chat_id, chat_id)
    elif action == "st":
        await log_action(user_id, "stats", chat_id)
        await _do_stats(bot, private_chat_id, chat_id)
    elif action in ("i7", "i30"):
        days = 7 if action == "i7" else 30
        await log_action(user_id, f"import_{days}d", chat_id)
        await _do_import(bot, private_chat_id, chat_id, days)


# --- Подменю: список доступных чатов для привязки ---

async def _show_link_list(admin_id: int, query):
    available = await get_unlinked_chats(admin_id)

    if not available:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("<< Назад", callback_data="bk")],
        ])
        await query.edit_message_text(
            "Нет доступных чатов.\n\n"
            "Сначала добавьте бота в группу — он появится в этом списке.",
            reply_markup=kb,
        )
        return

    buttons = []
    for chat_id, title in available:
        label = title[:35] if len(title) > 35 else title
        buttons.append([InlineKeyboardButton(f"+ {label}", callback_data=f"ln:{chat_id}")])
    buttons.append([InlineKeyboardButton("<< Назад", callback_data="bk")])

    await query.edit_message_text(
        "Доступные чаты (нажмите, чтобы привязать):",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


# --- Подменю: действия с чатом ---

async def _show_chat_menu(query, chat_id: int, admin_id: int):
    db = await get_db()
    cur = await db.execute(
        "SELECT COUNT(*), COUNT(DISTINCT user_id) FROM messages WHERE chat_id = ?",
        (chat_id,),
    )
    total, users = await cur.fetchone()

    chats = await get_active_chats(admin_id)
    title = next((t for cid, t in chats if cid == chat_id), "Чат")

    text = f"{title}\n\nСообщений: {total} | Участников: {users}"
    await query.edit_message_text(text, reply_markup=_chat_menu_kb(chat_id))


# ===================== PER-CHAT ACTIONS =====================

async def _do_summary(bot: Bot, private_chat_id: int, chat_id: int, days: int):
    period = "24 часа" if days == 1 else "неделю"
    await bot.send_message(private_chat_id, f"Готовлю саммари за {period}...")

    msgs = await get_messages(chat_id, timedelta(days=days))
    if not msgs:
        await bot.send_message(private_chat_id, f"За {period} сообщений не найдено.")
        return

    db = await get_db()
    cur = await db.execute("SELECT title FROM active_chats WHERE chat_id = ?", (chat_id,))
    row = await cur.fetchone()
    title = row[0] if row else "Чат"

    result = await summarize_chat(msgs, title, SYSTEM_SUMMARY, f"Саммари за {days} дн.")
    await _send_long(bot, private_chat_id, f"--- {title} ({len(msgs)} сообщ.) ---\n\n{result}")


async def _do_export(bot: Bot, private_chat_id: int, chat_id: int, days: int):
    # Проверка размера
    db = await get_db()
    cur = await db.execute(
        "SELECT COUNT(*) FROM messages WHERE chat_id = ? AND timestamp >= ?",
        (chat_id, (datetime.now() - timedelta(days=days)).timestamp())
    )
    msg_count = (await cur.fetchone())[0]

    if msg_count > MAX_EXPORT_MESSAGES:
        await bot.send_message(
            private_chat_id,
            f"Слишком много сообщений ({msg_count:,}).\n"
            f"Максимум: {MAX_EXPORT_MESSAGES:,}. Уменьшите период."
        )
        return

    await bot.send_message(private_chat_id, f"Собираю {msg_count:,} сообщений за {days} дн...")

    msgs = await get_messages_full(chat_id, timedelta(days=days))
    if not msgs:
        await bot.send_message(private_chat_id, "Нет сообщений для экспорта.")
        return

    db = await get_db()
    cur = await db.execute("SELECT title FROM active_chats WHERE chat_id = ?", (chat_id,))
    row = await cur.fetchone()
    title = row[0] if row else "Чат"

    chats_data = [{
        "title": title,
        "messages": msgs,
        "period": f"Последние {days} дн. ({len(msgs)} сообщений)",
    }]

    excel_path = await build_data_excel_by_chats(chats_data, bot)
    await _send_file_and_cleanup(bot, private_chat_id, excel_path, f"export_{days}d.xlsx")


async def _do_report(bot: Bot, private_chat_id: int, chat_id: int):
    await bot.send_message(private_chat_id, "Генерирую AI-отчёт за 7 дней...")

    msgs_full = await get_messages_full(chat_id, timedelta(days=7))
    if not msgs_full:
        await bot.send_message(private_chat_id, "За неделю сообщений нет.")
        return

    db = await get_db()
    cur = await db.execute("SELECT title FROM active_chats WHERE chat_id = ?", (chat_id,))
    row = await cur.fetchone()
    title = row[0] if row else "Чат"

    chats_data_excel = [{
        "title": title,
        "messages": msgs_full,
        "period": f"Последние 7 дней ({len(msgs_full)} сообщений)",
    }]

    msgs_text = [{"username": m["username"], "text": m["text"], "ts": m["ts"]} for m in msgs_full]
    chats_analysis = [{
        "title": title,
        "msgs": msgs_text,
        "msg_count": len(msgs_text),
    }]

    excel_task = asyncio.create_task(build_data_excel_by_chats(chats_data_excel, bot))
    report_text = await summarize_chat(msgs_text, title, SYSTEM_REPORT, "Аналитический отчёт за неделю.")
    chats_analysis[0]["report"] = report_text

    loop = asyncio.get_event_loop()
    word_path = await loop.run_in_executor(None, build_word_report, chats_analysis, "Период: последние 7 дней")
    excel_path = await excel_task

    await _send_file_and_cleanup(bot, private_chat_id, excel_path, "data_weekly.xlsx")

    try:
        with open(word_path, "rb") as f:
            await bot.send_document(private_chat_id, f, filename="ai_report.docx")
    finally:
        tmp_dir = os.path.dirname(word_path)
        if tmp_dir.startswith(tempfile.gettempdir()):
            shutil.rmtree(tmp_dir, ignore_errors=True)


async def _do_stats(bot: Bot, private_chat_id: int, chat_id: int):
    db = await get_db()
    cur = await db.execute("SELECT title FROM active_chats WHERE chat_id = ?", (chat_id,))
    row = await cur.fetchone()
    title = row[0] if row else "Чат"

    cur = await db.execute(
        "SELECT COUNT(*), COUNT(DISTINCT user_id) FROM messages WHERE chat_id = ?",
        (chat_id,),
    )
    total, users = await cur.fetchone()

    today_ts = datetime.now().replace(hour=0, minute=0, second=0).timestamp()
    cur2 = await db.execute(
        "SELECT COUNT(*) FROM messages WHERE chat_id = ? AND timestamp >= ?",
        (chat_id, today_ts),
    )
    today = (await cur2.fetchone())[0]

    week_ts = (datetime.now() - timedelta(days=7)).timestamp()
    cur3 = await db.execute(
        "SELECT COUNT(*) FROM messages WHERE chat_id = ? AND timestamp >= ?",
        (chat_id, week_ts),
    )
    week = (await cur3.fetchone())[0]

    text = (
        f"{title}\n\n"
        f"Всего сообщений: {total}\n"
        f"За сегодня: {today}\n"
        f"За неделю: {week}\n"
        f"Участников: {users}"
    )
    await bot.send_message(private_chat_id, text)


async def _do_import(bot: Bot, private_chat_id: int, chat_id: int, days: int):
    if not history.is_available():
        await bot.send_message(
            private_chat_id,
            "Импорт не настроен. Нужны TELEGRAM_API_ID, TELEGRAM_API_HASH и авторизация (python auth.py).",
        )
        return

    try:
        await history._get_client()
    except Exception as e:
        logger.error("Не удалось подключить Telethon: %s", e, exc_info=True)
        await bot.send_message(private_chat_id, "Ошибка подключения к Telegram API. Проверьте настройки.")
        return

    await bot.send_message(private_chat_id, f"Импорт истории за {days} дн...")

    try:
        count = await history.import_chat_history(chat_id, days)
        await bot.send_message(private_chat_id, f"Импорт завершён: +{count} сообщений.")
    except Exception as e:
        logger.error("Ошибка импорта чата %s: %s", chat_id, e, exc_info=True)
        await bot.send_message(private_chat_id, "Произошла ошибка при импорте. Подробности в логах.")


# ===================== "ALL CHATS" COMMANDS =====================

async def summary_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return

    user_id = update.effective_user.id

    # Строгий rate limiting
    if _check_command_rate_limit(user_id):
        await update.message.reply_text(
            f"⚠️ Превышен лимит команд!\n\n"
            f"Максимум {MAX_COMMANDS_PER_MINUTE} команд в минуту.\n"
            f"Подождите немного."
        )
        return

    admin_id = update.effective_user.id
    chats = await get_active_chats(admin_id)
    if not chats:
        await update.message.reply_text("Нет привязанных чатов. Используйте /mychats")
        return

    await update.message.reply_text("Готовлю саммари за 24 часа...")

    found = False
    for chat_id, title in chats:
        msgs = await get_messages(chat_id, timedelta(days=1))
        if not msgs:
            continue
        found = True
        result = await summarize_chat(msgs, title, SYSTEM_SUMMARY, "Саммари за 1 дн.")
        await _send_long(context.bot, update.effective_chat.id,
                         f"--- {title} ({len(msgs)} сообщ.) ---\n\n{result}")

    if not found:
        await update.message.reply_text("За 24 часа сообщений не найдено.")


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return

    admin_id = update.effective_user.id
    chats = await get_active_chats(admin_id)
    if not chats:
        await update.message.reply_text("Нет привязанных чатов. Используйте /mychats")
        return

    lines = ["Статистика по чатам:\n"]
    today_ts = datetime.now().replace(hour=0, minute=0, second=0).timestamp()

    db = await get_db()
    for chat_id, title in chats:
        cur = await db.execute(
            "SELECT COUNT(*), COUNT(DISTINCT user_id) FROM messages WHERE chat_id = ?",
            (chat_id,),
        )
        total, users = await cur.fetchone()
        cur2 = await db.execute(
            "SELECT COUNT(*) FROM messages WHERE chat_id = ? AND timestamp >= ?",
            (chat_id, today_ts),
        )
        today = (await cur2.fetchone())[0]
        lines.append(f"{title}: {total} всего, {today} сегодня, {users} участн.")

    await update.message.reply_text("\n".join(lines))


async def export_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return

    user_id = update.effective_user.id

    # Rate limiting
    if _check_command_rate_limit(user_id):
        await update.message.reply_text(
            f"⚠️ Превышен лимит команд! Максимум {MAX_COMMANDS_PER_MINUTE} команд в минуту."
        )
        return

    days = 30  # Default
    if context.args:
        try:
            val = int(context.args[0])
            if 1 <= val <= MAX_EXPORT_DAYS:
                days = val
            else:
                await update.message.reply_text(
                    f"Максимальный период экспорта: {MAX_EXPORT_DAYS} дней.\n"
                    f"Используйте: /export {MAX_EXPORT_DAYS}"
                )
                return
        except ValueError:
            await update.message.reply_text("Укажите число дней: /export 7")
            return

    admin_id = update.effective_user.id
    chats = await get_active_chats(admin_id)
    if not chats:
        await update.message.reply_text("Нет привязанных чатов. Используйте /mychats")
        return

    # Проверка размера перед экспортом
    db = await get_db()
    total_msgs = 0
    for chat_id, _ in chats:
        cur = await db.execute(
            "SELECT COUNT(*) FROM messages WHERE chat_id = ? AND timestamp >= ?",
            (chat_id, (datetime.now() - timedelta(days=days)).timestamp())
        )
        total_msgs += (await cur.fetchone())[0]

    if total_msgs > MAX_EXPORT_MESSAGES:
        await update.message.reply_text(
            f"Слишком много сообщений ({total_msgs:,}).\n"
            f"Максимум: {MAX_EXPORT_MESSAGES:,}.\n"
            f"Уменьшите период или экспортируйте чаты по отдельности."
        )
        return

    await update.message.reply_text(f"Экспорт {total_msgs:,} сообщений за {days} дн...")

    chats_data = []
    for chat_id, title in chats:
        msgs = await get_messages_full(chat_id, timedelta(days=days))
        if msgs:
            chats_data.append({
                "title": title,
                "messages": msgs,
                "period": f"{len(msgs)} сообщений",
            })

    if not chats_data:
        await update.message.reply_text("Нет сообщений для экспорта.")
        return

    excel_path = await build_data_excel_by_chats(chats_data, context.bot)
    await _send_file_and_cleanup(context.bot, update.effective_chat.id, excel_path, "data_export.xlsx")


async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return

    user_id = update.effective_user.id

    # Rate limiting
    if _check_command_rate_limit(user_id):
        await update.message.reply_text(
            f"⚠️ Превышен лимит команд! Максимум {MAX_COMMANDS_PER_MINUTE} команд в минуту."
        )
        return

    admin_id = update.effective_user.id
    chats = await get_active_chats(admin_id)
    if not chats:
        await update.message.reply_text("Нет привязанных чатов. Используйте /mychats")
        return

    await update.message.reply_text("Генерация отчёта... Это может занять несколько минут.")

    chats_data_excel = []
    chats_analysis = []

    for chat_id, title in chats:
        msgs_full = await get_messages_full(chat_id, timedelta(days=7))
        if not msgs_full:
            continue
        chats_data_excel.append({
            "title": title,
            "messages": msgs_full,
            "period": f"7 дней ({len(msgs_full)} сообщений)",
        })
        msgs_text = [{"username": m["username"], "text": m["text"], "ts": m["ts"]} for m in msgs_full]
        chats_analysis.append({
            "title": title,
            "msgs": msgs_text,
            "msg_count": len(msgs_text),
        })

    if not chats_analysis:
        await update.message.reply_text("За неделю сообщений нет.")
        return

    excel_task = asyncio.create_task(build_data_excel_by_chats(chats_data_excel, context.bot))

    ai_tasks = [
        summarize_chat(c["msgs"], c["title"], SYSTEM_REPORT, "Аналитический отчёт за неделю.")
        for c in chats_analysis
    ]
    ai_results = await asyncio.gather(*ai_tasks)
    for i, result in enumerate(ai_results):
        chats_analysis[i]["report"] = result

    loop = asyncio.get_event_loop()
    word_path = await loop.run_in_executor(None, build_word_report, chats_analysis, "Период: последние 7 дней")
    excel_path = await excel_task

    await _send_file_and_cleanup(context.bot, update.effective_chat.id, excel_path, "data_weekly.xlsx")

    try:
        with open(word_path, "rb") as f:
            await context.bot.send_document(update.effective_chat.id, f, filename="ai_report.docx")
    finally:
        tmp_dir = os.path.dirname(word_path)
        if tmp_dir.startswith(tempfile.gettempdir()):
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ===================== AUTO REPORTS =====================

async def send_auto_summary(bot: Bot, days: int = 1):
    # Получаем список всех админов из БД
    admins = await list_admins()
    if not admins:
        return

    period_label = "24 часа" if days == 1 else "7 дней"
    header = "ЕЖЕДНЕВНЫЙ ОТЧЁТ" if days == 1 else "НЕДЕЛЬНЫЙ ОТЧЁТ"

    for admin in admins:
        admin_id = admin["user_id"]
        try:
            chats = await get_active_chats(admin_id)
            if not chats:
                continue

            chats_data_excel = []
            chats_analysis = []

            for chat_id, title in chats:
                msgs_full = await get_messages_full(chat_id, timedelta(days=days))
                if not msgs_full:
                    continue
                chats_data_excel.append({
                    "title": title,
                    "messages": msgs_full,
                    "period": f"Последние {period_label} ({len(msgs_full)} сообщений)",
                })
                msgs_text = [{"username": m["username"], "text": m["text"], "ts": m["ts"]} for m in msgs_full]
                chats_analysis.append({
                    "title": title,
                    "msgs": msgs_text,
                    "msg_count": len(msgs_text),
                })

            if not chats_analysis:
                continue

            excel_task = asyncio.create_task(build_data_excel_by_chats(chats_data_excel, bot))

            ai_tasks = [
                summarize_chat(c["msgs"], c["title"], SYSTEM_REPORT, f"Отчёт за {period_label}.")
                for c in chats_analysis
            ]
            ai_results = await asyncio.gather(*ai_tasks)
            for i, result in enumerate(ai_results):
                chats_analysis[i]["report"] = result

            loop = asyncio.get_event_loop()
            word_path = await loop.run_in_executor(
                None, build_word_report, chats_analysis, f"Период: последние {period_label}"
            )
            excel_path = await excel_task

            await bot.send_message(admin_id, f"<b>{header}</b>", parse_mode="HTML")

            try:
                with open(excel_path, "rb") as f:
                    await bot.send_document(admin_id, f, filename=f"data_{days}d.xlsx")
                with open(word_path, "rb") as f:
                    await bot.send_document(admin_id, f, filename=f"ai_report_{days}d.docx")

                for chat in chats_analysis:
                    safe_title = html.escape(chat["title"])
                    preview = chat["report"][:500].replace("<", "&lt;").replace(">", "&gt;")
                    if len(chat["report"]) > 500:
                        preview += "...\n\n(Полный отчёт в Word-файле)"
                    await _send_long(bot, admin_id, f"<b>{safe_title}</b>\n\n{preview}", parse_mode="HTML")

            finally:
                # Cleanup temp files даже при ошибке отправки
                for path in (excel_path, word_path):
                    tmp_dir = os.path.dirname(path)
                    if tmp_dir.startswith(tempfile.gettempdir()):
                        shutil.rmtree(tmp_dir, ignore_errors=True)

        except Exception as e:
            logger.error("Ошибка отправки отчёта админу %s: %s", admin_id, e)


# ===================== ADMIN MANAGEMENT COMMANDS =====================

async def add_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавляет нового админа (только супер-админ)."""
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    user_id = update.effective_user.id

    # Только супер-админ может добавлять админов
    if not await is_super_admin(user_id):
        await update.message.reply_text("Только супер-админ может добавлять администраторов.")
        return

    if not context.args or len(context.args) < 1:
        await update.message.reply_text(
            "Использование: /add_admin <user_id> [role]\n\n"
            "Роли: admin (по умолчанию), viewer\n"
            "Пример: /add_admin 123456789 admin"
        )
        return

    try:
        new_admin_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("User ID должен быть числом.")
        return

    role = context.args[1] if len(context.args) > 1 else "admin"
    if role not in ("admin", "viewer"):
        await update.message.reply_text("Роль должна быть 'admin' или 'viewer'.")
        return

    # Супер-админ не может быть изменён
    if new_admin_id == SUPER_ADMIN_ID:
        await update.message.reply_text("Супер-админ уже имеет максимальные права.")
        return

    # Получаем информацию о пользователе
    try:
        chat_member = await context.bot.get_chat(new_admin_id)
        username = chat_member.username or "no_username"
        full_name = chat_member.full_name or "Unknown"
    except Exception as e:
        logger.warning("Не удалось получить info о user_id=%s: %s", new_admin_id, e)
        username = "unknown"
        full_name = "Unknown"

    await add_admin(new_admin_id, username, full_name, role, user_id)
    await log_action(user_id, "add_admin", details=f"Added {new_admin_id} as {role}")

    await update.message.reply_text(
        f"✅ Админ добавлен!\n\n"
        f"User ID: {new_admin_id}\n"
        f"Username: @{username}\n"
        f"Имя: {full_name}\n"
        f"Роль: {role}"
    )


async def remove_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаляет админа (только супер-админ)."""
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    user_id = update.effective_user.id

    if not await is_super_admin(user_id):
        await update.message.reply_text("Только супер-админ может удалять администраторов.")
        return

    if not context.args:
        await update.message.reply_text("Использование: /remove_admin <user_id>")
        return

    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("User ID должен быть числом.")
        return

    if target_id == SUPER_ADMIN_ID:
        await update.message.reply_text("Супер-админ не может быть удалён.")
        return

    if not await is_admin(target_id):
        await update.message.reply_text("Этот пользователь не является админом.")
        return

    await remove_admin(target_id)
    await log_action(user_id, "remove_admin", details=f"Removed {target_id}")

    await update.message.reply_text(f"✅ Админ {target_id} удалён.")


async def list_admins_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает список всех админов."""
    if update.effective_chat.type != ChatType.PRIVATE or not await _check_admin(update):
        return

    admins = await list_admins()

    if not admins:
        await update.message.reply_text("Нет зарегистрированных админов.")
        return

    from datetime import datetime

    lines = ["<b>Список администраторов:</b>\n"]
    for adm in admins:
        role_emoji = "👑" if adm["role"] == "super_admin" else "🔧" if adm["role"] == "admin" else "👁"
        added_date = datetime.fromtimestamp(adm["added_at"]).strftime("%Y-%m-%d")

        lines.append(
            f"{role_emoji} <b>{adm['username']}</b>\n"
            f"   ID: <code>{adm['user_id']}</code>\n"
            f"   Имя: {adm['full_name']}\n"
            f"   Роль: {adm['role']}\n"
            f"   Добавлен: {added_date}\n"
        )

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


# ===================== MESSAGE HANDLER =====================

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Регистрация чата при добавлении бота в группу
    if update.message and update.message.new_chat_members:
        bot_id = context.bot.id
        for member in update.message.new_chat_members:
            if member.id == bot_id:
                chat = update.effective_chat
                if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
                    added_by = update.message.from_user.id if update.message.from_user else None
                    await register_chat(chat.id, chat.title or "Без названия", owner_id=added_by)
                    await log_action(added_by or 0, "bot_added_to_chat", chat.id, chat.title)
                break

    # Сохранение сообщений из групп
    await store_message(update)

    # Ответ на личные сообщения (не команды)
    if (
        update.effective_chat.type == ChatType.PRIVATE
        and update.message
        and update.message.text
        and not update.message.text.startswith("/")
    ):
        if await is_admin(update.effective_user.id):
            await update.message.reply_text(
                "Используйте /mychats для управления чатами или /start для справки."
            )
        else:
            await update.message.reply_text(
                "У вас нет доступа. Обратитесь к администратору."
            )
