# -*- coding: utf-8 -*-
"""Shared password and creator-recovery gate for the scale and server apps."""
import hashlib
import hmac
import secrets

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QHBoxLayout,
    QWidget, QStackedWidget, QMessageBox
)
from modules.settings import get_setting, set_setting

# The creator's fixed recovery key is stored as a PBKDF2 digest, never plaintext.
_RECOVERY_SALT = bytes.fromhex("9f2b1c7d4a6e8f013579bdf02468ace0")
_RECOVERY_DIGEST = "891d2d5492771ff93c8c2a863ac6fc2134b7ca30fa5ac8cf7ec823f3bc0bfe15"


def _digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000).hex()


def _is_recovery_key(password):
    try:
        return hmac.compare_digest(_digest(password, _RECOVERY_SALT), _RECOVERY_DIGEST)
    except (AttributeError, TypeError, ValueError):
        return False


def _save_password(password):
    salt = secrets.token_bytes(16)
    set_setting("app_login_salt", salt.hex())
    set_setting("app_login_hash", _digest(password, salt))


def authenticate_application(parent=None):
    """Show one consistent login/recovery page in both desktop applications."""
    stored_hash = get_setting("app_login_hash", "")
    dialog = QDialog(parent)
    dialog.setWindowTitle("ورود و بازیابی رمز عبور | معدن زرین ماسه")
    dialog.setLayoutDirection(Qt.RightToLeft)
    dialog.setMinimumWidth(440)
    root = QVBoxLayout(dialog)
    root.setContentsMargins(22, 18, 22, 18)
    root.setSpacing(12)

    title = QLabel("ورود به برنامه")
    title.setStyleSheet("font-size: 15pt; font-weight: 700;")
    root.addWidget(title)

    explanation = QLabel(
        "رمز عبور برنامه را وارد کنید. در صورت فراموشی رمز، از گزینه بازیابی استفاده کنید. "
        "کلید بازیابی ثابت در اختیار سازنده نرم‌افزار است."
    )
    explanation.setWordWrap(True)
    root.addWidget(explanation)

    pages = QStackedWidget()
    root.addWidget(pages)

    def password_field(placeholder):
        field = QLineEdit()
        field.setEchoMode(QLineEdit.Password)
        field.setMaxLength(32767)
        field.setPlaceholderText(placeholder)
        field.setMinimumHeight(34)
        return field

    # Login page
    login_page = QWidget()
    login_layout = QVBoxLayout(login_page)
    login_layout.setContentsMargins(0, 4, 0, 0)
    login_input = password_field("رمز عبور")
    login_layout.addWidget(login_input)
    login_buttons = QHBoxLayout()
    login_button = QPushButton("ورود")
    login_button.setDefault(True)
    forgot_button = QPushButton("فراموشی رمز عبور")
    login_buttons.addWidget(login_button)
    login_buttons.addWidget(forgot_button)
    login_layout.addLayout(login_buttons)
    pages.addWidget(login_page)

    # First-run password setup page
    setup_page = QWidget()
    setup_layout = QVBoxLayout(setup_page)
    setup_layout.setContentsMargins(0, 4, 0, 0)
    setup_layout.addWidget(QLabel("برای اولین اجرا، یک رمز دلخواه تعریف کنید. محدودیت حداقل یا حداکثر طول اختصاصی وجود ندارد."))
    setup_password = password_field("رمز عبور جدید")
    setup_confirm = password_field("تکرار رمز عبور جدید")
    setup_layout.addWidget(setup_password)
    setup_layout.addWidget(setup_confirm)
    setup_buttons = QHBoxLayout()
    setup_save = QPushButton("ثبت رمز و ورود")
    setup_cancel = QPushButton("انصراف")
    setup_buttons.addWidget(setup_save)
    setup_buttons.addWidget(setup_cancel)
    setup_layout.addLayout(setup_buttons)
    pages.addWidget(setup_page)

    # Recovery page
    recovery_page = QWidget()
    recovery_layout = QVBoxLayout(recovery_page)
    recovery_layout.setContentsMargins(0, 4, 0, 0)
    recovery_help = QLabel(
        "اگر رمز محلی را فراموش کرده‌اید، کلید یکتای بازیابی سازنده را وارد کنید؛ "
        "پس از تأیید، می‌توانید رمز محلی جدیدی تعیین کنید."
    )
    recovery_help.setWordWrap(True)
    recovery_layout.addWidget(recovery_help)
    recovery_input = password_field("کلید بازیابی سازنده")
    recovery_new = password_field("رمز عبور جدید")
    recovery_confirm = password_field("تکرار رمز عبور جدید")
    recovery_layout.addWidget(recovery_input)
    recovery_layout.addWidget(recovery_new)
    recovery_layout.addWidget(recovery_confirm)
    recovery_buttons = QHBoxLayout()
    recovery_save = QPushButton("تأیید و ذخیره رمز جدید")
    recovery_back = QPushButton("بازگشت به ورود")
    recovery_buttons.addWidget(recovery_save)
    recovery_buttons.addWidget(recovery_back)
    recovery_layout.addLayout(recovery_buttons)
    pages.addWidget(recovery_page)

    def show_error(title_text, message):
        QMessageBox.warning(dialog, title_text, message)

    def do_login():
        password = login_input.text()
        if not password:
            show_error("ورود", "رمز عبور را وارد کنید.")
            return
        if _is_recovery_key(password):
            dialog.accept()
            return
        try:
            salt = bytes.fromhex(get_setting("app_login_salt", ""))
            valid = bool(stored_hash) and hmac.compare_digest(_digest(password, salt), stored_hash)
        except (ValueError, TypeError):
            valid = False
        if valid:
            dialog.accept()
        else:
            show_error("ورود ناموفق", "رمز عبور صحیح نیست. در صورت فراموشی، گزینه بازیابی رمز عبور را انتخاب کنید.")
            login_input.selectAll()
            login_input.setFocus()

    def save_setup():
        password = setup_password.text()
        if not password:
            show_error("رمز نامعتبر", "رمز عبور نمی‌تواند خالی باشد.")
            return
        if password != setup_confirm.text():
            show_error("عدم تطابق", "تکرار رمز عبور با رمز جدید یکسان نیست.")
            return
        _save_password(password)
        dialog.accept()

    def save_recovery():
        if not _is_recovery_key(recovery_input.text()):
            show_error("بازیابی ناموفق", "کلید بازیابی معتبر نیست.")
            recovery_input.selectAll()
            recovery_input.setFocus()
            return
        password = recovery_new.text()
        if not password:
            show_error("رمز نامعتبر", "رمز عبور جدید نمی‌تواند خالی باشد.")
            return
        if password != recovery_confirm.text():
            show_error("عدم تطابق", "تکرار رمز عبور با رمز جدید یکسان نیست.")
            return
        _save_password(password)
        QMessageBox.information(dialog, "بازیابی رمز", "رمز عبور جدید ذخیره شد.")
        dialog.accept()

    login_button.clicked.connect(do_login)
    login_input.returnPressed.connect(do_login)
    forgot_button.clicked.connect(lambda: pages.setCurrentWidget(recovery_page))
    setup_save.clicked.connect(save_setup)
    setup_cancel.clicked.connect(dialog.reject)
    recovery_save.clicked.connect(save_recovery)
    recovery_back.clicked.connect(lambda: pages.setCurrentWidget(login_page))

    if stored_hash:
        pages.setCurrentWidget(login_page)
        login_input.setFocus()
    else:
        title.setText("تعریف رمز عبور اولیه")
        pages.setCurrentWidget(setup_page)
        setup_password.setFocus()

    return dialog.exec_() == QDialog.Accepted
