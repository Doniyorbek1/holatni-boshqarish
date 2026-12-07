from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

import database as db

# Asosiy menyu (Faqat eng muhim kundalik amallar)
main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="⚡ Kayfiyatni belgilash"), KeyboardButton(text="⏱ Fokus rejimi")],
        [KeyboardButton(text="🌙 Kunlik hisobot (Check-in)"), KeyboardButton(text="📊 Statistika (Tracker)")],
        [KeyboardButton(text="👥 Guruh challenge"), KeyboardButton(text="⚙️ Sozlamalar")]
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
        [InlineKeyboardButton(text="🗓 Haftada 1 kun (Yakshanba)", callback_data="freq_once_week")],
        [InlineKeyboardButton(text="✅ Kunlarni o'zim tanlayman", callback_data="freq_pick_days")],
        [InlineKeyboardButton(text="🔢 Haftada N marta (istalgan kuni)", callback_data="freq_pick_weekly")]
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
        [InlineKeyboardButton(text="📋 Odatlarni boshqarish & tahrirlash", callback_data="settings_manage_habits")],
        [InlineKeyboardButton(text="🌅 Ertalabki so'rov vaqti", callback_data="settings_morning")],
        [InlineKeyboardButton(text="❄️ Streak muzlatish", callback_data="settings_freeze")],
        [InlineKeyboardButton(text="✉️ Taklif yoki shikoyat yozish", callback_data="feedback_start")]
    ]
    if is_admin:
        # Faqat admin uchun maxsus buyruqlar va test vositalari:
        buttons.extend([
            [
                InlineKeyboardButton(text="📈 Analitika", callback_data="admin_analytics"),
                InlineKeyboardButton(text="✉️ Fikrlar", callback_data="admin_feedbacks")
            ],
            [
                InlineKeyboardButton(text="📝 Maslahatlar", callback_data="admin_advice"),
                InlineKeyboardButton(text="📚 Odat shablonlari", callback_data="admin_templates")
            ],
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
    buttons.append([InlineKeyboardButton(text="🗓 Kalendar (13 hafta)", callback_data=f"heatmap_{habit_id}")])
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
            [InlineKeyboardButton(text="✅ Kunlarni o'zim tanlayman", callback_data=f"setfreqpick_days_{habit_id}")],
            [InlineKeyboardButton(text="🔢 Haftada N marta", callback_data=f"setfreqpick_weekly_{habit_id}")],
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

# Hafta kunlarini tanlash (bir nechtasini belgilab, "Tayyor" bosiladi)
WEEKDAY_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]

FREQUENCY_NAMES = {
    "every_day": "🔄 Har kuni",
    "alternate": "🔀 Kun ora",
    "odd_days": "📅 Toq kunlar (D-Ch-J)",
    "even_days": "📅 Juft kunlar (S-P-Sh)",
    "once_week": "🗓 Haftada 1 kun"
}

def frequency_label(freq) -> str:
    """Chastotaning o'qiladigan nomi (yangi turlar bilan birga)."""
    freq = freq or "every_day"
    n = db.weekly_n(freq)
    if n:
        return f"🔢 Haftada {n} marta"
    days = db.custom_days(freq)
    if days is not None:
        return "🗓 " + ", ".join(WEEKDAY_SHORT[i] for i in sorted(days))
    return FREQUENCY_NAMES.get(freq, "🔄 Har kuni")

def make_weekday_picker(selected):
    sel = set(selected or ())
    def btn(i):
        mark = "✅" if i in sel else "▫️"
        return InlineKeyboardButton(text=f"{mark} {WEEKDAY_SHORT[i]}", callback_data=f"wd_{i}")
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(i) for i in range(0, 4)],
        [btn(i) for i in range(4, 7)],
        [InlineKeyboardButton(text="✔️ Tayyor", callback_data="wd_done")],
        [InlineKeyboardButton(text="🔙 Ortga", callback_data="wd_back")],
    ])

# "Haftada N marta" — N ni tanlash
def make_weekly_n_picker():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{n} marta", callback_data=f"wn_{n}") for n in (1, 2, 3)],
        [InlineKeyboardButton(text=f"{n} marta", callback_data=f"wn_{n}") for n in (4, 5, 6)],
        [InlineKeyboardButton(text="🔙 Ortga", callback_data="wn_back")],
    ])

# Fokus rejimi vaqt tanlash menyusi
focus_menu_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🟢 25 daqiqa (Klassik Pomodoro)", callback_data="focus_start_25")],
        [InlineKeyboardButton(text="🔵 50 daqiqa (Chuqur fokus)", callback_data="focus_start_50")],
        [InlineKeyboardButton(text="🟡 15 daqiqa (Tezkor sessiya)", callback_data="focus_start_15")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="focus_cancel")]
    ]
)


# Kayfiyatga mos skillarni inline tugma qilib chiqarish
# exact — hozirgi energiyaga aynan mos, lighter — yengilroq (energiya zinapoyasida pastroq) ko'nikmalar
def make_mood_skills_keyboard(exact, lighter=(), limit=8):
    buttons = []
    for s in list(exact)[:limit]:
        buttons.append([InlineKeyboardButton(text=f"🎯 {s['title']}", callback_data=f"skillview_{s['id']}")])
    for s in list(lighter)[:max(0, limit - len(buttons))]:
        buttons.append([InlineKeyboardButton(text=f"🌿 {s['title']}", callback_data=f"skillview_{s['id']}")])
    buttons.append([InlineKeyboardButton(text="🔙 Boshqa kayfiyat tanlash", callback_data="back_to_mood")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Ertalabki so'rov sozlamalari
def make_morning_settings_kb(enabled: bool):
    rows = [[InlineKeyboardButton(text="⏰ Vaqtni o'zgartirish", callback_data="morning_set")]]
    if enabled:
        rows.append([InlineKeyboardButton(text="🔕 O'chirish", callback_data="morning_off")])
    else:
        rows.append([InlineKeyboardButton(text="🔔 Yoqish (08:00)", callback_data="morning_on")])
    rows.append([InlineKeyboardButton(text="🔙 Sozlamalarga qaytish", callback_data="back_to_settings")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# Belgilash tugmalari (barcha joyda bitta funksiya).
# callback_data: check_{habit_id}_{status}_{YYYYMMDD}
#   status: 1 = to'liq bajarildi, 2 = mikro versiya bajarildi, 0 = bajarilmadi
# Sana tugmaning o'zida saqlanadi: kechagi 22:00 xabaridagi tugma yarim tundan keyin bosilsa ham KECHAGA yoziladi.
def make_check_kb(habit_id, log_date: str, done_text="✅ Bajardim", fail_text="❌ Bajarmadim", snooze=False):
    d = log_date.replace("-", "")
    rows = [
        [
            InlineKeyboardButton(text=done_text, callback_data=f"check_{habit_id}_1_{d}"),
            InlineKeyboardButton(text="🟡 Mikro (5 daq)", callback_data=f"check_{habit_id}_2_{d}")
        ],
        [InlineKeyboardButton(text=fail_text, callback_data=f"check_{habit_id}_0_{d}")]
    ]
    if snooze:
        rows[1].append(InlineKeyboardButton(text="⏰ 30 daq keyin", callback_data=f"snooze_{habit_id}_{d}"))
    return InlineKeyboardMarkup(inline_keyboard=rows)

# Tanlangan bitta skillning ichki menyusi
def make_skill_card_keyboard(habit, streak=0, today_str: str = None):
    buttons = []
    if habit["resource_url"]:
        buttons.append([InlineKeyboardButton(text="🌐 Saytga / Kursga o'tish", url=habit["resource_url"])])
        
    d = (today_str or "").replace("-", "")
    streak_label = f" (🔥 {streak})" if streak > 0 else ""
    buttons.append([
        InlineKeyboardButton(text=f"✅ Bugun bajardim{streak_label}", callback_data=f"check_{habit['id']}_1_{d}"),
        InlineKeyboardButton(text="🟡 Mikro", callback_data=f"check_{habit['id']}_2_{d}")
    ])
    buttons.append([
        InlineKeyboardButton(text="🗓 Kalendar", callback_data=f"heatmap_{habit['id']}"),
        InlineKeyboardButton(text="✏️ Tahrirlash", callback_data=f"managehabit_{habit['id']}")
    ])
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