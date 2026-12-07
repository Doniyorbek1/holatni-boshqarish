"""
Kalendar-heatmap rasmi (GitHub uslubida): so'nggi 13 hafta, har bir katak — bir kun.
Umumiy rejim: kunlik bajarilish foizi. Odat rejimi: shu odatning har kungi holati.
Rasm Pillow bilan xotirada chiziladi va PNG baytlari qaytariladi.
"""
import asyncio
import io
from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFont

import database as db
from insights import get_daily_overview

WEEKS = 13
CELL, GAP = 44, 6
LEFT, TOP, RIGHT, BOTTOM = 70, 120, 30, 110

BG = "#ffffff"
TEXT = "#24292f"
MUTED = "#6e7781"
C_NONE = "#ebedf0"      # reja yo'q
C_MISS = "#f4b4b4"      # bajarilmagan / 0%
C_LOW = "#c6e48b"       # 1-49%
C_MID = "#7bc96f"       # 50-99%
C_FULL = "#239a3b"      # 100% / bajarildi
C_MICRO = "#f2c94c"     # mikro
C_FREEZE = "#9ecbff"    # muzlatilgan
C_FUTURE = "#ffffff"

WEEKDAYS = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]
MONTHS = ["", "Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"]


def _font(size: int, bold: bool = False):
    # Kirill va lotin harflarini qo'llaydigan shriftlar (Linux server, Windows, macOS), bo'lmasa standart
    names = (["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"] if bold else
             ["DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"])
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _overall_color(due: int, done: int) -> str:
    if not due:
        return C_NONE
    pct = done * 100 / due
    if pct >= 100:
        return C_FULL
    if pct >= 50:
        return C_MID
    if pct > 0:
        return C_LOW
    return C_MISS


def _habit_color(status) -> str:
    return {1: C_FULL, 2: C_MICRO}.get(status, C_MISS)


def _draw(title: str, subtitle: str, cells: dict, start, today, legend, footer: str) -> bytes:
    width = LEFT + WEEKS * (CELL + GAP) - GAP + RIGHT
    height = TOP + 7 * (CELL + GAP) - GAP + BOTTOM
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    f_title, f_sub, f_small = _font(26, bold=True), _font(17), _font(15)

    d.text((LEFT - 40, 18), title, fill=TEXT, font=f_title)
    d.text((LEFT - 40, 56), subtitle, fill=MUTED, font=f_sub)

    for i, name in enumerate(WEEKDAYS):
        y = TOP + i * (CELL + GAP) + CELL // 2
        d.text((LEFT - 14, y), name, fill=MUTED, font=f_small, anchor="rm")

    last_month = None
    for w in range(WEEKS):
        week_start = start + timedelta(days=7 * w)
        x = LEFT + w * (CELL + GAP)
        if week_start.month != last_month:
            d.text((x, TOP - 26), MONTHS[week_start.month], fill=MUTED, font=f_small)
            last_month = week_start.month
        for i in range(7):
            day = week_start + timedelta(days=i)
            y = TOP + i * (CELL + GAP)
            box = [x, y, x + CELL, y + CELL]
            if day > today:
                d.rounded_rectangle(box, radius=7, fill=C_FUTURE, outline="#e1e4e8")
                continue
            d.rounded_rectangle(box, radius=7, fill=cells.get(day, C_NONE))
            if day == today:
                d.rounded_rectangle(box, radius=7, outline=TEXT, width=3)

    # Legend
    ly = height - BOTTOM + 26
    lx = LEFT
    for color, label in legend:
        d.rounded_rectangle([lx, ly, lx + 20, ly + 20], radius=4, fill=color)
        lx += 28
        d.text((lx, ly + 10), label, fill=MUTED, font=f_small, anchor="lm")
        lx += int(d.textlength(label, font=f_small)) + 22
    d.text((LEFT, ly + 44), footer, fill=TEXT, font=f_sub)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


async def build_heatmap(user_id: int, habit=None):
    """
    (png_bytes, caption) qaytaradi. habit berilsa — shu odat bo'yicha, aks holda umumiy natija.
    """
    today = datetime.now(db.TZ_GMT5).date()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=WEEKS - 1)  # dushanbadan boshlanadi
    _, days = await get_daily_overview(user_id, start, today)
    freezes = await db.get_freeze_dates(user_id)

    cells = {}
    if habit is None:
        due_sum = done_sum = 0
        for x in days:
            if x["date"] in freezes and x["done"] < x["due"]:
                cells[x["date"]] = C_FREEZE
            elif x["date"] == today and x["done"] == 0:
                cells[x["date"]] = C_NONE  # bugun hali tugamagan — qizil ko'rsatmaymiz
            else:
                cells[x["date"]] = _overall_color(x["due"], x["done"])
            due_sum += x["due"]
            done_sum += x["done"]
        pct = round(done_sum * 100 / due_sum) if due_sum else 0
        title = "Odatlar kalendari"
        legend = [(C_NONE, "Reja yo'q"), (C_MISS, "0%"), (C_LOW, "1–49%"), (C_MID, "50–99%"),
                  (C_FULL, "100%"), (C_FREEZE, "Muzlatilgan")]
        footer = f"Natija: {pct}%  ({done_sum}/{due_sum} bajarildi)"
    else:
        hid = habit["id"]
        due_sum = done_sum = micro_sum = 0
        for x in days:
            if hid not in x["per_habit"]:
                continue
            status = x["per_habit"][hid]
            due_sum += 1
            if status in (1, 2):
                done_sum += 1
                micro_sum += status == 2
            if x["date"] in freezes and status not in (1, 2):
                cells[x["date"]] = C_FREEZE
            elif x["date"] == today and status is None:
                cells[x["date"]] = C_NONE  # bugun hali belgilanmagan
            else:
                cells[x["date"]] = _habit_color(status)
        pct = round(done_sum * 100 / due_sum) if due_sum else 0
        streak = await db.get_habit_streak(hid)
        title = str(habit["title"])[:40]
        legend = [(C_NONE, "Reja yo'q"), (C_MISS, "Bajarilmadi"), (C_MICRO, "Mikro"),
                  (C_FULL, "Bajarildi"), (C_FREEZE, "Muzlatilgan")]
        micro_note = f", shundan mikro {micro_sum}" if micro_sum else ""
        footer = f"Natija: {pct}%  ({done_sum}/{due_sum}{micro_note})   Joriy streak: {streak}"

    subtitle = f"So'nggi {WEEKS} hafta: {start.strftime('%d.%m.%Y')} — {today.strftime('%d.%m.%Y')}"
    # Chizish CPU ishi — alohida oqimda, bot boshqa foydalanuvchilarga javob berishda davom etadi
    png = await asyncio.to_thread(_draw, title, subtitle, cells, start, today, legend, footer)
    return png, pct
