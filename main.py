import os
import sys
import asyncio
import logging
from datetime import datetime
import zoneinfo
from dotenv import load_dotenv
load_dotenv()

import calendar
from datetime import timedelta, timezone
from aiogram import Bot, Dispatcher
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import database as db
from excel_reporter import create_monthly_excel_report, create_weekly_excel_report, get_reward_details
from handlers import router

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    sys.exit("XATOLIK: .env faylida BOT_TOKEN topilmadi!")

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5
logging.basicConfig(level=logging.INFO)


# 1. Aniq vaqtli (Challenge) eslatmalari (Har daqiqada tekshiriladi)
async def check_challenge_notifications(bot: Bot):
    current_time = datetime.now(TASHKENT_TZ).strftime("%H:%M")
    challenges = await db.get_active_challenges_by_time(current_time)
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

async def check_habit_graduations(bot: Bot):
    """Har kuni kechki soat 21:55 da muddati to'lgan odatlarni aniqlab, tantanali yakuniy hisobot yuboradi"""
    graduating_habits = await db.get_graduating_habits()
    for h in graduating_habits:
        try:
            user_id = h["user_id"]
            stats = await db.get_habit_lifetime_stats(h["id"], user_id)
            completed = stats["completed_count"] if stats else 0
            expected = db.get_habit_expected_target(h)
            percent = min(100.0, round((completed / expected) * 100, 1)) if expected > 0 else 0.0
            reward_msg = get_reward_details(percent)
            
            icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
            text = (
                f"🏆 **MAQSAD MUDDATI YAKUNLANDI!**\n\n"
                f"{icon} **Odat:** {h['title']}\n"
                f"⏳ **Rejalashtirilgan muddat:** {h['target_days']} kun\n"
                f"🎯 **Kutilgan reja:** {expected} marta\n"
                f"✅ **Haqiqiy bajarildi:** {completed} marta\n"
                f"📈 **Yakuniy samaradorlik:** {percent}%\n\n"
                f"{reward_msg}\n\n"
                f"👇 Ushbu odatni yana yangi muddatga davom ettirasizmi yoki muvaffaqiyatli yakunlab arxivlaysizmi?"
            )
            
            kb_grad = kb.make_graduation_keyboard(h["id"], h["target_days"] or 30)
            await bot.send_message(chat_id=user_id, text=text, reply_markup=kb_grad, parse_mode="Markdown")
            await db.mark_habit_graduated(h["id"])
        except Exception as e:
            logging.error(f"Graduation check error for habit {h['id']}: {e}")

async def send_weekly_reports(bot: Bot):
    """Har yakshanba soat 22:00 da foydalanuvchilarga haftalik korrelyatsiya hisobotini yuboradi"""
    now = datetime.now(TASHKENT_TZ)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    week_label = f"{start_date} - {end_date}"

    users = await db.get_all_users()
    for u in users:
        try:
            weekly_data = await db.get_weekly_correlation_data(u["user_id"], start_date, end_date)
            if not weekly_data["habits"] and not weekly_data["moods"]:
                continue

            excel_path, overall_percent = create_weekly_excel_report(u["user_id"], week_label, weekly_data)
            reward_msg = get_reward_details(overall_percent)
            
            top_mood = "Aniqlanmadi"
            if weekly_data["moods"]:
                top_m_key = max(weekly_data["moods"], key=weekly_data["moods"].get)
                mood_titles = {
                    "mood_high": "⚡ Yuqori energiya",
                    "mood_focus": "🎯 Fokuslangan",
                    "mood_neutral": "😐 Oddiy",
                    "mood_fatigued": "😴 Charchagan",
                    "mood_low": "😔 Tushkun"
                }
                top_mood = mood_titles.get(top_m_key, top_m_key)

            caption = (
                f"📊 **Haftalik tahlil va korrelyatsiya hisoboti ({week_label}):**\n\n"
                f"{reward_msg}\n\n"
                f"🧠 **Haftaning ustun kayfiyati:** {top_mood}\n"
                f"📈 **Odatlar samaradorligi:** {overall_percent}%\n\n"
                f"📎 *Barcha ko‘rsatkichlar quyidagi Excel faylda keltirilgan.*"
            )

            file = FSInputFile(excel_path, filename=f"Haftalik_Hisobot_{end_date}.xlsx")
            await bot.send_document(
                chat_id=u["user_id"],
                document=file,
                caption=caption,
                parse_mode="Markdown"
            )
        except Exception as e:
            logging.error(f"Haftalik hisobot xatosi (User {u['user_id']}): {e}")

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
            excel_path, overall_percent = create_monthly_excel_report(u["user_id"], month_name, habits_data, days_in_month=num_days)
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
    
    scheduler = AsyncIOScheduler(timezone=TZ_GMT5)
    
    # Har daqiqada Challenge vaqtlarini tekshirish
    scheduler.add_job(check_challenge_notifications, "cron", second=0, args=[bot])
    
    # Har kuni kechki soat 21:55 da muddati to'lgan odatlarni tekshirish va tantanali hisobot yuborish
    scheduler.add_job(check_habit_graduations, "cron", hour=21, minute=55, args=[bot])

    # Har kuni kechki soat 22:00 da bajarilmagan skillarni so'rash
    scheduler.add_job(send_evening_skill_check, "cron", hour=22, minute=0, args=[bot])

    # Har yakshanba soat 22:00 da haftalik korrelyatsiya hisoboti
    scheduler.add_job(send_weekly_reports, "cron", day_of_week="sun", hour=22, minute=0, args=[bot])

    # Har oyning 1-sanasida ertalab soat 09:00 da oylik hisobot va natijalarni yuborish
    scheduler.add_job(send_monthly_reports, "cron", day=1, hour=9, minute=0, args=[bot])
    
    scheduler.start()
    
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())