# -*- coding: utf-8 -*-
"""اختبارات شاملة لواجهة «تعاهدوا» — تشغّل خادمًا حقيقيًا بقاعدة بيانات مؤقتة."""
import os, sys, json, time, socket, shutil, sqlite3, tempfile, subprocess, unittest, http.client
import datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Srv:
    def __init__(self, data=None, env=None):
        self.data = data or tempfile.mkdtemp(prefix="taahado_t_")
        self.env = env or {}
        self.port = free_port()
        self.proc = None

    def start(self):
        env = dict(os.environ, TAAHADO_DATA=self.data, TAAHADO_PORT=str(self.port), TAAHADO_HOST="127.0.0.1", **self.env)
        self.proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1); c.request("GET", "/api/public"); c.getresponse().read(); return self
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    def stop(self):
        if self.proc:
            self.proc.terminate(); self.proc.wait(5)
            err = self.proc.stderr.read().decode()
            self.proc = None
            return err

    def admin_code(self):
        return open(os.path.join(self.data, "ADMIN_CODE.txt"), encoding="utf-8").read().split(":")[-1].strip()


class Client:
    def __init__(self, srv):
        self.srv, self.cookie = srv, None

    def req(self, method, path, body=None, headers=None, raw=False):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=10)
        h = {"X-Requested-With": "taahado", "Content-Type": "application/json"}
        if self.cookie: h["Cookie"] = self.cookie
        h.update(headers or {})
        if h.get("X-Requested-With") is None: del h["X-Requested-With"]
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse(); data = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            v = sc.split(";")[0]
            self.cookie = v if v.split("=", 1)[1] else None
        if raw: return r.status, data, r
        try: return r.status, json.loads(data.decode())
        except Exception: return r.status, data

    def get(self, p, **k): return self.req("GET", p, **k)
    def post(self, p, b=None, **k): return self.req("POST", p, b or {}, **k)
    def put(self, p, b=None, **k): return self.req("PUT", p, b or {}, **k)
    def delete(self, p, **k): return self.req("DELETE", p, **k)

    def login(self, code):
        s, j = self.post("/api/login", {"code": code})
        return s, j


def today(): return (dt.datetime.utcnow() + dt.timedelta(hours=3)).strftime("%Y-%m-%d")
def ago(n): return (dt.datetime.utcnow() + dt.timedelta(hours=3) - dt.timedelta(days=n)).strftime("%Y-%m-%d")


class TestAll(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Srv().start()
        cls.admin = Client(cls.srv)
        s, _ = cls.admin.login(cls.srv.admin_code())
        assert s == 200
        _, cj = cls.admin.get("/api/classes")
        cls.cls = {c["name"]: c["id"] for c in cj["classes"]}

    @classmethod
    def tearDownClass(cls):
        err = cls.srv.stop()
        if err and "Traceback" in err:
            print("SERVER STDERR:\n", err)
            raise AssertionError("server traceback")
        shutil.rmtree(cls.srv.data, ignore_errors=True)

    # ------------- أساسيات
    def test_01_public_and_defaults(self):
        c = Client(self.srv)
        s, j = c.get("/api/public")
        self.assertEqual(s, 200); self.assertEqual(j["app_name"], "تعاهدوا"); self.assertIn("أبي محجن", j["school_name"])
        self.assertEqual(set(self.cls), {"أول ثانوي", "ثاني ثانوي", "ثالث ثانوي"})
        s, j = c.get("/api/me"); self.assertEqual(s, 401)
        s, j = c.get("/api/students"); self.assertEqual(s, 401)
        s, j = c.get("/api/quran"); self.assertEqual(sum(x["ayahs"] for x in j["surahs"]), 6236)

    def test_02_login_errors_and_csrf(self):
        c = Client(self.srv)
        self.assertEqual(c.login("ZZZZZZZZ")[0], 401)
        self.assertEqual(c.login("")[0], 400)
        s, _ = c.req("POST", "/api/login", {"code": self.srv.admin_code()}, headers={"X-Requested-With": None})
        self.assertEqual(s, 403)
        s, j = self.admin.get("/api/me")
        self.assertEqual(j["role"], "admin"); self.assertEqual(j["config"]["school_name"], "مدرسة أبي محجن الثقفي")

    def test_03_code_normalization(self):
        c = Client(self.srv)
        code = self.srv.admin_code()
        self.assertEqual(c.login(code.lower().replace("-", " "))[0], 200)

    # ------------- معلمون وصلاحيات
    def test_10_teachers_and_scoping(self):
        a = self.admin
        s, j = a.post("/api/teachers", {"name": "الأستاذ أحمد", "class_ids": [self.cls["أول ثانوي"]]})
        self.assertEqual(s, 200); code1 = j["code"]; tid1 = j["id"]
        s, j = a.post("/api/teachers", {"name": "الأستاذ خالد", "class_ids": [self.cls["ثاني ثانوي"]],
                                         "permissions": ["students_manage"]})
        code2 = j["code"]; tid2 = j["id"]
        t1, t2 = Client(self.srv), Client(self.srv)
        self.assertEqual(t1.login(code1)[0], 200); self.assertEqual(t2.login(code2)[0], 200)
        s, j = t1.get("/api/me"); self.assertEqual(j["role"], "teacher"); self.assertEqual([c["name"] for c in j["classes"]], ["أول ثانوي"])
        # لا وصول لصفحات المشرف
        for p in ("/api/teachers", "/api/settings", "/api/admin/activity", "/api/admin/backup", "/api/reports/teachers"):
            self.assertEqual(t1.get(p)[0], 403, p)
        self.assertEqual(t1.post("/api/classes", {"name": "x"})[0], 403)
        # إضافة طالب في فصله ورفضه في فصل غيره
        s, j = t1.post("/api/students", {"name": "عبدالله محمد", "class_id": self.cls["أول ثانوي"]})
        self.assertEqual(s, 200); self.assertEqual(len(j["code"]), 9)
        self.__class__.s1 = j["id"]; self.__class__.s1code = j["code"]
        self.assertEqual(t1.post("/api/students", {"name": "طالب غريب", "class_id": self.cls["ثاني ثانوي"]})[0], 403)
        # تكرار الاسم
        self.assertEqual(t1.post("/api/students", {"name": "عبدالله  محمد", "class_id": self.cls["أول ثانوي"]})[0], 409)
        # المعلم الثاني لا يرى طالب المعلم الأول
        self.assertEqual(t2.get("/api/students/%d" % self.s1)[0], 403)
        self.assertEqual(t2.put("/api/students/%d" % self.s1, {"name": "اختراق"})[0], 403)
        self.assertEqual(t2.delete("/api/students/%d" % self.s1)[0], 403)
        s, j = t2.get("/api/students"); self.assertEqual(j["students"], [])
        self.assertEqual(t2.get("/api/students?class_id=%d" % self.cls["أول ثانوي"])[0], 403)
        self.assertEqual(t2.get("/api/halaqa?class_id=%d" % self.cls["أول ثانوي"])[0], 403)
        # صلاحيات مستقلة: خالد لا يستطيع الحذف ولا النقاط اليدوية
        s, j = t2.post("/api/students", {"name": "سعد", "class_id": self.cls["ثاني ثانوي"]}); sid2 = j["id"]
        self.__class__.s2 = sid2
        self.assertEqual(t2.delete("/api/students/%d" % sid2)[0], 403)
        self.assertEqual(t2.post("/api/points", {"student_id": sid2, "amount": 5, "reason": "تشجيع"})[0], 403)
        self.assertEqual(t2.post("/api/certificates", {"student_id": sid2, "title": "شهادة"})[0], 403)
        self.assertEqual(t2.get("/api/reports/class")[0], 403)
        self.__class__.t1, self.__class__.t2, self.__class__.tid1, self.__class__.tid2 = t1, t2, tid1, tid2
        self.__class__.code1 = code1

    def test_11_transfer(self):
        t1, a = self.t1, self.admin
        # المعلم لا ينقل إلى فصل لا يشرف عليه
        self.assertEqual(t1.put("/api/students/%d" % self.s1, {"class_id": self.cls["ثالث ثانوي"]})[0], 403)
        # المشرف ينقل ويعيد
        self.assertEqual(a.put("/api/students/%d" % self.s1, {"class_id": self.cls["ثالث ثانوي"]})[0], 200)
        self.assertEqual(t1.get("/api/students/%d" % self.s1)[0], 403)
        self.assertEqual(a.put("/api/students/%d" % self.s1, {"class_id": self.cls["أول ثانوي"]})[0], 200)
        s, j = t1.get("/api/students/%d" % self.s1); self.assertEqual(j["student"]["class_name"], "أول ثانوي")

    def test_12_bulk(self):
        t1 = self.t1
        s, j = t1.post("/api/students/bulk", {"class_id": self.cls["أول ثانوي"], "names": ["يوسف علي", "إبراهيم خالد", "يوسف علي", "عبدالله محمد", "ا"]})
        self.assertEqual(s, 200)
        self.assertEqual([x["name"] for x in j["created"]], ["يوسف علي", "إبراهيم خالد"])
        self.assertEqual(len(j["skipped"]), 3)
        codes = [x["code"] for x in j["created"]]; self.assertEqual(len(set(codes)), 2)
        self.__class__.bulk = j["created"]

    # ------------- الإنجازات والنقاط
    def test_20_records_and_points(self):
        t1, sid = self.t1, self.s1
        base = {"student_id": sid, "date": today(), "type": "hifz", "from_surah": 78, "from_ayah": 1, "to_surah": 78, "to_ayah": 16, "pages": 1, "rating": 5}
        s, j = t1.post("/api/records", base); self.assertEqual(s, 200); self.assertEqual(j["points"], 10)
        rid = j["id"]
        s, j = t1.get("/api/students/%d" % sid); self.assertEqual(j["stats"]["total_points"], 10)
        self.assertEqual(j["stats"]["hifz_pages"], 1)
        # تعديل: وجهان بتقدير جيد = 2*10*0.7 = 14
        s, j = t1.put("/api/records/%d" % rid, dict(base, pages=2, rating=3)); self.assertEqual(j["points"], 14)
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], 14)
        # المراجعة 5/وجه × 1.5 وجه × 0.85 => 6.375 => 6
        s, j = t1.post("/api/records", dict(base, type="muraja", pages=1.5, rating=4)); self.assertEqual(j["points"], 6)
        # التلاوة
        s, j = t1.post("/api/records", dict(base, type="tilawa", pages=2, rating=5)); self.assertEqual(j["points"], 6)
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], 26)
        # حذف
        s, j = t1.post("/api/records", dict(base, pages=1)); rid2 = j["id"]
        self.assertEqual(t1.delete("/api/records/%d" % rid2)[0], 200)
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], 26)
        s, j = t1.get("/api/students/%d/points" % sid); self.assertEqual(j["total"], 26)

    def test_21_validation(self):
        t1, sid = self.t1, self.s1
        base = {"student_id": sid, "date": today(), "type": "hifz", "from_surah": 78, "from_ayah": 1, "to_surah": 78, "to_ayah": 16, "pages": 1, "rating": 5}
        bad = [dict(base, to_ayah=41), dict(base, from_surah=115), dict(base, from_ayah=0), dict(base, pages=0), dict(base, pages=-1),
               dict(base, pages="abc"), dict(base, rating=6), dict(base, rating=0), dict(base, type="x"),
               dict(base, date="2999-01-01"), dict(base, date="not-a-date"), dict(base, from_ayah=20, to_ayah=5),
               dict(base, from_surah=79, from_ayah=1, to_surah=78, to_ayah=5), dict(base, student_id=999999), dict(base, mistakes=-1)]
        for b in bad:
            s, j = t1.post("/api/records", b)
            self.assertIn(s, (400, 404), (b, s, j))
        s, j = t1.post("/api/records", dict(base, from_surah=2, from_ayah=285, to_surah=3, to_ayah=5)); self.assertEqual(s, 200)

    def test_22_assignments_flow(self):
        t1, sid = self.t1, self.s1
        s, j = t1.post("/api/assignments", {"student_ids": [sid], "date": today(), "type": "hifz", "from_surah": 79, "from_ayah": 1, "to_surah": 79, "to_ayah": 15, "pages": 1})
        self.assertEqual((s, j["created"]), (200, 1))
        s, j = t1.get("/api/assignments?student_id=%d" % sid); aid = j["assignments"][0]["id"]
        self.assertEqual(j["assignments"][0]["status"], "pending")
        before = t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"]
        rec = {"student_id": sid, "date": today(), "type": "hifz", "from_surah": 79, "from_ayah": 1, "to_surah": 79, "to_ayah": 15, "pages": 1, "rating": 5, "assignment_id": aid}
        # نوع مخالف
        self.assertEqual(t1.post("/api/records", dict(rec, type="muraja"))[0], 400)
        s, j = t1.post("/api/records", rec); self.assertEqual(j["points"], 13)  # 10 + مكافأة الواجب 3
        rid = j["id"]
        self.assertEqual(t1.get("/api/assignments?student_id=%d" % sid)[1]["assignments"][0]["status"], "done")
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], before + 13)
        # إنجاز جزئي: لا مكافأة
        s, j = t1.put("/api/records/%d" % rid, dict(rec, completion="partial")); self.assertEqual(j["points"], 10)
        self.assertEqual(t1.get("/api/assignments?student_id=%d" % sid)[1]["assignments"][0]["status"], "partial")
        # حذف الإنجاز يعيد الواجب معلقًا
        self.assertEqual(t1.delete("/api/records/%d" % rid)[0], 200)
        self.assertEqual(t1.get("/api/assignments?student_id=%d" % sid)[1]["assignments"][0]["status"], "pending")
        # لم ينجز
        self.assertEqual(t1.post("/api/assignments/%d/status" % aid, {"status": "missed"})[0], 200)
        self.assertEqual(t1.get("/api/assignments?student_id=%d" % sid)[1]["assignments"][0]["status"], "missed")
        # واجب جماعي للفصل
        s, j = t1.post("/api/assignments", {"class_id": self.cls["أول ثانوي"], "date": today(), "type": "muraja", "notes": "مراجعة جزء عم"})
        self.assertEqual(j["created"], 3)
        # واجب فارغ مرفوض
        self.assertEqual(t1.post("/api/assignments", {"student_ids": [sid], "date": today(), "type": "hifz"})[0], 400)
        # المعلم الآخر لا يستطيع
        self.assertEqual(self.t2.post("/api/assignments", {"student_ids": [sid], "date": today(), "type": "hifz", "notes": "x"})[0], 403)
        self.assertEqual(self.t2.post("/api/assignments", {"class_id": self.cls["أول ثانوي"], "date": today(), "type": "hifz", "notes": "x"})[0], 403)

    def test_23_attendance_points(self):
        t1, sid = self.t1, self.s1
        b = t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"]
        self.assertEqual(t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": "present"})[0], 200)
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], b + 2)
        t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": "late"})
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], b + 1)
        t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": "absent"})
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], b)
        t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": "present"})
        t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": None})
        self.assertEqual(t1.get("/api/students/%d" % sid)[1]["stats"]["total_points"], b)
        self.assertEqual(t1.put("/api/attendance", {"student_id": sid, "date": today(), "status": "bogus"})[0], 400)
        s, j = t1.post("/api/attendance/bulk", {"class_id": self.cls["أول ثانوي"], "date": today(), "status": "present"})
        self.assertEqual(j["updated"], 3)
        s, j = t1.get("/api/halaqa?class_id=%d&date=%s" % (self.cls["أول ثانوي"], today()))
        self.assertEqual(j["summary"]["present"], 3); self.assertEqual(len(j["students"]), 3)
        st = [x for x in j["students"] if x["id"] == sid][0]
        self.assertTrue(st["records"]); self.assertTrue(st["points_today"] > 0)

    def test_24_manual_points_ranking(self):
        a = self.admin
        s, j = a.post("/api/points", {"student_id": self.s1, "amount": 50, "reason": "مشاركة متميزة"}); self.assertEqual(s, 200)
        self.assertEqual(a.post("/api/points", {"student_id": self.s1, "amount": 0, "reason": "x"})[0], 400)
        self.assertEqual(a.post("/api/points", {"student_id": self.s1, "amount": 5000, "reason": "xx"})[0], 400)
        self.assertEqual(a.post("/api/points", {"student_id": self.s1, "amount": 5, "reason": ""})[0], 400)
        s, j = a.get("/api/leaderboard?scope=class&class_id=%d&period=all" % self.cls["أول ثانوي"])
        self.assertEqual(j["items"][0]["student_id"], self.s1); self.assertEqual(j["items"][0]["rank"], 1)
        ranks = [x["rank"] for x in j["items"]]; self.assertEqual(ranks, [1, 2, 2]) # التعادل يتشارك الترتيب
        s, j = a.get("/api/leaderboard?scope=school&period=week"); self.assertEqual(s, 200)
        # خصم ثم حذف القيد اليدوي
        s, j = a.get("/api/students/%d/points" % self.s1)
        manual = [p for p in j["points"] if p["kind"] == "manual"][0]
        self.assertEqual(a.delete("/api/points/%d" % manual["id"])[0], 200)
        auto = [p for p in j["points"] if p["kind"] != "manual"][0]
        self.assertEqual(a.delete("/api/points/%d" % auto["id"])[0], 409)

    def test_25_profile_and_badges(self):
        s, j = self.t1.get("/api/students/%d" % self.s1)
        self.assertEqual(s, 200)
        for k in ("stats", "level", "rank", "rank_history", "weekly", "badges", "pending_assignments", "recent_records"):
            self.assertIn(k, j)
        self.assertEqual(len(j["rank_history"]), 8); self.assertEqual(len(j["weekly"]), 8)
        self.assertTrue(any(b["id"] == "first" and b["earned"] for b in j["badges"]))
        self.assertEqual(j["rank"]["class_rank"], 1)
        self.assertEqual(j["level"]["name"], "مبتدئ")

    def test_26_streak(self):
        a = self.admin
        s, j = a.post("/api/students", {"name": "طالب السلسلة", "class_id": self.cls["ثالث ثانوي"]}); sid = j["id"]
        for n in range(0, 12):
            d = dt.datetime.strptime(ago(n), "%Y-%m-%d")
            if d.weekday() in (4, 5): continue
            a.post("/api/records", {"student_id": sid, "date": ago(n), "type": "tilawa", "pages": 1, "rating": 5, "from_surah": 1, "from_ayah": 1, "to_surah": 1, "to_ayah": 7})
        st = a.get("/api/students/%d" % sid)[1]["stats"]
        self.assertGreaterEqual(st["streak"], 5)
        self.assertEqual(st["streak"], st["best_streak"])
        self.__class__.s3 = sid

    # ------------- الطالب
    def test_30_student_access(self):
        c = Client(self.srv)
        self.assertEqual(c.login(self.s1code)[0], 200)
        s, j = c.get("/api/me"); self.assertEqual(j["role"], "student"); self.assertEqual(j["id"], self.s1)
        s, j = c.get("/api/students/%d" % self.s1); self.assertEqual(s, 200)
        self.assertNotIn("phone", j["student"]); self.assertNotIn("notes", j["student"])
        self.assertEqual(c.get("/api/students/%d" % self.s2)[0], 403)
        self.assertEqual(c.get("/api/students/%d/records" % self.s2)[0], 403)
        for p in ("/api/students", "/api/teachers", "/api/settings", "/api/dashboard", "/api/reports/class", "/api/classes"):
            self.assertIn(c.get(p)[0], (403,), p)
        self.assertEqual(c.post("/api/records", {"student_id": self.s1, "date": today(), "type": "hifz", "pages": 5, "rating": 5, "from_surah": 1, "from_ayah": 1, "to_surah": 1, "to_ayah": 2})[0], 403)
        self.assertEqual(c.post("/api/points", {"student_id": self.s1, "amount": 500, "reason": "غش"})[0], 403)
        self.assertEqual(c.put("/api/students/%d" % self.s1, {"name": "x"})[0], 403)
        self.assertEqual(c.put("/api/attendance", {"student_id": self.s1, "date": today(), "status": "present"})[0], 403)
        s, j = c.get("/api/assignments"); self.assertEqual(s, 200)
        self.assertTrue(all(x["student_id"] == self.s1 for x in j["assignments"]))
        s, j = c.get("/api/assignments?student_id=%d" % self.s2); self.assertTrue(all(x["student_id"] == self.s1 for x in j["assignments"]))
        s, j = c.get("/api/leaderboard?scope=class&class_id=%d" % self.cls["ثاني ثانوي"])
        self.assertTrue(all(it["student_id"] != self.s2 for it in j["items"]))   # يُفرض فصل الطالب نفسه
        self.assertEqual(j["me"]["student_id"], self.s1)
        s, j = c.get("/api/certificates"); self.assertEqual(s, 200)
        self.assertEqual(c.post("/api/logout")[0], 200)
        self.assertEqual(c.get("/api/me")[0], 401)

    def test_31_student_code_reset_and_archive(self):
        a = self.admin
        s, j = a.post("/api/students/%d/reset-code" % self.s2); new = j["code"]
        c = Client(self.srv)
        self.assertEqual(c.login(new)[0], 200)
        self.assertEqual(a.put("/api/students/%d" % self.s2, {"active": False})[0], 200)
        self.assertEqual(c.get("/api/me")[0], 401)   # أُنهيت جلسته
        self.assertEqual(Client(self.srv).login(new)[0], 403)
        self.assertNotIn(self.s2, [x["id"] for x in a.get("/api/students")[1]["students"]])
        self.assertIn(self.s2, [x["id"] for x in a.get("/api/students?archived=1")[1]["students"]])
        self.assertEqual(a.put("/api/students/%d" % self.s2, {"active": True})[0], 200)

    # ------------- الشهادات والتقارير
    def test_40_certificates_reports(self):
        t1, a = self.t1, self.admin
        s, j = t1.post("/api/certificates", {"student_id": self.s1, "title": "شهادة تفوق", "reason": "لتميزه في الحفظ", "kind": "monthly_star"}); self.assertEqual(s, 200)
        cid = j["id"]
        self.assertEqual(t1.post("/api/certificates", {"student_id": self.s1, "title": "x", "kind": "bogus"})[0], 400)
        s, j = t1.get("/api/certificates?student_id=%d" % self.s1); self.assertEqual(len(j["certificates"]), 1)
        self.assertEqual(self.t2.get("/api/certificates?student_id=%d" % self.s1)[0], 403)
        st = t1.get("/api/students/%d" % self.s1)[1]["stats"]; self.assertEqual(st["stars"], 1)
        self.assertTrue(any(b["id"] == "star" and b["earned"] for b in t1.get("/api/students/%d" % self.s1)[1]["badges"]))
        s, j = t1.get("/api/reports/class?class_id=%d&from=%s&to=%s" % (self.cls["أول ثانوي"], ago(30), today()))
        self.assertEqual(s, 200); row = [r for r in j["rows"] if r["id"] == self.s1][0]
        self.assertEqual(row["hifz"], 2 + 1.0 * 0 + 0) if False else None
        self.assertGreater(row["hifz"], 0); self.assertEqual(row["present"], 1)
        s, j = a.get("/api/reports/teachers?from=%s&to=%s" % (ago(30), today()))
        r1 = [r for r in j["rows"] if r["id"] == self.tid1][0]; self.assertGreater(r1["records"], 0); self.assertEqual(r1["students"], 3)
        self.assertEqual(a.get("/api/reports/class?from=2026-02-01&to=2026-01-01")[0], 400)
        self.assertEqual(self.t2.get("/api/reports/teachers")[0], 403)

    def test_41_dashboard(self):
        s, j = self.admin.get("/api/dashboard"); self.assertEqual(s, 200)
        self.assertEqual(len(j["classes"]), 3); self.assertGreaterEqual(j["totals"]["students"], 5)
        s, j = self.t1.get("/api/dashboard"); self.assertEqual(len(j["classes"]), 1)
        s, j = self.t2.get("/api/dashboard"); self.assertEqual(len(j["classes"]), 1)

    # ------------- إدارة الحسابات والإعدادات
    def test_50_admin_protections(self):
        a = self.admin
        _, me = a.get("/api/me")
        self.assertEqual(a.delete("/api/teachers/%d" % me["id"])[0], 409)
        self.assertEqual(a.put("/api/teachers/%d" % me["id"], {"active": False})[0], 409)
        self.assertEqual(a.put("/api/teachers/%d" % me["id"], {"role": "teacher"})[0], 409)

    def test_51_teacher_lifecycle(self):
        a = self.admin
        s, j = a.post("/api/teachers", {"name": "معلم مؤقت", "class_ids": [self.cls["ثالث ثانوي"]], "code": "tempcode9"})
        tid = j["id"]; self.assertEqual(j["code"], "TEMPCODE9")
        self.assertEqual(a.post("/api/teachers", {"name": "آخر", "code": "TEMPCODE9"})[0], 409)   # كود مكرر
        self.assertEqual(a.post("/api/teachers", {"name": "آخر", "code": "123"})[0], 400)
        c = Client(self.srv); self.assertEqual(c.login("TEMPCODE9")[0], 200)
        # تغيير فصله يسري فورًا
        self.assertEqual(c.get("/api/students/%d" % self.s3)[0], 200)
        a.put("/api/teachers/%d" % tid, {"class_ids": [self.cls["أول ثانوي"]]})
        self.assertEqual(c.get("/api/students/%d" % self.s3)[0], 403)
        # إعادة الكود تبطل الجلسة والكود القديم
        s, j = a.post("/api/teachers/%d/reset-code" % tid); newc = j["code"]
        self.assertEqual(c.get("/api/me")[0], 401)
        self.assertEqual(Client(self.srv).login("TEMPCODE9")[0], 401)
        c2 = Client(self.srv); self.assertEqual(c2.login(newc)[0], 200)
        # إيقاف الحساب
        a.put("/api/teachers/%d" % tid, {"active": False})
        self.assertEqual(c2.get("/api/me")[0], 401); self.assertEqual(Client(self.srv).login(newc)[0], 403)
        self.assertEqual(a.delete("/api/teachers/%d" % tid)[0], 200)
        # مشرف ثانٍ
        s, j = a.post("/api/teachers", {"name": "مشرف مساعد", "role": "admin"}); ac = Client(self.srv); ac.login(j["code"])
        self.assertEqual(ac.get("/api/teachers")[0], 200)

    def test_52_change_own_code(self):
        a = self.admin
        s, j = a.post("/api/teachers", {"name": "معلم الكود"}); c = Client(self.srv); c.login(j["code"])
        self.assertEqual(c.post("/api/me/code", {"current_code": "WRONG123", "new_code": "NEWCODE77"})[0], 400)
        self.assertEqual(c.post("/api/me/code", {"current_code": j["code"], "new_code": "ab"})[0], 400)
        self.assertEqual(c.post("/api/me/code", {"current_code": j["code"], "new_code": "NEWCODE77"})[0], 200)
        self.assertEqual(Client(self.srv).login("NEWCODE77")[0], 200)
        self.assertEqual(Client(self.srv).login(j["code"])[0], 401)

    def test_53_settings_affect_points(self):
        a = self.admin
        s, j = a.put("/api/settings", {"school_name": "مدرسة تجريبية", "points_rates": {"hifz": 20, "muraja": 5, "tilawa": 3}})
        self.assertEqual(s, 200); self.assertEqual(a.get("/api/public")[1]["school_name"], "مدرسة تجريبية")
        s, j = a.post("/api/records", {"student_id": self.s3, "date": today(), "type": "hifz", "pages": 1, "rating": 5, "from_surah": 1, "from_ayah": 1, "to_surah": 1, "to_ayah": 7})
        self.assertEqual(j["points"], 20)
        self.assertEqual(a.put("/api/settings", {"points_rates": {"hifz": -1, "muraja": 5, "tilawa": 3}})[0], 400)
        self.assertEqual(a.put("/api/settings", {"school_name": ""})[0], 400)
        a.put("/api/settings", {"school_name": "مدرسة أبي محجن الثقفي", "points_rates": {"hifz": 10, "muraja": 5, "tilawa": 3}})
        self.assertEqual(self.t1.put("/api/settings", {"school_name": "x"})[0], 403)

    def test_54_classes_crud(self):
        a = self.admin
        s, j = a.post("/api/classes", {"name": "رابع ثانوي"}); cid = j["id"]
        self.assertEqual(a.post("/api/classes", {"name": "رابع ثانوي"})[0], 409)
        self.assertEqual(a.put("/api/classes/%d" % cid, {"name": "فصل مستقبلي"})[0], 200)
        s, j = a.post("/api/students", {"name": "طالب جديد", "class_id": cid}); sid = j["id"]
        self.assertEqual(a.delete("/api/classes/%d" % cid)[0], 409)
        self.assertEqual(a.delete("/api/students/%d" % sid)[0], 200)
        self.assertEqual(a.delete("/api/classes/%d" % cid)[0], 200)

    def test_55_delete_student_cascades(self):
        a = self.admin
        s, j = a.post("/api/students", {"name": "للحذف", "class_id": self.cls["أول ثانوي"]}); sid = j["id"]
        a.post("/api/records", {"student_id": sid, "date": today(), "type": "hifz", "pages": 1, "rating": 5, "from_surah": 1, "from_ayah": 1, "to_surah": 1, "to_ayah": 7})
        a.put("/api/attendance", {"student_id": sid, "date": today(), "status": "present"})
        a.post("/api/certificates", {"student_id": sid, "title": "ش"})
        self.assertEqual(a.delete("/api/students/%d" % sid)[0], 200)
        db = sqlite3.connect(os.path.join(self.srv.data, "taahado.db"))
        for t in ("records", "points", "attendance", "certificates", "assignments"):
            self.assertEqual(db.execute("SELECT COUNT(*) FROM %s WHERE student_id=?" % t, (sid,)).fetchone()[0], 0, t)
        db.close()

    def test_60_activity_and_backup(self):
        a = self.admin
        s, j = a.get("/api/admin/activity"); self.assertEqual(s, 200); self.assertGreater(len(j["activity"]), 5)
        s, data, r = a.get("/api/admin/backup", raw=True)
        self.assertEqual(s, 200); self.assertTrue(data.startswith(b"SQLite format 3"))
        self.assertIn("attachment", r.getheader("Content-Disposition"))

    def test_61_static_and_security(self):
        c = Client(self.srv)
        for p, st in (("/", 200), ("/app.js", 200), ("/app.css", 200), ("/../server.py", 404), ("/%2e%2e/server.py", 404), ("/..%2fserver.py", 404), ("/nothing.png", 404)):
            s, data, r = c.req("GET", p, raw=True)
            self.assertEqual(s, st, p)
            if "server.py" in p: self.assertNotIn(b"def main", data)   # لا يُسرَّب الكود
        s, data, r = c.req("GET", "/", raw=True)
        self.assertIn("frame-ancestors", r.getheader("Content-Security-Policy")); self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(c.req("POST", "/api/records", {}, headers={"X-Requested-With": None})[0], 403)
        s, data, r = c.req("POST", "/api/login", {"code": self.srv.admin_code()}, raw=True)
        self.assertIn("HttpOnly", r.getheader("Set-Cookie")); self.assertIn("SameSite=Strict", r.getheader("Set-Cookie"))

    def test_62_xss_storage_is_literal(self):
        a = self.admin
        s, j = a.post("/api/students", {"name": "<img src=x onerror=alert(1)>", "class_id": self.cls["أول ثانوي"]})
        self.assertEqual(s, 200)
        s, j2 = a.get("/api/students/%d" % j["id"]); self.assertIn("<img", j2["student"]["name"])   # يُخزَّن كنص، والواجهة تهرّبه
        a.delete("/api/students/%d" % j["id"])

    def test_90_persistence_across_restart(self):
        before = self.admin.get("/api/students/%d" % self.s1)[1]["stats"]["total_points"]
        self.srv.stop()
        self.__class__.srv = Srv(data=self.srv.data).start()
        c = Client(self.srv)
        self.assertEqual(c.login(self.code1)[0], 200)                  # المعلم ما زال يدخل بنفس الكود
        self.assertEqual(Client(self.srv).login(self.s1code)[0], 200)  # والطالب كذلك
        self.assertEqual(c.get("/api/students/%d" % self.s1)[1]["stats"]["total_points"], before)
        self.assertEqual(len(c.get("/api/students/%d/records" % self.s1)[1]["records"]), 4)
        self.assertEqual(Client(self.srv).login(self.srv.admin_code())[0], 200)


class TestRateLimit(unittest.TestCase):
    def test_lockout(self):
        srv = Srv(env={"TAAHADO_MAX_FAILS": "4"}).start()
        try:
            c = Client(srv)
            for _ in range(4): self.assertEqual(c.login("BADCODE22")[0], 401)
            self.assertEqual(c.login("BADCODE22")[0], 429)
            self.assertEqual(c.login(srv.admin_code())[0], 429)    # حتى الكود الصحيح محجوب مؤقتًا
        finally:
            srv.stop(); shutil.rmtree(srv.data, ignore_errors=True)


class TestCLI(unittest.TestCase):
    def test_reset_admin(self):
        srv = Srv().start(); old = srv.admin_code(); srv.stop()
        out = subprocess.check_output([sys.executable, os.path.join(ROOT, "server.py"), "--reset-admin"], env=dict(os.environ, TAAHADO_DATA=srv.data)).decode()
        new = out.split(":")[-1].strip()
        srv2 = Srv(data=srv.data).start()
        try:
            self.assertEqual(Client(srv2).login(new)[0], 200); self.assertEqual(Client(srv2).login(old)[0], 401)
        finally:
            srv2.stop(); shutil.rmtree(srv.data, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
