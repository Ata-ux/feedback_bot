import tempfile
import os
from datetime import datetime
from typing import List, Dict

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH


def _add_ai_text_to_doc(doc: DocxDocument, text: str):
    """Парсит AI-текст с markdown-разметкой и добавляет в Word с форматированием."""
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("**") and stripped.endswith("**"):
            heading_text = stripped.strip("*").strip(":").strip()
            doc.add_heading(heading_text, level=3)
        elif stripped.startswith("**") and ":**" in stripped:
            parts = stripped.split(":**", 1)
            heading_text = parts[0].strip("*").strip()
            doc.add_heading(heading_text, level=3)
            if len(parts) > 1 and parts[1].strip():
                doc.add_paragraph(parts[1].strip())
        elif len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in (".", ")"):
            doc.add_paragraph(stripped[2:].strip(), style="List Number")
        elif len(stripped) > 3 and stripped[:2].isdigit() and stripped[2] in (".", ")"):
            doc.add_paragraph(stripped[3:].strip(), style="List Number")
        elif stripped.startswith("- ") or stripped.startswith("\u2022 "):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        else:
            doc.add_paragraph(stripped)


def build_word_report(chats_analysis: List[Dict], period_label: str) -> str:
    """Строит Word-отчёт из AI-анализа. Возвращает путь к .docx файлу.

    chats_analysis: [{"title": str, "report": str, "msg_count": int}]
    """
    doc = DocxDocument()

    # Стили
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    style.paragraph_format.space_after = Pt(4)

    # Титульная страница
    title = doc.add_heading("Аналитический отчёт", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(period_label)
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x77, 0x77, 0x77)

    date_p = doc.add_paragraph()
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = date_p.add_run(f"Сгенерировано: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    run2.font.size = Pt(10)
    run2.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

    # Оглавление
    if len(chats_analysis) > 1:
        doc.add_paragraph("")
        doc.add_heading("Содержание", level=1)
        for i, chat in enumerate(chats_analysis, 1):
            doc.add_paragraph(
                f"{i}. {chat['title']} ({chat['msg_count']} сообщ.)",
                style="List Number",
            )

    doc.add_page_break()

    # По каждому чату
    for chat in chats_analysis:
        doc.add_heading(chat["title"], level=1)

        meta = doc.add_paragraph()
        meta_run = meta.add_run(f"Сообщений за период: {chat['msg_count']}")
        meta_run.font.size = Pt(10)
        meta_run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

        _add_ai_text_to_doc(doc, chat["report"])
        doc.add_page_break()

    # Сохранение
    tmp_dir = tempfile.mkdtemp(prefix="tg_report_")
    file_path = os.path.join(tmp_dir, "report.docx")
    doc.save(file_path)
    return file_path
