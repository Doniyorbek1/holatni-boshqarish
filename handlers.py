import os
import re
import asyncio
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta
import calendar
import html
import zoneinfo

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext

from excel_reporter import create_monthly_excel_report, create_weekly_excel_report, get_reward_details
import database as db
from states import AddHabitFSM, EditHabitFSM
import keyboards as kb

from dotenv import load_dotenv
load_dotenv()

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5

def is_admin(user_id: int) -> bool:
    admin_id = os.getenv("ADMIN_ID")
    return bool(admin_id and str(user_id) == str(admin_id).strip())

router = Router()

# Aktiv fokus rejimi sessiyalari (user_id -> {"task": Task, "end_time": datetime, "minutes": int})
ACTIVE_FOCUS = {}

# Kayfiyat tavsiyalari bazasi
MOOD_ADVICE = {
    "mood_high": {
        "text": "⚡ **Yuqori energiya!** Katta kuch va diqqat talab qiladigan vazifalaringiz:",
        "energy": "high"
    },
    "mood_focus": {
        "text": "🎯 **Fokuslangan & Xotirjam!** Chuqur diqqat va o‘rganishga oid vazifalaringiz:",
        "energy": "focus"
    },
    "mood_neutral": {
        "text": "😐 **Oddiy holat.** Katta bosimsiz rejadagi odatiy mashg‘ulotlaringiz:",
        "energy": "neutral"
    },
    "mood_fatigued": {
        "text": "😴 **Charchoq sezilmoqda.** O‘zingizni zo‘riqtirmay bajaradigan yengil vazifalaringiz:",
        "energy": "fatigued"
    },
    "mood_low": {
        "text": "😔 **Ruhiy dam olish vaqti.** Xotirjamlik va o‘zingizni tiklashga oid vazifalaringiz:",
        "energy": "low"
    }
}

# Zaxira (Default) tavsiyalar va Mikro-odatlar bazasi
DEFAULT_ADVICE = {
    "high": [
        "🚀 Bugun eng qiyin yoki uzoq vaqt kechiktirib yurgan 1 ta muhim vazifangizni boshlang!",
        "💡 50 daqiqalik chuqur fokus rejimini yoqing va hech narsaga chalg‘imay ishlang.",
        "🔥 Yangi va murakkab mavzuni o‘rganish uchun ayni qulay fursat!"
    ],
    "focus": [
        "📖 20 daqiqa hech narsaga chalg‘imay, kitob yoki sohangizga oid maqola o‘qing.",
        "🎯 Kun tartibidagi eng asosiy vazifani mayda qismlarga bo‘lib, ketma-ket bajaring.",
        "✍️ Fikrlaringizni tartibga solish uchun 5 daqiqa kundalik yoki reja yozing."
    ],
    "neutral": [
        "📋 Rejadagi odatiy kundalik vazifalaringizni xotirjam, shoshilmasdan bajaring.",
        "🚶‍♂️ 10-15 daqiqa toza havoda sayr qiling yoki yengil jismoniy mashq bajaring.",
        "🎧 Yoqimli musiqa yoki foydali podkast eshiting."
    ],
    "fatigued": [
        "😴 **Mikro-qadam tavsiyasi:** Bugun o‘zingizni majburlamang! Odatlaringizni butunlay tashlab qo'ymaslik uchun bor-yo‘g‘i 5 daqiqa bajaring yoki 1 bet o‘qing — streak uzilmasa bo‘lgani.",
        "💧 Bir stakan toza suv iching va ko‘zlaringizni 5 daqiqaga yuming.",
        "🧘 Yengil cho‘zilish (stretching) mashqlarini qiling yoki 15 daqiqa uxlab oling."
    ],
    "low": [
        "🌱 **O‘zingizga ruxsat bering:** Har kuni 100% kuchli bo‘lish shart emas. Bugun o‘zingizga e'tibor qaratadigan kun.",
        "🌬 **4-7-8 nafas mashqi:** 4 soniya nafas oling, 7 soniya ushlab turing, 8 soniya davomida sekin chiqaring.",
        "☕ Xushbo‘y choy tayyorlang, iliq dush qabul qiling va ruhiyatingizni tinchlantiring."
    ]
}

FREQUENCY_NAMES = {
    "every_day": "🔄 Har kuni",
    "alternate": "🔀 Kun ora",
    "odd_days": "📅 Toq kunlar (D-Ch-J)",
    "even_days": "📅 Juft kunlar (S-P-Sh)",
    "once_week": "🗓 Haftada 1 kun"
}

# --- 1. START KOMANDASI ---
@router.message(CommandStart())
async def cmd_start(message: Message):
    await db.add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await message.answer(
        f"Assalomu alaykum, {message.from_user.first_name}!\n\n"
        "Men sizning kayfiyatingizga mos tavsiyalar beruvchi va odatlaringizni uzluksiz (streak) kuzatib boruvchi shaxsiy yordamchingizman.\n\n"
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

    await db.log_mood(callback.from_user.id, mood_key)
    
    habits = await db.get_user_habits(callback.from_user.id, habit_type="skill")
    matching_habits = [h for h in habits if h["required_energy"] == info["energy"]]
    
    response = f"{info['text']}\n\n"
    
    # Mikro-odat eslatmasi (charchoq yoki tushkunlik paytida)
    if info["energy"] in ("fatigued", "low"):
        response += "💡 *Mikro-odat eslatmasi: Bugun quvvatingiz kam bo‘lsa, odatni butunlay qoldirmaslik uchun atigi 5 daqiqa bajaring — zanjir (streak) uzilmasin!*\n\n"

    if matching_habits:
        response += "👇 **Sizning ushbu kayfiyatga mos ko‘nikmalaringiz (batafsil ko'rish uchun bosing):**"
        inline_kb = kb.make_mood_skills_keyboard(matching_habits)
        await callback.message.edit_text(response, reply_markup=inline_kb, parse_mode="Markdown")
    else:
        # Zaxira tavsiyalar (Default Advice)
        response += "Ushbu toifada hali shaxsiy ko‘nikmalaringiz yo‘q.\n\n"
        response += "💡 **Siz uchun zaxira tavsiyalar:**\n"
        for adv in DEFAULT_ADVICE.get(info["energy"], []):
            response += f"• {adv}\n"
        
        kb_add = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Yangi ko‘nikma kiritish", callback_data="settings_add_habit")],
                [InlineKeyboardButton(text="🔙 Boshqa kayfiyat tanlash", callback_data="back_to_mood")]
            ]
        )
        await callback.message.edit_text(response, reply_markup=kb_add, parse_mode="Markdown")
        
    await callback.answer()

# --- 3. SKILL TAFSILOTLARI VA MENYUSI ---
async def get_habit_card_content(habit):
    streak = await db.get_habit_streak(habit["id"])
    freq_label = FREQUENCY_NAMES.get(habit["frequency"] if "frequency" in habit.keys() else "every_day", "🔄 Har kuni")
    icon = "⏰" if habit["habit_type"] == "challenge" else "⚡"
    
    text = (
        f"{icon} **Odat:** {habit['title']}\n"
        f"🎯 **Turi:** {'Challenge (Qatʼiy vaqtli)' if habit['habit_type'] == 'challenge' else 'Skill (Ko‘nikma)'}\n"
        f"📅 **Qaytarilish tartibi:** {freq_label}\n"
    )
    if habit["habit_type"] == "challenge":
        text += f"⏰ **Eslatish vaqti:** {habit['check_in_time']}\n"
    else:
        energy_disp = (habit["required_energy"] or "noma'lum").capitalize()
        text += f"⚡ **Energiya toifasi:** {energy_disp}\n"
        if habit["resource_url"]:
            text += f"🔗 **Havola:** {habit['resource_url']}\n"
            
    text += (
        f"⏳ **Rejalashtirilgan muddat:** {habit['target_days']} kun\n"
        f"🔥 **Joriy Streak:** {streak} kun uzluksiz\n"
    )
    return text

@router.callback_query(F.data.startswith("skillview_"))
async def view_skill_detail(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit = await db.get_habit_by_id(int(habit_id_str))
    
    if not habit or not habit["is_active"]:
        await callback.message.edit_text("Bu odat mavjud emas yoki safdan chiqarilgan.")
        await callback.answer()
        return

    streak = await db.get_habit_streak(int(habit_id_str))
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlashingiz mumkin:"
    
    await callback.message.edit_text(text, reply_markup=kb.make_skill_card_keyboard(habit, streak=streak), parse_mode="Markdown")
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
    await callback.message.edit_text("🗑 **Ushbu odat faol odatlaringiz safidan chiqarildi.**", reply_markup=kb_back, parse_mode="Markdown")
    await callback.answer()

# --- 4. CHECK-IN VA STREAK TAQDIRLASH ---
async def execute_daily_check_in(send_func, user_id: int):
    habits = await db.get_user_habits(user_id)
    if not habits:
        await send_func("Sizda hali birorta ham faol odat yo'q.")
        return

    today_date = datetime.now(TASHKENT_TZ).date()
    # Faqat bugun rejalashtirilgan odatlarni filtrlash
    due_habits = [h for h in habits if db.is_habit_scheduled_for_date(h, today_date)]

    if not due_habits:
        await send_func("Bugun uchun rejalashtirilgan maxsus vazifalar yo‘q. Maroqli dam oling! ☕")
        return

    for h in due_habits:
        streak = await db.get_habit_streak(h["id"])
        streak_badge = f" [🔥 {streak}]" if streak > 0 else ""
        kb_inline = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="✅ Bajarildi", callback_data=f"check_{h['id']}_1"),
                InlineKeyboardButton(text="❌ Bajarilmadi", callback_data=f"check_{h['id']}_0")
            ]]
        )
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        await send_func(f"{icon} **{h['title']}**{streak_badge} — Bugun bajardingizmi?", reply_markup=kb_inline, parse_mode="Markdown")

@router.message(F.text == "🌙 Kunlik hisobot (Check-in)")
async def daily_check_in(message: Message):
    await execute_daily_check_in(message.answer, message.from_user.id)

@router.callback_query(F.data.startswith("check_"))
async def handle_check(callback: CallbackQuery):
    _, habit_id_str, status_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    status = int(status_str)
    
    await db.log_habit_status(habit_id, callback.from_user.id, status)
    
    if status == 1:
        streak = await db.get_habit_streak(habit_id)
        if streak >= 7:
            result = f"✅ Bajarildi deb belgilandi!\n\n🔥🔥 **{streak} kunlik uzluksizlik (Streak)!** Temir intizomingiz tahsinga loyiq!"
        elif streak >= 2:
            result = f"✅ Bajarildi deb belgilandi!\n\n🔥 **{streak} kunlik streak!** Ajoyib barqarorlik, to‘xtamang!"
        else:
            result = "✅ Bajarildi deb belgilandi! (Bugungi qadam qo‘yildi)"
    else:
        result = "❌ Bajarilmadi deb belgilandi.\n\n🌱 *Hechqisi yo‘q, 2 kun ketma-ket qoldirmaslik qoidasiga amal qilamiz!*"

    base_text = callback.message.text or ""
    if "\n\n👉" in base_text:
        base_text = base_text.split("\n\n👉")[0]
        
    await callback.message.edit_text(f"{base_text}\n\n👉 {result}", reply_markup=None, parse_mode="Markdown")
    await callback.answer()

# --- 5. FOKUS REJIMI (POMODORO) ---
async def run_focus_session(bot: Bot, user_id: int, minutes: int):
    try:
        await asyncio.sleep(minutes * 60)
        if user_id in ACTIVE_FOCUS:
            del ACTIVE_FOCUS[user_id]
            await bot.send_message(
                chat_id=user_id,
                text=(
                    f"🎉 **Fokus vaqti yakunlandi! ({minutes} daqiqa)**\n\n"
                    "Tasanno! Siz belgilangan vaqtni 100% diqqat bilan o‘tkazdingiz. "
                    "Endi 5 daqiqa ko‘zlaringizni va tanangizni dam oldiring. ☕"
                ),
                parse_mode="Markdown"
            )
    except asyncio.CancelledError:
        pass
    except Exception:
        pass

@router.message(F.text == "⏱ Fokus rejimi")
async def show_focus_menu(message: Message):
    user_id = message.from_user.id
    if user_id in ACTIVE_FOCUS:
        session = ACTIVE_FOCUS[user_id]
        end_time_str = session["end_time"].strftime("%H:%M")
        kb_stop = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="🛑 Fokusni to'xtatish", callback_data="focus_stop")
            ]]
        )
        await message.answer(
            f"⏱ **Sizda hozir faol fokus rejimi davom etmoqda!**\n\n"
            f"⏳ **Tugash vaqti:** `{end_time_str}` ({session['minutes']} daqiqalik sessiya)\n"
            f"Diqqatni bir joyga jamlashda davom eting!",
            reply_markup=kb_stop,
            parse_mode="Markdown"
        )
    else:
        await message.answer(
            "⏱ **Fokus rejimi (Pomodoro):**\n\n"
            "Diqqatingizni qancha vaqt faqat vazifaga qaratmoqchisiz? Vaqtni tanlang:",
            reply_markup=kb.focus_menu_kb
        )

@router.callback_query(F.data.startswith("focus_start_"))
async def handle_focus_start(callback: CallbackQuery, bot: Bot):
    _, _, mins_str = callback.data.split("_")
    minutes = int(mins_str)
    user_id = callback.from_user.id
    
    if user_id in ACTIVE_FOCUS:
        await callback.answer("Sizda allaqachon faol fokus rejimi mavjud!", show_alert=True)
        return

    now = datetime.now(TASHKENT_TZ)
    end_time = now + timedelta(minutes=minutes)
    end_time_str = end_time.strftime("%H:%M")
    
    task = asyncio.create_task(run_focus_session(bot, user_id, minutes))
    ACTIVE_FOCUS[user_id] = {
        "task": task,
        "end_time": end_time,
        "minutes": minutes
    }
    
    kb_stop = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="🛑 Fokusni to'xtatish", callback_data="focus_stop")
        ]]
    )
    
    text = (
        f"⏱ **Fokus rejimi yoqildi! ({minutes} daqiqa)**\n\n"
        f"🎯 *Barcha chalg'ituvchi omillarni chetga suring va faqat muhim vazifangiz bilan shug'ullaning!*\n\n"
        f"⏳ **Tugash vaqti:** `{end_time_str}`"
    )
    await callback.message.edit_text(text, reply_markup=kb_stop, parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data == "focus_stop")
async def handle_focus_stop(callback: CallbackQuery):
    user_id = callback.from_user.id
    if user_id in ACTIVE_FOCUS:
        session = ACTIVE_FOCUS.pop(user_id)
        session["task"].cancel()
        await callback.message.edit_text("🛑 **Fokus rejimi to'xtatildi.** Hechqisi yo'q, keyinroq yana davom ettirishingiz mumkin!", parse_mode="Markdown")
    else:
        await callback.message.edit_text("Faol fokus rejimi topilmadi.")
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

    text = "📋 **Sizning barcha odatlaringiz:**\n\nTafsilotlarni ko‘rish yoki tahrirlash uchun odat ustiga bosing:"
    await callback.message.edit_text(text, reply_markup=kb.make_manage_habits_keyboard(habits), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("managehabit_"))
async def manage_single_habit_handler(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    habit = await db.get_habit_by_id(habit_id)
    if not habit or not habit["is_active"]:
        await callback.message.edit_text("Bu odat mavjud emas yoki safdan chiqarilgan.")
        await callback.answer()
        return

    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await callback.message.edit_text(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="Markdown")
    await callback.answer()

# --- 7. ODATNI TAHRIRLASH (EDIT FSM) ---
async def show_updated_habit_card(message: Message, habit):
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await message.answer(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="Markdown")

async def refresh_habit_card_callback(callback: CallbackQuery, habit):
    text = await get_habit_card_content(habit)
    text += "\nQuyidagi amallardan birini tanlang:"
    await callback.message.edit_text(text, reply_markup=kb.make_edit_habit_options_kb(habit), parse_mode="Markdown")

# Nomni tahrirlash
@router.callback_query(F.data.startswith("edithabit_title_"))
async def start_edit_title(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    await state.set_state(EditHabitFSM.waiting_title)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("✍️ **Odat uchun yangi nom kiriting:**", parse_mode="Markdown")
    await callback.answer()

@router.message(EditHabitFSM.waiting_title)
async def process_edit_title(message: Message, state: FSMContext):
    data = await state.get_data()
    habit_id = data["habit_id"]
    new_title = message.text.strip()
    await db.update_habit_field(habit_id, message.from_user.id, "title", new_title)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id)
    await message.answer(f"✅ Odat nomi yangilandi: **{new_title}**", parse_mode="Markdown")
    await show_updated_habit_card(message, habit)

# Chastotani tahrirlash
@router.callback_query(F.data.startswith("edithabit_freq_"))
async def show_edit_frequency_kb(callback: CallbackQuery):
    _, _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await callback.message.edit_text(
        "📅 **Yangi qaytarilish tartibini (chastotani) tanlang:**",
        reply_markup=kb.make_frequency_edit_kb(habit_id),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("setfreq_"))
async def process_set_frequency(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    freq = "_".join(parts[2:])
    await db.update_habit_field(habit_id, callback.from_user.id, "frequency", freq)
    habit = await db.get_habit_by_id(habit_id)
    freq_label = FREQUENCY_NAMES.get(freq, freq)
    await callback.answer(f"Chastota yangilandi: {freq_label}")
    await refresh_habit_card_callback(callback, habit)

# Eslatish vaqtini tahrirlash (Challenge)
@router.callback_query(F.data.startswith("edithabit_time_"))
async def start_edit_time(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    await state.set_state(EditHabitFSM.waiting_time)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("⏰ **Yangi eslatish vaqtini kiriting** (Format: `05:30` yoki `22:00`):", parse_mode="Markdown")
    await callback.answer()

@router.message(EditHabitFSM.waiting_time)
async def process_edit_time(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip().replace(".", ":")
    match = re.match(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$", raw_text)
    if not match:
        await message.answer("⚠️ Vaqt formati noto‘g‘ri! Format: `05:30` yoki `22:00`:", parse_mode="Markdown")
        return
    hour, minute = match.groups()
    normalized_time = f"{int(hour):02d}:{minute}"
    data = await state.get_data()
    habit_id = data["habit_id"]
    await db.update_habit_field(habit_id, message.from_user.id, "check_in_time", normalized_time)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id)
    await message.answer(f"✅ Eslatish vaqti yangilandi: `{normalized_time}`", parse_mode="Markdown")
    await show_updated_habit_card(message, habit)

# Energiyani tahrirlash (Skill)
@router.callback_query(F.data.startswith("edithabit_energy_"))
async def show_edit_energy_kb(callback: CallbackQuery):
    _, _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await callback.message.edit_text(
        "⚡ **Yangi energiya toifasini tanlang:**",
        reply_markup=kb.make_energy_edit_kb(habit_id),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("setenergy_"))
async def process_set_energy(callback: CallbackQuery):
    parts = callback.data.split("_")
    habit_id = int(parts[1])
    energy = parts[2]
    await db.update_habit_field(habit_id, callback.from_user.id, "required_energy", energy)
    habit = await db.get_habit_by_id(habit_id)
    await callback.answer("Energiya toifasi yangilandi!")
    await refresh_habit_card_callback(callback, habit)

# Havolani tahrirlash (Skill)
@router.callback_query(F.data.startswith("edithabit_url_"))
async def start_edit_url(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    await state.set_state(EditHabitFSM.waiting_url)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text(
        "🔗 **Yangi havolani yuboring** (yoki havolani olib tashlash uchun `yoq` deb yozing):",
        parse_mode="Markdown"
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
            await message.answer("⚠️ Havola manzili noto‘g‘ri! Qaytadan kiriting yoki `yoq` deb yozing:")
            return
        new_url = raw_text

    await db.update_habit_field(habit_id, message.from_user.id, "resource_url", new_url)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id)
    await message.answer("✅ Havola muvaffaqiyatli yangilandi!")
    await show_updated_habit_card(message, habit)

# Muddatni tahrirlash
@router.callback_query(F.data.startswith("edithabit_days_"))
async def start_edit_days(callback: CallbackQuery, state: FSMContext):
    _, _, habit_id_str = callback.data.split("_")
    await state.set_state(EditHabitFSM.waiting_days)
    await state.update_data(habit_id=int(habit_id_str))
    await callback.message.edit_text("⏳ **Yangi muddatni kunlar sonida kiriting** (masalan: `30`, `60`, `90`):", parse_mode="Markdown")
    await callback.answer()

@router.message(EditHabitFSM.waiting_days)
async def process_edit_days(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer("⚠️ Faqat musbat butun son kiriting (masalan: `30`, `90`):")
        return
    days = int(text)
    data = await state.get_data()
    habit_id = data["habit_id"]
    await db.update_habit_field(habit_id, message.from_user.id, "target_days", days)
    await state.clear()
    habit = await db.get_habit_by_id(habit_id)
    await message.answer(f"✅ Muddat yangilandi: **{days} kun**", parse_mode="Markdown")
    await show_updated_habit_card(message, habit)

# --- 8. YANGI ODAT QO'SHISH (FSM BOSQICHLARI) ---
@router.callback_query(F.data == "settings_add_habit")
async def start_add_habit_from_settings(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddHabitFSM.title)
    await callback.message.edit_text(
        "➕ **Yangi odat nomini kiriting:**\n\n(Masalan: *Ertalab 5:00 da uyg'onish* yoki *1 soat Python*)",
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AddHabitFSM.title)
async def process_habit_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text.strip())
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
    await state.update_data(frequency=freq)
    data = await state.get_data()
    
    if data["habit_type"] == "challenge":
        await state.set_state(AddHabitFSM.check_in_time)
        await callback.message.edit_text(
            "Bot bu vazifa bajarilganini har kuni soat nechada so'rasin?\n(Format: `05:30` yoki `22:00`)",
            parse_mode="Markdown"
        )
    else:
        await state.set_state(AddHabitFSM.required_energy)
        await callback.message.edit_text("Ushbu ko'nikma qanday energiya talab qiladi?", reply_markup=kb.energy_level_kb)
    await callback.answer()

# Challenge uchun vaqt kiritilganda:
@router.message(AddHabitFSM.check_in_time)
async def process_check_in_time(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip().replace(".", ":")
    match = re.match(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$", raw_text)
    if not match:
        await message.answer(
            "⚠️ **Vaqt formati noto‘g‘ri!**\n\n"
            "Iltimos, vaqtni `05:30` yoki `22:00` kabi 24 soatlik formatda kiriting (masalan: `07:00`):",
            parse_mode="Markdown"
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
        "🔗 **Ushbu ko‘nikmani o‘rganish uchun veb-sayt yoki havola bormi?**\n\n"
        "Masalan: `https://leetcode.com`, YouTube yoki maqola havolasi.\n"
        "Agar havola bo‘lmasa, quyidagi tugmani bosing:",
        reply_markup=kb.skip_link_kb,
        parse_mode="Markdown"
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
            "⚠️ **Havola manzili noto‘g‘ri kiritildi!**\n\n"
            "Iltimos, to‘g‘ri veb-sayt havolasini yuboring (masalan: `https://leetcode.com`) yoki havola bo'lmasa quyidagi tugmani bosing:",
            reply_markup=kb.skip_link_kb,
            parse_mode="Markdown"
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
        "✍️ **Maqsad muddatini kunlar sonida kiriting:**\n\n"
        "Faqat musbat butun son yuboring (masalan: `15`, `45`, `90`, `365`):",
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AddHabitFSM.target_days)
async def process_custom_days_text(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer(
            "⚠️ **Noto‘g‘ri qiymat kiritildi!**\n\n"
            "Iltimos, faqat musbat butun son kiriting (masalan: `20`, `45`, `90`, `365`):",
            parse_mode="Markdown"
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
    
    freq_label = FREQUENCY_NAMES.get(frequency, "🔄 Har kuni")
    link_info = f"\n🔗 **Havola:** {data.get('resource_url')}" if data.get("resource_url") else ""
    text = (
        f"✅ **Yangi odat muvaffaqiyatli saqlandi!**\n\n"
        f"📌 **Nomi:** {data['title']}\n"
        f"🎯 **Turi:** {'⏰ Qat’iy vaqtli (Challenge)' if data['habit_type'] == 'challenge' else '⚡ Ko‘nikma (Skill)'}\n"
        f"📅 **Qaytarilish tartibi:** {freq_label}\n"
        f"⏳ **Davomiyligi:** {days} kun{link_info}"
    )
    
    if is_callback:
        await event_message.edit_text(text, parse_mode="Markdown")
    else:
        await event_message.answer(text, parse_mode="Markdown")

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
    
    for s in stats:
        target = db.get_habit_expected_target(s, days_limit=30)
        completed = s["completed_count"]
        failed = s["failed_count"]
        
        percent = int((completed / target) * 100) if target > 0 else 0
        if percent > 100:
            percent = 100
            
        filled = int(percent / 10)
        progress_bar = "🟩" * filled + "⬜" * (10 - filled)
        
        icon = "⏰" if s["habit_type"] == "challenge" else "⚡"
        clean_title = html.escape(s["title"])
        streak = await db.get_habit_streak(s["id"])
        streak_badge = f" | 🔥 {streak} kun streak" if streak > 0 else ""
        freq_label = FREQUENCY_NAMES.get(s["frequency"] if "frequency" in s.keys() else "every_day", "🔄 Har kuni")
        
        report += (
            f"{icon} <b>{clean_title}</b> ({freq_label}){streak_badge}\n"
            f"✅ Bajarildi: <b>{completed}</b> marta | ❌ Qoldirildi: <b>{failed}</b> kun\n"
            f"📈 Samaradorlik: <b>{percent}%</b> (30 kunlik reja: {target} marta)\n"
            f"{progress_bar}\n\n"
        )
    
    kb_excel = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="📥 Oylik to'liq Excel hisobotini yuklab olish", callback_data="get_monthly_excel")
        ]]
    )
    
    await send_func(report, reply_markup=kb_excel, parse_mode="HTML")

@router.message(F.text.contains("Statistika"))
async def show_stats(message: Message):
    await execute_show_stats(message.answer, message.from_user.id)

@router.callback_query(F.data == "get_monthly_excel")
async def handle_get_monthly_excel(callback: CallbackQuery):
    today = datetime.now(TASHKENT_TZ)
    year = today.year
    month = today.month
    _, num_days = calendar.monthrange(year, month)
    
    start_date = f"{year}-{month:02d}-01"
    end_date = f"{year}-{month:02d}-{num_days:02d}"
    month_name = f"{year} yil {month}-oy"

    habits_data = await db.get_monthly_habit_data(callback.from_user.id, start_date, end_date)
    if not habits_data:
        await callback.message.answer("Ushbu oy uchun hali ma'lumotlar yetarli emas.")
        await callback.answer()
        return

    excel_path, overall_percent = create_monthly_excel_report(callback.from_user.id, month_name, habits_data, days_in_month=num_days)
    reward_msg = get_reward_details(overall_percent)
    
    caption = (
        f"🎉 <b>Oylik ko'rsatkichlaringiz va natijangiz:</b>\n\n"
        f"{reward_msg}\n\n"
        f"📎 To'liq jadval va diagramma quyidagi Excel faylda: 👇"
    )

    file = FSInputFile(excel_path, filename=f"Hisobot_{month:02d}_{year}.xlsx")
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
        kb_ch = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="✅ Ha, bajardim", callback_data=f"check_{ch['id']}_1"),
                InlineKeyboardButton(text="❌ Yo'q / Kechikdim", callback_data=f"check_{ch['id']}_0")
            ]]
        )
        clean_title = html.escape(ch["title"])
        msg_text = f"⏰ <b>[TEST BILDIRISHNOMA - Challenge] Vaqt bo'ldi!</b>\n\n📌 <i>{clean_title}</i> vazifasini bajardingizmi?"
        await target.answer(msg_text, reply_markup=kb_ch, parse_mode="HTML")
        sent_any = True

    if skills:
        sk = skills[0]
        kb_sk = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="✅ Bajardim", callback_data=f"check_{sk['id']}_1"),
                InlineKeyboardButton(text="❌ Bajarmadim", callback_data=f"check_{sk['id']}_0")
            ]]
        )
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
@router.callback_query(F.data == "admin_cmd_stats")
async def handle_admin_cmd_stats(callback: CallbackQuery):
    await execute_admin_stats(callback.message, is_callback=True)
    await callback.answer()

@router.message(Command("admin_stats", "admin_state", "admin_status"))
async def cmd_admin_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_admin_stats(message, is_callback=False)

# 2. Oylik hisobot testi (Inline tugma va /monthly_report)
@router.callback_query(F.data == "admin_test_monthly")
async def handle_admin_test_monthly(callback: CallbackQuery):
    today = datetime.now(TASHKENT_TZ)
    year = today.year
    month = today.month
    _, num_days = calendar.monthrange(year, month)
    
    start_date = f"{year}-{month:02d}-01"
    end_date = f"{year}-{month:02d}-{num_days:02d}"
    month_name = f"{year} yil {month}-oy"

    habits_data = await db.get_monthly_habit_data(callback.from_user.id, start_date, end_date)
    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")]
    ])
    if not habits_data:
        try:
            await callback.message.edit_text("ℹ️ Ushbu oy uchun hali ma'lumotlar yetarli emas.", reply_markup=back_kb)
        except Exception:
            await callback.message.answer("ℹ️ Ushbu oy uchun hali ma'lumotlar yetarli emas.", reply_markup=back_kb)
        await callback.answer()
        return

    excel_path, overall_percent = create_monthly_excel_report(callback.from_user.id, month_name, habits_data, days_in_month=num_days)
    reward_msg = get_reward_details(overall_percent)
    
    caption = (
        f"👑 <b>[ADMIN TEST] Oylik ko'rsatkichlaringiz va natijangiz:</b>\n\n"
        f"{reward_msg}\n\n"
        f"📎 To'liq jadval va diagramma quyidagi Excel faylda: 👇"
    )

    file = FSInputFile(excel_path, filename=f"Hisobot_{month:02d}_{year}.xlsx")
    await callback.message.answer_document(document=file, caption=caption, parse_mode="HTML")
    await callback.answer()

@router.message(Command("monthly_report"))
async def test_monthly_report(message: Message):
    if not is_admin(message.from_user.id):
        return
    today = datetime.now(TASHKENT_TZ)
    year = today.year
    month = today.month
    _, num_days = calendar.monthrange(year, month)
    
    start_date = f"{year}-{month:02d}-01"
    end_date = f"{year}-{month:02d}-{num_days:02d}"
    month_name = f"{year} yil {month}-oy"

    habits_data = await db.get_monthly_habit_data(message.from_user.id, start_date, end_date)
    if not habits_data:
        await message.answer("Sizda ushbu oy bo‘yicha hali ma’lumotlar yetarli emas.")
        return

    excel_path, overall_percent = create_monthly_excel_report(message.from_user.id, month_name, habits_data, days_in_month=num_days)
    reward_msg = get_reward_details(overall_percent)
    
    caption = (
        f"🎉 <b>Oylik ko‘rsatkichlaringiz va taqdirlash:</b>\n\n"
        f"{reward_msg}\n\n"
        f"📎 To‘liq jadval va ustunli diagramma ilova qilingan Excel faylda: 👇"
    )

    file = FSInputFile(excel_path, filename=f"Hisobot_{month:02d}_{year}.xlsx")
    await message.answer_document(document=file, caption=caption, parse_mode="HTML")

# 3. Haftalik hisobot testi (Inline tugma va /test_weekly_report)
@router.callback_query(F.data == "admin_test_weekly")
async def handle_admin_test_weekly(callback: CallbackQuery):
    now = datetime.now(TASHKENT_TZ)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    week_label = f"{start_date} - {end_date}"

    weekly_data = await db.get_weekly_correlation_data(callback.from_user.id, start_date, end_date)
    excel_path, overall_percent = create_weekly_excel_report(callback.from_user.id, week_label, weekly_data)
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
        f"👑 <b>[SUPER ADMIN TEST] Haftalik tahlil ({week_label}):</b>\n\n"
        f"{reward_msg}\n\n"
        f"🧠 <b>Haftaning ustun kayfiyati:</b> {top_mood}\n"
        f"📈 <b>Odatlar samaradorligi:</b> {overall_percent}%\n\n"
        f"📎 <i>Haftalik Excel hisobot fayli ilova qilindi!</i>"
    )
    file = FSInputFile(excel_path, filename=f"Haftalik_Hisobot_{end_date}.xlsx")
    await callback.message.answer_document(document=file, caption=caption, parse_mode="HTML")
    await callback.answer()

@router.message(Command("test_weekly_report"))
async def cmd_test_weekly_report(message: Message):
    if not is_admin(message.from_user.id):
        return
    now = datetime.now(TASHKENT_TZ)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    week_label = f"{start_date} - {end_date}"

    weekly_data = await db.get_weekly_correlation_data(message.from_user.id, start_date, end_date)
    excel_path, overall_percent = create_weekly_excel_report(message.from_user.id, week_label, weekly_data)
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
        f"👑 <b>[ADMIN TEST] Haftalik tahlil ({week_label}):</b>\n\n"
        f"{reward_msg}\n\n"
        f"🧠 <b>Ustun kayfiyat:</b> {top_mood}\n"
        f"📈 <b>Samaradorlik:</b> {overall_percent}%\n\n"
        f"📎 <i>Haftalik Excel fayl ilova qilindi!</i>"
    )
    file = FSInputFile(excel_path, filename=f"Haftalik_Hisobot_{end_date}.xlsx")
    await message.answer_document(document=file, caption=caption, parse_mode="HTML")

# 4. Bitiruv tahlili testi (Inline tugma va /test_graduation)
@router.callback_query(F.data == "admin_test_graduation")
async def handle_admin_test_graduation(callback: CallbackQuery):
    await execute_test_graduation(callback, callback.from_user.id)
    await callback.answer()

@router.message(Command("test_graduation"))
async def cmd_test_graduation(message: Message):
    if not is_admin(message.from_user.id):
        return
    await execute_test_graduation(message, message.from_user.id)

# 5. Bildirishnomalar testi (Inline tugma va /test_notifications)
@router.callback_query(F.data == "admin_test_notifications")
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
    await db.extend_habit(habit_id, callback.from_user.id, days)
    await callback.message.edit_text(
        f"🎉 **Ajoyib qaror!** Ushbu odat yana **{days} kunlik** yangi muddatga muvaffaqiyatli uzaytirildi. "
        f"O‘sishda va barqarorlikda davom eting! 🚀",
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("archivehabit_"))
async def handle_archive_habit(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    await db.archive_habit(habit_id, callback.from_user.id)
    await callback.message.edit_text(
        "🏁 **Tabriklaymiz!** Ushbu maqsad muvaffaqiyatli zabt etildi va faxriy arxivga o‘tkazildi. "
        "Yangi yuksak marralar sari olg‘a! 🌟",
        parse_mode="Markdown"
    )
    await callback.answer()