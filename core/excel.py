"""シフト表と職員ごとの集計を、色付きのExcelファイルにする。"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import HOURS, STAFFED, WEEKDAYS

LINE = Side(style="thin", color="C5CFD1")
BORDER = Border(left=LINE, right=LINE, top=LINE, bottom=LINE)
CENTER = Alignment(horizontal="center", vertical="center")


def fill(color):
    return PatternFill("solid", fgColor=color.lstrip("#"))


def make_excel(problem, table, summary, spots, colors, alert):
    """spots: 守れていない所の一覧、colors: {シフト: 背景色}、alert: 守れていない所の背景色"""
    book = Workbook()
    sheet = book.active
    first, last = problem.days[0], len(problem.days) + 1
    sheet.title = f"{first.year}年{first.month}月"
    sheet["A1"] = f"{first.year}年{first.month}月 シフト表（架空のデータ）"
    sheet["A1"].font = Font(size=14, bold=True)
    bad = {(s.staff_id, s.day) for s in spots}

    for column, d in enumerate(problem.days, start=2):
        sheet.cell(3, column, d.day)
        sheet.cell(4, column, WEEKDAYS[d.weekday()])
        for row in (3, 4):
            color = {5: "1F5FA8", 6: "B3261E"}.get(d.weekday(), "1F2A2E")
            sheet.cell(row, column).font = Font(bold=True, color=color)
    sheet.cell(3, 1, "日")
    sheet.cell(4, 1, "曜日")
    for row, s in enumerate(problem.staff, start=5):
        sheet.cell(row, 1, s.name)
        for column, d in enumerate(problem.days, start=2):
            shift = table[s.id, d]
            cell = sheet.cell(row, column, shift)
            cell.fill = fill(alert if (s.id, d) in bad else colors[shift])
    base = 5 + len(problem.staff)
    for row, k in enumerate(STAFFED, start=base):
        sheet.cell(row, 1, f"{k}の人数")
        for column in range(2, last + 1):
            letter = get_column_letter(column)
            cell = sheet.cell(row, column, f'=COUNTIF({letter}5:{letter}{base - 1},"{k}")')
            if sum(table[s.id, problem.days[column - 2]] == k for s in problem.staff) < problem.rules.required[k]:
                cell.fill = fill(alert)
    for cells in sheet.iter_rows(min_row=3, max_row=base + len(STAFFED) - 1, max_col=last):
        for cell in cells:
            cell.border = BORDER
            if cell.column > 1:
                cell.alignment = CENTER
    for row, (k, text) in enumerate(HOURS.items(), start=base + len(STAFFED) + 1):
        sheet.cell(row, 1, f"{k}：{text}")
    sheet.column_dimensions["A"].width = 16
    for column in range(2, last + 1):
        sheet.column_dimensions[get_column_letter(column)].width = 4.2
    sheet.freeze_panes = "B5"
    sheet.page_setup.orientation, sheet.page_setup.paperSize = "landscape", sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 1
    sheet.sheet_properties.pageSetUpPr.fitToPage = True

    totals = book.create_sheet("職員ごとの集計")
    rows = [{k: v for k, v in r.items() if k != "職員ID"} for r in summary["rows"]]
    totals.append(list(rows[0]))
    for r in rows:
        totals.append(list(r.values()))
    for cell in totals[1]:
        cell.font, cell.fill = Font(bold=True), fill("#E3ECEC")
    totals.column_dimensions["A"].width = 16
    totals.column_dimensions["J"].width = 12
    totals.freeze_panes = "B2"

    notes = book.create_sheet("守れていない条件")
    notes.append(["条件", "内容"])
    for spot in spots:
        notes.append([spot.rule, spot.message])
    if not spots:
        notes.append(["なし", "すべての条件を守っています"])
    for cell in notes[1]:
        cell.font, cell.fill = Font(bold=True), fill("#E3ECEC")
    notes.column_dimensions["A"].width, notes.column_dimensions["B"].width = 22, 60

    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
