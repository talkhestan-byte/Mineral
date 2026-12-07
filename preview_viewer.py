# -*- coding: utf-8 -*-
"""پیش‌نمایش سبک قالب واقعی چاپ بارنامه MineralScale با اطلاعات آزمایشی."""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QIcon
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
        self.setWindowTitle("باسکول زرین | پیش‌نمایش قالب واقعی چاپ")
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1050, 700)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QWidget()
        layout = QVBoxLayout(root)
        self.setCentralWidget(root)
        layout.addWidget(QLabel(
            "برای بررسی، «نمونه آزمایشی» را انتخاب کنید. قالب HTML اصلی مستقیماً در مرورگر پیش‌فرض ویندوز باز می‌شود تا چیدمان، لوگو، راست‌چین و صفحه‌بندی با موتور واقعی مرورگر نمایش داده شود. "
            "اطلاعات نمونه فرضی است و هیچ بارنامه‌ای در پایگاه داده ثبت نمی‌شود."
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
        temp_path = None
        try:
            label, payload = self.cases[index]
            # HTML قالب اصلی مستقیماً به مرورگر سپرده می‌شود؛ QTextDocument ساختار و CSS را ناقص تبدیل می‌کرد.
            html = MineralScaleWindow.render_preview_layout(SimpleNamespace(), payload, include_prices=True)
            base_dir = Path(__file__).resolve().parent
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".html", prefix="MineralScale-preview-", dir=str(base_dir), delete=False) as handle:
                handle.write(html)
                temp_path = handle.name
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(temp_path)):
                raise RuntimeError("مرورگر پیش‌فرض ویندوز باز نشد.")
            self.info.setText("قالب اصلی برای «{}» در مرورگر باز شد. برای چاپ، از پنجره چاپ مرورگر استفاده کنید؛ کاغذ A4 عمودی و مقیاس ۱۰۰٪ باشد.".format(label))
        except Exception as exc:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
            QMessageBox.critical(self, "خطا در پیش‌نمایش", str(exc))


def main():
    # تابع قالب چاپ از تنظیمات شرکت/اپراتور می‌خواند؛ جدول تنظیمات باید قبل از پیش‌نمایش ساخته شود.
    init_settings()
    init_db()
    app = QApplication(sys.argv)
    app.setApplicationName("باسکول زرین")
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    app.setLayoutDirection(Qt.RightToLeft)
    window = PreviewWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
