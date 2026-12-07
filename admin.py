"""
Bot egasi (admin) uchun vositalar:
  1. Xatolar haqida Telegram'ga xabar (bir xil xato 10 daqiqada bir marta)
  2. Analitika paneli: faollik, yangi foydalanuvchilar, retention, funnel, funksiyalar ishlatilishi
     + har yakshanba avtomatik hisobot
  5. /feedback — foydalanuvchi fikri adminga keladi, admin bot orqali javob qaytaradi
  9. Kayfiyat maslahatlari va odat shablonlarini koddan tashqarida (bazada) boshqarish

Maxfiylik tamoyili: admin faqat umumiy (agregat) raqamlarni ko'radi — kimningdir kayfiyati yoki odatlarini emas.
Faqat foydalanuvchining o'zi yuborgan fikr-mulohaza uning ismi bilan keladi (javob qaytarish uchun).
"""
import asyncio
import html
import logging
import os
import time
import traceback
from datetime import datetime, timedelta

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import database as db
from states import FeedbackFSM, AdminFSM

log = logging.getLogger("admin")
router = Router()  # handlers.router ichiga ulanadi (shaxsiy chat)

ENERGY_NAMES = {
    "high": "⚡ Yuqori energiya", "focus": "🎯 Fokuslangan", "neutral": "😐 Oddiy",
    "fatigued": "😴 Charchagan", "low": "😔 Tushkun",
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
        "😴 <b>Mikro-qadam tavsiyasi:</b> Bugun o‘zingizni majburlamang! Odatlaringizni butunlay tashlab qo'ymaslik uchun bor-yo‘g‘i 5 daqiqa bajaring yoki 1 bet o‘qing — streak uzilmasa bo‘lgani.",
        "💧 Bir stakan toza suv iching va ko‘zlaringizni 5 daqiqaga yuming.",
        "🧘 Yengil cho‘zilish (stretching) mashqlarini qiling yoki 15 daqiqa uxlab oling."
    ],
    "low": [
        "🌱 <b>O‘zingizga ruxsat bering:</b> Har kuni 100% kuchli bo‘lish shart emas. Bugun o‘zingizga e'tibor qaratadigan kun.",
        "🌬 <b>4-7-8 nafas mashqi:</b> 4 soniya nafas oling, 7 soniya ushlab turing, 8 soniya davomida sekin chiqaring.",
        "☕ Xushbo‘y choy tayyorlang, iliq dush qabul qiling va ruhiyatingizni tinchlantiring."
    ]
}

DEFAULT_TEMPLATES = [
    {"title": "Erta turish", "habit_type": "challenge", "check_in_time": "06:00", "target_days": 21},
    {"title": "Kitob o'qish (20 daqiqa)", "habit_type": "skill", "required_energy": "focus", "target_days": 30},
    {"title": "Sport / mashq", "habit_type": "skill", "required_energy": "high", "frequency": "weekly:3", "target_days": 30},
    {"title": "2 litr suv ichish", "habit_type": "skill", "required_energy": "low", "target_days": 21},
    {"title": "Ingliz tili (15 daqiqa)", "habit_type": "skill", "required_energy": "focus", "target_days": 60},
    {"title": "Kundalik yozish", "habit_type": "skill", "required_energy": "fatigued", "target_days": 30},
    {"title": "Meditatsiya (10 daqiqa)", "habit_type": "skill", "required_energy": "low", "target_days": 21},
]

FEEDBACK_PER_DAY = 5


def esc(value) -> str:
    return html.escape(str(value)) if value is not None else ""


def admin_ids() -> set:
    """ADMIN_IDS=111,222 yoki eski ADMIN_ID=111 (ikkalasi ham vergul bilan bir nechta bo'lishi mumkin)."""
    raw = ",".join(filter(None, [os.getenv("ADMIN_IDS"), os.getenv("ADMIN_ID")]))
    return {int(x) for x in raw.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()}


def is_admin(user_id: int) -> bool:
    return user_id in admin_ids()


admin_only = F.from_user.func(lambda u: is_admin(u.id))


async def ensure_seeded():
    await db.seed_content(DEFAULT_ADVICE, DEFAULT_TEMPLATES)


# =====================================================================
#  1. Xatolar haqida xabar
# =====================================================================
class TelegramAlertHandler(logging.Handler):
    """ERROR darajasidagi log yozuvlarini adminlarga Telegram orqali yuboradi."""

    def __init__(self, bot: Bot, ids, cooldown: int = 600):
        super().__init__(level=logging.ERROR)
        self.bot = bot
        self.ids = set(ids)
        self.cooldown = cooldown
        self._last = {}

    def emit(self, record: logging.LogRecord):
        if record.name.startswith("admin.alerts") or not self.ids:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        key = f"{record.name}:{record.getMessage()[:100]}"
        now = time.monotonic()
        if now - self._last.get(key, float("-inf")) < self.cooldown:
            return  # bir xil xato qayta-qayta chiqsa — spam qilmaymiz
        self._last[key] = now
        loop.create_task(self._send(self.format_alert(record)))

    @staticmethod
    def format_alert(record: logging.LogRecord) -> str:
        ts = datetime.now(db.TZ_GMT5).strftime("%d.%m %H:%M:%S")
        text = f"🚨 <b>Botda xato</b> · {ts}\n<code>{esc(record.name)}</code>\n{esc(record.getMessage()[:500])}"
        if record.exc_info and record.exc_info[0]:
            tb = "".join(traceback.format_exception(*record.exc_info))[-1500:]
            text += f"\n<pre>{esc(tb)}</pre>"
        return text

    async def _send(self, text: str):
        for aid in self.ids:
            try:
                await self.bot.send_message(chat_id=aid, text=text, parse_mode="HTML")
            except Exception as e:
                logging.getLogger("admin.alerts").warning("Xato xabarini adminga yuborib bo'lmadi: %s", e)


def install_error_alerts(bot: Bot):
    ids = admin_ids()
    if ids:
        logging.getLogger().addHandler(TelegramAlertHandler(bot, ids))


# =====================================================================
#  Faollik kuzatuvi (analitika uchun): har bir foydalanuvchi uchun kuniga bitta yozuv
# =====================================================================
async def activity_middleware(handler, event, data):
    user = data.get("event_from_user")
    if user and not user.is_bot:
        try:
            await db.record_activity(user.id)
        except Exception:
            log.exception("Faollikni yozib bo'lmadi")
    return await handler(event, data)


# =====================================================================
#  2. Analitika
# =====================================================================
def _pct(a, b) -> str:
    return f"{round(a * 100 / b)}%" if b else "—"


async def compute_analytics() -> dict:
    t = datetime.now(db.TZ_GMT5).date()
    d = lambda n: (t - timedelta(days=n)).isoformat()
    one = lambda row: row[0] if row and row[0] is not None else 0
    signup = "date(created_at, '+5 hours')"

    a = {"today": t}
    a["total"] = one(await db.fetch_one("SELECT COUNT(*) FROM users"))
    a["blocked"] = one(await db.fetch_one("SELECT COUNT(*) FROM users WHERE blocked_at IS NOT NULL"))
    a["dau"] = one(await db.fetch_one("SELECT COUNT(DISTINCT user_id) FROM user_activity WHERE activity_date = ?", (d(0),)))
    a["wau"] = one(await db.fetch_one("SELECT COUNT(DISTINCT user_id) FROM user_activity WHERE activity_date >= ?", (d(6),)))
    a["mau"] = one(await db.fetch_one("SELECT COUNT(DISTINCT user_id) FROM user_activity WHERE activity_date >= ?", (d(29),)))
    new_rows = await db.fetch_all(f"SELECT {signup} AS s, COUNT(*) FROM users WHERE {signup} >= ? GROUP BY s", (d(6),))
    new_by_day = {r[0]: r[1] for r in new_rows}
    a["new_days"] = [((t - timedelta(days=i)), new_by_day.get(d(i), 0)) for i in range(6, -1, -1)]
    a["new_week"] = sum(c for _, c in a["new_days"])

    # Retention: kuzatuv boshlangandan keyin ro'yxatdan o'tganlar orasida
    track_start = (await db.fetch_one("SELECT MIN(activity_date) FROM user_activity"))[0]
    a["track_start"] = track_start
    users = await db.fetch_all(f"SELECT user_id, {signup} FROM users")
    acts = {}
    for uid, day in await db.fetch_all("SELECT user_id, activity_date FROM user_activity"):
        acts.setdefault(uid, set()).add(day)
    retention = {}
    for n, window in ((1, 0), (7, 6), (30, 6)):
        cohort = returned = 0
        for uid, s in users:
            if not s or not track_start or s < track_start:
                continue
            s_date = db._to_date(s)
            if s_date + timedelta(days=n + window) > t:
                continue  # hali yetarli vaqt o'tmagan
            cohort += 1
            days = acts.get(uid, set())
            if any((s_date + timedelta(days=n + i)).isoformat() in days for i in range(window + 1)):
                returned += 1
        retention[n] = (returned, cohort)
    a["retention"] = retention

    # Funnel: oxirgi 30 kunda ro'yxatdan o'tganlar
    cohort_ids = [uid for uid, s in users if s and s >= d(29)]
    funnel = {"start": len(cohort_ids), "habit": 0, "checkin": 0, "week": 0}
    if cohort_ids:
        marks = ",".join("?" * len(cohort_ids))
        funnel["habit"] = one(await db.fetch_one(f"SELECT COUNT(DISTINCT user_id) FROM habits WHERE user_id IN ({marks})", cohort_ids))
        funnel["checkin"] = one(await db.fetch_one(f"SELECT COUNT(DISTINCT user_id) FROM habit_logs WHERE user_id IN ({marks})", cohort_ids))
        signup_of = {uid: db._to_date(s) for uid, s in users if uid in set(cohort_ids)}
        funnel["week"] = sum(1 for uid in cohort_ids
                             if any(db._to_date(x) >= signup_of[uid] + timedelta(days=7) for x in acts.get(uid, ())))
    a["funnel"] = funnel

    # Funksiyalar ishlatilishi (oxirgi 7 kun): marta / noyob foydalanuvchi
    w = d(6)
    async def usage(sql):
        row = await db.fetch_one(sql, (w,))
        return (row[0] or 0, row[1] or 0) if row else (0, 0)
    a["usage"] = {
        "⚡ Kayfiyat belgilash": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM mood_logs WHERE log_date >= ?"),
        "✅ Odat belgilari": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM habit_logs WHERE log_date >= ?"),
        "🟡 Mikro": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM habit_logs WHERE log_date >= ? AND status IN (2, '2')"),
        "⏱ Fokus sessiyalari": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM focus_sessions WHERE log_date >= ?"),
        "❄️ Muzlatish": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM freeze_days WHERE freeze_date >= ?"),
        "🚧 To'siq izohlari": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM habit_logs WHERE log_date >= ? AND note IS NOT NULL"),
        "🗓 Kalendar ko'rish": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM events WHERE event_date >= ? AND event = 'heatmap_view'"),
        "🧠 Tahlil ko'rish": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM events WHERE event_date >= ? AND event = 'insights_view'"),
        "📚 Shablondan odat": await usage("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM events WHERE event_date >= ? AND event = 'template_used'"),
    }
    a["focus_minutes"] = one(await db.fetch_one(
        "SELECT SUM(actual_minutes) FROM focus_sessions WHERE log_date >= ? AND status IN ('done', 'stopped')", (w,)))
    a["habits_active"] = one(await db.fetch_one("SELECT COUNT(*) FROM habits WHERE is_active = 1"))
    a["challenges_active"] = one(await db.fetch_one("SELECT COUNT(*) FROM challenges WHERE status = 'active'"))
    a["challenge_members"] = one(await db.fetch_one("""
        SELECT COUNT(*) FROM challenge_members m JOIN challenges c ON c.id = m.challenge_id
        WHERE c.status = 'active' AND m.status = 'active'"""))
    a["feedback_open"] = one(await db.fetch_one("SELECT COUNT(*) FROM feedback WHERE reply IS NULL"))
    return a


def analytics_text(a: dict, title: str = "📈 <b>Analitika</b>") -> str:
    r = a["retention"]
    f = a["funnel"]
    lines = [
        f"{title} · {a['today'].strftime('%d.%m.%Y')}\n",
        "👥 <b>Foydalanuvchilar</b>",
        f"Jami: <b>{a['total']}</b> · botni bloklagan: {a['blocked']}",
        f"Faol: bugun <b>{a['dau']}</b> · 7 kun <b>{a['wau']}</b> · 30 kun <b>{a['mau']}</b>",
        f"Yangi (7 kun): <b>{a['new_week']}</b> — " + " ".join(f"{day.strftime('%d.%m')}:{c}" for day, c in a["new_days"]),
        "",
        "🔁 <b>Retention</b> (qaytib kelganlar)",
        f"1-kun: {_pct(*r[1])} ({r[1][0]}/{r[1][1]}) · 7-kun: {_pct(*r[7])} ({r[7][0]}/{r[7][1]}) · "
        f"30-kun: {_pct(*r[30])} ({r[30][0]}/{r[30][1]})",
        f"<i>7- va 30-kun: shu kundan keyingi bir hafta ichida qaytganlar. Kuzatuv {a['track_start'] or '—'} dan.</i>",
        "",
        "🪜 <b>Yo'l</b> (oxirgi 30 kunda kelganlar)",
        f"/start: {f['start']} → odat qo'shgan: {f['habit']} ({_pct(f['habit'], f['start'])}) → "
        f"belgi qo'ygan: {f['checkin']} ({_pct(f['checkin'], f['start'])}) → 7 kundan keyin faol: {f['week']} ({_pct(f['week'], f['start'])})",
        "",
        "🧩 <b>Funksiyalar</b> (7 kun: marta / odam)",
    ]
    for name, (cnt, users) in a["usage"].items():
        lines.append(f"{name}: {cnt} / {users}")
    lines += [
        f"⏱ Jami fokus: {a['focus_minutes']} daqiqa",
        "",
        f"🎯 Faol odatlar: {a['habits_active']} · 👥 faol challenge'lar: {a['challenges_active']} ({a['challenge_members']} qatnashchi)",
        f"✉️ Javob kutayotgan fikrlar: {a['feedback_open']}",
        "\n🔒 <i>Faqat umumiy raqamlar — kimningdir kayfiyati yoki odatlari ko'rsatilmaydi.</i>",
    ]
    return "\n".join(lines)


def _back_settings_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Sozlamalar", callback_data="back_to_settings")]])


@router.callback_query(F.data == "admin_analytics", admin_only)
async def cb_analytics(callback: CallbackQuery):
    text = analytics_text(await compute_analytics())
    await callback.message.edit_text(text, reply_markup=_back_settings_kb(), parse_mode="HTML")
    await callback.answer()


@router.message(Command("analytics"))
async def cmd_analytics(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer(analytics_text(await compute_analytics()), parse_mode="HTML")


async def send_admin_weekly_report(bot: Bot):
    """Har yakshanba 21:00 da adminlarga haftalik analitika."""
    ids = admin_ids()
    if not ids:
        return
    text = analytics_text(await compute_analytics(), title="📈 <b>Haftalik hisobot (admin)</b>")
    for aid in ids:
        try:
            await bot.send_message(chat_id=aid, text=text, parse_mode="HTML")
        except Exception:
            log.warning("Admin hisobotini yuborib bo'lmadi (%s)", aid)


# =====================================================================
#  5. Fikr-mulohaza (/feedback)
# =====================================================================
async def _start_feedback(target: Message, state: FSMContext, user_id: int, edit: bool):
    if await db.count_feedback_today(user_id) >= FEEDBACK_PER_DAY:
        text = "Bugun yetarlicha fikr yubordingiz — rahmat! Ertaga yana yozishingiz mumkin."
        await (target.edit_text(text) if edit else target.answer(text))
        return
    await state.set_state(FeedbackFSM.text)
    text = ("✉️ <b>Taklif, savol yoki shikoyatingizni yozing.</b>\n\n"
            "Xabar bot egasiga yetkaziladi va javob shu yerga keladi. Bekor qilish: /cancel")
    await (target.edit_text(text, parse_mode="HTML") if edit else target.answer(text, parse_mode="HTML"))


@router.message(Command("feedback"))
async def cmd_feedback(message: Message, state: FSMContext):
    await _start_feedback(message, state, message.from_user.id, edit=False)


@router.callback_query(F.data == "feedback_start")
async def cb_feedback(callback: CallbackQuery, state: FSMContext):
    await _start_feedback(callback.message, state, callback.from_user.id, edit=True)
    await callback.answer()


@router.message(FeedbackFSM.text)
async def fsm_feedback_text(message: Message, state: FSMContext, bot: Bot):
    text = (message.text or "").strip()
    if not text:
        await message.answer("✍️ Iltimos, matn yozing (bekor qilish: /cancel).")
        return
    await state.clear()
    fid = await db.add_feedback(message.from_user.id, text[:1000])
    user = message.from_user
    username = f" (@{user.username})" if user.username else ""
    for aid in admin_ids():
        try:
            await bot.send_message(
                chat_id=aid,
                text=f"✉️ <b>Yangi fikr #{fid}</b>\n👤 {esc(user.full_name)}{esc(username)} · id {user.id}\n\n{esc(text[:1000])}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="↩️ Javob berish", callback_data=f"fbreply_{fid}")
                ]]),
                parse_mode="HTML"
            )
        except Exception:
            log.warning("Fikrni adminga yuborib bo'lmadi (%s)", aid)
    await message.answer("✅ Rahmat! Fikringiz yetkazildi. Javob shu chatga keladi.")


@router.callback_query(F.data.startswith("fbreply_"), admin_only)
async def cb_feedback_reply(callback: CallbackQuery, state: FSMContext):
    fid = int(callback.data.split("_")[1])
    fb = await db.get_feedback(fid)
    if not fb:
        await callback.answer("Topilmadi.", show_alert=True)
        return
    await state.set_state(AdminFSM.feedback_reply)
    await state.update_data(feedback_id=fid)
    await callback.message.answer(f"↩️ <b>#{fid}</b> ga javobingizni yozing (bekor qilish: /cancel):", parse_mode="HTML")
    await callback.answer()


@router.message(AdminFSM.feedback_reply)
async def fsm_feedback_reply(message: Message, state: FSMContext, bot: Bot):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("✍️ Javobni matn bilan yozing (bekor qilish: /cancel).")
        return
    fid = (await state.get_data())["feedback_id"]
    await state.clear()
    fb = await db.get_feedback(fid)
    try:
        await bot.send_message(
            chat_id=fb["user_id"],
            text=f"💬 <b>Bot jamoasidan javob</b> (fikringiz bo'yicha):\n\n<i>«{esc(fb['text'][:200])}»</i>\n\n{esc(text)}",
            parse_mode="HTML"
        )
    except Exception:
        await message.answer("⚠️ Javobni yuborib bo'lmadi (foydalanuvchi botni bloklagan bo'lishi mumkin).")
        return
    await db.set_feedback_reply(fid, text)
    await message.answer(f"✅ #{fid} ga javob yuborildi.")


@router.callback_query(F.data == "admin_feedbacks", admin_only)
async def cb_feedback_list(callback: CallbackQuery):
    items = await db.get_recent_feedback(10)
    lines = ["✉️ <b>So'nggi fikrlar</b> (javobsizlari tepada)\n"]
    rows = []
    for f in items:
        mark = "✅" if f["reply"] else "🆕"
        lines.append(f"{mark} <b>#{f['id']}</b> · {esc(f['full_name'] or f['user_id'])} · {f['created_at']}\n{esc(f['text'][:150])}\n")
        if not f["reply"]:
            rows.append([InlineKeyboardButton(text=f"↩️ #{f['id']} ga javob", callback_data=f"fbreply_{f['id']}")])
    if not items:
        lines.append("Hozircha fikrlar yo'q.")
    rows.append([InlineKeyboardButton(text="🔙 Sozlamalar", callback_data="back_to_settings")])
    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await callback.answer()


# =====================================================================
#  9. Matnlarni boshqarish: kayfiyat maslahatlari
# =====================================================================
@router.callback_query(F.data == "admin_advice", admin_only)
async def cb_advice_menu(callback: CallbackQuery):
    await ensure_seeded()
    rows = [[InlineKeyboardButton(text=name, callback_data=f"admadv_{key}")] for key, name in ENERGY_NAMES.items()]
    rows.append([InlineKeyboardButton(text="🔙 Sozlamalar", callback_data="back_to_settings")])
    await callback.message.edit_text(
        "📝 <b>Kayfiyat maslahatlari</b>\n\nFoydalanuvchida shu kayfiyatga mos shaxsiy ko'nikma bo'lmasa ko'rsatiladigan "
        "zaxira tavsiyalar. Qaysi kayfiyatni tahrirlaymiz?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML"
    )
    await callback.answer()


async def _advice_view(energy: str):
    items = await db.get_advice_items(energy)
    lines = [f"📝 <b>{ENERGY_NAMES.get(energy, energy)}</b> — maslahatlar\n"]
    rows = []
    for i, (aid, text) in enumerate(items, 1):
        lines.append(f"{i}. {text}")
        rows.append([InlineKeyboardButton(text=f"🗑 {i}-ni o'chirish", callback_data=f"admadvdel_{aid}_{energy}")])
    if not items:
        lines.append("<i>Bo'sh — koddagi standart maslahatlar ko'rsatiladi.</i>")
    rows.append([InlineKeyboardButton(text="➕ Maslahat qo'shish", callback_data=f"admadvadd_{energy}")])
    rows.append([InlineKeyboardButton(text="🔙 Kayfiyatlar", callback_data="admin_advice")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("admadv_"), admin_only)
async def cb_advice_list(callback: CallbackQuery):
    energy = callback.data.split("_", 1)[1]
    if energy not in ENERGY_NAMES:
        await callback.answer()
        return
    text, markup = await _advice_view(energy)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("admadvdel_"), admin_only)
async def cb_advice_delete(callback: CallbackQuery):
    _, aid, energy = callback.data.split("_", 2)
    await db.delete_advice(int(aid))
    text, markup = await _advice_view(energy)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("O'chirildi")


@router.callback_query(F.data.startswith("admadvadd_"), admin_only)
async def cb_advice_add(callback: CallbackQuery, state: FSMContext):
    energy = callback.data.split("_", 1)[1]
    await state.set_state(AdminFSM.advice_text)
    await state.update_data(energy=energy)
    await callback.message.answer(
        f"✍️ <b>{ENERGY_NAMES.get(energy, energy)}</b> uchun yangi maslahat matnini yozing (bekor qilish: /cancel):",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(AdminFSM.advice_text)
async def fsm_advice_text(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    text = (message.text or "").strip()
    if not text or len(text) > 400:
        await message.answer("⚠️ Matn 1–400 belgi bo'lishi kerak.")
        return
    energy = (await state.get_data())["energy"]
    await state.clear()
    await db.add_advice(energy, esc(text))
    view, markup = await _advice_view(energy)
    await message.answer("✅ Qo'shildi.\n\n" + view, reply_markup=markup, parse_mode="HTML")


# =====================================================================
#  9. Matnlarni boshqarish: odat shablonlari
# =====================================================================
def template_label(t) -> str:
    import keyboards as kb  # aylanma importdan qochish uchun
    if t["habit_type"] == "challenge":
        detail = f"⏰ {t['check_in_time']}"
    else:
        detail = ENERGY_NAMES.get(t["required_energy"], "⚡")
    return f"{t['title']} · {detail} · {kb.frequency_label(t['frequency'])} · {t['target_days']} kun"


async def _templates_view():
    items = await db.get_templates()
    lines = ["📚 <b>Odat shablonlari</b>\n", "Foydalanuvchi yangi odat qo'shayotganda shulardan birini bir bosishda tanlay oladi.\n"]
    rows = []
    for i, t in enumerate(items, 1):
        lines.append(f"{i}. {esc(template_label(t))}")
        rows.append([InlineKeyboardButton(text=f"🗑 {i}-ni o'chirish", callback_data=f"admtpldel_{t['id']}")])
    rows.append([InlineKeyboardButton(text="➕ Shablon qo'shish", callback_data="admtpladd")])
    rows.append([InlineKeyboardButton(text="🔙 Sozlamalar", callback_data="back_to_settings")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "admin_templates", admin_only)
async def cb_templates(callback: CallbackQuery):
    await ensure_seeded()
    text, markup = await _templates_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("admtpldel_"), admin_only)
async def cb_template_delete(callback: CallbackQuery):
    await db.delete_template(int(callback.data.split("_")[1]))
    text, markup = await _templates_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("O'chirildi")


@router.callback_query(F.data == "admtpladd", admin_only)
async def cb_template_add(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFSM.template_line)
    await callback.message.answer(
        "✍️ <b>Shablonni bitta qatorda yozing:</b>\n\n"
        "<code>Nomi | skill | energiya | kunlar | chastota</code>\n"
        "<code>Nomi | challenge | HH:MM | kunlar | chastota</code>\n\n"
        "Energiya: high, focus, neutral, fatigued, low. Chastota ixtiyoriy: every_day (standart), "
        "odd_days, even_days, alternate, once_week, weekly:3, days:0,2,4\n\n"
        "Misollar:\n<code>Kitob o'qish | skill | focus | 30</code>\n<code>Erta turish | challenge | 05:30 | 21</code>\n"
        "<code>Yugurish | skill | high | 30 | weekly:3</code>\n\nBekor qilish: /cancel",
        parse_mode="HTML"
    )
    await callback.answer()


def parse_template_line(line: str):
    """'Nomi | skill | focus | 30 | weekly:3' -> dict yoki (None, xato matni)."""
    parts = [p.strip() for p in line.split("|")]
    if len(parts) < 4:
        return None, "Kamida 4 qism bo'lishi kerak: Nomi | turi | energiya yoki vaqt | kunlar"
    title, htype, detail, days = parts[:4]
    freq = parts[4] if len(parts) > 4 and parts[4] else "every_day"
    if not title or len(title) > 60:
        return None, "Nom 1–60 belgi bo'lishi kerak."
    if htype not in ("skill", "challenge"):
        return None, "Turi: skill yoki challenge."
    if not days.isdigit() or not 1 <= int(days) <= 365:
        return None, "Kunlar 1–365 oralig'ida bo'lishi kerak."
    if not db.is_valid_frequency(freq):
        return None, f"Noto'g'ri chastota: {freq}"
    tpl = {"title": title, "habit_type": htype, "frequency": freq, "target_days": int(days),
           "check_in_time": None, "required_energy": None}
    if htype == "challenge":
        import re
        m = re.match(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$", detail)
        if not m:
            return None, "Challenge uchun vaqt HH:MM formatida bo'lishi kerak."
        tpl["check_in_time"] = f"{int(m.group(1)):02d}:{m.group(2)}"
    else:
        if detail not in ENERGY_NAMES:
            return None, "Energiya: high, focus, neutral, fatigued yoki low."
        tpl["required_energy"] = detail
    return tpl, None


@router.message(AdminFSM.template_line)
async def fsm_template_line(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    tpl, error = parse_template_line(message.text or "")
    if error:
        await message.answer(f"⚠️ {esc(error)}\nQaytadan yozing yoki /cancel.", parse_mode="HTML")
        return
    await state.clear()
    await db.add_template(tpl["title"], tpl["habit_type"], tpl["frequency"], tpl["check_in_time"],
                          tpl["required_energy"], tpl["target_days"])
    text, markup = await _templates_view()
    await message.answer("✅ Shablon qo'shildi.\n\n" + text, reply_markup=markup, parse_mode="HTML")
