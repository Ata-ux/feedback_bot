import os
import asyncio

from telegram import Bot
from PIL import Image as PILImage

PILImage.MAX_IMAGE_PIXELS = 50_000_000  # защита от decompression bomb

from .config import PHOTO_MAX_HEIGHT, PHOTO_DOWNLOAD_TIMEOUT, logger

_download_sem = asyncio.Semaphore(5)


async def download_photo(bot: Bot, file_id: str, dest_path: str) -> bool:
    """Скачивает фото из Telegram и сжимает для Excel (с таймаутом)."""
    async with _download_sem:
        try:
            tg_file = await asyncio.wait_for(
                bot.get_file(file_id), timeout=PHOTO_DOWNLOAD_TIMEOUT
            )
            raw_path = dest_path + ".raw"
            await asyncio.wait_for(
                tg_file.download_to_drive(raw_path), timeout=PHOTO_DOWNLOAD_TIMEOUT
            )
            with PILImage.open(raw_path) as img:
                converted = img.convert("RGB") if img.mode in ("RGBA", "P") else img.copy()
            if converted.height > PHOTO_MAX_HEIGHT:
                ratio = PHOTO_MAX_HEIGHT / converted.height
                converted = converted.resize(
                    (int(converted.width * ratio), PHOTO_MAX_HEIGHT), PILImage.LANCZOS
                )
            converted.save(dest_path, "JPEG", quality=65, optimize=True)
            os.remove(raw_path)
            return True
        except asyncio.TimeoutError:
            logger.warning("Таймаут скачивания фото %s", file_id[:20])
            for p in (dest_path, dest_path + ".raw"):
                if os.path.exists(p):
                    os.remove(p)
            return False
        except Exception as e:
            logger.warning("Не удалось скачать фото %s: %s", file_id[:20], e)
            for p in (dest_path, dest_path + ".raw"):
                if os.path.exists(p):
                    os.remove(p)
            return False
