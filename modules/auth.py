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
from modules.settings import get_setting, get_connection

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
    password_hash = _digest(password, salt)
    # Store salt and hash in one transaction so another app instance can
    # never observe a mismatched pair while a password is being changed.
    connection = get_connection()
    try:
        now = __import__("datetime").datetime.now().isoformat(timespec="seconds")
        for key, value in (("app_login_salt", salt.hex()), ("app_login_hash", password_hash)):
            connection.execute(
                "INSERT INTO app_settings(setting_key, setting_value, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value, updated_at=excluded.updated_at",
                (key, value, now),
            )
        connection.commit()
    finally:
        connection.close()

def authenticate_application(parent=None):
    """Compact, branded login and recovery dialog shared by both desktop apps."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("ورود امن | معدن زرین ماسه")
    dialog.setLayoutDirection(Qt.RightToLeft)
    dialog.setFixedWidth(300)
    dialog.setStyleSheet("""
        QDialog {
            background: #f1f5fb;
            border: 1px solid #cbd8e8;
            border-radius: 16px;
        }
        QLabel { color: #24364b; font-size: 9pt; }
        QLabel#hero {
            color: white; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #123b67, stop:0.55 #1769aa, stop:1 #18a0a6);
            border-radius: 12px; padding: 8px 8px;
            font-size: 12pt; font-weight: 800;
        }
        QLabel#subtitle { color: #dceaf7; font-size: 8pt; }
        QLabel#hint { color: #60748b; font-size: 8pt; }
        QLineEdit {
            background: white; color: #172b43; border: 1px solid #c8d5e4;
            border-radius: 8px; padding: 5px 8px; min-height: 19px;
            selection-background-color: #1769aa; font-size: 9pt;
        }
        QLineEdit:focus { border: 2px solid #2785c5; }
        QPushButton {
            color: #23415f; background: #e2eaf4; border: 1px solid #cad7e6;
            border-radius: 8px; padding: 5px 8px; min-height: 22px;
            font-size: 8pt; font-weight: 700;
        }
        QPushButton:hover { background: #d4e4f4; }
        QPushButton#primary {
            color: white; border: 0;
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #1769aa, stop:1 #168b91);
        }
        QPushButton#primary:hover {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #12578f, stop:1 #11777d);
        }
        QStackedWidget { background: transparent; }
    """)
    root = QVBoxLayout(dialog)
    root.setContentsMargins(10, 9, 10, 9)
    root.setSpacing(5)

    hero = QLabel("🔐  معدن زرین ماسه | ورود")
    hero.setObjectName("hero")
    hero.setAlignment(Qt.AlignCenter)
    root.addWidget(hero)

    pages = QStackedWidget()
    root.addWidget(pages)

    def password_field(placeholder):
        field = QLineEdit()
        field.setEchoMode(QLineEdit.Password)
        field.setMaxLength(32767)
        field.setPlaceholderText("🔑  " + placeholder)
        return field

    login_page = QWidget()
    login_layout = QVBoxLayout(login_page)
    login_layout.setContentsMargins(2, 3, 2, 2)
    login_layout.setSpacing(5)
    login_input = password_field("رمز عبور")
    login_layout.addWidget(login_input)
    login_buttons = QHBoxLayout()
    login_button = QPushButton("✓  ورود")
    login_button.setObjectName("primary")
    login_button.setDefault(True)
    forgot_button = QPushButton("؟  فراموشی رمز")
    login_buttons.addWidget(login_button, 1)
    login_buttons.addWidget(forgot_button, 1)
    login_layout.addLayout(login_buttons)
    pages.addWidget(login_page)

    setup_page = QWidget()
    setup_layout = QVBoxLayout(setup_page)
    setup_layout.setContentsMargins(2, 3, 2, 2)
    setup_layout.setSpacing(5)
    setup_password = password_field("رمز عبور جدید")
    setup_confirm = password_field("تکرار رمز عبور جدید")
    setup_layout.addWidget(setup_password)
    setup_layout.addWidget(setup_confirm)
    setup_buttons = QHBoxLayout()
    setup_save = QPushButton("✓  ثبت رمز و ورود")
    setup_save.setObjectName("primary")
    setup_cancel = QPushButton("انصراف")
    setup_buttons.addWidget(setup_save, 1)
    setup_buttons.addWidget(setup_cancel, 1)
    setup_layout.addLayout(setup_buttons)
    pages.addWidget(setup_page)

    recovery_page = QWidget()
    recovery_layout = QVBoxLayout(recovery_page)
    recovery_layout.setContentsMargins(2, 3, 2, 2)
    recovery_layout.setSpacing(5)
    recovery_input = password_field("کلید بازیابی سازنده")
    recovery_new = password_field("رمز عبور جدید")
    recovery_confirm = password_field("تکرار رمز عبور جدید")
    recovery_layout.addWidget(recovery_input)
    recovery_layout.addWidget(recovery_new)
    recovery_layout.addWidget(recovery_confirm)
    recovery_buttons = QHBoxLayout()
    recovery_save = QPushButton("✓  ذخیره رمز جدید")
    recovery_save.setObjectName("primary")
    recovery_back = QPushButton("بازگشت")
    recovery_buttons.addWidget(recovery_save, 1)
    recovery_buttons.addWidget(recovery_back, 1)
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
            # Reload credentials on every attempt to avoid stale values across app instances.
            current_hash = str(get_setting("app_login_hash", "") or "")
            salt_text = str(get_setting("app_login_salt", "") or "")
            salt = bytes.fromhex(salt_text)
            valid = (
                len(salt) == 16
                and len(current_hash) == 64
                and hmac.compare_digest(_digest(password, salt), current_hash)
            )
        except (ValueError, TypeError, UnicodeError):
            valid = False
        if valid:
            dialog.accept()
        else:
            show_error("ورود ناموفق", "رمز عبور صحیح نیست. در صورت فراموشی، بازیابی رمز را انتخاب کنید.")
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

    if get_setting("app_login_hash", ""):
        pages.setCurrentWidget(login_page)
        login_input.setFocus()
    else:
        hero.setText("🔐  تعریف رمز اولیه")
        pages.setCurrentWidget(setup_page)
        setup_password.setFocus()

    return dialog.exec_() == QDialog.Accepted
