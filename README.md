# 🤖 Telegram Chat Analytics Bot

Бот для аналитики групповых чатов: собирает сообщения, генерирует Excel-отчёты с фото и AI-анализ в Word через OpenAI.

## Что делает

- Молча собирает все сообщения из групп (текст, фото, видео, документы)
- Генерирует Excel с изображениями + AI-отчёт в Word
- Автоматические отчёты (ежедневно 21:00, еженедельно пятница 21:00)
- Управление админами через БД (role-based: super_admin, admin, viewer)
- Защита от злоупотреблений (rate limiting, audit log, alerts)

## Команды

| Команда | Что делает |
|---------|-----------|
| `/mychats` | Управление чатами |
| `/summary` | Саммари за 24ч |
| `/export 7` | Excel за 7 дней |
| `/report` | AI-отчёт (Excel + Word) |
| `/stats` | Статистика |
| `/add_admin 123 admin` | Добавить админа (только super_admin) |
| `/remove_admin 123` | Удалить админа |
| `/list_admins` | Список админов |

## Установка

### 1. Подготовка

- Создайте бота у [@BotFather](https://t.me/BotFather) → получите токен
- Получите API ключ: [OpenRouter](https://openrouter.ai/keys) или [OpenAI](https://platform.openai.com/api-keys)
- Узнайте свой Telegram ID у [@userinfobot](https://t.me/userinfobot)

### 2. Локально (Docker)

```bash
git clone https://gitlab.com/ata.ahunzhanov/feedback-bot.git
cd feedback-bot
cp .env.example .env
nano .env  # Установите TELEGRAM_BOT_TOKEN, OPENROUTER_API_KEY, SUPER_ADMIN_ID
docker-compose up -d --build
```

### 3. На сервере (Production)

```bash
# На сервере
git clone https://gitlab.com/ata.ahunzhanov/feedback-bot.git
cd feedback-bot

# Настройте .env
cp .env.example .env
nano .env  # Установите токены

# Запуск через systemd
sudo nano /etc/systemd/system/telegram-bot.service
```

**Содержимое `telegram-bot.service`:**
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

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable telegram-bot
sudo systemctl start telegram-bot
sudo systemctl status telegram-bot  # Проверка
```

**Или через Docker:**
```bash
docker-compose up -d --build
docker-compose logs -f bot  # Логи
```

## Конфигурация (.env)

Обязательные:
```bash
TELEGRAM_BOT_TOKEN=your_bot_token
OPENROUTER_API_KEY=your_api_key
SUPER_ADMIN_ID=your_telegram_id
```

Опциональные (для импорта истории):
```bash
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
```

## Безопасность

- `.env` не в git (.gitignore)
- Админы в БД, не в коде
- Rate limiting: 5 команд/минуту
- Audit log всех действий
- Telegram-алерты при попытках несанкционированного доступа

**Security Checklist:**
- [ ] `.env` содержит реальные токены (не плейсхолдеры)
- [ ] `SUPER_ADMIN_ID` установлен (ваш ID)
- [ ] `.env` не добавлен в git
- [ ] Docker image не содержит секретов (проверьте `.dockerignore`)

## Деплой на сервер

```bash
# 1. Push код в GitLab
git push origin master

# 2. На сервере (SSH)
ssh your-server
cd /path/to/bot
git pull
nano .env  # Проверьте токены!

# 3. Перезапуск
docker-compose down && docker-compose up -d --build
# Или
sudo systemctl restart telegram-bot

# 4. Проверка логов
docker-compose logs -f bot
# Или
sudo journalctl -u telegram-bot -f
```

## Использование

1. Добавьте бота в групповые чаты
2. Напишите боту в личку `/start`
3. Используйте `/mychats` для привязки чатов
4. Получайте отчёты через `/export`, `/report`, `/summary`

## Стек

- Python 3.11 (async/await)
- aiosqlite (WAL mode)
- OpenAI/OpenRouter API
- python-telegram-bot
- openpyxl + Pillow (Excel с фото)
- python-docx (Word отчёты)
- Telethon (импорт истории)

## Лицензия

MIT
