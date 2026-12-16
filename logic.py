# -*- coding: utf-8 -*-
"""منطق التطبيق: الإعدادات، الأكواد، النقاط، الإحصاءات، الترتيب، الشارات."""
import hmac
import hashlib
import json
import secrets
import datetime as dt

import quran
from store import now_iso, rows, one

# ---------------------------------------------------------------- الإعدادات
DEFAULT_SETTINGS = {
    "app_name": "تعاهدوا",
    "school_name": "مدرسة أبي محجن الثقفي",
    "supervisor_name": "المشرف العام",
    "tz_offset": 3,                      # توقيت الرياض
    "weekend_days": [4, 5],              # الجمعة والسبت (Mon=0 ... Sun=6)
    "points_rates": {"hifz": 10, "muraja": 5, "tilawa": 3},   # نقاط لكل وجه
    "rating_factors": {"5": 1.0, "4": 0.85, "3": 0.7, "2": 0.5, "1": 0.3},
    "points_attendance": {"present": 2, "late": 1, "absent": 0, "excused": 0},
    "points_homework_bonus": 3,
    "levels": [
        {"name": "مبتدئ", "at": 0}, {"name": "مثابر", "at": 100}, {"name": "مجتهد", "at": 300},
        {"name": "متقن", "at": 700}, {"name": "متميز", "at": 1500}, {"name": "نجم الحلقة", "at": 3000},
    ],
}
PUBLIC_KEYS = ["app_name", "school_name", "supervisor_name", "weekend_days",
               "points_rates", "rating_factors", "points_attendance", "points_homework_bonus", "levels"]

_tz = {"offset": 3}


def get_settings(db):
    s = dict(DEFAULT_SETTINGS)
    for r in db.execute("SELECT key,value FROM settings WHERE key != 'secret'"):
        try:
            s[r["key"]] = json.loads(r["value"])
        except Exception:
            pass
    _tz["offset"] = s["tz_offset"]
    return s


def set_setting(db, key, value):
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value, ensure_ascii=False)))


def secret(db):
    r = db.execute("SELECT value FROM settings WHERE key='secret'").fetchone()
    if r:
        return r["value"].encode()
    v = secrets.token_hex(32)
    db.execute("INSERT INTO settings(key,value) VALUES('secret',?)", (v,))
    db.commit()
    return v.encode()


def today():
    return (dt.datetime.utcnow() + dt.timedelta(hours=_tz["offset"])).date()


def parse_date(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def d2s(d):
    return d.strftime("%Y-%m-%d")


def week_start(d):
    """بداية الأسبوع: الأحد."""
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


def period_range(period, ref):
    if period == "week":
        s = week_start(ref)
        return d2s(s), d2s(s + dt.timedelta(days=6))
    if period == "month":
        s = ref.replace(day=1)
        nxt = (s + dt.timedelta(days=32)).replace(day=1)
        return d2s(s), d2s(nxt - dt.timedelta(days=1))
    if period == "today":
        return d2s(ref), d2s(ref)
    return "0000-01-01", "9999-12-31"


# ---------------------------------------------------------------- الأكواد
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def norm_code(code):
    c = str(code or "").translate(_AR_DIGITS).upper()
    return "".join(ch for ch in c if ch.isalnum())


def gen_code(n=8):
    c = "".join(secrets.choice(ALPHABET) for _ in range(n))
    return c


def fmt_code(c):
    c = norm_code(c)
    return c[:4] + "-" + c[4:] if len(c) == 8 else c


def code_hash(db, code):
    return hmac.new(secret(db), norm_code(code).encode(), hashlib.sha256).hexdigest()


def code_taken(db, h, exclude_user=None, exclude_student=None):
    r = db.execute("SELECT id FROM users WHERE code_hash=?", (h,)).fetchone()
    if r and r["id"] != exclude_user:
        return True
    r = db.execute("SELECT id FROM students WHERE code_hash=?", (h,)).fetchone()
    if r and r["id"] != exclude_student:
        return True
    return False


def new_unique_code(db):
    for _ in range(50):
        c = gen_code()
        if not code_taken(db, code_hash(db, c)):
            return c
    raise RuntimeError("تعذر توليد كود فريد")


# ---------------------------------------------------------------- النقاط
def calc_record_points(settings, rtype, pages, rating):
    rate = settings["points_rates"].get(rtype, 0)
    factor = settings["rating_factors"].get(str(rating), 0.5)
    pts = int(round(float(pages) * rate * factor))
    if pts < 1 and pages > 0:
        pts = 1
    return pts


def apply_record_points(db, settings, rec):
    """يعيد بناء قيود النقاط لإنجاز معيّن (تسجيل/تعديل)."""
    db.execute("DELETE FROM points WHERE kind IN ('record','bonus') AND ref_id=?", (rec["id"],))
    pts = calc_record_points(settings, rec["type"], rec["pages"], rec["rating"])
    total = pts
    label = {"hifz": "حفظ", "muraja": "مراجعة", "tilawa": "تلاوة"}[rec["type"]]
    db.execute("INSERT INTO points(student_id,date,amount,reason,kind,ref_id,teacher_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
               (rec["student_id"], rec["date"], pts, "إنجاز %s" % label, "record", rec["id"], rec.get("teacher_id"), now_iso()))
    bonus = 0
    if rec.get("assignment_id") and rec.get("completion") == "done":
        bonus = int(settings["points_homework_bonus"])
        if bonus:
            db.execute("INSERT INTO points(student_id,date,amount,reason,kind,ref_id,teacher_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
                       (rec["student_id"], rec["date"], bonus, "إتمام الواجب كاملًا", "bonus", rec["id"], rec.get("teacher_id"), now_iso()))
            total += bonus
    db.execute("UPDATE records SET points=? WHERE id=?", (total, rec["id"]))
    return total


def set_attendance_points(db, settings, student_id, date, status, teacher_id):
    db.execute("DELETE FROM points WHERE kind='attendance' AND student_id=? AND date=?", (student_id, date))
    if status:
        amt = int(settings["points_attendance"].get(status, 0))
        if amt:
            label = {"present": "حضور", "late": "حضور متأخر"}.get(status, "")
            db.execute("INSERT INTO points(student_id,date,amount,reason,kind,ref_id,teacher_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
                       (student_id, date, amt, label, "attendance", None, teacher_id, now_iso()))


def total_points(db, sid, start="0000-01-01", end="9999-12-31"):
    return db.execute("SELECT COALESCE(SUM(amount),0) FROM points WHERE student_id=? AND date BETWEEN ? AND ?",
                      (sid, start, end)).fetchone()[0]


# ---------------------------------------------------------------- المستوى
def level_info(settings, pts):
    levels = sorted(settings["levels"], key=lambda x: x["at"])
    idx = 0
    for i, lv in enumerate(levels):
        if pts >= lv["at"]:
            idx = i
    cur = levels[idx]
    nxt = levels[idx + 1] if idx + 1 < len(levels) else None
    if nxt:
        span = max(1, nxt["at"] - cur["at"])
        progress = max(0, min(100, int((pts - cur["at"]) * 100 / span)))
    else:
        progress = 100
    return {"index": idx, "name": cur["name"], "next_name": nxt["name"] if nxt else None,
            "next_at": nxt["at"] if nxt else None, "progress": progress}


# ---------------------------------------------------------------- الترتيب
def _rank_rows(items):
    items.sort(key=lambda x: (-x["points"], x["name"]))
    last_pts, last_rank = None, 0
    for i, it in enumerate(items, 1):
        if it["points"] != last_pts:
            last_rank, last_pts = i, it["points"]
        it["rank"] = last_rank
    return items


def leaderboard(db, class_id=None, period="all", ref=None, until=None):
    ref = ref or today()
    start, end = period_range(period, ref)
    if until:
        end = min(end, until)
    sql = ("SELECT s.id student_id, s.name, s.class_id, c.name class_name, COALESCE(SUM(p.amount),0) points "
           "FROM students s JOIN classes c ON c.id=s.class_id "
           "LEFT JOIN points p ON p.student_id=s.id AND p.date BETWEEN ? AND ? "
           "WHERE s.active=1")
    args = [start, end]
    if class_id:
        sql += " AND s.class_id=?"
        args.append(class_id)
    sql += " GROUP BY s.id"
    items = rows(db.execute(sql, args))
    return _rank_rows(items)


def rank_of(items, sid):
    for it in items:
        if it["student_id"] == sid:
            return it["rank"]
    return None


# ---------------------------------------------------------------- الإحصاءات
def streaks(db, sid, settings, ref=None):
    """سلسلة الأيام الدراسية المتتالية التي سُجِّل فيها إنجاز (تتجاوز أيام العطلة الأسبوعية)."""
    ref = ref or today()
    weekend = set(settings["weekend_days"])
    dates = {r["date"] for r in db.execute("SELECT DISTINCT date FROM records WHERE student_id=?", (sid,))}
    if not dates:
        return 0, 0
    # الحالية
    cur = 0
    d = ref
    if d2s(d) not in dates:
        d -= dt.timedelta(days=1)
    for _ in range(4000):
        if d.weekday() in weekend:
            d -= dt.timedelta(days=1)
            continue
        if d2s(d) in dates:
            cur += 1
            d -= dt.timedelta(days=1)
        else:
            break
    # الأفضل
    best, run, prev = 0, 0, None
    for s in sorted(dates):
        d = parse_date(s)
        if prev is None:
            run = 1
        else:
            nxt = prev + dt.timedelta(days=1)
            while nxt.weekday() in weekend and nxt < d:
                nxt += dt.timedelta(days=1)
            run = run + 1 if nxt == d else 1
        best = max(best, run)
        prev = d
    return cur, best


def student_stats(db, sid, settings):
    st = {}
    st["total_points"] = total_points(db, sid)
    t = today()
    ws, we = period_range("week", t)
    ms, me = period_range("month", t)
    st["week_points"] = total_points(db, sid, ws, we)
    st["month_points"] = total_points(db, sid, ms, me)
    for r in db.execute("SELECT type, COALESCE(SUM(pages),0) p, COUNT(*) c FROM records WHERE student_id=? GROUP BY type", (sid,)):
        st[r["type"] + "_pages"] = r["p"]
        st[r["type"] + "_count"] = r["c"]
    for k in ("hifz", "muraja", "tilawa"):
        st.setdefault(k + "_pages", 0)
        st.setdefault(k + "_count", 0)
    st["records"] = st["hifz_count"] + st["muraja_count"] + st["tilawa_count"]
    since = d2s(t - dt.timedelta(days=30))
    r = db.execute("SELECT AVG(rating) a FROM records WHERE student_id=? AND date>=?", (sid, since)).fetchone()
    st["avg_rating"] = round(r["a"], 2) if r["a"] is not None else None
    st["excellent_count"] = db.execute("SELECT COUNT(*) FROM records WHERE student_id=? AND rating=5", (sid,)).fetchone()[0]
    att = {"present": 0, "late": 0, "absent": 0, "excused": 0}
    for r in db.execute("SELECT status, COUNT(*) c FROM attendance WHERE student_id=? GROUP BY status", (sid,)):
        att[r["status"]] = r["c"]
    tot = sum(att.values())
    att["total"] = tot
    att["rate"] = round((att["present"] + att["late"]) * 100 / tot) if tot else None
    st["attendance"] = att
    hw = {"pending": 0, "done": 0, "partial": 0, "missed": 0}
    for r in db.execute("SELECT status, COUNT(*) c FROM assignments WHERE student_id=? GROUP BY status", (sid,)):
        hw[r["status"]] = r["c"]
    hw["total"] = sum(hw.values())
    closed = hw["done"] + hw["partial"] + hw["missed"]
    hw["rate"] = round((hw["done"] + hw["partial"] * 0.5) * 100 / closed) if closed else None
    st["homework"] = hw
    st["streak"], st["best_streak"] = streaks(db, sid, settings)
    st["stars"] = db.execute("SELECT COUNT(*) FROM certificates WHERE student_id=? AND kind IN ('monthly_star','weekly_star')", (sid,)).fetchone()[0]
    st["certificates"] = db.execute("SELECT COUNT(*) FROM certificates WHERE student_id=?", (sid,)).fetchone()[0]
    hp = st["hifz_pages"]
    st["hifz_progress"] = {"pages": hp, "juz": round(hp / quran.PAGES_PER_JUZ, 1),
                           "percent": min(100, round(hp * 100 / quran.TOTAL_PAGES, 1))}
    return st


# (id, الاسم, الأيقونة, الوصف, شرط, الفئة)
def _badge_defs():
    return [
        ("first", "البداية المباركة", "🌱", "تسجيل أول إنجاز", lambda s: s["records"] >= 1, "bronze"),
        ("hifz10", "حافظ ناشئ", "📗", "حفظ 10 أوجه", lambda s: s["hifz_pages"] >= 10, "bronze"),
        ("hifz20", "صاحب الجزء", "📘", "حفظ ما يعادل جزءًا (20 وجهًا)", lambda s: s["hifz_pages"] >= 20, "silver"),
        ("hifz100", "حافظ متقن", "📙", "حفظ 100 وجه", lambda s: s["hifz_pages"] >= 100, "gold"),
        ("muraja30", "مراجع مثابر", "🔁", "مراجعة 30 وجهًا", lambda s: s["muraja_pages"] >= 30, "bronze"),
        ("muraja150", "سيد المراجعة", "♻️", "مراجعة 150 وجهًا", lambda s: s["muraja_pages"] >= 150, "gold"),
        ("tilawa50", "تالٍ مجيد", "📖", "تلاوة 50 وجهًا", lambda s: s["tilawa_pages"] >= 50, "silver"),
        ("pts100", "نجمة برونزية", "🥉", "جمع 100 نقطة", lambda s: s["total_points"] >= 100, "bronze"),
        ("pts500", "نجمة فضية", "🥈", "جمع 500 نقطة", lambda s: s["total_points"] >= 500, "silver"),
        ("pts1000", "نجمة ذهبية", "🥇", "جمع 1000 نقطة", lambda s: s["total_points"] >= 1000, "gold"),
        ("streak5", "ملتزم", "🔥", "5 أيام دراسية متتالية من الإنجاز", lambda s: s["best_streak"] >= 5, "silver"),
        ("streak15", "ثابت لا ينقطع", "⚡", "15 يومًا دراسيًا متتاليًا", lambda s: s["best_streak"] >= 15, "gold"),
        ("attend", "حاضر دائمًا", "🕌", "حضور 15 يومًا فأكثر بنسبة 90%", lambda s: s["attendance"]["total"] >= 15 and (s["attendance"]["rate"] or 0) >= 90, "silver"),
        ("excellent10", "متقن", "💎", "10 إنجازات بتقدير ممتاز", lambda s: s["excellent_count"] >= 10, "silver"),
        ("hw10", "وفيّ بالواجب", "✅", "إتمام 10 واجبات", lambda s: s["homework"]["done"] >= 10, "silver"),
        ("star", "نجم الحلقة", "⭐", "نيل شهادة نجم الأسبوع أو الشهر", lambda s: s["stars"] >= 1, "gold"),
    ]


def badges(stats):
    out = []
    for bid, name, icon, desc, fn, tier in _badge_defs():
        try:
            earned = bool(fn(stats))
        except Exception:
            earned = False
        out.append({"id": bid, "name": name, "icon": icon, "desc": desc, "tier": tier, "earned": earned})
    return out


def weekly_series(db, sid, n=8, ref=None):
    ref = ref or today()
    start = week_start(ref) - dt.timedelta(weeks=n - 1)
    data = []
    for i in range(n):
        ws = start + dt.timedelta(weeks=i)
        we = ws + dt.timedelta(days=6)
        row = {"week_start": d2s(ws), "hifz": 0, "muraja": 0, "tilawa": 0, "points": 0}
        for r in db.execute("SELECT type, SUM(pages) p FROM records WHERE student_id=? AND date BETWEEN ? AND ? GROUP BY type",
                            (sid, d2s(ws), d2s(we))):
            row[r["type"]] = r["p"]
        row["points"] = total_points(db, sid, d2s(ws), d2s(we))
        data.append(row)
    return data


def rank_history(db, sid, class_id, n=8, ref=None):
    ref = ref or today()
    start = week_start(ref) - dt.timedelta(weeks=n - 1)
    out = []
    for i in range(n):
        ws = start + dt.timedelta(weeks=i)
        we = min(ws + dt.timedelta(days=6), ref)
        until = d2s(we)
        cls = leaderboard(db, class_id, "all", ref, until)
        sch = leaderboard(db, None, "all", ref, until)
        pts = total_points(db, sid, "0000-01-01", until)
        out.append({"week_end": until, "points": pts,
                    "class_rank": rank_of(cls, sid), "school_rank": rank_of(sch, sid)})
    return out
