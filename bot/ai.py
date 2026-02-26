import asyncio
from datetime import datetime
from typing import List, Dict

from openai import AsyncOpenAI

from .config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL, MAX_MESSAGE_CHARS, logger

openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)

# --- Системные промпты ---

SYSTEM_SUMMARY = """\
Ты — эксперт по анализу групповых переписок в мессенджерах.

Правила:
- Отвечай строго на русском языке
- Будь кратким и структурированным, используй маркированные списки
- Не придумывай информацию, которой нет в переписке

Формат ответа:

**Основные темы:**
- Тема: краткое описание

**Ключевые решения и договорённости:**
- Что решили (или «Явных решений не зафиксировано»)

**Важные вопросы без ответа:**
- Открытые вопросы (или «Нет»)

**Активные участники:** перечисление

**Итог:** 1-2 предложения"""

SYSTEM_FEEDBACK = """\
Ты — аналитик клиентского опыта и обратной связи.

Правила:
- Отвечай строго на русском языке
- Указывай приоритет: Высокий / Средний / Низкий
- Не придумывай информацию

Формат ответа:

**Вопросы пользователей:**
- [Приоритет] Вопрос — кто задал

**Проблемы и жалобы:**
- [Приоритет] Проблема — описание

**Предложения и идеи:**
- Предложение — кто предложил

**Общее настроение:** позитивное / нейтральное / негативное"""

SYSTEM_REPORT = """\
Ты — бизнес-аналитик. Проанализируй переписку и составь подробный отчёт на русском языке.

Используй строго следующую структуру:

## Обзор
Краткая характеристика активности за период (2-3 предложения).

## Ключевые темы
- Тема — суть обсуждения

## Задачи
- Задача — ответственный — статус (выполнено / в работе / не начато / обсуждается)

## Проблемы
- Проблема — описание — влияние

## Принятые решения
- Решение — контекст

## Рекомендации
- Действие — приоритет (высокий / средний / низкий)

Если раздел пуст, напиши «Не выявлено». Не придумывай информацию."""

SYSTEM_REDUCE = """\
Ты — эксперт по объединению аналитических отчётов. Отвечай на русском языке.
Объедини частичные отчёты в один связный: убери дубликаты, сохрани детали, выстрой хронологически.
Используй ту же структуру (## Обзор, ## Ключевые темы, ## Задачи, ## Проблемы, ## Принятые решения, ## Рекомендации)."""


# --- Chunking ---

def chunk_messages(messages: List[Dict], max_chars: int) -> List[str]:
    """Разбивает сообщения на чанки по max_chars, не разрезая сообщения."""
    chunks: List[str] = []
    current_lines: List[str] = []
    current_len = 0
    current_day = None

    for m in messages:
        day = datetime.fromtimestamp(m["ts"]).strftime("%d.%m.%Y")
        time_str = datetime.fromtimestamp(m["ts"]).strftime("%H:%M")
        line = f"[{time_str}] {m['username']}: {m['text'] or ''}"

        header = ""
        if day != current_day:
            current_day = day
            header = f"\n--- {day} ---\n"

        entry = header + line
        entry_len = len(entry) + 1

        if current_len + entry_len > max_chars and current_lines:
            chunks.append("\n".join(current_lines))
            current_lines = []
            current_len = 0
            if header:
                current_lines.append(entry)
                current_len = entry_len
            else:
                day_header = f"\n--- {day} (продолжение) ---\n"
                current_lines.append(day_header + line)
                current_len = len(day_header) + len(line) + 1
        else:
            current_lines.append(entry)
            current_len += entry_len

    if current_lines:
        chunks.append("\n".join(current_lines))
    return chunks


# --- OpenAI ---

_openai_sem = asyncio.Semaphore(10)


async def call_openai(system_prompt: str, user_prompt: str, max_tokens: int = 1500) -> str:
    async with _openai_sem:
        try:
            response = await openai_client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
                temperature=0.5,
            )
            if not response.choices:
                logger.warning("OpenAI вернул пустой ответ")
                return "AI не вернул ответ. Попробуйте позже."
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error("Ошибка OpenAI: %s", e)
            return "Ошибка при обращении к AI. Попробуйте позже."


async def summarize_chat(
    messages: List[Dict], chat_title: str, system_prompt: str, task_description: str
) -> str:
    """Map-reduce суммаризация для любого объёма сообщений."""
    count = len(messages)
    chunks = chunk_messages(messages, MAX_MESSAGE_CHARS)

    if len(chunks) == 1:
        prompt = (
            f"{task_description}\n"
            f"Чат: «{chat_title}», {count} сообщений.\n\n"
            f"{chunks[0]}"
        )
        return await call_openai(system_prompt, prompt)

    logger.info("Map-reduce «%s»: %d сообщений → %d чанков", chat_title, count, len(chunks))

    map_tasks = [
        call_openai(
            system_prompt,
            f"{task_description}\nЧат: «{chat_title}», часть {i+1}/{len(chunks)} ({count} сообщ.).\n\n{chunk}",
        )
        for i, chunk in enumerate(chunks)
    ]
    partial = await asyncio.gather(*map_tasks)

    sep = "\n\n" + "=" * 40 + "\n\n"
    merged = sep.join(f"Часть {i+1}:\n{r}" for i, r in enumerate(partial))

    return await call_openai(
        SYSTEM_REDUCE,
        f"Объедини {len(chunks)} отчётов по чату «{chat_title}» ({count} сообщ.):\n\n{merged}",
        max_tokens=2500,
    )
