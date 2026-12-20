# -*- coding: utf-8 -*-
"""Server-only double-entry accounting core for Mineral Zarin Masah.

This module deliberately has no imports from the weighbridge/client packages.
All monetary values are stored as integer Rials. Dates are ISO/Gregorian
(YYYY-MM-DD); the UI may present Jalali dates separately.
"""
import json
import sqlite3
from pathlib import Path
from datetime import datetime

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "mineral_accounting.db"
FISCAL_START = "2026-03-21"  # 1405-01-01 (Iran calendar)


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")
    return db


DEFAULT_ACCOUNTS = [
    ("1000", "دارایی‌ها", "asset", "debit", 1),
    ("1100", "دارایی‌های جاری", "asset", "debit", 2),
    ("1110", "صندوق", "asset", "debit", 3),
    ("1120", "بانک‌ها", "asset", "debit", 3),
    ("1130", "تنخواه‌گردان", "asset", "debit", 3),
    ("1140", "حساب‌های دریافتنی تجاری", "asset", "debit", 3),
    ("1150", "اسناد دریافتنی و چک‌های دریافتی", "asset", "debit", 3),
    ("1160", "موجودی مصالح و کالا", "asset", "debit", 3),
    ("1170", "پیش‌پرداخت‌ها", "asset", "debit", 3),
    ("1200", "دارایی‌های غیرجاری", "asset", "debit", 2),
    ("1210", "زمین", "asset", "debit", 3),
    ("1220", "ساختمان و تأسیسات", "asset", "debit", 3),
    ("1230", "ماشین‌آلات و تجهیزات معدن", "asset", "debit", 3),
    ("1240", "وسایل نقلیه", "asset", "debit", 3),
    ("1250", "استهلاک انباشته", "asset", "credit", 3),
    ("2000", "بدهی‌ها", "liability", "credit", 1),
    ("2100", "بدهی‌های جاری", "liability", "credit", 2),
    ("2110", "حساب‌های پرداختنی تجاری", "liability", "credit", 3),
    ("2120", "اسناد پرداختنی و چک‌های صادره", "liability", "credit", 3),
    ("2130", "حقوق و دستمزد پرداختنی", "liability", "credit", 3),
    ("2140", "مالیات و عوارض پرداختنی", "liability", "credit", 3),
    ("2150", "بیمه پرداختنی", "liability", "credit", 3),
    ("2160", "وام و تسهیلات کوتاه‌مدت", "liability", "credit", 3),
    ("2200", "بدهی‌های بلندمدت", "liability", "credit", 2),
    ("2210", "وام و تسهیلات بلندمدت", "liability", "credit", 3),
    ("3000", "حقوق مالکانه", "equity", "credit", 1),
    ("3100", "سرمایه", "equity", "credit", 2),
    ("3200", "سود و زیان انباشته", "equity", "credit", 2),
    ("4000", "درآمدها", "income", "credit", 1),
    ("4100", "درآمد فروش مصالح", "income", "credit", 2),
    ("4200", "درآمد حمل و خدمات", "income", "credit", 2),
    ("4300", "سایر درآمدها", "income", "credit", 2),
    ("5000", "بهای تمام‌شده و هزینه‌ها", "expense", "debit", 1),
    ("5100", "بهای تمام‌شده مصالح فروش‌رفته", "expense", "debit", 2),
    ("5200", "هزینه سوخت و انرژی", "expense", "debit", 2),
    ("5300", "هزینه تعمیر و نگهداری ماشین‌آلات", "expense", "debit", 2),
    ("5400", "هزینه حمل‌ونقل", "expense", "debit", 2),
    ("5500", "حقوق و مزایا", "expense", "debit", 2),
    ("5600", "هزینه اداری و عمومی", "expense", "debit", 2),
    ("5700", "هزینه استهلاک", "expense", "debit", 2),
    ("5800", "هزینه مالی و بانکی", "expense", "debit", 2),
    ("5900", "سایر هزینه‌ها", "expense", "debit", 2),
]


def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            account_type TEXT NOT NULL CHECK(account_type IN ('asset','liability','equity','income','expense')),
            normal_side TEXT NOT NULL CHECK(normal_side IN ('debit','credit')),
            level INTEGER NOT NULL DEFAULT 3,
            parent_code TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY(parent_code) REFERENCES accounts(code)
        );
        CREATE TABLE IF NOT EXISTS journal_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_no TEXT UNIQUE,
            entry_date TEXT NOT NULL,
            description TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'manual',
            source_id TEXT,
            status TEXT NOT NULL DEFAULT 'posted' CHECK(status IN ('draft','posted','void')),
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS journal_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_id INTEGER NOT NULL,
            line_no INTEGER NOT NULL,
            account_code TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            debit INTEGER NOT NULL DEFAULT 0 CHECK(debit >= 0),
            credit INTEGER NOT NULL DEFAULT 0 CHECK(credit >= 0),
            party_type TEXT,
            party_key TEXT,
            FOREIGN KEY(journal_id) REFERENCES journal_entries(id),
            FOREIGN KEY(account_code) REFERENCES accounts(code),
            CHECK((debit = 0 AND credit > 0) OR (credit = 0 AND debit > 0))
        );
        CREATE INDEX IF NOT EXISTS idx_journal_date ON journal_entries(entry_date, id);
        CREATE INDEX IF NOT EXISTS idx_journal_account ON journal_lines(account_code, journal_id);
        """)
        now = datetime.now().isoformat(timespec="seconds")
        for code, name, kind, side, level in DEFAULT_ACCOUNTS:
            db.execute(
                "INSERT OR IGNORE INTO accounts(code,name,account_type,normal_side,level,created_at) VALUES(?,?,?,?,?,?)",
                (code, name, kind, side, level, now)
            )


def list_accounts(active_only=True):
    init_db()
    sql = "SELECT * FROM accounts" + (" WHERE is_active=1" if active_only else "") + " ORDER BY code"
    with connect() as db:
        return [dict(row) for row in db.execute(sql).fetchall()]


def add_account(code, name, account_type, normal_side, level=3, parent_code=None):
    code, name = str(code).strip(), str(name).strip()
    if not code or not name:
        raise ValueError("کد و عنوان حساب الزامی است.")
    if account_type not in ("asset", "liability", "equity", "income", "expense"):
        raise ValueError("گروه حساب معتبر نیست.")
    if normal_side not in ("debit", "credit"):
        raise ValueError("ماهیت حساب معتبر نیست.")
    if int(level) not in (1, 2, 3, 4):
        raise ValueError("سطح حساب باید بین ۱ تا ۴ باشد.")
    init_db()
    with connect() as db:
        db.execute(
            "INSERT INTO accounts(code,name,account_type,normal_side,level,parent_code,created_at) VALUES(?,?,?,?,?,?,?)",
            (code, name, account_type, normal_side, int(level), parent_code,
             datetime.now().isoformat(timespec="seconds"))
        )


def create_journal(entry_date, description, lines, created_by, source="manual", source_id=None):
    """Create an immutable posted journal after validating double-entry balance."""
    init_db()
    entry_date = str(entry_date).strip()
    description = str(description).strip()
    if entry_date < FISCAL_START:
        raise ValueError("تاریخ سند نمی‌تواند قبل از شروع سال مالی ۱۴۰۵ باشد.")
    try:
        datetime.strptime(entry_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("تاریخ باید به شکل YYYY-MM-DD باشد.")
    if not description or not created_by:
        raise ValueError("شرح سند و نام ثبت‌کننده الزامی است.")
    if not isinstance(lines, list) or len(lines) < 2:
        raise ValueError("سند باید حداقل دو ردیف داشته باشد.")
    normalized, debit_sum, credit_sum = [], 0, 0
    with connect() as db:
        for i, line in enumerate(lines, 1):
            code = str(line.get("account_code") or "").strip()
            debit, credit = int(line.get("debit") or 0), int(line.get("credit") or 0)
            if debit < 0 or credit < 0 or (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
                raise ValueError("در هر ردیف فقط یکی از ستون‌های بدهکار یا بستانکار باید مبلغ مثبت داشته باشد.")
            if not db.execute("SELECT 1 FROM accounts WHERE code=? AND is_active=1", (code,)).fetchone():
                raise ValueError("کد حساب نامعتبر یا غیرفعال است: " + code)
            debit_sum += debit
            credit_sum += credit
            normalized.append((i, code, str(line.get("description") or ""), debit, credit,
                               line.get("party_type"), str(line.get("party_key") or "") or None))
        if debit_sum != credit_sum:
            raise ValueError("سند تراز نیست؛ جمع بدهکار و بستانکار باید برابر باشد.")
        if debit_sum <= 0:
            raise ValueError("مبلغ سند باید بیشتر از صفر باشد.")
        now = datetime.now().isoformat(timespec="seconds")
        cur = db.execute(
            "INSERT INTO journal_entries(entry_date,description,source,source_id,status,created_by,created_at) VALUES(?,?,?,?, 'posted',?,?)",
            (entry_date, description, source, source_id, str(created_by), now)
        )
        journal_id = cur.lastrowid
        journal_no = "JV-{:06d}".format(journal_id)
        db.execute("UPDATE journal_entries SET journal_no=? WHERE id=?", (journal_no, journal_id))
        for item in normalized:
            db.execute(
                "INSERT INTO journal_lines(journal_id,line_no,account_code,description,debit,credit,party_type,party_key) VALUES(?,?,?,?,?,?,?,?)",
                (journal_id,) + item
            )
        return {"id": journal_id, "journal_no": journal_no, "debit": debit_sum,
                "credit": credit_sum, "entry_date": entry_date}


def post_opening_balances(balances, created_by, entry_date=FISCAL_START):
    """Post one opening journal; caller supplies counterpart equity/liability lines too."""
    if not isinstance(balances, list) or len(balances) < 2:
        raise ValueError("حداقل دو ردیف مانده افتتاحیه لازم است.")
    lines = []
    for item in balances:
        lines.append({
            "account_code": item.get("account_code"),
            "debit": int(item.get("debit") or 0),
            "credit": int(item.get("credit") or 0),
            "description": item.get("description") or "مانده اول دوره",
            "party_type": item.get("party_type"),
            "party_key": item.get("party_key"),
        })
    return create_journal(entry_date, "سند افتتاحیه سال مالی ۱۴۰۵", lines,
                          created_by, source="opening")


def trial_balance(start_date=FISCAL_START, end_date=None):
    init_db()
    params = [start_date]
    date_clause = "j.entry_date >= ?"
    if end_date:
        date_clause += " AND j.entry_date <= ?"
        params.append(end_date)
    sql = """
      SELECT a.code,a.name,a.account_type,a.normal_side,
             COALESCE(SUM(l.debit),0) AS debit,
             COALESCE(SUM(l.credit),0) AS credit
      FROM accounts a
      LEFT JOIN journal_lines l ON l.account_code=a.code
      LEFT JOIN journal_entries j ON j.id=l.journal_id AND j.status='posted' AND """ + date_clause + """
      WHERE a.is_active=1
      GROUP BY a.code,a.name,a.account_type,a.normal_side
      ORDER BY a.code
    """
    with connect() as db:
        rows = db.execute(sql, params).fetchall()
    result = []
    for row in rows:
        debit, credit = int(row["debit"]), int(row["credit"])
        result.append({**dict(row), "balance_debit": max(0, debit-credit),
                       "balance_credit": max(0, credit-debit)})
    return result


def account_ledger(account_code, start_date=FISCAL_START, end_date=None):
    init_db()
    params = [account_code, start_date]
    date_clause = "j.entry_date>=?"
    if end_date:
        date_clause += " AND j.entry_date<=?"
        params.append(end_date)
    sql = """
      SELECT j.journal_no,j.entry_date,j.description AS journal_description,
             l.line_no,l.description,l.debit,l.credit,l.party_type,l.party_key
      FROM journal_lines l JOIN journal_entries j ON j.id=l.journal_id
      WHERE l.account_code=? AND j.status='posted' AND """ + date_clause + """
      ORDER BY j.entry_date,j.id,l.line_no
    """
    with connect() as db:
        return [dict(row) for row in db.execute(sql, params).fetchall()]


def list_journals(start_date=FISCAL_START, end_date=None, limit=1000):
    init_db()
    params = [start_date]
    clause = "entry_date>=?"
    if end_date:
        clause += " AND entry_date<=?"
        params.append(end_date)
    params.append(max(1, min(int(limit), 5000)))
    with connect() as db:
        return [dict(row) for row in db.execute(
            "SELECT * FROM journal_entries WHERE " + clause + " ORDER BY entry_date DESC,id DESC LIMIT ?",
            params).fetchall()]


def accounting_summary():
    rows = trial_balance()
    totals = {"assets": 0, "liabilities": 0, "equity": 0, "income": 0, "expenses": 0}
    keys = {"asset": "assets", "liability": "liabilities", "equity": "equity",
            "income": "income", "expense": "expenses"}
    for row in rows:
        amount = row["balance_debit"] if row["normal_side"] == "debit" else row["balance_credit"]
        totals[keys[row["account_type"]]] += amount
    totals["net_result"] = totals["income"] - totals["expenses"]
    return totals


if __name__ == "__main__":
    init_db()
    print(json.dumps({"database": str(DB_PATH), "accounts": len(list_accounts()),
                      "fiscal_start": FISCAL_START}, ensure_ascii=False, indent=2))
