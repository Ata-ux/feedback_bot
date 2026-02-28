<div align="center">

# 🤖 AI Telegram Analytics Bot

**Интеллектуальная аналитика групповых чатов с AI-отчётами**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Docker](https://img.shields.io/badge/docker-ready-brightgreen.svg)](https://www.docker.com/)

[Возможности](#-возможности) • [Установка](#-быстрая-установка) • [Команды](#-команды-бота) • [Безопасность](#-безопасность) • [Документация](#-документация)

</div>

---

Бот для групповых чатов Telegram, который молча собирает все сообщения (текст, фото, видео, документы, голосовые), создаёт детальные Excel-отчёты с изображениями и генерирует AI-анализ через OpenAI в Word-документах.

## ✨ Возможности

### 📊 Сбор и аналитика
- 🔄 **Автоматический сбор** всех сообщений из групповых чатов
- 📸 **Поддержка медиа**: текст, фото, видео, документы, голосовые, стикеры, GIF, геолокация
- 📈 **Excel-отчёты** с встроенными изображениями и метаданными
- 🤖 **AI-анализ** переписки через OpenAI с генерацией Word-документов
- ⏰ **Автоотчёты**: ежедневные (21:00) и еженедельные (пятница, 21:00)

### 🔐 Безопасность
- 👑 **Управление админами через БД** — динамическое добавление/удаление
- 🛡️ **Role-based access control**: super_admin, admin, viewer
- ⚠️ **Защита от злоупотреблений**: rate limiting (5 команд/мин)
- 📝 **Audit trail**: логирование всех действий + Telegram-уведомления
- 🔒 **Приватность**: бот молчит в группах, работает только в личке с админами

### 💼 Управление
- 🎛️ **Telegram-команды** для управления админами
- 📥 **Экспорт по запросу** за любой период (до 90 дней)
- 📊 **Статистика** активности по чатам
- 🔄 **Импорт истории** через Telethon User API (опционально)

## 📱 Команды бота

> Все команды работают **только в личных сообщениях** с ботом и **только для администраторов**.

### Основные команды

| Команда | Описание | Пример |
|---------|----------|--------|
| `/start` | 👋 Приветствие и справка | `/start` |
| `/mychats` | 📋 Управление чатами | `/mychats` |
| `/summary` | 📊 Саммари за 24 часа | `/summary` |
| `/export [days]` | 📥 Excel-отчёт за период | `/export 7` |
| `/report` | 📄 Полный AI-отчёт (Excel + Word) | `/report` |
| `/stats` | 📈 Статистика по чатам | `/stats` |

### Команды управления админами (только супер-админ)

| Команда | Описание | Пример |
|---------|----------|--------|
| `/add_admin <user_id> [role]` | ➕ Добавить админа | `/add_admin 123456789 admin` |
| `/remove_admin <user_id>` | ➖ Удалить админа | `/remove_admin 123456789` |
| `/list_admins` | 👥 Список всех админов | `/list_admins` |

**Роли:**
- `super_admin` 👑 — полный контроль, управление админами
- `admin` 🔧 — стандартные права (отчёты, экспорт)
- `viewer` 👁 — только просмотр статистики

## Как работает

```
Группы Telegram  →  Бот собирает ВСЕ сообщения  →  SQLite
                                                       ↓
Админ: /export  →  Excel (таблица + скриншоты в ячейках)
                                                       ↓
Админ: /report  →  Данные → OpenAI  →  Word-документ с аналитикой
                                                       ↓
Автоотчёт 21:00 →  Excel + Word + превью → всем админам
```

### Excel-файл
- Отдельная вкладка на каждый чат
- Колонки: №, Дата/Время, Пользователь, Тип, Медиа (фото встроены в ячейки), Сообщение
- Минимальный дизайн: Calibri, чередующиеся строки, закреплённые заголовки, авто-фильтр

### Word-отчёт
- Титульная страница с датой и периодом
- Содержание по чатам
- По каждому чату: обзор, ключевые темы, задачи со статусами, проблемы, решения, рекомендации

## 🚀 Быстрая установка

### Шаг 1: Подготовка

<table>
<tr>
<td width="50%">

**1️⃣ Создайте бота**
- Откройте [@BotFather](https://t.me/BotFather)
- Отправьте `/newbot`
- Скопируйте токен бота

</td>
<td width="50%">

**2️⃣ Получите API ключи**
- [OpenRouter API](https://openrouter.ai/keys) или [OpenAI](https://platform.openai.com/api-keys)
- Скопируйте API ключ

</td>
</tr>
<tr>
<td>

**3️⃣ Узнайте свой ID**
- Откройте [@userinfobot](https://t.me/userinfobot)
- Скопируйте ваш User ID

</td>
<td>

**4️⃣ (Опционально) Telethon API**
- [my.telegram.org](https://my.telegram.org/apps)
- Для импорта истории чатов

</td>
</tr>
</table>

### Шаг 2: Клонирование и настройка

```bash
# Клонируйте репозиторий
git clone https://gitlab.com/ata.ahunzhanov/feedback-bot.git
cd feedback-bot

# Скопируйте пример конфигурации
cp .env.example .env

# Отредактируйте .env (см. ниже)
nano .env
```

**Минимальная конфигурация `.env`:**

```bash
# Обязательные параметры
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
OPENROUTER_API_KEY=your_openrouter_api_key
SUPER_ADMIN_ID=your_telegram_user_id

# Опциональные (для импорта истории)
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
```

### Шаг 3: Запуск

<details>
<summary><b>🐳 Вариант A: Docker (рекомендуется)</b></summary>

```bash
# Запуск
docker-compose up -d --build

# Проверка логов
docker-compose logs -f bot

# Остановка
docker-compose down
```

**Преимущества:**
- ✅ Изолированное окружение
- ✅ Автоматический перезапуск
- ✅ Простое обновление

</details>

<details>
<summary><b>🐍 Вариант B: Python напрямую</b></summary>

```bash
# Установка зависимостей
pip install -r requirements.txt

# Запуск бота
python main.py
```

**Требования:**
- Python 3.11+
- SQLite 3

</details>

<details>
<summary><b>🖥️ Вариант C: Systemd service (production)</b></summary>

```bash
# Создайте systemd service
sudo nano /etc/systemd/system/telegram-bot.service
```

```ini
[Unit]
Description=Telegram Analytics Bot
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/feedback-bot
ExecStart=/usr/bin/python3 main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# Запуск и автозагрузка
sudo systemctl daemon-reload
sudo systemctl enable telegram-bot
sudo systemctl start telegram-bot

# Проверка статуса
sudo systemctl status telegram-bot

# Логи
sudo journalctl -u telegram-bot -f
```

</details>

### Шаг 4: Добавление бота в группы

1. Добавьте бота в нужные групповые чаты
2. Бот начнёт молча собирать все сообщения
3. Напишите боту в личку `/start`
4. Используйте `/mychats` для привязки чатов к вашему аккаунту

### Шаг 5: Добавление других админов

```bash
# В личке с ботом (только супер-админ)
/add_admin 123456789 admin        # Добавить админа
/add_admin 987654321 viewer       # Добавить наблюдателя
/list_admins                      # Посмотреть список
```

## Настройки (.env)

| Переменная | Обязательна | По умолчанию | Описание |
| :--- | :---: | :---: | :--- |
| `TELEGRAM_BOT_TOKEN` | Да | — | Токен бота от @BotFather |
| `OPENAI_API_KEY` | Да | — | API-ключ OpenAI |
| `ADMIN_USER_IDS` | Да | — | Telegram ID админов через запятую |
| `OPENAI_MODEL` | Нет | gpt-4.1-mini | Модель OpenAI |
| `DAILY_SUMMARY_HOUR` | Нет | 21 | Час ежедневного отчёта (0-23) |
| `WEEKLY_REPORT_DAY` | Нет | 4 | День недели (0=Пн, 4=Пт) |
| `WEEKLY_REPORT_HOUR` | Нет | 21 | Час недельного отчёта |
| `DB_PATH` | Нет | data/chat_messages.db | Путь к файлу БД |
| `DATA_RETENTION_DAYS` | Нет | 90 | Хранение сообщений (дни) |
| `MAX_MESSAGE_CHARS` | Нет | 30000 | Лимит контекста для OpenAI |

## Структура проекта

```
bot/
├── config.py          — конфигурация, env-переменные, валидация
├── database.py        — SQLite: singleton-соединение, CRUD, очистка
├── ai.py              — OpenAI: промпты, map-reduce суммаризация
├── media.py           — скачивание и сжатие фото из Telegram
├── excel_builder.py   — генерация Excel с изображениями
├── word_builder.py    — генерация Word-отчётов
├── handlers.py        — команды и обработчики Telegram
└── __main__.py        — точка входа, scheduler
main.py                — обёртка для запуска (python main.py)
```

## 🔐 Безопасность

### Архитектура безопасности

```
┌─────────────────────────────────────────────────────────┐
│                    УРОВНИ ЗАЩИТЫ                         │
├─────────────────────────────────────────────────────────┤
│ 1. Аутентификация    │ БД-based admin management       │
│                      │ Role-based access control       │
├──────────────────────┼─────────────────────────────────┤
│ 2. Авторизация       │ Проверка прав перед действием   │
│                      │ Super-admin для критичных команд│
├──────────────────────┼─────────────────────────────────┤
│ 3. Rate Limiting     │ 5 команд/минуту на пользователя │
│                      │ Защита от DoS                   │
├──────────────────────┼─────────────────────────────────┤
│ 4. Audit Trail       │ Логирование всех действий       │
│                      │ Telegram alerts супер-админу    │
├──────────────────────┼─────────────────────────────────┤
│ 5. Data Protection   │ .env не в git (.gitignore)      │
│                      │ Секреты только на сервере       │
└─────────────────────────────────────────────────────────┘
```

### ✅ Что защищено

- 🔒 **Секреты не в коде**: все токены и API ключи в `.env`
- 👤 **Динамические админы**: управление через БД, а не хардкод
- ⚠️ **Real-time мониторинг**: уведомления о попытках несанкционированного доступа
- 📊 **Audit log**: полная история действий каждого админа
- 🛡️ **Rate limiting**: защита от флуда и злоупотреблений
- 📁 **Docker secrets**: .dockerignore исключает чувствительные файлы

### 🔴 Best Practices

#### ❌ НЕ ДЕЛАЙТЕ:
```bash
# Плохо: хардкод токенов
TELEGRAM_BOT_TOKEN="123456:ABC..." # В коде

# Плохо: админы в коде
ADMINS = [123456789, 987654321]
```

#### ✅ ДЕЛАЙТЕ:
```bash
# Хорошо: секреты в .env (не в git)
TELEGRAM_BOT_TOKEN=your_token_here

# Хорошо: админы в БД
SUPER_ADMIN_ID=your_id_only
# Остальные через /add_admin
```

### 🚨 Что делать при компрометации

<details>
<summary><b>Если утёк Bot Token</b></summary>

1. Откройте [@BotFather](https://t.me/BotFather)
2. Отправьте `/mybots` → выберите бота → `API Token` → `Revoke current token`
3. Обновите `TELEGRAM_BOT_TOKEN` в `.env`
4. Перезапустите бота

</details>

<details>
<summary><b>Если утёк OpenRouter/OpenAI API Key</b></summary>

1. Откройте [OpenRouter](https://openrouter.ai/keys) или [OpenAI](https://platform.openai.com/api-keys)
2. Удалите скомпрометированный ключ
3. Создайте новый ключ
4. Обновите `OPENROUTER_API_KEY` в `.env`
5. Перезапустите бота

</details>

<details>
<summary><b>Если обнаружен несанкционированный доступ</b></summary>

1. Проверьте логи: `docker-compose logs bot | grep "unauthorized"`
2. Посмотрите список админов: `/list_admins`
3. Удалите подозрительных: `/remove_admin <user_id>`
4. Проверьте `action_log` в БД на подозрительную активность

```sql
sqlite3 data/chat_messages.db "SELECT * FROM action_log ORDER BY timestamp DESC LIMIT 100;"
```

</details>

### 📋 Security Checklist

Перед публикацией/деплоем:

- [ ] `.env` не добавлен в git (проверьте `.gitignore`)
- [ ] `.env.example` содержит только плейсхолдеры
- [ ] `SUPER_ADMIN_ID` установлен (только ваш ID)
- [ ] Bot Token и API keys уникальны (не тестовые)
- [ ] Файл `data/user.session` имеет права `600` (если используете импорт)
- [ ] Docker image не содержит секретов (проверьте `.dockerignore`)
- [ ] На production сервере обновлены все секреты
- [ ] Настроены Telegram-уведомления супер-админу

## 🛠 Технические детали

### Стек технологий

- **Python 3.11** — современный async/await
- **aiosqlite** — WAL-режим, singleton-соединение, индексы
- **AsyncOpenAI** — неблокирующие запросы с семафором (макс. 10 параллельных)
- **openpyxl + Pillow** — Excel со встроенными изображениями
- **python-docx** — Word-документы с форматированием
- **APScheduler** — cron-задачи для автоотчётов и очистки БД
- **python-telegram-bot** — асинхронный Telegram Bot API
- **Telethon** — User API для импорта истории (опционально)

### Архитектурные решения

- **Map-reduce суммаризация** для больших объёмов сообщений
- **Double-check locking pattern** для thread-safe singleton
- **Rate limiting** с in-memory cache и автоочисткой
- **Graceful shutdown** с корректным закрытием соединений
- **Docker**: non-root user, health checks, volume для данных

---

## 📚 Документация

### Дополнительные ресурсы

- 📖 [Telegram Bot API](https://core.telegram.org/bots/api)
- 🤖 [OpenRouter API Docs](https://openrouter.ai/docs)
- 🐍 [python-telegram-bot](https://docs.python-telegram-bot.org/)
- 📊 [Telethon Docs](https://docs.telethon.dev/)

### Структура проекта

<details>
<summary>Развернуть дерево файлов</summary>

```
telegram-summary-bot-final/
├── bot/
│   ├── __init__.py
│   ├── __main__.py          # Точка входа, scheduler
│   ├── config.py            # Конфигурация, env-переменные
│   ├── database.py          # SQLite: CRUD, миграции, admin management
│   ├── handlers.py          # Telegram handlers, команды
│   ├── ai.py                # OpenAI integration, промпты
│   ├── media.py             # Скачивание и обработка фото
│   ├── excel_builder.py     # Генерация Excel с изображениями
│   ├── word_builder.py      # Генерация Word-отчётов
│   └── history.py           # Telethon импорт истории
├── data/                    # SQLite БД и session файлы (в .gitignore)
├── .env                     # Секреты (в .gitignore)
├── .env.example             # Шаблон конфигурации
├── .dockerignore            # Исключения для Docker
├── .gitignore               # Исключения для git
├── docker-compose.yml       # Docker Compose конфигурация
├── Dockerfile               # Docker image definition
├── requirements.txt         # Python зависимости
├── main.py                  # Entry point (python main.py)
├── auth.py                  # Telethon авторизация (опционально)
└── README.md                # Эта документация
```

</details>

## 🤝 Contributing

Contributions welcome! Если нашли баг или хотите добавить функцию:

1. Fork репозиторий
2. Создайте feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit изменения (`git commit -m 'Add: AmazingFeature'`)
4. Push в branch (`git push origin feature/AmazingFeature`)
5. Откройте Pull Request

## 📄 Лицензия

MIT License - см. файл [LICENSE](LICENSE)

## 🙏 Благодарности

- [OpenAI](https://openai.com/) за GPT API
- [OpenRouter](https://openrouter.ai/) за мультимодельный AI gateway
- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) за отличную библиотеку
- [Telethon](https://github.com/LonamiWebs/Telethon) за User API

---

<div align="center">

**Made with ❤️ and 🤖 Claude Code**

[⬆ Вернуться наверх](#-ai-telegram-analytics-bot)

</div>
