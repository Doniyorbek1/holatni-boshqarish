import os
import sys
import asyncio
import logging
from datetime import datetime
import zoneinfo
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import aiosqlite

import database as db
from handlers import router

# 1. .env faylidan o'zgaruvchilarni xotiraga yuklash
load_dotenv()

# 2. Tokenni xavfsiz olish
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Agar token topilmasa, bot ishga tushmaydi va xatolik beradi
if not BOT_TOKEN:
    sys.exit("XATOLIK: .env faylida BOT_TOKEN topilmadi! Iltimos, .env faylini to'g'ri sozlang.")

TASHKENT_TZ = zoneinfo.ZoneInfo("Asia/Tashkent")
logging.basicConfig(level=logging.INFO)


async def check_challenge_notifications(bot: Bot):
    current_time = datetime.now(TASHKENT_TZ).strftime("%H:%M")
    async with aiosqlite.connect(db.DB_NAME) as conn:
        conn.row_factory = aiosqlite.Row
        cursor = await conn.execute(
            "SELECT * FROM habits WHERE habit_type = 'challenge' AND check_in_time = ? AND is_active = 1",
            (current_time,)
        )
        challenges = await cursor.fetchall()
        for ch in challenges:
            try:
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                kb = InlineKeyboardMarkup(
                    inline_keyboard=[[
                        InlineKeyboardButton(text="✅ Ha, bajardim", callback_data=f"check_{ch['id']}_1"),
                        InlineKeyboardButton(text="❌ Yo'q / Kechikdim", callback_data=f"check_{ch['id']}_0")
                    ]]
                )
                await bot.send_message(
                    chat_id=ch["user_id"],
                    text=f"⏰ **Vaqt bo'ldi!**\n\n📌 *{ch['title']}* vazifasini bajardingizmi?",
                    reply_markup=kb,
                    parse_mode="Markdown"
                )
            except Exception as e:
                logging.error(f"Xatolik (User: {ch['user_id']}): {e}")


async def send_evening_wrapup(bot: Bot):
    async with aiosqlite.connect(db.DB_NAME) as conn:
        conn.row_factory = aiosqlite.Row
        cursor = await conn.execute("SELECT DISTINCT user_id FROM users")
        users = await cursor.fetchall()
        for u in users:
            try:
                await bot.send_message(
                    chat_id=u["user_id"],
                    text="🌙 **Xayrli oqshom!**\nKun yakunlandi. Bugungi vazifalarni belgilash uchun '🌙 Kunlik hisobot (Check-in)' tugmasini bosing."
                )
            except Exception as e:
                logging.error(f"Kechki eslatmada xatolik: {e}")


async def main():
    await db.init_db()
    
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    
    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    scheduler.add_job(check_challenge_notifications, "cron", second=0, args=[bot])
    scheduler.add_job(send_evening_wrapup, "cron", hour=21, minute=0, args=[bot])
    scheduler.start()
    
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())