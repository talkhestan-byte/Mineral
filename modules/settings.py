
import sqlite3
import sys
import json
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation


APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
DB_PATH = APP_DIR / "data" / "weighbridge_local.db"


DEFAULT_SETTINGS = {
    "vat_rate": "0",
    "vat_percent": "0",
    "currency": "ریال",
    "price_unit": "تن",
    "company_name": "",
    "standard_mark": "",
    "standard_license_number": "",
    "sms_authenticity_code": "",
    "backup_path": "",
    "case_prefix": "WB",
    "price_includes_vat": "0"
}


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(DB_PATH))
    connection.row_factory = sqlite3.Row
    return connection


def init_settings():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        for key, value in DEFAULT_SETTINGS.items():
            connection.execute("""
                INSERT OR IGNORE INTO app_settings (
                    setting_key, setting_value, updated_at
                )
                VALUES (?, ?, ?)
            """, (
                key,
                value,
                datetime.now().isoformat(timespec="seconds")
            ))

        # مهاجرت یک‌باره مبالغ قدیمی از تومان به ریال (هر تومان = ۱۰ ریال).
        marker = connection.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key='currency_migrated_to_rial_v1'"
        ).fetchone()
        currency_row = connection.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key='currency'"
        ).fetchone()
        if not marker and currency_row and currency_row["setting_value"] == "تومان":
            def multiply_table_values(table, column):
                exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone()
                if not exists:
                    return
                columns = {row[1] for row in connection.execute("PRAGMA table_info({})".format(table))}
                if column not in columns:
                    return
                for row in connection.execute("SELECT rowid, {} FROM {}".format(column, table)).fetchall():
                    try:
                        amount = Decimal(str(row[1] or "0")) * Decimal("10")
                        connection.execute(
                            "UPDATE {} SET {}=? WHERE rowid=?".format(table, column),
                            (format(amount, "f"), row[0])
                        )
                    except (InvalidOperation, TypeError, ValueError):
                        continue
            multiply_table_values("products", "default_price")
            multiply_table_values("customer_prices", "unit_price")
            multiply_table_values("customers", "credit_limit")

            # تبدیل مبلغ بارنامه‌های محلی قدیمی نیز انجام می‌شود تا گزارش و سقف اعتبار
            # پس از تغییر واحد پول، با ریال محاسبه شوند.
            local_cases_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_cases'"
            ).fetchone()
            if local_cases_exists:
                for case_row in connection.execute(
                    "SELECT id, payload_json FROM local_cases"
                ).fetchall():
                    try:
                        payload = json.loads(case_row[1] or "{}")
                        sale = payload.get("sale") or {}
                        original_currency = str(sale.get("currency") or "تومان")
                        if original_currency != "ریال":
                            for field in (
                                "unit_price", "amount_without_vat", "vat_amount",
                                "total_amount", "freight_amount", "discount_amount",
                                "weighing_fee", "goods_amount_with_vat"
                            ):
                                if sale.get(field) is not None:
                                    sale[field] = float(Decimal(str(sale[field])) * Decimal("10"))
                        if sale:
                            if sale.get("goods_amount_with_vat") is None:
                                sale["goods_amount_with_vat"] = (
                                    float(sale.get("amount_without_vat") or 0)
                                    + float(sale.get("vat_amount") or 0)
                                )
                            sale["currency"] = "ریال"
                            payload["sale"] = sale
                        credit_override = payload.get("credit_override") or {}
                        if original_currency != "ریال":
                            for field in ("limit_amount", "used_before", "projected_used"):
                                if credit_override.get(field) is not None:
                                    credit_override[field] = float(
                                        Decimal(str(credit_override[field])) * Decimal("10")
                                    )
                        if credit_override:
                            payload["credit_override"] = credit_override
                        invoice_inputs = payload.get("invoice_inputs") or {}
                        invoice_currency = str(invoice_inputs.get("currency") or original_currency)
                        if invoice_currency != "ریال":
                            for field, value in list(invoice_inputs.items()):
                                if field.endswith("_rial") or field.endswith("_rial_per_ton"):
                                    if value is not None:
                                        invoice_inputs[field] = float(Decimal(str(value)) * Decimal("10"))
                        if invoice_inputs:
                            invoice_inputs["currency"] = "ریال"
                            payload["invoice_inputs"] = invoice_inputs
                        connection.execute(
                            "UPDATE local_cases SET payload_json=? WHERE id=?",
                            (json.dumps(payload, ensure_ascii=False), case_row[0])
                        )
                    except (TypeError, ValueError, InvalidOperation, json.JSONDecodeError):
                        continue
        connection.execute(
            "UPDATE app_settings SET setting_value='ریال', updated_at=? WHERE setting_key='currency'",
            (datetime.now().isoformat(timespec="seconds"),)
        )
        connection.execute(
            "INSERT OR IGNORE INTO app_settings(setting_key,setting_value,updated_at) VALUES(?,?,?)",
            ("currency_migrated_to_rial_v1", "1", datetime.now().isoformat(timespec="seconds"))
        )
        connection.commit()

    finally:
        connection.close()


def get_setting(key, default=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT setting_value
            FROM app_settings
            WHERE setting_key=?
        """, (key,)).fetchone()

        if row:
            return row["setting_value"]

        return default

    finally:
        connection.close()


def get_all_settings():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT setting_key, setting_value
            FROM app_settings
            ORDER BY setting_key
        """).fetchall()

        return {
            row["setting_key"]: row["setting_value"]
            for row in rows
        }

    finally:
        connection.close()


def set_setting(key, value):
    if not key:
        raise ValueError("نام تنظیمات مشخص نشده است.")

    value = str(value)

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO app_settings (
                setting_key, setting_value, updated_at
            )
            VALUES (?, ?, ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET
                setting_value=excluded.setting_value,
                updated_at=excluded.updated_at
        """, (
            key,
            value,
            datetime.now().isoformat(timespec="seconds")
        ))

        connection.commit()
        return True

    finally:
        connection.close()


def set_vat_rate(rate):
    try:
        rate = Decimal(str(rate))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("نرخ مالیات باید عدد معتبر باشد.")

    if not rate.is_finite() or rate < 0 or rate > 100:
        raise ValueError("نرخ مالیات باید بین صفر تا صد باشد.")

    set_setting("vat_percent", str(rate))
    return True


def get_vat_rate():
    return Decimal(get_setting("vat_percent", get_setting("vat_rate", "0")))


def set_currency(currency):
    if currency != "ریال":
        raise ValueError("واحد پول برنامه فقط ریال است.")

    set_setting("currency", currency)
    return True


def set_price_includes_vat(enabled):
    set_setting(
        "price_includes_vat",
        "1" if enabled else "0"
    )


def is_price_vat_inclusive():
    return get_setting("price_includes_vat", "0") == "1"


def set_company_information(
    company_name,
    standard_mark="",
    standard_license_number=""
):
    set_setting("company_name", company_name)
    set_setting("standard_mark", standard_mark)
    set_setting(
        "standard_license_number",
        standard_license_number
    )


def set_backup_path(path):
    set_setting("backup_path", path)


def get_financial_settings():
    return {
        "vat_rate": str(get_vat_rate()),
        "currency": get_setting("currency", "ریال"),
        "price_unit": get_setting("price_unit", "تن"),
        "price_includes_vat": is_price_vat_inclusive()
    }


if __name__ == "__main__":
    init_settings()

    print("Application settings initialized successfully.")
    print("Financial settings:")
    print(get_financial_settings())
