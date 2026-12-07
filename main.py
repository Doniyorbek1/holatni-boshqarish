import os
import sys
import html
import asyncio
import logging
from datetime import datetime, timedelta, timezone
import zoneinfo
from dotenv import load_dotenv
load_dotenv()

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramRetryAfter, TelegramForbiddenError, TelegramBadRequest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import database as db
import keyboards as kb
from excel_reporter import get_reward_details
from reports import build_monthly_report, build_weekly_report
from handlers import router, MAX_SNOOZES_PER_DAY, complete_focus_session
from challenges import group_router, send_challenge_summaries
import admin as adm

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    sys.exit("XATOLIK: .env faylida BOT_TOKEN topilmadi!")

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")

# Telegram cheklovi ~30 xabar/soniya. Ommaviy yuborishda xabarlar orasida kichik pauza qilamiz.
SEND_DELAY = 0.05


async def safe_send(send_coro_factory, user_id: int) -> bool:
    """
    Xabarni xavfsiz yuboradi:
    - TelegramRetryAfter bo'lsa kutib, 1 marta qayta urinadi;
    - foydalanuvchi botni bloklagan bo'lsa (Forbidden) ogohlantirish yozadi;
    - boshqa xatolarni to'liq traceback bilan logga yozadi (jim yutib yubormaydi).
    Muvaffaqiyatli yoki qayta urinish befoyda bo'lsa True, vaqtinchalik xato bo'lsa False qaytaradi.
    """
    for attempt in range(2):
        try:
            await send_coro_factory()
            await asyncio.sleep(SEND_DELAY)
            return True
        except TelegramRetryAfter as e:
            log.warning("Flood limit: %s soniya kutamiz (user %s)", e.retry_after, user_id)
            await asyncio.sleep(e.retry_after)
        except TelegramForbiddenError:
            log.warning("User %s botni bloklagan, xabar yuborilmadi", user_id)
            await db.mark_user_blocked(user_id)
            return True
        except Exception:
            log.exception("Xabar yuborishda xatolik (user %s)", user_id)
            return False
    return False


# 1. Aniq vaqtli (Challenge) eslatmalari (Har daqiqada tekshiriladi)
async def check_challenge_notifications(bot: Bot):
    now = datetime.now(TASHKENT_TZ)
    current_time = now.strftime("%H:%M")
    today_str = now.date().isoformat()
    challenges = await db.get_active_challenges_by_time(current_time)
    for ch in challenges:
        text = f"⏰ <b>Vaqt bo'ldi!</b>\n\n📌 <i>{html.escape(ch['title'])}</i> vazifasini bajardingizmi?"
        markup = kb.make_check_kb(ch["id"], today_str, "✅ Ha, bajardim", "❌ Yo'q / Kechikdim", snooze=True)
        await safe_send(
            lambda: bot.send_message(chat_id=ch["user_id"], text=text, reply_markup=markup, parse_mode="HTML"),
            ch["user_id"]
        )


# 1.0 Kechiktirilgan ("30 daqiqadan keyin") eslatmalar
async def send_snoozed_reminders(bot: Bot):
    now_str = datetime.now(TASHKENT_TZ).strftime("%Y-%m-%d %H:%M")
    for r in await db.pop_due_reminders(now_str):
        can_snooze = await db.count_reminders(r["habit_id"], r["log_date"]) < MAX_SNOOZES_PER_DAY
        text = f"⏰ <b>Eslatma (kechiktirilgan)</b>\n\n📌 <i>{html.escape(r['title'])}</i> vazifasini bajardingizmi?"
        markup = kb.make_check_kb(r["habit_id"], r["log_date"], "✅ Ha, bajardim", "❌ Yo'q / Kechikdim", snooze=can_snooze)
        await safe_send(
            lambda: bot.send_message(chat_id=r["user_id"], text=text, reply_markup=markup, parse_mode="HTML"),
            r["user_id"]
        )


# 1.05 Zaxira: bot qayta ishga tushgan bo'lsa, muddati o'tgan fokus sessiyalarini yakunlash
async def finish_overdue_focus(bot: Bot):
    # 1 daqiqa kechikish bilan — odatda sessiyani aniq vaqtda asyncio taymer yakunlaydi
    limit = (datetime.now(TASHKENT_TZ) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
    for session in await db.get_overdue_focus(limit):
        await complete_focus_session(bot, session["id"])


# 1.1 Ertalabki kayfiyat so'rovi (har daqiqada: kimning vaqti kelgan bo'lsa)
async def send_morning_prompts(bot: Bot):
    now = datetime.now(TASHKENT_TZ)
    user_ids = await db.get_users_for_morning_prompt(now.strftime("%H:%M"), now.date().isoformat())
    text = (
        "🌅 <b>Xayrli tong!</b>\n\n"
        "Bugun energiyangiz va kayfiyatingiz qanday? Javobingizga qarab bugungi rejani moslab beraman 👇"
    )
    for uid in user_ids:
        await safe_send(
            lambda: bot.send_message(chat_id=uid, text=text, reply_markup=kb.mood_keyboard, parse_mode="HTML"),
            uid
        )


# 2. Har kuni soat 22:00 da tasdiqlanmagan skillarni so'rash
async def send_evening_skill_check(bot: Bot):
    today = datetime.now(TASHKENT_TZ).strftime("%Y-%m-%d")
    unconfirmed_skills = await db.get_unconfirmed_skills_for_today(today)

    for h in unconfirmed_skills:
        link_info = f"\n🔗 Resurs: {html.escape(h['resource_url'])}" if h["resource_url"] else ""
        text = (
            f"🌙 <b>Kun yakuni (22:00) tekshiruvi:</b>\n\n"
            f"🎯 <b>{html.escape(h['title'])}</b> ko‘nikmasi bo‘yicha bugun shug‘ullandingizmi?{link_info}"
        )
        markup = kb.make_check_kb(h["id"], today)
        await safe_send(
            lambda: bot.send_message(chat_id=h["user_id"], text=text, reply_markup=markup, parse_mode="HTML"),
            h["user_id"]
        )


async def apply_auto_freezes(bot: Bot):
    """
    Har kuni 00:05 da: kecha rejadagi odat qoldirilgan bo'lsa va uning streak'i yetarlicha uzun bo'lsa,
    oyning muzlatish limiti doirasida kechagi kunni avtomatik muzlatadi va foydalanuvchiga xabar beradi.
    """
    today = datetime.now(TASHKENT_TZ).date()
    yesterday = today - timedelta(days=1)
    for uid in await db.get_user_ids_with_active_habits():
        try:
            if yesterday in await db.get_freeze_dates(uid):
                continue
            if await db.count_freezes_in_month(uid, yesterday.year, yesterday.month) >= db.FREEZES_PER_MONTH:
                continue
            missed = [h for h, status in await db.get_due_for_date(uid, yesterday.isoformat()) if status not in (1, 2)]
            protect = []
            for h in missed:
                streak_before = await db.get_habit_streak(h["id"], as_of=yesterday - timedelta(days=1))
                if streak_before >= db.MIN_STREAK_TO_PROTECT:
                    protect.append((h, streak_before))
            if not protect:
                continue
            await db.add_freeze_day(uid, yesterday.isoformat(), is_auto=True)
            saved = "\n".join(f"• {html.escape(h['title'])} — 🔥 {s} kun" for h, s in protect)
            text = (
                f"❄️ <b>Streak muzlatildi!</b>\n\n"
                f"Kecha ({yesterday.strftime('%d.%m')}) ba'zi odatlar bajarilmadi, lekin zanjiringiz saqlab qolindi:\n"
                f"{saved}\n\n"
                f"<i>Bu oy uchun muzlatish ishlatildi. Bugun davom ettiring — kuch bo‘lmasa 🟡 mikro versiyani bajaring!</i>"
            )
            await safe_send(lambda: bot.send_message(chat_id=uid, text=text, parse_mode="HTML"), uid)
        except Exception:
            log.exception("Avtomatik muzlatish xatosi (user %s)", uid)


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
                f"🏆 <b>MAQSAD MUDDATI YAKUNLANDI!</b>\n\n"
                f"{icon} <b>Odat:</b> {html.escape(h['title'])}\n"
                f"⏳ <b>Rejalashtirilgan muddat:</b> {h['target_days']} kun\n"
                f"🎯 <b>Kutilgan reja:</b> {expected} marta\n"
                f"✅ <b>Haqiqiy bajarildi:</b> {completed} marta\n"
                f"📈 <b>Yakuniy samaradorlik:</b> {percent}%\n\n"
                f"{reward_msg}\n\n"
                f"👇 Ushbu odatni yana yangi muddatga davom ettirasizmi yoki muvaffaqiyatli yakunlab arxivlaysizmi?"
            )
            kb_grad = kb.make_graduation_keyboard(h["id"], h["target_days"] or 30)
            delivered = await safe_send(
                lambda: bot.send_message(chat_id=user_id, text=text, reply_markup=kb_grad, parse_mode="HTML"),
                user_id
            )
            # Faqat yuborilganda (yoki user botni bloklaganda) belgilaymiz — vaqtinchalik xatoda ertaga qayta urinadi
            if delivered:
                await db.mark_habit_graduated(h["id"])
        except Exception:
            log.exception("Graduation check error for habit %s", h["id"])


async def send_weekly_reports(bot: Bot):
    """Har yakshanba soat 22:00 da foydalanuvchilarga haftalik korrelyatsiya hisobotini yuboradi"""
    now = datetime.now(TASHKENT_TZ)
    users = await db.get_all_users()
    for u in users:
        try:
            result = await build_weekly_report(u["user_id"], now, "📊 <b>Haftalik tahlil va korrelyatsiya hisoboti</b>")
            if not result:
                continue
            file, caption, insights_text = result
            if insights_text:
                await safe_send(
                    lambda: bot.send_message(chat_id=u["user_id"], text=insights_text, parse_mode="HTML"),
                    u["user_id"]
                )
            await safe_send(
                lambda: bot.send_document(chat_id=u["user_id"], document=file, caption=caption, parse_mode="HTML"),
                u["user_id"]
            )
        except Exception:
            log.exception("Haftalik hisobot xatosi (User %s)", u["user_id"])


async def send_monthly_reports(bot: Bot):
    """Har oyning 1-sanasida o'tgan oy uchun Excel hisobot va medallar yuboradi"""
    now = datetime.now(TASHKENT_TZ)
    last_day_prev_month = now.replace(day=1) - timedelta(days=1)
    year, month = last_day_prev_month.year, last_day_prev_month.month

    users = await db.get_all_users()
    for u in users:
        try:
            result = await build_monthly_report(u["user_id"], year, month,
                                                "🎉 <b>Yangi oy bilan! Oylik hisobot va taqdirlash:</b>")
            if not result:
                continue
            file, caption = result
            await safe_send(
                lambda: bot.send_document(chat_id=u["user_id"], document=file, caption=caption, parse_mode="HTML"),
                u["user_id"]
            )
        except Exception:
            log.exception("Oylik hisobot xatosi (User %s)", u["user_id"])


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.update.outer_middleware(adm.activity_middleware)  # analitika: kim qachon faol bo'lgani (kuniga 1 yozuv)
    dp.include_router(router)        # shaxsiy chat (challenge va admin router'lari ichida)
    dp.include_router(group_router)  # Telegram guruhlari: challenge'ni ulash
    return dp


async def main():
    await db.init_db()
    await adm.ensure_seeded()  # kayfiyat maslahatlari va odat shablonlari (birinchi ishga tushishda)

    bot = Bot(token=BOT_TOKEN)
    adm.install_error_alerts(bot)  # ERROR loglari adminga Telegram orqali
    dp = build_dispatcher()

    scheduler = AsyncIOScheduler(
        timezone=TZ_GMT5,
        # Bot qisqa muddat band/sekin bo'lsa ham vazifa o'tkazib yuborilmasin, lekin ikki marta ishlamasin
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 50},
    )

    # Har daqiqada Challenge vaqtlarini tekshirish
    scheduler.add_job(check_challenge_notifications, "cron", second=0, args=[bot])

    # Har daqiqada muddati o'tgan fokus sessiyalarini yakunlash (restartdan keyin)
    scheduler.add_job(finish_overdue_focus, "cron", second=30, args=[bot])

    # Har daqiqada kechiktirilgan eslatmalarni yuborish
    scheduler.add_job(send_snoozed_reminders, "cron", second=0, args=[bot])

    # Har daqiqada ertalabki kayfiyat so'rovi vaqti kelgan foydalanuvchilarni tekshirish
    scheduler.add_job(send_morning_prompts, "cron", second=0, args=[bot])

    # Har kuni 00:05 da kecha qoldirilgan odatlar uchun avtomatik streak muzlatish
    scheduler.add_job(apply_auto_freezes, "cron", hour=0, minute=5, args=[bot], misfire_grace_time=6 * 3600)

    # Har kuni kechki soat 21:55 da muddati to'lgan odatlarni tekshirish va tantanali hisobot yuborish
    scheduler.add_job(check_habit_graduations, "cron", hour=21, minute=55, args=[bot], misfire_grace_time=3600)

    # Har kuni kechki soat 22:00 da bajarilmagan skillarni so'rash
    scheduler.add_job(send_evening_skill_check, "cron", hour=22, minute=0, args=[bot], misfire_grace_time=1800)

    # Har kuni 22:30 da guruh challenge'lari: kunlik natija (guruhga yoki shaxsan) va oxirgi kuni yakuniy natija
    scheduler.add_job(send_challenge_summaries, "cron", hour=22, minute=30, args=[bot], misfire_grace_time=2 * 3600)

    # Har yakshanba 21:00 da adminlarga haftalik analitika hisoboti
    scheduler.add_job(adm.send_admin_weekly_report, "cron", day_of_week="sun", hour=21, minute=0, args=[bot], misfire_grace_time=6 * 3600)

    # Har yakshanba soat 22:00 da haftalik korrelyatsiya hisoboti
    scheduler.add_job(send_weekly_reports, "cron", day_of_week="sun", hour=22, minute=0, args=[bot], misfire_grace_time=3600)

    # Har oyning 1-sanasida ertalab soat 09:00 da oylik hisobot va natijalarni yuborish
    scheduler.add_job(send_monthly_reports, "cron", day=1, hour=9, minute=0, args=[bot], misfire_grace_time=6 * 3600)

    scheduler.start()

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
