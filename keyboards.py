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
# Odat qo'shishda qaysi kayfiyatda tavsiya etilishini tanlash (1:1 moslik):
energy_level_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Yuqori energiya (Super)", callback_data="energy_high")],
        [InlineKeyboardButton(text="🎯 Fokuslangan & Xotirjam", callback_data="energy_focus")],
        [InlineKeyboardButton(text="😐 Oddiy / Rutina", callback_data="energy_neutral")],
        [InlineKeyboardButton(text="😴 Charchagan / Kam quvvat", callback_data="energy_fatigued")],
        [InlineKeyboardButton(text="😔 Tushkun / Stress", callback_data="energy_low")]
    ]
)

# Muddat tanlash (tayyor variantlar + qo'lda kiritish)
duration_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(text="21 kun", callback_data="days_21"),
            InlineKeyboardButton(text="30 kun (1 oy)", callback_data="days_30")
        ],
        [
            InlineKeyboardButton(text="90 kun (3 oy)", callback_data="days_90"),
            InlineKeyboardButton(text="365 kun (1 yil)", callback_data="days_365")
        ],
        [
            InlineKeyboardButton(text="✍️ Boshqa muddat kiritish", callback_data="days_custom")
        ]
    ]
)

# Linkni o'tkazib yuborish tugmasi
skip_link_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="⏭ O'tkazib yuborish (Link yo'q)", callback_data="skip_link")]
    ]
)

# Kayfiyatga mos skillarni inline tugma qilib chiqarish
def make_mood_skills_keyboard(skills_list):
    buttons = []
    for s in skills_list:
        btn_text = f"🎯 {s['title']}"
        buttons.append([InlineKeyboardButton(text=btn_text, callback_data=f"skillview_{s['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Tanlangan bitta skillning ichki menyusi
def make_skill_card_keyboard(habit):
    buttons = []
    
    # Agar havola kiritilgan bo'lsa, to'g'ridan-to'g'ri Telegram URL tugmasi qilamiz
    if habit["resource_url"]:
        buttons.append([InlineKeyboardButton(text="🌐 Saytga / Kursga o'tish", url=habit["resource_url"])])
        
    buttons.append([InlineKeyboardButton(text="✅ Bugun bajardim", callback_data=f"check_{habit['id']}_1")])
    buttons.append([InlineKeyboardButton(text="🗑 Safdan chiqarish (O'chirish)", callback_data=f"deletehabit_{habit['id']}")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)