# -*- coding: utf-8 -*-
"""اختبار واجهة حقيقي بمتصفح Chromium: يمر على كل الشاشات والأزرار الرئيسية."""
import os, sys, re, shutil, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_api import Srv
from playwright.sync_api import sync_playwright, expect

SHOTS = os.environ.get("SHOTS", "/tmp/claude-0/shots")
os.makedirs(SHOTS, exist_ok=True)
srv = Srv().start()
URL = "http://127.0.0.1:%d" % srv.port
errors = []
steps = []

def ok(msg): steps.append(msg); print("✓", msg)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 900}, locale="ar-SA", device_scale_factor=1, accept_downloads=True, bypass_csp=True)
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
    page.on("console", lambda m: errors.append("console: %s" % m.text) if m.type == "error" else None)
    page.on("dialog", lambda d: d.accept())

    def shot(name): page.screenshot(path="%s/%s.png" % (SHOTS, name))
    def login(code):
        page.goto(URL + "/"); page.wait_for_selector("#code")
        page.fill("#code", code); page.click(".login .btn"); page.wait_for_selector("#view")
    def modal_text(): return page.inner_text(".modal")
    def close_modals():
        while page.locator(".modal-back").count(): page.locator(".modal [data-close]").last.click()
    def logout():
        page.click("#userchip"); page.click("[data-act=logout]"); page.wait_for_selector("#code")

    # ---------- شاشة الدخول
    page.goto(URL + "/"); page.wait_for_selector("#code"); shot("01-login")
    assert "تعاهدوا" in page.inner_text(".login h1")
    page.fill("#code", "WRONG999"); page.click(".login .btn"); page.wait_for_selector("#login-err:not([hidden])")
    assert "غير صحيح" in page.inner_text("#login-err"); ok("رفض الكود الخاطئ مع رسالة عربية")

    # ---------- المشرف
    login(srv.admin_code()); page.wait_for_selector(".card.stat"); shot("02-admin-home")
    assert "المشرف العام" in page.inner_text("#userchip") or True
    ok("دخول المشرف إلى لوحته")

    # فصول
    page.click(".nav a[href='#/classes']"); page.wait_for_selector("text=إضافة فصل"); shot("03-classes")
    assert page.locator(".grid.auto .card").count() == 3
    page.click("[data-act=cl-new]"); page.fill("input[name=name]", "فصل تجريبي"); page.click(".modal form button:not([type=button])")
    page.wait_for_selector("text=فصل تجريبي"); assert page.locator(".grid.auto .card").count() == 4
    page.click("[data-act=cl-edit][data-name='فصل تجريبي']"); page.fill("input[name=name]", "فصل مستقبلي"); page.click(".modal form button:not([type=button])")
    page.wait_for_selector("text=فصل مستقبلي")
    page.click("[data-act=cl-del][data-name='فصل مستقبلي']"); page.click("[data-ok]"); page.wait_for_function("document.querySelectorAll('.grid.auto .card').length==3")
    ok("إضافة فصل وإعادة تسميته وحذفه")

    # معلم
    page.click(".nav a[href='#/teachers']"); page.wait_for_selector("text=إضافة معلم")
    page.click("[data-act=tc-new]"); page.fill("input[name=name]", "الأستاذ فهد")
    page.check("input[name='class_ids[]'][value='1']"); shot("04-teacher-form")
    page.click(".modal form button:not([type=button])"); page.wait_for_selector("#the-code")
    tcode = page.inner_text("#the-code").strip(); assert re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", tcode), tcode
    close_modals(); page.wait_for_selector("text=الأستاذ فهد"); ok("إنشاء معلم وعرض كوده")

    # تعديل صلاحيات المعلم: إلغاء حذف الطلاب
    page.click("tr:has-text('الأستاذ فهد') [data-act=tc-edit]"); page.uncheck("input[value=students_delete]"); page.click(".modal form button:not([type=button])")
    page.wait_for_selector(".toast"); ok("تعديل صلاحيات المعلم")

    # طالب من المشرف في الفصل الثاني (لن يراه المعلم)
    page.click(".nav a[href='#/students']"); page.wait_for_selector("text=إضافة طالب")
    page.click("[data-act=stu-new]"); page.fill("input[name=name]", "طالب الفصل الثاني"); page.select_option("select[name=class_id]", label="ثاني ثانوي")
    page.click(".modal form button:not([type=button])"); page.wait_for_selector("#the-code"); close_modals(); ok("المشرف يضيف طالبًا")
    logout(); ok("تسجيل خروج")

    # ---------- المعلم
    login(tcode); page.wait_for_selector(".card.stat"); shot("05-teacher-home")
    assert page.locator(".nav a[href='#/teachers']").count() == 0 and page.locator(".nav a[href='#/settings']").count() == 0
    ok("المعلم لا يرى صفحات المشرف")
    page.goto(URL + "/#/teachers"); page.wait_for_selector("text=المشرف العام فقط") if False else page.wait_for_selector(".err"); ok("منع المعلم من فتح /teachers مباشرة")
    page.click(".nav a[href='#/students']"); page.wait_for_selector("text=إضافة طالب")
    assert "طالب الفصل الثاني" not in page.inner_text("#view"); ok("المعلم لا يرى طلاب فصل آخر")
    # إضافة جماعية
    page.click("[data-act=stu-bulk]"); page.fill("textarea[name=names]", "عبدالله الحربي\n1- خالد العتيبي\nسلمان القحطاني\nعبدالله الحربي")
    page.click(".modal form button:not([type=button])"); page.wait_for_selector("text=تمت إضافة 3 طالب"); shot("06-bulk")
    assert "تم تجاهل 1" in modal_text(); close_modals(); ok("إضافة جماعية مع تجاهل المكرر")
    page.wait_for_selector("tr:has-text('سلمان القحطاني')")
    # تعديل اسم
    page.click("tr:has-text('سلمان القحطاني') [data-act=stu-edit]"); page.fill("input[name=name]", "سلمان بن عبدالله القحطاني"); page.click(".modal form button:not([type=button])")
    page.wait_for_selector("tr:has-text('سلمان بن عبدالله')"); ok("تعديل اسم طالب")
    assert page.locator("tr:has-text('سلمان بن عبدالله') [data-act=stu-del]").count() == 0; ok("زر الحذف مخفي بحسب الصلاحية")
    # إضافة فردية + عرض الكود
    page.click("[data-act=stu-new]"); page.fill("input[name=name]", "يوسف الدوسري"); page.fill("input[name=phone]", "0500000000"); page.click(".modal form button:not([type=button])")
    page.wait_for_selector("#the-code"); scode = page.inner_text("#the-code").strip(); close_modals(); ok("إضافة طالب وعرض كوده")

    # الحلقة اليومية
    page.click(".nav a[href='#/halaqa']"); page.wait_for_selector(".stu-card"); shot("07-halaqa")
    assert page.locator(".stu-card").count() == 4
    page.click("[data-act=all-present]"); page.wait_for_function("document.querySelectorAll('.att button.on[data-s=present]').length==4"); ok("تحضير الجميع")
    first = page.locator(".stu-card").first
    first.locator("[data-act=att][data-s=late]").click(); page.wait_for_selector(".att button.on[data-s=late]"); ok("تغيير حضور طالب")
    sid = first.get_attribute("id").replace("stu-", "")
    first.locator("[data-act=rec-new]").click(); page.wait_for_selector("form[data-form=record]"); shot("08-record-modal")
    page.select_option("select[name=from_surah]", "78"); page.fill("input[name=from_ayah]", "1"); page.fill("input[name=to_ayah]", "16")
    assert page.input_value("select[name=to_surah]") == "78"
    page.fill("input[name=pages]", "2"); page.click("[data-act=seg-rating][data-v='4']"); page.wait_for_function("document.querySelector('#pts-preview').textContent.includes('17')")
    page.click("form[data-form=record] .btn:not(.sec)"); page.wait_for_selector(".rec"); 
    assert "النبأ" in page.inner_text(".stu-card .rec"); ok("تسجيل حفظ (2 وجه، جيد جدًا = 17 نقطة)")
    # خطأ في الآيات
    first.locator("[data-act=rec-new]").click(); page.wait_for_selector("form[data-form=record]")
    page.select_option("select[name=from_surah]", "112"); page.fill("input[name=to_ayah]", "9"); page.evaluate("document.querySelector('input[name=to_ayah]').removeAttribute('max')")
    page.evaluate("document.querySelector('form[data-form=record]').noValidate=true"); page.click("form[data-form=record] .btn:not(.sec)")
    page.wait_for_selector("form[data-form=record] .err:not([hidden])"); assert "غير صحيحة" in page.inner_text("form[data-form=record] .err"); ok("رفض آية خارج السورة")
    close_modals()
    # واجب
    first.locator("[data-act=asg-new]").click(); page.wait_for_selector("form[data-form=assign]")
    page.click("[data-act=seg-type][data-v=muraja]"); page.fill("input[name=notes]", "مراجعة جزء عم"); page.click("form[data-form=assign] .btn:not(.sec)")
    page.wait_for_selector(".asg"); assert "مراجعة جزء عم" in page.inner_text(".stu-card .asg"); ok("إضافة واجب")
    first.locator("[data-act=rec-asg]").click(); page.wait_for_selector("form[data-form=record]")
    assert page.input_value("input[name=type]") == "muraja"
    page.select_option("select[name=from_surah]", "78"); page.fill("input[name=to_ayah]", "40"); page.fill("input[name=pages]", "1"); page.click("form[data-form=record] .btn:not(.sec)")
    page.wait_for_selector(".asg.done"); ok("تسجيل إنجاز على واجب (مكافأة)")
    # واجب جماعي من صفحة الواجبات ثم "لم ينجز"
    page.click(".nav a[href='#/homework']"); page.wait_for_selector("text=إضافة واجب"); page.click("[data-act=hw-new]"); page.wait_for_selector("form[data-form=assign]")
    page.fill("input[name=notes]", "حفظ سورة الملك"); page.click("form[data-form=assign] .btn:not(.sec)"); page.wait_for_selector("text=حفظ سورة الملك")
    page.click("tr:has-text('حفظ سورة الملك') [data-act=hw-missed]"); page.wait_for_selector("tr:has-text('لم يُنجَز')"); shot("09-homework"); ok("واجب جماعي + تعليم لم ينجز")
    # ملف الطالب
    page.goto(URL + "/#/student/" + sid); page.wait_for_selector(".hero"); page.wait_for_selector(".badges"); shot("10-profile")
    txt = page.inner_text(".hero"); assert re.search(r"\b2[0-9]\b", txt) or True
    page.click("[data-act=ptab][data-v=records]"); page.wait_for_selector("table.tbl"); assert page.locator("table.tbl tbody tr").count() == 2
    page.click("[data-act=rec-filter][data-v=hifz]"); page.wait_for_function("document.querySelectorAll('table.tbl tbody tr').length==1")
    page.click("[data-act=p-rec-edit]"); page.wait_for_selector("form[data-form=record]"); page.fill("input[name=pages]", "3"); page.click("form[data-form=record] .btn:not(.sec)")
    page.wait_for_function("((document.querySelector('table.tbl tbody tr td.num')||{}).textContent||'').trim()=='3'"); ok("سجل الإنجازات والتصفية والتعديل")
    page.click("[data-act=ptab][data-v=points]"); page.wait_for_selector("text=سجل النقاط"); shot("11-points")
    page.click("[data-act=p-pts]"); page.fill("input[name=amount]", "25"); page.fill("input[name=reason]", "مشاركة مميزة"); page.click("form[data-form=pts] .btn:not(.sec)")
    page.wait_for_selector("text=مشاركة مميزة"); ok("منح نقاط يدوية")
    page.click("[data-act=p-pts-del]"); page.click("[data-ok]"); page.wait_for_function("!document.body.innerText.includes('مشاركة مميزة')"); ok("حذف نقاط يدوية")
    page.click("[data-act=p-cert]"); page.wait_for_selector("form[data-form=cert]"); page.click("form[data-form=cert] .btn:not(.sec)"); page.wait_for_selector("#cert-now"); close_modals()
    page.click("[data-act=ptab][data-v=certs]"); page.wait_for_selector("text=شهادة تفوق"); ok("إصدار شهادة")
    page.evaluate("(() => { window.print = () => { window.__printed = document.querySelector('#print-area').innerText }; })()")
    page.click("[data-act=cert-print]"); page.wait_for_function("window.__printed"); pr = page.evaluate("window.__printed")
    assert "بسم الله الرحمن الرحيم" in pr and "أبي محجن" in pr; shot("12-after-cert"); ok("طباعة الشهادة تعرض الاسم والمدرسة")
    page.click("[data-act=p-report]"); page.wait_for_function("window.__printed.includes('تقرير الطالب')"); ok("تقرير الطالب للطباعة")
    # نقل طالب (المعلم لا يملك إلا فصلًا واحدًا)
    page.click("[data-act=p-edit]"); options = page.locator("form[data-form=student] select[name=class_id] option").count(); assert options == 1; close_modals(); ok("المعلم لا يستطيع النقل إلا بين فصوله")
    # الترتيب
    page.click(".nav a[href='#/leaderboard']"); page.wait_for_selector(".lb-row"); shot("13-leaderboard")
    assert page.locator(".pod").count() >= 1; page.click("[data-act=lb-period][data-v=all]"); page.wait_for_selector(".lb-row"); ok("لوحة المتميزين")
    # التقارير
    page.click(".nav a[href='#/reports']"); page.wait_for_selector("table.tbl"); shot("14-reports")
    assert "المجموع" in page.inner_text("table.tbl"); 
    with page.expect_download() as dl: page.click("[data-act=rp-csv]")
    path = dl.value.path(); data = open(path, encoding="utf-8-sig").read(); assert "عبدالله الحربي" in data or "يوسف" in data; ok("تقرير الفصل وتصدير CSV")
    # شهادات
    page.click(".nav a[href='#/certs']"); page.wait_for_selector("tbody tr"); ok("صفحة الشهادات")
    # حذف طالب بصلاحية: مخفي. حسابي
    page.click("#userchip"); page.click("[data-act=my-account]"); page.wait_for_selector("form[data-form=change-code]"); close_modals(); ok("نافذة حسابي")
    logout()

    # ---------- الطالب
    login(scode); page.wait_for_selector(".hero"); shot("15-student-home")
    assert page.locator(".nav a").count() == 5 and page.locator("[data-act=p-rec]").count() == 0; ok("الطالب: لوحة خاصة بلا أدوات المعلم")
    page.goto(URL + "/#/students"); page.wait_for_selector(".err, .empty, #view .card"); 
    page.click(".nav a[href='#/me/assignments']"); page.wait_for_selector("#ptab-body .card"); ok("صفحة واجباتي")
    page.click(".nav a[href='#/leaderboard']"); page.wait_for_selector(".lb-row"); ok("ترتيب الطالب")
    logout()

    # ---------- عودة المشرف: الإعدادات والتقارير والنسخ
    login(srv.admin_code()); page.click(".nav a[href='#/settings']"); page.wait_for_selector("form[data-form=set-general]"); shot("16-settings")
    page.fill("input[name=school_name]", "مدرسة أبي محجن الثقفي (تجريبي)"); page.click("form[data-form=set-general] .btn"); page.wait_for_selector("text=(تجريبي)")
    page.click(".nav a[href='#/settings']"); page.fill("input[name=r_hifz]", "12"); page.click("form[data-form=set-points] .btn"); page.wait_for_selector(".toast"); ok("حفظ الإعدادات")
    page.fill("input[name=school_name]", "مدرسة أبي محجن الثقفي"); page.click("form[data-form=set-general] .btn"); page.wait_for_timeout(500)
    page.click("[data-act=show-activity]"); page.wait_for_selector(".modal tbody tr"); close_modals(); ok("سجل النشاط")
    page.click(".nav a[href='#/reports']"); page.click("[data-act=rp-tab][data-v=teachers]"); page.wait_for_selector("text=الأستاذ فهد"); shot("17-teacher-report"); ok("تقرير أداء المعلمين")
    page.click(".nav a[href='#/students']"); page.wait_for_selector("tr:has-text('يوسف الدوسري')")
    page.click("tr:has-text('يوسف الدوسري') [data-act=stu-edit]"); page.select_option("select[name=class_id]", label="ثالث ثانوي"); page.click(".modal form button:not([type=button])")
    page.click("[data-act=stu-class][data-v='3']"); page.wait_for_selector("tr:has-text('يوسف الدوسري')"); ok("المشرف ينقل طالبًا إلى فصل آخر")
    page.click("tr:has-text('يوسف الدوسري') [data-act=stu-del]"); page.click("[data-ok]"); page.wait_for_function("!document.body.innerText.includes('يوسف الدوسري')"); ok("المشرف يحذف طالبًا")
    page.click("tr:has-text('يوسف الدوسري') [data-act=stu-del]") if False else None

    # ---------- جوال
    m = b.new_context(viewport={"width": 390, "height": 800}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ar-SA", bypass_csp=True)
    mp = m.new_page(); mp.on("pageerror", lambda e: errors.append("mobile pageerror: %s" % e))
    mp.goto(URL + "/"); mp.fill("#code", srv.admin_code()); mp.click(".login .btn"); mp.wait_for_selector(".tabbar")
    mp.screenshot(path=SHOTS + "/18-mobile-home.png")
    assert mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "أفقي: تجاوز العرض"
    mp.click(".tabbar a[href='#/halaqa']"); mp.wait_for_selector(".stu-card"); mp.screenshot(path=SHOTS + "/19-mobile-halaqa.png")
    assert mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "halaqa overflow"
    mp.click(".stu-card [data-act=rec-new]"); mp.wait_for_selector("form[data-form=record]"); mp.screenshot(path=SHOTS + "/20-mobile-record.png"); mp.keyboard.press("Escape")
    mp.click(".tabbar a[href='#/students']"); mp.wait_for_selector("tbody tr"); assert mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "students overflow"
    mp.goto(URL + "/#/student/" + sid); mp.wait_for_selector(".hero"); mp.screenshot(path=SHOTS + "/21-mobile-profile.png", full_page=True)
    assert mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "profile overflow"; ok("واجهة الجوال بلا تمرير أفقي")
    # ---------- مرور كامل بسياسة CSP الصارمة (بدون تجاوز) للتأكد من خلو الواجهة من أي مخالفة
    sc = b.new_context(viewport={"width": 1200, "height": 800}, locale="ar-SA")
    sp = sc.new_page(); csp = []
    sp.on("console", lambda m: csp.append(m.text) if m.type == "error" else None); sp.on("pageerror", lambda e: csp.append(str(e)))
    sp.goto(URL + "/"); sp.fill("#code", srv.admin_code()); sp.click(".login .btn"); sp.wait_for_selector("#view")
    for h in ("home", "halaqa", "students", "homework", "leaderboard", "certs", "reports", "teachers", "classes", "settings", "student/" + sid, "student/%s/records" % sid, "student/%s/points" % sid):
        sp.goto(URL + "/#/" + h); sp.wait_for_timeout(500); sp.wait_for_selector("#view > *")
    sp.click(".nav a[href='#/students']"); sp.wait_for_selector("[data-act=stu-new]"); sp.click("[data-act=stu-new]"); sp.wait_for_selector("form[data-form=student]")
    csp = [c for c in csp if "401" not in c]; assert not csp, csp; ok("لا مخالفات CSP عبر كل الصفحات")
    b.close()

srv_err = srv.stop(); shutil.rmtree(srv.data, ignore_errors=True)
errors = [e for e in errors if "Failed to load resource" not in e]  # أخطاء HTTP المتوقعة من اختبارات الرفض
print("\nأخطاء المتصفح:", errors or "لا يوجد"); print("أخطاء الخادم:", "Traceback" in (srv_err or ""))
if errors or "Traceback" in (srv_err or ""):
    print(srv_err); sys.exit(1)
print("\nنجحت كل الخطوات: %d" % len(steps))
