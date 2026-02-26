import os
import asyncio
import tempfile
from datetime import datetime
from typing import List, Dict

from telegram import Bot
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.drawing.image import Image as XlImage
from openpyxl.utils import get_column_letter

from .config import logger
from .media import download_photo

# --- Стили ---
_FONT_HEADER = Font(name="Calibri", size=11, bold=True, color="333333")
_FONT_DATA = Font(name="Calibri", size=10, color="333333")
_FONT_TITLE = Font(name="Calibri", size=14, bold=True, color="1A1A1A")
_FONT_SUBTITLE = Font(name="Calibri", size=10, color="777777")

_FILL_HEADER = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
_FILL_ALT = PatternFill(start_color="F9F9F9", end_color="F9F9F9", fill_type="solid")

_BORDER_HEADER = Border(bottom=Side(style="thin", color="CCCCCC"))
_BORDER_ROW = Border(bottom=Side(style="hair", color="E0E0E0"))

_ALIGN_WRAP = Alignment(wrap_text=True, vertical="top")
_ALIGN_CENTER = Alignment(horizontal="center", vertical="center")

_COL_WIDTHS = [5, 18, 18, 12, 28, 60]
_HEADERS = ["#", "Дата / Время", "Пользователь", "Тип", "Медиа", "Сообщение"]

TYPE_LABELS = {
    "text": "Текст", "photo": "Фото", "document": "Документ",
    "video": "Видео", "voice": "Голосовое", "video_note": "Кружок",
    "sticker": "Стикер", "animation": "GIF", "location": "Гео",
    "contact": "Контакт",
}

# Префиксы, которые нужно убрать из текста (тип уже в отдельной колонке)
_TEXT_PREFIXES = (
    "[Фото] ", "[Видео] ", "[GIF]", "[Голосовое сообщение]",
    "[Видеосообщение]", "[Геолокация]", "[Переслано] ",
)


def _style_header_row(ws, row: int):
    for col in range(1, len(_HEADERS) + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = _FONT_HEADER
        cell.fill = _FILL_HEADER
        cell.border = _BORDER_HEADER
        cell.alignment = _ALIGN_CENTER


def _style_data_row(ws, row: int, is_alt: bool):
    for col in range(1, len(_HEADERS) + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = _FONT_DATA
        cell.border = _BORDER_ROW
        if is_alt:
            cell.fill = _FILL_ALT
    ws.cell(row=row, column=6).alignment = _ALIGN_WRAP
    ws.cell(row=row, column=1).alignment = _ALIGN_CENTER


def _clean_message_text(msg_text: str) -> str:
    """Убирает служебные префиксы типов из текста сообщения."""
    for prefix in _TEXT_PREFIXES:
        if msg_text.startswith(prefix):
            msg_text = msg_text[len(prefix):]
    if msg_text.startswith("[Документ:"):
        bracket_end = msg_text.find("] ")
        if bracket_end > 0:
            msg_text = msg_text[bracket_end + 2:]
    if msg_text.startswith("[Стикер") or msg_text.startswith("[Контакт:"):
        msg_text = ""
    return msg_text.strip()


def _setup_sheet(ws, title: str, period: str, msg_count: int):
    """Настраивает заголовки, колонки и freeze для листа."""
    ws.merge_cells("A1:F1")
    ws.cell(row=1, column=1, value=title).font = _FONT_TITLE
    ws.row_dimensions[1].height = 30

    ws.merge_cells("A2:F2")
    ws.cell(row=2, column=1, value=period).font = _FONT_SUBTITLE

    info = f"Сгенерировано: {datetime.now().strftime('%d.%m.%Y %H:%M')}  |  Сообщений: {msg_count}"
    ws.merge_cells("A3:F3")
    ws.cell(row=3, column=1, value=info).font = _FONT_SUBTITLE
    ws.row_dimensions[3].height = 20

    header_row = 5
    for col, h in enumerate(_HEADERS, 1):
        ws.cell(row=header_row, column=col, value=h)
    _style_header_row(ws, header_row)

    for i, w in enumerate(_COL_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:F{header_row + msg_count}"

    return header_row


async def _download_photos(msgs: List[Dict], bot: Bot, tmp_dir: str, prefix: str = "img"):
    """Скачивает все фото из сообщений, возвращает {idx: task}."""
    photo_tasks = {}
    for idx, m in enumerate(msgs):
        if m.get("file_id") and m.get("type") == "photo":
            img_path = os.path.join(tmp_dir, f"{prefix}_{idx}.jpg")
            photo_tasks[idx] = asyncio.create_task(download_photo(bot, m["file_id"], img_path))

    if photo_tasks:
        logger.info("Скачивание %d фото для Excel...", len(photo_tasks))
        await asyncio.gather(*photo_tasks.values(), return_exceptions=True)

    return photo_tasks


def _fill_data_rows(ws, msgs: List[Dict], header_row: int, photo_tasks: dict, tmp_dir: str, img_prefix: str = "img"):
    """Заполняет строки данными и вставляет изображения."""
    for idx, m in enumerate(msgs):
        row = header_row + 1 + idx
        dt = datetime.fromtimestamp(m["ts"]).strftime("%d.%m.%Y %H:%M")

        ws.cell(row=row, column=1, value=idx + 1)
        ws.cell(row=row, column=2, value=dt)
        ws.cell(row=row, column=3, value=m["username"])
        ws.cell(row=row, column=4, value=TYPE_LABELS.get(m.get("type", "text"), m.get("type", "")))

        # Вставка изображения
        img_inserted = False
        if idx in photo_tasks:
            img_path = os.path.join(tmp_dir, f"{img_prefix}_{idx}.jpg")
            task = photo_tasks[idx]
            if not task.cancelled() and task.done() and task.result() is True and os.path.exists(img_path):
                try:
                    xl_img = XlImage(img_path)
                    max_w, max_h = 200, 80
                    ratio = min(max_w / max(xl_img.width, 1), max_h / max(xl_img.height, 1))
                    if ratio < 1:
                        xl_img.width = int(xl_img.width * ratio)
                        xl_img.height = int(xl_img.height * ratio)
                    ws.add_image(xl_img, f"E{row}")
                    ws.row_dimensions[row].height = max(65, xl_img.height + 10)
                    img_inserted = True
                except Exception as e:
                    logger.warning("Не удалось вставить изображение: %s", e)

        if not img_inserted:
            if m.get("type") == "photo":
                ws.cell(row=row, column=5, value="[Фото]")
            elif m.get("file_id"):
                ws.cell(row=row, column=5, value=f"[{TYPE_LABELS.get(m.get('type', ''), 'Файл')}]")

        msg_text = m.get("text") or m.get("caption") or ""
        ws.cell(row=row, column=6, value=_clean_message_text(msg_text))

        _style_data_row(ws, row, idx % 2 == 1)
        if not img_inserted:
            ws.row_dimensions[row].height = 20


async def build_data_excel(
    messages: List[Dict], bot: Bot, title: str = "Все сообщения", period: str = ""
) -> str:
    """Строит Excel с одним листом. Возвращает путь к файлу."""
    tmp_dir = tempfile.mkdtemp(prefix="tg_export_")
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]

    header_row = _setup_sheet(ws, title, period, len(messages))
    photo_tasks = await _download_photos(messages, bot, tmp_dir, "img")
    _fill_data_rows(ws, messages, header_row, photo_tasks, tmp_dir, "img")

    file_path = os.path.join(tmp_dir, "export.xlsx")
    wb.save(file_path)
    return file_path


async def build_data_excel_by_chats(chats_data: List[Dict], bot: Bot) -> str:
    """Строит Excel с отдельным листом на каждый чат. Возвращает путь к файлу."""
    tmp_dir = tempfile.mkdtemp(prefix="tg_export_")
    wb = Workbook()
    wb.remove(wb.active)
    used_titles: set = set()

    for chat in chats_data:
        title = chat["title"]
        msgs = chat["messages"]
        period = chat.get("period", "")
        if not msgs:
            continue

        # Безопасное имя листа (макс 31 символ, без спецсимволов, без дублей)
        safe_title = title[:28].replace("/", "-").replace("\\", "-").replace("*", "").replace("?", "")
        base = safe_title
        counter = 1
        while safe_title in used_titles:
            suffix = f" ({counter})"
            safe_title = base[: 31 - len(suffix)] + suffix
            counter += 1
        used_titles.add(safe_title)

        ws = wb.create_sheet(title=safe_title)
        header_row = _setup_sheet(ws, title, period, len(msgs))
        photo_tasks = await _download_photos(msgs, bot, tmp_dir, safe_title)
        _fill_data_rows(ws, msgs, header_row, photo_tasks, tmp_dir, safe_title)

    file_path = os.path.join(tmp_dir, "export.xlsx")
    wb.save(file_path)
    return file_path
