# -*- coding: utf-8 -*-
"""Gregorian/Jalali date conversion helpers and a Jalali text date editor."""
from datetime import date
from PyQt6.QtCore import QDate, pyqtSignal, QRegularExpression
from PyQt6.QtWidgets import QLineEdit
from PyQt6.QtGui import QRegularExpressionValidator


def to_persian_digits(value):
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def gregorian_to_jalali(gy, gm, gd):
    g_days = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy, gm, gd = int(gy) - 1600, int(gm), int(gd)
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
        jm, jd = 1 + day_no // 31, 1 + day_no % 31
    else:
        jm, jd = 7 + (day_no - 186) // 30, 1 + (day_no - 186) % 30
    return jy, jm, jd


def jalali_to_gregorian(jy, jm, jd):
    jy, jm, jd = int(jy), int(jm), int(jd)
    if not 1 <= jm <= 12 or not 1 <= jd <= (31 if jm <= 6 else 30):
        raise ValueError("تاریخ شمسی نامعتبر است.")
    jy -= 979
    days = 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + 78 + jd
    days += (jm - 1) * 31 if jm <= 6 else 186 + (jm - 7) * 30
    gy = 1600 + 400 * (days // 146097)
    days %= 146097
    leap = True
    if days >= 36525:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
        else:
            leap = False
    gy += 4 * (days // 1461)
    days %= 1461
    if days >= 366:
        leap = False
        days -= 1
        gy += days // 365
        days %= 365
    gd = days + 1
    month_days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 1
    while gm <= 12 and gd > month_days[gm - 1]:
        gd -= month_days[gm - 1]
        gm += 1
    return date(gy, gm, gd)


def format_jalali_date(value, include_time=False):
    if not value:
        return ""
    raw = str(value).strip()
    try:
        parsed = __import__("datetime").datetime.fromisoformat(raw.replace("Z", "+00:00"))
        gy, gm, gd = parsed.year, parsed.month, parsed.day
        time_text = parsed.strftime(" %H:%M:%S") if include_time and ("T" in raw or " " in raw) else ""
    except (TypeError, ValueError):
        try:
            parts = raw[:10].replace("/", "-").split("-")
            gy, gm, gd = (int(x) for x in parts[:3])
            time_text = ""
        except (TypeError, ValueError):
            return to_persian_digits(raw)
    jy, jm, jd = gregorian_to_jalali(gy, gm, gd)
    return to_persian_digits("{:04d}/{:02d}/{:02d}{}".format(jy, jm, jd, time_text))


class JalaliDateInput(QLineEdit):
    dateChanged = pyqtSignal(QDate)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._date = QDate.currentDate()
        self.setReadOnly(False)
        self.setEnabled(True)
        self.setMaxLength(10)
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r"[0-9۰-۹]{0,4}(?:[/\-][0-9۰-۹]{0,2}){0,2}"), self))
        self.editingFinished.connect(self._commit_text)
        self.setDate(self._date)

    def setDate(self, value):
        self._date = QDate(value)
        pydate = self._date.toPyDate()
        jy, jm, jd = gregorian_to_jalali(pydate.year, pydate.month, pydate.day)
        self.setText(to_persian_digits("{:04d}/{:02d}/{:02d}".format(jy, jm, jd)))

    def date(self):
        # Commit typed Jalali text before any caller reads the date (e.g. saving a bill).
        self._commit_text()
        return QDate(self._date)

    def _commit_text(self):
        raw = self.text().strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")).replace("-", "/")
        try:
            jy, jm, jd = (int(part) for part in raw.replace("-", "/").split("/"))
            pydate = jalali_to_gregorian(jy, jm, jd)
            new_date = QDate(pydate.year, pydate.month, pydate.day)
            if not new_date.isValid():
                raise ValueError("invalid date")
            self._date = new_date
            # Normalize a successfully entered date to the standard Persian display.
            self.setDate(new_date)
            self.dateChanged.emit(QDate(new_date))
        except (ValueError, TypeError):
            self.setDate(self._date)
