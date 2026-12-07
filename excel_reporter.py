import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, Reference
import database as db

def _workbook_to_bytes(wb) -> bytes:
    """Faylni diskka yozmasdan xotirada yaratadi (reports/ papkasi to'lib ketmaydi, maxfiy ma'lumot diskda qolmaydi)."""
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

def create_monthly_excel_report(user_id: int, month_name: str, habits_data: list, days_in_month: int = 30,
                                period_start: str = None, period_end: str = None) -> tuple[bytes, float]:
    """Excel hisobot yaratadi, jadval va diagramma bilan to'ldiradi hamda fayl baytlarini qaytaradi."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Oylik Hisobot"

    # Sarlavha
    ws.merge_cells("A1:H1")
    title_cell = ws["A1"]
    title_cell.value = f"📊 {month_name} OYI UCHUN HABIT & SKILL HISOBOTI"
    title_cell.font = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 35

    # Jadval ustunlari sarlavhasi
    headers = [
        "№", "Odat / Ko'nikma nomi", "Turi", 
        "Oylik reja (marta)", "Bajarildi (kun)", "Qoldirildi (kun)", "Samaradorlik (%)", "Shundan mikro (kun)"
    ]
    ws.append([]) # Bo'sh qator
    ws.append(headers)
    ws.row_dimensions[3].height = 25

    # Uslublar
    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="000000")
    thin_border = Border(
        left=Side(style="thin", color="D3D3D3"),
        right=Side(style="thin", color="D3D3D3"),
        top=Side(style="thin", color="D3D3D3"),
        bottom=Side(style="thin", color="D3D3D3")
    )

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=3, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # Ma'lumotlarni to'ldirish
    current_row = 4
    total_completed = 0
    total_target = 0
    total_micro = 0

    for idx, h in enumerate(habits_data, 1):
        if period_start and period_end:
            target = db.get_expected_in_period(h, period_start, period_end)
        else:
            target = db.get_habit_expected_target(h, days_limit=days_in_month)
        completed = h["completed_count"]
        failed = h["failed_count"]
        percent = min(100.0, round((completed / target) * 100, 1)) if target > 0 else 0.0
        h_type = "⏰ Challenge" if h["habit_type"] == "challenge" else "⚡ Ko'nikma"

        total_completed += completed
        total_target += target

        micro = h["micro_count"] if "micro_count" in h.keys() else 0
        total_micro += micro
        row_data = [idx, h["title"], h_type, target, completed, failed, percent, micro]
        ws.append(row_data)

        # Qator uslubi
        for col_idx in range(1, 9):
            c = ws.cell(row=current_row, column=col_idx)
            c.border = thin_border
            c.alignment = Alignment(horizontal="center" if col_idx != 2 else "left", vertical="center")
            if col_idx == 7: # Foiz ustuni
                c.font = Font(bold=True, color="006100" if percent >= 70 else "9C0006")

        current_row += 1

    # Jami qatori
    overall_percent = min(100.0, round((total_completed / total_target) * 100, 1)) if total_target > 0 else 0.0
    total_row = ["", "UMUMIY NATIJA", "", total_target, total_completed, "", overall_percent, total_micro]
    ws.append(total_row)

    ws.row_dimensions[current_row].height = 22
    for col_idx in range(1, 9):
        c = ws.cell(row=current_row, column=col_idx)
        c.font = Font(bold=True)
        c.border = thin_border
        c.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    # Ustun kengliklarini avtomatik to'g'rilash
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 16
    ws.column_dimensions["G"].width = 18
    ws.column_dimensions["H"].width = 20

    # --- DIAGRAMMA QO'SHISH (BarChart) ---
    if len(habits_data) > 0:
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = "Odatlar bo'yicha bajarilish foizi (%)"
        chart.y_axis.title = "Samaradorlik (%)"
        chart.x_axis.title = "Odat va ko'nikmalar"
        chart.y_axis.scaling.min = 0
        chart.y_axis.scaling.max = 100
        chart.legend = None

        data_ref = Reference(ws, min_col=7, min_row=3, max_row=current_row - 1)
        cats_ref = Reference(ws, min_col=2, min_row=4, max_row=current_row - 1)

        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.width = 17
        chart.height = 10

        ws.add_chart(chart, f"B{current_row + 3}")

    return _workbook_to_bytes(wb), overall_percent

# excel_reporter.py faylining oxiriga qo'shing:

def get_reward_details(percent: float) -> str:
    """Natija foiziga qarab taqdirlash matni va medal/kubokni aniqlaydi (HTML formatda)."""
    if percent >= 90:
        return (
            "🏆 <b>OLTIN KUBOK SOHIBI! (Grand Master)</b>\n\n"
            f"🔥 <b>Sizning natijangiz: {percent}%</b>\n"
            "Tasanno! O‘tgan oy davomida ko‘rsatgan temir intizomingiz va qat’iyatingiz tahsinga loyiq! "
            "Siz o‘z maqsadingiz sari ulkan qadam tashladingiz."
        )
    elif percent >= 75:
        return (
            "🥈 <b>KUMUSH MEDAL SOHIBI! (Intizomli Lider)</b>\n\n"
            f"✨ <b>Sizning natijangiz: {percent}%</b>\n"
            "Ajoyib barqarorlik! Ko‘nikmalaringiz sezilarli darajada o‘sdi. "
            "Ozgina harakat bilan kelgusi oyda Oltin Kubok sizniki bo‘ladi!"
        )
    elif percent >= 50:
        return (
            "🥉 <b>BRONZA MEDAL SOHIBI! (Faol Rivojlanuvchi)</b>\n\n"
            f"💪 <b>Sizning natijangiz: {percent}%</b>\n"
            "Yaxshi harakat! Foydali odatlarning poydevori mustahkamlandi. "
            "Yangi oyda natijani yanada oshirishga kuchingiz yetadi!"
        )
    else:
        return (
            "🌱 <b>QAT’IYAT NISHONI! (Yangi Boshlanish)</b>\n\n"
            f"📈 <b>Sizning natijangiz: {percent}%</b>\n"
            "Har qanday katta g‘alaba kichik urinishlardan boshlanadi. O‘zingizga ishoning, "
            "yangi hafta/oy — yangi imkoniyatlar eshigi demakdir!"
        )

def create_weekly_excel_report(user_id: int, week_name: str, weekly_data: dict,
                               period_start: str = None, period_end: str = None) -> tuple[bytes, float]:
    """Haftalik odatlar va kayfiyat korrelyatsiyasi bo'yicha Excel hisobot yaratadi."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Haftalik Hisobot"

    # Sarlavha
    ws.merge_cells("A1:H1")
    title_cell = ws["A1"]
    title_cell.value = f"📊 {week_name} - HAFTALIK ODATLAR VA KAYFIYAT TAHLILI"
    title_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 32

    # Uslublar
    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="000000")
    thin_border = Border(
        left=Side(style="thin", color="D3D3D3"),
        right=Side(style="thin", color="D3D3D3"),
        top=Side(style="thin", color="D3D3D3"),
        bottom=Side(style="thin", color="D3D3D3")
    )

    # 1-Jadval: Odatlar
    headers = ["№", "Odat / Ko'nikma nomi", "Turi", "Haftalik reja", "Bajarildi (kun)", "Qoldirildi (kun)", "Bajarilish (%)", "Shundan mikro (kun)"]
    ws.cell(row=3, column=1, value="1. HAFTALIK ODATLAR SAMARADORLIGI").font = Font(bold=True, size=12)
    ws.append([]) # Bo'sh qator
    ws.append(headers)
    ws.row_dimensions[5].height = 24

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=5, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    habits = weekly_data.get("habits", [])
    current_row = 6
    total_completed = 0
    total_target = 0
    total_micro = 0

    for idx, h in enumerate(habits, 1):
        if period_start and period_end:
            target = db.get_expected_in_period(h, period_start, period_end)
        else:
            target = db.get_habit_expected_target(h, days_limit=7)
        completed = h["completed_count"]
        failed = h["failed_count"]
        percent = min(100.0, round((completed / target) * 100, 1)) if target > 0 else 0.0
        h_type = "⏰ Challenge" if h["habit_type"] == "challenge" else "⚡ Ko'nikma"

        total_completed += completed
        total_target += target

        micro = h["micro_count"] if "micro_count" in h.keys() else 0
        total_micro += micro
        row_data = [idx, h["title"], h_type, target, completed, failed, percent, micro]
        ws.append(row_data)

        for col_idx in range(1, 9):
            c = ws.cell(row=current_row, column=col_idx)
            c.border = thin_border
            c.alignment = Alignment(horizontal="center" if col_idx != 2 else "left", vertical="center")
            if col_idx == 7:
                c.font = Font(bold=True, color="006100" if percent >= 70 else "9C0006")
        current_row += 1

    overall_percent = min(100.0, round((total_completed / total_target) * 100, 1)) if total_target > 0 else 0.0
    total_row = ["", "UMUMIY NATIJA", "", total_target, total_completed, "", overall_percent, total_micro]
    ws.append(total_row)
    ws.row_dimensions[current_row].height = 22
    for col_idx in range(1, 9):
        c = ws.cell(row=current_row, column=col_idx)
        c.font = Font(bold=True)
        c.border = thin_border
        c.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    # 2-Jadval: Kayfiyatlar taqsimoti
    current_row += 3
    ws.cell(row=current_row, column=1, value="2. HAFTALIK KAYFIYAT TAQSIMOTI").font = Font(bold=True, size=12)
    current_row += 1

    # Kayfiyat jadvali B-C ustunlarda (A ustuni tor, nomlar sig'masdi)
    mood_headers = ["Kayfiyat toifasi", "Belgilangan kunlar soni"]
    for col_idx, m_head in enumerate(mood_headers, 2):
        c = ws.cell(row=current_row, column=col_idx, value=m_head)
        c.fill = header_fill
        c.font = header_font
        c.border = thin_border
        c.alignment = Alignment(horizontal="center", vertical="center")
    current_row += 1

    mood_names = {
        "mood_high": "⚡ Yuqori energiya (Super)",
        "mood_focus": "🎯 Fokuslangan & Xotirjam",
        "mood_neutral": "😐 Oddiy / Rutina",
        "mood_fatigued": "😴 Charchagan / Kam quvvat",
        "mood_low": "😔 Tushkun / Stress"
    }
    moods_data = weekly_data.get("moods", {})
    for m_key, m_label in mood_names.items():
        count = moods_data.get(m_key, 0)
        ws.cell(row=current_row, column=2, value=m_label).border = thin_border
        c_count = ws.cell(row=current_row, column=3, value=count)
        c_count.border = thin_border
        c_count.alignment = Alignment(horizontal="center")
        current_row += 1

    # 3-Jadval: Kunlik ko'rinish (kayfiyat va natija yonma-yon)
    daily = weekly_data.get("daily") or []
    if daily:
        uz_weekdays = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
        short_moods = {
            "mood_high": "⚡ Yuqori", "mood_focus": "🎯 Fokus", "mood_neutral": "😐 Oddiy",
            "mood_fatigued": "😴 Charchagan", "mood_low": "😔 Tushkun"
        }
        current_row += 2
        ws.cell(row=current_row, column=1, value="3. KUNLIK KO'RINISH: KAYFIYAT VA NATIJA").font = Font(bold=True, size=12)
        current_row += 1
        d_headers = ["Sana", "Hafta kuni", "Kayfiyat", "Reja", "Bajarildi", "Shundan mikro", "Natija (%)"]
        for col_idx, head in enumerate(d_headers, 1):
            c = ws.cell(row=current_row, column=col_idx, value=head)
            c.fill = header_fill
            c.font = header_font
            c.border = thin_border
            c.alignment = Alignment(horizontal="center", vertical="center")
        current_row += 1
        for x in daily:
            pct = round(x["done"] * 100 / x["due"], 1) if x["due"] else "—"
            values = [
                x["date"].isoformat(), uz_weekdays[x["date"].weekday()],
                short_moods.get(x["mood"], "—"), x["due"], x["done"], x["micro"], pct
            ]
            for col_idx, val in enumerate(values, 1):
                c = ws.cell(row=current_row, column=col_idx, value=val)
                c.border = thin_border
                c.alignment = Alignment(horizontal="center", vertical="center")
                if col_idx == 7 and isinstance(pct, float):
                    c.font = Font(bold=True, color="006100" if pct >= 70 else "9C0006")
            current_row += 1

    # Ustun kengliklari
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 16
    ws.column_dimensions["G"].width = 18
    ws.column_dimensions["H"].width = 20

    return _workbook_to_bytes(wb), overall_percent