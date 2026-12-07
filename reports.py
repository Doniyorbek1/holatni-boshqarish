"""
Haftalik va oylik hisobotlarni tayyorlash (scheduler, foydalanuvchi va admin tugmalari uchun yagona joy).
Avval bu kod main.py va handlers.py da 6 marta deyarli bir xil takrorlangan edi.
"""
import calendar
from collections import Counter
from datetime import datetime, timedelta

from aiogram.types import BufferedInputFile

import database as db
from excel_reporter import create_monthly_excel_report, create_weekly_excel_report, get_reward_details
from insights import build_insights, MOOD_TITLES

UZ_MONTHS = [
    "", "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
    "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"
]


async def build_monthly_report(user_id: int, year: int, month: int, header: str):
    """
    Oylik Excel hisobot va HTML caption tayyorlaydi.
    Ma'lumot bo'lmasa None qaytaradi, aks holda (BufferedInputFile, caption).
    """
    _, num_days = calendar.monthrange(year, month)
    start_date = f"{year}-{month:02d}-01"
    end_date = f"{year}-{month:02d}-{num_days:02d}"
    month_name = f"{year} yil {UZ_MONTHS[month]}"

    habits_data = await db.get_monthly_habit_data(user_id, start_date, end_date)
    if not habits_data:
        return None

    excel_bytes, overall_percent = create_monthly_excel_report(
        user_id, month_name, habits_data, days_in_month=num_days,
        period_start=start_date, period_end=end_date
    )
    caption = (
        f"{header}\n\n"
        f"{get_reward_details(overall_percent)}\n\n"
        f"📎 <i>Barcha ko‘rsatkichlar va diagramma quyidagi Excel faylda.</i>"
    )
    file = BufferedInputFile(excel_bytes, filename=f"Oylik_Hisobot_{month:02d}_{year}.xlsx")
    return file, caption


async def build_weekly_report(user_id: int, now: datetime, header: str, skip_empty: bool = True):
    """
    Oxirgi 7 kunlik (bugun bilan) Excel hisobot, HTML caption va tahlil matnini tayyorlaydi.
    skip_empty=True bo'lsa va ma'lumot bo'lmasa None qaytaradi, aks holda (fayl, caption, tahlil yoki None).
    Hujjat caption'i 1024 belgi bilan cheklangani uchun tahlil alohida xabar sifatida yuboriladi.
    """
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    week_label = f"{start_date} - {end_date}"

    weekly_data = await db.get_weekly_correlation_data(user_id, start_date, end_date)
    insights_text, days = await build_insights(user_id, start_date, end_date, show_overall=False)
    # Kayfiyat taqsimoti: bosishlar soni emas, har kunning yakuniy kayfiyati bo'yicha KUNLAR soni
    weekly_data["moods"] = dict(Counter(x["mood"] for x in days if x["mood"]))
    weekly_data["daily"] = days
    if skip_empty and not weekly_data["habits"] and not weekly_data["moods"]:
        return None

    excel_bytes, overall_percent = create_weekly_excel_report(
        user_id, week_label, weekly_data, period_start=start_date, period_end=end_date
    )

    top_mood = "Aniqlanmadi"
    if weekly_data["moods"]:
        top_key = max(weekly_data["moods"], key=weekly_data["moods"].get)
        top_mood = MOOD_TITLES.get(top_key, top_key)

    caption = (
        f"{header} ({week_label}):\n\n"
        f"{get_reward_details(overall_percent)}\n\n"
        f"🧠 <b>Haftaning ustun kayfiyati:</b> {top_mood}\n"
        f"📈 <b>Odatlar samaradorligi:</b> {overall_percent}%\n\n"
        f"📎 <i>Barcha ko‘rsatkichlar quyidagi Excel faylda.</i>"
    )
    file = BufferedInputFile(excel_bytes, filename=f"Haftalik_Hisobot_{end_date}.xlsx")
    if insights_text:
        insights_text = f"🧠 <b>Haftalik tahlil ({week_label})</b>\n\n{insights_text}"
    return file, caption, insights_text
