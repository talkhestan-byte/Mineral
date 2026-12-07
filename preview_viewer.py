# -*- coding: utf-8 -*-
"""پیش‌نمایش سبک قالب واقعی چاپ بارنامه MineralScale با اطلاعات آزمایشی."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QListWidget, QLabel, QMessageBox, QSplitter
)

from client.database import init_db, get_connection
from modules.settings import init_settings
from main import MineralScaleWindow


def sample_case():
    """اطلاعات کاملاً فرضی؛ فقط برای آزمودن قالب و ابعاد چاپ."""
    return {
        "case_number": "۱۴۰۵-۰۰۱۲۵",
        "case_date": "2026-12-07T08:35:20",
        "customer": {"name": "مشتری آزمایشی", "destination": "همدان - مقصد آزمایشی"},
        "driver": {"name": "راننده آزمایشی", "phone": "09120000000"},
        "vehicle": {"plate": "۱۸ ۳۴ پ ۵۴۳"},
        "product": {
            "name": "شن کوهی بادامی",
            "technical_details": "مشخصات فنی نمونه برای بررسی جایگاه توضیحات\\nدانه‌بندی آزمایشی"
        },
        "weighing": {
            "gross_weight_kg": 48500,
            "tare_weight_kg": 15200,
            "net_weight_kg": 33300
        },
        "sale": {
            "sale_type": "cash",
            "unit_price": 1200000,
            "amount_without_vat": 39960000,
            "vat_amount": 3996000,
            "weighing_fee": 100000,
            "freight_amount": 0,
            "total_amount": 44056000,
            "description": "مقصد: همدان - مقصد آزمایشی"
        }
    }


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MineralScale | پیش‌نمایش قالب واقعی چاپ")
        self.resize(1050, 700)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QWidget()
        layout = QVBoxLayout(root)
        self.setCentralWidget(root)
        layout.addWidget(QLabel(
            "برای بررسی چاپ، «نمونه آزمایشی» را انتخاب کنید. این نمونه با همان قالب سه‌نسخه‌ای و تابع چاپ برنامه اصلی ساخته می‌شود؛ "
            "اطلاعات آن فرضی است و هیچ بارنامه‌ای در پایگاه داده ثبت نمی‌شود."
        ))
        splitter = QSplitter(Qt.Horizontal)
        self.items = QListWidget()
        splitter.addWidget(self.items)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        self.info = QLabel("نمونه آزمایشی آماده نمایش است.")
        self.info.setWordWrap(True)
        side_layout.addWidget(self.info)
        preview_btn = QPushButton("نمایش پیش‌نمایش واقعی چاپ")
        preview_btn.clicked.connect(self.show_preview)
        side_layout.addWidget(preview_btn)
        reload_btn = QPushButton("بارگذاری سوابق این رایانه")
        reload_btn.clicked.connect(self.load_cases)
        side_layout.addWidget(reload_btn)
        side_layout.addStretch(1)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)

        self.cases = [("نمونه آزمایشی (اطلاعات فرضی)", sample_case())]
        self.items.addItem(self.cases[0][0])
        self.items.setCurrentRow(0)
        self.load_cases()

    def load_cases(self):
        # نمونه فرضی همیشه باقی می‌ماند؛ وجود پایگاه داده یا بارنامه واقعی الزامی نیست.
        self.cases = [("نمونه آزمایشی (اطلاعات فرضی)", sample_case())]
        self.items.clear()
        self.items.addItem(self.cases[0][0])
        try:
            init_db()
            connection = get_connection()
            try:
                rows = connection.execute(
                    "SELECT case_number, payload_json FROM local_cases ORDER BY id DESC LIMIT 500"
                ).fetchall()
            finally:
                connection.close()
            for row in rows:
                try:
                    payload = json.loads(row["payload_json"] or "{}")
                except (TypeError, ValueError):
                    continue
                if not isinstance(payload, dict) or not payload:
                    continue
                label = "{} | {} | {}".format(
                    row["case_number"],
                    (payload.get("customer") or {}).get("name", "بدون نام مشتری"),
                    (payload.get("vehicle") or {}).get("plate", "")
                )
                self.cases.append((label, payload))
                self.items.addItem(label)
        except Exception as exc:
            self.info.setText("نمونه آزمایشی آماده است. سوابق محلی بارگذاری نشد: {}".format(exc))
            self.items.setCurrentRow(0)
            return
        self.info.setText("نمونه فرضی آماده است؛ تعداد سوابق محلی: {}".format(len(self.cases) - 1))
        self.items.setCurrentRow(0)

    def show_preview(self):
        index = self.items.currentRow()
        if index < 0 or index >= len(self.cases):
            QMessageBox.information(self, "پیش‌نمایش", "ابتدا نمونه آزمایشی یا یک سابقه را انتخاب کنید.")
            return
        try:
            label, payload = self.cases[index]
            # استفاده مستقیم از تابع تولید HTML برنامه اصلی و همان قالب اصلی سه نسخه‌ای
            html = MineralScaleWindow.render_preview_layout(
                SimpleNamespace(), payload, include_prices=True
            )
            document = QTextDocument()
            document.setBaseUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parent) + "/"))
            document.setHtml(html)
            printer = QPrinter(QPrinter.HighResolution)
            printer.setPaperSize(QPrinter.A4)
            printer.setOrientation(QPrinter.Portrait)
            dialog = QPrintPreviewDialog(printer, self)
            dialog.setWindowTitle("پیش‌نمایش قالب واقعی چاپ | {}".format(label))
            dialog.resize(1180, 900)
            dialog.paintRequested.connect(document.print_)
            dialog.exec_()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در پیش‌نمایش", str(exc))


def main():
    # تابع قالب چاپ از تنظیمات شرکت/اپراتور می‌خواند؛ جدول تنظیمات باید قبل از پیش‌نمایش ساخته شود.
    init_settings()
    init_db()
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    window = PreviewWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
