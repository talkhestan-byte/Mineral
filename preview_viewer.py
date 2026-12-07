# -*- coding: utf-8 -*-
"""نمایشگر سبک پیش‌نمایش چاپ واقعی MineralScale."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget, QLabel, QMessageBox, QSplitter

from client.database import init_db, get_connection
from main import MineralScaleWindow


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MineralScale | پیش‌نمایش واقعی چاپ")
        self.resize(1050, 700)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QWidget()
        layout = QVBoxLayout(root)
        self.setCentralWidget(root)
        layout.addWidget(QLabel("بارنامه را از سوابق همین رایانه انتخاب کنید؛ این برنامه فقط پیش‌نمایش می‌دهد و چیزی ثبت یا چاپ نمی‌کند."))
        splitter = QSplitter(Qt.Horizontal)
        self.items = QListWidget()
        self.items.itemDoubleClicked.connect(self.show_preview)
        splitter.addWidget(self.items)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        self.info = QLabel("برای نمایش، یک بارنامه را انتخاب کنید.")
        self.info.setWordWrap(True)
        side_layout.addWidget(self.info)
        preview_btn = QPushButton("نمایش پیش‌نمایش واقعی")
        preview_btn.clicked.connect(self.show_preview)
        side_layout.addWidget(preview_btn)
        reload_btn = QPushButton("به‌روزرسانی فهرست")
        reload_btn.clicked.connect(self.load_cases)
        side_layout.addWidget(reload_btn)
        side_layout.addStretch(1)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)
        self.cases = []
        self.load_cases()

    def load_cases(self):
        init_db()
        connection = get_connection()
        try:
            rows = connection.execute("SELECT case_number, payload_json FROM local_cases ORDER BY id DESC LIMIT 500").fetchall()
        finally:
            connection.close()
        self.cases = []
        self.items.clear()
        for row in rows:
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except (TypeError, ValueError):
                continue
            self.cases.append(payload)
            customer = (payload.get("customer") or {}).get("name", "بدون نام مشتری")
            vehicle = (payload.get("vehicle") or {}).get("plate", "")
            self.items.addItem("{} | {} | {}".format(row["case_number"], customer, vehicle))
        self.info.setText("تعداد بارنامه‌های محلی: {}".format(len(self.cases)))

    def show_preview(self, *_):
        index = self.items.currentRow()
        if index < 0 or index >= len(self.cases):
            QMessageBox.information(self, "پیش‌نمایش", "ابتدا یک بارنامه انتخاب کنید.")
            return
        try:
            payload = self.cases[index]
            html = MineralScaleWindow.render_preview_layout(SimpleNamespace(), payload, include_prices=True)
            document = QTextDocument()
            document.setBaseUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parent) + "/"))
            document.setHtml(html)
            printer = QPrinter(QPrinter.HighResolution)
            printer.setPaperSize(QPrinter.A4)
            printer.setOrientation(QPrinter.Portrait)
            dialog = QPrintPreviewDialog(printer, self)
            dialog.setWindowTitle("پیش‌نمایش واقعی چاپ | {}".format(payload.get("case_number", "")))
            dialog.resize(1180, 900)
            dialog.paintRequested.connect(document.print_)
            dialog.exec_()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در پیش‌نمایش", str(exc))


def main():
    app = QApplication(sys.argv)
    window = PreviewWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
