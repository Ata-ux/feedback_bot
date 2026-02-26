#!/usr/bin/env python3
"""
Одноразовый скрипт авторизации Telethon.
Запустите: python auth.py
Введите номер телефона и код из Telegram.
Создаст файл data/user.session — больше запускать не нужно.
"""
import os
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv()

API_ID = os.getenv("TELEGRAM_API_ID")
API_HASH = os.getenv("TELEGRAM_API_HASH")

if not API_ID or not API_HASH:
    print("Ошибка: заполните TELEGRAM_API_ID и TELEGRAM_API_HASH в .env")
    print("Получить: https://my.telegram.org → API Development Tools")
    exit(1)

Path("data").mkdir(exist_ok=True)


async def main():
    client = TelegramClient("data/user", int(API_ID), API_HASH)
    await client.start()
    me = await client.get_me()
    print(f"\nАвторизация успешна: {me.first_name} (@{me.username})")
    print(f"Сессия сохранена: data/user.session")
    print("Теперь бот сможет импортировать историю через /import_history")
    await client.disconnect()


asyncio.run(main())
