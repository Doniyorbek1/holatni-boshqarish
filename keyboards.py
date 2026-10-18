from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

# Asosiy menyu (Faqat eng muhim kundalik amallar)
main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="⚡ Kayfiyatni belgilash"), KeyboardButton(text="⏱ Fokus rejimi")],
        [KeyboardButton(text="🌙 Kunlik hisobot (Check-in)"), KeyboardButton(text="📊 Statistika (Tracker)")],
        [KeyboardButton(text="⚙️ Sozlamalar")]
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

# Qaytarilish tartibi (Chastota)
frequency_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Har kuni", callback_data="freq_every_day")],
        [InlineKeyboardButton(text="🔀 Kun ora (1 kun tashlab)", callback_data="freq_alternate")],
        [InlineKeyboardButton(text="📅 Toq kunlar (Dush-Chor-Juma)", callback_data="freq_odd_days")],
        [InlineKeyboardButton(text="📅 Juft kunlar (Sesh-Pay-Shan)", callback_data="freq_even_days")],
        [InlineKeyboardButton(text="🗓 Haftada 1 kun (Yakshanba)", callback_data="freq_once_week")]
    ]
)

# Energiya darajasi (Skill uchun)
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

# Sozlamalar menyusi (Oddiy foydalanuvchi va Super Admin uchun)
def make_settings_keyboard(is_admin=False):
    buttons = [
        [InlineKeyboardButton(text="➕ Yangi odat qo'shish", callback_data="settings_add_habit")],
        [InlineKeyboardButton(text="📋 Odatlarni boshqarish & tahrirlash", callback_data="settings_manage_habits")]
    ]
    if is_admin:
        # Faqat admin uchun maxsus buyruqlar va test vositalari:
        buttons.extend([
            [InlineKeyboardButton(text="👥 Foydalanuvchilar soni & Statistika", callback_data="admin_cmd_stats")],
            [
                InlineKeyboardButton(text="📈 Haftalik Excel test", callback_data="admin_test_weekly"),
                InlineKeyboardButton(text="📑 Oylik Excel test", callback_data="admin_test_monthly")
            ],
            [
                InlineKeyboardButton(text="🏆 Bitiruv tahlili (/test_graduation)", callback_data="admin_test_graduation")
            ],
            [
                InlineKeyboardButton(text="🔔 Bildirishnomalarni sinash (/test_notifications)", callback_data="admin_test_notifications")
            ]
        ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Odatlarni ro'yxati (Boshqarish uchun)
def make_manage_habits_keyboard(habits_list):
    buttons = []
    for h in habits_list:
        icon = "⏰" if h["habit_type"] == "challenge" else "⚡"
        buttons.append([InlineKeyboardButton(text=f"{icon} {h['title']}", callback_data=f"managehabit_{h['id']}")])
    buttons.append([InlineKeyboardButton(text="➕ Yangi odat qo'shish", callback_data="settings_add_habit")])
    buttons.append([InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Bitta odatni boshqarish va tahrirlash menyusi
def make_edit_habit_options_kb(habit):
    habit_id = habit["id"]
    h_type = habit["habit_type"]
    buttons = [
        [InlineKeyboardButton(text="📝 Nomini o'zgartirish", callback_data=f"edithabit_title_{habit_id}")],
        [InlineKeyboardButton(text="📅 Qaytarilish tartibi (Chastota)", callback_data=f"edithabit_freq_{habit_id}")],
    ]
    if h_type == "challenge":
        buttons.append([InlineKeyboardButton(text="⏰ Eslatish vaqtini o'zgartirish", callback_data=f"edithabit_time_{habit_id}")])
    else:
        buttons.append([InlineKeyboardButton(text="⚡ Energiyani o'zgartirish", callback_data=f"edithabit_energy_{habit_id}")])
        buttons.append([InlineKeyboardButton(text="🔗 Havolani yangilash", callback_data=f"edithabit_url_{habit_id}")])
    
    buttons.append([InlineKeyboardButton(text="⏳ Muddatni o'zgartirish", callback_data=f"edithabit_days_{habit_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Safdan chiqarish (O'chirish)", callback_data=f"deletehabit_{habit_id}")])
    buttons.append([InlineKeyboardButton(text="🔙 Odatlar ro'yxatiga qaytish", callback_data="settings_manage_habits")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Chastotani tahrirlash klaviaturasi
def make_frequency_edit_kb(habit_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Har kuni", callback_data=f"setfreq_{habit_id}_every_day")],
            [InlineKeyboardButton(text="🔀 Kun ora", callback_data=f"setfreq_{habit_id}_alternate")],
            [InlineKeyboardButton(text="📅 Toq kunlar (D-Ch-J)", callback_data=f"setfreq_{habit_id}_odd_days")],
            [InlineKeyboardButton(text="📅 Juft kunlar (S-P-Sh)", callback_data=f"setfreq_{habit_id}_even_days")],
            [InlineKeyboardButton(text="🗓 Haftada 1 kun", callback_data=f"setfreq_{habit_id}_once_week")],
            [InlineKeyboardButton(text="🔙 Ortga", callback_data=f"managehabit_{habit_id}")]
        ]
    )

# Energiyani tahrirlash klaviaturasi
def make_energy_edit_kb(habit_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⚡ Yuqori energiya (Super)", callback_data=f"setenergy_{habit_id}_high")],
            [InlineKeyboardButton(text="🎯 Fokuslangan & Xotirjam", callback_data=f"setenergy_{habit_id}_focus")],
            [InlineKeyboardButton(text="😐 Oddiy / Rutina", callback_data=f"setenergy_{habit_id}_neutral")],
            [InlineKeyboardButton(text="😴 Charchagan / Kam quvvat", callback_data=f"setenergy_{habit_id}_fatigued")],
            [InlineKeyboardButton(text="😔 Tushkun / Stress", callback_data=f"setenergy_{habit_id}_low")],
            [InlineKeyboardButton(text="🔙 Ortga", callback_data=f"managehabit_{habit_id}")]
        ]
    )

# Fokus rejimi vaqt tanlash menyusi
focus_menu_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🟢 25 daqiqa (Klassik Pomodoro)", callback_data="focus_start_25")],
        [InlineKeyboardButton(text="🔵 50 daqiqa (Chuqur fokus)", callback_data="focus_start_50")],
        [InlineKeyboardButton(text="🟡 15 daqiqa (Tezkor sessiya)", callback_data="focus_start_15")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="focus_cancel")]
    ]
)

def make_active_focus_kb(session_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🛑 Fokusni to'xtatish", callback_data=f"focus_stop_{session_id}")]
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
def make_skill_card_keyboard(habit, streak=0):
    buttons = []
    if habit["resource_url"]:
        buttons.append([InlineKeyboardButton(text="🌐 Saytga / Kursga o'tish", url=habit["resource_url"])])
        
    streak_label = f" (🔥 {streak} kun)" if streak > 0 else ""
    buttons.append([InlineKeyboardButton(text=f"✅ Bugun bajardim{streak_label}", callback_data=f"check_{habit['id']}_1")])
    buttons.append([InlineKeyboardButton(text="✏️ Tahrirlash / Sozlash", callback_data=f"managehabit_{habit['id']}")])
    buttons.append([InlineKeyboardButton(text="🔙 Kayfiyatlarga qaytish", callback_data="back_to_mood")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Muddat to'lganda yakuniy hisobot klaviaturasi
def make_graduation_keyboard(habit_id, target_days=30):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔄 Yana {target_days} kunga uzaytirish", callback_data=f"extendhabit_{habit_id}_{target_days}")],
            [InlineKeyboardButton(text="🏁 Muvaffaqiyatli yakunlash (Arxiv)", callback_data=f"archivehabit_{habit_id}")]
        ]
    )