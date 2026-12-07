"""
Kayfiyat va natija o'rtasidagi bog'liqlik tahlili.

Har bir kun uchun: o'sha kungi kayfiyat (kunning oxirgi belgisi), rejadagi odatlar soni va
bajarilganlar soni hisoblanadi. Shundan keyin kayfiyat bo'yicha natija, eng ko'p tushib qolgan
va eng barqaror odat, hafta kunlari bo'yicha farq va qisqa xulosa chiqariladi.
"""
import html
from datetime import datetime, timedelta

import database as db

MOOD_ORDER = ["mood_high", "mood_focus", "mood_neutral", "mood_fatigued", "mood_low"]
MOOD_TITLES = {
    "mood_high": "⚡ Yuqori energiya",
    "mood_focus": "🎯 Fokuslangan",
    "mood_neutral": "😐 Oddiy",
    "mood_fatigued": "😴 Charchagan",
    "mood_low": "😔 Tushkun",
}
UZ_WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]

# "Nima xalaqit berdi?" tayyor sabablari (kod -> yorliq) va har biriga amaliy maslahat
REASONS = {
    "tired": "😴 Charchoq",
    "time": "⏰ Vaqt yetmadi",
    "sick": "🤒 Kasallik",
    "forgot": "🧠 Unutdim",
    "mood": "😔 Kayfiyat yo‘q",
}
REASON_ADVICE = {
    "😴 Charchoq": "Charchoq asosiy to‘siq — og‘ir odatlarni energiya yuqori paytga (ertalab) o‘tkazing yoki 🟡 mikro versiyani bajaring.",
    "⏰ Vaqt yetmadi": "Vaqt yetmayapti — odatni kichikroq qiling yoki uni aniq vaqtga bog‘lang (challenge).",
    "🤒 Kasallik": "Kasal kunlarda ❄️ muzlatishdan foydalaning — zanjir saqlanadi.",
    "🧠 Unutdim": "Ko‘p unutilmoqda — odatga eslatma vaqti qo‘ying yoki uni boshqa odatdan keyin bajaring.",
    "😔 Kayfiyat yo‘q": "Kayfiyat yo‘q kunlarda 2 daqiqalik eng kichik qadam bilan boshlang — ko‘pincha davomi o‘zi keladi.",
}


def fmt_minutes(minutes: int) -> str:
    minutes = int(minutes or 0)
    if minutes < 60:
        return f"{minutes} daq"
    return f"{minutes // 60} soat {minutes % 60:02d} daq"


def _pct(part, whole) -> int:
    return round(part * 100 / whole) if whole else 0


async def get_daily_overview(user_id: int, start_date, end_date):
    """Davrdagi har bir kun uchun kayfiyat, reja va natija. Kelajakdagi kunlar kiritilmaydi."""
    start = db._to_date(start_date)
    end = db._to_date(end_date)
    habits, logs, moods = await db.get_user_period_data(user_id, start.isoformat(), end.isoformat())
    today = datetime.now(db.TZ_GMT5).date()

    windows = {}
    for h in habits:
        h_start = db.get_habit_start_date(h)
        windows[h["id"]] = (h_start, h_start + timedelta(days=(h["target_days"] or 30) - 1))

    days = []
    d = start
    while d <= min(end, today):
        ds = d.isoformat()
        # "Haftada N marta" odati muayyan kunga bog'lanmagan: faqat belgi qo'yilgan kunlari hisobga olinadi
        due = [h for h in habits
               if windows[h["id"]][0] <= d <= windows[h["id"]][1]
               and (((h["id"], ds) in logs) if db.weekly_n(h) else db.is_habit_scheduled_for_date(h, d))]
        per_habit = {h["id"]: logs.get((h["id"], ds)) for h in due}
        statuses = list(per_habit.values())
        days.append({
            "date": d,
            "mood": moods.get(ds),
            "due": len(due),
            "done": sum(1 for s in statuses if s in (1, 2)),
            "micro": sum(1 for s in statuses if s == 2),
            "per_habit": per_habit,
        })
        d += timedelta(days=1)
    return habits, days


async def build_insights(user_id: int, start_date, end_date, show_overall: bool = True):
    """
    (HTML matn, kunlik ro'yxat) qaytaradi. Tahlil uchun ma'lumot bo'lmasa matn o'rniga None.
    """
    habits, days = await get_daily_overview(user_id, start_date, end_date)
    total_due = sum(x["due"] for x in days)
    if not habits or not total_due:
        return None, days
    total_done = sum(x["done"] for x in days)

    # Kayfiyat bo'yicha: [kunlar, reja, bajarildi]
    by_mood = {}
    for x in days:
        if x["mood"] and x["due"]:
            m = by_mood.setdefault(x["mood"], [0, 0, 0])
            m[0] += 1
            m[1] += x["due"]
            m[2] += x["done"]
    no_mood_days = sum(1 for x in days if not x["mood"])

    # Odatlar bo'yicha: [reja, bajarildi]
    per = {h["id"]: [0, 0] for h in habits}
    for x in days:
        for hid, st in x["per_habit"].items():
            per[hid][0] += 1
            if st in (1, 2):
                per[hid][1] += 1
    titles = {h["id"]: h["title"] for h in habits}

    lines = []
    if show_overall:
        lines.append(f"📈 Umumiy natija: <b>{_pct(total_done, total_due)}%</b> ({total_done}/{total_due})")

    if by_mood:
        lines.append("🧠 <b>Kayfiyat va natija:</b>")
        for key in MOOD_ORDER:
            if key in by_mood:
                n_days, due, done = by_mood[key]
                lines.append(f"   {MOOD_TITLES[key]} kunlari ({n_days} kun): <b>{_pct(done, due)}%</b>")

    missed = sorted(((v[0] - v[1], hid) for hid, v in per.items() if v[0]), reverse=True)
    if missed and missed[0][0] >= 2:
        n, hid = missed[0]
        lines.append(f"⚠️ Eng ko‘p tushib qolgan: <b>{html.escape(titles[hid])}</b> ({n} marta)")
    stable = [hid for hid, v in per.items() if v[0] >= 3 and v[1] == v[0]]
    if stable:
        names = ", ".join(html.escape(titles[h]) for h in stable[:2])
        lines.append(f"🏅 To‘liq barqaror (100%): <b>{names}</b>")

    focus = await db.get_focus_minutes(user_id, db._to_date(start_date).isoformat(), db._to_date(end_date).isoformat())
    focus_total = sum(focus.values())
    if focus_total:
        linked = [(m, hid) for hid, m in focus.items() if hid and hid in titles and m]
        top = ""
        if linked:
            m, hid = max(linked)
            top = f" (eng ko‘p: {html.escape(titles[hid])} — {fmt_minutes(m)})"
        lines.append(f"⏱ Fokus vaqti: <b>{fmt_minutes(focus_total)}</b>{top}")

    notes = await db.get_notes(user_id, db._to_date(start_date).isoformat(), db._to_date(end_date).isoformat())
    top_reason = None
    if notes:
        counts = {}
        for _, note in notes:
            counts[note] = counts.get(note, 0) + 1
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        top_reason = ranked[0][0]
        parts = ", ".join(f"{html.escape(n)} ({c})" for n, c in ranked[:3])
        lines.append(f"🚧 Asosiy to‘siqlar: {parts}")

    micro_total = sum(x["micro"] for x in days)
    if micro_total:
        lines.append(f"🟡 Mikro versiya {micro_total} marta zanjirni saqlab qoldi.")

    # Hafta kunlari bo'yicha (faqat 2 haftadan uzun davrda ma'noli)
    if len(days) >= 14:
        wd = {}
        for x in days:
            if x["due"]:
                w = wd.setdefault(x["date"].weekday(), [0, 0])
                w[0] += x["due"]
                w[1] += x["done"]
        rated_wd = [(_pct(v[1], v[0]), k) for k, v in wd.items()]
        if len(rated_wd) >= 3:
            hi, lo = max(rated_wd), min(rated_wd)
            if hi[0] - lo[0] >= 20:
                lines.append(f"📅 Eng samarali kun: <b>{UZ_WEEKDAYS[hi[1]]}</b> ({hi[0]}%), "
                             f"eng sust kun: <b>{UZ_WEEKDAYS[lo[1]]}</b> ({lo[0]}%)")

    # Xulosa
    advice = []
    rated = [(_pct(v[2], v[1]), k) for k, v in by_mood.items()]
    if len(rated) >= 2:
        hi, lo = max(rated), min(rated)
        if hi[0] - lo[0] >= 20:
            advice.append(f"{MOOD_TITLES[hi[1]]} kunlarida natijangiz {hi[0]}%, "
                          f"{MOOD_TITLES[lo[1]]} kunlarida esa {lo[0]}%.")
            if lo[1] in ("mood_fatigued", "mood_low"):
                advice.append("Kam quvvatli kunlarda odatni butunlay tashlamang — 🟡 mikro versiyasini bajaring.")
            else:
                advice.append("Natija past bo‘lgan kunlarda rejani kichikroq qilib ko‘ring.")
    if top_reason in REASON_ADVICE:
        advice.append(REASON_ADVICE[top_reason])
    if days and no_mood_days * 2 >= len(days):
        advice.append(f"Kayfiyat {no_mood_days}/{len(days)} kunda belgilanmagan — "
                      "ertalabki so‘rovga javob bersangiz, tahlil aniqroq bo‘ladi.")
    if advice:
        lines.append("💡 <b>Xulosa:</b> " + " ".join(advice))

    return "\n".join(lines), days
