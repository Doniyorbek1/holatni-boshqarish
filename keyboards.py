from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

# Asosiy menyu
main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="⚡ Kayfiyatni belgilash"), KeyboardButton(text="➕ Yangi odat qo'shish")],
        [KeyboardButton(text="📋 Mening odatlarim"), KeyboardButton(text="📊 Statistika (Tracker)")],
        [KeyboardButton(text="🌙 Kunlik hisobot (Check-in)")]
    ],
    resize_keyboard=True
)

# Kayfiyat tanlash
mood_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Yuqori energiya (Super)", callback_data="mood_high")],
        [InlineKeyboardButton(text="🎯 Fokuslangan & Xotirjam", callback_data="mood_focus")],
        [InlineKeyboardButton(text="😐 Oddiy / Rutina", callback_data="mood_neutral")],
        [InlineKeyboardButton(text="😴 Charchagan / Kam quvvat", callback_data="mood_fatigued")],
        [InlineKeyboardButton(text="😔 Tushkun / Stress", callback_data="mood_low")]
    ]
)

# Odat turi
habit_type_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="⏰ Qat'iy vaqtli (Challenge)", callback_data="type_challenge")],
        [InlineKeyboardButton(text="⚡ Ko'nikma / Rivojlanish (Skill)", callback_data="type_skill")]
    ]
)

# Energiya darajasi (Skill uchun)
energy_level_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🔴 Yuqori energiya", callback_data="energy_high")],
        [InlineKeyboardButton(text="🟡 O'rtacha energiya", callback_data="energy_medium")],
        [InlineKeyboardButton(text="🟢 Yengil (Micro-habit)", callback_data="energy_low")]
    ]
)

# Muddat
duration_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="21 kun", callback_data="days_21"), InlineKeyboardButton(text="30 kun (1 oy)", callback_data="days_30")],
        [InlineKeyboardButton(text="60 kun", callback_data="days_60"), InlineKeyboardButton(text="100 kun", callback_data="days_100")]
    ]
)