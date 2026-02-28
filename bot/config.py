import os
import sys
import logging
from typing import Set

from dotenv import load_dotenv

load_dotenv()

# --- Logging ---
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("bot")


def _safe_int(key: str, default: int) -> int:
    val = os.getenv(key, "")
    if not val:
        return default
    try:
        return int(val)
    except ValueError:
        logger.warning("Некорректное значение %s=%r, используется %d", key, val, default)
        return default


# --- Tokens & keys ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY")

# --- LLM ---
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "openai/gpt-4.1-mini")
DB_PATH = os.getenv("DB_PATH", "data/chat_messages.db")

# --- Schedule ---
DAILY_SUMMARY_HOUR = _safe_int("DAILY_SUMMARY_HOUR", 21)
WEEKLY_REPORT_DAY = _safe_int("WEEKLY_REPORT_DAY", 4)
WEEKLY_REPORT_HOUR = _safe_int("WEEKLY_REPORT_HOUR", 21)

# --- Limits ---
MAX_MESSAGE_CHARS = _safe_int("MAX_MESSAGE_CHARS", 30000)
DATA_RETENTION_DAYS = _safe_int("DATA_RETENTION_DAYS", 90)
MAX_EXPORT_DAYS = _safe_int("MAX_EXPORT_DAYS", 90)  # Максимум дней для экспорта
MAX_EXPORT_MESSAGES = _safe_int("MAX_EXPORT_MESSAGES", 50000)  # Максимум сообщений
OPENAI_MAX_CALLS_PER_HOUR = _safe_int("OPENAI_MAX_CALLS_PER_HOUR", 100)
OPENAI_MAX_TOKENS_PER_DAY = _safe_int("OPENAI_MAX_TOKENS_PER_DAY", 1000000)
RATE_LIMIT_SECONDS = 5
TG_MAX_MSG_LEN = 4096
PHOTO_MAX_HEIGHT = 300       # px — миниатюра для Excel
PHOTO_DOWNLOAD_TIMEOUT = 30  # секунд на скачивание одного фото

# --- Admins ---
ADMIN_USER_IDS: Set[int] = set()
_raw_admins = os.getenv("ADMIN_USER_IDS", "") or os.getenv("ADMIN_USER_ID", "")

if not _raw_admins.strip():
    logger.error("ADMIN_USER_IDS не установлен. Бот не может работать без администраторов.")
    sys.exit(1)

for _part in _raw_admins.split(","):
    _part = _part.strip()
    if _part.isdigit():
        user_id = int(_part)
        # Валидация Telegram User ID (32-bit signed int, положительный)
        if 0 < user_id < 2147483647:
            ADMIN_USER_IDS.add(user_id)
        else:
            logger.error("Некорректный ADMIN_USER_ID: %s (должен быть 1-2147483646)", _part)
            sys.exit(1)
    elif _part:  # Не пустая строка
        logger.error("ADMIN_USER_IDS содержит некорректное значение: %s", _part)
        sys.exit(1)

if not ADMIN_USER_IDS:
    logger.error("Не удалось загрузить ADMIN_USER_IDS.")
    sys.exit(1)

logger.info("Загружено администраторов: %d", len(ADMIN_USER_IDS))

# --- Validation ---
if not TELEGRAM_BOT_TOKEN or len(TELEGRAM_BOT_TOKEN) < 40:
    logger.error("TELEGRAM_BOT_TOKEN не установлен или некорректен.")
    sys.exit(1)

if not OPENAI_API_KEY or len(OPENAI_API_KEY) < 20:
    logger.error("OPENROUTER_API_KEY / OPENAI_API_KEY не установлен или некорректен.")
    sys.exit(1)
