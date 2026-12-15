# -*- coding: utf-8 -*-
"""Exercise the actual report document builder and Qt PDF output path."""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtWidgets import QApplication
from PyQt6.QtPrintSupport import QPrinter


def main():
    import main as scale_module
    print("PDF_TEST scale module imported", flush=True)
    import server_ui as server_module
    print("PDF_TEST server module imported", flush=True)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["report-pdf-validation"])
    print("PDF_TEST QApplication ready", flush=True)

    headers = ["تاریخ", "شماره حواله", "مشتری", "مبلغ (ریال)"]
    rows = [["۱۴۰۵/۰۹/۱۸", "۱۲۳", "مشتری آزمایشی", "۱٬۲۵۰٬۰۰۰"]]
    fake = SimpleNamespace(
        current_report_headers=headers,
        current_report_rows=rows,
        report_window_title=SimpleNamespace(text=lambda: "گزارش فروش ماهانه"),
    )

    for module in (scale_module, server_module):
        print("PDF_TEST building {}".format(module.__name__), flush=True)
        document = module.MineralScaleWindow._build_current_report_document(fake)
        plain = document.toPlainText()
        print("PDF_TEST document built; chars={}".format(len(plain)), flush=True)
        for value in ("گزارش فروش ماهانه", "شماره حواله", "مشتری آزمایشی", "۱٬۲۵۰٬۰۰۰"):
            assert value in plain, "{} missing from report document".format(value)

        fd, path = tempfile.mkstemp(prefix="mineral-monthly-report-", suffix=".pdf")
        os.close(fd)
        try:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageOrientation(QPageLayout.Orientation.Landscape)
            printer.setOutputFileName(path)
            document.setPageSize(printer.pageRect(QPrinter.Unit.Point).size())
            print("PDF_TEST printing {}".format(module.__name__), flush=True)
            document.print_(printer)
            print("PDF_TEST printed; exists={} size={}".format(os.path.isfile(path), os.path.getsize(path) if os.path.exists(path) else -1), flush=True)
            assert os.path.isfile(path) and os.path.getsize(path) > 500, (
                "{} did not create a non-empty PDF".format(module.__name__)
            )
            with open(path, "rb") as handle:
                assert handle.read(5) == b"%PDF-", "Invalid PDF header"
        finally:
            if os.path.exists(path):
                os.remove(path)

    print("MONTHLY_REPORT_PDF_OK: both scale and server builders rendered and exported a valid PDF")


if __name__ == "__main__":
    main()
