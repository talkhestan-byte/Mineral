# -*- coding: utf-8 -*-
"""Excel export helpers for report tables."""

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def save_report_xlsx(path, headers, rows, persian_digits):
    """Write one report field per Excel cell and verify the saved workbook."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "گزارش"
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    header_fill = PatternFill("solid", fgColor="174A72")
    header_font = Font(name="Tahoma", bold=True, color="FFFFFF")
    cell_font = Font(name="Tahoma", size=10)
    thin = Side(style="thin", color="B7C5D1")
    for col, value in enumerate(headers, 1):
        cell = sheet.cell(row=1, column=col, value=str(value))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for row_index, values in enumerate(rows, 2):
        if len(values) != len(headers):
            raise ValueError("تعداد خانه‌های ردیف گزارش با تعداد ستون‌ها برابر نیست.")
        for col_index, value in enumerate(values, 1):
            cell_value = value if isinstance(value, (int, float)) and not isinstance(value, bool) else persian_digits(str(value))
            cell = sheet.cell(row=row_index, column=col_index, value=cell_value)
            cell.font = cell_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            if isinstance(cell_value, (int, float)):
                cell.number_format = '#,##0.###'

    for col_index, header in enumerate(headers, 1):
        values = [str(header)] + [str(row[col_index - 1]) for row in rows]
        width = min(max(max((len(value) for value in values), default=10) + 3, 12), 34)
        sheet.column_dimensions[get_column_letter(col_index)].width = width
    sheet.row_dimensions[1].height = 30
    if rows:
        sheet.auto_filter.ref = sheet.dimensions
    workbook.save(path)

    check = load_workbook(path, read_only=True, data_only=True)
    try:
        saved = check["گزارش"]
        if saved.max_column != len(headers) or saved.max_row != len(rows) + 1:
            raise RuntimeError("ساختار فایل اکسل با تعداد ستون‌ها و ردیف‌های گزارش مطابقت ندارد.")
        for row_index, values in enumerate(rows, 2):
            actual = next(saved.iter_rows(min_row=row_index, max_row=row_index, values_only=True))
            if len(actual) != len(headers):
                raise RuntimeError("ساختار سلول‌های فایل اکسل صحیح نیست.")
            for col_index, expected in enumerate(values):
                if isinstance(expected, (int, float)) and not isinstance(expected, bool):
                    if actual[col_index] != expected:
                        raise RuntimeError("مقدار عددی یکی از سلول‌های اکسل تغییر کرده است.")
    finally:
        check.close()
