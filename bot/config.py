import os
import sys
import logging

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
PHOTO_MAX_HEIGHT = 400       # px — миниатюра для Excel
PHOTO_DOWNLOAD_TIMEOUT = 50  # секунд на скачивание одного фото

# --- Super Admin (единственный админ в .env, остальные в БД) ---
_super_admin_raw = os.getenv("SUPER_ADMIN_ID", "")

if not _super_admin_raw.strip():
    logger.error("SUPER_ADMIN_ID не установлен. Бот не может работать без супер-администратора.")
    sys.exit(1)

if not _super_admin_raw.isdigit():
    logger.error("SUPER_ADMIN_ID должен быть числом: %s", _super_admin_raw)
    sys.exit(1)

SUPER_ADMIN_ID = int(_super_admin_raw)

# Валидация Telegram User ID (32-bit signed int, положительный)
if not (0 < SUPER_ADMIN_ID < 2147483647):
    logger.error("Некорректный SUPER_ADMIN_ID: %s (должен быть 1-2147483646)", SUPER_ADMIN_ID)
    sys.exit(1)

logger.info("Супер-админ ID: %d", SUPER_ADMIN_ID)

# --- Validation ---
if not TELEGRAM_BOT_TOKEN or len(TELEGRAM_BOT_TOKEN) < 40:
    logger.error("TELEGRAM_BOT_TOKEN не установлен или некорректен.")
    sys.exit(1)

if not OPENAI_API_KEY or len(OPENAI_API_KEY) < 20:
    logger.error("OPENROUTER_API_KEY / OPENAI_API_KEY не установлен или некорректен.")
    sys.exit(1)
