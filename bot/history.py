"""Импорт истории сообщений через Telethon (User API)."""
import os
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .config import logger, DB_PATH
from .database import get_db

SESSION_PATH = "data/user"

# Telethon импортируем лениво — не все хотят его использовать
_telethon_client = None


def is_available() -> bool:
    """Проверяет доступен ли Telethon и есть ли сессия."""
    session_file = Path(SESSION_PATH + ".session")
    if not session_file.exists():
        return False
    try:
        import telethon  # noqa
        return True
    except ImportError:
        return False


async def _get_client():
    """Возвращает подключённый Telethon клиент."""
    global _telethon_client
    if _telethon_client and _telethon_client.is_connected():
        return _telethon_client

    from telethon import TelegramClient

    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    if not api_id or not api_hash:
        raise ValueError("TELEGRAM_API_ID и TELEGRAM_API_HASH не заданы в .env")

    _telethon_client = TelegramClient(SESSION_PATH, int(api_id), api_hash)
    await _telethon_client.connect()

    if not await _telethon_client.is_user_authorized():
        raise ValueError("Сессия не авторизована. Запустите: python auth.py")

    return _telethon_client


async def disconnect():
    """Отключает клиент."""
    global _telethon_client
    if _telethon_client:
        await _telethon_client.disconnect()
        _telethon_client = None


async def import_chat_history(chat_id: int, days: int = 1, progress_callback=None) -> int:
    """
    Импортирует историю сообщений из чата за N дней.
    Возвращает количество импортированных сообщений.
    Пропускает сообщения, которые уже есть в БД (по timestamp + user_id).
    """
    from telethon.tl.types import (
        MessageMediaPhoto, MessageMediaDocument,
        MessageMediaGeo, MessageMediaContact,
    )

    client = await _get_client()
    db = await get_db()

    since = datetime.now() - timedelta(days=days)
    imported = 0
    total_processed = 0

    try:
        from telethon.tl.types import PeerChannel, PeerChat
        if chat_id < -1000000000000:
            peer = PeerChannel(channel_id=int(str(chat_id)[4:]))
        elif chat_id < 0:
            peer = PeerChat(chat_id=abs(chat_id))
        else:
            peer = chat_id

        entity = await client.get_entity(peer)
        chat_title = getattr(entity, "title", "Без названия")
    except Exception as e:
        logger.error("Не удалось получить чат %s: %s", chat_id, e)
        raise

    # Обновляем active_chats
    await db.execute(
        "INSERT OR REPLACE INTO active_chats (chat_id, title) VALUES (?, ?)",
        (chat_id, chat_title),
    )

    async for message in client.iter_messages(entity, offset_date=datetime.now(), reverse=False):
        if message.date.replace(tzinfo=None) < since:
            break

        total_processed += 1

        # Пропускаем сервисные сообщения без отправителя
        if not message.sender_id:
            continue

        timestamp = message.date.timestamp()

        # Проверяем дубликат
        cursor = await db.execute(
            "SELECT 1 FROM messages WHERE chat_id = ? AND user_id = ? AND timestamp = ? LIMIT 1",
            (chat_id, message.sender_id, timestamp),
        )
        if await cursor.fetchone():
            continue

        # Определяем данные
        sender = message.sender
        if sender:
            username = getattr(sender, "username", None) or \
                       f"{getattr(sender, 'first_name', '')} {getattr(sender, 'last_name', '')}".strip() or \
                       str(message.sender_id)
        else:
            username = str(message.sender_id)

        message_text = None
        message_type = "text"
        file_id = None
        caption = None

        if message.text:
            message_text = message.text

        if message.media:
            caption = message.message if message.message and message.text != message.message else None

            if isinstance(message.media, MessageMediaPhoto):
                message_type = "photo"
                message_text = f"[Фото] {caption or ''}"
            elif isinstance(message.media, MessageMediaDocument):
                doc = message.media.document
                fname = ""
                if doc and doc.attributes:
                    for attr in doc.attributes:
                        if hasattr(attr, "file_name"):
                            fname = attr.file_name
                            break
                message_type = "document"
                message_text = f"[Документ: {fname or 'файл'}] {caption or ''}"
            elif isinstance(message.media, MessageMediaGeo):
                message_type = "location"
                message_text = "[Геолокация]"
            elif isinstance(message.media, MessageMediaContact):
                message_type = "contact"
                name = message.media.first_name or ""
                message_text = f"[Контакт: {name}]"
            else:
                message_text = message_text or "[Медиа]"

        if message.forward:
            message_text = f"[Переслано] {message_text or ''}"

        if not message_text:
            continue

        await db.execute(
            "INSERT INTO messages (chat_id, chat_title, user_id, username, message_text, "
            "timestamp, message_type, file_id, caption) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (chat_id, chat_title, message.sender_id, username, message_text,
             timestamp, message_type, file_id, caption),
        )
        imported += 1

        # Прогресс каждые 100 сообщений
        if progress_callback and imported % 100 == 0:
            await progress_callback(imported, total_processed)

        # Пауза каждые 500 сообщений чтобы не нарваться на лимиты
        if total_processed % 500 == 0:
            await asyncio.sleep(1)

    await db.commit()
    logger.info("Импорт «%s»: %d/%d сообщений за %d дн.", chat_title, imported, total_processed, days)
    return imported
