# -*- coding: utf-8 -*-
"""Regression checks for manually entered Jalali dates and Persian UI digits."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QLocale
from PyQt6.QtGui import QValidator
from PyQt6.QtWidgets import QApplication, QDoubleSpinBox, QSpinBox

from modules.jalali import JalaliDateInput

app = QApplication.instance() or QApplication([])

date_input = JalaliDateInput()
state, _, _ = date_input.validator().validate("۱۴۰۵/۰۹/۱۸", 10)
assert state == QValidator.State.Acceptable, "Persian Jalali date must be accepted"
state, _, _ = date_input.validator().validate("1405/09/18", 10)
assert state == QValidator.State.Acceptable, "Latin digits must be accepted in the working-date editor"
date_input.setText("1405/09/18")
date_input._commit_text()
assert date_input.text() == "۱۴۰۵/۰۹/۱۸", "Latin-digit manual date must be committed and normalized to Persian digits"
assert date_input.date().isValid(), "Manually entered Jalali date must produce a valid QDate"

persian_locale = QLocale(QLocale.Language.Persian, QLocale.Country.Iran)
for widget_type in (QSpinBox, QDoubleSpinBox):
    widget = widget_type()
    widget.setLocale(persian_locale)
    widget.setRange(0, 999999999)
    widget.setValue(123456)
    shown = widget.text()
    assert any(ch in shown for ch in "۱۲۳۴۵۶"), (
        "{} did not render Persian digits: {!r}".format(widget_type.__name__, shown)
    )
    assert not any(ch in shown for ch in "0123456789"), (
        "{} rendered Latin digits: {!r}".format(widget_type.__name__, shown)
    )

for filename in ("main.py", "server_ui.py"):
    source = Path(filename).read_text(encoding="utf-8")
    assert "self.app_date_input = JalaliDateInput()" in source, (
        "{} is missing the Persian working-date field".format(filename)
    )
    assert "QLocale.setDefault(QLocale(QLocale.Language.Persian, QLocale.Country.Iran))" in source, (
        "{} does not set the Persian Qt locale".format(filename)
    )
    assert 'customer_code_label_layout.addWidget(QLabel("کد مشتری:"))' in source
    assert 'customer_code_label_layout.addWidget(QLabel("🆔"))' in source
    assert source.index('customer_code_label_layout.addWidget(QLabel("کد مشتری:"))') < source.index(
        'customer_code_label_layout.addWidget(QLabel("🆔"))'
    ), "Customer-code icon must follow its label in RTL reading order"
    assert 'self.net_value.setText(to_persian_digits("{:,}".format(values[2])))' in source, (
        "{} must display net weight without the removed kilogram suffix".format(filename)
    )
    assert 'self.total_value.setText(to_persian_digits("{:,.0f}".format(' in source
    assert 'self.scale_overlay_weight.display(to_persian_digits(' not in source, (
        "Live scale display must remain unchanged"
    )

print("Persian UI validation passed: manual Jalali date entry, RTL label order, and Persian numeric display.")
