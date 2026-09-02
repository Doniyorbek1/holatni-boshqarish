import os
import sys
import asyncio
import logging
from datetime import datetime
import zoneinfo
from dotenv import load_dotenv

import calendar
from datetime import timedelta
from aiogram.types import FSInputFile
from excel_reporter import create_monthly_excel_report, get_reward_details

from aiogram import Bot, Dispatcher
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import aiosqlite

import database as db
from handlers import router

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    sys.exit("XATOLIK: .env faylida BOT_TOKEN topilmadi!")

TASHKENT_TZ = zoneinfo.ZoneInfo("Asia/Tashkent")
logging.basicConfig(level=logging.INFO)


# 1. Aniq vaqtli (Challenge) eslatmalari (Har daqiqada tekshiriladi)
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


# 2. Har kuni soat 22:00 da tasdiqlanmagan skillarni so'rash
async def send_evening_skill_check(bot: Bot):
    today = datetime.now(TASHKENT_TZ).strftime("%Y-%m-%d")
    unconfirmed_skills = await db.get_unconfirmed_skills_for_today(today)
    
    for h in unconfirmed_skills:
        try:
            kb_check = InlineKeyboardMarkup(
                inline_keyboard=[[
                    InlineKeyboardButton(text="✅ Bajardim", callback_data=f"check_{h['id']}_1"),
                    InlineKeyboardButton(text="❌ Bajarmadim", callback_data=f"check_{h['id']}_0")
                ]]
            )
            
            link_info = f"\n🔗 Resurs: {h['resource_url']}" if h["resource_url"] else ""
            await bot.send_message(
                chat_id=h["user_id"],
                text=(
                    f"🌙 **Kun yakuni (22:00) tekshiruvi:**\n\n"
                    f"🎯 **{h['title']}** ko‘nikmasi bo‘yicha bugun shug‘ullandingizmi?{link_info}"
                ),
                reply_markup=kb_check,
                parse_mode="Markdown"
            )
        except Exception as e:
            logging.error(f"Xabar yuborishda xatolik (User {h['user_id']}): {e}")

async def send_monthly_reports(bot: Bot):
    """Har oyning 1-sanasida o'tgan oy uchun Excel hisobot va medallar yuboradi"""
    now = datetime.now(TASHKENT_TZ)
    
    # O'tgan oyni aniqlash
    first_day_this_month = now.replace(day=1)
    last_day_prev_month = first_day_this_month - timedelta(days=1)
    year = last_day_prev_month.year
    month = last_day_prev_month.month
    
    start_date = f"{year}-{month:02d}-01"
    _, num_days = calendar.monthrange(year, month)
    end_date = f"{year}-{month:02d}-{num_days:02d}"
    month_name = f"{year} yil {calendar.month_name[month]}"

    users = await db.get_all_users()
    for u in users:
        try:
            habits_data = await db.get_monthly_habit_data(u["user_id"], start_date, end_date)
            if not habits_data:
                continue

            # Excel yaratish
            excel_path, overall_percent = create_monthly_excel_report(u["user_id"], month_name, habits_data)
            reward_msg = get_reward_details(overall_percent)
            
            caption = (
                f"🎉 **Yangi oy bilan! Oylik hisobot va taqdirlash:**\n\n"
                f"{reward_msg}\n\n"
                f"📎 *Barcha ko‘rsatkichlar va grafik tahlil quyidagi Excel faylda keltirilgan.*"
            )

            file = FSInputFile(excel_path, filename=f"Oylik_Hisobot_{month:02d}_{year}.xlsx")
            await bot.send_document(
                chat_id=u["user_id"],
                document=file,
                caption=caption,
                parse_mode="Markdown"
            )
        except Exception as e:
            logging.error(f"Oylik hisobot xatosi (User {u['user_id']}): {e}")

async def main():
    await db.init_db()
    
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    
    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    
    # Har daqiqada Challenge vaqtlarini tekshirish
    scheduler.add_job(check_challenge_notifications, "cron", second=0, args=[bot])
    
    # Har kuni kechki soat 22:00 da bajarilmagan skillarni so'rash
    scheduler.add_job(send_evening_skill_check, "cron", hour=22, minute=0, args=[bot])
    
    scheduler.start()
    
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())