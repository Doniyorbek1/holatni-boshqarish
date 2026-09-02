from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext

from aiogram.filters import Command
from aiogram.types import FSInputFile
from excel_reporter import create_monthly_excel_report, get_reward_details
from datetime import datetime
import calendar
import html

import database as db
from states import AddHabitFSM
import keyboards as kb

router = Router()

# Kayfiyat tavsiyalari bazasi
# handlers.py da MOOD_ADVICE lug'atini shunday qilib yangilang:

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

# --- 1. START KOMANDASI ---
@router.message(CommandStart())
async def cmd_start(message: Message):
    await db.add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await message.answer(
        f"Assalomu alaykum, {message.from_user.first_name}!\n\n"
        "Men sizning kayfiyatingizga mos tavsiyalar beruvchi va odatlaringizni kuzatib boruvchi shaxsiy botingizman.\n"
        "Quyidagi menyudan kerakli bo'limni tanlang:",
        reply_markup=kb.main_menu
    )

# --- 2. KAYFIYATNI TANLASH VA SKILLARNI TUGMA QILIB CHIQARISH ---
@router.message(F.text == "⚡ Kayfiyatni belgilash")
async def ask_mood(message: Message):
    await message.answer("Hozirgi kayfiyatingiz va energiya darajangiz qanday?", reply_markup=kb.mood_keyboard)

@router.callback_query(F.data.startswith("mood_"))
async def handle_mood(callback: CallbackQuery):
    mood_key = callback.data
    info = MOOD_ADVICE.get(mood_key)
    await db.log_mood(callback.from_user.id, mood_key)
    
    habits = await db.get_user_habits(callback.from_user.id, habit_type="skill")
    matching_habits = [h for h in habits if h["required_energy"] == info["energy"]]
    
    response = f"{info['text']}\n\n"
    if matching_habits:
        response += "👇 **Sizning ushbu kayfiyatga mos ko‘nikmalaringiz (batafsil ko'rish uchun bosing):**"
        inline_kb = kb.make_mood_skills_keyboard(matching_habits)
        await callback.message.edit_text(response, reply_markup=inline_kb, parse_mode="Markdown")
    else:
        response += "Ushbu toifada hali mos ko'nikmalaringiz yo‘q. Yangi ko‘nikma qo‘shishingiz mumkin!"
        await callback.message.edit_text(response, parse_mode="Markdown")
        
    await callback.answer()

# --- 3. SKILL TAFSILOTLARI, HAVOLA VA O'CHIRISH MENYUSI ---
@router.callback_query(F.data.startswith("skillview_"))
async def view_skill_detail(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    habit = await db.get_habit_by_id(int(habit_id_str))
    
    if not habit or not habit["is_active"]:
        await callback.message.edit_text("Bu odat mavjud emas yoki safdan chiqarilgan.")
        await callback.answer()
        return

    text = (
        f"🎯 **Ko‘nikma:** {habit['title']}\n"
        f"⚡ **Energiya darajasi:** {habit['required_energy'].capitalize()}\n"
        f"⏳ **Rejalashtirilgan muddat:** {habit['target_days']} kun\n"
    )
    if habit["resource_url"]:
        text += f"🔗 **Resurs / Havola:** {habit['resource_url']}\n"
        
    text += "\nQuyidagi amallardan birini tanlashingiz mumkin:"
    
    await callback.message.edit_text(text, reply_markup=kb.make_skill_card_keyboard(habit), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("deletehabit_"))
async def delete_habit_handler(callback: CallbackQuery):
    _, habit_id_str = callback.data.split("_")
    await db.deactivate_habit(int(habit_id_str), callback.from_user.id)
    
    await callback.message.edit_text("🗑 **Ushbu odat faol odatlaringiz safidan chiqarildi.**", parse_mode="Markdown")
    await callback.answer()

# --- 4. YANGI ODAT QO'SHISH (FSM BOSQICHLARI) ---
@router.message(F.text == "➕ Yangi odat qo'shish")
async def start_add_habit(message: Message, state: FSMContext):
    await state.set_state(AddHabitFSM.title)
    await message.answer("Yangi odat nomini kiriting:\n(Masalan: *Ertalab 5:00 da uyg'onish* yoki *1 soat Python*)", parse_mode="Markdown")

@router.message(AddHabitFSM.title)
async def process_habit_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(AddHabitFSM.habit_type)
    await message.answer("Bu qanday turdagi odat?", reply_markup=kb.habit_type_kb)

@router.callback_query(AddHabitFSM.habit_type, F.data.in_(["type_challenge", "type_skill"]))
async def process_habit_type(callback: CallbackQuery, state: FSMContext):
    habit_type = "challenge" if callback.data == "type_challenge" else "skill"
    await state.update_data(habit_type=habit_type)
    
    if habit_type == "challenge":
        await state.set_state(AddHabitFSM.check_in_time)
        await callback.message.edit_text("Bot bu vazifa bajarilganini har kuni soat nechada so'rasin?\n(Format: `05:30` yoki `22:00`)", parse_mode="Markdown")
    else:
        await state.set_state(AddHabitFSM.required_energy)
        await callback.message.edit_text("Ushbu ko'nikma qanday energiya talab qiladi?", reply_markup=kb.energy_level_kb)
    await callback.answer()

# Challenge uchun vaqt kiritilganda:
@router.message(AddHabitFSM.check_in_time)
async def process_check_in_time(message: Message, state: FSMContext):
    await state.update_data(check_in_time=message.text.strip(), required_energy=None, resource_url=None)
    await state.set_state(AddHabitFSM.target_days)
    await message.answer("Ushbu challenge davomiyligini tanlang (yoki kunlar sonini yozing):", reply_markup=kb.duration_kb)

# Skill uchun energiya tanlanganda (Link so'rashga o'tadi):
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
    url_text = message.text.strip()
    if not url_text.startswith("http://") and not url_text.startswith("https://"):
        url_text = "https://" + url_text
        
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

# --- 5. MUDDATNI BELGILASH (TUGMA YOKI ERKIN RAQAM) ---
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
    text = message.text.strip()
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
    
    await db.add_habit(
        user_id=user_id,
        title=data["title"],
        habit_type=data["habit_type"],
        check_in_time=data.get("check_in_time"),
        required_energy=data.get("required_energy"),
        target_days=days,
        resource_url=data.get("resource_url")
    )
    
    await state.clear()
    
    link_info = f"\n🔗 **Havola:** {data.get('resource_url')}" if data.get("resource_url") else ""
    text = (
        f"✅ **Yangi odat muvaffaqiyatli saqlandi!**\n\n"
        f"📌 **Nomi:** {data['title']}\n"
        f"🎯 **Turi:** {'⏰ Qat’iy vaqtli' if data['habit_type'] == 'challenge' else '⚡ Ko‘nikma'}\n"
        f"⏳ **Davomiyligi:** {days} kun{link_info}"
    )
    
    if is_callback:
        await event_message.edit_text(text, parse_mode="Markdown")
    else:
        await event_message.answer(text, parse_mode="Markdown")

# --- 6. KUNDALIK HISOBOT (CHECK-IN) ---
@router.message(F.text == "🌙 Kunlik hisobot (Check-in)")
async def daily_check_in(message: Message):
    habits = await db.get_user_habits(message.from_user.id)
    if not habits:
        await message.answer("Sizda hali faol odatlar yo'q.")
        return

    for h in habits:
        kb_inline = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="✅ Bajarildi", callback_data=f"check_{h['id']}_1"),
                InlineKeyboardButton(text="❌ Bajarilmadi", callback_data=f"check_{h['id']}_0")
            ]]
        )
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        await message.answer(f"{icon} **{h['title']}** — Bugun bajardingizmi?", reply_markup=kb_inline, parse_mode="Markdown")

@router.callback_query(F.data.startswith("check_"))
async def handle_check(callback: CallbackQuery):
    _, habit_id_str, status_str = callback.data.split("_")
    habit_id = int(habit_id_str)
    status = int(status_str)
    
    await db.log_habit_status(habit_id, callback.from_user.id, status)
    result = "✅ Bajarildi deb belgilandi." if status == 1 else "❌ Bajarilmadi deb belgilandi."
    await callback.message.edit_text(f"{callback.message.text}\n\n👉 {result}")
    await callback.answer()

# --- 7. STATISTIKA VA PROGRESS TRACKER ---
@router.message(F.text.contains("Statistika"))
async def show_stats(message: Message):
    stats = await db.get_habit_stats(message.from_user.id, days=30)
    
    if not stats:
        await message.answer(
            "📊 <b>Statistika:</b>\n\n"
            "Sizda hali birorta ham faol odat yo'q yoki ma'lumotlar kiritilmagan.\n"
            "Yangi odat qo'shish uchun <b>➕ Yangi odat qo'shish</b> tugmasidan foydalaning.",
            parse_mode="HTML"
        )
        return
    
    report = "📊 <b>Oxirgi 30 kunlik Habit Tracker hisoboti:</b>\n\n"
    
    for s in stats:
        target = s["target_days"] or 30
        completed = s["completed_count"]
        failed = s["failed_count"]
        
        percent = int((completed / target) * 100) if target > 0 else 0
        if percent > 100:
            percent = 100
            
        filled = int(percent / 10)
        progress_bar = "🟩" * filled + "⬜" * (10 - filled)
        
        icon = "⏰" if s["habit_type"] == "challenge" else "⚡"
        clean_title = html.escape(s["title"]) # Maxsus belgilarni xavfsiz qilish
        
        report += (
            f"{icon} <b>{clean_title}</b>\n"
            f"✅ Bajarildi: <b>{completed}</b> kun | ❌ Qoldirildi: <b>{failed}</b> kun\n"
            f"📈 Samaradorlik: <b>{percent}%</b> (Reja: {target} kun)\n"
            f"{progress_bar}\n\n"
        )
    
    # Oylik to'liq Excel hisobotini olish tugmasi bilan birga chiqarish
    kb_excel = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="📥 To'liq Excel hisobotini yuklab olish", callback_data="get_monthly_excel")
        ]]
    )
    
    await message.answer(report, reply_markup=kb_excel, parse_mode="HTML")


# Excel yuklab olish tugmasi bosilganda:
@router.callback_query(F.data == "get_monthly_excel")
async def handle_get_monthly_excel(callback: CallbackQuery):
    from datetime import datetime
    import calendar
    from aiogram.types import FSInputFile
    from excel_reporter import create_monthly_excel_report, get_reward_details
    
    today = datetime.now()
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

    excel_path, overall_percent = create_monthly_excel_report(callback.from_user.id, month_name, habits_data)
    reward_msg = get_reward_details(overall_percent)
    
    caption = (
        f"🎉 <b>Oylik ko'rsatkichlaringiz va natijangiz:</b>\n\n"
        f"{reward_msg}\n\n"
        f"📎 To'liq jadval va diagramma quyidagi Excel faylda: 👇"
    )

    file = FSInputFile(excel_path, filename=f"Hisobot_{month}_{year}.xlsx")
    await callback.message.answer_document(document=file, caption=caption, parse_mode="HTML")
    await callback.answer()

# --- 8. MENING ODATLARIM RO'YXATI ---
ENERGY_NAMES = {
    "high": "⚡ Yuqori energiya",
    "focus": "🎯 Fokuslangan",
    "neutral": "😐 Oddiy",
    "fatigued": "😴 Charchagan",
    "low": "😔 Tushkun"
}

@router.message(F.text == "📋 Mening odatlarim")
async def list_habits(message: Message):
    habits = await db.get_user_habits(message.from_user.id)
    if not habits:
        await message.answer("Sizda hali birorta ham faol odat yo'q.")
        return
    
    msg = "📋 **Sizning faol odatlaringiz:**\n\n"
    for idx, h in enumerate(habits, 1):
        if h["habit_type"] == "challenge":
            extra = f"⏰ Vaqti: {h['check_in_time']}"
        else:
            e_label = ENERGY_NAMES.get(h["required_energy"], h["required_energy"])
            extra = f"Mos holat: {e_label}"
        msg += f"{idx}. **{h['title']}** ({extra}) — {h['target_days']} kunlik\n"
        
    await message.answer(msg, parse_mode="Markdown")

@router.message(Command("monthly_report"))
async def test_monthly_report(message: Message):
    today = datetime.now()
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

    excel_path, overall_percent = create_monthly_excel_report(message.from_user.id, month_name, habits_data)
    reward_msg = get_reward_details(overall_percent)
    
    caption = (
        f"🎉 **Oylik ko‘rsatkichlaringiz va taqdirlash:**\n\n"
        f"{reward_msg}\n\n"
        f"📎 *To‘liq jadval va ustunli diagramma ilova qilingan Excel faylda:* 👇"
    )

    file = FSInputFile(excel_path, filename=f"Hisobot_{month}_{year}.xlsx")
    await message.answer_document(document=file, caption=caption, parse_mode="Markdown")