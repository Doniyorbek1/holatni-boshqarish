from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from datetime import date

import database as db
from states import AddHabitFSM
import keyboards as kb

router = Router()

MOOD_ADVICE = {
    "mood_high": {
        "text": "⚡ **Yuqori energiya!** Bugun eng qiyin va katta diqqat talab qiladigan vazifangizni bajarish uchun ayni vaqt!",
        "energy": "high"
    },
    "mood_focus": {
        "text": "🎯 **Diqqat jamlangan!** Tizimli ishlash, o‘rganish va tahliliy vazifalar bilan shug‘ullanish tavsiya etiladi.",
        "energy": "medium"
    },
    "mood_neutral": {
        "text": "😐 **Oddiy holat.** Katta bosimsiz rejadagi odatiy va mayda ishlarni bittalab bajarib chiqing.",
        "energy": "medium"
    },
    "mood_fatigued": {
        "text": "😴 **Charchoq sezilmoqda.** O‘zingizni zo‘riqtirmang! Kichik odatlar (sayr, yengil cho‘zilish) yoki dam olish tavsiya etiladi.",
        "energy": "low"
    },
    "mood_low": {
        "text": "😔 **Ruhiy dam olish vaqti.** Bugun o‘zingizga e’tibor qarating: toza havo, xotirjamlik va yaxshi musiqa.",
        "energy": "low"
    }
}

@router.message(CommandStart())
async def cmd_start(message: Message):
    await db.add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await message.answer(
        f"Assalomu alaykum, {message.from_user.first_name}!\n\n"
        "Men sizning kayfiyatingizga mos tavsiyalar beruvchi va odatlaringizni kuzatib boruvchi shaxsiy botingizman.",
        reply_markup=kb.main_menu
    )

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
        response += "💡 **Sizning rejangizdagi mos vazifalar:**\n"
        for h in matching_habits:
            response += f"• {h['title']}\n"
    else:
        response += "Rejangizdagi ishlarni davom ettiring!"

    await callback.message.edit_text(response, parse_mode="Markdown")
    await callback.answer()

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

@router.message(AddHabitFSM.check_in_time)
async def process_check_in_time(message: Message, state: FSMContext):
    await state.update_data(check_in_time=message.text.strip(), required_energy=None)
    await state.set_state(AddHabitFSM.target_days)
    await message.answer("Ushbu challenge davomiyligini tanlang:", reply_markup=kb.duration_kb)

@router.callback_query(AddHabitFSM.required_energy, F.data.startswith("energy_"))
async def process_energy_level(callback: CallbackQuery, state: FSMContext):
    energy = callback.data.split("_")
    await state.update_data(required_energy=energy, check_in_time=None)
    await state.set_state(AddHabitFSM.target_days)
    await callback.message.edit_text("Ushbu maqsad necha kunga mo'ljallangan?", reply_markup=kb.duration_kb)
    await callback.answer()

@router.callback_query(AddHabitFSM.target_days, F.data.startswith("days_"))
async def process_target_days(callback: CallbackQuery, state: FSMContext):
    days = int(callback.data.split("_"))
    data = await state.get_data()
    
    await db.add_habit(
        user_id=callback.from_user.id,
        title=data["title"],
        habit_type=data["habit_type"],
        check_in_time=data.get("check_in_time"),
        required_energy=data.get("required_energy"),
        target_days=days
    )
    
    await state.clear()
    await callback.message.edit_text(
        f"✅ **Yangi odat muvaffaqiyatli saqlandi!**\n\n"
        f"📌 **Nomi:** {data['title']}\n"
        f"🎯 **Turi:** {'⏰ Qat’iy vaqtli' if data['habit_type'] == 'challenge' else '⚡ Ko‘nikma'}\n"
        f"⏳ **Davomiyligi:** {days} kun",
        parse_mode="Markdown"
    )
    await callback.answer()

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
    _, habit_id, status = callback.data.split("_")
    await db.log_habit_status(int(habit_id), callback.from_user.id, int(status))
    result = "✅ Bajarildi deb belgilandi." if int(status) == 1 else "❌ Bajarilmadi deb belgilandi."
    await callback.message.edit_text(f"{callback.message.text}\n\n👉 {result}")
    await callback.answer()

@router.message(F.text == "📊 Statistika (Tracker)")
async def show_stats(message: Message):
    stats = await db.get_habit_stats(message.from_user.id, days=30)
    if not stats:
        await message.answer("Hozircha statistika mavjud emas.")
        return
    
    report = "📊 **Oxirgi 30 kunlik Habit Tracker hisoboti:**\n\n"
    for s in stats:
        target = s["target_days"] or 30
        completed = s["completed_count"]
        percent = int((completed / target) * 100) if target > 0 else 0
        filled = int(percent / 10)
        progress_bar = "🟩" * filled + "⬜" * (10 - filled)
        
        icon = "⏰" if s["habit_type"] == "challenge" else "⚡"
        report += (
            f"{icon} **{s['title']}**\n"
            f"📈 Natija: {completed}/{target} kun ({percent}%)\n"
            f"{progress_bar}\n\n"
        )
    await message.answer(report, parse_mode="Markdown")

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
            extra = f"⚡ Energiya: {h['required_energy'].capitalize()}"
        msg += f"{idx}. **{h['title']}** ({extra}) — {h['target_days']} kunlik\n"
        
    await message.answer(msg, parse_mode="Markdown")