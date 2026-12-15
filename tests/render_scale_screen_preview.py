# -*- coding: utf-8 -*-
"""Render a safe, database-free screenshot of the real scale invoice UI."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QLocale
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication, QMainWindow, QMdiArea, QLabel

import main as app_module


def main():
    # Keep this preview isolated: no database writes, serial ports, or sync requests.
    app_module.init_db = lambda: None
    app_module.init_master_data = lambda: None
    app_module.init_settings = lambda: None
    app_module.get_setting = lambda key, default=None: default
    app_module.set_setting = lambda *args, **kwargs: None
    app_module.run_sync_loop = lambda: None
    app_module.MineralScaleWindow.ensure_default_products = lambda self: None
    app_module.MineralScaleWindow.refresh_all = lambda self: None
    app_module.MineralScaleWindow.start_scale_connection = lambda self: None

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([])
    app.setApplicationName("Mineral Zarin UI Preview")
    QLocale.setDefault(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    font_path = os.environ.get("UI_PREVIEW_FONT_PATH")
    if font_path:
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id < 0:
            raise RuntimeError("Could not load the Persian preview font: {}".format(font_path))
        font_families = QFontDatabase.applicationFontFamilies(font_id)
        if not font_families:
            raise RuntimeError("The preview font file did not expose a font family.")
        preview_font = font_families[0]
    else:
        available_fonts = {name.casefold(): name for name in QFontDatabase.families()}
        preview_font = (
            available_fonts.get("tahoma")
            or available_fonts.get("segoe ui")
            or available_fonts.get("arial")
            or "sans-serif"
        )
    app.setFont(QFont(preview_font, 10))
    print("Preview font: {}".format(preview_font))

    parent = QMainWindow()
    parent.setWindowTitle("معدن زرین ماسه")
    parent.setWindowIcon(app_module.application_icon())
    parent.setMinimumSize(760, 520)
    parent.setGeometry(0, 0, 1366, 768)

    mdi = QMdiArea()
    mdi.setViewMode(QMdiArea.ViewMode.SubWindowView)
    parent.setCentralWidget(mdi)

    menu = parent.menuBar().addMenu("منو")
    menu.addMenu("اتصال")
    connection_led = QLabel("●")
    connection_led.setMinimumWidth(24)
    connection_led.setAlignment(Qt.AlignmentFlag.AlignCenter)
    connection_led.setStyleSheet(
        "color: #dc2626; font-weight: bold; font-size: 15pt; padding: 0 6px;"
    )
    parent.menuBar().setCornerWidget(connection_led, Qt.Corner.TopLeftCorner)

    child = app_module.MineralScaleWindow("scale")
    child.customer_code_input.setText("۱۲۳۴۵")
    child.vehicle_plate_input.setText("۱۸ ۳۴پ۵۴۳")
    child.driver_name_input.setText("علی رضایی")
    child.driver_phone_input.setText("۰۹۱۲۱۲۳۴۵۶۷")
    child.customer_name_label.setText("شرکت نمونه")
    child.destination_label.setText("کارگاه پروژه")
    child.product_combo.addItem("شن بادامی")
    child.unit_price.setValue(350000)
    child.manual_tare.setValue(12000)
    child.gross_weight_input.setValue(38500)
    child.vat_rate.setValue(10)
    child.freight_type.setCurrentText("حمل با خودرو")
    child.freight.setValue(2500000)
    child.discount.setValue(0)
    child.scale_overlay_weight.display(38500)
    child.update_totals()

    subwindow = mdi.addSubWindow(child)
    subwindow.setWindowTitle("پنجره کاری توزین و صدور بارنامه")
    subwindow.setWindowFlags(
        Qt.WindowType.SubWindow
        | Qt.WindowType.CustomizeWindowHint
        | Qt.WindowType.WindowTitleHint
        | Qt.WindowType.WindowCloseButtonHint
    )
    subwindow.setStyleSheet(
        "QMdiSubWindow { border: 2px solid #526579; background: #ffffff; }"
    )
    parent.showMaximized()
    subwindow.setFixedSize(1100, 670)
    child.show()
    app.processEvents()
    subwindow.move(
        max(0, (mdi.viewport().width() - subwindow.width()) // 2),
        max(0, (mdi.viewport().height() - subwindow.height()) // 2),
    )
    subwindow.show()
    app.processEvents()
    app.processEvents()

    output_dir = Path("artifacts")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Standard desktop preview, using the same maximized MDI workspace as the app.
    output = output_dir / "scale-screen-preview.png"
    if not parent.grab().save(str(output), "PNG"):
        raise RuntimeError("Could not save the standard scale screen preview.")
    print("Saved standard preview to {}".format(output))

    # Check a second standard desktop size without introducing scroll areas.
    parent.resize(1280, 800)
    app.processEvents()
    compact_output = output_dir / "scale-screen-preview-1280.png"
    if not parent.grab().save(str(compact_output), "PNG"):
        raise RuntimeError("Could not save the 1280x800 scale screen preview.")
    print("Saved 1280x800 preview to {}".format(compact_output))


if __name__ == "__main__":
    main()
