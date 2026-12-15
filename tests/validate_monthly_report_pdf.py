# -*- coding: utf-8 -*-
"""Verify Qt can render a representative monthly report to a non-empty PDF."""
import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPageLayout, QPageSize, QTextDocument
from PyQt6.QtWidgets import QApplication
from PyQt6.QtPrintSupport import QPrinter


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["monthly-report-pdf-validation"])
    print("PDF_TEST application ready", flush=True)

    headers = ["تاریخ", "شماره حواله", "مشتری", "مبلغ (ریال)"]
    rows = [["۱۴۰۵/۰۹/۱۸", "۱۲۳", "مشتری آزمایشی", "۱٬۲۵۰٬۰۰۰"]]
    cells = "".join("<th>{}</th>".format(value) for value in headers)
    body = "".join("<td>{}</td>".format(value) for value in rows[0])
    html = (
        '<html><head><meta charset="utf-8"><style>'
        '@page{{size:A4 landscape;margin:8mm}}body{{font-family:Tahoma;direction:rtl}}'
        'table{{width:100%;border-collapse:collapse}}th,td{{border:1px solid #667788;padding:4px;text-align:center}}'
        '</style></head><body dir="rtl"><h3>گزارش فروش ماهانه</h3>'
        '<table><thead><tr>{}</tr></thead><tbody><tr>{}</tr></tbody></table></body></html>'
    ).format(cells, body)

    document = QTextDocument()
    document.setDefaultFont(QFont("Tahoma", 8))
    document.setHtml(html)
    plain = document.toPlainText()
    for value in ("گزارش فروش ماهانه", "شماره حواله", "مشتری آزمایشی", "۱٬۲۵۰٬۰۰۰"):
        assert value in plain, "{} missing from report document: {}".format(value, plain)
    print("PDF_TEST report document rendered", flush=True)

    fd, path = tempfile.mkstemp(prefix="mineral-monthly-report-", suffix=".pdf")
    os.close(fd)
    try:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        printer.setOutputFileName(path)
        document.setPageSize(printer.pageRect(QPrinter.Unit.Point).size())
        document.print_(printer)
        print("PDF_TEST output exists={} size={}".format(os.path.isfile(path), os.path.getsize(path) if os.path.exists(path) else -1), flush=True)
        assert os.path.isfile(path) and os.path.getsize(path) > 500, "Qt did not create a non-empty PDF"
        with open(path, "rb") as handle:
            assert handle.read(5) == b"%PDF-", "Invalid PDF header"
    finally:
        if os.path.exists(path):
            os.remove(path)

    print("MONTHLY_REPORT_PDF_OK: representative monthly report produced a valid PDF")


if __name__ == "__main__":
    main()
