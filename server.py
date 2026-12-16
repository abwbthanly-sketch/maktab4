#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تعاهدوا — نظام حلقات القرآن الكريم في المدرسة
خادم ويب بلا اعتماد على مكتبات خارجية (Python 3.9+ فقط) وقاعدة بيانات SQLite.

التشغيل:   python3 server.py
متغيرات اختيارية:
  TAAHADO_DATA=./data     مجلد قاعدة البيانات والنسخ الاحتياطية
  TAAHADO_PORT=8080       المنفذ
  TAAHADO_HOST=0.0.0.0    العنوان (0.0.0.0 ليعمل على الشبكة)
  TAAHADO_TRUST_PROXY=1   الوثوق بترويسة X-Forwarded-* خلف وكيل عكسي (HTTPS)
أوامر:  python3 server.py --reset-admin   لتوليد كود جديد للمشرف العام (استعادة الوصول)
"""
import os
import sys
import json
import time
import hashlib
import sqlite3
import threading
import traceback
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

import store
import logic
import api
from api import ApiError, Raw, ROUTES, PERMS, DEFAULT_TEACHER_PERMS

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DATA = os.environ.get("TAAHADO_DATA") or os.path.join(BASE, "data")
DB_PATH = os.path.join(DATA, "taahado.db")
TRUST_PROXY = os.environ.get("TAAHADO_TRUST_PROXY") == "1"
COOKIE = "taahado_session"
MAX_BODY = 1024 * 1024

MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
        ".ico": "image/x-icon", ".json": "application/json; charset=utf-8", ".webmanifest": "application/manifest+json",
        ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}

# ---------------------------------------------------------------- حماية من تخمين الأكواد
_fails = {}
_fails_lock = threading.Lock()
MAX_FAILS, WINDOW = int(os.environ.get("TAAHADO_MAX_FAILS", 8)), 600


def _blocked(ip):
    now = time.time()
    with _fails_lock:
        lst = [t for t in _fails.get(ip, []) if now - t < WINDOW]
        _fails[ip] = lst
        return len(lst) >= MAX_FAILS


def _fail(ip):
    with _fails_lock:
        _fails.setdefault(ip, []).append(time.time())


def _ok(ip):
    with _fails_lock:
        _fails.pop(ip, None)


# ---------------------------------------------------------------- التهيئة
def seed(db):
    logic.secret(db)
    if db.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 0:
        for i, n in enumerate(["أول ثانوي", "ثاني ثانوي", "ثالث ثانوي"], 1):
            db.execute("INSERT INTO classes(name,sort_order,created_at) VALUES(?,?,?)", (n, i, store.now_iso()))
    created = None
    if db.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0] == 0:
        code = logic.new_unique_code(db)
        db.execute("INSERT INTO users(name,role,code_hash,permissions,active,created_at) VALUES(?,?,?,?,1,?)",
                   ("المشرف العام", "admin", logic.code_hash(db, code), ",".join(sorted(PERMS)), store.now_iso()))
        created = logic.fmt_code(code)
    db.commit()
    logic.get_settings(db)
    return created


def reset_admin(db):
    code = logic.new_unique_code(db)
    h = logic.code_hash(db, code)
    u = db.execute("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1").fetchone()
    if u:
        db.execute("UPDATE users SET code_hash=?, active=1 WHERE id=?", (h, u["id"]))
        db.execute("DELETE FROM sessions WHERE kind='user' AND subject_id=?", (u["id"],))
    else:
        db.execute("INSERT INTO users(name,role,code_hash,permissions,active,created_at) VALUES(?,?,?,?,1,?)",
                   ("المشرف العام", "admin", h, ",".join(sorted(PERMS)), store.now_iso()))
    db.commit()
    return logic.fmt_code(code)


def backup_loop():
    bdir = os.path.join(DATA, "backups")
    os.makedirs(bdir, exist_ok=True)
    while True:
        try:
            name = "taahado-%s.db" % logic.d2s(logic.today())
            path = os.path.join(bdir, name)
            if not os.path.exists(path):
                src = store.connect(DB_PATH)
                dst = sqlite3.connect(path + ".tmp")
                src.backup(dst)
                dst.close()
                src.close()
                os.replace(path + ".tmp", path)
                files = sorted(f for f in os.listdir(bdir) if f.endswith(".db"))
                for old in files[:-30]:
                    os.remove(os.path.join(bdir, old))
        except Exception:
            traceback.print_exc()
        time.sleep(3600)


# ---------------------------------------------------------------- المعالج
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Taahado"
    sys_version = ""

    def log_message(self, fmt, *args):
        if os.environ.get("TAAHADO_VERBOSE"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---- أدوات
    def client_ip(self):
        if TRUST_PROXY:
            xff = self.headers.get("X-Forwarded-For")
            if xff:
                return xff.split(",")[0].strip()
        return self.client_address[0]

    def is_https(self):
        return TRUST_PROXY and self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def send_bytes(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                         "script-src 'self'; font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status, obj, extra=None):
        h = {"Cache-Control": "no-store"}
        h.update(extra or {})
        self.send_bytes(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", h)

    def cookie_token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                return v
        return None

    # ---- الطرق
    def do_GET(self):
        self.dispatch()

    do_POST = do_PUT = do_DELETE = do_HEAD = do_GET

    def dispatch(self):
        try:
            u = urlparse(self.path)
            path = unquote(u.path)
            if path.startswith("/api/"):
                return self.handle_api(path, {k: v[0] for k, v in parse_qs(u.query).items()})
            if self.command not in ("GET", "HEAD"):
                return self.send_json(405, {"error": "الطريقة غير مسموحة"})
            return self.handle_static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            try:
                self.send_json(500, {"error": "حدث خطأ غير متوقع في الخادم"})
            except Exception:
                pass

    def handle_static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not full.startswith(WEB + os.sep) or not os.path.isfile(full):
            full = os.path.join(WEB, "index.html")   # SPA fallback
            if "." in os.path.basename(path):
                return self.send_bytes(404, "غير موجود".encode(), "text/plain; charset=utf-8")
        with open(full, "rb") as f:
            body = f.read()
        ext = os.path.splitext(full)[1].lower()
        self.send_bytes(200, body, MIME.get(ext, "application/octet-stream"), {"Cache-Control": "no-cache"})

    def handle_api(self, path, query):
        ip = self.client_ip()
        method = self.command
        if method == "HEAD":
            method = "GET"
        match = None
        for m, rx, fn, auth in ROUTES:
            if m != method:
                continue
            mm = rx.match(path)
            if mm:
                match = (fn, auth, mm.groupdict())
                break
        if not match:
            return self.send_json(404, {"error": "المسار غير موجود"})
        fn, authreq, params = match

        body = {}
        if method in ("POST", "PUT", "DELETE"):
            if self.headers.get("X-Requested-With") != "taahado":
                return self.send_json(403, {"error": "طلب غير مسموح"})
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self.send_json(413, {"error": "حجم الطلب كبير جدًا"})
            raw = self.rfile.read(n) if n else b""
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:
                    return self.send_json(400, {"error": "صيغة الطلب غير صحيحة"})
                if not isinstance(body, dict):
                    return self.send_json(400, {"error": "صيغة الطلب غير صحيحة"})

        db = store.connect(DB_PATH)
        try:
            ctx = api.Ctx()
            ctx.db, ctx.q, ctx.p, ctx.body = db, query, params, body
            ctx.token, ctx.set_cookie = self.cookie_token(), None
            ctx.kind = ctx.uid = ctx.name = None
            ctx.perms, ctx.classes, ctx.teacher_ref = set(), set(), None
            logic.get_settings(db)
            self.resolve_auth(ctx)

            if authreq != "public":
                if not ctx.kind:
                    return self.send_json(401, {"error": "يلزم تسجيل الدخول"})
                if authreq == "admin" and ctx.kind != "admin":
                    return self.send_json(403, {"error": "هذه الصفحة للمشرف العام فقط"})
                if authreq == "staff" and ctx.kind == "student":
                    return self.send_json(403, {"error": "غير مصرح لك بهذا الإجراء"})
            if fn is api.api_login:
                if _blocked(ip):
                    return self.send_json(429, {"error": "محاولات كثيرة خاطئة. حاول بعد عدة دقائق."})
            try:
                res = fn(ctx)
                db.commit()
            except ApiError as e:
                db.rollback()
                if fn is api.api_login and e.status in (400, 401):
                    _fail(ip)
                return self.send_json(e.status, {"error": e.msg})
            if fn is api.api_login:
                _ok(ip)
            extra = {}
            if ctx.set_cookie is not None:
                attrs = "; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if self.is_https() else "")
                if ctx.set_cookie:
                    extra["Set-Cookie"] = "%s=%s%s; Max-Age=%d" % (COOKIE, ctx.set_cookie, attrs, 30 * 86400)
                else:
                    extra["Set-Cookie"] = "%s=%s; Max-Age=0%s" % (COOKIE, "", attrs)
            if isinstance(res, Raw):
                extra.update(res.headers)
                extra["Cache-Control"] = "no-store"
                return self.send_bytes(200, res.body, res.ctype, extra)
            return self.send_json(200, res, extra)
        except sqlite3.IntegrityError as e:
            db.rollback()
            traceback.print_exc()
            return self.send_json(409, {"error": "تعذّر الحفظ بسبب تعارض في البيانات"})
        finally:
            db.close()

    def resolve_auth(self, ctx):
        if not ctx.token:
            return
        db = ctx.db
        h = hashlib.sha256(ctx.token.encode()).hexdigest()
        s = db.execute("SELECT * FROM sessions WHERE token_hash=?", (h,)).fetchone()
        if not s or s["expires_at"] < store.now_iso():
            return
        if s["kind"] == "user":
            u = db.execute("SELECT * FROM users WHERE id=? AND active=1", (s["subject_id"],)).fetchone()
            if not u:
                return
            ctx.kind, ctx.uid, ctx.name = u["role"], u["id"], u["name"]
            ctx.teacher_ref = u["id"]
            ctx.perms = {p for p in u["permissions"].split(",") if p}
            ctx.classes = {r["class_id"] for r in db.execute("SELECT class_id FROM teacher_classes WHERE user_id=?", (u["id"],))}
        else:
            st = db.execute("SELECT * FROM students WHERE id=? AND active=1", (s["subject_id"],)).fetchone()
            if not st:
                return
            ctx.kind, ctx.uid, ctx.name = "student", st["id"], st["name"]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


def main():
    global DATA, DB_PATH
    os.makedirs(DATA, exist_ok=True)
    db = store.init(DB_PATH)
    if "--reset-admin" in sys.argv:
        print("\nكود دخول المشرف العام الجديد:  %s\n" % reset_admin(db))
        return
    created = seed(db)
    db.close()
    if created:
        msg = "كود دخول المشرف العام (احفظه، ثم غيّره من الإعدادات):  %s" % created
        with open(os.path.join(DATA, "ADMIN_CODE.txt"), "w", encoding="utf-8") as f:
            f.write(msg + "\n")
        try:
            os.chmod(os.path.join(DATA, "ADMIN_CODE.txt"), 0o600)
        except OSError:
            pass
        print("=" * 60 + "\n" + msg + "\n(محفوظ أيضًا في %s)\n" % os.path.join(DATA, "ADMIN_CODE.txt") + "=" * 60)
    threading.Thread(target=backup_loop, daemon=True).start()
    host = os.environ.get("TAAHADO_HOST", "0.0.0.0")
    port = int(os.environ.get("TAAHADO_PORT") or os.environ.get("PORT") or 8080)
    srv = Server((host, port), Handler)
    print("تعاهدوا يعمل على:  http://localhost:%d   (Ctrl+C للإيقاف)" % port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nتم الإيقاف.")


if __name__ == "__main__":
    main()
