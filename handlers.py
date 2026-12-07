import os
import re
import asyncio
import logging
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta
import calendar
import html
import zoneinfo

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.filters import CommandStart, Command, StateFilter, CommandObject
from aiogram.fsm.context import FSMContext

from excel_reporter import get_reward_details
from reports import build_monthly_report, build_weekly_report
from insights import build_insights, fmt_minutes, REASONS
from heatmap import build_heatmap
import database as db
from states import AddHabitFSM, EditHabitFSM, SettingsFSM, NoteFSM, ChallengeFSM, FeedbackFSM, AdminFSM
import challenges as chl
import keyboards as kb

from dotenv import load_dotenv
load_dotenv()

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5

import admin as adm

# Adminlar ro'yxati: ADMIN_IDS=111,222 yoki ADMIN_ID=111 (admin.py)
is_admin = adm.is_admin

router = Router()
# Bu router faqat shaxsiy chat uchun (guruhlarda bot faqat challenge ulash buyruqlariga javob beradi)
router.message.filter(F.chat.type == "private")

# Faqat admin uchun callback filtri (callback_data ni soxtalashtirib admin funksiyalariga kirishning oldini oladi)
admin_only = F.from_user.func(lambda u: is_admin(u.id))

def esc(value) -> str:
    """Foydalanuvchi kiritgan matnni HTML xabarga xavfsiz qo'yish."""
    return html.escape(str(value)) if value is not None else ""

MAX_TITLE_LEN = 100
MAIN_MENU_TEXTS = {
    "⚡ Kayfiyatni belgilash", "⏱ Fokus rejimi", "🌙 Kunlik hisobot (Check-in)",
    "📊 Statistika (Tracker)", "⚙️ Sozlamalar", "👥 Guruh challenge",
}
VALID_ENERGIES = {"high", "focus", "neutral", "fatigued", "low"}
# Energiya zinapoyasi: yuqori energiyali kunda yengilroq ko'nikmalarni ham bajarish mumkin, aksincha emas
ENERGY_LEVEL = {"high": 5, "focus": 4, "neutral": 3, "fatigued": 2, "low": 1}
TIME_RE = re.compile(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$")

# Odat qo'shish/tahrirlash jarayonida asosiy menyu tugmasi yoki buyruq bosilsa, FSM holatini tozalaymiz.
# Aks holda keyingi tasodifiy xabar odat nomi/vaqti bo'lib saqlanib qolardi.
@router.message.outer_middleware()
async def reset_state_on_menu(handler, event: Message, data: dict):
    state: FSMContext = data.get("state")
    text = event.text or ""
    if state and (text in MAIN_MENU_TEXTS or text.startswith("/")):
        if await state.get_state() is not None:
            await state.clear()
    return await handler(event, data)

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Amal bekor qilindi.", reply_markup=kb.main_menu)

# Matn kutilayotgan bosqichda stiker/rasm yuborilsa — xato bermasdan qayta so'raymiz
@router.message(
    StateFilter(AddHabitFSM.title, AddHabitFSM.check_in_time, AddHabitFSM.resource_url, AddHabitFSM.target_days,
                EditHabitFSM.waiting_title, EditHabitFSM.waiting_time, EditHabitFSM.waiting_url, EditHabitFSM.waiting_days,
                SettingsFSM.morning_time, NoteFSM.waiting_note,
                ChallengeFSM.title, ChallengeFSM.check_in_time, ChallengeFSM.target_days,
                FeedbackFSM.text, AdminFSM.feedback_reply, AdminFSM.advice_text, AdminFSM.template_line),
    ~F.text
)
async def fsm_non_text(message: Message):
    await message.answer("✍️ Iltimos, matn ko‘rinishida javob yuboring (bekor qilish uchun /cancel).")


# Kayfiyat tavsiyalari bazasi
MOOD_ADVICE = {
    "mood_high": {
        "text": "⚡ <b>Yuqori energiya!</b> Katta kuch va diqqat talab qiladigan vazifalaringiz:",
        "energy": "high"
    },
    "mood_focus": {
        "text": "🎯 <b>Fokuslangan &amp; Xotirjam!</b> Chuqur diqqat va o‘rganishga oid vazifalaringiz:",
        "energy": "focus"
    },
    "mood_neutral": {
        "text": "😐 <b>Oddiy holat.</b> Katta bosimsiz rejadagi odatiy mashg‘ulotlaringiz:",
        "energy": "neutral"
    },
    "mood_fatigued": {
        "text": "😴 <b>Charchoq sezilmoqda.</b> O‘zingizni zo‘riqtirmay bajaradigan yengil vazifalaringiz:",
        "energy": "fatigued"
    },
    "mood_low": {
        "text": "😔 <b>Ruhiy dam olish vaqti.</b> Xotirjamlik va o‘zingizni tiklashga oid vazifalaringiz:",
        "energy": "low"
    }
}

# Zaxira tavsiyalar endi bazada (admin paneldan tahrirlanadi); koddagi standart qiymatlar admin.py da
DEFAULT_ADVICE = adm.DEFAULT_ADVICE

# Chastota nomlari keyboards.py da (challenges.py bilan umumiy)
FREQUENCY_NAMES = kb.FREQUENCY_NAMES
frequency_label = kb.frequency_label

PICK_DAYS_TEXT = ("✅ <b>Qaysi kunlari bajarasiz?</b>\n\n"
                  "Kunlarni bosib belgilang, keyin <b>✔️ Tayyor</b> tugmasini bosing.")
PICK_WEEKLY_TEXT = ("🔢 <b>Haftada necha marta?</b>\n\n"
                    "Kunlari erkin: hafta davomida istalgan kuni bajarasiz. Me'yor bajarilguncha bot har kuni "
                    "eslatib turadi, streak esa <b>haftalarda</b> hisoblanadi.")

# --- 1. START KOMANDASI ---
@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, bot: Bot):
    await db.add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    # Challenge taklif havolasi (/start ch_KOD) yoki guruh xabaridagi "Reyting" tugmasi (/start chv_KOD)
    if command.args and command.args.startswith(("ch_", "chv_")):
        await chl.handle_start_payload(message, command.args, bot)
        return
    await message.answer(
        f"Assalomu alaykum, {message.from_user.first_name}!\n\n"
        "Men sizning kayfiyatingizga mos tavsiyalar beruvchi va odatlaringizni uzluksiz (streak) kuzatib boruvchi shaxsiy yordamchingizman.\n\n"
        "🌅 Har kuni ertalab soat 08:00 da kayfiyatingizni so‘rab, bugungi rejani tuzib beraman "
        "(vaqtni ⚙️ Sozlamalarda o‘zgartirish yoki o‘chirish mumkin).\n\n"
        "👇 Quyidagi minimalist menyudan kerakli bo‘limni tanlang:",
        reply_markup=kb.main_menu
    )

# --- 2. KAYFIYATNI TANLASH VA MOS SKILLARNI TUGMA QILIB CHIQARISH ---
@router.message(F.text == "⚡ Kayfiyatni belgilash")
async def ask_mood(message: Message):
    await message.answer("Hozirgi kayfiyatingiz va energiya darajangiz qanday?", reply_markup=kb.mood_keyboard)

@router.callback_query(F.data == "back_to_mood")
async def back_to_mood_handler(callback: CallbackQuery):
    await callback.message.edit_text("Hozirgi kayfiyatingiz va energiya darajangiz qanday?", reply_markup=kb.mood_keyboard)
    await callback.answer()

@router.callback_query(F.data.startswith("mood_"))
async def handle_mood(callback: CallbackQuery):
    mood_key = callback.data
    info = MOOD_ADVICE.get(mood_key)
    if not info:
        await callback.answer()
        return

    user_id = callback.from_user.id
    await db.log_mood(user_id, mood_key)

    today = datetime.now(TASHKENT_TZ).date()
    level = ENERGY_LEVEL[info["energy"]]
    all_habits = await db.get_user_habits(user_id)
    logs_today = await db.get_logs_for_date(user_id, today.isoformat())
    week_counts = await db.get_week_counts(user_id, today)
    due_today = [h for h in all_habits if db.is_open_on(h, today, week_counts, logs_today)]

    # Bugun qilinishi kerak va hali belgilanmagan ko'nikmalar
    open_skills = [h for h in due_today if h["habit_type"] == "skill" and h["id"] not in logs_today]
    exact = [h for h in open_skills if h["required_energy"] == info["energy"]]
    lighter = sorted(
        [h for h in open_skills if h["required_energy"] != info["energy"] and ENERGY_LEVEL.get(h["required_energy"], 3) < level],
        key=lambda h: -ENERGY_LEVEL.get(h["required_energy"], 3)
    )
    challenges_today = sorted([h for h in due_today if h["habit_type"] == "challenge"], key=lambda h: h["check_in_time"] or "")
    done_count = sum(1 for h in due_today if logs_today.get(h["id"]) in (1, 2))

    response = f"{info['text']}\n\n"

    # Mikro-odat eslatmasi (charchoq yoki tushkunlik paytida)
    if info["energy"] in ("fatigued", "low"):
        response += "💡 <i>Mikro-odat eslatmasi: Bugun quvvatingiz kam bo‘lsa, odatni butunlay qoldirmaslik uchun atigi 5 daqiqa bajaring va 🟡 Mikro deb belgilang — zanjir (streak) uzilmaydi!</i>\n\n"

    if due_today:
        response += f"📋 <b>Bugungi reja:</b> {len(due_today)} ta odat, bajarilgan: {done_count} ta\n"
        for ch in challenges_today:
            mark = {1: " ✅", 2: " 🟡", 0: " ❌"}.get(logs_today.get(ch["id"]), "")
            response += f"⏰ {esc(ch['check_in_time'])} — {esc(ch['title'])}{mark}\n"
        response += "\n"

    if exact or lighter:
        if exact:
            response += "🎯 — <b>hozirgi holatingizga eng mos</b> ko‘nikmalar\n"
        if lighter:
            response += "🌿 — yengilroq variantlar (kuch qolsa)\n"
        response += "\n👇 Batafsil ko‘rish va belgilash uchun bosing:"
        inline_kb = kb.make_mood_skills_keyboard(exact, lighter)
        await callback.message.edit_text(response, reply_markup=inline_kb, parse_mode="HTML")
    else:
        # Zaxira tavsiyalar (Default Advice)
        if open_skills or not any(h["habit_type"] == "skill" for h in all_habits):
            response += "Ushbu holatga mos shaxsiy ko‘nikmalaringiz hozircha yo‘q.\n\n"
        else:
            response += "Bugungi ko‘nikmalaringiz belgilangan yoki bugun rejada yo‘q. 👏\n\n"
        response += "💡 <b>Siz uchun zaxira tavsiyalar:</b>\n"
        for adv in (await db.get_advice(info["energy"])) or DEFAULT_ADVICE.get(info["energy"], []):
            response += f"• {adv}\n"
        
        kb_add = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Yangi ko‘nikma kiritish", callback_data="settings_add_habit")],
                [InlineKeyboardButton(text="🔙 Boshqa kayfiyat tanlash", callback_data="back_to_mood")]
            ]
        )
        await callback.message.edit_text(response, reply_markup=kb_add, parse_mode="HTML")
        
    await callback.answer()

# --- 3. SKILL TAFSILOTLARI VA MENYUSI ---
async def get_habit_card_content(habit):
    streak = await db.get_habit_streak(habit["id"])
    freq_label = frequency_label(db._freq(habit))
    icon = "⏰" if habit["habit_type"] == "challenge" else "⚡"
    
    text = (
        f"{icon} <b>Odat:</b> {esc(habit['title'])}\n"
        f"🎯 <b>Turi:</b> {'Challenge (Qatʼiy vaqtli)' if habit['habit_type'] == 'challenge' else 'Skill (Ko‘nikma)'}\n"
        f"📅 <b>Qaytarilish tartibi:</b> {freq_label}\n"
    )
    if habit["habit_type"] == "challenge":
        text += f"⏰ <b>Eslatish vaqti:</b> {esc(habit['check_in_time'])}\n"
    else:
        energy_disp = esc((habit["required_energy"] or "noma'lum").capitalize())
        text += f"⚡ <b>Energiya toifasi:</b> {energy_disp}\n"
        if habit["resource_url"]:
            text += f"🔗 <b>Havola:</b> {esc(habit['resource_url'])}\n"
            
    text += (
        f"⏳ <b>Rejalashtirilgan muddat:</b> {habit['target_days']} kun\n"
        f"🔥 <b>Joriy Streak:</b> {streak} {db.streak_unit(habit)} uzluksiz\n"
    )
    return text

@router.callback_query(F.data.startswith("skillview_"))
async def view_skill_detail(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit = await db.get_habit_by_id(int(habit_id_str), callback.from_user.id)
    
    if not habit or not habit["is_active"]:
        await callback.message.edit_text("Bu odat mavjud emas yoki safdan chiqarilgan.")
        await callback.answer()
        return

    streak = await db.get_habit_streak(int(habit_id_str))
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlashingiz mumkin:"
    
    await callback.message.edit_text(text, reply_markup=kb.make_skill_card_keyboard(habit, streak=streak, today_str=db.get_today_tashkent()), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("deletehabit_"))
async def delete_habit_handler(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await db.deactivate_habit(habit_id, callback.from_user.id)
    
    kb_back = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="📋 Odatlar ro'yxatiga qaytish", callback_data="settings_manage_habits")
        ]]
    )
    await callback.message.edit_text("🗑 <b>Ushbu odat faol odatlaringiz safidan chiqarildi.</b>", reply_markup=kb_back, parse_mode="HTML")
    await callback.answer()

# --- 4. CHECK-IN VA STREAK TAQDIRLASH ---
async def send_yesterday_hint(send_func, user_id: int, today_date):
    """Kecha belgilanmay qolgan odatlar bo'lsa, ularni belgilash tugmasini taklif qiladi."""
    yesterday = (today_date - timedelta(days=1)).isoformat()
    pending = await db.get_pending_for_date(user_id, yesterday)
    if pending:
        kb_y = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=f"📅 Kechagi kunni belgilash ({len(pending)} ta)", callback_data="backfill_yesterday")
        ]])
        await send_func(
            "📅 <b>Kecha belgilanmay qolgan odatlar bor.</b>\n"
            "Unutib qo‘ygan bo‘lsangiz, hozir belgilang — streak shunga qarab to‘g‘ri hisoblanadi.",
            reply_markup=kb_y, parse_mode="HTML"
        )

async def execute_daily_check_in(send_func, user_id: int):
    habits = await db.get_user_habits(user_id)
    if not habits:
        await send_func("Sizda hali birorta ham faol odat yo'q.")
        return

    today_date = datetime.now(TASHKENT_TZ).date()
    await send_yesterday_hint(send_func, user_id, today_date)

    # Faqat bugun rejalashtirilgan odatlarni filtrlash
    week_counts = await db.get_week_counts(user_id, today_date)
    due_habits = [h for h in habits if db.is_open_on(h, today_date, week_counts)]

    if not due_habits:
        await send_func("Bugun uchun rejalashtirilgan maxsus vazifalar yo‘q. Maroqli dam oling! ☕")
        return

    today_str = today_date.isoformat()
    for h in due_habits:
        streak = await db.get_habit_streak(h["id"])
        streak_badge = f" [🔥 {streak}]" if streak > 0 else ""
        kb_inline = kb.make_check_kb(h["id"], today_str)
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        n = db.weekly_n(h)
        week_note = f" (bu hafta {week_counts.get(h['id'], 0)}/{n})" if n else ""
        await send_func(f"{icon} <b>{esc(h['title'])}</b>{streak_badge}{week_note} — Bugun bajardingizmi?", reply_markup=kb_inline, parse_mode="HTML")

@router.message(F.text == "🌙 Kunlik hisobot (Check-in)")
async def daily_check_in(message: Message):
    await execute_daily_check_in(message.answer, message.from_user.id)

@router.callback_query(F.data == "backfill_yesterday")
async def handle_backfill_yesterday(callback: CallbackQuery):
    today = datetime.now(TASHKENT_TZ).date()
    yesterday = today - timedelta(days=1)
    pending = await db.get_pending_for_date(callback.from_user.id, yesterday.isoformat())
    if not pending:
        await callback.message.edit_text("✅ Kechagi barcha odatlar belgilangan.")
        await callback.answer()
        return
    await callback.message.edit_text(
        f"📅 <b>Kecha ({yesterday.strftime('%d.%m')}) uchun belgilang:</b>", parse_mode="HTML"
    )
    for h in pending:
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        await callback.message.answer(
            f"{icon} <b>{esc(h['title'])}</b> — kecha bajarganmidingiz?",
            reply_markup=kb.make_check_kb(h["id"], yesterday.isoformat()),
            parse_mode="HTML"
        )
    await callback.answer()

# Challenge eslatmasini kechiktirish: snooze_{habit_id}_{YYYYMMDD}
MAX_SNOOZES_PER_DAY = 3
SNOOZE_MINUTES = 30

@router.callback_query(F.data.startswith("snooze_"))
async def handle_snooze(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    now = datetime.now(TASHKENT_TZ)
    try:
        log_d = datetime.strptime(parts[2], "%Y%m%d").date()
    except (IndexError, ValueError):
        await callback.answer("Noto'g'ri ma'lumot.", show_alert=True)
        return

    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    if not habit or not habit["is_active"]:
        await callback.answer("Bu odat topilmadi yoki safdan chiqarilgan.", show_alert=True)
        return
    if log_d != now.date():
        await callback.answer("⏳ Bu eslatmaning kuni o'tib ketgan.", show_alert=True)
        return
    if await db.count_reminders(habit_id, log_d.isoformat()) >= MAX_SNOOZES_PER_DAY:
        await callback.answer(f"Bugun {MAX_SNOOZES_PER_DAY} marta kechiktirildi — endi natijani belgilang 🙂", show_alert=True)
        return

    remind_at = now + timedelta(minutes=SNOOZE_MINUTES)
    if remind_at.date() != now.date():
        await callback.answer("Kun tugashiga oz qoldi — natijani hozir belgilang.", show_alert=True)
        return
    await db.add_reminder(habit_id, callback.from_user.id, remind_at.strftime("%Y-%m-%d %H:%M"), log_d.isoformat())

    base_text = callback.message.html_text or ""
    await callback.message.edit_text(
        f"{base_text}\n\n⏰ <i>{remind_at.strftime('%H:%M')} da yana eslataman.</i>",
        reply_markup=None, parse_mode="HTML"
    )
    await callback.answer(f"{SNOOZE_MINUTES} daqiqadan keyin eslataman")

@router.callback_query(F.data.startswith("check_"))
async def handle_check(callback: CallbackQuery):
    # Format: check_{habit_id}_{status}_{YYYYMMDD}  (eski xabarlarda sana bo'lmasligi mumkin)
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    status = {"1": 1, "2": 2}.get(parts[2], 0)   # 1 = to'liq, 2 = mikro, 0 = bajarilmadi
    today = datetime.now(TASHKENT_TZ).date()

    if len(parts) > 3 and parts[3]:
        try:
            log_d = datetime.strptime(parts[3], "%Y%m%d").date()
        except ValueError:
            await callback.answer("Noto'g'ri ma'lumot.", show_alert=True)
            return
    else:
        log_d = today

    # Faqat o'z faol odatini belgilash mumkin
    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    if not habit or not habit["is_active"]:
        await callback.answer("Bu odat topilmadi yoki safdan chiqarilgan.", show_alert=True)
        return

    # Faqat bugun va kecha uchun belgilash mumkin (eski xabarlardagi tugmalar tarixni buzmasin)
    if log_d > today or (today - log_d).days > 1:
        await callback.answer("⏳ Bu eslatmaning muddati o'tgan. Faqat bugun va kecha uchun belgilash mumkin.", show_alert=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    if log_d < db.get_habit_start_date(habit):
        await callback.answer("Bu odat o'sha kuni hali boshlanmagan edi.", show_alert=True)
        return

    await db.log_habit_status(habit_id, callback.from_user.id, status, log_d.isoformat())

    day_note = " (kecha uchun)" if log_d < today else ""
    if status in (1, 2):
        streak = await db.get_habit_streak(habit_id)
        if status == 2:
            head = f"🟡 Mikro-qadam qayd etildi{day_note}! Kichik bo‘lsa ham — zanjir uzilmadi."
        else:
            head = f"✅ Bajarildi deb belgilandi{day_note}!"
        if streak >= 7:
            result = f"{head}\n\n🔥🔥 <b>{streak} {db.streak_unit(habit)}lik uzluksizlik (Streak)!</b> Temir intizomingiz tahsinga loyiq!"
        elif streak >= 2:
            result = f"{head}\n\n🔥 <b>{streak} {db.streak_unit(habit)}lik streak!</b> Ajoyib barqarorlik, to‘xtamang!"
        else:
            result = head if status == 2 or day_note else f"{head} (Bugungi qadam qo‘yildi)"
    else:
        result = (f"❌ Bajarilmadi deb belgilandi{day_note}.\n\n"
                  "🌱 <i>Hechqisi yo‘q, 2 kun ketma-ket qoldirmaslik qoidasiga amal qilamiz! "
                  "Ertaga kuch bo‘lmasa, 🟡 mikro versiyani bajaring.</i>")

    # html_text asl formatlashni saqlaydi va foydalanuvchi matnini to'g'ri escape qiladi
    base_text = callback.message.html_text or ""
    if "\n\n👉" in base_text:
        base_text = base_text.split("\n\n👉")[0]

    markup = make_reason_kb(habit_id, log_d) if status == 0 else None
    if status == 0:
        result += "\n\n🚧 <b>Nima xalaqit berdi?</b> (tahlil uchun, ixtiyoriy)"
    await callback.message.edit_text(f"{base_text}\n\n👉 {result}", reply_markup=markup, parse_mode="HTML")
    await callback.answer()

# --- "Nima xalaqit berdi?" ---
# callback: reason_{habit_id}_{YYYYMMDD}_{kod}
def make_reason_kb(habit_id: int, log_d) -> InlineKeyboardMarkup:
    d = log_d.strftime("%Y%m%d")
    items = list(REASONS.items()) + [("other", "✍️ Boshqa sabab")]
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"reason_{habit_id}_{d}_{code}") for code, label in items[i:i + 2]]
        for i in range(0, len(items), 2)
    ]
    rows.append([InlineKeyboardButton(text="⏭ O'tkazib yuborish", callback_data=f"reason_{habit_id}_{d}_skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _strip_reason_prompt(html_text: str) -> str:
    return (html_text or "").split("\n\n🚧 <b>Nima xalaqit berdi?</b>")[0]

@router.callback_query(F.data.startswith("reason_"))
async def handle_reason(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    habit_id, code = int(parts[1]), parts[3]
    try:
        log_date = datetime.strptime(parts[2], "%Y%m%d").date().isoformat()
    except ValueError:
        await callback.answer("Noto'g'ri ma'lumot.", show_alert=True)
        return
    base = _strip_reason_prompt(callback.message.html_text)

    if code == "skip":
        await callback.message.edit_text(base, reply_markup=None, parse_mode="HTML")
        await callback.answer()
        return
    if not await db.get_habit_by_id(habit_id, callback.from_user.id):
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    if code == "other":
        await state.set_state(NoteFSM.waiting_note)
        await state.update_data(habit_id=habit_id, log_date=log_date)
        await callback.message.edit_text(base, reply_markup=None, parse_mode="HTML")
        await callback.message.answer("✍️ Qisqacha yozing, nima xalaqit berdi? (100 belgigacha, bekor qilish: /cancel)")
        await callback.answer()
        return
    label = REASONS.get(code)
    if not label or not await db.set_log_note(habit_id, callback.from_user.id, log_date, label):
        await callback.answer("Bu kun bajarilmagan deb belgilanmagan.", show_alert=True)
        return
    await callback.message.edit_text(f"{base}\n📝 <i>Sabab: {esc(label)}</i>", reply_markup=None, parse_mode="HTML")
    await callback.answer("Saqlandi — haftalik tahlilda hisobga olinadi")

@router.message(NoteFSM.waiting_note)
async def process_note(message: Message, state: FSMContext):
    note = (message.text or "").strip()[:100]
    if not note:
        await message.answer("✍️ Iltimos, sababni matn bilan yozing (bekor qilish: /cancel).")
        return
    data = await state.get_data()
    await state.clear()
    saved = await db.set_log_note(data["habit_id"], message.from_user.id, data["log_date"], note)
    await message.answer(
        f"📝 Saqlandi: <i>{esc(note)}</i>" if saved else "Bu kun endi bajarilmagan deb belgilanmagan — izoh saqlanmadi.",
        parse_mode="HTML"
    )

# --- 5. FOKUS REJIMI (POMODORO) ---
# Sessiya bazada saqlanadi. Aniq vaqtda asyncio taymer yakunlaydi; bot qayta ishga tushgan bo'lsa,
# main.py dagi har daqiqalik zaxira job muddati o'tgan sessiyalarni yakunlaydi.
FOCUS_DURATIONS = {15, 25, 50}
FOCUS_TASKS = {}  # session_id -> asyncio.Task

def _focus_stop_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🛑 Fokusni to'xtatish", callback_data="focus_stop")
    ]])

async def complete_focus_session(bot: Bot, session_id: int):
    """Sessiyani muvaffaqiyatli yakunlaydi: xabar yuboradi, bog'langan ko'nikmani bajarildi deb belgilaydi."""
    session = await db.get_focus_by_id(session_id)
    if not session or not await db.finish_focus(session_id, "done", session["minutes"]):
        return  # allaqachon yakunlangan yoki to'xtatilgan
    user_id = session["user_id"]
    text = (
        f"🎉 <b>Fokus vaqti yakunlandi! ({session['minutes']} daqiqa)</b>\n\n"
        "Tasanno! Siz belgilangan vaqtni diqqat bilan o‘tkazdingiz. "
        "Endi 5 daqiqa ko‘zlaringizni va tanangizni dam oldiring. ☕"
    )
    hid = session["habit_id"]
    if hid:
        habit = await db.get_habit_by_id(hid, user_id)
        if habit and habit["is_active"]:
            logs = await db.get_logs_for_date(user_id, session["log_date"])
            if logs.get(hid) != 1:
                await db.log_habit_status(hid, user_id, 1, session["log_date"])
                streak = await db.get_habit_streak(hid)
                streak_note = f" 🔥 {streak} {db.streak_unit(habit)}lik streak!" if streak >= 2 else ""
                text += f"\n\n✅ <b>{esc(habit['title'])}</b> bugun uchun bajarildi deb belgilandi.{streak_note}"
            day_minutes = (await db.get_focus_minutes(user_id, session["log_date"], session["log_date"])).get(hid, 0)
            text += f"\n⏱ Bugun bu ko‘nikmaga jami: <b>{fmt_minutes(day_minutes)}</b>"
    try:
        await bot.send_message(chat_id=user_id, text=text, parse_mode="HTML")
    except Exception:
        logging.exception("Fokus yakuni xabarini yuborib bo'lmadi (user %s)", user_id)

async def run_focus_timer(bot: Bot, session_id: int, seconds: float):
    try:
        await asyncio.sleep(seconds)
        await complete_focus_session(bot, session_id)
    except asyncio.CancelledError:
        pass
    except Exception:
        logging.exception("Fokus taymeri xatosi (session %s)", session_id)
    finally:
        FOCUS_TASKS.pop(session_id, None)

@router.message(F.text == "⏱ Fokus rejimi")
async def show_focus_menu(message: Message):
    session = await db.get_active_focus(message.from_user.id)
    if session:
        end_time_str = session["end_at"][11:16]
        topic = f"\n🎯 <b>Ko‘nikma:</b> {esc(session['habit_title'])}" if session["habit_title"] else ""
        await message.answer(
            f"⏱ <b>Sizda hozir faol fokus rejimi davom etmoqda!</b>{topic}\n\n"
            f"⏳ <b>Tugash vaqti:</b> <code>{end_time_str}</code> ({session['minutes']} daqiqalik sessiya)\n"
            f"Diqqatni bir joyga jamlashda davom eting!",
            reply_markup=_focus_stop_kb(),
            parse_mode="HTML"
        )
    else:
        await message.answer(
            "⏱ <b>Fokus rejimi (Pomodoro):</b>\n\n"
            "Diqqatingizni qancha vaqt faqat vazifaga qaratmoqchisiz? Vaqtni tanlang:",
            reply_markup=kb.focus_menu_kb,
            parse_mode="HTML"
        )

@router.callback_query(F.data.startswith("focus_start_"))
async def handle_focus_start(callback: CallbackQuery, bot: Bot):
    minutes = int(callback.data.split("_")[2])
    user_id = callback.from_user.id
    if minutes not in FOCUS_DURATIONS:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    if await db.get_active_focus(user_id):
        await callback.answer("Sizda allaqachon faol fokus rejimi mavjud!", show_alert=True)
        return

    # Ko'nikmalar bo'lsa — qaysi biri ustida ishlashni so'raymiz (bugun rejadagilar birinchi)
    today = datetime.now(TASHKENT_TZ).date()
    skills = await db.get_user_habits(user_id, habit_type="skill")
    if skills:
        skills = sorted(skills, key=lambda h: not db.is_habit_scheduled_for_date(h, today))[:8]
        rows = [[InlineKeyboardButton(text=f"🎯 {h['title']}", callback_data=f"focus_go_{minutes}_{h['id']}")] for h in skills]
        rows.append([InlineKeyboardButton(text="⏱ Odatga bog'lamasdan boshlash", callback_data=f"focus_go_{minutes}_0")])
        await callback.message.edit_text(
            f"⏱ <b>{minutes} daqiqa.</b> Qaysi ko‘nikma ustida ishlaysiz?\n\n"
            "<i>Sessiya oxirigacha davom etsa, tanlangan ko‘nikma bugun uchun avtomatik ✅ belgilanadi "
            "va daqiqalar statistikaga qo‘shiladi.</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML"
        )
        await callback.answer()
        return
    await _start_focus(callback, bot, minutes, None)

@router.callback_query(F.data.startswith("focus_go_"))
async def handle_focus_go(callback: CallbackQuery, bot: Bot):
    parts = callback.data.split("_")
    minutes, habit_id = int(parts[2]), int(parts[3])
    if minutes not in FOCUS_DURATIONS:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    habit = None
    if habit_id:
        habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
        if not habit or not habit["is_active"]:
            await callback.answer("Bu odat topilmadi.", show_alert=True)
            return
    if await db.get_active_focus(callback.from_user.id):
        await callback.answer("Sizda allaqachon faol fokus rejimi mavjud!", show_alert=True)
        return
    await _start_focus(callback, bot, minutes, habit)

async def _start_focus(callback: CallbackQuery, bot: Bot, minutes: int, habit):
    user_id = callback.from_user.id
    now = datetime.now(TASHKENT_TZ)
    end_time = now + timedelta(minutes=minutes)
    session_id = await db.start_focus(
        user_id, habit["id"] if habit else None, minutes,
        now.strftime("%Y-%m-%d %H:%M:%S"), end_time.strftime("%Y-%m-%d %H:%M:%S"), now.date().isoformat()
    )
    FOCUS_TASKS[session_id] = asyncio.create_task(run_focus_timer(bot, session_id, minutes * 60))

    topic = f"🎯 <b>Ko‘nikma:</b> {esc(habit['title'])}\n" if habit else ""
    text = (
        f"⏱ <b>Fokus rejimi yoqildi! ({minutes} daqiqa)</b>\n{topic}\n"
        f"🎯 <i>Barcha chalg'ituvchi omillarni chetga suring va faqat muhim vazifangiz bilan shug'ullaning!</i>\n\n"
        f"⏳ <b>Tugash vaqti:</b> <code>{end_time.strftime('%H:%M')}</code>"
    )
    await callback.message.edit_text(text, reply_markup=_focus_stop_kb(), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "focus_stop")
async def handle_focus_stop(callback: CallbackQuery):
    user_id = callback.from_user.id
    session = await db.get_active_focus(user_id)
    if not session:
        await callback.message.edit_text("Faol fokus rejimi topilmadi.")
        await callback.answer()
        return
    started = datetime.strptime(session["started_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TASHKENT_TZ)
    elapsed = max(0, min(session["minutes"], int((datetime.now(TASHKENT_TZ) - started).total_seconds() // 60)))
    await db.finish_focus(session["id"], "stopped", elapsed)
    task = FOCUS_TASKS.pop(session["id"], None)
    if task:
        task.cancel()

    text = (f"🛑 <b>Fokus rejimi to'xtatildi.</b> {fmt_minutes(elapsed)} qayd etildi.\n"
            "Hechqisi yo'q, keyinroq yana davom ettirishingiz mumkin!")
    markup = None
    if session["habit_id"] and elapsed >= 5:
        logs = await db.get_logs_for_date(user_id, session["log_date"])
        if logs.get(session["habit_id"]) not in (1, 2):
            text += f"\n\n🎯 <b>{esc(session['habit_title'])}</b> — shu ishni belgilaysizmi?"
            markup = kb.make_check_kb(session["habit_id"], session["log_date"])
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "focus_cancel")
async def handle_focus_cancel(callback: CallbackQuery):
    await callback.message.edit_text("Fokus rejimi bekor qilindi.")
    await callback.answer()

# --- 6. SOZLAMALAR VA ODATLARNI BOSHQARISH / TAHRIRLASH ---
@router.message(F.text == "⚙️ Sozlamalar")
async def show_settings_menu(message: Message):
    admin_mode = is_admin(message.from_user.id)
    if admin_mode:
        text = (
            "👑 <b>Super Admin Boshqaruv Paneli:</b>\n\n"
            "Bu bo‘limda odatlarni boshqarish hamda administrator uchun maxsus tizim statistikasi va test vositalari joylashgan.\n\n"
            "Quyidagi amallardan birini tanlang:"
        )
    else:
        text = (
            "⚙️ <b>Sozlamalar va Odatlarni boshqarish:</b>\n\n"
            "Bu bo‘lim orqali yangi odat kiritishingiz, mavjud odatlarni tahrirlashingiz yoki safdan chiqarishingiz mumkin."
        )
    await message.answer(text, reply_markup=kb.make_settings_keyboard(is_admin=admin_mode), parse_mode="HTML")

@router.callback_query(F.data == "back_to_settings")
async def back_to_settings_handler(callback: CallbackQuery):
    admin_mode = is_admin(callback.from_user.id)
    if admin_mode:
        text = (
            "👑 <b>Super Admin Boshqaruv Paneli:</b>\n\n"
            "Bu bo‘limda odatlarni boshqarish hamda administrator uchun maxsus tizim statistikasi va test vositalari joylashgan.\n\n"
            "Quyidagi amallardan birini tanlang:"
        )
    else:
        text = (
            "⚙️ <b>Sozlamalar va Odatlarni boshqarish:</b>\n\n"
            "Quyidagi amallardan birini tanlang:"
        )
    try:
        await callback.message.edit_text(text, reply_markup=kb.make_settings_keyboard(is_admin=admin_mode), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb.make_settings_keyboard(is_admin=admin_mode), parse_mode="HTML")
    await callback.answer()

# --- Streak muzlatish ---
async def freeze_settings_view(user_id: int):
    today = datetime.now(TASHKENT_TZ).date()
    used = await db.count_freezes_in_month(user_id, today.year, today.month)
    left = max(0, db.FREEZES_PER_MONTH - used)
    freezes = sorted(d for d in await db.get_freeze_dates(user_id) if d.year == today.year and d.month == today.month)
    frozen_today = today in freezes
    lines = [
        "❄️ <b>Streak muzlatish</b>\n",
        f"Bu oy qolgan: <b>{left}/{db.FREEZES_PER_MONTH}</b> kun",
    ]
    if freezes:
        lines.append("Bu oy muzlatilgan: " + ", ".join(d.strftime("%d.%m") for d in freezes))
    lines.append(
        "\nKasal bo‘lsangiz, safarda yoki juda band bo‘lsangiz — kunni muzlatib qo‘ying: o‘sha kuni "
        "bajarilmagan odatlar zanjirni uzmaydi.\n\n"
        f"🤖 <i>Unutsangiz ham bot tunda o‘zi muzlatadi — agar kecha qoldirilgan odatning streak'i "
        f"kamida {db.MIN_STREAK_TO_PROTECT} kun bo‘lsa va bu oyda muzlatish qolgan bo‘lsa.</i>"
    )
    rows = []
    if frozen_today:
        lines.append("\n✅ Bugun muzlatilgan.")
    elif left > 0:
        rows.append([InlineKeyboardButton(text="❄️ Bugunni muzlatish", callback_data="freeze_today")])
    rows.append([InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)

@router.callback_query(F.data == "settings_freeze")
async def show_freeze_settings(callback: CallbackQuery):
    text, markup = await freeze_settings_view(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "freeze_today")
async def handle_freeze_today(callback: CallbackQuery):
    user_id = callback.from_user.id
    today = datetime.now(TASHKENT_TZ).date()
    if await db.count_freezes_in_month(user_id, today.year, today.month) >= db.FREEZES_PER_MONTH:
        await callback.answer("Bu oy uchun muzlatish tugagan.", show_alert=True)
        return
    await db.add_freeze_day(user_id, today.isoformat(), is_auto=False)
    text, markup = await freeze_settings_view(user_id)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("❄️ Bugun muzlatildi — dam oling, zanjir saqlanadi.")

# --- Ertalabki so'rov sozlamalari ---
async def morning_settings_text(user_id: int):
    current = await db.get_user_morning_time(user_id)
    if current:
        status = f"🔔 Yoqilgan, har kuni soat <b>{esc(current)}</b> da"
    else:
        status = "🔕 O‘chirilgan"
    text = (
        "🌅 <b>Ertalabki kayfiyat so‘rovi</b>\n\n"
        f"Holat: {status}\n\n"
        "Har kuni belgilangan vaqtda bot kayfiyat va energiyangizni so‘raydi hamda bugungi rejani "
        "shu holatga moslab ko‘rsatadi. Agar o‘sha kuni kayfiyatni o‘zingiz belgilagan bo‘lsangiz, so‘ramaydi."
    )
    return text, bool(current)

@router.callback_query(F.data == "settings_morning")
async def show_morning_settings(callback: CallbackQuery):
    text, enabled = await morning_settings_text(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=kb.make_morning_settings_kb(enabled), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.in_({"morning_on", "morning_off"}))
async def toggle_morning(callback: CallbackQuery):
    await db.set_user_morning_time(callback.from_user.id, "08:00" if callback.data == "morning_on" else None)
    text, enabled = await morning_settings_text(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=kb.make_morning_settings_kb(enabled), parse_mode="HTML")
    await callback.answer("Saqlandi")

@router.callback_query(F.data == "morning_set")
async def ask_morning_time(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsFSM.morning_time)
    await callback.message.edit_text(
        "⏰ <b>Ertalabki so‘rov vaqtini kiriting</b> (Format: <code>07:30</code>):\n\nBekor qilish: /cancel",
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(SettingsFSM.morning_time)
async def process_morning_time(message: Message, state: FSMContext):
    match = TIME_RE.match((message.text or "").strip().replace(".", ":"))
    if not match:
        await message.answer("⚠️ Vaqt formati noto‘g‘ri! Masalan: <code>07:30</code>", parse_mode="HTML")
        return
    hour, minute = match.groups()
    value = f"{int(hour):02d}:{minute}"
    await db.set_user_morning_time(message.from_user.id, value)
    await state.clear()
    text, enabled = await morning_settings_text(message.from_user.id)
    await message.answer(f"✅ Saqlandi: har kuni <b>{value}</b> da so‘rayman.\n\n" + text,
                         reply_markup=kb.make_morning_settings_kb(enabled), parse_mode="HTML")

@router.callback_query(F.data == "settings_manage_habits")
async def manage_habits_list_handler(callback: CallbackQuery):
    habits = await db.get_user_habits(callback.from_user.id)
    if not habits:
        kb_empty = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Yangi odat qo'shish", callback_data="settings_add_habit")],
                [InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")]
            ]
        )
        await callback.message.edit_text("Sizda hali birorta ham faol odat yo'q.", reply_markup=kb_empty)
        await callback.answer()
        return

    text = "📋 <b>Sizning barcha odatlaringiz:</b>\n\nTafsilotlarni ko‘rish yoki tahrirlash uchun odat ustiga bosing:"
    await callback.message.edit_text(text, reply_markup=kb.make_manage_habits_keyboard(habits), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("managehabit_"))
async def manage_single_habit_handler(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    if not habit or not habit["is_active"]:
        await callback.message.edit_text("Bu odat mavjud emas yoki safdan chiqarilgan.")
        await callback.answer()
        return

    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await callback.message.edit_text(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="HTML")
    await callback.answer()

# --- 7. ODATNI TAHRIRLASH (EDIT FSM) ---
async def show_updated_habit_card(message: Message, habit):
    if not habit:
        await message.answer("Bu odat topilmadi.")
        return
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await message.answer(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="HTML")

async def refresh_habit_card_callback(callback: CallbackQuery, habit):
    if not habit:
        await callback.message.edit_text("Bu odat topilmadi.")
        return
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await callback.message.edit_text(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="HTML")

# Nomni tahrirlash
@router.callback_query(F.data.startswith("edithabit_title_"))
async def start_edit_title(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    if not await db.get_habit_by_id(int(habit_id_str), callback.from_user.id):
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    await state.set_state(EditHabitFSM.waiting_title)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("✍️ <b>Odat uchun yangi nom kiriting:</b>", parse_mode="HTML")
    await callback.answer()

@router.message(EditHabitFSM.waiting_title)
async def process_edit_title(message: Message, state: FSMContext):
    data = await state.get_data()
    habit_id = data["habit_id"]
    new_title = message.text.strip()
    if not new_title or len(new_title) > MAX_TITLE_LEN:
        await message.answer(f"⚠️ Nom 1–{MAX_TITLE_LEN} belgi oralig'ida bo'lishi kerak. Qaytadan kiriting:")
        return
    await db.update_habit_field(habit_id, message.from_user.id, "title", new_title)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id, message.from_user.id)
    await message.answer(f"✅ Odat nomi yangilandi: <b>{esc(new_title)}</b>", parse_mode="HTML")
    await show_updated_habit_card(message, habit)

# Chastotani tahrirlash
@router.callback_query(F.data.startswith("edithabit_freq_"))
async def show_edit_frequency_kb(callback: CallbackQuery):
    _, _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await callback.message.edit_text(
        "📅 <b>Yangi qaytarilish tartibini (chastotani) tanlang:</b>",
        reply_markup=kb.make_frequency_edit_kb(habit_id),
        parse_mode="HTML"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("setfreq_"))
async def process_set_frequency(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    freq = "_".join(parts[2:])
    if freq not in FREQUENCY_NAMES:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    await db.update_habit_field(habit_id, callback.from_user.id, "frequency", freq)
    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    freq_label = frequency_label(freq)
    await callback.answer(f"Chastota yangilandi: {freq_label}")
    await refresh_habit_card_callback(callback, habit)

# Eslatish vaqtini tahrirlash (Challenge)
@router.callback_query(F.data.startswith("edithabit_time_"))
async def start_edit_time(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    if not await db.get_habit_by_id(int(habit_id_str), callback.from_user.id):
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    await state.set_state(EditHabitFSM.waiting_time)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("⏰ <b>Yangi eslatish vaqtini kiriting</b> (Format: <code>05:30</code> yoki <code>22:00</code>):", parse_mode="HTML")
    await callback.answer()

@router.message(EditHabitFSM.waiting_time)
async def process_edit_time(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip().replace(".", ":")
    match = re.match(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$", raw_text)
    if not match:
        await message.answer("⚠️ Vaqt formati noto‘g‘ri! Format: <code>05:30</code> yoki <code>22:00</code>:", parse_mode="HTML")
        return
    hour, minute = match.groups()
    normalized_time = f"{int(hour):02d}:{minute}"
    data = await state.get_data()
    habit_id = data["habit_id"]
    await db.update_habit_field(habit_id, message.from_user.id, "check_in_time", normalized_time)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id, message.from_user.id)
    await message.answer(f"✅ Eslatish vaqti yangilandi: <code>{normalized_time}</code>", parse_mode="HTML")
    await show_updated_habit_card(message, habit)

# Energiyani tahrirlash (Skill)
@router.callback_query(F.data.startswith("edithabit_energy_"))
async def show_edit_energy_kb(callback: CallbackQuery):
    _, _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await callback.message.edit_text(
        "⚡ <b>Yangi energiya toifasini tanlang:</b>",
        reply_markup=kb.make_energy_edit_kb(habit_id),
        parse_mode="HTML"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("setenergy_"))
async def process_set_energy(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    energy = parts[2]
    if energy not in VALID_ENERGIES:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    await db.update_habit_field(habit_id, callback.from_user.id, "required_energy", energy)
    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    await callback.answer("Energiya toifasi yangilandi!")
    await refresh_habit_card_callback(callback, habit)

# Havolani tahrirlash (Skill)
@router.callback_query(F.data.startswith("edithabit_url_"))
async def start_edit_url(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    if not await db.get_habit_by_id(int(habit_id_str), callback.from_user.id):
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    await state.set_state(EditHabitFSM.waiting_url)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text(
        "🔗 <b>Yangi havolani yuboring</b> (yoki havolani olib tashlash uchun <code>yoq</code> deb yozing):",
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(EditHabitFSM.waiting_url)
async def process_edit_url(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip()
    data = await state.get_data()
    habit_id = data["habit_id"]
    if raw_text.lower() in ("yoq", "yo'q", "ochir", "o'chir", "none", "-"):
        new_url = None
    else:
        if not raw_text.startswith("http://") and not raw_text.startswith("https://"):
            raw_text = "https://" + raw_text
        parsed = urlparse(raw_text)
        if not parsed.netloc or "." not in parsed.netloc or " " in raw_text:
            await message.answer("⚠️ Havola manzili noto‘g‘ri! Qaytadan kiriting yoki <code>yoq</code> deb yozing:", parse_mode="HTML")
            return
        new_url = raw_text

    await db.update_habit_field(habit_id, message.from_user.id, "resource_url", new_url)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id, message.from_user.id)
    await message.answer("✅ Havola muvaffaqiyatli yangilandi!")
    await show_updated_habit_card(message, habit)

# Muddatni tahrirlash
@router.callback_query(F.data.startswith("edithabit_days_"))
async def start_edit_days(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    if not await db.get_habit_by_id(int(habit_id_str), callback.from_user.id):
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    await state.set_state(EditHabitFSM.waiting_days)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("⏳ <b>Yangi muddatni kunlar sonida kiriting</b> (masalan: <code>30</code>, <code>60</code>, <code>90</code>):", parse_mode="HTML")
    await callback.answer()

@router.message(EditHabitFSM.waiting_days)
async def process_edit_days(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer("⚠️ Faqat musbat butun son kiriting (masalan: <code>30</code>, <code>90</code>):", parse_mode="HTML")
        return
    days = int(text)
    data = await state.get_data()
    habit_id = data["habit_id"]
    await db.update_habit_field(habit_id, message.from_user.id, "target_days", days)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id, message.from_user.id)
    await message.answer(f"✅ Muddat yangilandi: <b>{days} kun</b>", parse_mode="HTML")
    await show_updated_habit_card(message, habit)

# --- 8. YANGI ODAT QO'SHISH (FSM BOSQICHLARI) ---
@router.callback_query(F.data == "settings_add_habit")
async def start_add_habit_from_settings(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddHabitFSM.title)
    await callback.message.edit_text(
        "➕ <b>Yangi odat nomini kiriting:</b>\n\n(Masalan: <i>Ertalab 5:00 da uyg'onish</i> yoki <i>1 soat Python</i>)\n\n"
        "Yoki tayyor shablondan bir bosishda tanlang 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="📚 Tayyor shablondan tanlash", callback_data="tpl_list")
        ]]),
        parse_mode="HTML"
    )
    await callback.answer()

@router.callback_query(F.data == "tpl_list")
async def show_templates(callback: CallbackQuery, state: FSMContext):
    await adm.ensure_seeded()
    templates = await db.get_templates()
    if not templates:
        await callback.answer("Hozircha shablonlar yo'q — nomni o'zingiz yozing.", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=t["title"], callback_data=f"tplpick_{t['id']}")] for t in templates[:12]]
    rows.append([InlineKeyboardButton(text="✍️ O'zim yozaman", callback_data="settings_add_habit")])
    lines = ["📚 <b>Tayyor shablonlar</b>\n"] + [f"• {esc(adm.template_label(t))}" for t in templates[:12]]
    lines.append("\n<i>Tanlangach istalgan parametrni ✏️ Tahrirlash orqali o'zgartirishingiz mumkin.</i>")
    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("tplpick_"))
async def pick_template(callback: CallbackQuery, state: FSMContext):
    tpl = await db.get_template(int(callback.data.split("_")[1]))
    if not tpl:
        await callback.answer("Shablon topilmadi.", show_alert=True)
        return
    await state.clear()
    habit_id = await db.add_habit(
        callback.from_user.id, tpl["title"], tpl["habit_type"], tpl["check_in_time"], tpl["required_energy"],
        tpl["target_days"], frequency=tpl["frequency"] or "every_day"
    )
    await db.log_event("template_used", callback.from_user.id)
    habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
    text = "✅ <b>Odat shablondan qo'shildi!</b>\n\n" + await get_habit_card_content(habit)
    await callback.message.edit_text(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="HTML")
    await callback.answer()

@router.message(AddHabitFSM.title)
async def process_habit_title(message: Message, state: FSMContext):
    title = message.text.strip()
    if not title or len(title) > MAX_TITLE_LEN:
        await message.answer(f"⚠️ Nom 1–{MAX_TITLE_LEN} belgi oralig'ida bo'lishi kerak. Qaytadan kiriting:")
        return
    await state.update_data(title=title)
    await state.set_state(AddHabitFSM.habit_type)
    await message.answer("Bu qanday turdagi odat?", reply_markup=kb.habit_type_kb)

@router.callback_query(AddHabitFSM.habit_type, F.data.in_(["type_challenge", "type_skill"]))
async def process_habit_type(callback: CallbackQuery, state: FSMContext):
    habit_type = "challenge" if callback.data == "type_challenge" else "skill"
    await state.update_data(habit_type=habit_type)
    await state.set_state(AddHabitFSM.frequency)
    await callback.message.edit_text("Ushbu odat qanday tartibda takrorlanadi?", reply_markup=kb.frequency_kb)
    await callback.answer()

@router.callback_query(AddHabitFSM.frequency, F.data.startswith("freq_"))
async def process_habit_frequency(callback: CallbackQuery, state: FSMContext):
    _, freq = callback.data.split("_", 1)
    if freq == "pick_days":
        await state.update_data(picked_days=[])
        await callback.message.edit_text(PICK_DAYS_TEXT, reply_markup=kb.make_weekday_picker(set()), parse_mode="HTML")
        await callback.answer()
        return
    if freq == "pick_weekly":
        await callback.message.edit_text(PICK_WEEKLY_TEXT, reply_markup=kb.make_weekly_n_picker(), parse_mode="HTML")
        await callback.answer()
        return
    if freq not in FREQUENCY_NAMES:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    await state.update_data(frequency=freq)
    await _after_frequency_chosen(callback, state)

async def _after_frequency_chosen(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if data["habit_type"] == "challenge":
        await state.set_state(AddHabitFSM.check_in_time)
        await callback.message.edit_text(
            "Bot bu vazifa bajarilganini har kuni soat nechada so'rasin?\n(Format: <code>05:30</code> yoki <code>22:00</code>)",
            parse_mode="HTML"
        )
    else:
        await state.set_state(AddHabitFSM.required_energy)
        await callback.message.edit_text("Ushbu ko'nikma qanday energiya talab qiladi?", reply_markup=kb.energy_level_kb)
    await callback.answer()

# --- Kunlarni tanlash / "Haftada N marta" (qo'shishda ham, tahrirlashda ham) ---
FREQ_PICK_STATES = StateFilter(AddHabitFSM.frequency, EditHabitFSM.waiting_frequency, ChallengeFSM.frequency)

async def _finish_frequency(callback: CallbackQuery, state: FSMContext, freq: str):
    if await state.get_state() == ChallengeFSM.frequency.state:
        await state.update_data(frequency=freq)
        await chl.after_frequency(callback, state)
        return
    if await state.get_state() == EditHabitFSM.waiting_frequency.state:
        data = await state.get_data()
        await state.clear()
        await db.update_habit_field(data["habit_id"], callback.from_user.id, "frequency", freq)
        habit = await db.get_habit_by_id(data["habit_id"], callback.from_user.id)
        await callback.answer(f"Chastota yangilandi: {frequency_label(freq)}")
        await refresh_habit_card_callback(callback, habit)
    else:
        await state.update_data(frequency=freq)
        await _after_frequency_chosen(callback, state)

async def _picker_back(callback: CallbackQuery, state: FSMContext):
    if await state.get_state() == EditHabitFSM.waiting_frequency.state:
        habit_id = (await state.get_data())["habit_id"]
        await state.clear()
        await callback.message.edit_text("📅 <b>Yangi qaytarilish tartibini (chastotani) tanlang:</b>",
                                         reply_markup=kb.make_frequency_edit_kb(habit_id), parse_mode="HTML")
    else:
        await callback.message.edit_text("Ushbu odat qanday tartibda takrorlanadi?", reply_markup=kb.frequency_kb)
    await callback.answer()

@router.callback_query(FREQ_PICK_STATES, F.data.startswith("wd_"))
async def handle_weekday_pick(callback: CallbackQuery, state: FSMContext):
    action = callback.data[3:]
    if action == "back":
        await _picker_back(callback, state)
        return
    picked = set((await state.get_data()).get("picked_days") or [])
    if action == "done":
        if not picked:
            await callback.answer("Kamida bitta kunni tanlang.", show_alert=True)
            return
        freq = "every_day" if len(picked) == 7 else "days:" + ",".join(str(i) for i in sorted(picked))
        await _finish_frequency(callback, state, freq)
        return
    day = int(action)
    if not 0 <= day <= 6:
        await callback.answer()
        return
    picked ^= {day}
    await state.update_data(picked_days=sorted(picked))
    await callback.message.edit_reply_markup(reply_markup=kb.make_weekday_picker(picked))
    await callback.answer()

@router.callback_query(FREQ_PICK_STATES, F.data.startswith("wn_"))
async def handle_weekly_n_pick(callback: CallbackQuery, state: FSMContext):
    action = callback.data[3:]
    if action == "back":
        await _picker_back(callback, state)
        return
    n = int(action)
    if not 1 <= n <= 6:
        await callback.answer("Noto'g'ri qiymat", show_alert=True)
        return
    await _finish_frequency(callback, state, f"weekly:{n}")

@router.callback_query(F.data.startswith("setfreqpick_"))
async def start_frequency_pick_edit(callback: CallbackQuery, state: FSMContext):
    _, kind, habit_id_str = callback.data.split("_")
    habit = await db.get_habit_by_id(int(habit_id_str), callback.from_user.id)
    if not habit:
        await callback.answer("Bu odat topilmadi.", show_alert=True)
        return
    current = db.custom_days(db._freq(habit)) or set()
    await state.set_state(EditHabitFSM.waiting_frequency)
    await state.update_data(habit_id=habit["id"], picked_days=sorted(current))
    if kind == "days":
        await callback.message.edit_text(PICK_DAYS_TEXT, reply_markup=kb.make_weekday_picker(current), parse_mode="HTML")
    else:
        await callback.message.edit_text(PICK_WEEKLY_TEXT, reply_markup=kb.make_weekly_n_picker(), parse_mode="HTML")
    await callback.answer()

# Challenge uchun vaqt kiritilganda:
@router.message(AddHabitFSM.check_in_time)
async def process_check_in_time(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip().replace(".", ":")
    match = re.match(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$", raw_text)
    if not match:
        await message.answer(
            "⚠️ <b>Vaqt formati noto‘g‘ri!</b>\n\n"
            "Iltimos, vaqtni <code>05:30</code> yoki <code>22:00</code> kabi 24 soatlik formatda kiriting (masalan: <code>07:00</code>):",
            parse_mode="HTML"
        )
        return

    hour, minute = match.groups()
    normalized_time = f"{int(hour):02d}:{minute}"
    await state.update_data(check_in_time=normalized_time, required_energy=None, resource_url=None)
    await state.set_state(AddHabitFSM.target_days)
    await message.answer("Ushbu challenge davomiyligini tanlang (yoki kunlar sonini yozing):", reply_markup=kb.duration_kb)

# Skill uchun energiya tanlanganda:
@router.callback_query(AddHabitFSM.required_energy, F.data.startswith("energy_"))
async def process_energy_level(callback: CallbackQuery, state: FSMContext):
    _, energy = callback.data.split("_")
    await state.update_data(required_energy=energy, check_in_time=None)
    await state.set_state(AddHabitFSM.resource_url)
    await callback.message.edit_text(
        "🔗 <b>Ushbu ko‘nikmani o‘rganish uchun veb-sayt yoki havola bormi?</b>\n\n"
        "Masalan: <code>https://leetcode.com</code>, YouTube yoki maqola havolasi.\n"
        "Agar havola bo‘lmasa, quyidagi tugmani bosing:",
        reply_markup=kb.skip_link_kb,
        parse_mode="HTML"
    )
    await callback.answer()

# Link kiritilganda:
@router.message(AddHabitFSM.resource_url)
async def process_resource_url_text(message: Message, state: FSMContext):
    url_text = (message.text or "").strip()
    if not url_text.startswith("http://") and not url_text.startswith("https://"):
        url_text = "https://" + url_text
        
    parsed = urlparse(url_text)
    if not parsed.netloc or "." not in parsed.netloc or " " in url_text:
        await message.answer(
            "⚠️ <b>Havola manzili noto‘g‘ri kiritildi!</b>\n\n"
            "Iltimos, to‘g‘ri veb-sayt havolasini yuboring (masalan: <code>https://leetcode.com</code>) yoki havola bo'lmasa quyidagi tugmani bosing:",
            reply_markup=kb.skip_link_kb,
            parse_mode="HTML"
        )
        return

    await state.update_data(resource_url=url_text)
    await state.set_state(AddHabitFSM.target_days)
    await message.answer("Ushbu maqsad necha kunga mo'ljallangan (yoki kunlar sonini yozing)?", reply_markup=kb.duration_kb)

# Link o'tkazib yuborilganda:
@router.callback_query(AddHabitFSM.resource_url, F.data == "skip_link")
async def process_skip_resource_url(callback: CallbackQuery, state: FSMContext):
    await state.update_data(resource_url=None)
    await state.set_state(AddHabitFSM.target_days)
    await callback.message.edit_text("Ushbu maqsad necha kunga mo'ljallangan (yoki kunlar sonini yozing)?", reply_markup=kb.duration_kb)
    await callback.answer()

# Muddatni belgilash:
@router.callback_query(AddHabitFSM.target_days, F.data.startswith("days_"), F.data != "days_custom")
async def process_target_days_btn(callback: CallbackQuery, state: FSMContext):
    _, days_str = callback.data.split("_")
    days = int(days_str)
    await save_habit_with_days(callback.message, state, callback.from_user.id, days, is_callback=True)
    await callback.answer()

@router.callback_query(AddHabitFSM.target_days, F.data == "days_custom")
async def ask_custom_days(callback: CallbackQuery):
    await callback.message.edit_text(
        "✍️ <b>Maqsad muddatini kunlar sonida kiriting:</b>\n\n"
        "Faqat musbat butun son yuboring (masalan: <code>15</code>, <code>45</code>, <code>90</code>, <code>365</code>):",
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(AddHabitFSM.target_days)
async def process_custom_days_text(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer(
            "⚠️ <b>Noto‘g‘ri qiymat kiritildi!</b>\n\n"
            "Iltimos, faqat musbat butun son kiriting (masalan: <code>20</code>, <code>45</code>, <code>90</code>, <code>365</code>):",
            parse_mode="HTML"
        )
        return
    
    days = int(text)
    await save_habit_with_days(message, state, message.from_user.id, days, is_callback=False)

async def save_habit_with_days(event_message, state: FSMContext, user_id: int, days: int, is_callback: bool):
    data = await state.get_data()
    frequency = data.get("frequency", "every_day")
    
    await db.add_habit(
        user_id=user_id,
        title=data["title"],
        habit_type=data["habit_type"],
        check_in_time=data.get("check_in_time"),
        required_energy=data.get("required_energy"),
        target_days=days,
        resource_url=data.get("resource_url"),
        frequency=frequency
    )
    
    await state.clear()
    
    freq_label = frequency_label(frequency)
    link_info = f"\n🔗 <b>Havola:</b> {esc(data.get('resource_url'))}" if data.get("resource_url") else ""
    text = (
        f"✅ <b>Yangi odat muvaffaqiyatli saqlandi!</b>\n\n"
        f"📌 <b>Nomi:</b> {esc(data['title'])}\n"
        f"🎯 <b>Turi:</b> {'⏰ Qat’iy vaqtli (Challenge)' if data['habit_type'] == 'challenge' else '⚡ Ko‘nikma (Skill)'}\n"
        f"📅 <b>Qaytarilish tartibi:</b> {freq_label}\n"
        f"⏳ <b>Davomiyligi:</b> {days} kun{link_info}"
    )
    
    if is_callback:
        await event_message.edit_text(text, parse_mode="HTML")
    else:
        await event_message.answer(text, parse_mode="HTML")

# --- 9. STATISTIKA VA PROGRESS TRACKER ---
async def execute_show_stats(send_func, user_id: int):
    stats = await db.get_habit_stats(user_id, days=30)
    
    if not stats:
        await send_func(
            "📊 <b>Statistika:</b>\n\n"
            "Sizda hali birorta ham faol odat yo'q yoki ma'lumotlar kiritilmagan.\n"
            "Yangi odat qo'shish uchun <b>⚙️ Sozlamalar</b> bo‘limidan foydalaning.",
            parse_mode="HTML"
        )
        return
    
    report = "📊 <b>Oxirgi 30 kunlik Habit Tracker hisoboti:</b>\n\n"
    today = datetime.now(TASHKENT_TZ).date()
    period_start = today - timedelta(days=29)
    focus = await db.get_focus_minutes(user_id, period_start.isoformat(), today.isoformat())
    
    for s in stats:
        target = db.get_expected_in_period(s, period_start, today)
        completed = s["completed_count"]
        failed = s["failed_count"]
        micro = s["micro_count"] if "micro_count" in s.keys() else 0
        micro_note = f" (🟡 {micro} mikro)" if micro else ""
        
        percent = int((completed / target) * 100) if target > 0 else 0
        if percent > 100:
            percent = 100
            
        filled = int(percent / 10)
        progress_bar = "🟩" * filled + "⬜" * (10 - filled)
        
        icon = "⏰" if s["habit_type"] == "challenge" else "⚡"
        clean_title = html.escape(s["title"])
        streak = await db.get_habit_streak(s["id"])
        streak_badge = f" | 🔥 {streak} {db.streak_unit(s)} streak" if streak > 0 else ""
        freq_label = frequency_label(db._freq(s))
        focus_note = f"⏱ Fokus: {fmt_minutes(focus[s['id']])}\n" if focus.get(s["id"]) else ""
        
        report += (
            f"{icon} <b>{clean_title}</b> ({freq_label}){streak_badge}\n"
            f"✅ Bajarildi: <b>{completed}</b> marta{micro_note} | ❌ Qoldirildi: <b>{failed}</b> kun\n"
            f"📈 Samaradorlik: <b>{percent}%</b> (shu davrdagi reja: {target} marta)\n"
            f"{focus_note}"
            f"{progress_bar}\n\n"
        )
    if focus:
        report += f"⏱ <b>Jami fokus vaqti (30 kun):</b> {fmt_minutes(sum(focus.values()))}\n"
    
    kb_excel = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧠 Kayfiyat va natija tahlili (30 kun)", callback_data="insights_30")],
            [InlineKeyboardButton(text="🗓 Kalendar (13 hafta)", callback_data="heatmap_0")],
            [InlineKeyboardButton(text="📥 Oylik to'liq Excel hisobotini yuklab olish", callback_data="get_monthly_excel")]
        ]
    )
    
    await send_func(report, reply_markup=kb_excel, parse_mode="HTML")

@router.message(F.text.in_({"📊 Statistika (Tracker)", "📊 Statistika"}))
async def show_stats(message: Message):
    await execute_show_stats(message.answer, message.from_user.id)

@router.callback_query(F.data.startswith("heatmap_"))
async def handle_heatmap(callback: CallbackQuery):
    habit_id = int(callback.data.split("_")[1])
    habit = None
    if habit_id:
        habit = await db.get_habit_by_id(habit_id, callback.from_user.id)
        if not habit:
            await callback.answer("Bu odat topilmadi.", show_alert=True)
            return
    await callback.answer("Kalendar tayyorlanmoqda...")
    await db.log_event("heatmap_view", callback.from_user.id)
    png, pct = await build_heatmap(callback.from_user.id, habit)
    name = f"<b>{esc(habit['title'])}</b>" if habit else "<b>Barcha odatlar</b>"
    caption = (f"🗓 {name} — so‘nggi 13 hafta, natija {pct}%.\n"
               "🟩 to‘q yashil — to‘liq bajarilgan kun, 🟨 mikro, 🟥 qoldirilgan, 🟦 muzlatilgan.")
    await callback.message.answer_photo(BufferedInputFile(png, filename="kalendar.png"), caption=caption, parse_mode="HTML")

@router.callback_query(F.data == "insights_30")
async def handle_insights_30(callback: CallbackQuery):
    today = datetime.now(TASHKENT_TZ).date()
    text, _ = await build_insights(callback.from_user.id, today - timedelta(days=29), today)
    await db.log_event("insights_view", callback.from_user.id)
    if not text:
        await callback.message.answer(
            "🧠 Tahlil uchun hali ma'lumot yetarli emas. Bir necha kun odatlarni belgilab, kayfiyatni kiritib boring."
        )
    else:
        await callback.message.answer(f"🧠 <b>Oxirgi 30 kun tahlili</b>\n\n{text}", parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "get_monthly_excel")
async def handle_get_monthly_excel(callback: CallbackQuery):
    today = datetime.now(TASHKENT_TZ)
    result = await build_monthly_report(callback.from_user.id, today.year, today.month,
                                        "🎉 <b>Oylik ko'rsatkichlaringiz va natijangiz:</b>")
    if not result:
        await callback.message.answer("Ushbu oy uchun hali ma'lumotlar yetarli emas.")
        await callback.answer()
        return
    file, caption = result
    await callback.message.answer_document(document=file, caption=caption, parse_mode="HTML")
    await callback.answer()

# --- 10. SUPER ADMIN TEKSHIRUVLARI VA INLINE BUYRUQLAR ---
# --- 10. SUPER ADMIN TEKSHIRUVLARI VA TEST VOSITALARI ---
async def execute_admin_stats(target, is_callback: bool = False):
    stats = await db.get_system_stats()
    text = (
        "👑 <b>[ADMIN] Tizim Statistikasi:</b>\n\n"
        f"👥 <b>Real foydalanuvchilar soni:</b> {stats['total_users']} ta\n"
        f"🎯 <b>Jami faol odatlar:</b> {stats['active_habits']} ta\n"
        f"🏁 <b>Muvaffaqiyatli yakunlangan odatlar:</b> {stats['graduated_habits']} ta\n"
        f"✅ <b>Jami bajarilgan qadamlar:</b> {stats['completed_logs']} marta\n"
        f"⚡ <b>Qayd etilgan kayfiyatlar:</b> {stats['total_moods']} marta\n\n"
        "🔒 <i>Foydalanuvchilarning shaxsiy ma'lumotlari (ism, username, ID yoki odatlari) to‘liq maxfiy saqlanadi va interfeysda ko‘rsatilmaydi.</i>"
    )
    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Sozlamalar paneliga qaytish", callback_data="back_to_settings")]
    ])
    if is_callback:
        try:
            await target.edit_text(text, reply_markup=back_kb, parse_mode="HTML")
        except Exception:
            await target.answer(text, reply_markup=back_kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=back_kb, parse_mode="HTML")

async def execute_test_graduation(event_obj, user_id: int):
    graduating_habits = await db.get_graduating_habits()
    total_graduating = len(graduating_habits) if graduating_habits else 0
    admin_habits = await db.get_user_habits(user_id)
    admin_graduating = [h for h in (graduating_habits or []) if h["user_id"] == user_id]

    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Sozlamalar paneliga qaytish", callback_data="back_to_settings")]
    ])
    is_callback = isinstance(event_obj, CallbackQuery)
    target = event_obj.message if is_callback else event_obj

    if not admin_graduating:
        text = (
            "🏆 <b>Bitiruv (Graduation) tahlili:</b>\n\n"
            f"🌐 Tizimda bugun muddati to‘lgan odatlar soni: <b>{total_graduating} ta</b>\n"
            "<i>(Eslatma: Har kuni 21:55 da har bir foydalanuvchiga shaxsiy yuboriladi, maxfiylik sabab boshqa foydalanuvchilar ma'lumotlari ko‘rsatilmaydi).</i>\n\n"
        )
        if admin_habits:
            text += "📋 <b>Sizning shaxsiy odatlaringiz holati:</b>\n"
            for h in admin_habits:
                try:
                    created = datetime.strptime(h["created_at"], "%Y-%m-%d").date()
                    passed = (datetime.now(TASHKENT_TZ).date() - created).days
                    left = max(0, h["target_days"] - passed)
                    clean_title = html.escape(h["title"])
                    text += f"• <b>{clean_title}</b>: {passed}/{h['target_days']} kun o‘tdi (Qolgan: {left} kun)\n"
                except Exception:
                    clean_title = html.escape(h["title"])
                    text += f"• <b>{clean_title}</b>: reja {h['target_days']} kun\n"
        else:
            text += "Sizda hali birorta ham faol odat mavjud emas."
        
        if is_callback:
            try:
                await target.edit_text(text, reply_markup=back_kb, parse_mode="HTML")
            except Exception:
                await target.answer(text, reply_markup=back_kb, parse_mode="HTML")
        else:
            await target.answer(text, reply_markup=back_kb, parse_mode="HTML")
        return

    # Faqat adminning o'zining muddati to'lgan odatlarini ko'rsatadi
    for h in admin_graduating:
        stats = await db.get_habit_lifetime_stats(h["id"], user_id)
        completed = stats["completed_count"] if stats else 0
        expected = db.get_habit_expected_target(h)
        percent = min(100.0, round((completed / expected) * 100, 1)) if expected > 0 else 0.0
        reward_msg = get_reward_details(percent)
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        clean_title = html.escape(h["title"])
        text = (
            f"🏆 <b>[SHAXSIY TEST] MAQSAD MUDDATI YAKUNLANDI!</b>\n\n"
            f"{icon} <b>Odat:</b> {clean_title}\n"
            f"⏳ <b>Rejalashtirilgan muddat:</b> {h['target_days']} kun\n"
            f"🎯 <b>Kutilgan reja:</b> {expected} marta\n"
            f"✅ <b>Amalda bajarildi:</b> {completed} marta\n"
            f"📈 <b>Umumiy samaradorlik:</b> {percent}%\n\n"
            f"{reward_msg}"
        )
        await target.answer(text, reply_markup=kb.make_graduation_keyboard(h["id"], h["target_days"]), parse_mode="HTML")

async def execute_test_notifications(event_obj, user_id: int):
    habits = await db.get_user_habits(user_id)
    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Sozlamalar paneliga qaytish", callback_data="back_to_settings")]
    ])
    is_callback = isinstance(event_obj, CallbackQuery)
    target = event_obj.message if is_callback else event_obj

    if not habits:
        text = (
            "🔔 <b>Eslatmalarni tekshirish:</b>\n\n"
            "Sizda hali birorta ham faol odat yo'q. Eslatmalarni test qilish uchun avval Challenge yoki Skill qo'shing."
        )
        if is_callback:
            try:
                await target.edit_text(text, reply_markup=back_kb, parse_mode="HTML")
            except Exception:
                await target.answer(text, reply_markup=back_kb, parse_mode="HTML")
        else:
            await target.answer(text, reply_markup=back_kb, parse_mode="HTML")
        return

    challenges = [h for h in habits if h["habit_type"] == "challenge"]
    skills = [h for h in habits if h["habit_type"] == "skill"]

    sent_any = False
    if challenges:
        ch = challenges[0]
        kb_ch = kb.make_check_kb(ch["id"], db.get_today_tashkent(), "✅ Ha, bajardim", "❌ Yo'q / Kechikdim", snooze=True)
        clean_title = html.escape(ch["title"])
        msg_text = f"⏰ <b>[TEST BILDIRISHNOMA - Challenge] Vaqt bo'ldi!</b>\n\n📌 <i>{clean_title}</i> vazifasini bajardingizmi?"
        await target.answer(msg_text, reply_markup=kb_ch, parse_mode="HTML")
        sent_any = True

    if skills:
        sk = skills[0]
        kb_sk = kb.make_check_kb(sk["id"], db.get_today_tashkent())
        link_info = f"\n🔗 Resurs: {html.escape(sk['resource_url'])}" if sk["resource_url"] else ""
        clean_title = html.escape(sk["title"])
        msg_text = (
            f"🌙 <b>[TEST BILDIRISHNOMA - Skill] Kun yakuni (22:00) tekshiruvi:</b>\n\n"
            f"🎯 <b>{clean_title}</b> ko‘nikmasi bo‘yicha bugun shug‘ullandingizmi?{link_info}"
        )
        await target.answer(msg_text, reply_markup=kb_sk, parse_mode="HTML")
        sent_any = True

    if sent_any and is_callback:
        try:
            await target.edit_text("✅ <b>Eslatma kartochkalari test uchun yuborildi!</b>", reply_markup=back_kb, parse_mode="HTML")
        except Exception:
            pass

# 1. Baza statistikasi (Inline tugma va buyruqlar: /admin_stats, /admin_state, /admin_status)
@router.callback_query(F.data == "admin_cmd_stats", admin_only)
async def handle_admin_cmd_stats(callback: CallbackQuery):
    await execute_admin_stats(callback.message, is_callback=True)
    await callback.answer()

@router.message(Command("admin_stats", "admin_state", "admin_status"))
async def cmd_admin_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_admin_stats(message, is_callback=False)

# 2. Oylik hisobot testi (Inline tugma va /monthly_report)
async def execute_admin_monthly(target: Message, user_id: int):
    today = datetime.now(TASHKENT_TZ)
    result = await build_monthly_report(user_id, today.year, today.month,
                                        "👑 <b>[ADMIN TEST] Oylik ko'rsatkichlaringiz va natijangiz:</b>")
    if not result:
        back_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")]
        ])
        await target.answer("ℹ️ Ushbu oy uchun hali ma'lumotlar yetarli emas.", reply_markup=back_kb)
        return
    file, caption = result
    await target.answer_document(document=file, caption=caption, parse_mode="HTML")

@router.callback_query(F.data == "admin_test_monthly", admin_only)
async def handle_admin_test_monthly(callback: CallbackQuery):
    await execute_admin_monthly(callback.message, callback.from_user.id)
    await callback.answer()

@router.message(Command("monthly_report"))
async def test_monthly_report(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_admin_monthly(message, message.from_user.id)

# 3. Haftalik hisobot testi (Inline tugma va /test_weekly_report)
async def execute_admin_weekly(target: Message, user_id: int):
    result = await build_weekly_report(user_id, datetime.now(TASHKENT_TZ),
                                       "👑 <b>[ADMIN TEST] Haftalik tahlil</b>", skip_empty=False)
    file, caption, insights_text = result
    if insights_text:
        await target.answer(insights_text, parse_mode="HTML")
    await target.answer_document(document=file, caption=caption, parse_mode="HTML")

@router.callback_query(F.data == "admin_test_weekly", admin_only)
async def handle_admin_test_weekly(callback: CallbackQuery):
    await execute_admin_weekly(callback.message, callback.from_user.id)
    await callback.answer()

@router.message(Command("test_weekly_report"))
async def cmd_test_weekly_report(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_admin_weekly(message, message.from_user.id)

# 4. Bitiruv tahlili testi (Inline tugma va /test_graduation)
@router.callback_query(F.data == "admin_test_graduation", admin_only)
async def handle_admin_test_graduation(callback: CallbackQuery):
    await execute_test_graduation(callback, callback.from_user.id)
    await callback.answer()

@router.message(Command("test_graduation"))
async def cmd_test_graduation(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_test_graduation(message, message.from_user.id)

# 5. Bildirishnomalar testi (Inline tugma va /test_notifications)
@router.callback_query(F.data == "admin_test_notifications", admin_only)
async def handle_admin_test_notifications(callback: CallbackQuery):
    await execute_test_notifications(callback, callback.from_user.id)
    await callback.answer()

@router.message(Command("test_notifications"))
async def cmd_test_notifications(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_test_notifications(message, message.from_user.id)

# --- 11. ODAT MUDDATI TUGAGANDAGI AMALLAR (UZAYTIRISH / ARXIV) ---
@router.callback_query(F.data.startswith("extendhabit_"))
async def handle_extend_habit(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    days = int(parts[2]) if len(parts) > 2 else 30
    if not 1 <= days <= 3650:
        days = 30
    await db.extend_habit(habit_id, callback.from_user.id, days)
    await callback.message.edit_text(
        f"🎉 <b>Ajoyib qaror!</b> Ushbu odat yana <b>{days} kunlik</b> yangi muddatga muvaffaqiyatli uzaytirildi. "
        f"O‘sishda va barqarorlikda davom eting! 🚀",
        parse_mode="HTML"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("archivehabit_"))
async def handle_archive_habit(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await db.archive_habit(habit_id, callback.from_user.id)
    await callback.message.edit_text(
        "🏁 <b>Tabriklaymiz!</b> Ushbu maqsad muvaffaqiyatli zabt etildi va faxriy arxivga o‘tkazildi. "
        "Yangi yuksak marralar sari olg‘a! 🌟",
        parse_mode="HTML"
    )
    await callback.answer()

# --- 12. GURUH CHALLENGE'LARI ---
# Ichki router: menyu tugmasi bosilganda FSM'ni tozalaydigan middleware va /cancel unga ham ta'sir qiladi.
router.include_router(chl.router)

# --- 13. ADMIN: analitika, fikr-mulohaza, matnlarni boshqarish ---
router.include_router(adm.router)
