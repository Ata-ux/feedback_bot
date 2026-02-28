import asyncio
import aiosqlite
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional

from telegram import Update
from telegram.constants import ChatType

from .config import DB_PATH, DATA_RETENTION_DAYS, logger

_db: Optional[aiosqlite.Connection] = None
_db_lock = asyncio.Lock()


async def get_db() -> aiosqlite.Connection:
    """Singleton-соединение с БД (WAL, busy_timeout) с thread-safe инициализацией."""
    global _db
    if _db is None:
        async with _db_lock:
            # Double-check locking pattern
            if _db is None:
                Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
                _db = await aiosqlite.connect(DB_PATH)
                await _db.execute("PRAGMA journal_mode=WAL")
                await _db.execute("PRAGMA busy_timeout=5000")
                logger.info("База данных подключена: %s", DB_PATH)
    return _db


async def close_db():
    global _db
    if _db:
        await _db.close()
        _db = None


async def setup_database():
    db = await get_db()
    await db.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            chat_title TEXT,
            user_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            message_text TEXT,
            timestamp REAL NOT NULL,
            message_type TEXT DEFAULT 'text',
            file_id TEXT,
            caption TEXT
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS active_chats (
            chat_id INTEGER PRIMARY KEY,
            title TEXT,
            owner_id INTEGER
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS admin_chats (
            admin_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            PRIMARY KEY (admin_id, chat_id)
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            role TEXT NOT NULL DEFAULT 'admin',
            added_by INTEGER,
            added_at REAL NOT NULL
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS action_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            chat_id INTEGER,
            details TEXT,
            timestamp REAL NOT NULL
        )
    """)
    await db.execute("CREATE INDEX IF NOT EXISTS idx_msg_chat_ts ON messages(chat_id, timestamp)")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_msg_ts ON messages(timestamp)")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_admin_chats ON admin_chats(admin_id)")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_log_user ON action_log(user_id)")

    # Миграция: добавляем owner_id если его нет
    cur = await db.execute("PRAGMA table_info(active_chats)")
    columns = [row[1] for row in await cur.fetchall()]
    if "owner_id" not in columns:
        await db.execute("ALTER TABLE active_chats ADD COLUMN owner_id INTEGER")

    await db.commit()
    logger.info("База данных настроена: %s", DB_PATH)


async def log_action(user_id: int, action: str, chat_id: int = None, details: str = None):
    """Логирует действие пользователя."""
    db = await get_db()
    await db.execute(
        "INSERT INTO action_log (user_id, action, chat_id, details, timestamp) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, action, chat_id, details, datetime.now().timestamp()),
    )
    await db.commit()
    logger.info("ACTION: user=%s action=%s chat=%s %s", user_id, action, chat_id, details or "")


async def store_message(update: Update):
    msg = update.message
    if not msg or not msg.from_user:
        return
    if msg.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return

    chat_id = msg.chat.id
    chat_title = msg.chat.title or "Без названия"
    user_id = msg.from_user.id
    username = msg.from_user.username or msg.from_user.full_name
    timestamp = msg.date.timestamp()
    caption = msg.caption
    file_id = None
    message_text = None
    message_type = "text"

    if msg.text:
        message_text = msg.text
    elif msg.photo:
        file_id = msg.photo[-1].file_id
        message_text = f"[Фото] {caption or ''}"
        message_type = "photo"
    elif msg.document:
        file_id = msg.document.file_id
        fname = msg.document.file_name or "файл"
        message_text = f"[Документ: {fname}] {caption or ''}"
        message_type = "document"
    elif msg.video:
        file_id = msg.video.file_id
        message_text = f"[Видео] {caption or ''}"
        message_type = "video"
    elif msg.voice:
        file_id = msg.voice.file_id
        message_text = "[Голосовое сообщение]"
        message_type = "voice"
    elif msg.video_note:
        file_id = msg.video_note.file_id
        message_text = "[Видеосообщение]"
        message_type = "video_note"
    elif msg.sticker:
        file_id = msg.sticker.file_id
        message_text = f"[Стикер {msg.sticker.emoji or ''}]"
        message_type = "sticker"
    elif msg.animation:
        file_id = msg.animation.file_id
        message_text = "[GIF]"
        message_type = "animation"
    elif msg.location:
        message_text = "[Геолокация]"
        message_type = "location"
    elif msg.contact:
        message_text = f"[Контакт: {msg.contact.first_name}]"
        message_type = "contact"

    if not message_text and not file_id:
        return

    if msg.forward_date:
        message_text = f"[Переслано] {message_text or ''}"

    db = await get_db()
    # Обновляем title, но НЕ перезаписываем owner_id
    await db.execute(
        "INSERT INTO active_chats (chat_id, title) VALUES (?, ?) "
        "ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title",
        (chat_id, chat_title),
    )
    await db.execute(
        "INSERT INTO messages (chat_id, chat_title, user_id, username, message_text, "
        "timestamp, message_type, file_id, caption) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (chat_id, chat_title, user_id, username, message_text,
         timestamp, message_type, file_id, caption),
    )
    await db.commit()


async def get_messages(chat_id: int, delta: timedelta) -> List[Dict]:
    """Сообщения для AI-анализа (текст + время)."""
    start_ts = (datetime.now() - delta).timestamp()
    db = await get_db()
    cursor = await db.execute(
        "SELECT username, message_text, timestamp FROM messages "
        "WHERE chat_id = ? AND timestamp >= ? ORDER BY timestamp ASC",
        (chat_id, start_ts),
    )
    return [{"username": r[0], "text": r[1], "ts": r[2]} for r in await cursor.fetchall()]


async def get_messages_full(chat_id: int, delta: timedelta) -> List[Dict]:
    """Полные данные сообщений для Excel (включая file_id)."""
    start_ts = (datetime.now() - delta).timestamp()
    db = await get_db()
    cursor = await db.execute(
        "SELECT username, message_text, timestamp, message_type, file_id, caption "
        "FROM messages WHERE chat_id = ? AND timestamp >= ? ORDER BY timestamp ASC",
        (chat_id, start_ts),
    )
    return [
        {"username": r[0], "text": r[1], "ts": r[2],
         "type": r[3], "file_id": r[4], "caption": r[5]}
        for r in await cursor.fetchall()
    ]


async def link_admin_chat(admin_id: int, chat_id: int):
    """Привязывает чат к админу."""
    db = await get_db()
    await db.execute(
        "INSERT OR IGNORE INTO admin_chats (admin_id, chat_id) VALUES (?, ?)",
        (admin_id, chat_id),
    )
    await db.commit()


async def unlink_admin_chat(admin_id: int, chat_id: int):
    """Отвязывает чат от админа."""
    db = await get_db()
    await db.execute(
        "DELETE FROM admin_chats WHERE admin_id = ? AND chat_id = ?",
        (admin_id, chat_id),
    )
    await db.commit()


async def get_active_chats(admin_id: int = None) -> List[tuple]:
    """Возвращает чаты. Если admin_id — только его чаты."""
    db = await get_db()
    if admin_id:
        cursor = await db.execute(
            "SELECT ac.chat_id, ac.title FROM active_chats ac "
            "INNER JOIN admin_chats adm ON ac.chat_id = adm.chat_id "
            "WHERE adm.admin_id = ?",
            (admin_id,),
        )
    else:
        cursor = await db.execute("SELECT chat_id, title FROM active_chats")
    return await cursor.fetchall()


async def get_unlinked_chats(admin_id: int) -> List[tuple]:
    """Чаты, принадлежащие этому админу (owner_id), но ещё не привязанные."""
    db = await get_db()
    cursor = await db.execute(
        "SELECT ac.chat_id, ac.title FROM active_chats ac "
        "WHERE ac.owner_id = ? AND ac.chat_id NOT IN ("
        "  SELECT chat_id FROM admin_chats WHERE admin_id = ?"
        ")",
        (admin_id, admin_id),
    )
    return await cursor.fetchall()


async def register_chat(chat_id: int, title: str, owner_id: int = None):
    """Регистрирует чат с владельцем (кто добавил бота)."""
    db = await get_db()
    if owner_id:
        await db.execute(
            "INSERT INTO active_chats (chat_id, title, owner_id) VALUES (?, ?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title, owner_id = excluded.owner_id",
            (chat_id, title, owner_id),
        )
    else:
        await db.execute(
            "INSERT INTO active_chats (chat_id, title) VALUES (?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title",
            (chat_id, title),
        )
    await db.commit()


async def cleanup_old_messages():
    cutoff = (datetime.now() - timedelta(days=DATA_RETENTION_DAYS)).timestamp()
    db = await get_db()
    cursor = await db.execute("DELETE FROM messages WHERE timestamp < ?", (cutoff,))
    deleted = cursor.rowcount
    await db.commit()
    if deleted:
        logger.info("Очистка: удалено %d сообщений старше %d дней.", deleted, DATA_RETENTION_DAYS)


# ===================== ADMIN MANAGEMENT =====================

async def is_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь админом (любой роли)."""
    db = await get_db()
    cur = await db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,))
    return await cur.fetchone() is not None


async def is_super_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь супер-админом."""
    db = await get_db()
    cur = await db.execute(
        "SELECT 1 FROM admins WHERE user_id = ? AND role = 'super_admin'",
        (user_id,)
    )
    return await cur.fetchone() is not None


async def get_admin_role(user_id: int) -> Optional[str]:
    """Возвращает роль админа или None."""
    db = await get_db()
    cur = await db.execute("SELECT role FROM admins WHERE user_id = ?", (user_id,))
    row = await cur.fetchone()
    return row[0] if row else None


async def add_admin(user_id: int, username: str, full_name: str, role: str, added_by: int):
    """Добавляет админа в БД."""
    db = await get_db()
    await db.execute(
        "INSERT OR REPLACE INTO admins (user_id, username, full_name, role, added_by, added_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, username, full_name, role, added_by, datetime.now().timestamp())
    )
    await db.commit()
    logger.info("Админ добавлен: user_id=%s username=%s role=%s by=%s", user_id, username, role, added_by)


async def remove_admin(user_id: int):
    """Удаляет админа из БД."""
    db = await get_db()
    await db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
    await db.commit()
    logger.info("Админ удалён: user_id=%s", user_id)


async def list_admins() -> List[Dict]:
    """Возвращает список всех админов."""
    db = await get_db()
    cur = await db.execute(
        "SELECT user_id, username, full_name, role, added_at FROM admins ORDER BY added_at"
    )
    rows = await cur.fetchall()
    return [
        {
            "user_id": r[0],
            "username": r[1] or "—",
            "full_name": r[2] or "—",
            "role": r[3],
            "added_at": r[4]
        }
        for r in rows
    ]


async def ensure_super_admin(user_id: int):
    """Гарантирует наличие супер-админа в БД (вызывается при старте)."""
    db = await get_db()
    cur = await db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,))
    if not await cur.fetchone():
        await db.execute(
            "INSERT INTO admins (user_id, username, full_name, role, added_by, added_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, "SUPER_ADMIN", "SUPER_ADMIN", "super_admin", 0, datetime.now().timestamp())
        )
        await db.commit()
        logger.info("Супер-админ инициализирован: user_id=%s", user_id)
