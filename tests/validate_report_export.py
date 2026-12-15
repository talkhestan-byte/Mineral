# -*- coding: utf-8 -*-
"""Regression test: report export must preserve separate Excel columns."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.report_export import save_report_xlsx
from modules.jalali import to_persian_digits


def main():
    headers = ["تاریخ", "شماره حواله", "مشتری", "وزن خالص", "مبلغ"]
    rows = [
        ["۱۴۰۵/۰۹/۲۴", "A-102", "مشتری آزمایشی", 12500, 987654321],
        ["۱۴۰۵/۰۹/۲۵", "A-103", "شرکت نمونه", 8750, 123456789],
    ]
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "report.xlsx")
        save_report_xlsx(path, headers, rows, to_persian_digits)
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = workbook["گزارش"]
            assert sheet.max_column == 5, sheet.max_column
            assert sheet.max_row == 3, sheet.max_row
            values = list(sheet.iter_rows(values_only=True))
            assert list(values[0]) == headers, values[0]
            assert values[1][1] == "A-102", values[1]
            assert values[1][3] == 12500 and values[1][4] == 987654321, values[1]
            assert values[2][1] == "A-103", values[2]
            assert values[2][3] == 8750 and values[2][4] == 123456789, values[2]
            print("Excel report export passed: every field occupies its own cell.")
        finally:
            workbook.close()


if __name__ == "__main__":
    main()
