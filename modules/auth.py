# -*- coding: utf-8 -*-
"""Local application password gate shared by the scale and server desktop apps."""
import hashlib
import hmac
import secrets

from PyQt5.QtWidgets import QInputDialog, QLineEdit, QMessageBox
from modules.settings import get_setting, set_setting

# Emergency recovery credential is stored only as a PBKDF2 digest, never as plaintext.
_RECOVERY_SALT = bytes.fromhex("9f2b1c7d4a6e8f013579bdf02468ace0")
_RECOVERY_DIGEST = "dc92559451b18e226eefd762d28636db6df36f974ce96a0dc8581085e4d0482a"


def _digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000).hex()


def _save_password(password):
    salt = secrets.token_bytes(16)
    set_setting("app_login_salt", salt.hex())
    set_setting("app_login_hash", _digest(password, salt))


def _ask_new_password(parent, title):
    password, ok = QInputDialog.getText(parent, title, "رمز عبور جدید (حداقل ۸ نویسه):", QLineEdit.Password)
    if not ok:
        return False
    if len(password) < 8:
        QMessageBox.warning(parent, "رمز نامعتبر", "رمز عبور باید حداقل ۸ نویسه داشته باشد.")
        return False
    confirm, ok = QInputDialog.getText(parent, title, "تکرار رمز عبور:", QLineEdit.Password)
    if not ok:
        return False
    if password != confirm:
        QMessageBox.warning(parent, "عدم تطابق", "تکرار رمز عبور با رمز جدید یکسان نیست.")
        return False
    _save_password(password)
    return True


def authenticate_application(parent=None):
    """Require a password before opening either desktop application."""
    stored_hash = get_setting("app_login_hash", "")
    if not stored_hash:
        QMessageBox.information(parent, "راه‌اندازی امنیتی", "برای نخستین اجرا، رمز عبور برنامه را تعیین کنید.")
        return _ask_new_password(parent, "تعریف رمز عبور")

    password, ok = QInputDialog.getText(parent, "ورود به معدن زرین ماسه", "رمز عبور برنامه:", QLineEdit.Password)
    if not ok:
        return False
    try:
        salt = bytes.fromhex(get_setting("app_login_salt", ""))
        valid = hmac.compare_digest(_digest(password, salt), stored_hash)
    except (ValueError, TypeError):
        valid = False
    if valid:
        return True

    recover = QMessageBox.question(
        parent, "ورود ناموفق", "رمز عبور صحیح نیست. آیا می‌خواهید با کلید بازیابی اضطراری، رمز جدید تعریف کنید؟",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    )
    if recover != QMessageBox.Yes:
        QMessageBox.warning(parent, "ورود ناموفق", "رمز عبور صحیح نیست.")
        return False
    recovery, ok = QInputDialog.getText(parent, "بازیابی رمز عبور", "کلید بازیابی اضطراری:", QLineEdit.Password)
    if not ok:
        return False
    recovery_digest = _digest(recovery, _RECOVERY_SALT)
    if not hmac.compare_digest(recovery_digest, _RECOVERY_DIGEST):
        QMessageBox.critical(parent, "بازیابی ناموفق", "کلید بازیابی معتبر نیست.")
        return False
    QMessageBox.information(parent, "بازیابی رمز", "کلید بازیابی تأیید شد. رمز عبور جدید را تعیین کنید.")
    return _ask_new_password(parent, "تعیین رمز عبور جدید")
