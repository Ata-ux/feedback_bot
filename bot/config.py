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
RATE_LIMIT_SECONDS = 5
TG_MAX_MSG_LEN = 4096
PHOTO_MAX_HEIGHT = 300       # px — миниатюра для Excel
PHOTO_DOWNLOAD_TIMEOUT = 30  # секунд на скачивание одного фото

# --- Admins ---
ADMIN_USER_IDS: Set[int] = set()
_raw_admins = os.getenv("ADMIN_USER_IDS", "") or os.getenv("ADMIN_USER_ID", "")
for _part in _raw_admins.split(","):
    _part = _part.strip()
    if _part.isdigit():
        ADMIN_USER_IDS.add(int(_part))

# --- Validation ---
if not TELEGRAM_BOT_TOKEN:
    logger.error("TELEGRAM_BOT_TOKEN не установлен.")
    sys.exit(1)

if not OPENAI_API_KEY:
    logger.error("OPENROUTER_API_KEY / OPENAI_API_KEY не установлен.")
    sys.exit(1)

if not ADMIN_USER_IDS:
    logger.warning("ADMIN_USER_IDS не установлен — команды будут недоступны.")
