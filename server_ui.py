# -*- coding: utf-8 -*-
"""
MineralScale - Desktop application
Python 3.8+ / PyQt6
"""
import sys
import os
import threading
import requests
import json
import re
import html as html_lib
import time
from http.server import ThreadingHTTPServer
from datetime import datetime

import logging
import faulthandler


def _configure_startup_logging():
    """ثبت خطاهای شروع برنامه سرور در مسیری خارج از پوشه نصب."""
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    log_dir = os.path.join(root, "MineralZarin", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_handle = open(os.path.join(log_dir, "server-startup.log"), "a", encoding="utf-8", buffering=1)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(threadName)s %(message)s",
        handlers=[logging.StreamHandler(log_handle)],
        force=True,
    )
    faulthandler.enable(log_handle, all_threads=True)

    def _uncaught_exception(exc_type, exc_value, exc_tb):
        logging.critical("Uncaught server UI exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = _uncaught_exception
    if hasattr(threading, "excepthook"):
        threading.excepthook = lambda args: logging.critical(
            "Uncaught worker-thread exception",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
    logging.info("========== MineralServer startup ==========")
    logging.info("Python=%s frozen=%s executable=%s", sys.version, getattr(sys, "frozen", False), sys.executable)


_configure_startup_logging()

from PyQt6.QtCore import Qt, QDate, QThread, QTimer, pyqtSignal, QEvent, QUrl, QRegularExpression, QLocale, QByteArray, QBuffer, QIODevice, QObject
from PyQt6.QtGui import QFont, QIcon, QTextDocument, QRegularExpressionValidator, QActionGroup, QDesktopServices, QPainter, QImage, QPageSize, QPageLayout
from PyQt6.QtPrintSupport import QPrinter, QPrintDialog, QPrinterInfo, QPrintPreviewDialog
from modules.print_alignment import prepare_ticket_document_alignment
from modules.print_layout_editor import open_print_layout_editor, print_html_to_printer

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFormLayout, QBoxLayout, QLabel, QPushButton, QComboBox,
    QLineEdit, QTabWidget, QTableWidget, QTableWidgetItem,
    QMessageBox, QInputDialog, QGroupBox, QSpinBox, QDoubleSpinBox,
    QHeaderView, QDialog, QListWidget, QListWidgetItem,
    QTreeWidget, QTreeWidgetItem, QDateEdit, QFileDialog, QSplitter,
    QAbstractItemView, QMdiArea, QPlainTextEdit, QCheckBox, QCompleter,
    QTextBrowser, QSizePolicy, QScrollArea, QFrame, QLCDNumber, QStyle
)

from modules.master_data import (
    init_master_data, add_customer, list_customers,
    add_driver, list_drivers, add_vehicle, list_vehicles,
    update_vehicle, deactivate_vehicle,
    add_product, list_products, update_product, import_master_records,
    set_customer_price, get_customer_price, update_customer
)
from modules.settings import init_settings, get_setting, set_setting
from modules.auth import authenticate_application
from modules.jalali import JalaliDateInput, format_jalali_date, gregorian_to_jalali, jalali_to_gregorian, to_persian_digits
from modules.sales import build_sale_case, save_sale_case
from client.database import init_db, get_connection
from client.scale_reader import ScaleReader
from client.sync import run_sync_loop, get_server_url, is_sync_enabled
import server_main as server_backend


APP_TITLE = "معدن زرین ماسه"


def resource_path(filename):
    """مسیر فایل‌های همراه برنامه در اجرای عادی و نسخه PyInstaller."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, filename)


def application_icon():
    return QIcon(resource_path("icon.ico"))


def configure_line_input(widget, pattern, max_length=80):
    """Apply a field-specific whitelist without forcing every field to 80px."""
    widget.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), widget))
    widget.setMaxLength(max_length)
    widget.setMinimumWidth(80)
    return widget


def configure_money_input(widget):
    """نمایش مبالغ با جداکننده هزارگان و ارقام خوانا."""
    widget.setLocale(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
    widget.setGroupSeparatorShown(True)
    widget.setAlignment(Qt.AlignmentFlag.AlignRight)
    widget.setKeyboardTracking(False)
    return widget


def company_logo_data():
    return "iVBORw0KGgoAAAANSUhEUgAAAJsAAAB1AQAAAABxVK7TAAABCGlDQ1BJQ0MgUHJvZmlsZQAAeJxjYGA8wQAELAYMDLl5JUVB7k4KEZFRCuwPGBiBEAwSk4sLGHADoKpv1yBqL+viUYcLcKakFicD6Q9ArFIEtBxopAiQLZIOYWuA2EkQtg2IXV5SUAJkB4DYRSFBzkB2CpCtkY7ETkJiJxcUgdT3ANk2uTmlyQh3M/Ck5oUGA2kOIJZhKGYIYnBncAL5H6IkfxEDg8VXBgbmCQixpJkMDNtbGRgkbiHEVBYwMPC3MDBsO48QQ4RJQWJRIliIBYiZ0tIYGD4tZ2DgjWRgEL7AwMAVDQsIHG5TALvNnSEfCNMZchhSgSKeDHkMyQx6QJYRgwGDIYMZAKbWPz9HbOBQAAABuUlEQVR42t2WPZLTQBCFvx4P6wmoWp0AJiT0AahCR/FRhhNwJWWkHEFUEWyozeytkZpAlvUzza4pR9Dhq/6b1/1aEqWwnw7DrmBvgTkZoLc8lyZ/X/3/AlWiTBYAdMvIF21LcKdtmbM3C0ULfLqMRoYrdA4ZD6xK7RlwIOvoVhHFDevq/liCiFU94TZ1gBpU0bV1VniwQG/0ibM8zZZIFlgbfdrTjP/6Ksod4ajKcmrfVdfaBzjLKznfJjne+8y9JZnbw19KsEKNpW15LAt94FTmlPRi7HzHUXR7GHsfF2D2m03+1T6H3tPLcyDhRjr7T2Qgj+Kaqw8MPJEyhz+Ja9oFBVqAh8IzTdXns998JK2pS5CQ2hJXHMWVTB01r4yjeXNwtTnN9ta5x2652JPnyfCs8vI9xxEM83fs0q0DBoDKzW048OM03zVMPTtwC0rSps/AVaYOhAZIh9nFAakFqL07fCb4UZva7LXbf1usqAdi5vG0JaTqTZbqEgz8KMGHLU8OEM5GzmZU9PKGqHasxDDq6P2S1CncXRZ7BUqizKktuyInlfXMrgC/isTij0UAdvmGP5Z0x1H9DfSX37CTbWFMAAAAAElFTkSuQmCC"




GOLD_BLACK_THEME = r"""
QWidget {
  color: #fff3c4;
  background-color: #17130b;
  selection-background-color: #b8860b;
  selection-color: #080706;
}
QMainWindow, QMdiArea {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #050505, stop:0.42 #211804, stop:0.72 #090909, stop:1 #3a2907);
}
QDialog {
  background: qradialgradient(cx:0.48, cy:0.22, radius:1.0, fx:0.48, fy:0.22, stop:0 #3b2b08, stop:0.52 #17130b, stop:1 #050505);
  border: 1px solid #d6a52a;
}
QMessageBox, QInputDialog, QFileDialog, QPrintDialog {
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #302306, stop:0.5 #15110a, stop:1 #050505);
}
QMenuBar, QMenu {
  color: #ffe39a;
  background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3c2b08, stop:0.48 #17130b, stop:1 #050505);
  border: 1px solid #9c7415;
}
QMenu::item { padding: 7px 22px; background: transparent; }
QMenu::item:selected { color: #080706; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff0a8,stop:0.45 #e2b83f,stop:1 #a87508); }
QTabWidget::pane { border: 1px solid #b78a20; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #211a0d,stop:1 #080808); }
QTabBar::tab { color: #f7d978; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #39300f,stop:0.5 #17130b,stop:1 #080808); border: 1px solid #9d781b; padding: 7px 12px; margin: 2px; }
QTabBar::tab:selected { color: #090806; font-weight: bold; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff3b5,stop:0.4 #e6bd4b,stop:1 #a97912); }
QPushButton {
  color: #100d06; font-weight: bold; padding: 6px 12px; border: 1px solid #ffe18a; border-radius: 6px;
  background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff5c7,stop:0.18 #f2d36e,stop:0.52 #c99a25,stop:0.82 #95670b,stop:1 #f4d36a);
}
QPushButton:hover { border: 2px solid #fff4bc; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fffde0,stop:0.35 #ffe47d,stop:1 #c28b12); }
QPushButton:pressed { color: #fff0b0; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #17130b,stop:1 #050505); border: 1px solid #d7aa35; }
QPushButton:disabled { color: #857b5c; background: #29251a; border-color: #55451e; }
QLineEdit, QTextEdit, QPlainTextEdit, QTextBrowser, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
  color: #fff4cf; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #050505,stop:0.55 #17130b,stop:1 #24200f);
  border: 1px solid #bd9228; border-radius: 4px; padding: 5px; selection-background-color: #d3a62d;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus { border: 2px solid #ffe18a; }
QComboBox QAbstractItemView { color: #ffe9a8; background: #100d07; selection-background-color: #c49320; selection-color: #080706; border: 1px solid #d6a52a; }
QTableWidget, QTableView, QTreeWidget, QTreeView, QListWidget {
  color: #fff0bd; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0b0a07,stop:1 #211a0c);
  alternate-background-color: #29200d; gridline-color: #82621a; border: 1px solid #b78a20; selection-background-color: #b8860b; selection-color: #080706;
}
QHeaderView::section { color: #120e05; font-weight: bold; padding: 6px; border: 1px solid #d6ad43; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff0a8,stop:0.5 #d9ae3c,stop:1 #92670c); }
QGroupBox { color: #f5d477; border: 1px solid #a87b17; border-radius: 7px; margin-top: 12px; padding: 8px; background: rgba(15, 12, 6, 0.72); }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; color: #ffe6a0; }
QCheckBox, QRadioButton { color: #ffe8a4; spacing: 7px; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; border: 1px solid #d5a632; background: #090806; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background: #e5bd4b; border: 2px solid #fff0a8; }
QLabel { color: #ffedb5; background: transparent; }
QStatusBar { color: #ffe7a0; background: #080705; border-top: 1px solid #b78a20; }
QScrollBar:vertical, QScrollBar:horizontal { background: #0a0906; width: 12px; height: 12px; margin: 0; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #8e650e,stop:0.5 #ffe28a,stop:1 #a87810); border-radius: 5px; min-height: 24px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }

QDialog[goldThemeVariant="0"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #090806,stop:0.5 #332506,stop:1 #0b0905); border: 2px solid #d6a52a; }
QDialog[goldThemeVariant="1"] { background: qradialgradient(cx:0.8,cy:0.1,radius:1,stop:0 #4a3508,stop:0.48 #18130a,stop:1 #050505); border: 2px solid #f0c65a; }
QDialog[goldThemeVariant="2"] { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #3b2b08,stop:0.32 #15110a,stop:1 #070706); border: 2px solid #9c7415; }
QDialog[goldThemeVariant="3"] { background: qlineargradient(x1:1,y1:0,x2:0,y2:1,stop:0 #050505,stop:0.4 #2c2108,stop:0.8 #12100b,stop:1 #3d2b07); border: 2px solid #e8bd4b; }
QMainWindow[goldThemeVariant="0"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #050505,stop:0.55 #2c2108,stop:1 #090909); }
QMainWindow[goldThemeVariant="1"] { background: qradialgradient(cx:0.5,cy:0.2,radius:1,stop:0 #382906,stop:0.7 #090909,stop:1 #050505); }

"""


class GoldBlackWindowThemeFilter(QObject):
    """Give each newly opened top-level window a distinct black-and-gold finish."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._next_variant = 0

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            if not watched.property("_gold_theme_assigned"):
                watched.setProperty("goldThemeVariant", self._next_variant % 4)
                watched.setProperty("_gold_theme_assigned", True)
                self._next_variant += 1
                watched.style().unpolish(watched)
                watched.style().polish(watched)
        return False


def get_validated_text(parent, title, label, pattern, max_length=80, initial=""):
    dialog = QInputDialog(parent)
    dialog.setInputMode(QInputDialog.InputMode.TextInput)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setTextValue(initial)
    field = dialog.findChild(QLineEdit)
    if field is not None:
        configure_line_input(field, pattern, max_length)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    return dialog.textValue(), accepted


class NetworkCheckWorker(QThread):
    """بررسی اتصال شبکه خارج از نخ رابط کاربری."""
    result_ready = pyqtSignal(bool, str)

    def __init__(self, server_url, parent=None):
        super().__init__(parent)
        self.server_url = str(server_url or "").rstrip("/")

    def run(self):
        try:
            response = requests.get(self.server_url + "/api/health", timeout=3)
            response.raise_for_status()
            valid = bool(response.json().get("success"))
            self.result_ready.emit(
                valid,
                "" if valid else "پاسخ سلامت سرور معتبر نیست."
            )
        except Exception as exc:
            self.result_ready.emit(
                False,
                "سرور پاسخ نمی‌دهد: {}. IP، پورت 5000 و فایروال را بررسی کنید.".format(exc)
            )


class ScaleWorker(QThread):
    weight_changed = pyqtSignal(int)
    status_changed = pyqtSignal(str)

    def __init__(self, ports=None, parent=None):
        super().__init__(parent)
        self.ports = list(ports or [])
        self.reader = None
        self.running = True

    def run(self):
        # فهرست پورت‌ها در هر دور دوباره خوانده می‌شود تا تغییر COM پس از بازشدن برنامه هم تشخیص داده شود.
        while self.running:
            try:
                detected = [item["device"] for item in ScaleReader().list_ports()]
            except Exception:
                detected = []
            available = list(dict.fromkeys(detected + self.ports + ["COM1"]))
            got_data = False
            for port in available:
                if not self.running:
                    break
                reader = ScaleReader(port=port, baudrate=9600, timeout=0.10)
                self.reader = reader
                try:
                    self.status_changed.emit("در حال بررسی پورت {} برای دریافت وزن...".format(port))
                    reader.open()
                    started = time.monotonic()
                    while self.running and time.monotonic() - started < 3.0:
                        value = reader.read_weight()
                        if value is not None:
                            got_data = True
                            self.status_changed.emit("دریافت وزن از پورت {}".format(port))
                            self.weight_changed.emit(int(value))
                            while self.running:
                                value = reader.read_weight()
                                if value is not None:
                                    self.weight_changed.emit(int(value))
                            break
                except Exception as exc:
                    self.status_changed.emit("خطا در پورت {}: {}".format(port, exc))
                finally:
                    reader.close()
                    self.reader = None
                if got_data or not self.running:
                    break
            if self.running and not got_data:
                self.status_changed.emit("از پورت‌های موجود وزن دریافت نشد؛ تلاش مجدد...")
                time.sleep(1.0)

    def stop(self):
        self.running = False
        if self.reader:
            self.reader.close()
        self.wait(1500)


class PlateInput(QWidget):
    """Four-part Iranian plate editor shown in reverse visual order: 543 | پ | 34 | 18."""
    def __init__(self, value="", parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.left = QLineEdit()
        self.left.setMaxLength(2)
        self.left.setPlaceholderText("۱۸")
        self.middle = QLineEdit()
        self.middle.setMaxLength(2)
        self.middle.setPlaceholderText("۳۴")
        self.letter = QLineEdit()
        self.letter.setMaxLength(1)
        self.letter.setPlaceholderText("پ")
        self.right = QLineEdit()
        self.right.setMaxLength(3)
        self.right.setPlaceholderText("۵۴۳")
        for field, width, pattern, max_length in (
            (self.right, 58, r"[0-9۰-۹]{0,3}", 3),
            (self.letter, 42, r"[\p{L}]{0,1}", 1),
            (self.middle, 48, r"[0-9۰-۹]{0,2}", 2),
            (self.left, 48, r"[0-9۰-۹]{0,2}", 2)
        ):
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.setMaximumWidth(width)
            field.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), field))
            field.setMaxLength(max_length)
            layout.addWidget(field)
        self.setValue(value)

    def setValue(self, value):
        raw = str(value or "").strip()
        match = re.match(r"^\s*(\d{2})\s*(\d{2})\s*([^\d\s])\s*(\d{3})\s*$", raw)
        if match:
            parts = match.groups()
        else:
            digits = re.findall(r"\d+", raw)
            letters = re.findall(r"[^\d\s]+", raw)
            parts = (digits[0] if len(digits) > 0 else "",
                     digits[1] if len(digits) > 1 else "",
                     letters[0] if letters else "",
                     digits[2] if len(digits) > 2 else "")
        for field, part in zip((self.left, self.middle, self.letter, self.right), parts):
            field.setText(to_persian_digits(part))

    def text(self):
        parts = [self.left.text().strip(), self.middle.text().strip(),
                 self.letter.text().strip(), self.right.text().strip()]
        if not all(parts):
            return ""
        if not (parts[0].isdigit() and len(parts[0]) == 2 and
                parts[1].isdigit() and len(parts[1]) == 2 and
                len(parts[2]) == 1 and parts[3].isdigit() and len(parts[3]) == 3):
            return ""
        return "{} {}{}{}".format(parts[0], parts[1], parts[2], parts[3])


class MineralScaleWindow(QMainWindow):
    def __init__(self, workstation_role="scale"):
        super().__init__()
        self.workstation_role = workstation_role
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.is_scale_station = self.workstation_role == "scale"
        init_db()
        init_master_data()
        init_settings()
        # فهرست مصالح روی رایانه حسابداری از سرور مرکزی دریافت می‌شود.
        if self.is_scale_station:
            self.ensure_default_products()

        role_title = "حسابداری" if not self.is_scale_station else "باسکول"
        self.setWindowTitle("{} | {}".format(APP_TITLE, role_title))
        self.setWindowIcon(application_icon())
        # پنجره کاری به‌صورت غیرتمام‌صفحه و فشرده باز می‌شود.
        self.resize(900, 620)
        self.setMinimumSize(860, 580)

        self.current_weight = 0
        self.last_scale_weight_at = None
        self.tare_captured_from_scale = False
        self.gross_captured_from_scale = False
        self.first_weight = None
        self.second_weight = None
        self.first_time = None
        self.second_time = None
        self.report_rows = []
        self.report_index = -1

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("QTabBar::tab { font-size: 9pt; min-height: 36px; padding: 6px 7px; min-width: 138px; }")
        self.setCentralWidget(self.tabs)

        # وابستگی‌های داده‌ای فرم؛ بدون افزودن یا تغییر هیچ ویجت در چیدمان صفحه.
        self.product_combo = QComboBox()
        self.master_selection_label = QLabel()
        self.master_selection_label.setWordWrap(True)

        self.invoice_tab = QWidget()
        self.tabs.addTab(self.invoice_tab, "صدور فاکتور و توزین")
        self.build_invoice_tab()

        self.customers_tab = QWidget()
        self.tabs.addTab(self.customers_tab, "مشتریان")
        self.build_master_tab(self.customers_tab, "customers")

        self.vehicles_tab = QWidget()
        self.tabs.addTab(self.vehicles_tab, "خودروها")
        self.build_master_tab(self.vehicles_tab, "vehicles")

        self.products_tab = QWidget()
        self.tabs.addTab(self.products_tab, "مصالح و کالاها")
        self.build_master_tab(self.products_tab, "products")

        self.reports_tab = QWidget()
        self.tabs.addTab(self.reports_tab, "سوابق فاکتورها")
        self.build_reports_tab()
        self.build_scale_overlay()

        self.refresh_all()
        if self.is_scale_station:
            self.start_scale_connection()
        self.server_httpd = None
        if self.workstation_role == "server":
            # نسخه سرور همان API مرکزی را در کنار رابط اصلی PyQt اجرا می‌کند.
            server_backend.init_db()
            # اطلاعات پایه‌ای که باسکول به سرور فرستاده، برای فرم‌های مدیریت
            # و اصلاح بارنامه در پایگاه داده رابط اصلی در دسترس قرار می‌گیرد.
            try:
                import_master_records(server_backend.read_master_records())
                self.refresh_all()
            except Exception:
                pass
            try:
                self.server_httpd = ThreadingHTTPServer(("0.0.0.0", 5000), server_backend.APIHandler)
                self.server_http_thread = threading.Thread(target=self.server_httpd.serve_forever, daemon=True)
                self.server_http_thread.start()
            except OSError:
                # اگر سرویس سرور از قبل روی پورت 5000 فعال است، همان سرویس استفاده می‌شود.
                self.server_httpd = None
            self.save_button.setEnabled(False)
            self.save_button.setToolTip("صدور بارنامه فقط از رایانه باسکول مجاز است.")
            self.reset_button.setEnabled(False)
            self.reset_button.hide()
            self.scale_display_frame.hide()
            self._set_history_mode(True)
            self.tabs.setCurrentWidget(self.reports_tab)
        else:
            self.sync_thread = threading.Thread(target=run_sync_loop, daemon=True)
            self.sync_thread.start()
        self.master_refresh_timer = QTimer(self)
        self.master_refresh_timer.timeout.connect(self.refresh_master_views)
        self.master_refresh_timer.start(15000)
        # اگر ارتباط باسکول قطع شود، وزن قدیمی به‌عنوان وزن زنده نمایش داده نشود.
        self.scale_freshness_timer = QTimer(self)
        self.scale_freshness_timer.timeout.connect(self.clear_stale_scale_weight)
        self.scale_freshness_timer.start(500)

    def ensure_default_products(self):
        defaults = [
            "شن کوهی بادامی", "شن کوهی نخودی", "عدسی", "مخلوط شن و ماسه", "مخلوط عدسی", "ماسه 05",
            "ماسه 06", "ماسه 08", "سنگ لاشه", "سنگ کلوخه (سایز قلوه سنگ)",
            "بیس", "ساب بیس", "بیس باطله", "ماسه معادل شسته شده"
        ]
        existing = {str(item.get("name", "")).strip() for item in list_products()}
        for name in defaults:
            if name not in existing:
                try:
                    add_product(name, default_price=0)
                except Exception:
                    pass

    def build_invoice_tab(self):
        # فرم مستقیماً در پنجره قرار می‌گیرد؛ بدون نوار اسکرول.
        self.invoice_tab.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        outer_layout = QVBoxLayout(self.invoice_tab)
        outer_layout.setContentsMargins(4, 2, 4, 2)
        outer_layout.setSpacing(2)


        invoice_content = QWidget()
        invoice_content.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        root = QVBoxLayout(invoice_content)
        root.setContentsMargins(8, 4, 8, 4)
        root.setSpacing(3)
        outer_layout.addWidget(invoice_content)
        
        self.invoice_tab.setStyleSheet("""
            QWidget { color: #243449; }
            QLabel { font-size: 8pt; font-weight: 500; padding: 0px 2px; min-height: 16px; }
            QLabel#pageTitle { font-size: 11pt; font-weight: 700; color: #111111; padding: 0px 3px; min-height: 22px; } 
            QLabel#sectionTitle { font-size: 9pt; font-weight: 700; color: #234a6d; padding: 0px 3px; min-height: 18px; }
            QLabel#totalAmount { font-size: 16pt; font-weight: 800; color: #087a55; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
                font-size: 9pt; min-height: 25px; max-height: 28px;
                padding: 2px 6px; border: 1px solid #c8d3df; border-radius: 6px; background: #ffffff;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid #3985bd; }
            QPushButton {
                font-size: 8pt; font-weight: 600; min-height: 27px; max-height: 30px;
                padding: 4px 8px; border: 1px solid #c5d2df; border-radius: 7px; background: #eaf0f6;
            }
            QPushButton:hover { background: #dce9f5; }
            QPushButton#primaryButton { background: #1769aa; color: white; border: 1px solid #12598f; }
            QGroupBox {
                font-size: 10pt; font-weight: 700; color: #234a6d; margin-top: 2px;
                padding: 6px 8px 6px 8px; border: 1px solid #d5e0ea; border-radius: 9px; background: #fbfdff;
            }
        """)


        # تابع کمکی برای ساخت عنوان راست‌چین
        def create_section_title(text, obj_name="sectionTitle"):
            container = QWidget()
            hbox = QHBoxLayout(container)
            hbox.setContentsMargins(0, 0, 0, 0)
            label = QLabel(text)
            label.setObjectName(obj_name)
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            hbox.addWidget(label)
            hbox.addStretch(1) # ایجاد فضای خالی در سمت چپ تا لیبل به راست بچسبد
            return container


        # عنوان اصلی
        root.addWidget(create_section_title("📄  صدور فاکتور فروش مصالح", "pageTitle"))

        app_date_row = QHBoxLayout()
        app_date_row.addWidget(QLabel("تاریخ کاری برنامه:"))
        self.app_date_input = JalaliDateInput()
        self.app_date_input.setReadOnly(False)
        self.app_date_input.setEnabled(True)
        self.app_date_input.setMaximumWidth(118)
        self.app_date_input.setToolTip("تاریخ کاری قابل ویرایش است؛ تاریخ را فقط با ارقام فارسی و به صورت سال/ماه/روز وارد کنید.")
        app_date_row.addWidget(self.app_date_input)
        app_date_row.addStretch(1)
        root.addLayout(app_date_row)


        # --- بخش بالایی (اطلاعات مشتری و خودرو) ---
        top_widget = QWidget()
        top_widget.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        top = QGridLayout(top_widget)
        # چیدمان این گرید صریحاً LTR است؛ ستون‌ها از راست به چپ شماره‌گذاری شده‌اند.
        top.setContentsMargins(0, 4, 0, 4)
        top.setHorizontalSpacing(4)
        top.setVerticalSpacing(3)
        top.setColumnMinimumWidth(0, 175)
        top.setColumnMinimumWidth(1, 82)
        top.setColumnMinimumWidth(2, 175)
        top.setColumnMinimumWidth(3, 82)


        self.customer_combo = QComboBox()
        self.vehicle_combo = QComboBox()
        self.sale_type = QComboBox()
        self.sale_type.addItem("نقدی", "cash")
        self.sale_type.addItem("اعتباری", "credit")
        self.sale_type.setStyleSheet("QComboBox::down-arrow { image: none; }")
        self.sale_type_display = QLabel("نقدی")
        self.sale_type_display.setObjectName("saleTypeDisplay")
        self.sale_type_display.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.sale_type.hide()
        self.customer_combo.hide()


        self.customer_code_input = configure_line_input(QLineEdit(), r"[۰-۹]{0,10}", 10)
        self.customer_code_input.setPlaceholderText("کد مشتری")
        self.customer_name_label = QLabel("—")
        self.vehicle_plate_input = configure_line_input(QLineEdit(), r"[۰-۹A-Za-z\p{L}\p{M}\s-]{0,20}", 20)
        self.vehicle_plate_input.setPlaceholderText("شماره پلاک؛ برای انتخاب Space بزنید")
        self.vehicle_plate_input.editingFinished.connect(self.lookup_vehicle_by_plate)
        self.vehicle_plate_input.installEventFilter(self)
        self.customer_name_label.setObjectName("customerNameValue")
        self.customer_name_label.setMinimumWidth(0)
        self.customer_name_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.customer_code_input.editingFinished.connect(self.lookup_customer_by_code)
        self.customer_code_input.installEventFilter(self)
        
        self.driver_name_input = configure_line_input(QLineEdit(), r"[\p{L}\p{M} .'-]{0,60}", 60)
        self.driver_name_input.setPlaceholderText("نام راننده")
        self.driver_phone_input = configure_line_input(QLineEdit(), r"[۰-۹]{0,11}", 11)
        self.driver_phone_input.setPlaceholderText("تلفن راننده")
        
        for widget in (self.customer_code_input, self.vehicle_combo, self.driver_name_input,
                       self.driver_phone_input, self.sale_type):
            widget.setMinimumWidth(165)
            widget.setMaximumWidth(16777215)
            widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


        # ردیف اول
        customer_code_label_widget = QWidget(top_widget)
        customer_code_label_widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        customer_code_label_layout = QHBoxLayout(customer_code_label_widget)
        customer_code_label_layout.setContentsMargins(0, 0, 0, 0)
        customer_code_label_layout.setSpacing(2)
        customer_code_label_layout.setDirection(QBoxLayout.Direction.RightToLeft)
        customer_code_label_layout.addWidget(QLabel("کد مشتری:"))
        customer_code_label_layout.addWidget(QLabel("🆔"))
        top.addWidget(customer_code_label_widget, 0, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.customer_code_input, 0, 2)
        top.addWidget(QLabel("🚛 خودرو:"), 0, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.vehicle_combo.setPlaceholderText("انتخاب پلاک")
        self.vehicle_combo.hide()
        top.addWidget(self.vehicle_plate_input, 0, 0)


        # ردیف دوم
        # اطلاعات خودرو و راننده در ستون سمت چپ و اطلاعات مشتری در ستون سمت راست گروه‌بندی می‌شوند.
        top.addWidget(QLabel("🧑‍✈️ راننده:"), 1, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.driver_name_input, 1, 0)
        top.addWidget(QLabel("📞 تلفن:"), 2, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.driver_phone_input, 2, 0)
        top.addWidget(QLabel("نوع فروش:"), 3, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.sale_type_display, 3, 0)


        # ردیف چهارم (مقصد و نام مشتری) - اصلاح‌شده
        # مقدار مقصد در ستون 2 و لیبل در ستون 3 قرار می‌گیرد تا فاصله از بین برود
        self.destination_label = QLabel("—")
        self.destination_label.setObjectName("destinationValue")
        self.destination_label.setWordWrap(True)
        self.destination_label.setMinimumWidth(0)
        self.destination_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.destination_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        
        top.addWidget(QLabel("📍 مقصد:"), 3, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.destination_label, 3, 2)
        
        top.addWidget(QLabel("👤 نام مشتری:"), 4, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.customer_name_label, 4, 2)


        top.setColumnStretch(0, 1)
        top.setColumnStretch(2, 1)
        
        root.addWidget(top_widget)


        # --- بخش توزین ---
        root.addWidget(create_section_title("⚖️  اطلاعات توزین"))
        
        weigh_box = QGroupBox()
        weigh_box.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        weigh_layout = QGridLayout(weigh_box)
        weigh_layout.setContentsMargins(5, 3, 5, 3)
        weigh_layout.setHorizontalSpacing(6)
        weigh_layout.setVerticalSpacing(3)
        
        weigh_layout.setColumnMinimumWidth(0, 160)
        weigh_layout.setColumnMinimumWidth(2, 130)

        self.net_value = QLabel("—")
        self.net_value.setStyleSheet("font-size: 13pt; font-weight: 700; color: #176b45;")
        
        self.manual_tare = QSpinBox()
        self.manual_tare.setLocale(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
        self.manual_tare.setRange(0, 1000000)
        self.manual_tare.setSpecialValueText(" ")
        self.manual_tare.setSuffix("")
        self.manual_tare.setMinimumWidth(125)
        self.manual_tare.setMaximumWidth(16777215)
        self.manual_tare.setMinimumHeight(27)
        self.manual_tare.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.manual_tare.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.manual_tare.setReadOnly(True)
        self.manual_tare.setToolTip("وزن خالی فقط از مشخصات خودروی انتخاب‌شده در صفحه خودروها خوانده می‌شود.")
        self.manual_tare.valueChanged.connect(self.update_totals)
        
        self.gross_weight_input = QSpinBox()
        self.gross_weight_input.setLocale(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
        self.gross_weight_input.setRange(0, 1000000)
        self.gross_weight_input.setSpecialValueText(" ")
        self.gross_weight_input.setSuffix("")
        self.gross_weight_input.setMinimumWidth(125)
        self.gross_weight_input.setMaximumWidth(16777215)
        self.gross_weight_input.setMinimumHeight(27)
        self.gross_weight_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.gross_weight_input.setReadOnly(True)
        self.gross_weight_input.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.gross_weight_input.setToolTip("وزن پر فقط از ورودی باسکول دریافت می‌شود و ورود دستی غیرفعال است.")
        self.gross_weight_input.valueChanged.connect(self.update_totals)
        
        self.reset_button = QPushButton("🔄 توزین جدید")
        self.reset_button.setMinimumWidth(112)
        self.reset_button.setMinimumHeight(28)
        self.reset_button.clicked.connect(self.reset_weighing)

        self.scale_display_frame = QFrame()
        self.scale_display_frame.setObjectName("scaleDisplayFrame")
        self.scale_display_frame.setMinimumSize(140, 58)
        self.scale_display_frame.setMaximumSize(170, 68)
        self.scale_display_frame.setStyleSheet("""
            QFrame#scaleDisplayFrame { background: #101a17; border: 2px solid #42584b; border-radius: 9px; }
            QLCDNumber { background: transparent; color: #d9ff55; border: none; }
        """)
        display_layout = QVBoxLayout(self.scale_display_frame)
        display_layout.setContentsMargins(8, 5, 8, 5)
        self.scale_overlay_weight = QLCDNumber(self.scale_display_frame)
        self.scale_overlay_weight.setDigitCount(5)
        self.scale_overlay_weight.setSegmentStyle(QLCDNumber.SegmentStyle.Flat)
        self.scale_overlay_weight.setMode(QLCDNumber.Mode.Dec)
        self.scale_overlay_weight.setSmallDecimalPoint(False)
        self.scale_overlay_weight.display(0)
        display_layout.addWidget(self.scale_overlay_weight)

        weigh_layout.addWidget(QLabel("⚖️ وزن خالی (کیلوگرم):"), 0, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        weigh_layout.addWidget(self.manual_tare, 0, 2)
        weigh_layout.addWidget(QLabel("⚖️ وزن پر (کیلوگرم):"), 1, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        weigh_layout.addWidget(self.gross_weight_input, 1, 2)
        weigh_layout.addWidget(self.scale_display_frame, 0, 1, 2, 1, Qt.AlignmentFlag.AlignCenter)
        weigh_layout.addWidget(self.reset_button, 0, 0, 2, 1)
        weigh_layout.addWidget(QLabel("⚖️ وزن خالص:"), 2, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        weigh_layout.addWidget(self.net_value, 2, 2)

        weigh_layout.setColumnStretch(2, 1)
        root.addWidget(weigh_box)

        # --- بخش مصالح ---
        root.addWidget(create_section_title("🧱  مصالح و محاسبه مبلغ"))
        
        goods_box = QGroupBox()
        goods_box.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        goods = QGridLayout(goods_box)
        goods.setContentsMargins(5, 3, 5, 3)
        goods.setHorizontalSpacing(6)
        goods.setVerticalSpacing(3)
        
        goods.setColumnMinimumWidth(0, 155)
        goods.setColumnMinimumWidth(1, 140)
        goods.setColumnMinimumWidth(2, 155)
        goods.setColumnMinimumWidth(3, 140)
        
        self.unit_price = configure_money_input(QDoubleSpinBox())
        self.unit_price.setMaximum(999999999999999)
        self.unit_price.setSpecialValueText(" ")
        self.unit_price.setDecimals(0)
        self.unit_price.setSuffix("")
        self.unit_price.setReadOnly(True)
        self.unit_price.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)

        # این فیلد فقط مبلغ مالیات بر ارزش افزوده را نشان می‌دهد.
        self.goods_amount_with_vat = configure_money_input(QDoubleSpinBox())
        self.goods_amount_with_vat.setMaximum(999999999999999)
        self.goods_amount_with_vat.setDecimals(0)
        self.goods_amount_with_vat.setSuffix("")
        self.goods_amount_with_vat.setReadOnly(True)
        self.goods_amount_with_vat.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)

        self.vat_rate = QDoubleSpinBox()
        self.vat_rate.setLocale(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
        self.vat_rate.setRange(0, 100)
        self.vat_rate.setSpecialValueText(" ")
        self.vat_rate.setDecimals(2)
        self.vat_rate.setSuffix(" %")
        self.vat_rate.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.vat_rate.valueChanged.connect(self.update_totals)
        # درصد واردشده فوراً به‌عنوان پیش‌فرض سراسری بارنامه‌های بعدی ذخیره می‌شود.
        self.vat_rate.valueChanged.connect(
            lambda value: set_setting("vat_percent", "{:.2f}".format(value))
        )
        
        self.discount = configure_money_input(QDoubleSpinBox())
        self.discount.setMaximum(999999999999999)
        self.discount.setSpecialValueText(" ")
        self.discount.setDecimals(0)
        self.discount.setSuffix("")
        self.discount.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.discount.valueChanged.connect(self.update_totals)
        
        self.freight = configure_money_input(QDoubleSpinBox())
        self.freight.setMaximum(999999999999999)
        self.freight.setSpecialValueText(" ")
        self.freight.setDecimals(0)
        self.freight.setSuffix("")
        self.freight.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.freight.valueChanged.connect(self.update_totals)
        
        self.freight_type = QComboBox()
        self.freight_type.addItems(["بدون حمل", "حمل با خودرو", "حمل با خریدار", "حمل با فروشنده"])
        
        self.total_value = QLabel("۰")
        self.total_value.setObjectName("totalAmount")
        self.vat_rate.setValue(float(get_setting("vat_percent", "0") or 0))
        
        for widget in (self.product_combo, self.unit_price, self.goods_amount_with_vat,
                       self.vat_rate, self.freight_type, self.freight, self.discount):
            widget.setMinimumWidth(155)
            widget.setMaximumWidth(16777215)
            widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        goods.addWidget(QLabel("🧱 مصالح:"), 0, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.product_combo, 0, 2)
        goods.addWidget(QLabel("💰 قیمت مصوب هر تن (ریال):"), 0, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.unit_price, 0, 0)

        goods.addWidget(QLabel("🚚 نوع حمل:"), 1, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.freight_type, 1, 2)
        goods.addWidget(QLabel("📈 ارزش افزوده (ریال):"), 1, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.goods_amount_with_vat, 1, 0)

        goods.addWidget(QLabel("💵 کرایه (ریال):"), 2, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.freight, 2, 2)
        goods.addWidget(QLabel("📉 تخفیف (ریال):"), 2, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.discount, 2, 0)

        goods.addWidget(QLabel("📊 درصد ارزش افزوده:"), 3, 3, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.vat_rate, 3, 2)
        goods.addWidget(QLabel("🧾 مبلغ کل (ریال):"), 3, 1, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        goods.addWidget(self.total_value, 3, 0)

        goods.setColumnStretch(0, 1)
        goods.setColumnStretch(2, 1)
        root.addWidget(goods_box)
        
        root.addStretch(1)

        # --- دکمه‌های عملیات ---
        actions = QGridLayout()
        actions.setContentsMargins(1, 3, 1, 1)
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        
        self.save_button = QPushButton("💾 ثبت و ذخیره فاکتور")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self.save_invoice)
        self.print_button = QPushButton("چاپ")
        self.print_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogPrintButton))
        self.print_button.setEnabled(False)
        self.print_button.clicked.connect(self.print_last_invoice)
        self.refresh_button = QPushButton("📊 آمار روز")
        self.refresh_button.clicked.connect(self.open_daily_stats)
        self.print_template_button = QPushButton("📄 برگه چاپ")
        self.print_template_button.clicked.connect(self.open_print_sheet)
        self.previous_invoice_button = QPushButton("⬅️ بارنامه قبلی")
        self.next_invoice_button = QPushButton("➡️ بارنامه بعدی")
        self.previous_invoice_button.clicked.connect(lambda: self.navigate_invoice(1))
        self.next_invoice_button.clicked.connect(lambda: self.navigate_invoice(-1))
        
        footer_buttons = (self.save_button, self.print_button, self.print_template_button,
                          self.refresh_button, self.previous_invoice_button, self.next_invoice_button)
        for index, button in enumerate(footer_buttons):
            button.setMinimumHeight(28)
            button.setMaximumHeight(30)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            actions.addWidget(button, index // 3, index % 3)
        root.addLayout(actions)
        
        self.customer_combo.currentIndexChanged.connect(self.product_changed)
        self.customer_combo.currentIndexChanged.connect(self.update_sale_type_for_customer)
        self.customer_combo.currentIndexChanged.connect(self.update_master_selection_label)
        self.customer_combo.currentIndexChanged.connect(self.customer_changed)
        self.product_combo.currentIndexChanged.connect(self.product_changed)
        self.vehicle_combo.currentIndexChanged.connect(self.vehicle_changed)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        # همه عنوان‌ها و لیبل‌های صفحه صدور فاکتور در سمت راست کادر خود قرار بگیرند.
        for label in self.invoice_tab.findChildren(QLabel):
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if watched is getattr(self, "customer_code_input", None) and event.key() == Qt.Key.Key_Space:
                self.open_customer_picker()
                return True
            if watched is getattr(self, "vehicle_plate_input", None) and event.key() == Qt.Key.Key_Space:
                self.open_vehicle_picker()
                return True
            input_types = (QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit)
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and isinstance(watched, input_types):
                if isinstance(watched, QComboBox) and watched.view().isVisible():
                    return super().eventFilter(watched, event)
                if isinstance(watched, QLineEdit) and watched.isReadOnly():
                    return super().eventFilter(watched, event)
                if isinstance(watched, (QSpinBox, QDoubleSpinBox)) and watched.isReadOnly():
                    return super().eventFilter(watched, event)
                if not watched.isEnabled() or not watched.isVisible():
                    return super().eventFilter(watched, event)
                candidate = watched.nextInFocusChain()
                for _ in range(250):
                    if candidate is watched:
                        break
                    if (isinstance(candidate, input_types) and candidate.isVisible()
                            and candidate.isEnabled() and candidate.focusPolicy() != Qt.FocusPolicy.NoFocus):
                        if isinstance(candidate, QLineEdit) and candidate.isReadOnly():
                            candidate = candidate.nextInFocusChain()
                            continue
                        if isinstance(candidate, (QSpinBox, QDoubleSpinBox)) and candidate.isReadOnly():
                            candidate = candidate.nextInFocusChain()
                            continue
                        candidate.setFocus(Qt.FocusReason.TabFocusReason)
                        return True
                    candidate = candidate.nextInFocusChain()
                return True
        return super().eventFilter(watched, event)

    def open_customer_picker(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("انتخاب مشتری")
        dialog.setMinimumSize(620, 430)
        layout = QVBoxLayout(dialog)
        search = configure_line_input(QLineEdit(), r"[^\x00-\x1F<>]{0,100}", 100)
        search.setPlaceholderText("جستجو بر اساس کد، نام یا شماره تماس مشتری")
        layout.addWidget(search)
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["شناسه", "کد مشتری", "نام مشتری", "شماره تماس"])
        table.setColumnHidden(0, True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)
        customers = list_customers()

        def fill_customer_rows(query=""):
            query = query.strip().casefold()
            table.setRowCount(0)
            for customer in customers:
                values = [
                    str(customer.get("id", "")),
                    str(customer.get("code") or ""),
                    str(customer.get("name") or ""),
                    str(customer.get("phone") or "")
                ]
                if query and not any(query in value.casefold() for value in values):
                    continue
                row = table.rowCount()
                table.insertRow(row)
                for col, value in enumerate(values):
                    table.setItem(row, col, QTableWidgetItem(to_persian_digits(value)))
                table.item(row, 0).setData(Qt.ItemDataRole.UserRole, customer)

        def choose_customer():
            row = table.currentRow()
            if row < 0:
                return
            customer = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if not customer:
                return
            index = next((i for i in range(self.customer_combo.count())
                          if (self.customer_combo.itemData(i) or {}).get("id") == customer.get("id")), -1)
            if index >= 0:
                self.customer_combo.setCurrentIndex(index)
            self.customer_code_input.setText(to_persian_digits(customer.get("code") or ""))
            self.update_master_selection_label()
            self.product_changed()
            dialog.accept()

        search.textChanged.connect(fill_customer_rows)
        table.cellDoubleClicked.connect(lambda row, col: choose_customer())
        buttons = QHBoxLayout()
        select_button = QPushButton("انتخاب مشتری")
        select_button.setObjectName("primaryButton")
        select_button.clicked.connect(choose_customer)
        close_button = QPushButton("بازگشت")
        close_button.clicked.connect(dialog.reject)
        buttons.addWidget(select_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        fill_customer_rows()
        dialog.exec()

    def open_vehicle_picker(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("انتخاب خودرو")
        dialog.setMinimumSize(620, 430)
        layout = QVBoxLayout(dialog)
        search = configure_line_input(QLineEdit(), r"[^\x00-\x1F<>]{0,100}", 100)
        search.setPlaceholderText("جستجو بر اساس شماره پلاک، نام راننده یا تلفن")
        layout.addWidget(search)
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["شناسه", "شماره پلاک", "نام راننده", "تلفن راننده"])
        table.setColumnHidden(0, True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)
        vehicles = list_vehicles()

        def fill_vehicle_rows(query=""):
            query = query.strip().casefold()
            table.setRowCount(0)
            for vehicle in vehicles:
                values = [str(vehicle.get("id", "")), str(vehicle.get("plate") or ""),
                          str(vehicle.get("driver_name") or ""), str(vehicle.get("driver_phone") or "")]
                if query and not any(query in value.casefold() for value in values):
                    continue
                row = table.rowCount()
                table.insertRow(row)
                for col, value in enumerate(values):
                    table.setItem(row, col, QTableWidgetItem(value))
                table.item(row, 0).setData(Qt.ItemDataRole.UserRole, vehicle)

        def choose_vehicle():
            row = table.currentRow()
            if row < 0:
                return
            vehicle = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if not vehicle:
                return
            index = next((i for i in range(self.vehicle_combo.count())
                          if (self.vehicle_combo.itemData(i) or {}).get("id") == vehicle.get("id")), -1)
            if index >= 0:
                self.vehicle_combo.setCurrentIndex(index)
            self.vehicle_plate_input.setText(to_persian_digits(vehicle.get("plate") or ""))
            self.vehicle_changed()
            self.update_master_selection_label()
            dialog.accept()

        search.textChanged.connect(fill_vehicle_rows)
        table.cellDoubleClicked.connect(lambda row, col: choose_vehicle())
        buttons = QHBoxLayout()
        select_button = QPushButton("انتخاب خودرو")
        select_button.setObjectName("primaryButton")
        select_button.clicked.connect(choose_vehicle)
        close_button = QPushButton("بازگشت")
        close_button.clicked.connect(dialog.reject)
        buttons.addWidget(select_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        fill_vehicle_rows()
        dialog.exec()

    def lookup_vehicle_by_plate(self):
        plate = self.vehicle_plate_input.text().strip()
        if not plate:
            return
        vehicle = next((item for item in list_vehicles()
                        if str(item.get("plate") or "").strip().casefold() == plate.casefold()), None)
        if not vehicle:
            QMessageBox.warning(self, "شماره پلاک", "خودرویی با این شماره پلاک پیدا نشد.")
            self.vehicle_combo.setCurrentIndex(-1)
            self.vehicle_changed()
            return
        index = next((i for i in range(self.vehicle_combo.count())
                      if (self.vehicle_combo.itemData(i) or {}).get("id") == vehicle.get("id")), -1)
        if index >= 0:
            self.vehicle_combo.setCurrentIndex(index)
        self.vehicle_plate_input.setText(to_persian_digits(vehicle.get("plate") or ""))
        self.vehicle_changed()
        self.update_master_selection_label()

    def lookup_customer_by_code(self):
        code = self.customer_code_input.text().strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        if not code:
            return
        customer = next((item for item in list_customers()
                         if str(item.get("code") or "").strip().casefold() == code.casefold()), None)
        if not customer:
            QMessageBox.warning(self, "کد مشتری", "مشتری با این کد پیدا نشد.")
            self.customer_combo.setCurrentIndex(-1)
            self.update_master_selection_label()
            return
        index = next((i for i in range(self.customer_combo.count())
                      if (self.customer_combo.itemData(i) or {}).get("id") == customer.get("id")), -1)
        if index >= 0:
            self.customer_combo.setCurrentIndex(index)
        self.update_master_selection_label()
        self.product_changed()

    def build_master_tab(self, tab, kind):
        layout = QVBoxLayout(tab)
        title_map = {
            "customers": "فهرست مشتریان",
            "drivers": "فهرست رانندگان",
            "vehicles": "فهرست خودروها",
            "products": "فهرست مصالح و کالاها"
        }
        title = QLabel(title_map[kind])
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        table = QTableWidget()
        if kind == "customers":
            table.setColumnCount(8)
            table.setHorizontalHeaderLabels([
                "شناسه", "نام مشتری", "تلفن", "کد مشتری", "مقصد",
                "سقف اعتبار (ریال)", "مصرف اعتبار (ریال)", "قیمت اختصاصی"
            ])
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        elif kind == "products":
            table.setColumnCount(3)
            table.setHorizontalHeaderLabels(["شناسه", "نام مصالح", "قیمت عمومی هر تن (ریال)"])
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        elif kind == "vehicles":
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels([
                "شناسه داخلی", "شماره پلاک", "نام راننده", "موبایل راننده",
                "وزن خالی (kg)", "نوع خودرو"
            ])
            table.setColumnHidden(0, True)
        else:
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(["شناسه", "عنوان / نام", "مشخصه", "نوع خودرو"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(table)
        setattr(self, kind + "_table", table)
        buttons = QHBoxLayout()
        add_btn = QPushButton("افزودن مورد جدید")
        add_btn.clicked.connect(lambda checked=False, k=kind: self.add_master_item(k))
        buttons.addWidget(add_btn)

        if kind == "customers":
            edit_customer_btn = QPushButton("ویرایش مشتری")
            edit_customer_btn.clicked.connect(self.edit_selected_customer)
            table.cellDoubleClicked.connect(lambda row, col: self.edit_selected_customer())
            buttons.addWidget(edit_customer_btn)
            delete_customer_btn = QPushButton("حذف مشتری انتخاب‌شده")
            delete_customer_btn.clicked.connect(self.delete_selected_customer)
            buttons.addWidget(delete_customer_btn)

        if kind == "products":
            edit_product_btn = QPushButton("ویرایش مصالح انتخاب‌شده")
            edit_product_btn.clicked.connect(self.edit_selected_product)
            table.cellDoubleClicked.connect(lambda row, col: self.edit_selected_product())
            buttons.addWidget(edit_product_btn)
            specs_btn = QPushButton("مشخصات فنی مصالح انتخاب‌شده")
            specs_btn.clicked.connect(self.open_selected_product_specs)
            buttons.addWidget(specs_btn)

        if kind == "vehicles":
            edit_btn = QPushButton("ویرایش خودروی انتخاب‌شده")
            edit_btn.clicked.connect(self.edit_selected_vehicle)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            table.cellDoubleClicked.connect(lambda row, col: self.edit_selected_vehicle())
            buttons.addWidget(edit_btn)

        reload_btn = QPushButton("بازخوانی فهرست")
        reload_btn.clicked.connect(lambda checked=False, k=kind: self.refresh_master_table(k))
        buttons.addWidget(reload_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

    def build_reports_tab(self):
        layout = QVBoxLayout(self.reports_tab)
        title = QLabel("مرکز گزارشات و سوابق باسکول")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        description = QLabel(
            "گزارش‌های توزین، فروش، مشتریان، خودروها و مصالح را از اطلاعات ثبت‌شده استخراج کنید."
        )
        layout.addWidget(description)
        actions = QHBoxLayout()
        open_btn = QPushButton("باز کردن درختواره گزارشات")
        open_btn.setObjectName("primaryButton")
        open_btn.clicked.connect(self.open_reports_window)
        refresh_btn = QPushButton("به‌روزرسانی سوابق")
        refresh_btn.clicked.connect(self.refresh_reports)
        actions.addWidget(open_btn)
        actions.addWidget(refresh_btn)
        self.edit_case_button = QPushButton("ویرایش بارنامه انتخاب‌شده")
        self.edit_case_button.clicked.connect(self.enable_server_case_edit)
        self.edit_case_button.setVisible(self.workstation_role == "server")
        actions.addWidget(self.edit_case_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.report_table = QTableWidget()
        self.report_table.setColumnCount(6)
        self.report_table.setHorizontalHeaderLabels(
            ["شماره حواله", "تاریخ ثبت", "مشتری", "خودرو", "وزن خالص (kg)", "مبلغ نهایی (ریال)"]
        )
        self.report_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.report_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.report_table)

    def start_scale_connection(self):
        if not self.is_scale_station:
            return
        ports = [item["device"] for item in ScaleReader().list_ports()]
        self.scale_ports = ports or ["COM1"]
        self.toggle_scale()

    def toggle_scale(self):
        if not self.is_scale_station or (hasattr(self, "scale_worker") and self.scale_worker.isRunning()):
            return
        self.scale_worker = ScaleWorker(ports=getattr(self, "scale_ports", ["COM1"]))
        self.scale_worker.weight_changed.connect(self.set_live_weight)
        self.scale_worker.status_changed.connect(self.set_scale_status)
        self.scale_worker.start()

    def build_scale_overlay(self):
        # نمایشگر دیجیتال داخل کادر توزین ساخته می‌شود؛ پنجره شناور جداگانه نداریم.
        self.scale_overlay = None

    def set_scale_status(self, message):
        # وضعیت اتصال باسکول در پنجره نمایش داده نمی‌شود.
        self._scale_status_message = str(message)

    def set_live_weight(self, weight):
        """آخرین وزن دریافتی از پورت باسکول را بی‌درنگ در نمایشگر و فیلد وزن پر نشان می‌دهد."""
        live_weight = max(0, int(weight))
        self.current_weight = live_weight
        self.last_scale_weight_at = datetime.now()
        if getattr(self, "scale_overlay_weight", None):
            self.scale_overlay_weight.display(min(99999, live_weight))

        # فیلد وزن پر همیشه آینه وزن زنده باسکول است؛ حتی اگر خودرو هنوز انتخاب نشده
        # یا وزن فعلی از وزن خالی کمتر باشد، مقدار نمونه قبلی باقی نمی‌ماند.
        if getattr(self, "_history_mode", False):
            return
        self.gross_weight_input.setValue(live_weight)
        self.gross_weight_input.setReadOnly(True)
        tare = int(self.manual_tare.value())
        self.gross_captured_from_scale = tare > 0 and live_weight > tare
        if self.gross_captured_from_scale:
            self.set_scale_status("وزن پر از باسکول دریافت شد")
        self.update_totals()

    def clear_stale_scale_weight(self):
        """در نبود داده تازه، وزن آخر به‌عنوان وزن لحظه‌ای معتبر باقی نماند."""
        if getattr(self, "_history_mode", False):
            return
        last_reading = self.last_scale_weight_at
        if last_reading is None or (datetime.now() - last_reading).total_seconds() > 3:
            if self.current_weight != 0 or self.gross_weight_input.value() != 0:
                self.current_weight = 0
                self.last_scale_weight_at = None
                self.gross_weight_input.setValue(0)
                if getattr(self, "scale_overlay_weight", None):
                    self.scale_overlay_weight.display(0)
                self.gross_captured_from_scale = False
                self.update_totals()

    def reset_weighing(self):
        """پاک‌کردن اطلاعات فرم برای شروع بارنامه جدید، بدون قطع خواندن زنده باسکول."""
        self._set_history_mode(False)
        self.first_weight = None
        self.second_weight = None
        self.first_time = None
        self.second_time = None
        self.last_case_data = None
        self.print_button.setEnabled(False)

        # پاک‌کردن انتخاب‌های بارنامه قبلی
        for combo in (self.customer_combo, self.vehicle_combo, self.product_combo):
            combo.setCurrentIndex(-1)
        self.customer_code_input.clear()
        self.vehicle_plate_input.clear()
        self.driver_name_input.clear()
        self.driver_phone_input.clear()
        self.destination_label.setText("—")
        self.customer_name_label.setText("—")
        self._last_vehicle_id = None

        # پاک‌کردن وزن خالی و هزینه‌های بارنامه؛ درصد ارزش افزوده به‌عنوان پیش‌فرض حفظ می‌شود.
        self.manual_tare.setValue(0)
        self.tare_captured_from_scale = False
        self.gross_captured_from_scale = False
        self.freight_type.setCurrentIndex(0)
        self.freight.setValue(0)
        self.discount.setValue(0)

        # وزن پر و نمایشگر دیجیتال از آخرین نمونه تازه باسکول پیروی می‌کنند.
        if self.last_scale_weight_at and (datetime.now() - self.last_scale_weight_at).total_seconds() <= 3:
            live_weight = self.current_weight
        else:
            live_weight = 0
            self.current_weight = 0
            self.last_scale_weight_at = None
        self.gross_weight_input.setValue(live_weight)
        self.gross_weight_input.setReadOnly(True)
        if getattr(self, "scale_overlay_weight", None):
            self.scale_overlay_weight.display(min(99999, live_weight))
        self.net_value.setText("—")
        self.update_master_selection_label()
        self.customer_changed()
        self.update_totals()

    def weighing_values(self):
        tare = int(self.manual_tare.value())
        gross = int(self.gross_weight_input.value())
        if tare <= 0 or gross <= tare:
            return None
        return gross, tare, gross - tare

    def update_totals(self):
        # سیگنال‌های ورودی ممکن است هنگام ساخت فرم، پیش از ایجاد مبلغ کل اجرا شوند.
        if not hasattr(self, "total_value"):
            return
        # در حالت مشاهده بارنامه‌های قبلی، محاسبات فرم نباید مبلغ ذخیره‌شده را بازنویسی کند.
        if getattr(self, "_history_mode", False):
            return
        values = self.weighing_values()
        net = values[2] if values else 0
        if values:
            self.net_value.setText(to_persian_digits("{:,}".format(values[2])))
        else:
            self.net_value.setText("—")
        base = (net / 1000.0) * self.unit_price.value()
        vat = base * self.vat_rate.value() / 100.0
        goods_total = max(0, base + vat)
        self.goods_amount_with_vat.setValue(max(0, vat))
        total = goods_total + self.freight.value() - self.discount.value()
        self.total_value.setText(to_persian_digits("{:,.0f}".format(max(0, total))))

    def selected_record(self, combo):
        return combo.currentData()

    def product_changed(self):
        product = self.selected_record(self.product_combo)
        customer = self.selected_record(self.customer_combo)
        if not product:
            self.unit_price.setValue(0)
            return

        customer_price = get_customer_price(customer["id"], product["id"]) if customer else None
        self.unit_price.blockSignals(True)
        if customer_price and int(customer_price.get("is_active", 0)) == 1:
            self.unit_price.setValue(float(customer_price.get("unit_price") or 0))
        else:
            self.unit_price.setValue(float(product.get("default_price") or 0))
        self.unit_price.blockSignals(False)
        self.update_totals()

    def edit_customer_price(self):
        customer = self.selected_record(self.customer_combo)
        product = self.selected_record(self.product_combo)
        if not customer or not product:
            QMessageBox.warning(self, "قیمت اختصاصی", "ابتدا مشتری و کالا را انتخاب کنید.")
            return

        current = get_customer_price(customer["id"], product["id"])
        default_value = float(current.get("unit_price") if current else self.unit_price.value())
        price_dialog = QInputDialog(self)
        price_dialog.setWindowTitle("قیمت اختصاصی مشتری")
        price_dialog.setLabelText(
            "قیمت هر تن برای {} - {} (ریال):".format(
                customer.get("name", ""), product.get("name", "")
            )
        )
        price_dialog.setInputMode(QInputDialog.InputMode.DoubleInput)
        price_dialog.setDoubleRange(0, 999999999999999)
        price_dialog.setDoubleDecimals(0)
        price_dialog.setDoubleStep(1000)
        price_dialog.setDoubleValue(default_value)
        price_control = price_dialog.findChild(QDoubleSpinBox)
        if price_control is not None:
            configure_money_input(price_control)
        accepted = price_dialog.exec() == QDialog.DialogCode.Accepted
        price = price_dialog.doubleValue()
        if not accepted:
            return

        custom_name, accepted = get_validated_text(
            self, "نام اختصاصی مصالح", "نام نمایشی اختصاصی (اختیاری):",
            r"[\p{L}\p{M}\p{N} ،,()./_-]{0,80}", 80,
            (current or {}).get("custom_product_name", "")
        )
        if not accepted:
            return

        try:
            set_customer_price(
                customer["id"], product["id"], price,
                is_active=True, custom_product_name=custom_name
            )
            self.product_changed()
            QMessageBox.information(
                self, "قیمت اختصاصی",
                "قیمت اختصاصی ذخیره شد و در همگام‌سازی بعدی به رایانه دیگر منتقل می‌شود."
            )
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره قیمت", str(exc))

    def customer_changed(self):
        customer = self.selected_record(self.customer_combo)
        self.destination_label.setText(str((customer or {}).get("destination") or "—"))

    def vehicle_changed(self):
        vehicle = self.selected_record(self.vehicle_combo)
        self.vehicle_plate_input.setText(to_persian_digits((vehicle or {}).get("plate") or ""))
        if getattr(self, "_history_mode", False):
            return
        vehicle_id = (vehicle or {}).get("id")
        if vehicle and vehicle_id != getattr(self, "_last_vehicle_id", None):
            self._last_vehicle_id = vehicle_id
            saved_tare = int(float(vehicle.get("current_tare_weight") or 0))
            self.tare_captured_from_scale = saved_tare > 0
            self.gross_captured_from_scale = False
            self.manual_tare.setValue(saved_tare)
            live_weight = (
                self.current_weight
                if self.last_scale_weight_at and (datetime.now() - self.last_scale_weight_at).total_seconds() <= 3
                else 0
            )
            self.gross_weight_input.setValue(live_weight)
            self.gross_weight_input.setReadOnly(True)
            self.driver_name_input.setText(str(vehicle.get("driver_name") or ""))
            self.driver_phone_input.setText(to_persian_digits(vehicle.get("driver_phone") or ""))
        elif vehicle:
            refreshed_tare = int(float(vehicle.get("current_tare_weight") or 0))
            if refreshed_tare != int(self.manual_tare.value()):
                self.manual_tare.setValue(refreshed_tare)
        elif not vehicle:
            self._last_vehicle_id = None
            self.vehicle_plate_input.clear()
            self.manual_tare.setValue(0)
            self.gross_weight_input.setValue(0)
            self.gross_captured_from_scale = False

    def save_invoice(self):
        if self.workstation_role == "server" and not getattr(self, "_editing_case_uuid", None):
            QMessageBox.warning(self, "دسترسی غیرمجاز", "صدور بارنامه جدید فقط از رایانه باسکول مجاز است.")
            return
        customer = self.selected_record(self.customer_combo)
        driver = {"id": None, "name": self.driver_name_input.text().strip(), "phone": self.driver_phone_input.text().strip(), "national_id": ""}
        vehicle = dict(self.selected_record(self.vehicle_combo) or {})
        product = self.selected_record(self.product_combo)
        values = self.weighing_values()
        vehicle["destination"] = str((customer or {}).get("destination") or "").strip()

        if not customer or not vehicle or not product or not driver["name"]:
            QMessageBox.warning(self, "اطلاعات ناقص", "مشتری، نام راننده، خودرو و مصالح را تکمیل کنید.")
            return
        if not re.fullmatch(r"[\d۰-۹]{11}", driver["phone"]):
            QMessageBox.warning(self, "اطلاعات راننده", "شماره تلفن باید دقیقاً ۱۱ رقم باشد.")
            self.driver_phone_input.setFocus()
            return
        tare = int(self.manual_tare.value())
        if tare <= 0:
            QMessageBox.warning(
                self, "وزن خالی خودرو ثبت نشده",
                "ابتدا در صفحه خودروها وزن خالی این خودرو را ثبت کنید؛ وزن خالی در فرم توزین قابل ورود دستی نیست."
            )
            self.tabs.setCurrentWidget(self.vehicles_tab)
            return
        if self.is_scale_station and (
            self.last_scale_weight_at is None
            or (datetime.now() - self.last_scale_weight_at).total_seconds() > 3
        ):
            QMessageBox.warning(
                self, "دریافت وزن باسکول",
                "در سه ثانیه اخیر داده تازه‌ای از باسکول دریافت نشده است. اتصال باسکول و قرارگیری خودرو روی آن را بررسی کنید."
            )
            return
        gross = int(self.gross_weight_input.value())
        if gross <= tare:
            QMessageBox.warning(
                self, "وزن پر دریافت نشده",
                "وزن پر فقط باید از ورودی باسکول دریافت شود. خودرو را روی باسکول قرار دهید و پس از نمایش وزن معتبر دوباره ثبت کنید."
            )
            return
        net = gross - tare
        if net <= 0:
            QMessageBox.warning(self, "وزن نامعتبر", "وزن پر باید بیشتر از وزن خالی باشد.")
            return
        self.first_weight, self.second_weight = gross, tare
        weighing = {
            "first_weight_kg": gross,
            "second_weight_kg": tare,
            "gross_weight_kg": gross,
            "tare_weight_kg": tare,
            "net_weight_kg": net,
            "first_weight_time": self.first_time,
            "second_weight_time": self.second_time or datetime.now().isoformat(timespec="seconds")
        }
        product_for_sale = dict(product)
        selected_unit_price = float(self.unit_price.value())
        if selected_unit_price <= 0:
            QMessageBox.warning(
                self, "قیمت مصالح تعریف نشده",
                "برای این مصالح ابتدا قیمت عمومی یا قیمت اختصاصی مشتری را در بخش مصالح ثبت کنید."
            )
            return
        product_for_sale["default_price"] = str(selected_unit_price)

        customer_price_record = get_customer_price(customer["id"], product["id"])
        customer_price_for_sale = None

        if customer_price_record and int(customer_price_record.get("is_active", 0)) == 1:
            customer_price_for_sale = {
                "price": customer_price_record.get("unit_price"),
                "is_active": 1
            }
            custom_name = str(customer_price_record.get("custom_product_name") or "").strip()
            if custom_name:
                product_for_sale["name"] = custom_name
        try:
            case_data = build_sale_case(
                weighing_result=weighing,
                customer=customer,
                driver=driver,
                vehicle=vehicle,
                product=product_for_sale,
                customer_price=customer_price_for_sale,
                vat_rate=self.vat_rate.value(),
                price_includes_vat=False,
                sale_type=self.sale_type.currentData(),
                description="کد مشتری: {} | حمل: {} | مقصد: {}".format(
                    customer.get("code", ""),
                    self.freight_type.currentText(),
                    self.destination_label.text().strip()
                )
            )
            selected_date = self.app_date_input.date().toString("yyyy-MM-dd")
            case_data["case_date"] = "{}T{}".format(
                selected_date, datetime.now().strftime("%H:%M:%S")
            )
            case_data["case_date_jalali"] = self.app_date_input.text().strip()
            case_data["sale"]["freight_amount"] = self.freight.value()
            case_data["sale"]["discount_amount"] = self.discount.value()
            case_data["sale"]["goods_amount_with_vat"] = (
                case_data["sale"].get("amount_without_vat", 0) + case_data["sale"].get("vat_amount", 0)
            )
            case_data["sale"]["freight_type"] = self.freight_type.currentText()
            case_data["sale"]["invoice_type"] = "عادی"
            case_data["sale"]["vat_rate"] = self.vat_rate.value()
            case_data["sale"]["total_amount"] = max(
                0,
                case_data["sale"].get("amount_without_vat", 0)
                + case_data["sale"].get("vat_amount", 0) + self.freight.value() - self.discount.value()
            )
            case_data["customer"]["destination"] = self.destination_label.text().strip()
            case_data["invoice_inputs"] = {
                "customer_code": customer.get("code", ""),
                "customer_name": customer.get("name", ""),
                "customer_id": customer.get("id"),
                "driver_name": driver["name"],
                "driver_phone": driver["phone"],
                "vehicle_id": vehicle.get("id"),
                "vehicle_plate": vehicle.get("plate", ""),
                "destination": self.destination_label.text().strip(),
                "invoice_type": "عادی",
                "sale_type": self.sale_type.currentData(),
                "product_id": product.get("id"),
                "product_name": product_for_sale.get("name", ""),
                "gross_weight_kg": gross,
                "tare_weight_kg": tare,
                "net_weight_kg": net,
                "unit_price_rial_per_ton": selected_unit_price,
                "vat_amount_rial": case_data["sale"].get("vat_amount", 0),
                "vat_rate_percent": self.vat_rate.value(),
                "freight_type": self.freight_type.currentText(),
                "freight_amount_rial": self.freight.value(),
                "discount_amount_rial": self.discount.value(),
                "total_amount_rial": case_data["sale"]["total_amount"],
                "currency": "ریال"
            }
            set_setting("vat_percent", self.vat_rate.value())

            # کنترل سقف اعتبار فقط برای فروش اعتباری؛ تمام بارنامه‌های همین رایانه محاسبه می‌شوند.
            if case_data["sale"].get("sale_type") == "credit" and not (
                self.workstation_role == "server" and getattr(self, "_editing_case_uuid", None)
            ):
                credit_status = self.customer_credit_status(customer)
                limit_amount = float(credit_status["limit"])
                used_amount = float(credit_status["used"])
                invoice_amount = float(case_data["sale"].get("total_amount") or 0)
                projected_amount = used_amount + invoice_amount
                if projected_amount >= limit_amount:
                    remaining = limit_amount - used_amount
                    message = to_persian_digits((
                        "اعتبار قابل استفاده مشتری کافی نیست یا به پایان رسیده است.\n"
                        "در صورت تأیید کاربر، بارنامه صادر و مانده اعتبار منفی ثبت می‌شود.\n\n"
                        "مشتری: {name}\n"
                        "مصالح: {product}\n"
                        "مبلغ این بارنامه: {invoice:,.0f} ریال\n"
                        "اعتبار تعیین‌شده: {limit:,.0f} ریال\n"
                        "مصرف قبلی اعتبار: {used:,.0f} ریال\n"
                        "مانده قبل از این بارنامه: {remaining:,.0f} ریال\n"
                        "مصرف اعتبار پس از این بارنامه: {projected:,.0f} ریال\n\n"
                        "بارنامه صادر شود؟"
                    ).format(
                        name=customer.get("name", ""),
                        product=product_for_sale.get("name", ""),
                        invoice=invoice_amount, limit=limit_amount,
                        used=used_amount, remaining=remaining,
                        projected=projected_amount
                    ))
                    answer = QMessageBox.warning(
                        self, "هشدار سقف اعتبار مشتری", message,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        return
                    case_data["credit_override"] = {
                        "approved": True,
                        "approved_at": datetime.now().isoformat(timespec="seconds"),
                        "limit_amount": limit_amount,
                        "used_before": used_amount,
                        "projected_used": projected_amount,
                        "approved_by": "اپراتور باسکول"
                    }

            if self.workstation_role == "server":
                # اصلاح بارنامه فقط با PUT و UUID موجود انجام می‌شود؛
                # هیچ INSERT یا شماره بارنامه تازه‌ای در رایانه سرور رخ نمی‌دهد.
                original = self.last_case_data or {}
                original_product = original.get("product") or {}
                new_product = case_data.get("product") or {}
                old_product_id = str(original_product.get("id") or "").strip()
                new_product_id = str(new_product.get("id") or "").strip()
                old_product_name = str(original_product.get("name") or "").strip()
                new_product_name = str(new_product.get("name") or "").strip()
                if (
                    (old_product_id and old_product_id != new_product_id)
                    or (old_product_name and old_product_name.casefold() != new_product_name.casefold())
                ):
                    QMessageBox.warning(
                        self, "تغییر مصالح مجاز نیست",
                        "مصالح بارنامه پس از صدور قابل تغییر نیست. برای مصالح متفاوت باید بارنامه جدید صادر شود."
                    )
                    return
                case_uuid = self._editing_case_uuid
                case_data["case_uuid"] = case_uuid
                case_data["case_number"] = self._editing_case_number or original.get("case_number")
                case_data["created_at"] = original.get("created_at") or case_data.get("created_at")
                if original.get("credit_override"):
                    case_data["credit_override"] = original["credit_override"]
                response = requests.put(
                    "http://127.0.0.1:5000/api/cases/{}".format(case_uuid),
                    json=case_data, timeout=10
                )
                response.raise_for_status()
                result = response.json()
                if not result.get("success"):
                    raise ValueError(result.get("message", "ذخیره اصلاحات بارنامه ناموفق بود."))
                self.last_case_data = case_data
                self._editing_case_uuid = None
                self._editing_case_number = None
                self._set_history_mode(True)
                self.save_button.setText("💾 ثبت و ذخیره فاکتور")
                self.master_selection_label.setText(to_persian_digits("اصلاح بارنامه با همان شناسه ذخیره شد: {}".format(case_data["case_number"])))
                QMessageBox.information(self, "اصلاح بارنامه", to_persian_digits("اطلاعات بارنامه {} با همان شناسه قبلی به‌روزرسانی شد.".format(case_data["case_number"])))
                self.refresh_reports()
                self.navigate_invoice(0)
            else:
                result = save_sale_case(case_data)
                case_data["case_number"] = result["case_number"]
                self.last_case_data = case_data
                self.print_button.setEnabled(True)
                QMessageBox.information(
                    self, "ثبت فاکتور",
                    to_persian_digits("فاکتور با موفقیت در این رایانه ذخیره شد.\nشماره حواله: {}".format(result["case_number"]))
                )
                self.ask_print_mode_and_print(case_data)
                self.reset_weighing()
                self.refresh_reports()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ثبت فاکتور", str(exc))

    def render_preview_layout(self, case_data, include_prices=True):
        """پر کردن قالب سه‌نسخه‌ای HTML با اطلاعات بارنامه (نسخه اصلاح‌شده)."""
        init_settings()
        page_path = resource_path("preview_print_layout.html")
        if not os.path.isfile(page_path):
            raise FileNotFoundError("فایل preview_print_layout.html در بسته برنامه پیدا نشد.")

        with open(page_path, "r", encoding="utf-8") as handle:
            template = handle.read()

        logo_svg_path = resource_path("INSO.svg")
        with open(logo_svg_path, "rb") as logo_file:
            logo_svg_data = logo_file.read()
        # Use the same Qt SVG renderer and alpha-aware crop as the weighbridge app.
        from PyQt6.QtSvg import QSvgRenderer
        svg_renderer = QSvgRenderer(QByteArray(logo_svg_data))
        if not svg_renderer.isValid():
            raise ValueError("فایل برداری INSO.svg معتبر یا قابل خواندن نیست.")
        logo_image = QImage(512, 512, QImage.Format.Format_ARGB32)
        logo_image.fill(Qt.GlobalColor.transparent)
        svg_painter = QPainter(logo_image)
        svg_renderer.render(svg_painter)
        svg_painter.end()
        if logo_image.isNull():
            raise ValueError("تبدیل نشان استاندارد از SVG به PNG ناموفق بود.")
        left, top = logo_image.width(), logo_image.height()
        right = bottom = -1
        for y in range(logo_image.height()):
            for x in range(logo_image.width()):
                pixel = logo_image.pixelColor(x, y)
                if pixel.alpha() > 8 and min(pixel.red(), pixel.green(), pixel.blue()) < 245:
                    left, top = min(left, x), min(top, y)
                    right, bottom = max(right, x), max(bottom, y)
        if right >= left and bottom >= top:
            mark_width = right - left + 1
            mark_height = bottom - top + 1
            pad = max(4, int(max(mark_width, mark_height) * 0.035))
            crop = logo_image.copy(
                max(0, left - pad), max(0, top - pad),
                min(logo_image.width(), right + pad + 1) - max(0, left - pad),
                min(logo_image.height(), bottom + pad + 1) - max(0, top - pad),
            )
            image_bytes = QByteArray()
            image_buffer = QBuffer(image_bytes)
            image_buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            crop.save(image_buffer, "PNG")
            image_buffer.close()
            logo_png = bytes(image_bytes)
        else:
            image_bytes = QByteArray()
            image_buffer = QBuffer(image_bytes)
            image_buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            logo_image.save(image_buffer, "PNG")
            image_buffer.close()
            logo_png = bytes(image_bytes)
        import base64
        logo_data_uri = "data:image/png;base64," + base64.b64encode(logo_png).decode("ascii")
        image_tag = '<img src="{}" width="68" height="68" alt="نشان سازمان ملی استاندارد" style="width:18mm;height:18mm;max-width:18mm;max-height:18mm;margin:0;padding:0;border:0;" />'.format(logo_data_uri)
        template, logo_replacements = re.subn(
            r'<img\b(?=[^>]*\bsrc="INSO\.svg")[^>]*>',
            lambda _match: image_tag,
            template,
            count=3,
        )
        if logo_replacements != 3:
            raise ValueError(
                "قالب چاپ باید دقیقاً سه تصویر نشان استاندارد داشته باشد؛ {} مورد جایگزین شد.".format(
                    logo_replacements
                )
            )

        customer = case_data.get("customer", {}) or {}
        driver = case_data.get("driver", {}) or {}
        vehicle = case_data.get("vehicle", {}) or {}
        product = case_data.get("product", {}) or {}
        weighing = case_data.get("weighing", {}) or {}
        sale = case_data.get("sale", {}) or {}

        def fa_digits(value):
            return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

        def gregorian_to_jalali(year, month, day):
            g_days = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
            gy, gm, gd = int(year) - 1600, int(month), int(day)
            gy2 = gy + 1 if gm > 2 else gy
            day_no = (365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100
                      + (gy2 + 399) // 400 - 80 + gd + g_days[gm - 1])
            jy = 979 + 33 * (day_no // 12053)
            day_no %= 12053
            jy += 4 * (day_no // 1461)
            day_no %= 1461
            if day_no >= 366:
                jy += (day_no - 1) // 365
                day_no = (day_no - 1) % 365
            if day_no < 186:
                jm = 1 + day_no // 31
                jd = 1 + day_no % 31
            else:
                jm = 7 + (day_no - 186) // 30
                jd = 1 + (day_no - 186) % 30
            return jy, jm, jd

        def number(value):
            try:
                return fa_digits("{:,.0f}".format(float(value or 0)).replace(",", "٬"))
            except (TypeError, ValueError):
                return fa_digits(value or "۰")

        case_date = case_data.get("case_date") or case_data.get("created_at") or ""
        try:
            created = datetime.fromisoformat(str(case_date).replace("Z", "+00:00"))
            jy, jm, jd = gregorian_to_jalali(created.year, created.month, created.day)
            date_text = "{:04d}/{:02d}/{:02d}".format(jy, jm, jd)
            time_text = created.strftime("%H:%M:%S")
        except (TypeError, ValueError):
            current = datetime.now()
            jy, jm, jd = gregorian_to_jalali(current.year, current.month, current.day)
            date_text = "{:04d}/{:02d}/{:02d}".format(jy, jm, jd)
            time_text = current.strftime("%H:%M:%S")

        description = str(sale.get("description", "") or "")
        technical_lines = [
            line.strip() for line in str(product.get("technical_details", "") or "").splitlines()
            if line.strip()
        ]
        # مدول نرمی و درصد رطوبت در یک سطر کنار هم چاپ شوند.
        fineness_line = next((line for line in technical_lines if "مدول نرمی" in line), "")
        moisture_line = next((line for line in technical_lines if "درصد رطوبت" in line or "رطوبت" in line), "")
        if fineness_line and moisture_line and fineness_line != moisture_line:
            technical_lines = [line for line in technical_lines if line not in (fineness_line, moisture_line)]
            technical_lines.insert(0, fineness_line.rstrip(" ؛،|") + "  |  " + moisture_line.lstrip(" ؛،|"))
        # نشانه‌گذاری یکدست: دونقطه بلافاصله پس از عنوان و یک فاصله پس از آن.
        normalized_lines = []
        for line in technical_lines:
            line = line.strip()
            # اگر دونقطه قبل از عنوان آمده باشد، آن را به انتهای عنوان منتقل کن.
            line = re.sub(
                r"^\s*[:：]\s*(مدول\s*نرمی(?:\s*مبنا)?)\s*[:：]?\s*",
                r"\1: ", line
            )
            line = re.sub(
                r"(درصد\s*رطوبت(?:\s*موجود)?)\s*[|؛،]?\s*[:：]?\s*",
                r"\1: ", line
            )
            line = re.sub(r"\s*[:：]\s*", ": ", line)
            line = re.sub(r"\s*\|\s*", "  |  ", line)
            line = fa_digits(line.strip())
            normalized_lines.append(line)
        technical_lines = normalized_lines[:4]
        # چهار ردیف ثابت برای مشخصات فنی؛ در صورت کم بودن داده، ردیف خالی حفظ می‌شود.
        technical_lines.extend([""] * (4 - len(technical_lines)))
        def technical_line_html(line):
            if not line:
                return '<p class="spec-line" align="right" dir="rtl">&nbsp;</p>'
            segments = re.split(r"(\s+\|\s+)", line)
            rendered = []
            for segment in segments:
                if re.fullmatch(r"\s+\|\s+", segment):
                    rendered.append('<span dir="ltr" style="unicode-bidi:isolate"> | </span>')
                    continue
                if ":" in segment or "：" in segment:
                    label, value = re.split(r"[:：]", segment, maxsplit=1)
                    rendered.append(
                        '<span dir="rtl" style="unicode-bidi:isolate">{}</span>'
                        '<span dir="ltr" style="unicode-bidi:isolate"> {}</span>'.format(
                            html_lib.escape(label.strip()) + ":",
                            html_lib.escape(value.strip())
                        )
                    )
                else:
                    rendered.append('<span dir="rtl" style="unicode-bidi:isolate">{}</span>'.format(html_lib.escape(segment.strip())))
            edge_style = (
                ' style="width:100%;margin:0;padding:0 1mm 0 0;'
                'text-align:right;direction:rtl;unicode-bidi:plaintext"'
                if ("مدول نرمی" in line or "درصد رطوبت" in line or "رطوبت" in line)
                else ""
            )
            return '<p class="spec-line" align="right" dir="rtl"{}>{}</p>'.format(
                edge_style, "".join(rendered)
            )

        technical_html = "".join(technical_line_html(line) for line in technical_lines)
        destination = str(customer.get("destination") or vehicle.get("destination") or "").strip()
        if not destination:
            for part in description.split("|"):
                if "مقصد:" in part:
                    destination = part.split("مقصد:", 1)[1].strip()

        raw_case = str(case_data.get("case_number", "") or "").strip()
        # شماره چاپی فقط یک عدد ترتیبی است؛ واحد/توضیح کنار عدد یا جداکننده‌ها
        # نباید به شماره بچسبند و رشته تاریخ‌وساعت نیز نباید به یک عدد بلند تبدیل شود.
        number_match = re.search(r"[0-9۰-۹]+", raw_case)
        raw_sequence = number_match.group(0) if number_match else "1"
        case_number_fa = fa_digits(raw_sequence)

        values = {
            "case_number": case_number_fa,
            "date": fa_digits(date_text),
            "time": fa_digits(time_text),
            "company_phone": fa_digits(get_setting("company_phone", "")),
            "operator": "الیاسی",
            "customer": fa_digits(customer.get("name", "")),
            "plate": fa_digits(vehicle.get("plate", "")),
            "sale_type": "نقدی" if sale.get("sale_type") == "cash" else "اعتباری",
            "driver": fa_digits(driver.get("name", "")),
            "driver_phone": fa_digits(driver.get("phone", "")),
            "destination": fa_digits(destination),
            "product": fa_digits(product.get("name", "")),
            "gross": number(weighing.get("gross_weight_kg", 0)),
            "tare": number(weighing.get("tare_weight_kg", 0)),
            "net": number(weighing.get("net_weight_kg", 0)),
            "unit_price": number(sale.get("unit_price", 0)),
            "amount": number(sale.get("amount_without_vat", 0)),
            "vat": number(sale.get("vat_amount", 0)),
            "weighing_fee": number(sale.get("weighing_fee", 0)),
            "freight": number(sale.get("freight_amount", 0)),
            "total": number(sale.get("total_amount", 0)),
        }

        # Apply every field to the complete three-copy document. Avoid splitting
        # nested ticket DIVs with a non-greedy regex: that can stop inside the
        # header and leave the final copy with unresolved placeholders.
        replacements = {
            "@@CASE@@": values["case_number"],
            "۱۴۰۵/۰۹/۱۵": values["date"],
            "۰۸:۳۵:۲۰": values["time"],
            "۰۸۱-۳۲۵۰۰۰۰۰": values["company_phone"],
            "نام مشتری": values["customer"],
            "۱۸ ۳۴ پ ۵۴۳": values["plate"],
            "{{DRIVER_NAME}}": values["driver"],
            "۰۹۱۲۱۲۳۴۵۶۷": values["driver_phone"],
            "نقدی": values["sale_type"],
            "محل تخلیه بار": values["destination"],
            "شن کوهی بادامی": values["product"],
            "۴۸٬۵۰۰": values["gross"],
            "۱۵٬۲۰۰": values["tare"],
            "۳۳٬۳۰۰": values["net"],
            "کاربر باسکول: الیاسی": "کاربر باسکول: " + values["operator"],
        }
        for placeholder, value in replacements.items():
            template = template.replace(placeholder, html_lib.escape(str(value)))

        price_replacements = {
            "۱٬۲۰۰٬۰۰۰": values["unit_price"],
            "۳۹٬۹۶۰٬۰۰۰": values["amount"],
            "۳٬۹۹۶٬۰۰۰": values["vat"],
            "۱۰۰٬۰۰۰": values["weighing_fee"],
            "۴۴٬۰۵۶٬۰۰۰": values["total"],
        }
        if include_prices:
            for placeholder, value in price_replacements.items():
                template = template.replace(placeholder, html_lib.escape(str(value)))
            template = re.sub(
                r'(<td class="value"[^>]*>)۰(</td><td class="label"[^>]*>هزینه حمل:?</td>)',
                lambda match: match.group(1) + html_lib.escape(str(values["freight"])) + match.group(2),
                template,
            )
        else:
            for placeholder in price_replacements:
                template = template.replace(placeholder, "")
            template = re.sub(
                r'(<td class="value"[^>]*>)۰(</td><td class="label"[^>]*>هزینه حمل:?</td>)',
                lambda match: match.group(1) + "" + match.group(2),
                template,
            )

        template = template.replace("<!--TECHNICAL_DETAILS-->", technical_html)

        if not include_prices:
            template = template.replace("<body>", '<body class="without-prices">')
            no_price_css = """
.without-prices .goods .unit,
.without-prices .goods .amount,
.without-prices .financial-area {display:none!important}
.without-prices .notes-area {width:100%!important}
"""
            template = template.replace("</style>", no_price_css + "\n</style>")

        return template
    def _print_html_directly(self, html):
        """چاپ بارنامه با همان موتور Chromium که پیش‌نمایش ویرایشگر را نمایش می‌دهد."""
        try:
            asset_path = resource_path("INSO.svg")
            result = print_html_to_printer(self, str(html or ""), asset_path)
            logging.info("Three-copy ticket submitted using Chromium print engine")
            return result
        except Exception as exc:
            logging.exception("Chromium ticket printing failed")
            QMessageBox.warning(
                self,
                "چاپ",
                "ارسال بارنامه به چاپگر پیش‌فرض ویندوز ناموفق بود. "
                "برنامه باز می‌ماند. جزئیات خطا در گزارش برنامه ثبت شد.\\n{}".format(exc)
            )
            return False

    def open_print_sheet(self):
        """باز کردن ویرایشگر آزاد چیدمان سه نسخه بارنامه."""
        case_data = getattr(self, "last_case_data", None)
        if not case_data:
            QMessageBox.information(self, "ویرایش چیدمان", "ابتدا یک بارنامه را ثبت یا از فهرست بارنامه‌های قبلی انتخاب کنید.")
            return
        try:
            open_print_layout_editor(
                self,
                self.render_preview_layout(case_data),
                resource_path("INSO.svg")
            )
        except Exception as exc:
            logging.exception("Print layout editor failed")
            QMessageBox.critical(self, "خطا در ویرایش چیدمان", str(exc))

    def ask_print_mode_and_print(self, case_data):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("چاپ بارنامه سه‌نسخه‌ای")
        dialog.setText("نوع چاپ بارنامه را انتخاب کنید:")
        dialog.setIcon(QMessageBox.Icon.Question)
        with_prices = dialog.addButton("چاپ با قیمت", QMessageBox.ButtonRole.AcceptRole)
        without_prices = dialog.addButton("چاپ بدون قیمت", QMessageBox.ButtonRole.ActionRole)
        dialog.addButton("انصراف", QMessageBox.ButtonRole.RejectRole)
        dialog.exec()
        selected = dialog.clickedButton()
        if selected not in (with_prices, without_prices):
            return
        self.print_case_to_default_printer(case_data, include_prices=(selected == with_prices))

    def print_case_to_default_printer(self, case_data, include_prices=True):
        """ارسال مستقیم سه نسخه بارنامه به پرینتر پیش‌فرض، بدون نمایش مرورگر."""
        try:
            html = self.render_preview_layout(case_data, include_prices=include_prices)
            self._print_html_directly(html)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در چاپ بارنامه", str(exc))
    def print_last_invoice(self):
        case_data = getattr(self, "last_case_data", None)
        if not case_data:
            QMessageBox.information(self, "چاپ بارنامه", "ابتدا یک بارنامه را ثبت یا از فهرست بارنامه‌های قبلی انتخاب کنید.")
            return
        self.ask_print_mode_and_print(case_data)

    def refresh_all(self):
        self.load_combos()
        for kind in ("customers", "vehicles", "products"):
            self.refresh_master_table(kind)
        self.refresh_reports()

    def refresh_master_views(self):
        """به‌روزرسانی نمای اطلاعات پایه پس از همگام‌سازی پس‌زمینه."""
        # بازخوانی دوره‌ای اطلاعات پایه نباید مقادیر بارنامه در حال مشاهده را تغییر دهد.
        if getattr(self, "_history_mode", False):
            return
        self.load_combos()
        for kind in ("customers", "vehicles", "products"):
            self.refresh_master_table(kind)
        if self.tabs.currentWidget() == self.reports_tab:
            self.refresh_reports()

    def load_combos(self):
        datasets = [
            (self.customer_combo, list_customers()),
            (self.vehicle_combo, list_vehicles()),
            (self.product_combo, list_products())
        ]
        for combo, rows in datasets:
            old = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for row in rows:
                label = row.get("name") or row.get("plate") or ""
                if row.get("plate"):
                    label = to_persian_digits(row["plate"])
                combo.addItem(label, row)
            combo.setCurrentIndex(0 if combo is self.product_combo and combo.count() else -1)
            if old:
                for index in range(combo.count()):
                    data = combo.itemData(index)
                    if data and data.get("id") == old.get("id"):
                        combo.setCurrentIndex(index)
                        break
            combo.blockSignals(False)
        customer_codes = sorted(set(
            to_persian_digits(item.get("code") or "").strip()
            for item in list_customers() if str(item.get("code") or "").strip()
        ))
        self.customer_code_completer = QCompleter(customer_codes, self)
        self.customer_code_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.customer_code_input.setCompleter(self.customer_code_completer)
        self.customer_code_completer.activated[str].connect(
            lambda code: (self.customer_code_input.setText(to_persian_digits(code)), self.lookup_customer_by_code())
        )
        self.product_changed()
        self.vehicle_changed()
        self.customer_changed()
        self.update_sale_type_for_customer()
        self.update_master_selection_label()

    def update_sale_type_for_customer(self):
        customer = self.selected_record(self.customer_combo) or {}
        credit_enabled = bool(int(customer.get("credit_enabled") or 0))
        self.sale_type.blockSignals(True)
        self.sale_type.clear()
        if credit_enabled:
            self.sale_type.addItem("اعتباری", "credit")
        else:
            self.sale_type.addItem("نقدی", "cash")
        self.sale_type.setCurrentIndex(0)
        self.sale_type.setVisible(False)
        self.sale_type.setEnabled(False)
        self.sale_type_display.setText(self.sale_type.currentText() or "—")
        self.sale_type_display.setVisible(True)
        self.sale_type.blockSignals(False)

    def update_master_selection_label(self):
        customer = self.selected_record(self.customer_combo)
        vehicle = self.selected_record(self.vehicle_combo)
        customer_name = str((customer or {}).get("name") or "—")
        self.master_selection_label.setText("مشتری: {}".format(customer_name))
        self.customer_name_label.setText(customer_name)
        self.customer_code_input.setText(to_persian_digits((customer or {}).get("code") or ""))
        vehicle = self.selected_record(self.vehicle_combo) or {}
        self.vehicle_plate_input.setText(to_persian_digits(vehicle.get("plate") or ""))


    def customer_credit_status(self, customer):
        """محاسبه اعتبار مصرف‌شده از بارنامه‌های اعتباری ذخیره‌شده روی همین رایانه."""
        customer_id = str((customer or {}).get("id") or "")
        limit_amount = float((customer or {}).get("credit_limit") or 0)
        used_amount = 0.0
        connection = get_connection()
        try:
                rows = connection.execute(
                "SELECT case_uuid, payload_json FROM local_cases"
            ).fetchall()
        finally:
            connection.close()
        # داده محلی اولویت دارد؛ نسخه تبدیل‌شده به ریال جای نسخه قدیمی سرور را می‌گیرد.
        cases = [dict(row) for row in rows]
        if self.workstation_role == "server" or is_sync_enabled():
            try:
                server_url = "http://127.0.0.1:5000" if self.workstation_role == "server" else get_server_url()
                response = requests.get(server_url + "/api/cases?limit=500", timeout=3)
                response.raise_for_status()
                remote = response.json().get("cases", [])
                cases.extend(remote)
            except Exception:
                pass
        known = set()
        for row in cases:
            identity = row.get("case_uuid")
            if identity and identity in known:
                continue
            if identity:
                known.add(identity)
            try:
                payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
                sale = payload.get("sale") or {}
                case_customer = payload.get("customer") or {}
                matches_customer = (
                    str(case_customer.get("id") or "") == customer_id
                    or str(case_customer.get("code") or "") == str((customer or {}).get("code") or "")
                )
                if matches_customer and sale.get("sale_type") == "credit":
                    used_amount += float(sale.get("total_amount") or 0)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
        return {
            "limit": limit_amount,
            "used": used_amount,
            "remaining": limit_amount - used_amount
        }

    def delete_selected_customer(self):
        table = self.customers_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "حذف مشتری", "ابتدا مشتری موردنظر را انتخاب کنید.")
            return
        customer_id = int(table.item(row, 0).text())
        customer = next((item for item in list_customers() if int(item.get("id", 0)) == customer_id), None)
        if not customer:
            QMessageBox.warning(self, "حذف مشتری", "اطلاعات مشتری پیدا نشد.")
            return
        answer = QMessageBox.question(
            self, "تأیید حذف مشتری",
            "مشتری «{}» از فهرست فعال خارج شود؟ سوابق قبلی حفظ می‌شوند.".format(customer.get("name", "")),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            update_customer(customer_id, is_active=0)
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در حذف مشتری", str(exc))

    def edit_selected_customer(self):
        table = self.customers_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "ویرایش مشتری", "ابتدا مشتری موردنظر را انتخاب کنید.")
            return
        customer_id = int(table.item(row, 0).text())
        customer = next(
            (item for item in list_customers() if int(item.get("id", 0)) == customer_id),
            None
        )
        if not customer:
            QMessageBox.warning(self, "ویرایش مشتری", "اطلاعات مشتری پیدا نشد.")
            return

        status = self.customer_credit_status(customer)
        dialog = QDialog(self)
        dialog.setWindowTitle("ویرایش اطلاعات مشتری")
        dialog.setModal(True)
        dialog.resize(540, 510)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(5)

        code_input = configure_line_input(
            QLineEdit(to_persian_digits(customer.get("code") or "")), r"[0-9۰-۹A-Za-z-]{0,20}", 20
        )
        name_input = configure_line_input(
            QLineEdit(str(customer.get("name") or "")), r"[\p{L}\p{M} .'-]{0,80}", 80
        )
        phone_input = configure_line_input(
            QLineEdit(to_persian_digits(customer.get("phone") or "")), r"[۰-۹]{0,11}", 11
        )
        national_id_input = configure_line_input(
            QLineEdit(to_persian_digits(customer.get("national_id") or "")), r"[0-9۰-۹]{0,20}", 20
        )
        address_input = configure_line_input(
            QLineEdit(str(customer.get("address") or "")),
            r"[\p{L}\p{M}\p{N} ،,./()_-]{0,180}", 180
        )
        destination_input = configure_line_input(
            QLineEdit(str(customer.get("destination") or "")),
            r"[\p{L}\p{M}\p{N} ،,./()_-]{0,100}", 100
        )
        credit_enabled_input = QCheckBox("این مشتری مجاز به خرید اعتباری است")
        credit_enabled_input.setChecked(bool(int(customer.get("credit_enabled") or 0)))
        limit_input = configure_money_input(QDoubleSpinBox())
        limit_input.setRange(0, 999999999999999)
        limit_input.setDecimals(0)
        limit_input.setSingleStep(1000000)
        limit_input.setValue(status["limit"])
        limit_input.setEnabled(credit_enabled_input.isChecked())
        credit_enabled_input.toggled.connect(limit_input.setEnabled)

        form.addRow("کد مشتری:", code_input)
        form.addRow("نام مشتری:", name_input)
        form.addRow("شماره تماس:", phone_input)
        form.addRow("شناسه ملی:", national_id_input)
        form.addRow("نشانی:", address_input)
        form.addRow("مقصد حمل:", destination_input)
        form.addRow(credit_enabled_input)
        form.addRow("سقف اعتبار (ریال):", limit_input)
        form.addRow("مصرف‌شده از اعتبار (ریال):",
                    QLabel(to_persian_digits("{:,.0f}".format(status["used"]))))
        form.addRow("مانده اعتبار (ریال):",
                    QLabel(to_persian_digits("{:,.0f}".format(status["remaining"]))))

        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره تغییرات")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        code = code_input.text().strip()
        name = name_input.text().strip()
        phone = phone_input.text().strip()
        if not code or not name:
            QMessageBox.warning(self, "اطلاعات ناقص", "کد و نام مشتری الزامی است.")
            return
        if phone and not re.fullmatch(r"[0-9۰-۹]{11}", phone):
            QMessageBox.warning(self, "شماره تماس", "شماره تماس باید دقیقاً ۱۱ رقم باشد.")
            return
        try:
            update_customer(
                customer_id,
                code=code,
                name=name,
                phone=phone,
                national_id=national_id_input.text().strip(),
                address=address_input.text().strip(),
                destination=destination_input.text().strip(),
                credit_limit=str(int(limit_input.value())),
                credit_enabled=1 if credit_enabled_input.isChecked() else 0
            )
            self.refresh_all()
            QMessageBox.information(self, "ویرایش مشتری", "اطلاعات مشتری ذخیره شد.")
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ویرایش مشتری", str(exc))

    def edit_selected_customer_destination(self):
        table = self.customers_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "مقصد مشتری", "ابتدا مشتری موردنظر را انتخاب کنید.")
            return
        customer_id = int(table.item(row, 0).text())
        customer = next((item for item in list_customers() if int(item.get("id", 0)) == customer_id), None)
        if not customer:
            QMessageBox.warning(self, "مقصد مشتری", "اطلاعات مشتری پیدا نشد.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("ثبت / ویرایش مقصد مشتری")
        dialog.setModal(True)
        dialog.resize(460, 150)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(0)
        form.setVerticalSpacing(4)
        destination_input = configure_line_input(
            QLineEdit(str(customer.get("destination") or "")),
            r"[\p{L}\p{M}\p{N} ،,./()_-]{0,100}", 100
        )
        destination_input.setPlaceholderText("مقصد حمل مشتری")
        form.addRow("مشتری:", QLabel(str(customer.get("name") or "")))
        form.addRow("مقصد:", destination_input)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            update_customer(customer_id, destination=destination_input.text().strip())
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره مقصد", str(exc))

    def open_customer_credit_editor(self):
        table = self.customers_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(
                self, "اعتبار مشتری",
                "ابتدا مشتری موردنظر را از فهرست انتخاب کنید."
            )
            return
        customer_id = int(table.item(row, 0).text())
        customer = next(
            (item for item in list_customers() if int(item.get("id", 0)) == customer_id),
            None
        )
        if not customer:
            QMessageBox.warning(self, "اعتبار مشتری", "اطلاعات مشتری پیدا نشد.")
            return

        status = self.customer_credit_status(customer)
        dialog = QDialog(self)
        dialog.setWindowTitle("تعریف اعتبار مشتری")
        dialog.setModal(True)
        dialog.resize(430, 250)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)
        form.addRow(QLabel("مشتری: {}".format(customer.get("name", ""))))
        limit_input = configure_money_input(QDoubleSpinBox())
        limit_input.setRange(0, 999999999999999)
        limit_input.setDecimals(0)
        limit_input.setSingleStep(1000000)
        limit_input.setSuffix("")
        limit_input.setValue(status["limit"])
        credit_enabled_input = QCheckBox("این مشتری مجاز به خرید اعتباری است")
        credit_enabled_input.setChecked(bool(int(customer.get("credit_enabled") or 0)))
        form.addRow(credit_enabled_input)
        form.addRow("سقف اعتبار (ریال):", limit_input)
        limit_input.setEnabled(credit_enabled_input.isChecked())
        credit_enabled_input.toggled.connect(limit_input.setEnabled)
        form.addRow("مصرف‌شده از بارنامه‌های اعتباری (ریال):",
                    QLabel(to_persian_digits("{:,.0f} ریال".format(status["used"]))))
        form.addRow("مانده اعتبار فعلی (ریال):",
                    QLabel(to_persian_digits("{:,.0f} ریال".format(status["remaining"]))))
        note = QLabel(
            "مصرف اعتبار از مجموع بارنامه‌های اعتباری ثبت‌شده محاسبه می‌شود. "
            "تغییر سقف، سوابق قبلی را حذف نمی‌کند."
        )
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره اعتبار")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            update_customer(
                customer_id,
                credit_limit=str(int(limit_input.value())),
                credit_enabled=1 if credit_enabled_input.isChecked() else 0
            )
            self.refresh_master_table("customers")
            QMessageBox.information(
                self, "اعتبار مشتری",
                "سقف اعتبار مشتری ذخیره شد."
            )
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ثبت اعتبار", str(exc))

    def edit_selected_product(self):
        table = self.products_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "ویرایش مصالح", "ابتدا یک مصالح را انتخاب کنید.")
            return
        product_id = int(table.item(row, 0).text())
        product = next((item for item in list_products()
                        if int(item.get("id", 0)) == product_id), None)
        if product:
            self.open_product_editor(product)

    def open_selected_product_specs(self):
        table = self.products_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "مشخصات فنی مصالح", "ابتدا یک مصالح را انتخاب کنید.")
            return

        product_id = int(table.item(row, 0).text())
        product = next((item for item in list_products()
                        if int(item.get("id", 0)) == product_id), None)
        if not product:
            QMessageBox.warning(self, "مشخصات فنی مصالح", "مصالح انتخاب‌شده پیدا نشد.")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("مشخصات فنی - {}".format(product.get("name", "")))
        dialog.setModal(True)
        dialog.resize(560, 330)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)

        existing = [line.strip() for line in str(product.get("technical_details", "") or "").splitlines()]
        fields = []
        for index in range(6):
            field = QLineEdit(existing[index] if index < len(existing) else "")
            field.setMaxLength(180)
            field.setPlaceholderText("در صورت نداشتن این مشخصه، خالی بگذارید")
            form.addRow("مشخصه فنی {}:".format(index + 1), field)
            fields.append(field)

        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره مشخصات")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        details = "\n".join(field.text().strip() for field in fields if field.text().strip())
        try:
            update_product(
                int(product["id"]),
                str(product.get("name", "")),
                float(product.get("default_price") or 0),
                details
            )
            self.refresh_master_table("products")
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره مشخصات فنی", str(exc))

    def open_product_editor(self, product=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("ویرایش مصالح" if product else "ثبت مصالح جدید")
        dialog.setModal(True)
        dialog.resize(520, 360)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)
        name_input = configure_line_input(
            QLineEdit((product or {}).get("name", "")),
            r"[\p{L}\p{M}\p{N} ،,()./_-]{0,80}", 80
        )
        price_input = configure_money_input(QDoubleSpinBox())
        price_input.setRange(0, 999999999999999)
        price_input.setDecimals(0)
        price_input.setSuffix("")
        price_input.setValue(float((product or {}).get("default_price") or 0))
        form.addRow("نام مصالح:", name_input)
        form.addRow("قیمت عمومی هر تن (ریال):", price_input)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if not name_input.text().strip() or not re.fullmatch(r"[\w\s،,()./_-]+", name_input.text().strip(), re.UNICODE):
            QMessageBox.warning(self, "اطلاعات نامعتبر", "نام مصالح را با حروف و اعداد معتبر وارد کنید.")
            name_input.setFocus()
            return
        try:
            if product:
                update_product(int(product["id"]), name_input.text().strip(),
                               price_input.value(),
                               str(product.get("technical_details", "") or ""))
            else:
                add_product(name_input.text().strip(),
                            default_price=price_input.value())
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره مصالح", str(exc))

    def edit_customer_prices_for_selected_customer(self, customer_id=None):
        customer = None
        if customer_id is not None:
            customer = next((item for item in list_customers()
                             if int(item.get("id", 0)) == int(customer_id)), None)
        if not customer:
            customer = self.selected_record(self.customer_combo)
        if not customer and hasattr(self, "customers_table"):
            row = self.customers_table.currentRow()
            if row >= 0 and self.customers_table.item(row, 0):
                customer_id = int(self.customers_table.item(row, 0).text())
                customer = next((item for item in list_customers()
                                 if int(item.get("id", 0)) == customer_id), None)
        if not customer:
            QMessageBox.information(self, "قیمت اختصاصی", "ابتدا مشتری را با کد مشتری یا از فهرست انتخاب کنید.")
            return
        products = list_products()
        dialog = QDialog(self)
        dialog.setWindowTitle("قیمت‌های اختصاصی - {}".format(customer.get("name", "")))
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["مصالح", "استفاده از قیمت اختصاصی", "قیمت اختصاصی هر تن (ریال)"])
        table.setRowCount(len(products))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        controls = []
        for row, product in enumerate(products):
            table.setItem(row, 0, QTableWidgetItem(to_persian_digits(product.get("name", ""))))
            current = get_customer_price(customer["id"], product["id"])
            enabled = QCheckBox()
            enabled.setChecked(bool(current and int(current.get("is_active", 0)) == 1))
            price = configure_money_input(QDoubleSpinBox())
            price.setRange(0, 999999999999999)
            price.setDecimals(0)
            price.setValue(float((current or {}).get("unit_price") or product.get("default_price") or 0))
            table.setCellWidget(row, 1, enabled)
            table.setCellWidget(row, 2, price)
            controls.append((product, enabled, price, current))
        layout.addWidget(table)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره قیمت‌ها")
        cancel_btn = QPushButton("انصراف")
        def save_prices():
            try:
                for product, enabled, price, current in controls:
                    set_customer_price(
                        customer["id"], product["id"], price.value(),
                        is_active=enabled.isChecked(),
                        custom_product_name=(current or {}).get("custom_product_name", "")
                    )
                dialog.accept()
            except Exception as exc:
                QMessageBox.critical(dialog, "خطا در ذخیره قیمت", str(exc))
        save_btn.clicked.connect(save_prices)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.product_changed()
            self.refresh_master_table("customers")

    def refresh_master_table(self, kind):
        loaders = {
            "customers": list_customers,
            "vehicles": list_vehicles,
            "products": list_products
        }
        rows = loaders[kind]()
        if kind == "customers":
            rows = [item for item in rows if int(item.get("is_active", 1) or 0)]
        table = getattr(self, kind + "_table")
        table.setRowCount(len(rows))
        for r, item in enumerate(rows):
            if kind == "customers":
                status = self.customer_credit_status(item)
                values = [
                    item.get("id"), item.get("name"), item.get("phone"), item.get("code"),
                    item.get("destination"), "{:,.0f}".format(float(item.get("credit_limit") or 0)),
                    "{:,.0f}".format(float(status["used"]))
                ]
            elif kind == "vehicles":
                values = [
                    item.get("id"), item.get("plate"), item.get("driver_name"),
                    item.get("driver_phone"), item.get("current_tare_weight"), item.get("description")
                ]
            elif kind == "products":
                values = [item.get("id"), item.get("name"),
                          "{:,.0f}".format(float(item.get("default_price") or 0))]
            else:
                values = [item.get("id"), item.get("plate"), item.get("current_tare_weight"), item.get("description")]
            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(to_persian_digits(value or "")))
            if kind == "customers":
                private_toggle = QCheckBox()
                private_toggle.setChecked(self.customer_has_private_prices(item.get("id")))
                private_toggle.clicked.connect(
                    lambda checked, cid=item.get("id"): self.toggle_customer_private_prices(cid, checked)
                )
                table.setCellWidget(r, 7, private_toggle)

    def customer_has_private_prices(self, customer_id):
        connection = get_connection()
        try:
            row = connection.execute(
                "SELECT 1 FROM customer_prices WHERE customer_id=? AND is_active=1 LIMIT 1",
                (customer_id,)
            ).fetchone()
            return bool(row)
        finally:
            connection.close()

    def toggle_customer_private_prices(self, customer_id, enabled):
        if enabled:
            self.edit_customer_prices_for_selected_customer(customer_id)
            self.refresh_master_table("customers")
            return
        connection = get_connection()
        try:
            connection.execute(
                "UPDATE customer_prices SET is_active=0 WHERE customer_id=?",
                (customer_id,)
            )
            connection.commit()
        finally:
            connection.close()
        self.refresh_master_table("customers")
        self.product_changed()

    def add_master_item(self, kind):
        try:
            if kind == "customers":
                dialog = QDialog(self)
                dialog.setWindowTitle("ثبت مشتری جدید")
                dialog.setModal(True)
                dialog.resize(500, 220)
                form = QFormLayout(dialog)
                form.setHorizontalSpacing(0)
                form.setVerticalSpacing(4)
                code_input = configure_line_input(QLineEdit(), r"[۰-۹]{0,10}", 10)
                name_input = configure_line_input(QLineEdit(), r"[\p{L}\p{M} .'-]{0,60}", 60)
                phone_input = configure_line_input(QLineEdit(), r"[۰-۹]{0,11}", 11)
                destination_input = configure_line_input(QLineEdit(), r"[\p{L}\p{M}\p{N} ،,./()_-]{0,100}", 100)
                credit_enabled_input = QCheckBox("این مشتری مجاز به خرید اعتباری است")
                code_input.setPlaceholderText("کد مشتری")
                name_input.setPlaceholderText("نام مشتری")
                phone_input.setPlaceholderText("شماره تماس ۱۱ رقمی")
                destination_input.setPlaceholderText("مقصد حمل مشتری")
                form.addRow("کد مشتری:", code_input)
                form.addRow("نام مشتری:", name_input)
                form.addRow("شماره تماس:", phone_input)
                form.addRow("مقصد:", destination_input)
                form.addRow(credit_enabled_input)
                buttons = QHBoxLayout()
                save_btn = QPushButton("ثبت مشتری")
                cancel_btn = QPushButton("انصراف")
                save_btn.clicked.connect(dialog.accept)
                cancel_btn.clicked.connect(dialog.reject)
                buttons.addWidget(save_btn)
                buttons.addWidget(cancel_btn)
                form.addRow(buttons)
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return
                code, name, phone = code_input.text().strip(), name_input.text().strip(), phone_input.text().strip()
                if not code or not name:
                    QMessageBox.warning(self, "اطلاعات ناقص", "کد و نام مشتری را وارد کنید.")
                    return
                if phone and not re.fullmatch(r"[0-9۰-۹]{11}", phone):
                    QMessageBox.warning(self, "شماره تماس", "شماره تماس باید دقیقاً ۱۱ رقم باشد.")
                    return
                add_customer(
                    name, phone=phone, code=code,
                    destination=destination_input.text().strip(),
                    credit_enabled=credit_enabled_input.isChecked()
                )
            elif kind == "vehicles":
                self.open_vehicle_editor()
                return
            elif kind == "products":
                self.open_product_editor()
                return
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا", str(exc))

    def selected_vehicle_record(self):
        table = self.vehicles_table
        row = table.currentRow()
        if row < 0:
            QMessageBox.information(self, "انتخاب خودرو", "ابتدا یک خودرو از فهرست انتخاب کنید.")
            return None
        id_item = table.item(row, 0)
        if not id_item:
            return None
        vehicle_id = int(id_item.text())
        return next((v for v in list_vehicles() if int(v.get("id", 0)) == vehicle_id), None)

    def open_vehicle_editor(self, vehicle=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("ویرایش خودرو" if vehicle else "ثبت خودروی جدید")
        dialog.setModal(True)
        dialog.resize(520, 430)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)

        plate_input = PlateInput((vehicle or {}).get("plate", ""))
        tractor_number_input = configure_line_input(
            QLineEdit(to_persian_digits((vehicle or {}).get("plate") or "")), r"[0-9۰-۹]{0,12}", 12
        )
        tractor_number_input.setPlaceholderText("شماره عددی تراکتور")
        tare_input = QSpinBox()
        tare_input.setRange(0, 1000000)
        tare_input.setSingleStep(100)
        tare_input.setSuffix(" کیلوگرم")
        # خودروی جدید ابتدا وزن صفر دارد تا وزن واقعی باسکول خوانده شود؛
        # در ویرایش، وزن ذخیره‌شده بدون تغییر بارگذاری می‌شود.
        saved_tare = int(float((vehicle or {}).get("current_tare_weight") or 0))
        tare_input.setValue(saved_tare)
        type_input = QComboBox()
        type_input.addItems([
            "تریلی", "کامیون جفت محور", "کامیون تک محور",
            "انواع خاور", "نیسان", "وانت پیکان", "وانت مزدا",
            "تراکتور", "تراکتوربا کشنده"
        ])
        old_type = str((vehicle or {}).get("description", ""))
        if old_type:
            index = type_input.findText(old_type)
            if index < 0:
                type_input.addItem(old_type)
                index = type_input.count() - 1
            type_input.setCurrentIndex(index)

        driver_name_input = configure_line_input(
            QLineEdit(str((vehicle or {}).get("driver_name") or "")),
            r"[\p{L}\p{M} .'-]{0,60}", 60
        )
        driver_name_input.setPlaceholderText("نام راننده")
        driver_phone_input = configure_line_input(
            QLineEdit(to_persian_digits((vehicle or {}).get("driver_phone") or "")),
            r"[۰-۹]{0,11}", 11
        )
        driver_phone_input.setPlaceholderText("شماره موبایل راننده")
        scale_hint = QLabel(
            "وزن خالی از باسکول به‌صورت خودکار خوانده می‌شود؛ "
            "در صورت نیاز می‌توانید آن را دستی تغییر دهید."
            if not vehicle else
            "اگر وزن معتبر روی باسکول باشد، در این فرم نمایش داده می‌شود؛ "
            "در غیر این صورت وزن ذخیره‌شده باقی می‌ماند و قابل ویرایش دستی است."
        )
        scale_hint.setWordWrap(True)
        plate_row_label = QLabel("شماره پلاک:")
        tractor_row_label = QLabel("شماره تراکتور:")
        form.addRow(plate_row_label, plate_input)
        form.addRow(tractor_row_label, tractor_number_input)
        def update_vehicle_number_field(_value=None):
            selected_type = type_input.currentText().replace(" ", "").replace("‌", "")
            tractor_mode = selected_type in ("تراکتور", "تراکتورباکشنده")
            plate_row_label.setVisible(not tractor_mode)
            plate_input.setVisible(not tractor_mode)
            tractor_row_label.setVisible(tractor_mode)
            tractor_number_input.setVisible(tractor_mode)
        type_input.currentTextChanged.connect(update_vehicle_number_field)
        update_vehicle_number_field()
        form.addRow("نام راننده:", driver_name_input)
        form.addRow("شماره موبایل:", driver_phone_input)
        form.addRow("نوع خودرو:", type_input)
        form.addRow("وزن خالی:", tare_input)
        form.addRow("", scale_hint)

        # فقط برای خودروی جدید، اولین وزن معتبر باسکول به‌صورت خودکار
        # در فیلد قرار می‌گیرد. پس از آن مقدار دیگر خودکار بازنویسی نمی‌شود.
        auto_tare_state = {"captured": False, "manual": False, "setting": False}
        def mark_tare_manual(value):
            if not auto_tare_state["setting"]:
                auto_tare_state["manual"] = True
        tare_input.valueChanged.connect(mark_tare_manual)

        tare_timer = QTimer(dialog)
        def read_initial_vehicle_tare():
            if auto_tare_state["captured"] or auto_tare_state["manual"]:
                tare_timer.stop()
                return
            stamp = getattr(self, "last_scale_weight_at", None)
            age = (datetime.now() - stamp).total_seconds() if stamp else 999
            live_weight = int(getattr(self, "current_weight", 0) or 0)
            if self.is_scale_station and live_weight > 0 and age <= 3:
                auto_tare_state["setting"] = True
                tare_input.setValue(live_weight)
                auto_tare_state["setting"] = False
                auto_tare_state["captured"] = True
                tare_timer.stop()
                scale_hint.setText(
                    to_persian_digits("وزن خالی {:,} کیلوگرم از باسکول خوانده شد؛ "
                    "برای اصلاح، مقدار را دستی تغییر دهید.".format(live_weight))
                )
        if self.is_scale_station:
            tare_timer.timeout.connect(read_initial_vehicle_tare)
            tare_timer.start(250)
            read_initial_vehicle_tare()
        elif not vehicle:
            scale_hint.setText("وزن خالی را وارد کنید؛ در صورت وجود وزن معتبر روی باسکول، مقدار به‌صورت خودکار دریافت می‌شود.")

        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        dialog_result = dialog.exec()
        tare_timer.stop()
        if dialog_result != QDialog.DialogCode.Accepted:
            return
        selected_type = type_input.currentText().replace(" ", "").replace("‌", "")
        tractor_mode = selected_type in ("تراکتور", "تراکتورباکشنده")
        plate = tractor_number_input.text().strip() if tractor_mode else plate_input.text()
        if tractor_mode and not re.fullmatch(r"[0-9۰-۹]{1,12}", plate):
            QMessageBox.warning(self, "شماره تراکتور", "شماره تراکتور را فقط با رقم وارد کنید.")
            tractor_number_input.setFocus()
            return
        if not tractor_mode and not plate:
            QMessageBox.warning(self, "پلاک نامعتبر", "هر چهار قسمت پلاک را کامل کنید؛ نمونه: ۱۸ ۳۴پ۵۴۳")
            plate_input.setFocus()
            return
        if driver_name_input.text().strip() and not re.fullmatch(r"[\w\s.'’-]+", driver_name_input.text().strip(), re.UNICODE):
            QMessageBox.warning(self, "نام راننده", "نام راننده فقط می‌تواند شامل حروف و فاصله باشد.")
            driver_name_input.setFocus()
            return
        if driver_phone_input.text().strip() and not re.fullmatch(r"[0-9۰-۹]{11}", driver_phone_input.text().strip()):
            QMessageBox.warning(self, "شماره موبایل", "شماره موبایل باید دقیقاً ۱۱ رقم باشد.")
            driver_phone_input.setFocus()
            return
        if tare_input.value() <= 0:
            manual_value, accepted = QInputDialog.getInt(
                self, "وزن خالی خودرو",
                "وزن خالی از باسکول دریافت نشد؛ وزن را دستی وارد کنید:",
                5000, 1, 1000000, 100
            )
            if not accepted:
                return
            tare_input.setValue(manual_value)
        try:
            if vehicle:
                update_vehicle(
                    int(vehicle["id"]), plate, tare_input.value(),
                    type_input.currentText(), driver_name_input.text(), driver_phone_input.text(),
                    str(vehicle.get("destination") or "")
                )
            else:
                add_vehicle(
                    plate, tare_input.value(), type_input.currentText(),
                    driver_name_input.text(), driver_phone_input.text(),
                    ""
                )
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره خودرو", str(exc))

    def edit_selected_vehicle(self):
        vehicle = self.selected_vehicle_record()
        if vehicle:
            self.open_vehicle_editor(vehicle)

    def delete_selected_vehicle(self):
        vehicle = self.selected_vehicle_record()
        if not vehicle:
            return
        answer = QMessageBox.question(
            self, "تأیید حذف خودرو",
            "خودروی با پلاک «{}» از فهرست خودروهای فعال خارج شود؟\n"
            "سوابق توزین و بارنامه‌های قبلی حفظ خواهند شد.".format(vehicle.get("plate", "")),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            deactivate_vehicle(int(vehicle["id"]))
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در حذف خودرو", str(exc))


    def open_invoice_sharing(self, entity_kind):
        """ساخت گزارش تاریخچه روزانه و ماهانه در قالب PDF استاندارد A4."""
        self.refresh_reports()
        field = "customer" if entity_kind == "customer" else "vehicle"
        title = "مشتری" if entity_kind == "customer" else "خودرو"
        names = set()
        for row in self.report_rows:
            payload = self.report_payload(row)
            entity = payload.get(field) or {}
            value = str(entity.get("name" if field == "customer" else "plate") or "").strip()
            if value:
                names.add(value)
        if not names:
            QMessageBox.information(self, "ارسال فاکتور", "برای این بخش هنوز سابقه‌ای ثبت نشده است.")
            return

        picker = QDialog(self)
        picker.setWindowTitle("انتخاب " + title + " برای ارسال گزارش")
        picker.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        picker.resize(420, 480)
        picker_layout = QVBoxLayout(picker)
        picker_layout.addWidget(QLabel("نام " + title + " را جست‌وجو و انتخاب کنید:"))
        search_input = QLineEdit()
        search_input.setPlaceholderText("جست‌وجو...")
        picker_layout.addWidget(search_input)
        choices = QListWidget()
        choices.addItems(sorted(names))
        picker_layout.addWidget(choices)
        def filter_choices(text):
            needle = text.strip().casefold()
            for index in range(choices.count()):
                item = choices.item(index)
                item.setHidden(needle not in item.text().casefold())
        search_input.textChanged.connect(filter_choices)
        picker_buttons = QHBoxLayout()
        choose_button = QPushButton("انتخاب")
        cancel_button = QPushButton("انصراف")
        choose_button.clicked.connect(picker.accept)
        cancel_button.clicked.connect(picker.reject)
        choices.itemDoubleClicked.connect(lambda _item: picker.accept())
        picker_buttons.addWidget(choose_button)
        picker_buttons.addWidget(cancel_button)
        picker_layout.addLayout(picker_buttons)
        if picker.exec() != QDialog.DialogCode.Accepted or not choices.currentItem():
            return
        selected_name = choices.currentItem().text()

        today = datetime.now().strftime("%Y-%m-%d")
        month = today[:7]
        daily = []
        monthly = []
        for row in self.report_rows:
            payload = self.report_payload(row)
            entity = payload.get(field) or {}
            value = str(entity.get("name" if field == "customer" else "plate") or "").strip()
            if value != selected_name:
                continue
            case_date = str(payload.get("case_date") or row.get("case_date") or payload.get("created_at") or row.get("created_at") or "")[:10]
            if not case_date:
                continue
            record = {
                "case": row.get("case_number") or payload.get("case_number") or "",
                "date": format_jalali_date(case_date, include_time=True),
                "product": (payload.get("product") or {}).get("name") or "",
                "gross": (payload.get("weighing") or {}).get("gross_weight_kg") or 0,
                "tare": (payload.get("weighing") or {}).get("tare_weight_kg") or 0,
                "net": (payload.get("weighing") or {}).get("net_weight_kg") or 0,
                "amount": (payload.get("sale") or {}).get("total_amount") or row.get("total_amount") or 0
            }
            if case_date == today:
                daily.append(record)
            if case_date.startswith(month):
                monthly.append(record)

        def table_html(records):
            rows_html = []
            for item in records:
                cells = [item["case"], item["date"], item["product"],
                         "{:,.0f}".format(float(item["gross"] or 0)),
                         "{:,.0f}".format(float(item["tare"] or 0)),
                         "{:,.0f}".format(float(item["net"] or 0)),
                         "{:,.0f}".format(float(item["amount"] or 0))]
                rows_html.append("<tr>" + "".join("<td>{}</td>".format(html_lib.escape(to_persian_digits(str(v)))) for v in cells) + "</tr>")
            if not rows_html:
                rows_html.append('<tr><td colspan="7">موردی برای این بازه ثبت نشده است.</td></tr>')
            return ("<table><thead><tr><th>شماره</th><th>تاریخ</th><th>مصالح</th>"
                    "<th>وزن پر</th><th>وزن خالی</th><th>وزن خالص</th><th>مبلغ (ریال)</th>"
                    "</tr></thead><tbody>" + "".join(rows_html) + "</tbody></table>")

        safe_name = html_lib.escape(selected_name)
        html = (
            '<html><head><meta charset="utf-8"><style>'
            '@page {{ size:A4; margin:12mm; }} body {{ direction:rtl; font-family:Tahoma; color:#172033; }}'
            'h1 {{ text-align:center; color:#174a72; font-size:18pt; }} h2 {{ color:#174a72; font-size:13pt; margin-top:22px; }}'
            '.meta {{ background:#eef4f8; padding:10px; border-radius:6px; }}'
            'table {{ width:100%; border-collapse:collapse; font-size:8pt; }}'
            'th {{ background:#174a72; color:white; padding:6px 3px; }} td {{ border:1px solid #cbd5e1; padding:5px 3px; text-align:center; }}'
            'tr:nth-child(even) {{ background:#f4f7fa; }} .foot {{ margin-top:18px; font-size:8pt; color:#64748b; }}'
            '</style></head><body>'
            '<h1>گزارش سوابق فاکتور و بارنامه</h1>'
            '<div class="meta">{}: <b>{}</b><br>تاریخ تهیه: {}<br>گزارش شامل سوابق روز جاری و ماه جاری است.</div>'
            '<h2>سوابق روزانه</h2>{}<h2>سوابق ماهانه</h2>{}'
            '<div class="foot">سامانه معدن زرین ماسه</div></body></html>'
        ).format(title, safe_name, to_persian_digits(format_jalali_date(today)), table_html(daily), table_html(monthly))

        default_name = "گزارش_{}_{}.pdf".format("مشتری" if field == "customer" else "خودرو", re.sub(r"[^0-9A-Za-zآ-ی_-]+", "_", selected_name))
        output_path, _ = QFileDialog.getSaveFileName(self, "ذخیره گزارش A4", default_name, "PDF (*.pdf)")
        if not output_path:
            return
        if not output_path.lower().endswith(".pdf"):
            output_path += ".pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageOrientation(QPageLayout.Orientation.Portrait)
        printer.setOutputFileName(output_path)
        document = QTextDocument()
        document.setDefaultFont(QFont("Tahoma", 9))
        document.setHtml(html)
        document.print(printer)
        QMessageBox.information(
            self, "گزارش آماده شد",
            "گزارش A4 با موفقیت ساخته شد. برای ارسال، شبکه اجتماعی را باز کنید و فایل PDF را به پیام پیوست کنید.\n\n{}".format(output_path)
        )

        share_dialog = QDialog(self)
        share_dialog.setWindowTitle("ارسال گزارش PDF")
        share_dialog.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        share_dialog.resize(380, 300)
        share_layout = QVBoxLayout(share_dialog)
        share_layout.addWidget(QLabel("شبکه اجتماعی را انتخاب کنید؛ سپس فایل PDF را در آن پیوست کنید:"))
        platforms = [
            ("واتساپ", "https://web.whatsapp.com/"),
            ("تلگرام", "https://web.telegram.org/"),
            ("ایتا", "https://eitaa.com/"),
            ("بله", "https://web.bale.ai/"),
            ("روبیکا", "https://web.rubika.ir/")
        ]
        for label, url in platforms:
            button = QPushButton(label + "  |  باز کردن")
            button.clicked.connect(lambda _checked=False, target=url: QDesktopServices.openUrl(QUrl(target)))
            share_layout.addWidget(button)
        close_button = QPushButton("بستن")
        close_button.clicked.connect(share_dialog.accept)
        share_layout.addWidget(close_button)
        share_dialog.exec()

    def open_reports_window(self):
        self.refresh_reports()
        dialog = QDialog(self)
        dialog.setWindowTitle("درختواره گزارشات - باسکول زرین")
        dialog.setMinimumSize(1050, 650)
        dialog.resize(1180, 740)
        outer = QVBoxLayout(dialog)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setMinimumWidth(235)
        tree.setMaximumWidth(310)

        root = QTreeWidgetItem(["گزارشات"])
        tree.addTopLevelItem(root)
        groups = [
            ("گزارشات باسکول", [
                ("گزارش جزئیات توزین", "weighing"),
                ("گزارش وزن پر، خالی و خالص", "weights")
            ]),
            ("گزارشات فروش", [
                ("گزارش فروش روزانه", "daily"),
                ("گزارش فروش ماهانه", "monthly"),
                ("گزارش فروش بر اساس مشتری", "customer"),
                ("گزارش فروش بر اساس نوع مصالح", "product")
            ]),
            ("گزارشات ناوگان حمل", [
                ("گزارش عملکرد خودروها", "vehicle")
            ])
        ]
        for group_name, reports in groups:
            group = QTreeWidgetItem([group_name])
            root.addChild(group)
            for title, key in reports:
                item = QTreeWidgetItem([title])
                item.setData(0, Qt.ItemDataRole.UserRole, key)
                group.addChild(item)
        tree.expandAll()
        first_report_item = tree.topLevelItem(0).child(0).child(0)
        splitter.addWidget(tree)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        filter_row = QHBoxLayout()
        self.report_from_date = JalaliDateInput()
        self.report_to_date = JalaliDateInput()
        today_text = self.app_date_input.text().strip()
        today_parts = tuple(int(x) for x in today_text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")).replace("-", "/").split("/"))
        existing_dates = [self.case_business_jalali_date(row, self.report_payload(row)) for row in self.report_rows]
        existing_dates = [value for value in existing_dates if value]
        first_saved_date = min(existing_dates) if existing_dates else today_parts
        self.report_from_date.setText(to_persian_digits("{:04d}/{:02d}/{:02d}".format(*first_saved_date)))
        self.report_to_date.setText(to_persian_digits(today_text))
        self.report_customer_filter = QComboBox()
        self.report_customer_filter.addItem("همه مشتریان", "")
        for customer in list_customers():
            self.report_customer_filter.addItem(customer.get("name", ""), customer.get("name", ""))
        self.report_vehicle_filter = QComboBox()
        self.report_vehicle_filter.addItem("همه خودروها", "")
        for vehicle in list_vehicles():
            self.report_vehicle_filter.addItem(vehicle.get("plate", ""), vehicle.get("plate", ""))
        self.report_product_filter = QComboBox()
        self.report_product_filter.addItem("همه مصالح", "")
        for product in list_products():
            self.report_product_filter.addItem(product.get("name", ""), product.get("name", ""))

        self.report_from_label = QLabel("از تاریخ:")
        self.report_to_label = QLabel("تا تاریخ:")
        filter_row.addWidget(self.report_from_label)
        filter_row.addWidget(self.report_from_date)
        filter_row.addWidget(self.report_to_label)
        filter_row.addWidget(self.report_to_date)
        panel_layout.addLayout(filter_row)

        filter_row2 = QHBoxLayout()
        filter_row2.addWidget(QLabel("مشتری:"))
        filter_row2.addWidget(self.report_customer_filter)
        filter_row2.addWidget(QLabel("خودرو:"))
        filter_row2.addWidget(self.report_vehicle_filter)
        filter_row2.addWidget(QLabel("مصالح:"))
        filter_row2.addWidget(self.report_product_filter)
        panel_layout.addLayout(filter_row2)

        self.report_window_title = QLabel("یک گزارش از درختواره انتخاب کنید")
        self.report_window_title.setObjectName("pageTitle")
        panel_layout.addWidget(self.report_window_title)
        self.report_window_table = QTableWidget()
        self.report_window_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.report_window_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.report_window_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.report_window_table.horizontalHeader().setStretchLastSection(True)
        panel_layout.addWidget(self.report_window_table)

        self.report_summary_label = QLabel("تعداد: 0 | وزن خالص: 0 kg | مبلغ: 0 ریال")
        panel_layout.addWidget(self.report_summary_label)
        buttons = QHBoxLayout()
        export_btn = QPushButton("خروجی اکسل گزارش")
        export_btn.clicked.connect(self.export_report_csv)
        pdf_btn = QPushButton("خروجی PDF گزارش")
        pdf_btn.clicked.connect(self.export_report_pdf)
        print_btn = QPushButton("چاپ گزارش")
        print_btn.clicked.connect(self.print_report_window)
        close_btn = QPushButton("بستن")
        close_btn.clicked.connect(dialog.accept)
        buttons.addWidget(export_btn)
        buttons.addWidget(pdf_btn)
        buttons.addWidget(print_btn)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)
        panel_layout.addLayout(buttons)

        tree.itemClicked.connect(lambda item, col: self.render_selected_report(tree))
        tree.itemDoubleClicked.connect(lambda item, col: self.render_selected_report(tree))
        tree.itemActivated.connect(lambda item, col: self.render_selected_report(tree))
        tree.currentItemChanged.connect(lambda current, previous: self.render_selected_report(tree))
        self.report_from_date.dateChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_to_date.dateChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_customer_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_vehicle_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_product_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))

        splitter.addWidget(panel)
        splitter.setStretchFactor(1, 1)
        outer.addWidget(splitter)
        tree.setCurrentItem(first_report_item)
        self.render_selected_report(tree)
        dialog.exec()

    def report_payload(self, row):
        try:
            payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return payload

    def case_business_jalali_date(self, row, payload=None):
        """تاریخ کاری را مستقیم به تقویم شمسی نرمال می‌کند؛ بدون تبدیل رفت‌وبرگشت."""
        payload = payload if isinstance(payload, dict) else self.report_payload(row)
        candidates = (
            payload.get("case_date_jalali"), payload.get("case_date"),
            row.get("case_date"), payload.get("created_at"), row.get("created_at"),
        )
        persian_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        for candidate in candidates:
            raw = str(candidate or "").strip().translate(persian_digits)
            if len(raw) < 10:
                continue
            parts = raw[:10].replace("/", "-").split("-")
            if len(parts) != 3:
                continue
            try:
                year, month, day = (int(part) for part in parts)
                if 1200 <= year <= 1600:
                    if 1 <= month <= 12 and 1 <= day <= (31 if month <= 6 else 30):
                        return (year, month, day)
                    continue
                if 1601 <= year <= 2500:
                    return gregorian_to_jalali(year, month, day)
            except (TypeError, ValueError):
                continue
        return None

    def case_business_timestamp(self, row, payload=None):
        payload = payload if isinstance(payload, dict) else self.report_payload(row)
        return str(payload.get("case_date") or row.get("case_date")
                   or payload.get("created_at") or row.get("created_at") or "")

    def render_selected_report(self, tree):
        item = tree.currentItem()
        key = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not key:
            self.report_window_title.setText("یک گزارش از زیرشاخه‌های درختواره انتخاب کنید")
            self.report_window_table.setRowCount(0)
            self.report_window_table.setColumnCount(0)
            self.report_summary_label.setText(to_persian_digits("تعداد بارنامه‌های بارگذاری‌شده: {}".format(len(self.report_rows))))
            self.current_report_headers = []
            self.current_report_rows = []
            return

        def parse_report_date(widget):
            raw = widget.text().strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")).replace("-", "/")
            parts = tuple(int(x) for x in raw.split("/"))
            if len(parts) != 3:
                raise ValueError("تاریخ گزارش باید به صورت سال/ماه/روز باشد.")
            return parts
        selected_date = parse_report_date(self.report_to_date)
        if key == "daily":
            start_date = end_date = selected_date
            self.report_from_label.hide()
            self.report_from_date.hide()
            self.report_to_label.setText("تاریخ:")
            self.report_to_label.show()
            self.report_to_date.show()
        else:
            start_date = parse_report_date(self.report_from_date)
            end_date = selected_date
            if start_date > end_date:
                start_date, end_date = end_date, start_date
            self.report_from_label.setText("از تاریخ:")
            self.report_to_label.setText("تا تاریخ:")
            self.report_from_label.show()
            self.report_from_date.show()
            self.report_to_label.show()
            self.report_to_date.show()
        customer_filter = self.report_customer_filter.currentData() or ""
        vehicle_filter = self.report_vehicle_filter.currentData() or ""
        product_filter = self.report_product_filter.currentData() or ""
        records = []

        for row in self.report_rows:
            payload = self.report_payload(row)
            created_jalali = self.case_business_jalali_date(row, payload)
            if key == "daily":
                if created_jalali != selected_date:
                    continue
            elif created_jalali is None or created_jalali < start_date or created_jalali > end_date:
                continue
            created = self.case_business_timestamp(row, payload)[:10]
            customer = payload.get("customer") or {}
            vehicle = payload.get("vehicle") or {}
            driver = payload.get("driver") or {}
            product = payload.get("product") or {}
            weighing = payload.get("weighing") or {}
            sale = payload.get("sale") or {}
            if customer_filter and customer.get("name") != customer_filter:
                continue
            if vehicle_filter and vehicle.get("plate") != vehicle_filter:
                continue
            if product_filter and product.get("name") != product_filter:
                continue
            try:
                gross = float(weighing.get("gross_weight_kg") or 0)
                tare = float(weighing.get("tare_weight_kg") or 0)
                net = float(weighing.get("net_weight_kg") or max(0, gross - tare))
                amount = float(sale.get("total_amount") or row.get("total_amount") or 0)
            except (TypeError, ValueError):
                gross, tare, net, amount = 0, 0, 0, 0
            records.append({
                "date": to_persian_digits("{:04d}/{:02d}/{:02d}".format(*(created_jalali or start_date))), "case": row.get("case_number", payload.get("case_number", "")),
                "customer": customer.get("name", ""), "vehicle": vehicle.get("plate", ""),
                "driver": driver.get("name", ""), "product": product.get("name", ""),
                "gross": gross, "tare": tare, "net": net, "amount": amount
            })

        titles = {
            "weighing": "گزارش جزئیات توزین",
            "weights": "گزارش وزن پر، خالی و خالص",
            "daily": "گزارش فروش روزانه",
            "monthly": "گزارش فروش ماهانه",
            "customer": "گزارش فروش بر اساس مشتری",
            "product": "گزارش فروش بر اساس نوع مصالح",
            "vehicle": "گزارش عملکرد خودروها"
        }
        self.report_window_title.setText(titles.get(key, "گزارش"))
        headers = []
        output = []

        if key in ("weighing", "weights"):
            headers = ["تاریخ", "شماره حواله", "مشتری", "خودرو", "راننده", "مصالح",
                       "وزن پر (kg)", "وزن خالی (kg)", "وزن خالص (kg)", "مبلغ (ریال)"]
            for x in records:
                output.append([x["date"], x["case"], x["customer"], x["vehicle"], x["driver"],
                               x["product"], int(x["gross"]), int(x["tare"]), int(x["net"]),
                               int(x["amount"])])
            if key == "weights":
                headers = ["تاریخ", "شماره حواله", "مشتری", "خودرو",
                           "وزن پر (kg)", "وزن خالی (kg)", "وزن خالص (kg)"]
                output = [[x["date"], x["case"], x["customer"], x["vehicle"],
                           int(x["gross"]), int(x["tare"]), int(x["net"])] for x in records]
        elif key in ("daily", "monthly"):
            headers = ["تاریخ", "شماره حواله", "مشتری", "خودرو", "راننده", "مصالح",
                       "وزن پر (کیلوگرم)", "وزن خالی (کیلوگرم)", "وزن خالص (کیلوگرم)", "مبلغ (ریال)"]
            output = [[x["date"], x["case"], x["customer"], x["vehicle"], x["driver"],
                       x["product"], int(x["gross"]), int(x["tare"]), int(x["net"]),
                       int(x["amount"])] for x in records]
        else:
            group_field = {"customer": "customer",
                           "product": "product", "vehicle": "vehicle"}[key]
            grouped = {}
            for x in records:
                label = x[group_field][:7] if key == "monthly" else (x[group_field] or "نامشخص")
                bucket = grouped.setdefault(label, {"count": 0, "gross": 0, "tare": 0, "net": 0, "amount": 0})
                bucket["count"] += 1
                for field in ("gross", "tare", "net", "amount"):
                    bucket[field] += x[field]
            group_header = {
                "daily": "تاریخ",
                "monthly": "ماه",
                "customer": "مشتری",
                "product": "مصالح",
                "vehicle": "خودرو",
            }.get(key, "عنوان")
            headers = [group_header, "تعداد حواله", "وزن پر (کیلوگرم)", "وزن خالی (کیلوگرم)",
                       "وزن خالص (کیلوگرم)", "مبلغ کل (ریال)"]
            output = [[label, data["count"], int(data["gross"]), int(data["tare"]),
                       int(data["net"]), int(data["amount"])]
                      for label, data in sorted(grouped.items(), reverse=(key in ("daily", "monthly")))]

        self.report_window_table.clear()
        self.report_window_table.setColumnCount(len(headers))
        self.report_window_table.setHorizontalHeaderLabels(headers)
        if output:
            self.report_window_table.setRowCount(len(output))
            for r, values in enumerate(output):
                for col, value in enumerate(values):
                    if isinstance(value, (int, float)):
                        shown = "{:,}".format(value)
                    else:
                        shown = str(value)
                    self.report_window_table.setItem(r, col, QTableWidgetItem(to_persian_digits(shown)))
        else:
            self.report_window_table.setRowCount(1)
            empty_item = QTableWidgetItem("در تاریخ انتخابی فاکتوری ثبت نشده است" if key == "daily" else "در بازه انتخابی برای این گزارش داده‌ای ثبت نشده است")
            empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.report_window_table.setItem(0, 0, empty_item)
            self.report_window_table.setSpan(0, 0, 1, len(headers))
        self.report_window_table.resizeColumnsToContents()
        total_net = sum(x["net"] for x in records)
        total_amount = sum(x["amount"] for x in records)
        if key == "daily":
            date_range = format_jalali_date(selected_date)
            summary_text = "تاریخ گزارش: {} | تعداد فاکتور: {} | وزن خالص: {:,} کیلوگرم | مبلغ کل: {:,.0f} ریال".format(
                date_range, len(records), int(total_net), total_amount
            )
        else:
            date_range = "{} تا {}".format(format_jalali_date(start_date), format_jalali_date(end_date))
            summary_text = "بازه گزارش: {} | تعداد حواله: {} | وزن خالص: {:,} کیلوگرم | مبلغ کل: {:,.0f} ریال".format(
                date_range, len(records), int(total_net), total_amount
            )
        if not records:
            summary_text += " | در این بازه رکوردی ثبت نشده است"
        self.report_summary_label.setText(to_persian_digits(summary_text))
        self.current_report_headers = headers
        self.current_report_rows = output

    def export_report_csv(self):
        if not getattr(self, "current_report_headers", None):
            QMessageBox.information(self, "خروجی اکسل", "ابتدا یک گزارش را از درختواره انتخاب کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره فایل اکسل گزارش", "باسکول-زرین-گزارش.xlsx", "Excel (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            from modules.report_export import save_report_xlsx
            save_report_xlsx(path, self.current_report_headers, self.current_report_rows, to_persian_digits)
            QMessageBox.information(self, "خروجی اکسل", "فایل اکسل با ستون‌های جداگانه ذخیره و بررسی شد.\\n{}".format(path))
        except Exception as exc:
            QMessageBox.critical(self, "خطا در خروجی اکسل", str(exc))

    def _build_current_report_document(self):
        headers = list(getattr(self, "current_report_headers", []) or [])
        rows = list(getattr(self, "current_report_rows", []) or [])
        if not headers:
            raise ValueError("ابتدا یک گزارش را از درختواره انتخاب کنید.")
        title = html_lib.escape(self.report_window_title.text())
        parts = [
            '<html><head><meta charset="utf-8"><style>'
            '@page{{size:A4 landscape;margin:8mm}}'
            'body{{font-family:Tahoma;direction:rtl;color:#172033;font-size:9pt}}'
            'h3{{text-align:center;margin:0 0 10px 0}}'
            'table{{width:100%;border-collapse:collapse;table-layout:auto}}'
            'th{{background:#e8eef3;font-weight:bold}}'
            'th,td{{border:1px solid #667788;padding:4px 3px;text-align:center;'
            'vertical-align:middle;overflow-wrap:anywhere}}'
            '</style></head><body dir="rtl"><h3>{}</h3><table>'.format(title)
        ]
        parts.append("<thead><tr>" + "".join(
            "<th>{}</th>".format(html_lib.escape(to_persian_digits(str(value)))) for value in headers
        ) + "</tr></thead><tbody>")
        for row in rows:
            parts.append("<tr>" + "".join(
                "<td>{}</td>".format(html_lib.escape(to_persian_digits(str(value)))) for value in row
            ) + "</tr>")
        parts.append("</tbody></table></body></html>")
        document = QTextDocument()
        document.setDefaultFont(QFont("Tahoma", 8))
        document.setHtml("".join(parts))
        return document

    def print_report_window(self):
        if not getattr(self, "current_report_headers", None):
            QMessageBox.information(self, "چاپ گزارش", "ابتدا یک گزارش را از درختواره انتخاب کنید.")
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        # Use the printer/dialog paper configuration directly. Explicit QPageSize
        # calls caused the report-tree printing failure on some PyQt6 printer drivers.
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle("چاپ گزارش")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            document = self._build_current_report_document()
            # Let the accepted QPrinter paper settings control pagination; avoid
            # a second, manually constructed document page-size object.
            document.print(printer)
            if printer.printerState() == QPrinter.PrinterState.Error:
                raise RuntimeError("درایور چاپگر خطا برگرداند و کار چاپ ثبت نشد.")
            QMessageBox.information(self, "چاپ گزارش", "گزارش برای چاپ به چاپگر انتخاب‌شده ارسال شد.")
        except Exception as exc:
            logging.exception("Report tree printing failed")
            QMessageBox.critical(self, "خطا در چاپ گزارش", str(exc))

    def export_report_pdf(self):
        if not getattr(self, "current_report_headers", None):
            QMessageBox.information(self, "خروجی PDF", "ابتدا یک گزارش را از درختواره انتخاب کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره گزارش PDF", "گزارش-باسکول.pdf", "PDF (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            document = self._build_current_report_document()
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            # Keep the PDF printer on its native page configuration; do not
            # construct a QPageSize object for the report-tree export path.
            printer.setOutputFileName(path)
            # Let the accepted QPrinter paper settings control pagination; avoid
            # a second, manually constructed document page-size object.
            document.print(printer)
            if not os.path.isfile(path) or os.path.getsize(path) < 500:
                raise RuntimeError("فایل PDF ساخته نشد یا خالی است.")
            with open(path, "rb") as handle:
                if not handle.read(5).startswith(b"%PDF-"):
                    raise RuntimeError("فایل خروجی، PDF معتبر نیست.")
            QMessageBox.information(self, "خروجی PDF", "فایل PDF با موفقیت ساخته شد.\\n{}".format(path))
        except Exception as exc:
            logging.exception("Report tree PDF export failed")
            QMessageBox.critical(self, "خطا در خروجی PDF", str(exc))

    def refresh_reports(self):
        remote_rows = []
        if self.workstation_role == "server" or is_sync_enabled():
            try:
                cases_url = "http://127.0.0.1:5000" if self.workstation_role == "server" else get_server_url()
                response = requests.get(cases_url + "/api/cases?limit=5000", timeout=3)
                response.raise_for_status()
                result = response.json()
                if result.get("success"):
                    remote_rows = result.get("cases", [])
            except Exception:
                remote_rows = []

        # پرونده محلی اولویت دارد تا نسخه تبدیل‌شده به ریال با نسخه قدیمی سرور جایگزین نشود.
        connection = get_connection()
        try:
            local_rows = [dict(row) for row in connection.execute(
                "SELECT case_uuid, case_number, created_at, payload_json FROM local_cases ORDER BY id DESC"
            ).fetchall()]
        finally:
            connection.close()

        rows = list(local_rows)
        known = set()
        for item in rows:
            try:
                payload = json.loads(item.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            known.add(payload.get("case_uuid") or item.get("case_number"))
        for item in remote_rows:
            payload = item.get("payload") or {}
            identity = item.get("case_uuid") or payload.get("case_uuid") or item.get("case_number")
            if identity not in known:
                rows.append(item)
                known.add(identity)
        rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        self.report_rows = rows
        self.report_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            try:
                payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            customer = (payload.get("customer") or {}).get("name", "")
            vehicle = (payload.get("vehicle") or {}).get("plate", "")
            weighing = payload.get("weighing") or {}
            sale = payload.get("sale") or {}
            values = [
                row.get("case_number", ""), format_jalali_date(self.case_business_timestamp(row, payload), include_time=True), customer, vehicle,
                weighing.get("net_weight_kg", row.get("net_weight", "")),
                "{:,.0f}".format(float(sale.get("total_amount", row.get("total_amount", 0))))
            ]
            for col, value in enumerate(values):
                self.report_table.setItem(r, col, QTableWidgetItem(to_persian_digits(value)))
        if self.report_rows and self.report_index < 0:
            self.report_index = 0
        self.previous_invoice_button.setEnabled(bool(self.report_rows) and self.report_index < len(self.report_rows) - 1)
        self.next_invoice_button.setEnabled(bool(self.report_rows) and self.report_index > 0)

    def open_daily_stats(self):
        """نمایش فاکتورها و بارنامه‌های امروز؛ انتخاب هر ردیف فقط برای مشاهده و چاپ است."""
        self.refresh_reports()
        today_raw = self.app_date_input.text().strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")).replace("-", "/")
        today_parts = tuple(int(x) for x in today_raw.split("/"))
        daily_rows = []
        for row in self.report_rows:
            payload = self.report_payload(row)
            if self.case_business_jalali_date(row, payload) == today_parts:
                daily_rows.append(row)

        dialog = QDialog(self)
        dialog.setWindowTitle("آمار روز | فاکتورها و بارنامه‌های تاریخ انتخاب‌شده")
        dialog.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        dialog.resize(920, 520)
        layout = QVBoxLayout(dialog)
        summary = QLabel(to_persian_digits("تاریخ انتخابی: {}  |  تعداد فاکتور و بارنامه: {}".format(today_raw, len(daily_rows))))
        layout.addWidget(summary)

        table = QTableWidget(max(1, len(daily_rows)), 7)
        table.setHorizontalHeaderLabels([
            "شماره بارنامه", "مشتری", "پلاک خودرو", "مصالح",
            "وزن خالص (کیلوگرم)", "مبلغ کل (ریال)", "تاریخ ثبت"
        ])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setAlternatingRowColors(True)
        for r, row in enumerate(daily_rows):
            payload = self.report_payload(row)
            customer = payload.get("customer") or {}
            vehicle = payload.get("vehicle") or {}
            product = payload.get("product") or {}
            weighing = payload.get("weighing") or {}
            sale = payload.get("sale") or {}
            values = [
                row.get("case_number") or payload.get("case_number") or "",
                customer.get("name") or "",
                vehicle.get("plate") or "",
                product.get("name") or "",
                "{:,.0f}".format(float(weighing.get("net_weight_kg") or 0)),
                "{:,.0f}".format(float(sale.get("total_amount") or row.get("total_amount") or 0)),
                to_persian_digits("{:04d}/{:02d}/{:02d}".format(*(self.case_business_jalali_date(row, payload) or today_parts))) + " " + str(self.case_business_timestamp(row, payload))[11:19]
            ]
            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(str(value)))
            table.item(r, 0).setData(Qt.ItemDataRole.UserRole, r)
        if not daily_rows:
            table.setSpan(0, 0, 1, 7)
            table.setItem(0, 0, QTableWidgetItem(to_persian_digits("برای تاریخ انتخاب‌شده بارنامه‌ای پیدا نشد. تعداد کل بارنامه‌های بارگذاری‌شده: {}".format(len(self.report_rows)))))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)

        hint = QLabel("برای مشاهده جزئیات، روی بارنامه دوبار کلیک کنید؛ اطلاعات فقط‌خواندنی باز می‌شود و امکان چاپ مجدد دارد.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        close_button = QPushButton("بستن")
        close_button.clicked.connect(dialog.accept)
        layout.addWidget(close_button)

        def open_selected_daily_invoice(row_index, column=0):
            if row_index < 0 or row_index >= len(daily_rows):
                return
            selected = daily_rows[row_index]
            try:
                global_index = next(
                    i for i, item in enumerate(self.report_rows)
                    if item is selected
                )
            except StopIteration:
                return
            self.report_index = global_index
            self.navigate_invoice(0)
            if getattr(self, "_history_mode", False):
                dialog.accept()

        table.cellDoubleClicked.connect(open_selected_daily_invoice)
        if daily_rows:
            table.selectRow(0)
        dialog.exec()

    def _set_history_mode(self, enabled):
        """نمایش سوابق؛ در سرور فقط رکورد انتخاب‌شده ویرایش می‌شود."""
        self._history_mode = bool(enabled)
        for widget in (
            self.customer_code_input, self.vehicle_combo, self.vehicle_plate_input, self.driver_name_input,
            self.driver_phone_input, self.sale_type,
            self.manual_tare, self.gross_weight_input, self.product_combo,
            self.unit_price, self.goods_amount_with_vat, self.vat_rate,
            self.freight_type, self.freight, self.discount
        ):
            widget.setEnabled(not enabled)
        # روی سرور هیچ مسیر شروع توزین یا صدور بارنامه جدید وجود ندارد.
        if self.workstation_role == "server":
            self.reset_button.setEnabled(False)
            self.save_button.setEnabled(bool(not enabled and getattr(self, "_editing_case_uuid", None)))
        else:
            self.reset_button.setEnabled(True)
            self.save_button.setEnabled(not enabled)
        # آمار روز حتی هنگام مشاهده بارنامه‌های قبلی نیز باید در دسترس باشد.
        self.refresh_button.setEnabled(True)
        self.print_template_button.setEnabled(True)
        self.print_button.setEnabled(bool(enabled and getattr(self, "last_case_data", None)))

    def navigate_invoice(self, direction):
        if not self.report_rows:
            self.refresh_reports()
        if not self.report_rows:
            QMessageBox.information(self, "پیمایش بارنامه", "هنوز بارنامه‌ای برای نمایش وجود ندارد.")
            return
        if self.report_index < 0:
            self.report_index = 0 if direction == 0 else (0 if direction < 0 else -1)
        target_index = self.report_index if direction == 0 else self.report_index + direction
        if target_index < 0 or target_index >= len(self.report_rows):
            return
        self.report_index = target_index
        row = self.report_rows[self.report_index]
        try:
            payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        if not payload and row.get("case_uuid") and (self.workstation_role == "server" or is_sync_enabled()):
            try:
                cases_url = "http://127.0.0.1:5000" if self.workstation_role == "server" else get_server_url()
                response = requests.get(cases_url + "/api/cases?limit=5000", timeout=3)
                response.raise_for_status()
                for item in response.json().get("cases", []):
                    if item.get("case_uuid") == row.get("case_uuid") or item.get("case_number") == row.get("case_number"):
                        payload = item.get("payload") or item
                        break
            except Exception:
                pass
        if not payload:
            QMessageBox.warning(self, "بارنامه", "اطلاعات کامل این بارنامه در دسترس نیست.")
            return

        self.last_case_data = payload
        self.current_case_uuid = row.get("case_uuid") or payload.get("case_uuid")
        self.current_case_number = row.get("case_number") or payload.get("case_number")
        self._editing_case_uuid = None
        self._editing_case_number = None
        self._set_history_mode(True)
        inputs = payload.get("invoice_inputs") or {}
        customer = payload.get("customer") or {}
        vehicle = payload.get("vehicle") or {}
        driver = payload.get("driver") or {}
        product = payload.get("product") or {}
        sale = payload.get("sale") or {}
        weighing = payload.get("weighing") or {}

        def select_by_data(combo, value, fallback_text=None):
            # شناسه‌های داخلی در رایانه باسکول و سرور ممکن است متفاوت باشند؛
            # در صورت عدم تطابق ID، رکورد با نام/پلاک طبیعی پیدا می‌شود.
            index = combo.findData(value)
            if index < 0 and fallback_text:
                index = combo.findText(str(fallback_text))
            if index >= 0:
                previous = combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(previous)

        customer_id = inputs.get("customer_id", customer.get("id"))
        vehicle_id = inputs.get("vehicle_id", vehicle.get("id"))
        product_id = inputs.get("product_id", product.get("id"))
        select_by_data(self.customer_combo, customer_id, inputs.get("customer_name") or customer.get("name"))
        select_by_data(self.vehicle_combo, vehicle_id, inputs.get("vehicle_plate") or vehicle.get("plate"))
        select_by_data(self.product_combo, product_id, inputs.get("product_name") or product.get("name"))
        self._last_vehicle_id = self.vehicle_combo.currentData()

        self.customer_code_input.setText(to_persian_digits(inputs.get("customer_code") or customer.get("code") or ""))
        self.vehicle_plate_input.setText(to_persian_digits(inputs.get("vehicle_plate") or vehicle.get("plate") or ""))
        self.customer_name_label.setText(str(inputs.get("customer_name") or customer.get("name") or "—"))
        self.driver_name_input.setText(str(inputs.get("driver_name") or driver.get("name") or ""))
        self.driver_phone_input.setText(to_persian_digits(inputs.get("driver_phone") or driver.get("phone") or ""))
        self.destination_label.setText(str(inputs.get("destination") or customer.get("destination") or vehicle.get("destination") or "—"))

        sale_type = inputs.get("sale_type") or sale.get("sale_type")
        idx = self.sale_type.findData(sale_type)
        if idx >= 0:
            self.sale_type.setCurrentIndex(idx)
            self.sale_type_display.setText(self.sale_type.currentText())

        # پشتیبانی از بارنامه‌های قدیمی که invoice_inputs ندارند.
        tare = int(float(inputs.get("tare_weight_kg") or weighing.get("tare_weight_kg") or weighing.get("second_weight_kg") or 0))
        gross = int(float(inputs.get("gross_weight_kg") or weighing.get("gross_weight_kg") or weighing.get("first_weight_kg") or 0))
        net = int(float(inputs.get("net_weight_kg") or weighing.get("net_weight_kg") or max(0, gross - tare)))
        self.manual_tare.setValue(tare)
        self.gross_weight_input.setValue(gross)
        self.net_value.setText(to_persian_digits("{:,}".format(net)))
        self.tare_captured_from_scale = True
        self.gross_captured_from_scale = True

        self.unit_price.setValue(float(inputs.get("unit_price_rial_per_ton", product.get("default_price", 0)) or 0))
        legacy_vat = float(sale.get("vat_amount") or 0)
        if not legacy_vat:
            legacy_vat = max(0, float(sale.get("goods_amount_with_vat") or 0) - float(sale.get("amount_without_vat") or 0))
        self.goods_amount_with_vat.setValue(float(inputs.get("vat_amount_rial", legacy_vat) or 0))
        self.vat_rate.setValue(float(inputs.get("vat_rate_percent", sale.get("vat_rate", 0)) or 0))
        freight_type = inputs.get("freight_type") or sale.get("freight_type") or "بدون حمل"
        idx = self.freight_type.findText(str(freight_type))
        self.freight_type.setCurrentIndex(idx if idx >= 0 else 0)
        self.freight.setValue(float(inputs.get("freight_amount_rial", sale.get("freight_amount", 0)) or 0))
        self.discount.setValue(float(inputs.get("discount_amount_rial", sale.get("discount_amount", 0)) or 0))
        total = float(inputs.get("total_amount_rial", sale.get("total_amount", 0)) or 0)
        self.total_value.setText(to_persian_digits("{:,.0f}".format(total)))
        self.master_selection_label.setText(to_persian_digits("بارنامه انتخاب‌شده (فقط مشاهده): {}".format(row.get("case_number", payload.get("case_number", "")))))
        self.print_button.setEnabled(True)
        self.previous_invoice_button.setEnabled(self.report_index < len(self.report_rows) - 1)
        self.next_invoice_button.setEnabled(self.report_index > 0)

    def enable_server_case_edit(self):
        """بازکردن بارنامه موجود برای اصلاح در سرور؛ بدون امکان صدور رکورد تازه."""
        if self.workstation_role != "server":
            return
        if not getattr(self, "current_case_uuid", None) or not getattr(self, "last_case_data", None):
            QMessageBox.information(self, "ویرایش بارنامه", "ابتدا یک بارنامه را از سوابق انتخاب کنید.")
            return
        self._editing_case_uuid = self.current_case_uuid
        self._editing_case_number = self.current_case_number
        self._set_history_mode(False)
        self.save_button.setText("💾 ذخیره اصلاحات همین بارنامه")
        self.save_button.setEnabled(True)
        self.master_selection_label.setText(to_persian_digits("حالت اصلاح بارنامه {} فعال است؛ شماره و شناسه بارنامه حفظ می‌شود.".format(self._editing_case_number or "")))
        self.tabs.setCurrentWidget(self.invoice_tab)

    def closeEvent(self, event):
        if hasattr(self, "scale_worker") and self.scale_worker.isRunning():
            self.scale_worker.stop()
        if getattr(self, "server_httpd", None) is not None:
            self.server_httpd.shutdown()
            self.server_httpd.server_close()
        event.accept()


def main(workstation_role="scale"):
    logging.info("Starting main() with workstation_role=%s", workstation_role)
    # تنظیم لازم برای استفاده امن از Qt WebEngine در برنامه دسکتاپ.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    # فقط نسخه اصلی باسکول ساخته و اجرا می‌شود.
    logging.info("Creating QApplication")
    app = QApplication([sys.argv[0]])
    app.setApplicationName("معدن زرین ماسه")
    app.setWindowIcon(application_icon())
    QLocale.setDefault(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setFont(QFont("Tahoma", 10))
    app.setStyleSheet("")
    gold_theme_filter = GoldBlackWindowThemeFilter(app)
    app.installEventFilter(gold_theme_filter)
    app._gold_theme_filter = gold_theme_filter
    logging.info("Initializing application settings")
    init_settings()
    logging.info("Starting application authentication")
    if not authenticate_application():
        logging.info("Authentication cancelled or rejected")
        return
    logging.info("Authentication successful; building main window")
    # ظاهر صفحه صدور فاکتور فقط از stylesheet داخلی همان صفحه گرفته می‌شود.
    parent = QMainWindow()
    parent.setWindowTitle("معدن زرین ماسه")
    parent.setWindowIcon(application_icon())
    parent.resize(1000, 700)
    parent.setMinimumSize(920, 660)
    mdi = QMdiArea()
    mdi.setViewMode(QMdiArea.ViewMode.SubWindowView)
    parent.setCentralWidget(mdi)

    # پنل اتصال شبکه در پنجره والد؛ چراغ فقط پس از پاسخ واقعی API سبز می‌شود.
    main_menu = parent.menuBar().addMenu("منو")
    connection_menu = main_menu.addMenu("اتصال")
    connection_led = QLabel("●")
    connection_led.setMinimumWidth(24)
    connection_led.setAlignment(Qt.AlignmentFlag.AlignCenter)
    connection_led.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 15pt; padding: 0 6px;")
    parent.menuBar().setCornerWidget(connection_led, Qt.Corner.TopLeftCorner)

    def save_connection_setting(key, value):
        connection = get_connection()
        try:
            connection.execute(
                "INSERT INTO client_settings(setting_key,setting_value) VALUES(?,?) "
                "ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value",
                (key, str(value))
            )
            connection.commit()
        finally:
            connection.close()

    def set_connection_state(connected, detail=""):
        connection_led.setText("●")
        if connected:
            connection_led.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 15pt; padding: 0 6px;")
            connection_led.setToolTip("ارتباط واقعی با سرور برقرار است.")
        else:
            connection_led.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 15pt; padding: 0 6px;")
            connection_led.setToolTip(detail or "IP سرور، روشن بودن سرور، پورت 5000 و فایروال را بررسی کنید.")

    def check_network_connection():
        if workstation_role == "server":
            seen = getattr(server_backend, "LAST_CLIENT_SEEN", None)
            age = 9999
            if seen:
                try:
                    age = (datetime.now() - datetime.fromisoformat(seen)).total_seconds()
                except Exception:
                    age = 9999
            if age <= 20:
                connection_led.setStyleSheet("color: #16a34a; font-size: 15pt; padding: 0 6px;")
                connection_led.setToolTip("ارتباط باسکول برقرار است؛ آخرین ارتباط: {}".format(seen))
            else:
                connection_led.setStyleSheet("color: #dc2626; font-size: 15pt; padding: 0 6px;")
                connection_led.setToolTip("در ۲۰ ثانیه اخیر ارتباطی از باسکول دریافت نشده است.")
            return
        # تا زمانی که IP یک‌بار ذخیره نشده، هیچ آدرس پیش‌فرضی امتحان نمی‌شود.
        if not is_sync_enabled():
            set_connection_state(False, "برای شروع، IP سرور را یک‌بار از دکمه «ثبت IP / اتصال» وارد کنید.")
            return
        if hasattr(parent, "_connection_worker") and parent._connection_worker.isRunning():
            return
        parent._connection_worker = NetworkCheckWorker(get_server_url(), parent)
        parent._connection_worker.result_ready.connect(set_connection_state)
        parent._connection_worker.start()

    def connect_to_server():
        if workstation_role == "server":
            QMessageBox.information(
                parent, "اتصال باسکول",
                "سرور روی پورت 5000 آماده دریافت درخواست است. در برنامه باسکول، IP این رایانه را در منوی اتصال وارد کنید."
            )
            check_network_connection()
            return
        current = get_server_url().rstrip("/") if is_sync_enabled() else ""
        address, accepted = QInputDialog.getText(
            parent, "اتصال به سرور", "IP رایانه سرور (پورت 5000 به‌صورت خودکار اضافه می‌شود):",
            QLineEdit.EchoMode.Normal, current
        )
        if not accepted:
            return
        address = address.strip()
        if not address:
            set_connection_state(False, "آدرس سرور وارد نشده است.")
            return
        if not address.startswith(("http://", "https://")):
            address = "http://" + address
        if address.rsplit(":", 1)[-1].isdigit() is False:
            address += ":5000"
        address = address.rstrip("/")
        save_connection_setting("server_url", address)
        save_connection_setting("sync_enabled", "1")
        check_network_connection()

    connection_menu.addAction("اتصال", connect_to_server)
    connection_menu.addAction("بررسی وضعیت", check_network_connection)
    connection_timer = QTimer(parent)
    connection_timer.timeout.connect(check_network_connection)
    if workstation_role == "scale":
        connection_timer.start(5000)
        if is_sync_enabled():
            # IP ذخیره‌شده پس از هر بار اجرای برنامه خودکار بررسی و متصل می‌شود.
            QTimer.singleShot(0, check_network_connection)
            set_connection_state(False, "در حال برقراری خودکار ارتباط با IP ذخیره‌شده...")
        else:
            set_connection_state(False, "IP سرور را فقط یک‌بار با دکمه «ثبت IP / اتصال» وارد کنید.")
    else:
        # وضعیت LED سرور از آخرین درخواست واقعی باسکول به API محاسبه می‌شود.
        connection_timer.start(5000)
        QTimer.singleShot(0, check_network_connection)

    child = MineralScaleWindow(workstation_role)
    if workstation_role == "scale":
        main_menu.addAction("ثبت", child.save_button.click)
    share_menu = main_menu.addMenu("ارسال فاکتور")
    share_menu.addAction("مشتری‌ها", lambda: child.open_invoice_sharing("customer"))
    share_menu.addAction("خودروها", lambda: child.open_invoice_sharing("vehicle"))
    subwindow = mdi.addSubWindow(child)
    subwindow.setWindowTitle("پنجره مدیریت و چاپ بارنامه‌ها" if workstation_role == "server" else "پنجره کاری توزین و صدور بارنامه")
    subwindow.setWindowFlags(Qt.WindowType.SubWindow | Qt.WindowType.CustomizeWindowHint | Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowCloseButtonHint)
    subwindow.setStyleSheet("QMdiSubWindow { border: 2px solid #d6a52a; background: #080706; }")
    light_invoice_style = child.invoice_tab.styleSheet()
    light_scale_style = child.scale_display_frame.styleSheet()
    light_net_style = child.net_value.styleSheet()

    def apply_application_theme(dark):
        app.setStyleSheet(GOLD_BLACK_THEME if dark else "")
        child.invoice_tab.setStyleSheet("" if dark else light_invoice_style)
        child.scale_display_frame.setStyleSheet("" if dark else light_scale_style)
        child.net_value.setStyleSheet("" if dark else light_net_style)
        subwindow.setStyleSheet(
            "QMdiSubWindow { border: 2px solid #d6a52a; background: #080706; }"
            if dark else
            "QMdiSubWindow { border: 1px solid #cbd8e5; background: #f3f6fa; }"
        )

    theme_menu = parent.menuBar().addMenu("تم")
    theme_group = QActionGroup(theme_menu)
    theme_group.setExclusive(True)
    light_theme_action = theme_menu.addAction("تم روشن")
    dark_theme_action = theme_menu.addAction("تم تاریک")
    for theme_action in (light_theme_action, dark_theme_action):
        theme_action.setCheckable(True)
        theme_group.addAction(theme_action)
    light_theme_action.setChecked(True)
    light_theme_action.triggered.connect(lambda checked=False: apply_application_theme(False))
    dark_theme_action.triggered.connect(lambda checked=False: apply_application_theme(True))
    apply_application_theme(False)

    subwindow.resize(900, 620)
    subwindow.setMinimumSize(860, 580)
    child.show()
    parent.show()
    subwindow.show()
    logging.info("Entering Qt event loop")
    sys.exit(app.exec())


if __name__ == "__main__":
    main("server" if "--server" in sys.argv else "scale")