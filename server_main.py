# -*- coding: utf-8 -*-
"""MineralScale Server/Admin - lightweight Windows application.

Uses only the Python standard library. No COM/serial modules are imported.
The HTTP API is compatible with client/sync.py in the weighbridge application.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import tkinter as tk
import manager_portal
from tkinter import ttk, messagebox, simpledialog
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime

APP_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
if getattr(__import__("sys"), "frozen", False):
    APP_DIR = Path(__import__("sys").executable).resolve().parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "mineral_server.db"
HOST, PORT = "0.0.0.0", 5000
REFRESH_MS = 60_000
_lock = threading.RLock()
LAST_CLIENT_SEEN = None
LAST_CLIENT_IP = None


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=30000")
    return db


def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS cases (
            case_uuid TEXT PRIMARY KEY,
            case_number TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS master_records (
            record_type TEXT NOT NULL,
            natural_key TEXT NOT NULL,
            data_json TEXT NOT NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(record_type, natural_key)
        );
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_cases_created ON cases(created_at);
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            occurred_at TEXT NOT NULL, actor TEXT NOT NULL, source TEXT NOT NULL,
            action TEXT NOT NULL, object_type TEXT NOT NULL, object_id TEXT NOT NULL,
            before_json TEXT, after_json TEXT, result TEXT NOT NULL DEFAULT 'success'
        );
        CREATE INDEX IF NOT EXISTS idx_audit_occurred ON audit_events(occurred_at DESC);
        CREATE TRIGGER IF NOT EXISTS audit_events_no_update
        BEFORE UPDATE ON audit_events BEGIN
            SELECT RAISE(ABORT, 'audit_events is append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
        BEFORE DELETE ON audit_events BEGIN
            SELECT RAISE(ABORT, 'audit_events is append-only');
        END;
        """)


def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt), 310000).hex()


def has_admin():
    with connect() as db:
        return db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def create_admin(username, password):
    if len(password) < 10:
        raise ValueError("رمز عبور باید حداقل ۱۰ نویسه داشته باشد.")
    salt = secrets.token_hex(16)
    digest = password_digest(password, salt)
    with connect() as db:
        db.execute("INSERT INTO users(username,salt,password_hash,created_at) VALUES(?,?,?,?)",
                   (username.strip(), salt, digest, datetime.now().isoformat(timespec="seconds")))


def verify_user(username, password):
    with connect() as db:
        row = db.execute("SELECT salt,password_hash FROM users WHERE username=?",
                         (username.strip(),)).fetchone()
    return bool(row and hmac.compare_digest(password_digest(password, row["salt"]),
                                             row["password_hash"]))


def change_password(username, old_password, new_password):
    if not verify_user(username, old_password):
        raise ValueError("رمز عبور فعلی صحیح نیست.")
    if len(new_password) < 10:
        raise ValueError("رمز عبور جدید باید حداقل ۱۰ نویسه داشته باشد.")
    salt = secrets.token_hex(16)
    digest = password_digest(new_password, salt)
    with connect() as db:
        db.execute("UPDATE users SET salt=?,password_hash=? WHERE username=?",
                   (salt, digest, username))


def clean_payload(value):
    if not isinstance(value, dict):
        raise ValueError("ساختار اطلاعات بارنامه معتبر نیست.")
    return json.dumps(value, ensure_ascii=False)


def store_case(payload, actor="کلاینت همگام‌سازی‌شده", source="API باسکول"):
    case_uuid = str(payload.get("case_uuid") or "").strip()
    case_number = str(payload.get("case_number") or "").strip()
    if not case_uuid or not case_number:
        raise ValueError("شناسه و شماره بارنامه الزامی است.")
    encoded = clean_payload(payload)
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as db:
        previous = db.execute("SELECT payload_json,is_deleted FROM cases WHERE case_uuid=?", (case_uuid,)).fetchone()
        before_json = previous["payload_json"] if previous and not previous["is_deleted"] else None
        action = "بارنامه جدید دریافت شد" if before_json is None else "اطلاعات بارنامه از کلاینت همگام شد"
        db.execute("""
        INSERT INTO cases(case_uuid,case_number,payload_json,created_at,updated_at,is_deleted)
        VALUES(?,?,?,?,?,0)
        ON CONFLICT(case_uuid) DO UPDATE SET
          case_number=excluded.case_number,
          payload_json=excluded.payload_json,
          updated_at=excluded.updated_at,
          is_deleted=0
        """, (case_uuid, case_number, encoded,
              str(payload.get("created_at") or now), now))
        db.execute("""INSERT INTO audit_events
            (occurred_at,actor,source,action,object_type,object_id,before_json,after_json,result)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (now, actor, source, action, "بارنامه", case_uuid, before_json, encoded, "success"))


def get_cases(limit=5000):
    with connect() as db:
        rows = db.execute("SELECT * FROM cases WHERE is_deleted=0 ORDER BY created_at DESC LIMIT ?",
                          (max(1, min(int(limit), 5000)),)).fetchall()
    return [{"case_uuid": r["case_uuid"], "case_number": r["case_number"],
             "payload": json.loads(r["payload_json"]), "created_at": r["created_at"]}
            for r in rows]


def delete_case(case_uuid, actor="مدیر سرور", source="رابط سرور"):
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as db:
        row = db.execute("SELECT payload_json FROM cases WHERE case_uuid=? AND is_deleted=0", (case_uuid,)).fetchone()
        cur = db.execute("UPDATE cases SET is_deleted=1,updated_at=? WHERE case_uuid=? AND is_deleted=0", (now, case_uuid))
        if cur.rowcount:
            db.execute("""INSERT INTO audit_events
                (occurred_at,actor,source,action,object_type,object_id,before_json,after_json,result)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (now, actor, source, "حذف منطقی بارنامه", "بارنامه", case_uuid,
                 row["payload_json"] if row else None, None, "success"))
        return cur.rowcount > 0


def save_master_records(records):
    saved = 0
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as db:
        for item in records or []:
            kind = str(item.get("record_type") or "")
            natural = str(item.get("natural_key") or "")
            data = item.get("data")
            if kind not in ("customers", "drivers", "vehicles", "products", "customer_prices"):
                continue
            if not natural or not isinstance(data, dict):
                continue
            old = db.execute("SELECT is_deleted,data_json FROM master_records WHERE record_type=? AND natural_key=?",
                             (kind, natural)).fetchone()
            # A server-side deletion is a tombstone; a later client upload cannot silently restore it.
            if old and old["is_deleted"]:
                continue
            encoded = json.dumps(data, ensure_ascii=False)
            if old and old["data_json"] == encoded:
                continue
            db.execute("""
            INSERT INTO master_records(record_type,natural_key,data_json,is_deleted,updated_at)
            VALUES(?,?,?,0,?)
            ON CONFLICT(record_type,natural_key) DO UPDATE SET
              data_json=excluded.data_json,updated_at=excluded.updated_at
            """, (kind, natural, encoded, now))
            db.execute("""INSERT INTO audit_events
                (occurred_at,actor,source,action,object_type,object_id,before_json,after_json,result)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (now, "کلاینت همگام‌سازی‌شده", "API باسکول", "همگام‌سازی اطلاعات پایه",
                 kind, natural, old["data_json"] if old else None, encoded, "success"))
            saved += 1
    return saved


def read_master_records():
    with connect() as db:
        rows = db.execute("SELECT record_type,natural_key,data_json,is_deleted FROM master_records").fetchall()
    result = []
    for row in rows:
        data = json.loads(row["data_json"])
        if row["is_deleted"]:
            data["is_active"] = 0
        result.append({"record_type": row["record_type"], "natural_key": row["natural_key"], "data": data})
    return result


def delete_master_record(kind, natural):
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as db:
        row = db.execute("SELECT data_json FROM master_records WHERE record_type=? AND natural_key=?",
                         (kind, natural)).fetchone()
        if not row:
            return False
        data = json.loads(row["data_json"])
        data["is_active"] = 0
        after = json.dumps(data, ensure_ascii=False)
        db.execute("UPDATE master_records SET data_json=?,is_deleted=1,updated_at=? WHERE record_type=? AND natural_key=?",
                   (after, now, kind, natural))
        db.execute("""INSERT INTO audit_events
            (occurred_at,actor,source,action,object_type,object_id,before_json,after_json,result)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (now, "مدیر سرور", "رابط سرور", "غیرفعال‌سازی رکورد", kind, natural,
             row["data_json"], after, "success"))
        return True


class APIHandler(BaseHTTPRequestHandler):
    server_version = "MineralServer/1.0"

    def log_message(self, fmt, *args):
        return

    def send_json(self, status, value):
        raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 15 * 1024 * 1024:
            raise ValueError("درخواست بیش از اندازه بزرگ است.")
        raw = self.rfile.read(length) if length else b"{}"
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("ساختار درخواست معتبر نیست.")
        return value

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        global LAST_CLIENT_SEEN, LAST_CLIENT_IP
        if manager_portal.handle_get(self):
            return
        try:
            if self.path.startswith("/api/connection-status"):
                return self.send_json(200, {
                    "success": True, "last_client_seen": LAST_CLIENT_SEEN,
                    "client_ip": LAST_CLIENT_IP
                })
            if self.path.startswith("/api/health"):
                LAST_CLIENT_SEEN = datetime.now().isoformat(timespec="seconds")
                LAST_CLIENT_IP = self.client_address[0]
                return self.send_json(200, {"success": True, "service": "MineralScale Server"})
            if self.path.startswith("/api/master-data"):
                return self.send_json(200, {"success": True, "records": read_master_records()})
            if self.path.startswith("/api/cases"):
                try:
                    query = __import__("urllib.parse", fromlist=["parse_qs"]).parse_qs(
                        __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(self.path).query
                    )
                    limit = int(query.get("limit", [5000])[0])
                except (TypeError, ValueError):
                    limit = 5000
                return self.send_json(200, {"success": True, "cases": get_cases(limit)})
            return self.send_json(404, {"success": False, "message": "مسیر پیدا نشد."})
        except Exception as exc:
            return self.send_json(500, {"success": False, "message": str(exc)})

    def do_POST(self):
        if manager_portal.handle_post(self):
            return
        try:
            body = self.read_json()
            if self.path.startswith("/api/master-data"):
                count = save_master_records(body.get("records", []))
                return self.send_json(200, {"success": True, "saved": count})
            if self.path.startswith("/api/cases"):
                payload = body.get("payload", body)
                store_case(payload)
                return self.send_json(200, {"success": True, "case_uuid": payload.get("case_uuid")})
            return self.send_json(404, {"success": False, "message": "مسیر پیدا نشد."})
        except (ValueError, json.JSONDecodeError) as exc:
            return self.send_json(400, {"success": False, "message": str(exc)})
        except Exception as exc:
            return self.send_json(500, {"success": False, "message": str(exc)})

    def do_PUT(self):
        try:
            if not self.path.startswith("/api/cases/"):
                return self.send_json(404, {"success": False, "message": "مسیر پیدا نشد."})
            case_uuid = self.path.rsplit("/", 1)[-1]
            payload = self.read_json()
            payload["case_uuid"] = case_uuid
            with connect() as db:
                row = db.execute("SELECT case_number,payload_json FROM cases WHERE case_uuid=? AND is_deleted=0",
                                 (case_uuid,)).fetchone()
            if not row:
                return self.send_json(404, {"success": False, "message": "بارنامه پیدا نشد."})
            original_payload = json.loads(row["payload_json"] or "{}")
            original_product = original_payload.get("product") or {}
            new_product = payload.get("product") or {}
            old_product_id = str(original_product.get("id") or "").strip()
            new_product_id = str(new_product.get("id") or "").strip()
            old_product_name = str(original_product.get("name") or "").strip()
            new_product_name = str(new_product.get("name") or "").strip()
            if (
                (old_product_id and old_product_id != new_product_id)
                or (old_product_name and old_product_name.casefold() != new_product_name.casefold())
            ):
                return self.send_json(409, {
                    "success": False,
                    "message": "مصالح بارنامه پس از صدور قابل تغییر نیست. برای مصالح متفاوت باید بارنامه جدید صادر شود."
                })
            payload.setdefault("case_number", row["case_number"])
            store_case(payload)
            return self.send_json(200, {"success": True})
        except Exception as exc:
            return self.send_json(400, {"success": False, "message": str(exc)})

    def do_DELETE(self):
        if not self.path.startswith("/api/cases/"):
            return self.send_json(404, {"success": False, "message": "مسیر پیدا نشد."})
        ok = delete_case(self.path.rsplit("/", 1)[-1])
        return self.send_json(200 if ok else 404, {"success": ok})


class ServerApp:
    def __init__(self, root, username):
        self.root, self.username = root, username
        self.root.title("مینرال | مدیریت سرور")
        self.root.geometry("1100x680")
        self.root.minsize(850, 520)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.httpd = ThreadingHTTPServer((HOST, PORT), APIHandler)
        self.http_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.http_thread.start()

        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        menubar = tk.Menu(root)
        connection_menu = tk.Menu(menubar, tearoff=0)
        connection_menu.add_command(label="اتصال", command=self.show_connection_help)
        connection_menu.add_command(label="بررسی وضعیت", command=self.refresh_connection_status)
        menubar.add_cascade(label="اتصال", menu=connection_menu)
        root.config(menu=menubar)
        ttk.Label(bar, text="سرور مینرال فعال است", font=("Tahoma", 11, "bold")).pack(side="right")
        ttk.Label(bar, text="پورت شبکه: 5000 | بازخوانی خودکار: هر ۶۰ ثانیه").pack(side="left")
        actions = ttk.Frame(root, padding=(8, 0, 8, 8))
        actions.pack(fill="x")
        self.connection_led = ttk.Label(actions, text="● قطع ارتباط", foreground="#dc2626")
        self.connection_led.pack(side="right", padx=8)
        self.connection_text = ttk.Label(actions, text="هنوز ارتباطی از رایانه باسکول دریافت نشده است.")
        self.connection_text.pack(side="right", padx=8)
        ttk.Button(actions, text="اتصال", command=self.show_connection_help).pack(side="left", padx=3)
        ttk.Button(actions, text="تغییر رمز عبور", command=self.password_dialog).pack(side="right", padx=3)
        ttk.Button(actions, text="حذف مشتری انتخاب‌شده", command=lambda: self.delete_master("customers")).pack(side="right", padx=3)
        ttk.Button(actions, text="حذف خودروی انتخاب‌شده", command=lambda: self.delete_master("vehicles")).pack(side="right", padx=3)
        ttk.Button(actions, text="ویرایش کامل بارنامه (JSON)", command=self.edit_case).pack(side="right", padx=3)
        ttk.Button(actions, text="حذف بارنامه", command=self.remove_case).pack(side="right", padx=3)
        ttk.Button(actions, text="بازخوانی", command=self.refresh).pack(side="left", padx=3)

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self.case_tree = self.make_tree("بارنامه‌ها", ("number", "date", "customer", "plate", "net", "amount"),
                                        ("شماره بارنامه", "تاریخ", "مشتری", "پلاک", "وزن خالص", "مبلغ"))
        self.customer_tree = self.make_tree("مشتریان", ("key", "name", "phone", "code", "active"),
                                            ("شناسه", "نام مشتری", "تلفن", "کد", "وضعیت"))
        self.vehicle_tree = self.make_tree("خودروها", ("key", "plate", "tare", "driver", "active"),
                                           ("شناسه", "پلاک", "وزن خالی", "راننده", "وضعیت"))
        self.status = ttk.Label(root, text="در انتظار دریافت اطلاعات از باسکول...", anchor="e", padding=5)
        self.status.pack(fill="x")
        self.refresh()
        self.refresh_connection_status()
        self.root.after(5000, self.periodic_connection_status)
        self.root.after(REFRESH_MS, self.periodic_refresh)

    def show_connection_help(self):
        messagebox.showinfo(
            "اتصال باسکول",
            "سرور روی پورت 5000 آماده دریافت درخواست است. در برنامه باسکول، IP این رایانه را در بخش اتصال وارد کنید. چراغ این پنجره پس از دریافت درخواست واقعی از باسکول سبز می‌شود."
        )
        self.refresh_connection_status()

    def refresh_connection_status(self):
        seen = LAST_CLIENT_SEEN
        if seen:
            try:
                age = (datetime.now() - datetime.fromisoformat(seen)).total_seconds()
            except Exception:
                age = 9999
        else:
            age = 9999
        if age <= 20:
            self.connection_led.configure(text="● اتصال برقرار", foreground="#16a34a")
            self.connection_text.configure(text="آخرین ارتباط از {} در {}".format(LAST_CLIENT_IP or "باسکول", seen))
        else:
            self.connection_led.configure(text="● قطع ارتباط", foreground="#dc2626")
            self.connection_text.configure(text="ارتباطی در ۲۰ ثانیه اخیر ثبت نشده؛ IP، پورت 5000 و فایروال را بررسی کنید.")

    def periodic_connection_status(self):
        if self.root.winfo_exists():
            self.refresh_connection_status()
            self.root.after(5000, self.periodic_connection_status)

    def make_tree(self, title, columns, headings):
        frame = ttk.Frame(self.tabs)
        self.tabs.add(frame, text=title)
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=145, anchor="center")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        return tree

    def periodic_refresh(self):
        if self.root.winfo_exists():
            self.refresh()
            self.root.after(REFRESH_MS, self.periodic_refresh)

    def refresh(self):
        for tree in (self.case_tree, self.customer_tree, self.vehicle_tree):
            tree.delete(*tree.get_children())
        cases = get_cases()
        for row in cases:
            p = row["payload"]
            customer = p.get("customer") or {}
            vehicle = p.get("vehicle") or {}
            weighing = p.get("weighing") or {}
            sale = p.get("sale") or {}
            self.case_tree.insert("", "end", iid=row["case_uuid"], values=(
                row["case_number"], row["created_at"][:19].replace("T", " "),
                customer.get("name", ""), vehicle.get("plate", ""),
                weighing.get("net_weight_kg", ""), sale.get("total_amount", "")))
        for row in read_master_records():
            d, kind, key = row["data"], row["record_type"], row["natural_key"]
            if kind == "customers":
                self.customer_tree.insert("", "end", iid=key, values=(
                    key, d.get("name", ""), d.get("phone", ""), d.get("code", ""),
                    "حذف‌شده" if not d.get("is_active", 1) else "فعال"))
            elif kind == "vehicles":
                self.vehicle_tree.insert("", "end", iid=key, values=(
                    key, d.get("plate", ""), d.get("current_tare_weight", ""),
                    d.get("driver_name", ""), "حذف‌شده" if not d.get("is_active", 1) else "فعال"))
        self.status.config(text="آخرین بازخوانی: {} | تعداد بارنامه: {}".format(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), len(cases)))

    def selected_case(self):
        selected = self.case_tree.selection()
        return selected[0] if selected else None

    def edit_case(self):
        case_id = self.selected_case()
        if not case_id:
            messagebox.showinfo("ویرایش", "ابتدا یک بارنامه را انتخاب کنید.")
            return
        with connect() as db:
            row = db.execute("SELECT payload_json FROM cases WHERE case_uuid=? AND is_deleted=0",
                             (case_id,)).fetchone()
        if not row:
            return
        win = tk.Toplevel(self.root)
        win.title("ویرایش تمام اطلاعات بارنامه")
        win.geometry("850x600")
        ttk.Label(win, text="تمام فیلدهای بارنامه در قالب JSON قابل ویرایش است؛ ساختار JSON را حفظ کنید.",
                  padding=6).pack(fill="x")
        editor = tk.Text(win, wrap="none", font=("Consolas", 10), undo=True)
        editor.pack(fill="both", expand=True, padx=8, pady=6)
        editor.insert("1.0", json.dumps(json.loads(row["payload_json"]), ensure_ascii=False, indent=2))
        def save():
            try:
                payload = json.loads(editor.get("1.0", "end-1c"))
                payload["case_uuid"] = case_id
                current = json.loads(row["payload_json"])
                payload.setdefault("case_number", current.get("case_number"))
                store_case(payload, actor=self.username, source="رابط سرور")
                self.refresh()
                win.destroy()
                messagebox.showinfo("ذخیره", "تغییرات بارنامه ذخیره شد.")
            except Exception as exc:
                messagebox.showerror("خطا", "ذخیره انجام نشد:\n{}".format(exc))
        ttk.Button(win, text="ذخیره تغییرات", command=save).pack(pady=8)

    def remove_case(self):
        case_id = self.selected_case()
        if not case_id:
            messagebox.showinfo("حذف", "ابتدا یک بارنامه را انتخاب کنید.")
            return
        if messagebox.askyesno("تأیید حذف", "بارنامه انتخاب‌شده حذف شود؟"):
            delete_case(case_id, actor=self.username, source="رابط سرور")
            self.refresh()

    def delete_master(self, kind):
        tree = self.customer_tree if kind == "customers" else self.vehicle_tree
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("حذف", "ابتدا یک رکورد را انتخاب کنید.")
            return
        label = "مشتری" if kind == "customers" else "خودرو"
        if messagebox.askyesno("تأیید حذف", "{} انتخاب‌شده غیرفعال و حذف منطقی شود؟".format(label)):
            if delete_master_record(kind, selected[0]):
                self.refresh()

    def password_dialog(self):
        old = simpledialog.askstring("تغییر رمز", "رمز فعلی:", show="*", parent=self.root)
        if old is None:
            return
        new = simpledialog.askstring("تغییر رمز", "رمز جدید (حداقل ۱۰ نویسه):", show="*", parent=self.root)
        if new is None:
            return
        confirm = simpledialog.askstring("تغییر رمز", "تکرار رمز جدید:", show="*", parent=self.root)
        if confirm != new:
            messagebox.showerror("خطا", "تکرار رمز با رمز جدید یکسان نیست.")
            return
        try:
            change_password(self.username, old, new)
            messagebox.showinfo("رمز عبور", "رمز عبور تغییر کرد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def close(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        finally:
            self.root.destroy()


def login():
    root = tk.Tk()
    root.withdraw()
    if not has_admin():
        messagebox.showinfo("راه‌اندازی اولیه", "برای نخستین اجرا، حساب مدیر ساخته می‌شود.")
        username = simpledialog.askstring("ساخت مدیر", "نام کاربری مدیر:", initialvalue="admin", parent=root)
        password = simpledialog.askstring("ساخت مدیر", "رمز عبور (حداقل ۱۰ نویسه):", show="*", parent=root)
        confirm = simpledialog.askstring("ساخت مدیر", "تکرار رمز عبور:", show="*", parent=root)
        if not username or not password or password != confirm:
            messagebox.showerror("خطا", "اطلاعات ساخت حساب مدیر کامل یا یکسان نیست.", parent=root)
            root.destroy()
            return
        try:
            create_admin(username, password)
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=root)
            root.destroy()
            return
    else:
        username = simpledialog.askstring("ورود به مینرال", "نام کاربری:", initialvalue="admin", parent=root)
        password = simpledialog.askstring("ورود به مینرال", "رمز عبور:", show="*", parent=root)
        if not username or not password or not verify_user(username, password):
            messagebox.showerror("ورود ناموفق", "نام کاربری یا رمز عبور صحیح نیست.", parent=root)
            root.destroy()
            return
    root.deiconify()
    ServerApp(root, username)
    root.mainloop()


if __name__ == "__main__":
    init_db()
    login()
