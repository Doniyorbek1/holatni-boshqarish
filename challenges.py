"""
Guruh challenge'lari: bir-birini taniydigan bir nechta odam bitta odatni birgalikda shakllantiradi.

- Har bir qatnashchi uchun oddiy odat yaratiladi (habits.challenge_id bilan bog'langan), shuning uchun
  mikro, muzlatish, kalendar, tahlil va eslatmalar shaxsiy odatlardagidek ishlaydi.
- Faqat tanishlar: yopiq havola + har bir qo'shilish so'rovini yaratuvchi tasdiqlaydi.
- Rejim yaratishda tanlanadi: "simple" (faqat kunlik natija) yoki "team" (jamoaviy zanjir, 80%).
- Kunlik natija: challenge Telegram guruhiga ulangan bo'lsa guruhga, aks holda har bir qatnashchiga shaxsan.
"""
import asyncio
import html
import logging
import re
from datetime import datetime, timedelta

from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramRetryAfter, TelegramForbiddenError, TelegramBadRequest
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import database as db
import keyboards as kb
from states import ChallengeFSM

log = logging.getLogger("challenges")

router = Router()  # shaxsiy chat; handlers.router ichiga ulanadi (menyu va /cancel middleware'i ishlashi uchun)
router.message.filter(F.chat.type == "private")
group_router = Router()  # Telegram guruhlari (faqat ulash buyruqlari)
group_router.message.filter(F.chat.type.in_({"group", "supergroup"}))

MENU_TEXT = "👥 Guruh challenge"
TIME_RE = re.compile(r"^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$")
MODE_NAMES = {"simple": "📋 Oddiy (kunlik natija)", "team": "👥 Jamoaviy zanjir"}
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
SUMMARY_DELAY = 0.05

_bot_username = None


def esc(value) -> str:
    return html.escape(str(value)) if value is not None else ""


def today():
    return datetime.now(db.TZ_GMT5).date()


async def bot_username(bot: Bot) -> str:
    global _bot_username
    if not _bot_username:
        try:
            _bot_username = (await bot.me()).username
        except Exception:
            return "bot"
    return _bot_username


def _name(row) -> str:
    return esc((row["display_name"] or "Qatnashchi")[:24])


def _type_label(ch) -> str:
    return "⏰ Qat'iy vaqtli" if ch["habit_type"] == "challenge" else "⚡ Ko'nikma"


def _with_row(markup: InlineKeyboardMarkup, *buttons) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(markup.inline_keyboard) + [list(buttons)])


async def _send(bot: Bot, chat_id: int, text: str, markup=None) -> bool:
    """Xavfsiz yuborish: flood limitda kutadi, bloklagan foydalanuvchida jim o'tadi."""
    for _ in range(2):
        try:
            await bot.send_message(chat_id=chat_id, text=text, reply_markup=markup, parse_mode="HTML")
            await asyncio.sleep(SUMMARY_DELAY)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except TelegramForbiddenError:
            await db.mark_user_blocked(chat_id)
            return False
        except Exception:
            log.exception("Challenge xabarini yuborib bo'lmadi (chat %s)", chat_id)
            return False
    return False


# =====================================================================
#  Hisob-kitob: reyting, bugungi holat, jamoaviy zanjir
# =====================================================================
def _day_ratio(rows, d, logs, freezes):
    """Shu kuni nechta qatnashchi bajardi / nechtasi hisobga olinadi (muzlatganlar uzrli)."""
    done = counted = 0
    for r in rows:
        if db.get_habit_start_date(r["habit"]) > d:
            continue  # hali qo'shilmagan edi
        status = logs.get((r["habit_id"], d.isoformat()))
        if status in (1, 2):
            done += 1
            counted += 1
        elif (r["user_id"], d) in freezes:
            continue  # ❄️ uzrli
        else:
            counted += 1
    return done, counted


def _team_streak(ch, rows, logs, freezes, t) -> int:
    thr = (ch["threshold"] or 80) / 100
    start, end = db._to_date(ch["start_date"]), db.challenge_end_date(ch)
    n = db.weekly_n(ch["frequency"])
    streak = 0
    if not n:
        sched = db.challenge_as_habit(ch)
        d = min(t, end)
        while d >= start:
            if db.is_habit_scheduled_for_date(sched, d):
                done, counted = _day_ratio(rows, d, logs, freezes)
                if counted and done / counted >= thr:
                    streak += 1
                elif d == t or not counted:
                    pass  # bugun hali tugamagan / hech kim hisobga olinmaydi
                else:
                    break
            d -= timedelta(days=1)
        return streak
    # "Haftada N marta": hafta me'yorini bajarganlar ulushi
    current = db.week_start(min(t, end))
    w = current
    while w >= db.week_start(start):
        met = counted = 0
        for r in rows:
            h_start = db.get_habit_start_date(r["habit"])
            if h_start > w + timedelta(days=6):
                continue
            cnt = sum(1 for i in range(7)
                      if logs.get((r["habit_id"], (w + timedelta(days=i)).isoformat())) in (1, 2))
            quota = n if h_start <= w else max(1, min(n, int(n * (7 - h_start.weekday()) / 7 + 0.5)))
            counted += 1
            met += cnt >= quota
        if counted and met / counted >= thr:
            streak += 1
        elif w == current:
            pass
        else:
            break
        w -= timedelta(days=7)
    return streak


async def compute_board(ch, ref_date=None) -> dict:
    t = ref_date or today()
    start, end = db._to_date(ch["start_date"]), db.challenge_end_date(ch)
    last = min(t, end)
    members = await db.get_challenge_members(ch["id"])
    logs = await db.get_logs_for_habits([m["habit_id"] for m in members], start.isoformat(), end.isoformat())
    freezes = await db.get_freezes_for_users([m["user_id"] for m in members], start.isoformat(), end.isoformat())
    n = db.weekly_n(ch["frequency"])
    week = [db.week_start(t) + timedelta(days=i) for i in range(7)]

    rows = []
    for m in members:
        habit = await db.get_habit_by_id(m["habit_id"])
        hid = m["habit_id"]
        mine = {d: s for (h, d), s in logs.items() if h == hid and d <= last.isoformat()}
        expected = db.get_expected_in_period(habit, start, last) if last >= start else 0
        done = sum(1 for s in mine.values() if s in (1, 2))
        micro = sum(1 for s in mine.values() if s == 2)
        rows.append({
            "user_id": m["user_id"], "habit_id": hid, "habit": habit, "display_name": m["display_name"],
            "nudges_enabled": m["nudges_enabled"],
            "expected": expected, "done": done, "micro": micro,
            "pct": min(100, round(done * 100 / expected)) if expected else None,
            "streak": await db.get_habit_streak(hid) if t >= start else 0,
            "today": logs.get((hid, t.isoformat())),
            "frozen": (m["user_id"], t) in freezes,
            "week_done": sum(1 for d in week if logs.get((hid, d.isoformat())) in (1, 2)) if n else 0,
        })
    rows.sort(key=lambda r: (-(r["pct"] if r["pct"] is not None else -1), -r["streak"], (r["display_name"] or "").lower()))

    in_period = start <= t <= end
    scheduled_today = in_period and (bool(n) or db.is_habit_scheduled_for_date(db.challenge_as_habit(ch), t))
    done_today, counted_today = _day_ratio(rows, t, logs, freezes) if in_period else (0, 0)
    total_exp = sum(r["expected"] for r in rows)
    return {
        "rows": rows, "start": start, "end": end, "t": t, "weekly_n": n,
        "day_no": (t - start).days + 1, "in_period": in_period, "scheduled_today": scheduled_today,
        "done_today": done_today, "counted_today": counted_today,
        "team": _team_streak(ch, rows, logs, freezes, t) if ch["mode"] == "team" and t >= start else None,
        "group_pct": round(sum(r["done"] for r in rows) * 100 / total_exp) if total_exp else None,
    }


def _team_line(ch, b) -> str:
    unit = "hafta" if b["weekly_n"] else "kun"
    line = f"👥 Jamoaviy zanjir: <b>{b['team']} {unit}</b>"
    if b["scheduled_today"] and b["counted_today"] and not b["weekly_n"]:
        thr = ch["threshold"] or 80
        pct = round(b["done_today"] * 100 / b["counted_today"])
        need = -(-thr * b["counted_today"] // 100) - b["done_today"]  # yuqoriga yaxlitlash
        if need <= 0:
            line += f"\n   Bugun {pct}% ✅ — zanjir davom etmoqda!"
        else:
            line += f"\n   Bugun hozircha {pct}% — zanjir uchun yana <b>{need}</b> kishi kerak ({thr}%)!"
    return line


# =====================================================================
#  Matnlar: karta, kunlik natija, yakuniy natija
# =====================================================================
async def card_view(ch, user_id: int):
    b = await compute_board(ch)
    t = b["t"]
    is_owner = ch["owner_id"] == user_id
    unit = "hafta" if b["weekly_n"] else "kun"
    lines = [
        f"👥 <b>{esc(ch['title'])}</b>",
        f"{_type_label(ch)} · {kb.frequency_label(ch['frequency'])} · {ch['target_days']} kun",
        f"Rejim: {MODE_NAMES.get(ch['mode'], ch['mode'])}" + (f" ({ch['threshold']}%)" if ch["mode"] == "team" else ""),
        f"📅 {b['start'].strftime('%d.%m')} — {b['end'].strftime('%d.%m.%Y')}",
    ]
    if ch["check_in_time"]:
        lines.append(f"⏰ Eslatish vaqti: {esc(ch['check_in_time'])}")
    if ch["status"] != "active":
        lines.append("🏁 <b>Yakunlangan</b>")
    elif t < b["start"]:
        lines.append(f"⏳ <b>{b['start'].strftime('%d.%m')}</b> da boshlanadi")
    else:
        lines.append(f"📍 {b['day_no']}-kun / {ch['target_days']}")
    lines.append(f"👤 Qatnashchilar: {len(b['rows'])}/{db.MAX_CHALLENGE_MEMBERS}"
                 + (" · 💬 guruhga ulangan" if ch["group_chat_id"] else ""))

    if t >= b["start"]:
        lines.append("\n🏆 <b>Reyting</b> (bajarilish foizi):")
        for i, r in enumerate(b["rows"], 1):
            pct = "—" if r["pct"] is None else f"{r['pct']}%"
            micro = f" · 🟡{r['micro']}" if r["micro"] else ""
            me = " <i>(siz)</i>" if r["user_id"] == user_id else ""
            lines.append(f"{MEDALS.get(i, f'{i}.')} {_name(r)}{me} — {pct} · 🔥{r['streak']} {unit}{micro}")
        if b["team"] is not None:
            lines.append("\n" + _team_line(ch, b))
        if b["scheduled_today"] and not b["weekly_n"]:
            lines.append(f"\nBugun: {b['done_today']}/{b['counted_today']} kishi bajardi")
    else:
        lines.append("\n👤 " + ", ".join(_name(r) for r in b["rows"]))

    rows = []
    if ch["status"] == "active":
        if b["scheduled_today"]:
            rows.append([InlineKeyboardButton(text="👋 Turtki yuborish", callback_data=f"chnudge_{ch['id']}")])
        rows.append([InlineKeyboardButton(text="🔗 Taklif havolasi", callback_data=f"chinvite_{ch['id']}")])
        if is_owner:
            pending = await db.get_pending_requests(ch["id"])
            label = f"⚙️ Qatnashchilar" + (f" ({len(pending)} ta so'rov)" if pending else "")
            rows.append([
                InlineKeyboardButton(text=label, callback_data=f"chmembers_{ch['id']}"),
                InlineKeyboardButton(text="💬 Guruh chati", callback_data=f"chgroup_{ch['id']}"),
            ])
            rows.append([InlineKeyboardButton(text="🏁 Yakunlash", callback_data=f"chend_{ch['id']}")])
        else:
            me = next((r for r in b["rows"] if r["user_id"] == user_id), None)
            nudge_on = me is None or me["nudges_enabled"]
            rows.append([
                InlineKeyboardButton(text="🔔 Turtkilar: yoqilgan" if nudge_on else "🔕 Turtkilar: o'chirilgan",
                                     callback_data=f"chnudgeset_{ch['id']}"),
                InlineKeyboardButton(text="🚪 Chiqish", callback_data=f"chleave_{ch['id']}"),
            ])
    rows.append([InlineKeyboardButton(text="🔙 Challenge'lar", callback_data="chlist")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def summary_text(ch, b) -> str:
    n = b["weekly_n"]
    lines = [f"👥 <b>{esc(ch['title'])}</b> — {b['day_no']}-kun / {ch['target_days']}"]
    if n:
        lines.append(f"Bu hafta (me'yor: {n} marta):")
        for r in sorted(b["rows"], key=lambda r: -r["week_done"]):
            mark = "✅" if r["week_done"] >= n else "▫️"
            today_note = " · bugun ✅" if r["today"] in (1, 2) else ""
            lines.append(f"{mark} {_name(r)} — {r['week_done']}/{n}{today_note}")
    else:
        lines.append(f"Bugun: <b>{b['done_today']}/{b['counted_today']}</b> kishi bajardi")
        waiting = []
        for r in b["rows"]:
            if db.get_habit_start_date(r["habit"]) > b["t"]:
                continue
            if r["today"] == 1:
                lines.append(f"✅ {_name(r)} · 🔥{r['streak']}")
            elif r["today"] == 2:
                lines.append(f"🟡 {_name(r)} · 🔥{r['streak']}")
            elif r["frozen"]:
                lines.append(f"❄️ {_name(r)} (muzlatilgan)")
            elif r["today"] == 0:
                lines.append(f"❌ {_name(r)}")
            else:
                waiting.append(_name(r))
        if waiting:
            lines.append(f"⏳ Hali belgilamagan: {', '.join(waiting)}")
    if b["team"] is not None:
        lines.append("\n" + _team_line(ch, b))
    return "\n".join(lines)


def final_text(ch, b) -> str:
    unit = "hafta" if b["weekly_n"] else "kun"
    lines = [f"🏁 <b>«{esc(ch['title'])}» yakunlandi!</b> ({ch['target_days']} kun)\n"]
    for i, r in enumerate(b["rows"], 1):
        pct = "—" if r["pct"] is None else f"{r['pct']}%"
        lines.append(f"{MEDALS.get(i, f'{i}.')} {_name(r)} — {pct}")
    if b["group_pct"] is not None:
        lines.append(f"\n📈 Guruhning umumiy natijasi: <b>{b['group_pct']}%</b>")
    if b["team"] is not None:
        lines.append(f"👥 Jamoaviy zanjir: <b>{b['team']} {unit}</b>")
    lines.append("\nHammaga rahmat! 🙌 Yangi challenge: 👥 Guruh challenge menyusidan.")
    return "\n".join(lines)


async def deliver(bot: Bot, ch, text: str, rows):
    """Guruhga ulangan bo'lsa — guruhga, aks holda har bir qatnashchiga shaxsan."""
    username = await bot_username(bot)
    if ch["group_chat_id"]:
        markup = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="📊 Reyting va turtki", url=f"https://t.me/{username}?start=chv_{ch['code']}")
        ]])
        try:
            await bot.send_message(chat_id=ch["group_chat_id"], text=text, reply_markup=markup, parse_mode="HTML")
            return
        except (TelegramForbiddenError, TelegramBadRequest):
            # Bot guruhdan chiqarilgan yoki guruh o'chirilgan — shaxsiy xabarlarga qaytamiz
            await db.set_challenge_group(ch["id"], None)
            await _send(bot, ch["owner_id"], f"⚠️ «{esc(ch['title'])}» natijasini guruhga yozib bo'lmadi "
                                             "(bot guruhdan chiqarilgan bo'lishi mumkin). Endi natijalar har bir qatnashchiga shaxsan yuboriladi.")
        except Exception:
            log.exception("Guruhga yuborishda xatolik (challenge %s)", ch["id"])
    markup = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📊 Batafsil", callback_data=f"chview_{ch['id']}")
    ]])
    for r in rows:
        await _send(bot, r["user_id"], text, markup)


async def finalize_challenge(bot: Bot, ch):
    if not await db.finish_challenge(ch["id"]):
        return
    b = await compute_board(ch, ref_date=min(today(), db.challenge_end_date(ch)))
    await deliver(bot, ch, final_text(ch, b), b["rows"])


async def send_challenge_summaries(bot: Bot):
    """Har kuni 22:30: faol challenge'lar bo'yicha kunlik natija; oxirgi kuni yakuniy natija."""
    t = today()
    for ch in await db.get_active_challenges():
        try:
            start, end = db._to_date(ch["start_date"]), db.challenge_end_date(ch)
            if t < start:
                continue
            if t <= end:
                b = await compute_board(ch)
                if b["scheduled_today"] and b["rows"]:
                    await deliver(bot, ch, summary_text(ch, b), b["rows"])
            if t >= end:
                await finalize_challenge(bot, await db.get_challenge(ch["id"]))
        except Exception:
            log.exception("Challenge natijasi xatosi (challenge %s)", ch["id"])


# =====================================================================
#  Ro'yxat va karta
# =====================================================================
async def list_view(user_id: int):
    items = await db.get_user_challenges(user_id)
    lines = ["👥 <b>Guruh challenge'lari</b>\n",
             "Tanishlaringiz bilan bitta odatni birga shakllantiring: har kim o'zi belgilaydi, "
             "guruh esa kim bajarayotganini ko'rib turadi."]
    rows = []
    for c in items:
        if c["member_status"] == "pending":
            icon = "⏳"
        elif c["status"] != "active":
            icon = "🏁"
        else:
            icon = "🟢"
        rows.append([InlineKeyboardButton(text=f"{icon} {c['title']}", callback_data=f"chview_{c['id']}")])
    if not items:
        lines.append("\nSizda hali challenge yo'q.")
    rows.append([InlineKeyboardButton(text="➕ Yangi challenge yaratish", callback_data="chnew")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text == MENU_TEXT)
async def show_challenges(message: Message):
    text, markup = await list_view(message.from_user.id)
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "chlist")
async def cb_list(callback: CallbackQuery):
    text, markup = await list_view(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


async def _member_challenge(callback: CallbackQuery, cid: int, need_active_member=True):
    """Challenge va foydalanuvchining a'zoligini tekshiradi."""
    ch = await db.get_challenge(cid)
    member = await db.get_member(cid, callback.from_user.id) if ch else None
    if not ch or not member or (need_active_member and member["status"] != "active"):
        await callback.answer("Siz bu challenge qatnashchisi emassiz.", show_alert=True)
        return None
    return ch


@router.callback_query(F.data.startswith("chview_"))
async def cb_view(callback: CallbackQuery):
    cid = int(callback.data.split("_")[1])
    ch = await db.get_challenge(cid)
    member = await db.get_member(cid, callback.from_user.id) if ch else None
    if member and member["status"] == "pending":
        await callback.answer("So'rovingiz hali tasdiqlanmagan.", show_alert=True)
        return
    if not await _member_challenge(callback, cid):
        return
    text, markup = await card_view(ch, callback.from_user.id)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chinvite_"))
async def cb_invite(callback: CallbackQuery, bot: Bot):
    ch = await _member_challenge(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    link = f"https://t.me/{await bot_username(bot)}?start=ch_{ch['code']}"
    await callback.message.answer(
        f"🔗 <b>«{esc(ch['title'])}» taklif havolasi:</b>\n{link}\n\n"
        "Havolani faqat tanishlaringizga yuboring. Har bir qo'shilish so'rovini challenge yaratuvchisi tasdiqlaydi — "
        "havola begonaga o'tib ketsa ham, u tasdiqsiz qo'shila olmaydi.",
        parse_mode="HTML", disable_web_page_preview=True
    )
    await callback.answer()


# =====================================================================
#  Yaratish (FSM)
# =====================================================================
@router.callback_query(F.data == "chnew")
async def cb_new(callback: CallbackQuery, state: FSMContext):
    if await db.count_user_active_challenges(callback.from_user.id) >= db.MAX_ACTIVE_CHALLENGES:
        await callback.answer(f"Bir vaqtda ko'pi bilan {db.MAX_ACTIVE_CHALLENGES} ta challenge'da qatnashish mumkin.", show_alert=True)
        return
    await state.clear()
    await state.set_state(ChallengeFSM.title)
    await callback.message.edit_text(
        "➕ <b>Yangi guruh challenge</b>\n\nChallenge nomini yozing (masalan: <i>30 kunlik ertalabki yugurish</i>).\n"
        "Bekor qilish: /cancel", parse_mode="HTML"
    )
    await callback.answer()


@router.message(ChallengeFSM.title)
async def fsm_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not title or len(title) > 60:
        await message.answer("⚠️ Nom 1–60 belgi bo'lishi kerak. Qaytadan yozing:")
        return
    await state.update_data(title=title)
    await state.set_state(ChallengeFSM.habit_type)
    await message.answer("Bu qanday turdagi odat?", reply_markup=kb.habit_type_kb)


@router.callback_query(ChallengeFSM.habit_type, F.data.in_({"type_challenge", "type_skill"}))
async def fsm_type(callback: CallbackQuery, state: FSMContext):
    await state.update_data(habit_type="challenge" if callback.data == "type_challenge" else "skill")
    await state.set_state(ChallengeFSM.frequency)
    await callback.message.edit_text("Qanday tartibda takrorlanadi?", reply_markup=kb.frequency_kb)
    await callback.answer()


@router.callback_query(ChallengeFSM.frequency, F.data.startswith("freq_"))
async def fsm_frequency(callback: CallbackQuery, state: FSMContext):
    freq = callback.data.split("_", 1)[1]
    if freq == "pick_days":
        await state.update_data(picked_days=[])
        await callback.message.edit_text("✅ <b>Qaysi kunlari?</b> Belgilang va <b>✔️ Tayyor</b> ni bosing.",
                                         reply_markup=kb.make_weekday_picker(set()), parse_mode="HTML")
    elif freq == "pick_weekly":
        await callback.message.edit_text("🔢 <b>Haftada necha marta?</b>", reply_markup=kb.make_weekly_n_picker(), parse_mode="HTML")
    elif freq in kb.FREQUENCY_NAMES:
        await state.update_data(frequency=freq)
        await after_frequency(callback, state)
        return
    await callback.answer()


async def after_frequency(callback: CallbackQuery, state: FSMContext):
    """Chastota tanlangach (oddiy yoki kunlarni tanlash orqali) keyingi bosqich."""
    data = await state.get_data()
    if data["habit_type"] == "challenge":
        await state.set_state(ChallengeFSM.check_in_time)
        await callback.message.edit_text(
            "⏰ Har kuni soat nechada so'ralsin? (Format: <code>06:00</code>)\nHamma qatnashchilarga bir xil vaqtda eslatiladi.",
            parse_mode="HTML"
        )
    else:
        await state.set_state(ChallengeFSM.required_energy)
        await callback.message.edit_text("Qanday energiya talab qiladi?", reply_markup=kb.energy_level_kb)
    await callback.answer()


async def _ask_duration(target, state: FSMContext, edit: bool):
    await state.set_state(ChallengeFSM.target_days)
    text = "⏳ Challenge davomiyligi (yoki kunlar sonini yozing):"
    if edit:
        await target.edit_text(text, reply_markup=kb.duration_kb)
    else:
        await target.answer(text, reply_markup=kb.duration_kb)


@router.message(ChallengeFSM.check_in_time)
async def fsm_time(message: Message, state: FSMContext):
    match = TIME_RE.match((message.text or "").strip().replace(".", ":"))
    if not match:
        await message.answer("⚠️ Vaqt formati noto'g'ri. Masalan: <code>06:00</code>", parse_mode="HTML")
        return
    hour, minute = match.groups()
    await state.update_data(check_in_time=f"{int(hour):02d}:{minute}", required_energy=None)
    await _ask_duration(message, state, edit=False)


@router.callback_query(ChallengeFSM.required_energy, F.data.startswith("energy_"))
async def fsm_energy(callback: CallbackQuery, state: FSMContext):
    await state.update_data(required_energy=callback.data.split("_", 1)[1], check_in_time=None)
    await _ask_duration(callback.message, state, edit=True)
    await callback.answer()


@router.callback_query(ChallengeFSM.target_days, F.data.startswith("days_"))
async def fsm_days_btn(callback: CallbackQuery, state: FSMContext):
    value = callback.data.split("_", 1)[1]
    if value == "custom":
        await callback.message.edit_text("✍️ Kunlar sonini yozing (1–365):")
        await callback.answer()
        return
    await _ask_start(callback.message, state, int(value), edit=True)
    await callback.answer()


@router.message(ChallengeFSM.target_days)
async def fsm_days_text(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit() or not 1 <= int(text) <= 365:
        await message.answer("⚠️ 1 dan 365 gacha butun son yozing:")
        return
    await _ask_start(message, state, int(text), edit=False)


async def _ask_start(target, state: FSMContext, days: int, edit: bool):
    await state.update_data(target_days=days)
    await state.set_state(ChallengeFSM.start)
    t = today()
    monday = t + timedelta(days=7 - t.weekday())
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Bugundan", callback_data="chstart_0"),
         InlineKeyboardButton(text="⏭ Ertadan", callback_data="chstart_1")],
        [InlineKeyboardButton(text=f"📅 Keyingi dushanbadan ({monday.strftime('%d.%m')})", callback_data="chstart_mon")],
    ])
    text = ("📅 <b>Qachondan boshlaymiz?</b>\n\nHamma bir kunda boshlaydi — natijalar solishtirsa bo'ladigan bo'lsin. "
            f"Kech qolganlar boshlangandan keyin {db.JOIN_GRACE_DAYS} kun ichida qo'shila oladi.")
    if edit:
        await target.edit_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(ChallengeFSM.start, F.data.startswith("chstart_"))
async def fsm_start(callback: CallbackQuery, state: FSMContext):
    t = today()
    value = callback.data.split("_", 1)[1]
    start = t + timedelta(days=7 - t.weekday()) if value == "mon" else t + timedelta(days=int(value))
    await state.update_data(start_date=start.isoformat())
    await state.set_state(ChallengeFSM.mode)
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Oddiy — faqat kunlik natija", callback_data="chmode_simple")],
        [InlineKeyboardButton(text="👥 Jamoaviy zanjir (80%)", callback_data="chmode_team")],
    ])
    await callback.message.edit_text(
        "🎯 <b>Challenge rejimini tanlang:</b>\n\n"
        "📋 <b>Oddiy</b> — hamma birga qatnashadi, har kuni kim bajargani va kim bajarmagani e'lon qilinadi. Shu, xolos.\n\n"
        "👥 <b>Jamoaviy zanjir</b> — bundan tashqari guruhning umumiy zanjiri bor: kuni bilan qatnashchilarning kamida "
        "80% i bajarsa zanjir davom etadi, aks holda uziladi. \"Men qilmasam — guruh zanjiri uziladi\" degan mas'uliyat qo'shiladi.",
        reply_markup=markup, parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(ChallengeFSM.mode, F.data.in_({"chmode_simple", "chmode_team"}))
async def fsm_mode(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    if await db.count_user_active_challenges(callback.from_user.id) >= db.MAX_ACTIVE_CHALLENGES:
        await callback.message.edit_text(f"Bir vaqtda ko'pi bilan {db.MAX_ACTIVE_CHALLENGES} ta challenge'da qatnashish mumkin.")
        await callback.answer()
        return
    cid = await db.create_challenge(
        callback.from_user.id, callback.from_user.full_name[:40], data["title"], data["habit_type"],
        data.get("frequency", "every_day"), data.get("check_in_time"), data.get("required_energy"),
        data["target_days"], data["start_date"], "team" if callback.data == "chmode_team" else "simple"
    )
    ch = await db.get_challenge(cid)
    text, markup = await card_view(ch, callback.from_user.id)
    await callback.message.edit_text("✅ <b>Challenge yaratildi!</b>\n\n" + text, reply_markup=markup, parse_mode="HTML")
    link = f"https://t.me/{await bot_username(bot)}?start=ch_{ch['code']}"
    await callback.message.answer(
        f"🔗 <b>Taklif havolasi:</b>\n{link}\n\nTanishlaringizga yuboring. Har bir qo'shilish so'rovi sizga keladi — "
        "siz tasdiqlamaguningizcha hech kim qo'shilmaydi.\n\n"
        "💬 Umumiy Telegram guruhingiz bo'lsa, kartadagi <b>💬 Guruh chati</b> tugmasi orqali ulang — kunlik natijalar o'sha yerga yoziladi.",
        parse_mode="HTML", disable_web_page_preview=True
    )
    await callback.answer()


# =====================================================================
#  Qo'shilish: yopiq havola + yaratuvchi tasdig'i
# =====================================================================
def _join_block_reason(ch, member, members_count: int, user_active: int):
    t = today()
    if ch["status"] != "active":
        return "Bu challenge yakunlangan."
    if t > db._to_date(ch["start_date"]) + timedelta(days=db.JOIN_GRACE_DAYS):
        return f"Qo'shilish muddati o'tgan (challenge boshlanganidan keyin {db.JOIN_GRACE_DAYS} kun ichida qo'shilish mumkin edi)."
    if members_count >= db.MAX_CHALLENGE_MEMBERS:
        return "Challenge'da joy qolmagan."
    if user_active >= db.MAX_ACTIVE_CHALLENGES:
        return f"Siz allaqachon {db.MAX_ACTIVE_CHALLENGES} ta challenge'da qatnashyapsiz."
    return None


async def handle_start_payload(message: Message, payload: str, bot: Bot):
    """/start ch_<kod> (qo'shilish) va /start chv_<kod> (kartani ochish)."""
    kind, _, code = payload.partition("_")
    ch = await db.get_challenge_by_code(code)
    if not ch:
        await message.answer("Bu havola eskirgan yoki noto'g'ri.", reply_markup=kb.main_menu)
        return
    user_id = message.from_user.id
    member = await db.get_member(ch["id"], user_id)
    if member and member["status"] == "active":
        text, markup = await card_view(ch, user_id)
        await message.answer(text, reply_markup=markup, parse_mode="HTML")
        return
    if kind == "chv":
        await message.answer("Siz bu challenge qatnashchisi emassiz.", reply_markup=kb.main_menu)
        return
    if member and member["status"] == "pending":
        await message.answer("⏳ So'rovingiz yuborilgan, yaratuvchi tasdiqlashini kuting.", reply_markup=kb.main_menu)
        return
    members = await db.get_challenge_members(ch["id"])
    reason = _join_block_reason(ch, member, len(members), await db.count_user_active_challenges(user_id))
    if reason:
        await message.answer(f"😔 {reason}", reply_markup=kb.main_menu)
        return
    owner = await db.get_member(ch["id"], ch["owner_id"])
    start, end = db._to_date(ch["start_date"]), db.challenge_end_date(ch)
    text = (
        f"👥 <b>{esc(ch['title'])}</b>\n"
        f"{_type_label(ch)} · {kb.frequency_label(ch['frequency'])} · {ch['target_days']} kun\n"
        f"Rejim: {MODE_NAMES.get(ch['mode'])}\n"
        f"📅 {start.strftime('%d.%m')} — {end.strftime('%d.%m.%Y')}\n"
        f"👤 Yaratuvchi: {_name(owner) if owner else '—'} · qatnashchilar: {len(members)}\n\n"
        "Qo'shilsangiz, qatnashchilar sizning shu challenge bo'yicha belgilaringizni (✅/🟡/❌ va streak) ko'radi. "
        "Kayfiyatingiz va boshqa odatlaringiz hech kimga ko'rinmaydi."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Qo'shilish so'rovini yuborish", callback_data=f"chjoin_{ch['id']}")],
        [InlineKeyboardButton(text="❌ Kerak emas", callback_data="chjoinno")],
    ])
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "chjoinno")
async def cb_join_no(callback: CallbackQuery):
    await callback.message.edit_text("Mayli. Fikringiz o'zgarsa, havolani qayta oching.")
    await callback.answer()


@router.callback_query(F.data.startswith("chjoin_"))
async def cb_join(callback: CallbackQuery, bot: Bot):
    cid = int(callback.data.split("_")[1])
    ch = await db.get_challenge(cid)
    user = callback.from_user
    if not ch:
        await callback.answer("Challenge topilmadi.", show_alert=True)
        return
    member = await db.get_member(cid, user.id)
    if member and member["status"] in ("active", "pending"):
        await callback.answer("Siz allaqachon qatnashchisiz yoki so'rov yuborgansiz.", show_alert=True)
        return
    reason = _join_block_reason(ch, member, len(await db.get_challenge_members(cid)), await db.count_user_active_challenges(user.id))
    if reason:
        await callback.answer(reason, show_alert=True)
        return
    name = user.full_name[:40]
    await db.add_join_request(cid, user.id, name)
    username = f" (@{user.username})" if user.username else ""
    await _send(bot, ch["owner_id"],
                f"👤 <b>{esc(name)}</b>{esc(username)} «{esc(ch['title'])}» challenge'iga qo'shilmoqchi.\n"
                "Tanisingiz bo'lsa — qabul qiling.",
                InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="✅ Qabul qilish", callback_data=f"chapprove_{cid}_{user.id}"),
                    InlineKeyboardButton(text="❌ Rad etish", callback_data=f"chreject_{cid}_{user.id}"),
                ]]))
    await callback.message.edit_text("✅ So'rov yuborildi. Yaratuvchi tasdiqlagach sizga xabar beraman.")
    await callback.answer()


async def _owner_check(callback: CallbackQuery, cid: int):
    ch = await db.get_challenge(cid)
    if not ch or ch["owner_id"] != callback.from_user.id:
        await callback.answer("Bu amal faqat challenge yaratuvchisi uchun.", show_alert=True)
        return None
    return ch


@router.callback_query(F.data.startswith("chapprove_"))
async def cb_approve(callback: CallbackQuery, bot: Bot):
    _, cid_s, uid_s = callback.data.split("_")
    ch = await _owner_check(callback, int(cid_s))
    if not ch:
        return
    uid = int(uid_s)
    member = await db.get_member(ch["id"], uid)
    if not member or member["status"] != "pending":
        await callback.answer("Bu so'rov allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    if len(await db.get_challenge_members(ch["id"])) >= db.MAX_CHALLENGE_MEMBERS:
        await callback.answer("Challenge'da joy qolmagan.", show_alert=True)
        return
    if not await db.approve_member(ch["id"], uid):
        await callback.answer("Qabul qilib bo'lmadi (challenge tugagan bo'lishi mumkin).", show_alert=True)
        return
    start = max(db._to_date(ch["start_date"]), today())
    await _send(bot, uid,
                f"🎉 Siz <b>«{esc(ch['title'])}»</b> challenge'iga qabul qilindingiz!\n"
                f"📅 Boshlanish: {start.strftime('%d.%m')}. Odat ro'yxatingizga qo'shildi — belgilarni odatdagidek qo'yasiz.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📊 Challenge kartasi", callback_data=f"chview_{ch['id']}")]]))
    if ch["group_chat_id"]:
        await _send(bot, ch["group_chat_id"], f"👋 <b>{_name(member)}</b> «{esc(ch['title'])}» challenge'iga qo'shildi!")
    await callback.message.edit_text(f"✅ {_name(member)} qabul qilindi.", parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chreject_"))
async def cb_reject(callback: CallbackQuery, bot: Bot):
    _, cid_s, uid_s = callback.data.split("_")
    ch = await _owner_check(callback, int(cid_s))
    if not ch:
        return
    uid = int(uid_s)
    member = await db.get_member(ch["id"], uid)
    if not member or member["status"] != "pending":
        await callback.answer("Bu so'rov allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    await db.set_member_status(ch["id"], uid, "rejected")
    await _send(bot, uid, f"«{esc(ch['title'])}» challenge'iga so'rovingiz qabul qilinmadi.")
    await callback.message.edit_text(f"❌ {_name(member)} so'rovi rad etildi.", parse_mode="HTML")
    await callback.answer()


# =====================================================================
#  Boshqarish: qatnashchilar, chiqish, yakunlash
# =====================================================================
async def _members_view(ch):
    members = [m for m in await db.get_challenge_members(ch["id"]) if m["user_id"] != ch["owner_id"]]
    pending = await db.get_pending_requests(ch["id"])
    rows = []
    for p in pending:
        rows.append([
            InlineKeyboardButton(text=f"✅ {p['display_name'][:20]}", callback_data=f"chapprove_{ch['id']}_{p['user_id']}"),
            InlineKeyboardButton(text="❌ Rad", callback_data=f"chreject_{ch['id']}_{p['user_id']}"),
        ])
    for m in members:
        rows.append([InlineKeyboardButton(text=f"🚫 Chiqarish: {m['display_name'][:20]}", callback_data=f"chkick_{ch['id']}_{m['user_id']}")])
    rows.append([InlineKeyboardButton(text="🔙 Kartaga", callback_data=f"chview_{ch['id']}")])
    text = (f"⚙️ <b>Qatnashchilar</b> — «{esc(ch['title'])}»\n\n"
            f"⏳ Tasdiq kutayotgan so'rovlar: {len(pending)}\n👤 Qatnashchilar: {len(members) + 1}")
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("chmembers_"))
async def cb_members(callback: CallbackQuery):
    ch = await _owner_check(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    text, markup = await _members_view(ch)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chkick_"))
async def cb_kick(callback: CallbackQuery, bot: Bot):
    _, cid_s, uid_s = callback.data.split("_")
    ch = await _owner_check(callback, int(cid_s))
    if not ch:
        return
    uid = int(uid_s)
    if uid == ch["owner_id"]:
        await callback.answer()
        return
    await db.set_member_status(ch["id"], uid, "removed")
    await _send(bot, uid, f"Siz «{esc(ch['title'])}» challenge'idan chiqarildingiz. Odatingiz shaxsiy odat sifatida qoldi.")
    text, markup = await _members_view(ch)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("Chiqarildi")


@router.callback_query(F.data.startswith("chleave_"))
async def cb_leave(callback: CallbackQuery):
    ch = await _member_challenge(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    if ch["owner_id"] == callback.from_user.id:
        await callback.answer("Yaratuvchi chiqa olmaydi — challenge'ni yakunlashingiz mumkin.", show_alert=True)
        return
    await callback.message.edit_text(
        f"🚪 «{esc(ch['title'])}» challenge'idan chiqasizmi?\nOdatingiz va natijalaringiz shaxsiy odat sifatida qoladi.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, chiqaman", callback_data=f"chleaveok_{ch['id']}"),
            InlineKeyboardButton(text="🔙 Yo'q", callback_data=f"chview_{ch['id']}"),
        ]]), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("chleaveok_"))
async def cb_leave_ok(callback: CallbackQuery, bot: Bot):
    ch = await _member_challenge(callback, int(callback.data.split("_")[1]))
    if not ch or ch["owner_id"] == callback.from_user.id:
        return
    member = await db.get_member(ch["id"], callback.from_user.id)
    await db.set_member_status(ch["id"], callback.from_user.id, "left")
    await _send(bot, ch["owner_id"], f"🚪 {_name(member)} «{esc(ch['title'])}» challenge'idan chiqdi.")
    await callback.message.edit_text("Challenge'dan chiqdingiz. Odatingiz shaxsiy odatlar ro'yxatida qoldi.")
    await callback.answer()


@router.callback_query(F.data.startswith("chend_"))
async def cb_end(callback: CallbackQuery):
    ch = await _owner_check(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    await callback.message.edit_text(
        f"🏁 «{esc(ch['title'])}» challenge'ini hozir yakunlaysizmi?\nYakuniy natija barcha qatnashchilarga yuboriladi.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🏁 Ha, yakunlash", callback_data=f"chendok_{ch['id']}"),
            InlineKeyboardButton(text="🔙 Yo'q", callback_data=f"chview_{ch['id']}"),
        ]]), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("chendok_"))
async def cb_end_ok(callback: CallbackQuery, bot: Bot):
    ch = await _owner_check(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    await finalize_challenge(bot, ch)
    await callback.message.edit_text("🏁 Challenge yakunlandi, natijalar yuborildi.")
    await callback.answer()


# =====================================================================
#  Turtki
# =====================================================================
async def _nudge_view(ch, user_id: int):
    """Turtki yuborish mumkin bo'lgan qatnashchilar menyusi; hech kim bo'lmasa None."""
    b = await compute_board(ch)
    if not b["scheduled_today"]:
        return None
    nudged = await db.get_nudged_today(ch["id"], b["t"].isoformat())
    n = b["weekly_n"]
    targets = [r for r in b["rows"]
               if r["user_id"] != user_id and r["today"] is None and not r["frozen"]
               and r["nudges_enabled"] and r["user_id"] not in nudged
               and db.get_habit_start_date(r["habit"]) <= b["t"]
               and (not n or r["week_done"] < n)]
    if not targets:
        return None
    rows = [[InlineKeyboardButton(text=f"👋 {r['display_name'][:24]}", callback_data=f"chnudgego_{ch['id']}_{r['user_id']}")] for r in targets]
    rows.append([InlineKeyboardButton(text="🔙 Kartaga", callback_data=f"chview_{ch['id']}")])
    text = "👋 <b>Kimga turtki yuboramiz?</b>\n<i>Bugun hali belgilamaganlar. Bir odamga kuniga bitta turtki yuboriladi.</i>"
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("chnudge_"))
async def cb_nudge_menu(callback: CallbackQuery):
    ch = await _member_challenge(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    view = await _nudge_view(ch, callback.from_user.id)
    if not view:
        await callback.answer("Hozir turtki yuboradigan odam yo'q — hamma belgilagan yoki bugun turtki olgan 👍", show_alert=True)
        return
    await callback.message.edit_text(view[0], reply_markup=view[1], parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chnudgego_"))
async def cb_nudge_go(callback: CallbackQuery, bot: Bot):
    _, cid_s, uid_s = callback.data.split("_")
    ch = await _member_challenge(callback, int(cid_s))
    if not ch:
        return
    target = await db.get_member(ch["id"], int(uid_s))
    t = today()
    if not target or target["status"] != "active" or not target["habit_active"] or not target["nudges_enabled"]:
        await callback.answer("Bu qatnashchiga turtki yuborib bo'lmaydi.", show_alert=True)
        return
    if (await db.get_logs_for_date(target["user_id"], t.isoformat())).get(target["habit_id"]) is not None:
        await callback.answer("U bugun allaqachon belgilagan 👍", show_alert=True)
        return
    if not await db.add_nudge(ch["id"], callback.from_user.id, target["user_id"], t.isoformat()):
        await callback.answer("Bugun unga allaqachon turtki yuborilgan.", show_alert=True)
        return
    sender = await db.get_member(ch["id"], callback.from_user.id)
    markup = _with_row(kb.make_check_kb(target["habit_id"], t.isoformat()),
                       InlineKeyboardButton(text="🔕 Turtkilarni o'chirish", callback_data=f"chnudgeset_{ch['id']}"))
    sent = await _send(bot, target["user_id"],
                       f"👋 <b>{_name(sender)}</b> sizga turtki yubordi: bugun <b>«{esc(ch['title'])}»</b> ni unutmang 💪",
                       markup)
    if sent:
        view = await _nudge_view(ch, callback.from_user.id)
        if view:
            await callback.message.edit_text(view[0], reply_markup=view[1], parse_mode="HTML")
        else:
            text, card_markup = await card_view(ch, callback.from_user.id)
            await callback.message.edit_text(text, reply_markup=card_markup, parse_mode="HTML")
        await callback.answer("Turtki yuborildi ✅")
    else:
        await callback.answer("Yuborib bo'lmadi (u botni bloklagan bo'lishi mumkin).", show_alert=True)


@router.callback_query(F.data.startswith("chnudgeset_"))
async def cb_nudge_toggle(callback: CallbackQuery):
    cid = int(callback.data.split("_")[1])
    ch = await _member_challenge(callback, cid)
    if not ch:
        return
    member = await db.get_member(cid, callback.from_user.id)
    enabled = not member["nudges_enabled"]
    await db.set_member_nudges(cid, callback.from_user.id, enabled)
    await callback.answer("🔔 Turtkilar yoqildi" if enabled else "🔕 Turtkilar o'chirildi", show_alert=True)
    if (callback.message.text or "").startswith("👥"):
        text, markup = await card_view(ch, callback.from_user.id)
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


# =====================================================================
#  Telegram guruh chatiga ulash (ixtiyoriy)
# =====================================================================
@router.callback_query(F.data.startswith("chgroup_"))
async def cb_group(callback: CallbackQuery, bot: Bot):
    ch = await _owner_check(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    back = InlineKeyboardButton(text="🔙 Kartaga", callback_data=f"chview_{ch['id']}")
    if ch["group_chat_id"]:
        await callback.message.edit_text(
            "💬 Challenge Telegram guruhiga ulangan: kunlik natijalar guruhga yoziladi.\n"
            "Uzsangiz, natijalar har bir qatnashchiga shaxsan yuboriladi.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔌 Guruhdan uzish", callback_data=f"chgroupoff_{ch['id']}")], [back]
            ])
        )
    else:
        username = await bot_username(bot)
        await callback.message.edit_text(
            "💬 <b>Telegram guruhiga ulash (ixtiyoriy)</b>\n\n"
            "Umumiy guruhingiz bo'lsa, kunlik natijalar har bir qatnashchiga alohida emas, guruhga yoziladi.\n\n"
            "1️⃣ Pastdagi tugmani bosing va guruhingizni tanlang — bot guruhga qo'shiladi va o'zi ulanadi.\n"
            f"2️⃣ Agar bot guruhda allaqachon bo'lsa, guruhga shu buyruqni yozing:\n<code>/ulash {ch['code']}</code>\n\n"
            "<i>Belgilar baribir bot bilan shaxsiy chatda qo'yiladi. Ulashni faqat yaratuvchi qila oladi.</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➕ Guruhga qo'shish", url=f"https://t.me/{username}?startgroup=chg_{ch['code']}")],
                [back]
            ]), parse_mode="HTML"
        )
    await callback.answer()


@router.callback_query(F.data.startswith("chgroupoff_"))
async def cb_group_off(callback: CallbackQuery, bot: Bot):
    ch = await _owner_check(callback, int(callback.data.split("_")[1]))
    if not ch:
        return
    if ch["group_chat_id"]:
        await _send(bot, ch["group_chat_id"], f"🔌 Bu guruh «{esc(ch['title'])}» challenge'idan uzildi.")
    await db.set_challenge_group(ch["id"], None)
    ch = await db.get_challenge(ch["id"])
    text, markup = await card_view(ch, callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("Guruhdan uzildi — natijalar endi shaxsan yuboriladi")


async def _link_group(message: Message, code: str, bot: Bot):
    ch = await db.get_challenge_by_code(code.strip())
    if not ch or ch["status"] != "active":
        await message.reply("Bunday faol challenge topilmadi.")
        return
    if message.from_user.id != ch["owner_id"]:
        await message.reply("Guruhni faqat challenge yaratuvchisi ulay oladi.")
        return
    await db.set_challenge_group(ch["id"], message.chat.id)
    username = await bot_username(bot)
    await message.answer(
        f"✅ Bu guruh <b>«{esc(ch['title'])}»</b> challenge'iga ulandi!\n\n"
        "Har kuni soat 22:30 da kunlik natija shu yerga yoziladi. Belgilar bot bilan shaxsiy chatda qo'yiladi.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🤖 Botni ochish", url=f"https://t.me/{username}?start=chv_{ch['code']}")
        ]]),
        parse_mode="HTML"
    )


@group_router.message(CommandStart(deep_link=True))
async def group_start(message: Message, command: CommandObject, bot: Bot):
    args = command.args or ""
    if args.startswith("chg_"):
        await _link_group(message, args[4:], bot)


@group_router.message(Command("ulash"))
async def group_link_cmd(message: Message, command: CommandObject, bot: Bot):
    if not command.args:
        await message.reply("Foydalanish: /ulash KOD (kod challenge kartasidagi 💬 Guruh chati bo'limida).")
        return
    await _link_group(message, command.args, bot)
