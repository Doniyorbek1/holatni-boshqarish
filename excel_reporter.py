import os
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, Reference

def create_monthly_excel_report(user_id: int, month_name: str, habits_data: list) -> str:
    """Excel fayl yaratadi, jadval va diagramma bilan to'ldiradi hamda fayl yo'lini qaytaradi."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Oylik Hisobot"

    # Sarlavha
    ws.merge_cells("A1:G1")
    title_cell = ws["A1"]
    title_cell.value = f"📊 {month_name} OYI UCHUN HABIT & SKILL HISOBOTI"
    title_cell.font = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions.height = 35

    # Jadval ustunlari sarlavhasi
    headers = [
        "№", "Odat / Ko'nikma nomi", "Turi", 
        "Oylik reja (kun)", "Bajarildi (kun)", "Qoldirildi (kun)", "Samaradorlik (%)"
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

    for idx, h in enumerate(habits_data, 1):
        target = h["target_days"] or 30
        completed = h["completed_count"]
        failed = h["failed_count"]
        percent = round((completed / target) * 100, 1) if target > 0 else 0
        h_type = "⏰ Challenge" if h["habit_type"] == "challenge" else "⚡ Ko'nikma"

        total_completed += completed
        total_target += target

        row_data = [idx, h["title"], h_type, target, completed, failed, percent]
        ws.append(row_data)

        # Qator uslubi
        for col_idx in range(1, 8):
            c = ws.cell(row=current_row, column=col_idx)
            c.border = thin_border
            c.alignment = Alignment(horizontal="center" if col_idx != 2 else "left", vertical="center")
            if col_idx == 7: # Foiz ustuni
                c.font = Font(bold=True, color="006100" if percent >= 70 else "9C0006")

        current_row += 1

    # Jami qatori
    overall_percent = round((total_completed / total_target) * 100, 1) if total_target > 0 else 0
    total_row = ["", "UMUMIY NATIJA", "", total_target, total_completed, "", overall_percent]
    ws.append(total_row)

    ws.row_dimensions[current_row].height = 22
    for col_idx in range(1, 8):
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

    os.makedirs("reports", exist_ok=True)
    filename = f"reports/Hisobot_{user_id}_{month_name.replace(' ', '_')}.xlsx"
    wb.save(filename)
    return filename, overall_percent

# excel_reporter.py faylining oxiriga qo'shing:

def get_reward_details(percent: float) -> str:
    """Natija foiziga qarab taqdirlash matni va medal/kubokni aniqlaydi."""
    if percent >= 90:
        return (
            "🏆 **OLTIN KUBOK SOHIBI! (Grand Master)**\n\n"
            f"🔥 **Sizning natijangiz: {percent}%**\n"
            "Tasanno! O‘tgan oy davomida ko‘rsatgan temir intizomingiz va qat’iyatingiz tahsinga loyiq! "
            "Siz o‘z maqsadingiz sari ulkan qadam tashladingiz."
        )
    elif percent >= 75:
        return (
            "🥈 **KUMUSH MEDAL SOHIBI! (Intizomli Lider)**\n\n"
            f"✨ **Sizning natijangiz: {percent}%**\n"
            "Ajoyib barqarorlik! Ko‘nikmalaringiz sezilarli darajada o‘sdi. "
            "Ozgina harakat bilan kelgusi oyda Oltin Kubok sizniki bo‘ladi!"
        )
    elif percent >= 50:
        return (
            "🥉 **BRONZA MEDAL SOHIBI! (Faol Rivojlanuvchi)**\n\n"
            f"💪 **Sizning natijangiz: {percent}%**\n"
            "Yaxshi harakat! Foydali odatlarning poydevori mustahkamlandi. "
            "Yangi oyda natijani yanada oshirishga kuchingiz yetadi!"
        )
    else:
        return (
            "🌱 **QAT’IYAT NISHONI! (Yangi Boshlanish)**\n\n"
            f"📈 **Sizning natijangiz: {percent}%**\n"
            "Har qanday katta g‘alaba kichik urinishlardan boshlanadi. O‘zingizga ishoning, "
            "yangi oy — yangi imkoniyatlar eshigi demakdir!"
        )