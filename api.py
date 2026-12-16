# -*- coding: utf-8 -*-
"""واجهة البرمجة (REST/JSON) لتطبيق «تعاهدوا» مع فرض الصلاحيات على الخادم."""
import re
import os
import io
import json
import time
import sqlite3
import hashlib
import secrets
import tempfile
import datetime as dt

import quran
import logic
from logic import d2s, parse_date
from store import now_iso, rows, one


class ApiError(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


class Raw:
    def __init__(self, body, ctype, headers=None):
        self.body, self.ctype, self.headers = body, ctype, headers or {}


PERMS = {
    "students_manage": "إضافة الطلاب وتعديل بياناتهم ونقلهم",
    "students_delete": "حذف الطلاب",
    "points_manual": "منح نقاط أو خصمها يدويًا",
    "certificates": "إصدار الشهادات",
    "reports": "الاطلاع على التقارير",
    "records_delete": "حذف الإنجازات والواجبات",
}
DEFAULT_TEACHER_PERMS = ["students_manage", "students_delete", "points_manual", "certificates", "reports", "records_delete"]
TYPES = ("hifz", "muraja", "tilawa")

ROUTES = []


def route(method, pattern, auth="staff"):
    rx = re.compile("^" + re.sub(r"<(\w+)>", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn, auth))
        return fn
    return deco


class Ctx:
    pass


# ---------------------------------------------------------------- مساعدات التحقق
def _str(body, key, lo=0, hi=200, required=False, default=""):
    v = body.get(key, None)
    if v is None:
        if required:
            raise ApiError(400, "الحقل مطلوب: " + key)
        return default
    if not isinstance(v, str):
        raise ApiError(400, "قيمة غير صالحة: " + key)
    v = re.sub(r"\s+", " ", v).strip() if hi <= 200 else v.strip()
    if required and len(v) < max(lo, 1):
        raise ApiError(400, "الحقل مطلوب أو قصير جدًا")
    if len(v) > hi:
        raise ApiError(400, "النص طويل جدًا (الحد %d حرفًا)" % hi)
    return v


def _int(body, key, lo=None, hi=None, required=True, default=None):
    v = body.get(key, None)
    if v is None or v == "":
        if required:
            raise ApiError(400, "الحقل مطلوب: " + key)
        return default
    try:
        if isinstance(v, bool):
            raise ValueError
        f = float(v)
        if f != int(f):
            raise ValueError
        v = int(f)
    except (TypeError, ValueError):
        raise ApiError(400, "قيمة رقمية غير صالحة: " + key)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ApiError(400, "قيمة خارج المدى المسموح: " + key)
    return v


def _date(body, key, required=True, default=None, allow_future=False):
    v = body.get(key)
    if not v:
        if required:
            raise ApiError(400, "التاريخ مطلوب")
        return default
    d = parse_date(v)
    if not d:
        raise ApiError(400, "تاريخ غير صالح")
    if not allow_future and d > logic.today():
        raise ApiError(400, "لا يمكن اختيار تاريخ في المستقبل")
    if d.year < 2000:
        raise ApiError(400, "تاريخ غير صالح")
    return d2s(d)


def _qdate(q, key, default):
    v = q.get(key)
    if not v:
        return default
    if not parse_date(v):
        raise ApiError(400, "تاريخ غير صالح")
    return v


def _type(body, key="type"):
    v = body.get(key)
    if v not in TYPES:
        raise ApiError(400, "نوع غير صالح (حفظ/مراجعة/تلاوة)")
    return v


def _range(body, required):
    """يتحقق من نطاق السور والآيات؛ يعيد (from_surah, from_ayah, to_surah, to_ayah)."""
    keys = ("from_surah", "from_ayah", "to_surah", "to_ayah")
    vals = [body.get(k) for k in keys]
    if all(v in (None, "") for v in vals):
        if required:
            raise ApiError(400, "حدد السورة والآيات")
        return (None, None, None, None)
    if any(v in (None, "") for v in vals):
        raise ApiError(400, "أكمل نطاق السور والآيات (من/إلى)")
    fs, fa, ts, ta = [_int(body, k) for k in keys]
    if not quran.valid_pos(fs, fa):
        raise ApiError(400, "آية البداية غير صحيحة لهذه السورة")
    if not quran.valid_pos(ts, ta):
        raise ApiError(400, "آية النهاية غير صحيحة لهذه السورة")
    if (fs, fa) > (ts, ta):
        raise ApiError(400, "بداية النطاق بعد نهايته")
    return (fs, fa, ts, ta)


def _pages(body, key="pages", required=True):
    v = body.get(key)
    if v in (None, ""):
        if required:
            raise ApiError(400, "مقدار الإنجاز بالأوجه مطلوب")
        return None
    try:
        f = round(float(v) * 4) / 4
    except (TypeError, ValueError):
        raise ApiError(400, "مقدار الإنجاز غير صالح")
    if not (0 < f <= quran.TOTAL_PAGES):
        raise ApiError(400, "مقدار الإنجاز يجب أن يكون أكبر من صفر")
    return f


def need(ctx, perm):
    if ctx.kind == "admin":
        return
    if ctx.kind == "teacher" and perm in ctx.perms:
        return
    raise ApiError(403, "ليست لديك صلاحية لهذا الإجراء")


def log(ctx, action, detail=""):
    ctx.db.execute("INSERT INTO activity(ts,actor,action,detail) VALUES(?,?,?,?)",
                   (now_iso(), "%s (%s)" % (ctx.name, "مشرف" if ctx.kind == "admin" else "معلم"), action, detail[:300]))


def class_ok(ctx, class_id):
    if ctx.kind == "admin":
        return True
    return ctx.kind == "teacher" and class_id in ctx.classes


def get_class(ctx, cid, check=True):
    c = one(ctx.db.execute("SELECT * FROM classes WHERE id=?", (cid,)))
    if not c:
        raise ApiError(404, "الفصل غير موجود")
    if check and not class_ok(ctx, c["id"]):
        raise ApiError(403, "هذا الفصل ليس ضمن صلاحياتك")
    return c


def get_student(ctx, sid):
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        raise ApiError(404, "الطالب غير موجود")
    s = one(ctx.db.execute("SELECT s.*, c.name class_name FROM students s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (sid,)))
    if not s:
        raise ApiError(404, "الطالب غير موجود")
    if ctx.kind == "student":
        if s["id"] != ctx.uid:
            raise ApiError(403, "غير مصرح لك بالاطلاع على بيانات هذا الطالب")
    elif not class_ok(ctx, s["class_id"]):
        raise ApiError(403, "هذا الطالب ليس ضمن فصولك")
    return s


def public_student(s, ctx):
    d = {k: s[k] for k in ("id", "name", "class_id", "class_name", "active", "created_at")}
    if ctx.kind != "student":
        d["phone"], d["notes"] = s["phone"], s["notes"]
    return d


def _scope_classes(ctx):
    if ctx.kind == "admin":
        return [r["id"] for r in ctx.db.execute("SELECT id FROM classes ORDER BY sort_order,id")]
    return sorted(ctx.classes)


# ---------------------------------------------------------------- الدخول
@route("GET", "/api/public", "public")
def api_public(ctx):
    st = logic.get_settings(ctx.db)
    return {"app_name": st["app_name"], "school_name": st["school_name"]}


@route("POST", "/api/login", "public")
def api_login(ctx):
    code = logic.norm_code(ctx.body.get("code"))
    if len(code) < 6:
        raise ApiError(400, "أدخل كود الدخول")
    h = logic.code_hash(ctx.db, code)
    u = one(ctx.db.execute("SELECT * FROM users WHERE code_hash=?", (h,)))
    kind, subj = None, None
    if u:
        if not u["active"]:
            raise ApiError(403, "هذا الحساب موقوف، تواصل مع المشرف")
        kind, subj = "user", u
        ctx.db.execute("UPDATE users SET last_login=? WHERE id=?", (now_iso(), u["id"]))
    else:
        s = one(ctx.db.execute("SELECT * FROM students WHERE code_hash=?", (h,)))
        if s:
            if not s["active"]:
                raise ApiError(403, "هذا الحساب موقوف، تواصل مع معلمك")
            kind, subj = "student", s
            ctx.db.execute("UPDATE students SET last_login=? WHERE id=?", (now_iso(), s["id"]))
    if not subj:
        raise ApiError(401, "كود الدخول غير صحيح")
    token = secrets.token_urlsafe(32)
    exp = (dt.datetime.utcnow() + dt.timedelta(days=30 if kind == "student" else 14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ctx.db.execute("INSERT INTO sessions(token_hash,kind,subject_id,created_at,expires_at) VALUES(?,?,?,?,?)",
                   (hashlib.sha256(token.encode()).hexdigest(), kind, subj["id"], now_iso(), exp))
    ctx.set_cookie = token
    ctx.db.execute("DELETE FROM sessions WHERE expires_at < ?", (now_iso(),))
    return {"ok": True}


@route("POST", "/api/logout", "public")
def api_logout(ctx):
    if ctx.token:
        ctx.db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(ctx.token.encode()).hexdigest(),))
    ctx.set_cookie = ""
    return {"ok": True}


def _me_payload(ctx):
    st = logic.get_settings(ctx.db)
    cfg = {k: st[k] for k in PUBLIC_KEYS_SAFE}
    cfg["today"] = d2s(logic.today())
    out = {"role": ctx.kind, "id": ctx.uid, "name": ctx.name, "config": cfg}
    if ctx.kind == "student":
        s = get_student(ctx, ctx.uid)
        out["class_id"], out["class_name"] = s["class_id"], s["class_name"]
    else:
        out["permissions"] = sorted(PERMS.keys()) if ctx.kind == "admin" else sorted(ctx.perms)
        ids = _scope_classes(ctx)
        out["classes"] = rows(ctx.db.execute("SELECT id,name FROM classes WHERE id IN (%s) ORDER BY sort_order,id" % (",".join("?" * len(ids)) or "NULL"), ids))
    return out


PUBLIC_KEYS_SAFE = logic.PUBLIC_KEYS


@route("GET", "/api/me", "any")
def api_me(ctx):
    return _me_payload(ctx)


@route("POST", "/api/me/code", "staff")
def api_change_my_code(ctx):
    cur = ctx.body.get("current_code")
    new = logic.norm_code(ctx.body.get("new_code"))
    u = one(ctx.db.execute("SELECT * FROM users WHERE id=?", (ctx.uid,)))
    if logic.code_hash(ctx.db, cur) != u["code_hash"]:
        raise ApiError(400, "الكود الحالي غير صحيح")
    if len(new) < 6 or len(new) > 20:
        raise ApiError(400, "الكود الجديد يجب أن يكون من 6 إلى 20 حرفًا أو رقمًا")
    h = logic.code_hash(ctx.db, new)
    if logic.code_taken(ctx.db, h, exclude_user=ctx.uid):
        raise ApiError(409, "هذا الكود مستخدم، اختر كودًا آخر")
    ctx.db.execute("UPDATE users SET code_hash=? WHERE id=?", (h, ctx.uid))
    log(ctx, "تغيير كود الدخول الخاص")
    return {"ok": True}


# ---------------------------------------------------------------- الإعدادات
@route("GET", "/api/settings", "admin")
def api_settings_get(ctx):
    st = logic.get_settings(ctx.db)
    return {k: st[k] for k in st}


@route("PUT", "/api/settings", "admin")
def api_settings_put(ctx):
    b = ctx.body
    st = logic.get_settings(ctx.db)
    if "app_name" in b:
        logic.set_setting(ctx.db, "app_name", _str(b, "app_name", 2, 40, True))
    if "school_name" in b:
        logic.set_setting(ctx.db, "school_name", _str(b, "school_name", 2, 80, True))
    if "supervisor_name" in b:
        logic.set_setting(ctx.db, "supervisor_name", _str(b, "supervisor_name", 2, 80, True))
    if "tz_offset" in b:
        logic.set_setting(ctx.db, "tz_offset", _int(b, "tz_offset", -12, 14))
    if "weekend_days" in b:
        wd = b["weekend_days"]
        if not isinstance(wd, list) or any(not isinstance(x, int) or not 0 <= x <= 6 for x in wd):
            raise ApiError(400, "أيام العطلة غير صالحة")
        logic.set_setting(ctx.db, "weekend_days", sorted(set(wd)))
    if "points_rates" in b:
        pr = b["points_rates"]
        out = {}
        for t in TYPES:
            v = _int(pr, t, 0, 1000)
            out[t] = v
        logic.set_setting(ctx.db, "points_rates", out)
    if "rating_factors" in b:
        rf = b["rating_factors"]
        out = {}
        for k in "12345":
            try:
                f = float(rf.get(k))
            except (TypeError, ValueError):
                raise ApiError(400, "معامل التقدير غير صالح")
            if not 0 <= f <= 3:
                raise ApiError(400, "معامل التقدير يجب أن يكون بين 0 و 3")
            out[k] = f
        logic.set_setting(ctx.db, "rating_factors", out)
    if "points_attendance" in b:
        pa = b["points_attendance"]
        logic.set_setting(ctx.db, "points_attendance", {k: _int(pa, k, -100, 1000) for k in ("present", "late", "absent", "excused")})
    if "points_homework_bonus" in b:
        logic.set_setting(ctx.db, "points_homework_bonus", _int(b, "points_homework_bonus", 0, 1000))
    if "levels" in b:
        lv = b["levels"]
        if not isinstance(lv, list) or not 2 <= len(lv) <= 12:
            raise ApiError(400, "المستويات غير صالحة")
        clean = []
        for x in lv:
            clean.append({"name": _str(x, "name", 1, 30, True), "at": _int(x, "at", 0, 10 ** 7)})
        clean.sort(key=lambda x: x["at"])
        if clean[0]["at"] != 0:
            raise ApiError(400, "يجب أن يبدأ أول مستوى من صفر نقطة")
        logic.set_setting(ctx.db, "levels", clean)
    log(ctx, "تعديل إعدادات التطبيق")
    return api_settings_get(ctx)


# ---------------------------------------------------------------- الفصول
@route("GET", "/api/classes", "staff")
def api_classes(ctx):
    ids = _scope_classes(ctx)
    out = []
    for cid in ids:
        c = one(ctx.db.execute("SELECT * FROM classes WHERE id=?", (cid,)))
        c["students"] = ctx.db.execute("SELECT COUNT(*) FROM students WHERE class_id=? AND active=1", (cid,)).fetchone()[0]
        c["teachers"] = rows(ctx.db.execute(
            "SELECT u.id,u.name FROM users u JOIN teacher_classes tc ON tc.user_id=u.id WHERE tc.class_id=? AND u.active=1", (cid,))) if ctx.kind == "admin" else []
        out.append(c)
    out.sort(key=lambda c: (c["sort_order"], c["id"]))
    return {"classes": out}


@route("POST", "/api/classes", "admin")
def api_class_add(ctx):
    name = _str(ctx.body, "name", 2, 60, True)
    if ctx.db.execute("SELECT 1 FROM classes WHERE name=?", (name,)).fetchone():
        raise ApiError(409, "يوجد فصل بهذا الاسم")
    mx = ctx.db.execute("SELECT COALESCE(MAX(sort_order),0) FROM classes").fetchone()[0]
    cur = ctx.db.execute("INSERT INTO classes(name,sort_order,created_at) VALUES(?,?,?)", (name, mx + 1, now_iso()))
    log(ctx, "إضافة فصل", name)
    return {"id": cur.lastrowid}


@route("PUT", "/api/classes/<id>", "admin")
def api_class_edit(ctx):
    c = get_class(ctx, int(ctx.p["id"]))
    name = _str(ctx.body, "name", 2, 60, True)
    if ctx.db.execute("SELECT 1 FROM classes WHERE name=? AND id!=?", (name, c["id"])).fetchone():
        raise ApiError(409, "يوجد فصل بهذا الاسم")
    ctx.db.execute("UPDATE classes SET name=? WHERE id=?", (name, c["id"]))
    log(ctx, "تعديل فصل", "%s ← %s" % (c["name"], name))
    return {"ok": True}


@route("DELETE", "/api/classes/<id>", "admin")
def api_class_del(ctx):
    c = get_class(ctx, int(ctx.p["id"]))
    n = ctx.db.execute("SELECT COUNT(*) FROM students WHERE class_id=?", (c["id"],)).fetchone()[0]
    if n:
        raise ApiError(409, "لا يمكن حذف فصل فيه طلاب؛ انقل الطلاب أولًا")
    ctx.db.execute("DELETE FROM classes WHERE id=?", (c["id"],))
    log(ctx, "حذف فصل", c["name"])
    return {"ok": True}


# ---------------------------------------------------------------- المعلمون
def _teacher_view(db, u):
    d = {"id": u["id"], "name": u["name"], "role": u["role"], "active": bool(u["active"]),
         "created_at": u["created_at"], "last_login": u["last_login"],
         "permissions": [p for p in u["permissions"].split(",") if p]}
    d["class_ids"] = [r["class_id"] for r in db.execute("SELECT class_id FROM teacher_classes WHERE user_id=?", (u["id"],))]
    return d


def _clean_perms(v):
    if not isinstance(v, list):
        raise ApiError(400, "الصلاحيات غير صالحة")
    return ",".join(sorted({p for p in v if p in PERMS}))


def _clean_class_ids(ctx, v):
    if not isinstance(v, list):
        raise ApiError(400, "الفصول غير صالحة")
    ids = []
    for x in v:
        if not isinstance(x, int) or not ctx.db.execute("SELECT 1 FROM classes WHERE id=?", (x,)).fetchone():
            raise ApiError(400, "فصل غير موجود")
        ids.append(x)
    return sorted(set(ids))


@route("GET", "/api/teachers", "admin")
def api_teachers(ctx):
    return {"teachers": [_teacher_view(ctx.db, u) for u in ctx.db.execute("SELECT * FROM users ORDER BY role, name")],
            "perms": PERMS}


@route("POST", "/api/teachers", "admin")
def api_teacher_add(ctx):
    b = ctx.body
    name = _str(b, "name", 2, 80, True)
    role = b.get("role", "teacher")
    if role not in ("teacher", "admin"):
        raise ApiError(400, "الدور غير صالح")
    perms = _clean_perms(b.get("permissions", DEFAULT_TEACHER_PERMS))
    cids = _clean_class_ids(ctx, b.get("class_ids", []))
    custom = logic.norm_code(b.get("code")) if b.get("code") else None
    if custom:
        if len(custom) < 6 or len(custom) > 20:
            raise ApiError(400, "الكود يجب أن يكون من 6 إلى 20 حرفًا أو رقمًا")
        if logic.code_taken(ctx.db, logic.code_hash(ctx.db, custom)):
            raise ApiError(409, "هذا الكود مستخدم، اختر كودًا آخر")
        code = custom
    else:
        code = logic.new_unique_code(ctx.db)
    cur = ctx.db.execute("INSERT INTO users(name,role,code_hash,permissions,active,created_at) VALUES(?,?,?,?,1,?)",
                         (name, role, logic.code_hash(ctx.db, code), perms, now_iso()))
    for cid in cids:
        ctx.db.execute("INSERT INTO teacher_classes(user_id,class_id) VALUES(?,?)", (cur.lastrowid, cid))
    log(ctx, "إنشاء حساب " + ("مشرف" if role == "admin" else "معلم"), name)
    return {"id": cur.lastrowid, "code": logic.fmt_code(code)}


def _count_active_admins(db, exclude=None):
    return db.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id!=?", (exclude or 0,)).fetchone()[0]


@route("PUT", "/api/teachers/<id>", "admin")
def api_teacher_edit(ctx):
    uid = int(ctx.p["id"])
    u = one(ctx.db.execute("SELECT * FROM users WHERE id=?", (uid,)))
    if not u:
        raise ApiError(404, "الحساب غير موجود")
    b = ctx.body
    name = _str(b, "name", 2, 80, True) if "name" in b else u["name"]
    role = b.get("role", u["role"])
    if role not in ("teacher", "admin"):
        raise ApiError(400, "الدور غير صالح")
    active = int(bool(b.get("active", u["active"])))
    if u["role"] == "admin" and (role != "admin" or not active) and _count_active_admins(ctx.db, uid) == 0:
        raise ApiError(409, "لا يمكن إيقاف آخر مشرف عام أو تغيير دوره")
    if uid == ctx.uid and (not active or role != u["role"]):
        raise ApiError(409, "لا يمكنك إيقاف حسابك أو تغيير دورك بنفسك")
    perms = _clean_perms(b["permissions"]) if "permissions" in b else u["permissions"]
    ctx.db.execute("UPDATE users SET name=?, role=?, active=?, permissions=? WHERE id=?", (name, role, active, perms, uid))
    if "class_ids" in b:
        cids = _clean_class_ids(ctx, b["class_ids"])
        ctx.db.execute("DELETE FROM teacher_classes WHERE user_id=?", (uid,))
        for cid in cids:
            ctx.db.execute("INSERT INTO teacher_classes(user_id,class_id) VALUES(?,?)", (uid, cid))
    if not active:
        ctx.db.execute("DELETE FROM sessions WHERE kind='user' AND subject_id=?", (uid,))
    log(ctx, "تعديل حساب", name)
    return {"ok": True}


@route("POST", "/api/teachers/<id>/reset-code", "admin")
def api_teacher_reset(ctx):
    uid = int(ctx.p["id"])
    u = one(ctx.db.execute("SELECT * FROM users WHERE id=?", (uid,)))
    if not u:
        raise ApiError(404, "الحساب غير موجود")
    code = logic.new_unique_code(ctx.db)
    ctx.db.execute("UPDATE users SET code_hash=? WHERE id=?", (logic.code_hash(ctx.db, code), uid))
    ctx.db.execute("DELETE FROM sessions WHERE kind='user' AND subject_id=?", (uid,))
    log(ctx, "إعادة توليد كود دخول", u["name"])
    return {"code": logic.fmt_code(code)}


@route("DELETE", "/api/teachers/<id>", "admin")
def api_teacher_del(ctx):
    uid = int(ctx.p["id"])
    u = one(ctx.db.execute("SELECT * FROM users WHERE id=?", (uid,)))
    if not u:
        raise ApiError(404, "الحساب غير موجود")
    if uid == ctx.uid:
        raise ApiError(409, "لا يمكنك حذف حسابك")
    if u["role"] == "admin" and _count_active_admins(ctx.db, uid) == 0:
        raise ApiError(409, "لا يمكن حذف آخر مشرف عام")
    ctx.db.execute("DELETE FROM sessions WHERE kind='user' AND subject_id=?", (uid,))
    ctx.db.execute("DELETE FROM users WHERE id=?", (uid,))
    log(ctx, "حذف حساب", u["name"])
    return {"ok": True}


# ---------------------------------------------------------------- الطلاب
def _student_list(ctx, class_id=None, q="", active=1):
    ids = _scope_classes(ctx)
    if class_id:
        if class_id not in ids:
            raise ApiError(403, "هذا الفصل ليس ضمن صلاحياتك")
        ids = [class_id]
    if not ids:
        return []
    since = d2s(logic.today() - dt.timedelta(days=7))
    sql = ("SELECT s.id,s.name,s.class_id,c.name class_name,s.phone,s.notes,s.active,s.created_at,"
           "COALESCE((SELECT SUM(amount) FROM points WHERE student_id=s.id),0) points,"
           "(SELECT MAX(date) FROM records WHERE student_id=s.id) last_record,"
           "(SELECT COUNT(*) FROM records WHERE student_id=s.id AND date>=?) records_7d "
           "FROM students s JOIN classes c ON c.id=s.class_id WHERE s.class_id IN (%s) AND s.active=?" % ",".join("?" * len(ids)))
    args = [since] + ids + [1 if active else 0]
    if q:
        sql += " AND s.name LIKE ?"
        args.append("%" + q.replace("%", "").replace("_", "") + "%")
    sql += " ORDER BY c.sort_order, c.id, s.name"
    items = rows(ctx.db.execute(sql, args))
    rk = {}
    for cid in ids:
        for it in logic.leaderboard(ctx.db, cid, "all"):
            rk[it["student_id"]] = it["rank"]
    for it in items:
        it["rank"] = rk.get(it["id"])
    return items


@route("GET", "/api/students", "staff")
def api_students(ctx):
    cid = int(ctx.q["class_id"]) if ctx.q.get("class_id", "").isdigit() else None
    items = _student_list(ctx, cid, (ctx.q.get("q") or "").strip()[:60], ctx.q.get("archived") != "1")
    return {"students": items}


def _dup_name(db, class_id, name, exclude=None):
    return db.execute("SELECT 1 FROM students WHERE class_id=? AND lower(name)=lower(?) AND id!=?",
                      (class_id, name, exclude or 0)).fetchone()


@route("POST", "/api/students", "staff")
def api_student_add(ctx):
    need(ctx, "students_manage")
    b = ctx.body
    name = _str(b, "name", 2, 80, True)
    c = get_class(ctx, _int(b, "class_id"))
    if _dup_name(ctx.db, c["id"], name):
        raise ApiError(409, "يوجد طالب بنفس الاسم في هذا الفصل")
    code = logic.new_unique_code(ctx.db)
    cur = ctx.db.execute("INSERT INTO students(name,class_id,code_hash,phone,notes,created_at) VALUES(?,?,?,?,?,?)",
                         (name, c["id"], logic.code_hash(ctx.db, code), _str(b, "phone", 0, 30), _str(b, "notes", 0, 500), now_iso()))
    log(ctx, "إضافة طالب", "%s - %s" % (name, c["name"]))
    return {"id": cur.lastrowid, "code": logic.fmt_code(code)}


@route("POST", "/api/students/bulk", "staff")
def api_student_bulk(ctx):
    need(ctx, "students_manage")
    c = get_class(ctx, _int(ctx.body, "class_id"))
    names = ctx.body.get("names")
    if not isinstance(names, list) or not names:
        raise ApiError(400, "أدخل أسماء الطلاب")
    if len(names) > 200:
        raise ApiError(400, "الحد الأقصى 200 اسم في المرة الواحدة")
    created, skipped = [], []
    for n in names:
        n = re.sub(r"\s+", " ", str(n)).strip()
        if len(n) < 2 or len(n) > 80:
            if n:
                skipped.append({"name": n[:80], "reason": "طول الاسم غير صالح"})
            continue
        if _dup_name(ctx.db, c["id"], n) or any(x["name"].lower() == n.lower() for x in created):
            skipped.append({"name": n, "reason": "مكرر في الفصل"})
            continue
        code = logic.new_unique_code(ctx.db)
        cur = ctx.db.execute("INSERT INTO students(name,class_id,code_hash,created_at) VALUES(?,?,?,?)",
                             (n, c["id"], logic.code_hash(ctx.db, code), now_iso()))
        created.append({"id": cur.lastrowid, "name": n, "code": logic.fmt_code(code)})
    log(ctx, "إضافة طلاب دفعة واحدة", "%d طالب - %s" % (len(created), c["name"]))
    return {"created": created, "skipped": skipped, "class_name": c["name"]}


@route("PUT", "/api/students/<id>", "staff")
def api_student_edit(ctx):
    need(ctx, "students_manage")
    s = get_student(ctx, ctx.p["id"])
    b = ctx.body
    name = _str(b, "name", 2, 80, True) if "name" in b else s["name"]
    cid = s["class_id"]
    if "class_id" in b and b["class_id"] != s["class_id"]:
        nc = get_class(ctx, _int(b, "class_id"))   # المعلم لا ينقل إلا إلى فصل ضمن صلاحياته
        cid = nc["id"]
    if _dup_name(ctx.db, cid, name, s["id"]):
        raise ApiError(409, "يوجد طالب بنفس الاسم في الفصل")
    active = int(bool(b.get("active", s["active"])))
    ctx.db.execute("UPDATE students SET name=?, class_id=?, phone=?, notes=?, active=? WHERE id=?",
                   (name, cid, _str(b, "phone", 0, 30) if "phone" in b else s["phone"],
                    _str(b, "notes", 0, 500) if "notes" in b else s["notes"], active, s["id"]))
    if not active:
        ctx.db.execute("DELETE FROM sessions WHERE kind='student' AND subject_id=?", (s["id"],))
    if cid != s["class_id"]:
        log(ctx, "نقل طالب", "%s: %s ← %s" % (name, s["class_name"], get_class(ctx, cid, False)["name"]))
    else:
        log(ctx, "تعديل بيانات طالب", name)
    return {"ok": True}


@route("DELETE", "/api/students/<id>", "staff")
def api_student_del(ctx):
    need(ctx, "students_delete")
    s = get_student(ctx, ctx.p["id"])
    ctx.db.execute("DELETE FROM sessions WHERE kind='student' AND subject_id=?", (s["id"],))
    ctx.db.execute("DELETE FROM students WHERE id=?", (s["id"],))
    log(ctx, "حذف طالب", "%s - %s" % (s["name"], s["class_name"]))
    return {"ok": True}


@route("POST", "/api/students/<id>/reset-code", "staff")
def api_student_reset(ctx):
    need(ctx, "students_manage")
    s = get_student(ctx, ctx.p["id"])
    code = logic.new_unique_code(ctx.db)
    ctx.db.execute("UPDATE students SET code_hash=? WHERE id=?", (logic.code_hash(ctx.db, code), s["id"]))
    ctx.db.execute("DELETE FROM sessions WHERE kind='student' AND subject_id=?", (s["id"],))
    log(ctx, "إعادة توليد كود طالب", s["name"])
    return {"code": logic.fmt_code(code), "name": s["name"], "class_name": s["class_name"]}


def _rec_view(r):
    return r


def _asg_today(db, sid, today_s):
    return rows(db.execute("SELECT * FROM assignments WHERE student_id=? AND date=? ORDER BY id", (sid, today_s)))


@route("GET", "/api/students/<id>", "any")
def api_student_profile(ctx):
    s = get_student(ctx, ctx.p["id"])
    st = logic.get_settings(ctx.db)
    stats = logic.student_stats(ctx.db, s["id"], st)
    cls = logic.leaderboard(ctx.db, s["class_id"], "all")
    sch = logic.leaderboard(ctx.db, None, "all")
    t = d2s(logic.today())
    pending = rows(ctx.db.execute(
        "SELECT * FROM assignments WHERE student_id=? AND status='pending' AND date<=? ORDER BY date DESC, id LIMIT 30", (s["id"], t)))
    for a in pending:
        a["overdue"] = a["date"] < t
    return {
        "student": public_student(s, ctx),
        "stats": stats,
        "level": logic.level_info(st, stats["total_points"]),
        "rank": {"class_rank": logic.rank_of(cls, s["id"]), "class_size": len(cls),
                 "school_rank": logic.rank_of(sch, s["id"]), "school_size": len(sch)},
        "rank_history": logic.rank_history(ctx.db, s["id"], s["class_id"]),
        "weekly": logic.weekly_series(ctx.db, s["id"]),
        "badges": logic.badges(stats),
        "pending_assignments": pending,
        "today_records": rows(ctx.db.execute("SELECT * FROM records WHERE student_id=? AND date=? ORDER BY id", (s["id"], t))),
        "recent_records": rows(ctx.db.execute("SELECT * FROM records WHERE student_id=? ORDER BY date DESC, id DESC LIMIT 8", (s["id"],))),
    }


@route("GET", "/api/students/<id>/records", "any")
def api_student_records(ctx):
    s = get_student(ctx, ctx.p["id"])
    sql, args = "SELECT r.*, u.name teacher_name FROM records r LEFT JOIN users u ON u.id=r.teacher_id WHERE r.student_id=?", [s["id"]]
    if ctx.q.get("type") in TYPES:
        sql += " AND r.type=?"
        args.append(ctx.q["type"])
    if ctx.q.get("from"):
        sql += " AND r.date>=?"
        args.append(_qdate(ctx.q, "from", ""))
    if ctx.q.get("to"):
        sql += " AND r.date<=?"
        args.append(_qdate(ctx.q, "to", ""))
    total = ctx.db.execute(sql.replace("SELECT r.*, u.name teacher_name", "SELECT COUNT(*)", 1), args).fetchone()[0]
    limit = min(int(ctx.q.get("limit", 50) or 50), 200)
    offset = max(int(ctx.q.get("offset", 0) or 0), 0)
    sql += " ORDER BY r.date DESC, r.id DESC LIMIT ? OFFSET ?"
    return {"records": rows(ctx.db.execute(sql, args + [limit, offset])), "total": total}


@route("GET", "/api/students/<id>/points", "any")
def api_student_points(ctx):
    s = get_student(ctx, ctx.p["id"])
    items = rows(ctx.db.execute("SELECT p.*, u.name teacher_name FROM points p LEFT JOIN users u ON u.id=p.teacher_id "
                                "WHERE p.student_id=? ORDER BY p.date DESC, p.id DESC LIMIT 300", (s["id"],)))
    return {"points": items, "total": logic.total_points(ctx.db, s["id"])}


@route("GET", "/api/students/<id>/attendance", "any")
def api_student_att(ctx):
    s = get_student(ctx, ctx.p["id"])
    return {"attendance": rows(ctx.db.execute("SELECT date,status FROM attendance WHERE student_id=? ORDER BY date DESC LIMIT 120", (s["id"],)))}


# ---------------------------------------------------------------- الإنجازات
def _record_fields(b, require_range=True):
    rtype = _type(b)
    rng = _range(b, required=require_range)
    pages = _pages(b)
    rating = _int(b, "rating", 1, 5)
    completion = b.get("completion", "done")
    if completion not in ("done", "partial"):
        raise ApiError(400, "حالة الإنجاز غير صالحة")
    return {"type": rtype, "from_surah": rng[0], "from_ayah": rng[1], "to_surah": rng[2], "to_ayah": rng[3],
            "pages": pages, "rating": rating, "completion": completion,
            "mistakes": _int(b, "mistakes", 0, 500, required=False, default=0),
            "notes": _str(b, "notes", 0, 500)}


def _sync_assignment(db, aid):
    if not aid:
        return
    r = db.execute("SELECT completion FROM records WHERE assignment_id=? ORDER BY id DESC LIMIT 1", (aid,)).fetchone()
    if r is None:
        db.execute("UPDATE assignments SET status='pending' WHERE id=? AND status IN ('done','partial')", (aid,))
    else:
        done = db.execute("SELECT 1 FROM records WHERE assignment_id=? AND completion='done'", (aid,)).fetchone()
        db.execute("UPDATE assignments SET status=? WHERE id=?", ("done" if done else "partial", aid))


@route("POST", "/api/records", "staff")
def api_record_add(ctx):
    b = ctx.body
    s = get_student(ctx, _int(b, "student_id"))
    f = _record_fields(b)
    date = _date(b, "date")
    aid = b.get("assignment_id")
    if aid:
        a = one(ctx.db.execute("SELECT * FROM assignments WHERE id=?", (_int(b, "assignment_id"),)))
        if not a or a["student_id"] != s["id"]:
            raise ApiError(400, "الواجب غير تابع لهذا الطالب")
        if a["type"] != f["type"]:
            raise ApiError(400, "نوع الإنجاز لا يطابق نوع الواجب")
        aid = a["id"]
    else:
        aid = None
    now = now_iso()
    cur = ctx.db.execute(
        "INSERT INTO records(student_id,assignment_id,date,type,from_surah,from_ayah,to_surah,to_ayah,pages,rating,completion,mistakes,notes,points,teacher_id,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,?)",
        (s["id"], aid, date, f["type"], f["from_surah"], f["from_ayah"], f["to_surah"], f["to_ayah"], f["pages"], f["rating"],
         f["completion"], f["mistakes"], f["notes"], ctx.teacher_ref, now, now))
    rec = dict(f, id=cur.lastrowid, student_id=s["id"], date=date, assignment_id=aid, teacher_id=ctx.teacher_ref)
    pts = logic.apply_record_points(ctx.db, logic.get_settings(ctx.db), rec)
    _sync_assignment(ctx.db, aid)
    log(ctx, "تسجيل إنجاز", "%s - %s - %s وجه" % (s["name"], f["type"], f["pages"]))
    return {"id": rec["id"], "points": pts}


@route("PUT", "/api/records/<id>", "staff")
def api_record_edit(ctx):
    r = one(ctx.db.execute("SELECT * FROM records WHERE id=?", (int(ctx.p["id"]),)))
    if not r:
        raise ApiError(404, "السجل غير موجود")
    s = get_student(ctx, r["student_id"])
    f = _record_fields(ctx.body)
    date = _date(ctx.body, "date")
    if r["assignment_id"] and f["type"] != r["type"]:
        raise ApiError(400, "لا يمكن تغيير نوع إنجاز مرتبط بواجب")
    ctx.db.execute("UPDATE records SET date=?,type=?,from_surah=?,from_ayah=?,to_surah=?,to_ayah=?,pages=?,rating=?,completion=?,mistakes=?,notes=?,updated_at=? WHERE id=?",
                   (date, f["type"], f["from_surah"], f["from_ayah"], f["to_surah"], f["to_ayah"], f["pages"], f["rating"],
                    f["completion"], f["mistakes"], f["notes"], now_iso(), r["id"]))
    rec = dict(r, **f)
    rec["date"] = date
    pts = logic.apply_record_points(ctx.db, logic.get_settings(ctx.db), rec)
    _sync_assignment(ctx.db, r["assignment_id"])
    log(ctx, "تعديل إنجاز", s["name"])
    return {"ok": True, "points": pts}


@route("DELETE", "/api/records/<id>", "staff")
def api_record_del(ctx):
    need(ctx, "records_delete")
    r = one(ctx.db.execute("SELECT * FROM records WHERE id=?", (int(ctx.p["id"]),)))
    if not r:
        raise ApiError(404, "السجل غير موجود")
    s = get_student(ctx, r["student_id"])
    ctx.db.execute("DELETE FROM points WHERE kind IN ('record','bonus') AND ref_id=?", (r["id"],))
    ctx.db.execute("DELETE FROM records WHERE id=?", (r["id"],))
    _sync_assignment(ctx.db, r["assignment_id"])
    log(ctx, "حذف إنجاز", s["name"])
    return {"ok": True}


# ---------------------------------------------------------------- الواجبات
def _asg_filters(ctx):
    sql = ("SELECT a.*, s.name student_name, s.class_id, c.name class_name FROM assignments a "
           "JOIN students s ON s.id=a.student_id JOIN classes c ON c.id=s.class_id WHERE 1=1")
    args = []
    if ctx.kind == "student":
        sql += " AND a.student_id=?"
        args.append(ctx.uid)
    else:
        ids = _scope_classes(ctx)
        if not ids:
            return None, None
        sql += " AND s.class_id IN (%s)" % ",".join("?" * len(ids))
        args += ids
        if ctx.q.get("class_id", "").isdigit():
            cid = int(ctx.q["class_id"])
            if cid not in ids:
                raise ApiError(403, "هذا الفصل ليس ضمن صلاحياتك")
            sql += " AND s.class_id=?"
            args.append(cid)
        if ctx.q.get("student_id", "").isdigit():
            get_student(ctx, ctx.q["student_id"])
            sql += " AND a.student_id=?"
            args.append(int(ctx.q["student_id"]))
    if ctx.q.get("from"):
        sql += " AND a.date>=?"
        args.append(_qdate(ctx.q, "from", ""))
    if ctx.q.get("to"):
        sql += " AND a.date<=?"
        args.append(_qdate(ctx.q, "to", ""))
    if ctx.q.get("status") in ("pending", "done", "partial", "missed"):
        sql += " AND a.status=?"
        args.append(ctx.q["status"])
    if ctx.q.get("type") in TYPES:
        sql += " AND a.type=?"
        args.append(ctx.q["type"])
    return sql, args


@route("GET", "/api/assignments", "any")
def api_assignments(ctx):
    sql, args = _asg_filters(ctx)
    if sql is None:
        return {"assignments": []}
    sql += " ORDER BY a.date DESC, s.name, a.id LIMIT 500"
    return {"assignments": rows(ctx.db.execute(sql, args))}


@route("POST", "/api/assignments", "staff")
def api_assignment_add(ctx):
    b = ctx.body
    atype = _type(b)
    rng = _range(b, required=False)
    pages = _pages(b, required=False)
    notes = _str(b, "notes", 0, 500)
    if not rng[0] and not notes and not pages:
        raise ApiError(400, "حدد نطاق الواجب أو اكتب وصفًا له")
    date = _date(b, "date", allow_future=True)
    ids = []
    if b.get("student_ids"):
        if not isinstance(b["student_ids"], list) or len(b["student_ids"]) > 500:
            raise ApiError(400, "قائمة الطلاب غير صالحة")
        for x in b["student_ids"]:
            ids.append(get_student(ctx, x)["id"])
    elif b.get("class_id"):
        c = get_class(ctx, _int(b, "class_id"))
        ids = [r["id"] for r in ctx.db.execute("SELECT id FROM students WHERE class_id=? AND active=1", (c["id"],))]
    if not ids:
        raise ApiError(400, "اختر الطلاب أو الفصل")
    for sid in ids:
        ctx.db.execute("INSERT INTO assignments(student_id,date,type,from_surah,from_ayah,to_surah,to_ayah,pages,notes,teacher_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (sid, date, atype, rng[0], rng[1], rng[2], rng[3], pages, notes, ctx.teacher_ref, now_iso()))
    log(ctx, "إضافة واجب", "%d طالب - %s - %s" % (len(ids), atype, date))
    return {"created": len(ids)}


def _get_assignment(ctx, aid):
    a = one(ctx.db.execute("SELECT * FROM assignments WHERE id=?", (int(aid),)))
    if not a:
        raise ApiError(404, "الواجب غير موجود")
    get_student(ctx, a["student_id"])
    return a


@route("PUT", "/api/assignments/<id>", "staff")
def api_assignment_edit(ctx):
    a = _get_assignment(ctx, ctx.p["id"])
    b = ctx.body
    atype = _type(b) if "type" in b else a["type"]
    if a["status"] in ("done", "partial") and atype != a["type"]:
        raise ApiError(400, "لا يمكن تغيير نوع واجب تم تسجيل إنجاز عليه")
    rng = _range(b, required=False) if any(k in b for k in ("from_surah", "to_surah")) else (a["from_surah"], a["from_ayah"], a["to_surah"], a["to_ayah"])
    pages = _pages(b, required=False) if "pages" in b else a["pages"]
    date = _date(b, "date", allow_future=True) if "date" in b else a["date"]
    notes = _str(b, "notes", 0, 500) if "notes" in b else a["notes"]
    ctx.db.execute("UPDATE assignments SET type=?,from_surah=?,from_ayah=?,to_surah=?,to_ayah=?,pages=?,date=?,notes=? WHERE id=?",
                   (atype, rng[0], rng[1], rng[2], rng[3], pages, date, notes, a["id"]))
    log(ctx, "تعديل واجب")
    return {"ok": True}


@route("POST", "/api/assignments/<id>/status", "staff")
def api_assignment_status(ctx):
    a = _get_assignment(ctx, ctx.p["id"])
    st = ctx.body.get("status")
    if st not in ("pending", "missed"):
        raise ApiError(400, "حالة غير صالحة")
    if a["status"] in ("done", "partial"):
        raise ApiError(409, "الواجب مسجّل عليه إنجاز؛ احذف الإنجاز أولًا لتغيير حالته")
    ctx.db.execute("UPDATE assignments SET status=? WHERE id=?", (st, a["id"]))
    return {"ok": True}


@route("DELETE", "/api/assignments/<id>", "staff")
def api_assignment_del(ctx):
    need(ctx, "records_delete")
    a = _get_assignment(ctx, ctx.p["id"])
    ctx.db.execute("DELETE FROM assignments WHERE id=?", (a["id"],))
    log(ctx, "حذف واجب")
    return {"ok": True}


# ---------------------------------------------------------------- الحضور والحلقة اليومية
ATT = ("present", "late", "absent", "excused")


@route("PUT", "/api/attendance", "staff")
def api_attendance_put(ctx):
    s = get_student(ctx, _int(ctx.body, "student_id"))
    date = _date(ctx.body, "date")
    st = ctx.body.get("status")
    if st not in ATT + (None, ""):
        raise ApiError(400, "حالة حضور غير صالحة")
    settings = logic.get_settings(ctx.db)
    if st:
        ctx.db.execute("INSERT INTO attendance(student_id,date,status,teacher_id) VALUES(?,?,?,?) "
                       "ON CONFLICT(student_id,date) DO UPDATE SET status=excluded.status, teacher_id=excluded.teacher_id",
                       (s["id"], date, st, ctx.teacher_ref))
    else:
        ctx.db.execute("DELETE FROM attendance WHERE student_id=? AND date=?", (s["id"], date))
    logic.set_attendance_points(ctx.db, settings, s["id"], date, st or None, ctx.teacher_ref)
    return {"ok": True}


@route("POST", "/api/attendance/bulk", "staff")
def api_attendance_bulk(ctx):
    c = get_class(ctx, _int(ctx.body, "class_id"))
    date = _date(ctx.body, "date")
    st = ctx.body.get("status")
    if st not in ATT:
        raise ApiError(400, "حالة حضور غير صالحة")
    settings = logic.get_settings(ctx.db)
    only_empty = bool(ctx.body.get("only_empty", True))
    n = 0
    for r in ctx.db.execute("SELECT id FROM students WHERE class_id=? AND active=1", (c["id"],)).fetchall():
        has = ctx.db.execute("SELECT 1 FROM attendance WHERE student_id=? AND date=?", (r["id"], date)).fetchone()
        if has and only_empty:
            continue
        ctx.db.execute("INSERT INTO attendance(student_id,date,status,teacher_id) VALUES(?,?,?,?) "
                       "ON CONFLICT(student_id,date) DO UPDATE SET status=excluded.status, teacher_id=excluded.teacher_id",
                       (r["id"], date, st, ctx.teacher_ref))
        logic.set_attendance_points(ctx.db, settings, r["id"], date, st, ctx.teacher_ref)
        n += 1
    log(ctx, "تسجيل حضور جماعي", "%s - %s - %d" % (c["name"], date, n))
    return {"updated": n}


@route("GET", "/api/halaqa", "staff")
def api_halaqa(ctx):
    if not ctx.q.get("class_id", "").isdigit():
        raise ApiError(400, "اختر الفصل")
    c = get_class(ctx, int(ctx.q["class_id"]))
    date = _qdate(ctx.q, "date", d2s(logic.today()))
    studs = rows(ctx.db.execute("SELECT id,name FROM students WHERE class_id=? AND active=1 ORDER BY name", (c["id"],)))
    att = {r["student_id"]: r["status"] for r in ctx.db.execute(
        "SELECT student_id,status FROM attendance WHERE date=? AND student_id IN (SELECT id FROM students WHERE class_id=?)", (date, c["id"]))}
    asg, rec = {}, {}
    floor = d2s(parse_date(date) - dt.timedelta(days=14))
    for a in ctx.db.execute("SELECT * FROM assignments WHERE student_id IN (SELECT id FROM students WHERE class_id=?) "
                            "AND ((date=?) OR (status='pending' AND date<? AND date>=?)) ORDER BY date, id", (c["id"], date, date, floor)):
        a = dict(a)
        a["overdue"] = a["date"] < date
        asg.setdefault(a["student_id"], []).append(a)
    for r in ctx.db.execute("SELECT * FROM records WHERE date=? AND student_id IN (SELECT id FROM students WHERE class_id=?) ORDER BY id", (date, c["id"])):
        rec.setdefault(r["student_id"], []).append(dict(r))
    pts = {r["student_id"]: r["p"] for r in ctx.db.execute(
        "SELECT student_id, SUM(amount) p FROM points WHERE date=? AND student_id IN (SELECT id FROM students WHERE class_id=?) GROUP BY student_id", (date, c["id"]))}
    summary = {"present": 0, "late": 0, "absent": 0, "excused": 0, "unmarked": 0, "records": 0, "students": len(studs)}
    for s in studs:
        s["attendance"] = att.get(s["id"])
        s["assignments"] = asg.get(s["id"], [])
        s["records"] = rec.get(s["id"], [])
        s["points_today"] = pts.get(s["id"], 0)
        summary[s["attendance"] or "unmarked"] += 1
        summary["records"] += len(s["records"])
    return {"class": c, "date": date, "students": studs, "summary": summary}


# ---------------------------------------------------------------- النقاط اليدوية
@route("POST", "/api/points", "staff")
def api_points_add(ctx):
    need(ctx, "points_manual")
    s = get_student(ctx, _int(ctx.body, "student_id"))
    amt = _int(ctx.body, "amount", -1000, 1000)
    if amt == 0:
        raise ApiError(400, "أدخل عدد نقاط غير صفري")
    reason = _str(ctx.body, "reason", 2, 120, True)
    date = _date(ctx.body, "date", required=False, default=d2s(logic.today()))
    ctx.db.execute("INSERT INTO points(student_id,date,amount,reason,kind,ref_id,teacher_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (s["id"], date, amt, reason, "manual", None, ctx.teacher_ref, now_iso()))
    log(ctx, "نقاط يدوية", "%s: %+d (%s)" % (s["name"], amt, reason))
    return {"ok": True, "total": logic.total_points(ctx.db, s["id"])}


@route("DELETE", "/api/points/<id>", "staff")
def api_points_del(ctx):
    need(ctx, "points_manual")
    p = one(ctx.db.execute("SELECT * FROM points WHERE id=?", (int(ctx.p["id"]),)))
    if not p:
        raise ApiError(404, "القيد غير موجود")
    get_student(ctx, p["student_id"])
    if p["kind"] != "manual":
        raise ApiError(409, "يمكن حذف النقاط اليدوية فقط؛ النقاط الأخرى تُعدَّل من الإنجاز أو الحضور نفسه")
    ctx.db.execute("DELETE FROM points WHERE id=?", (p["id"],))
    return {"ok": True}


# ---------------------------------------------------------------- الترتيب
@route("GET", "/api/leaderboard", "any")
def api_leaderboard(ctx):
    period = ctx.q.get("period", "all")
    if period not in ("today", "week", "month", "all"):
        raise ApiError(400, "فترة غير صالحة")
    scope = ctx.q.get("scope", "class")
    cid = None
    me = None
    if ctx.kind == "student":
        s = get_student(ctx, ctx.uid)
        cid = s["class_id"] if scope == "class" else None
    elif scope == "class":
        if not ctx.q.get("class_id", "").isdigit():
            raise ApiError(400, "اختر الفصل")
        cid = get_class(ctx, int(ctx.q["class_id"]))["id"]
    items = logic.leaderboard(ctx.db, cid, period)
    if period == "all":
        prev = logic.leaderboard(ctx.db, cid, "all", until=d2s(logic.today() - dt.timedelta(days=7)))
        pr = {x["student_id"]: x["rank"] for x in prev}
        any_prev = any(x["points"] > 0 for x in prev)
        for it in items:
            it["move"] = (pr[it["student_id"]] - it["rank"]) if any_prev and it["student_id"] in pr else None
    start, end = logic.period_range(period, logic.today())
    total = len(items)
    if ctx.kind == "student":
        me = next((x for x in items if x["student_id"] == ctx.uid), None)
        items = items[:10]
        for it in items:
            it.pop("class_id", None)
    limit = int(ctx.q.get("limit", 0) or 0)
    if limit:
        items = items[:limit]
    return {"items": items, "me": me, "period": period, "from": start, "to": end, "total": total}


# ---------------------------------------------------------------- الشهادات
@route("GET", "/api/certificates", "any")
def api_certs(ctx):
    sql = ("SELECT ce.*, s.name student_name, c.name class_name FROM certificates ce "
           "JOIN students s ON s.id=ce.student_id JOIN classes c ON c.id=s.class_id WHERE 1=1")
    args = []
    if ctx.kind == "student":
        sql += " AND ce.student_id=?"
        args.append(ctx.uid)
    else:
        ids = _scope_classes(ctx)
        if not ids:
            return {"certificates": []}
        sql += " AND s.class_id IN (%s)" % ",".join("?" * len(ids))
        args += ids
        if ctx.q.get("student_id", "").isdigit():
            get_student(ctx, ctx.q["student_id"])
            sql += " AND ce.student_id=?"
            args.append(int(ctx.q["student_id"]))
        if ctx.q.get("class_id", "").isdigit():
            if int(ctx.q["class_id"]) not in ids:
                raise ApiError(403, "هذا الفصل ليس ضمن صلاحياتك")
            sql += " AND s.class_id=?"
            args.append(int(ctx.q["class_id"]))
    sql += " ORDER BY ce.id DESC LIMIT 300"
    return {"certificates": rows(ctx.db.execute(sql, args))}


CERT_KINDS = ("excellence", "monthly_star", "weekly_star", "juz", "commitment", "attendance", "custom")


@route("POST", "/api/certificates", "staff")
def api_cert_add(ctx):
    need(ctx, "certificates")
    s = get_student(ctx, _int(ctx.body, "student_id"))
    kind = ctx.body.get("kind", "excellence")
    if kind not in CERT_KINDS:
        raise ApiError(400, "نوع الشهادة غير صالح")
    title = _str(ctx.body, "title", 2, 80, True)
    reason = _str(ctx.body, "reason", 0, 300)
    date = _date(ctx.body, "date", required=False, default=d2s(logic.today()))
    cur = ctx.db.execute("INSERT INTO certificates(student_id,title,reason,kind,date,issued_by,created_at) VALUES(?,?,?,?,?,?,?)",
                         (s["id"], title, reason, kind, date, ctx.name, now_iso()))
    log(ctx, "إصدار شهادة", "%s - %s" % (s["name"], title))
    return {"id": cur.lastrowid}


@route("DELETE", "/api/certificates/<id>", "staff")
def api_cert_del(ctx):
    need(ctx, "certificates")
    c = one(ctx.db.execute("SELECT * FROM certificates WHERE id=?", (int(ctx.p["id"]),)))
    if not c:
        raise ApiError(404, "الشهادة غير موجودة")
    get_student(ctx, c["student_id"])
    ctx.db.execute("DELETE FROM certificates WHERE id=?", (c["id"],))
    return {"ok": True}


# ---------------------------------------------------------------- لوحة الرئيسية والتقارير
@route("GET", "/api/dashboard", "staff")
def api_dashboard(ctx):
    ids = _scope_classes(ctx)
    t = logic.today()
    ts = d2s(t)
    out = {"today": ts, "classes": [], "totals": {}, "stars": [], "needs_follow": [], "unmarked_classes": 0}
    if not ids:
        out["totals"] = {"students": 0, "records_today": 0, "present_today": 0, "week_points": 0}
        return out
    ph = ",".join("?" * len(ids))
    ws, we = logic.period_range("week", t)
    since = d2s(t - dt.timedelta(days=7))
    tot = {}
    tot["students"] = ctx.db.execute("SELECT COUNT(*) FROM students WHERE active=1 AND class_id IN (%s)" % ph, ids).fetchone()[0]
    tot["records_today"] = ctx.db.execute("SELECT COUNT(*) FROM records WHERE date=? AND student_id IN (SELECT id FROM students WHERE class_id IN (%s))" % ph, [ts] + ids).fetchone()[0]
    tot["present_today"] = ctx.db.execute("SELECT COUNT(*) FROM attendance WHERE date=? AND status IN ('present','late') AND student_id IN (SELECT id FROM students WHERE class_id IN (%s))" % ph, [ts] + ids).fetchone()[0]
    tot["pages_week"] = ctx.db.execute("SELECT COALESCE(SUM(pages),0) FROM records WHERE date BETWEEN ? AND ? AND student_id IN (SELECT id FROM students WHERE class_id IN (%s))" % ph, [ws, we] + ids).fetchone()[0]
    tot["week_points"] = ctx.db.execute("SELECT COALESCE(SUM(amount),0) FROM points WHERE date BETWEEN ? AND ? AND student_id IN (SELECT id FROM students WHERE class_id IN (%s))" % ph, [ws, we] + ids).fetchone()[0]
    out["totals"] = tot
    for cid in ids:
        c = one(ctx.db.execute("SELECT id,name FROM classes WHERE id=?", (cid,)))
        c["students"] = ctx.db.execute("SELECT COUNT(*) FROM students WHERE class_id=? AND active=1", (cid,)).fetchone()[0]
        c["present_today"] = ctx.db.execute("SELECT COUNT(*) FROM attendance a JOIN students s ON s.id=a.student_id WHERE s.class_id=? AND a.date=? AND a.status IN ('present','late')", (cid, ts)).fetchone()[0]
        c["marked_today"] = ctx.db.execute("SELECT COUNT(*) FROM attendance a JOIN students s ON s.id=a.student_id WHERE s.class_id=? AND a.date=?", (cid, ts)).fetchone()[0]
        c["records_today"] = ctx.db.execute("SELECT COUNT(*) FROM records r JOIN students s ON s.id=r.student_id WHERE s.class_id=? AND r.date=?", (cid, ts)).fetchone()[0]
        lb = logic.leaderboard(ctx.db, cid, "week")
        c["top"] = lb[0] if lb and lb[0]["points"] > 0 else None
        out["classes"].append(c)
    lb = []
    for cid in ids:
        lb += logic.leaderboard(ctx.db, cid, "week")
    lb = [x for x in lb if x["points"] > 0]
    lb.sort(key=lambda x: (-x["points"], x["name"]))
    out["stars"] = lb[:5]
    nf = rows(ctx.db.execute(
        "SELECT s.id,s.name,c.name class_name,(SELECT MAX(date) FROM records WHERE student_id=s.id) last_record "
        "FROM students s JOIN classes c ON c.id=s.class_id WHERE s.active=1 AND s.class_id IN (%s) "
        "AND NOT EXISTS (SELECT 1 FROM records r WHERE r.student_id=s.id AND r.date>=?) AND s.created_at < ? "
        "ORDER BY last_record IS NOT NULL, last_record LIMIT 12" % ph, ids + [since, now_iso()[:10] + "T00:00:00Z"]))
    out["needs_follow"] = nf
    return out


def _report_range(ctx):
    t = logic.today()
    start = _qdate(ctx.q, "from", d2s(t.replace(day=1)))
    end = _qdate(ctx.q, "to", d2s(t))
    if start > end:
        raise ApiError(400, "تاريخ البداية بعد النهاية")
    return start, end


@route("GET", "/api/reports/class", "staff")
def api_report_class(ctx):
    need(ctx, "reports")
    start, end = _report_range(ctx)
    ids = _scope_classes(ctx)
    if ctx.q.get("class_id", "").isdigit():
        cid = int(ctx.q["class_id"])
        if cid not in ids:
            raise ApiError(403, "هذا الفصل ليس ضمن صلاحياتك")
        ids = [cid]
    out = []
    for r in ctx.db.execute("SELECT s.id,s.name,c.name class_name FROM students s JOIN classes c ON c.id=s.class_id "
                            "WHERE s.active=1 AND s.class_id IN (%s) ORDER BY c.sort_order, s.name" % (",".join("?" * len(ids)) or "NULL"), ids):
        sid = r["id"]
        row = {"id": sid, "name": r["name"], "class_name": r["class_name"]}
        for t in TYPES:
            row[t] = ctx.db.execute("SELECT COALESCE(SUM(pages),0) FROM records WHERE student_id=? AND type=? AND date BETWEEN ? AND ?", (sid, t, start, end)).fetchone()[0]
        a = ctx.db.execute("SELECT AVG(rating) a, COUNT(*) c FROM records WHERE student_id=? AND date BETWEEN ? AND ?", (sid, start, end)).fetchone()
        row["records"], row["avg_rating"] = a["c"], round(a["a"], 2) if a["a"] else None
        for s in ATT:
            row[s] = ctx.db.execute("SELECT COUNT(*) FROM attendance WHERE student_id=? AND status=? AND date BETWEEN ? AND ?", (sid, s, start, end)).fetchone()[0]
        hw = {x["status"]: x["c"] for x in ctx.db.execute("SELECT status, COUNT(*) c FROM assignments WHERE student_id=? AND date BETWEEN ? AND ? GROUP BY status", (sid, start, end))}
        row["hw_total"] = sum(hw.values())
        row["hw_done"] = hw.get("done", 0)
        row["hw_partial"] = hw.get("partial", 0)
        row["hw_missed"] = hw.get("missed", 0)
        row["hw_pending"] = hw.get("pending", 0)
        row["points"] = logic.total_points(ctx.db, sid, start, end)
        row["total_points"] = logic.total_points(ctx.db, sid)
        out.append(row)
    return {"from": start, "to": end, "rows": out}


@route("GET", "/api/reports/teachers", "admin")
def api_report_teachers(ctx):
    start, end = _report_range(ctx)
    out = []
    for u in ctx.db.execute("SELECT * FROM users ORDER BY role, name"):
        d = {"id": u["id"], "name": u["name"], "role": u["role"], "active": bool(u["active"]), "last_login": u["last_login"]}
        d["classes"] = [r["name"] for r in ctx.db.execute("SELECT c.name FROM classes c JOIN teacher_classes tc ON tc.class_id=c.id WHERE tc.user_id=?", (u["id"],))]
        d["students"] = ctx.db.execute("SELECT COUNT(*) FROM students WHERE active=1 AND class_id IN (SELECT class_id FROM teacher_classes WHERE user_id=?)", (u["id"],)).fetchone()[0]
        r = ctx.db.execute("SELECT COUNT(*) c, COALESCE(SUM(pages),0) p, MAX(created_at) last FROM records WHERE teacher_id=? AND date BETWEEN ? AND ?", (u["id"], start, end)).fetchone()
        d["records"], d["pages"], d["last_activity"] = r["c"], r["p"], r["last"]
        d["assignments"] = ctx.db.execute("SELECT COUNT(*) FROM assignments WHERE teacher_id=? AND date BETWEEN ? AND ?", (u["id"], start, end)).fetchone()[0]
        d["attendance_marks"] = ctx.db.execute("SELECT COUNT(*) FROM attendance WHERE teacher_id=? AND date BETWEEN ? AND ?", (u["id"], start, end)).fetchone()[0]
        d["manual_points"] = ctx.db.execute("SELECT COALESCE(SUM(amount),0) FROM points WHERE teacher_id=? AND kind='manual' AND date BETWEEN ? AND ?", (u["id"], start, end)).fetchone()[0]
        out.append(d)
    return {"from": start, "to": end, "rows": out}


@route("GET", "/api/admin/activity", "admin")
def api_activity(ctx):
    return {"activity": rows(ctx.db.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 200"))}


@route("GET", "/api/admin/backup", "admin")
def api_backup(ctx):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        dst = sqlite3.connect(path)
        ctx.db.commit()
        ctx.db.backup(dst)
        dst.close()
        with open(path, "rb") as f:
            data = f.read()
    finally:
        os.remove(path)
    name = "taahado-backup-%s.db" % d2s(logic.today())
    log(ctx, "تنزيل نسخة احتياطية")
    return Raw(data, "application/octet-stream", {"Content-Disposition": 'attachment; filename="%s"' % name})


@route("GET", "/api/quran", "public")
def api_quran(ctx):
    return {"surahs": [{"n": i + 1, "name": n, "ayahs": a} for i, (n, a) in enumerate(quran.SURAHS)]}
