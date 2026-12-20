# -*- coding: utf-8 -*-
"""Read-only mobile manager portal for Mineral server."""
import json, secrets, threading
from datetime import datetime, timedelta
from pathlib import Path
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

_sessions = {}
_lock = threading.RLock()
SESSION_SECONDS = 8 * 60 * 60

def _session(handler):
    cookie = SimpleCookie()
    try: cookie.load(handler.headers.get("Cookie", ""))
    except Exception: return None
    morsel = cookie.get("mineral_manager")
    token = morsel.value if morsel else ""
    with _lock:
        item = _sessions.get(token)
        if not item: return None
        if item[1] < datetime.now():
            _sessions.pop(token, None); return None
        _sessions[token] = (item[0], datetime.now() + timedelta(seconds=SESSION_SECONDS))
        return item[0]

def _body(handler):
    n = min(int(handler.headers.get("Content-Length", "0")), 16384)
    raw = handler.rfile.read(n) if n else b"{}"
    value = json.loads(raw.decode("utf-8"))
    return value if isinstance(value, dict) else {}

def _json(handler, status, value, cookie=None):
    raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    if cookie: handler.send_header("Set-Cookie", cookie)
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers(); handler.wfile.write(raw)

def _unauthorized(handler):
    _json(handler, 401, {"success":False,"message":"نشست معتبر نیست؛ دوباره وارد شوید."})

def _summary():
    from server_main import connect, LAST_CLIENT_SEEN
    with connect() as db:
        cases = db.execute("SELECT case_number,payload_json,created_at FROM cases WHERE is_deleted=0 ORDER BY created_at DESC LIMIT 5000").fetchall()
        masters = db.execute("SELECT record_type,natural_key,data_json,is_deleted FROM master_records").fetchall()
    result_cases=[]; total_kg=0.0
    for row in cases:
        try: p=json.loads(row["payload_json"]); w=p.get("weighing") or {}; c=p.get("customer") or {}; v=p.get("vehicle") or {}
        except Exception: continue
        net=w.get("net_weight_kg", w.get("net", 0))
        try: total_kg += float(str(net).replace(",",""))
        except (ValueError,TypeError): pass
        result_cases.append({"number":row["case_number"],"date":row["created_at"][:19].replace("T"," "),"customer":c.get("name",""),"plate":v.get("plate",""),"net":net or ""})
    customers=[]; vehicles=[]
    for row in masters:
        try: d=json.loads(row["data_json"])
        except Exception: d={}
        active=not bool(row["is_deleted"])
        if row["record_type"]=="customers": customers.append({"key":row["natural_key"],"name":d.get("name",""),"phone":d.get("phone",""),"active":active})
        elif row["record_type"]=="vehicles": vehicles.append({"key":row["natural_key"],"plate":d.get("plate",""),"tare":d.get("current_tare_weight",""),"driver":d.get("driver_name","")})
    return {"success":True,"cases":result_cases,"customers":customers,"vehicles":vehicles,"total_tons":round(total_kg/1000,3),"generated_at":datetime.now().isoformat(timespec="seconds"),"last_client_seen":LAST_CLIENT_SEEN}

def handle_get(handler):
    path=urlsplit(handler.path).path
    if path=="/manager-manifest.json" or path=="/manager-sw.js":
        name = "manager-manifest.json" if path.endswith(".json") else "manager-sw.js"
        try: raw=(Path(__file__).resolve().parent/name).read_bytes()
        except OSError: return _json(handler,404,{"success":False,"message":"فایل PWA پیدا نشد."})
        ctype = "application/manifest+json" if name.endswith(".json") else "application/javascript; charset=utf-8"
        handler.send_response(200); handler.send_header("Content-Type",ctype); handler.send_header("Cache-Control","no-cache"); handler.send_header("Content-Length",str(len(raw))); handler.end_headers(); handler.wfile.write(raw); return True
    if path=="/manager":
        try: raw=(Path(__file__).resolve().parent/"manager_dashboard.html").read_bytes()
        except OSError: return _json(handler,404,{"success":False,"message":"فایل داشبورد پیدا نشد."})
        handler.send_response(200); handler.send_header("Content-Type","text/html; charset=utf-8"); handler.send_header("Cache-Control","no-store"); handler.send_header("Content-Length",str(len(raw))); handler.end_headers(); handler.wfile.write(raw); return True
    if path.startswith("/manager-api/"):
        if not _session(handler): return _unauthorized(handler)
        if path=="/manager-api/summary":
            try: _json(handler,200,_summary())
            except Exception: _json(handler,500,{"success":False,"message":"خواندن اطلاعات ناموفق بود."})
        elif path=="/manager-api/audit":
            try:
                from server_main import connect
                with connect() as db:
                    rows=db.execute("SELECT occurred_at,actor,source,action,object_type,object_id,result FROM audit_events ORDER BY id DESC LIMIT 300").fetchall()
                _json(handler,200,{"success":True,"events":[dict(row) for row in rows]})
            except Exception: _json(handler,500,{"success":False,"message":"خواندن تاریخچه ناموفق بود."})
        else: _json(handler,404,{"success":False,"message":"مسیر پیدا نشد."})
        return True
    return False

def handle_post(handler):
    path=urlsplit(handler.path).path
    if path=="/manager-api/login":
        try:
            body=_body(handler); username=str(body.get("username","")).strip(); password=str(body.get("password",""))
            from server_main import verify_user
            if not username or not password or not verify_user(username,password):
                return _json(handler,401,{"success":False,"message":"نام کاربری یا رمز عبور صحیح نیست."}) or True
            token=secrets.token_urlsafe(32)
            with _lock: _sessions[token]=(username,datetime.now()+timedelta(seconds=SESSION_SECONDS))
            _json(handler,200,{"success":True}, "mineral_manager="+token+"; Path=/manager-api; HttpOnly; SameSite=Strict; Max-Age="+str(SESSION_SECONDS))
        except Exception: _json(handler,400,{"success":False,"message":"درخواست ورود معتبر نیست."})
        return True
    if path=="/manager-api/logout":
        cookie=SimpleCookie()
        try: cookie.load(handler.headers.get("Cookie","")); token=cookie.get("mineral_manager").value if cookie.get("mineral_manager") else ""
        except Exception: token=""
        with _lock: _sessions.pop(token,None)
        _json(handler,200,{"success":True}, "mineral_manager=; Path=/manager-api; HttpOnly; SameSite=Strict; Max-Age=0")
        return True
    if path.startswith("/manager-api/"):
        _unauthorized(handler); return True
    return False
