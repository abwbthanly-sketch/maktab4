'use strict';
/* الواجبات، الترتيب، الشهادات، التقارير، المعلمون، الفصول، الإعدادات */

// ---------- الواجبات ----------
const HW = { cid: '', status: '', from: null, to: null, list: [] };
route('/homework', async () => {
  if (S.me.role === 'student') { location.hash = '#/me/assignments'; return null; }
  HW.from = HW.from || addDaysL(todayS(), -14); HW.to = HW.to || addDaysL(todayS(), 7);
  await loadHW(); return hwView();
});
async function loadHW() { HW.list = (await GET('/api/assignments?' + qs({ class_id: HW.cid, status: HW.status, from: HW.from, to: HW.to }))).assignments; }
async function refreshHW() { try { await loadHW(); $('#hw-body').innerHTML = val(hwRows()); } catch (e) { errToast(e); } }
function hwRows() {
  if (!HW.list.length) return html`<tr><td colspan="7">${emptyState('لا توجد واجبات في هذه الفترة', 'clipboard')}</td></tr>`;
  return HW.list.map(a => html`<tr><td class="nowrap">${fmtDs(a.date)}</td><td><a href="#/student/${a.student_id}"><b>${a.student_name}</b></a></td><td class="hide-m">${a.class_name}</td><td>${typeChip(a.type)}</td>
    <td>${rangeText(a) || a.notes || '—'}${a.pages ? html` <span class="muted small">(${fnum(a.pages)} وجه)</span>` : ''}</td><td>${asgChip(a.status)}</td>
    <td><div class="row" style="flex-wrap:nowrap;gap:4px">${a.status === 'pending' ? html`<button class="btn sm" data-act="hw-rec" data-aid="${a.id}">تسجيل</button><button class="btn sm danger" data-act="hw-missed" data-aid="${a.id}">لم يُنجِز</button>` : ''}${a.status === 'missed' ? html`<button class="btn sm sec" data-act="hw-pending" data-aid="${a.id}">إعادة</button>` : ''}${can('records_delete') ? html`<button class="btn sm danger iconbtn" data-act="hw-del" data-aid="${a.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div></td></tr>`);
}
function hwView() {
  return html`${pageHead('الواجبات', html`<button class="btn" data-act="hw-new">${icon('plus')} إضافة واجب</button>`)}
  <div class="card"><div class="row" style="margin-bottom:12px"><div>${classSelect('hwc', HW.cid, 'data-change="hw-class"', true)}</div>
  <select data-change="hw-status" style="width:auto"><option value="">كل الحالات</option>${Object.entries(AST).map(([k, v]) => html`<option value="${k}" ${HW.status === k ? 'selected' : ''}>${v}</option>`)}</select>
  <label class="small">من <input type="date" value="${HW.from}" data-change="hw-from" style="width:auto"></label><label class="small">إلى <input type="date" value="${HW.to}" data-change="hw-to" style="width:auto"></label></div>
  <div class="tbl-wrap"><table class="tbl"><thead><tr><th>التاريخ</th><th>الطالب</th><th class="hide-m">الفصل</th><th>النوع</th><th>المطلوب</th><th>الحالة</th><th></th></tr></thead><tbody id="hw-body">${hwRows()}</tbody></table></div></div>`;
}
CHG['hw-class'] = el => { HW.cid = el.value; refreshHW(); };
CHG['hw-status'] = el => { HW.status = el.value; refreshHW(); };
CHG['hw-from'] = el => { if (el.value) { HW.from = el.value; refreshHW(); } };
CHG['hw-to'] = el => { if (el.value) { HW.to = el.value; refreshHW(); } };
ACT['hw-new'] = () => openAssignModal({ classId: HW.cid || null, onSaved: refreshHW });
ACT['hw-rec'] = el => { const a = HW.list.find(x => x.id === +el.dataset.aid); openRecordModal({ student: { id: a.student_id, name: a.student_name }, assignment: a, date: a.date > todayS() ? todayS() : a.date, onSaved: refreshHW }); };
ACT['hw-missed'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'missed' }); refreshHW(); } catch (e) { errToast(e); } };
ACT['hw-pending'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'pending' }); refreshHW(); } catch (e) { errToast(e); } };
ACT['hw-del'] = async el => { if (await confirmBox('حذف هذا الواجب؟', { danger: true, ok: 'حذف' })) { try { await DEL('/api/assignments/' + el.dataset.aid); toast('تم الحذف'); refreshHW(); } catch (e) { errToast(e); } } };

// ---------- الترتيب ----------
const LB = { scope: 'class', period: 'week', cid: null, data: null };
route('/leaderboard', async () => {
  if (!LB.cid || !S.classes.some(c => c.id === LB.cid)) LB.cid = (S.classes[0] || {}).id;
  await loadLB(); return lbView();
});
async function loadLB() { LB.data = await GET('/api/leaderboard?' + qs({ scope: LB.scope, period: LB.period, class_id: LB.scope === 'class' && isStaff() ? LB.cid : '' })); }
async function refreshLB() { try { await loadLB(); setView(lbView()); } catch (e) { errToast(e); } }
const MEDAL = ['🥇', '🥈', '🥉'];
function lbView() {
  const d = LB.data, items = d.items, top = items.filter(x => x.points > 0), meId = S.me.role === 'student' ? S.me.id : null;
  const podium = top.slice(0, 3);
  const row = (it, me) => html`<div class="lb-row ${me ? 'me' : ''}"><span class="rank-badge ${it.rank <= 3 && it.points > 0 ? 'rank-' + it.rank : ''}">${it.rank}</span>${isStaff() ? html`<a class="grow" href="#/student/${it.student_id}"><b>${it.name}</b><div class="tiny muted">${it.class_name}</div></a>` : html`<div class="grow"><b>${it.name}${me ? ' (أنت)' : ''}</b><div class="tiny muted">${it.class_name}</div></div>`}
    ${it.move ? html`<span class="small ${it.move > 0 ? 'up' : 'down'}" title="التغير عن الأسبوع الماضي">${icon(it.move > 0 ? 'arrowup' : 'arrowdown')} ${Math.abs(it.move)}</span>` : ''}<span class="chip gold num">${fnum(it.points)} نقطة</span></div>`;
  const star = isStaff() && can('certificates') && top.length && (LB.period === 'week' || LB.period === 'month') ? html`<button class="btn gold" data-act="lb-star">${icon('award')} شهادة ${LB.period === 'month' ? 'نجم الشهر' : 'نجم الأسبوع'} للأول</button>` : '';
  return html`${pageHead('لوحة المتميزين', star)}
  <div class="card" style="margin-bottom:14px"><div class="row"><div class="seg">${[['today', 'اليوم'], ['week', 'الأسبوع'], ['month', 'الشهر'], ['all', 'الإجمالي']].map(([k, v]) => html`<button data-act="lb-period" data-v="${k}" class="${LB.period === k ? 'on' : ''}">${v}</button>`)}</div>
    <div class="seg"><button data-act="lb-scope" data-v="class" class="${LB.scope === 'class' ? 'on' : ''}">الفصل</button><button data-act="lb-scope" data-v="school" class="${LB.scope === 'school' ? 'on' : ''}">المدرسة</button></div>
    ${isStaff() && LB.scope === 'class' ? html`<select data-change="lb-class" style="width:auto">${S.classes.map(c => html`<option value="${c.id}" ${c.id === LB.cid ? 'selected' : ''}>${c.name}</option>`)}</select>` : ''}
    <span class="tiny muted">${d.period === 'all' ? 'منذ البداية' : 'من ' + fmtDs(d.from) + ' إلى ' + fmtDs(d.to)} · ${d.total} طالب</span></div></div>
  ${podium.length ? html`<div class="podium">${[1, 0, 2].map(i => podium[i] ? html`<div class="pod ${i === 0 ? 'p1' : ''}"><div class="medal">${MEDAL[i]}</div><span class="avatar" style="margin:4px auto">${initial(podium[i].name)}</span><b>${podium[i].name}</b><div class="tiny muted">${podium[i].class_name}</div><div class="pts num">${fnum(podium[i].points)}</div></div>` : html`<div></div>`)}</div>` : ''}
  <div class="card">${items.length ? items.map(it => row(it, it.student_id === meId)) : emptyState('لا يوجد طلاب', 'users')}${d.me && !items.some(i => i.student_id === d.me.student_id) ? html`<div class="center muted">⋯</div>${row(d.me, true)}` : ''}
  ${S.me.role === 'student' && d.total > 10 ? html`<div class="tiny muted center">تُعرض العشرة الأوائل وترتيبك</div>` : ''}</div>`;
}
ACT['lb-period'] = el => { LB.period = el.dataset.v; refreshLB(); };
ACT['lb-scope'] = el => { LB.scope = el.dataset.v; refreshLB(); };
CHG['lb-class'] = el => { LB.cid = +el.value; refreshLB(); };
ACT['lb-star'] = () => { const t = LB.data.items.find(x => x.points > 0); openCertModal({ student: { id: t.student_id, name: t.name }, kind: LB.period === 'month' ? 'monthly_star' : 'weekly_star' }); };

// ---------- الشهادات (للمعلم والمشرف) ----------
const CE = { cid: '', list: [] };
route('/certs', async () => {
  if (S.me.role === 'student') { location.hash = '#/me/certs'; return null; }
  await loadCE(); return certsView();
});
async function loadCE() { CE.list = (await GET('/api/certificates?' + qs({ class_id: CE.cid }))).certificates; }
function certsView() {
  return html`${pageHead('الشهادات التحفيزية', can('certificates') ? html`<button class="btn gold" data-act="ce-new">${icon('award')} إصدار شهادة</button>` : '')}
  <div class="card"><div class="row" style="margin-bottom:12px">${classSelect('cec', CE.cid, 'data-change="ce-class"', true)}<span class="chip gray">${CE.list.length} شهادة</span></div>
  ${CE.list.length ? html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>التاريخ</th><th>الطالب</th><th>الشهادة</th><th class="hide-m">أصدرها</th><th></th></tr></thead><tbody>${CE.list.map(c => html`<tr><td class="nowrap">${fmtDs(c.date)}</td><td><a href="#/student/${c.student_id}"><b>${c.student_name}</b></a><div class="tiny muted">${c.class_name}</div></td><td>${c.title}</td><td class="hide-m">${c.issued_by}</td>
    <td><div class="row" style="flex-wrap:nowrap;gap:4px"><button class="btn sm gold" data-act="cert-print" data-id="${c.id}" data-sid="${c.student_id}">${icon('print')} طباعة</button>${can('certificates') ? html`<button class="btn sm danger iconbtn" data-act="cert-del" data-id="${c.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div></td></tr>`)}</tbody></table></div>` : emptyState('لم تُصدر شهادات بعد', 'award')}</div>`;
}
CHG['ce-class'] = async el => { CE.cid = el.value; try { await loadCE(); setView(certsView()); } catch (e) { errToast(e); } };
ACT['ce-new'] = () => openCertModal({});

// ---------- التقارير ----------
const R = { cid: '', from: null, to: null, tab: 'class', data: null };
route('/reports', async () => {
  if (!can('reports')) return html`<div class="card"><div class="err">ليست لديك صلاحية الاطلاع على التقارير.</div></div>`;
  R.from = R.from || monthStartS(todayS()); R.to = R.to || todayS();
  await loadReport(); return reportView();
});
async function loadReport() { R.data = await GET((R.tab === 'class' ? '/api/reports/class?' : '/api/reports/teachers?') + qs({ class_id: R.tab === 'class' ? R.cid : '', from: R.from, to: R.to })); }
async function refreshReport() { try { await loadReport(); setView(reportView()); } catch (e) { errToast(e); } }
function sumRows(rows, k) { return rows.reduce((a, r) => a + (r[k] || 0), 0); }
function reportTable() {
  const rows = R.data.rows;
  if (R.tab === 'teachers') return rows.length ? html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>الاسم</th><th>الدور</th><th>الفصول</th><th>الطلاب</th><th>الإنجازات المسجلة</th><th>الأوجه</th><th>الواجبات</th><th>تحضير</th><th>نقاط يدوية</th><th>آخر دخول</th></tr></thead><tbody>${rows.map(r => html`<tr><td><b>${r.name}</b>${r.active ? '' : html` <span class="chip gray">موقوف</span>`}</td><td>${r.role === 'admin' ? 'مشرف' : 'معلم'}</td><td>${r.classes.join('، ') || '—'}</td><td class="num">${r.students}</td><td class="num">${r.records}</td><td class="num">${fnum(r.pages)}</td><td class="num">${r.assignments}</td><td class="num">${r.attendance_marks}</td><td class="num">${r.manual_points}</td><td class="small">${r.last_login ? relDay(r.last_login.slice(0, 10)) : 'لم يدخل'}</td></tr>`)}</tbody></table></div>` : emptyState('لا توجد بيانات');
  if (!rows.length) return emptyState('لا يوجد طلاب في النطاق المحدد', 'users');
  const hw = r => r.hw_total ? `${r.hw_done}/${r.hw_total}` : '—';
  return html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>الطالب</th><th class="hide-m">الفصل</th><th>حفظ</th><th>مراجعة</th><th>تلاوة</th><th>إنجازات</th><th>التقدير</th><th>حضور</th><th>تأخر</th><th>غياب</th><th>الواجبات</th><th>نقاط الفترة</th><th>المجموع</th></tr></thead>
  <tbody>${rows.map(r => html`<tr><td><a href="#/student/${r.id}"><b>${r.name}</b></a></td><td class="hide-m">${r.class_name}</td><td class="num">${fnum(r.hifz)}</td><td class="num">${fnum(r.muraja)}</td><td class="num">${fnum(r.tilawa)}</td><td class="num">${r.records}</td><td>${avgLabel(r.avg_rating)}</td><td class="num">${r.present}</td><td class="num">${r.late}</td><td class="num">${r.absent}</td><td class="num">${hw(r)}</td><td class="num"><b>${r.points}</b></td><td class="num">${r.total_points}</td></tr>`)}
  <tr style="background:var(--gold-50);font-weight:800"><td>المجموع (${rows.length})</td><td class="hide-m"></td><td class="num">${fnum(sumRows(rows, 'hifz'))}</td><td class="num">${fnum(sumRows(rows, 'muraja'))}</td><td class="num">${fnum(sumRows(rows, 'tilawa'))}</td><td class="num">${sumRows(rows, 'records')}</td><td></td><td class="num">${sumRows(rows, 'present')}</td><td class="num">${sumRows(rows, 'late')}</td><td class="num">${sumRows(rows, 'absent')}</td><td class="num">${sumRows(rows, 'hw_done')}/${sumRows(rows, 'hw_total')}</td><td class="num">${sumRows(rows, 'points')}</td><td class="num">${sumRows(rows, 'total_points')}</td></tr></tbody></table></div>`;
}
function reportView() {
  const t = todayS();
  return html`${pageHead('التقارير', html`<button class="btn sec" data-act="rp-print">${icon('print')} طباعة / PDF</button><button class="btn sec" data-act="rp-csv">${icon('download')} تنزيل Excel (CSV)</button>`)}
  ${S.me.role === 'admin' ? html`<div class="seg" style="margin-bottom:12px"><button data-act="rp-tab" data-v="class" class="${R.tab === 'class' ? 'on' : ''}">تقرير الطلاب</button><button data-act="rp-tab" data-v="teachers" class="${R.tab === 'teachers' ? 'on' : ''}">أداء المعلمين</button></div>` : ''}
  <div class="card"><div class="row" style="margin-bottom:12px">${R.tab === 'class' ? classSelect('rpc', R.cid, 'data-change="rp-class"', true) : ''}
    <label class="small">من <input type="date" value="${R.from}" data-change="rp-from" style="width:auto"></label><label class="small">إلى <input type="date" value="${R.to}" data-change="rp-to" style="width:auto"></label>
    <div class="seg"><button data-act="rp-preset" data-v="week">هذا الأسبوع</button><button data-act="rp-preset" data-v="month">هذا الشهر</button><button data-act="rp-preset" data-v="30">30 يومًا</button></div></div>
  <div id="rp-body">${reportTable()}</div></div>`;
}
CHG['rp-class'] = el => { R.cid = el.value; refreshReport(); };
CHG['rp-from'] = el => { if (el.value) { R.from = el.value; refreshReport(); } };
CHG['rp-to'] = el => { if (el.value) { R.to = el.value; refreshReport(); } };
ACT['rp-tab'] = el => { R.tab = el.dataset.v; refreshReport(); };
ACT['rp-preset'] = el => { const t = todayS(), v = el.dataset.v; R.to = t; R.from = v === 'week' ? weekStartS(t) : v === 'month' ? monthStartS(t) : addDaysL(t, -29); refreshReport(); };
const rpTitle = () => `${R.tab === 'class' ? 'تقرير الطلاب' : 'تقرير أداء المعلمين'} — من ${fmtD(R.from)} إلى ${fmtD(R.to)}`;
ACT['rp-print'] = () => printHTML(html`<div class="rep-title"><h1>${S.cfg.school_name} — ${S.cfg.app_name}</h1><h2>${rpTitle()}</h2>${R.cid ? html`<div class="muted">${(S.classes.find(c => c.id === +R.cid) || {}).name}</div>` : ''}</div>${reportTable()}`, 'landscape');
ACT['rp-csv'] = () => {
  const rows = R.data.rows;
  if (R.tab === 'class') downloadCSV(`تقرير-الطلاب-${R.from}-${R.to}.csv`, [['الطالب', 'الفصل', 'حفظ (وجه)', 'مراجعة (وجه)', 'تلاوة (وجه)', 'عدد الإنجازات', 'متوسط التقدير', 'حضور', 'تأخر', 'غياب', 'استئذان', 'واجبات منجزة', 'واجبات إجمالي', 'نقاط الفترة', 'مجموع النقاط'], ...rows.map(r => [r.name, r.class_name, r.hifz, r.muraja, r.tilawa, r.records, r.avg_rating ?? '', r.present, r.late, r.absent, r.excused, r.hw_done, r.hw_total, r.points, r.total_points])]);
  else downloadCSV(`تقرير-المعلمين-${R.from}-${R.to}.csv`, [['الاسم', 'الدور', 'الفصول', 'الطلاب', 'الإنجازات', 'الأوجه', 'الواجبات', 'التحضير', 'نقاط يدوية', 'آخر دخول'], ...rows.map(r => [r.name, r.role === 'admin' ? 'مشرف' : 'معلم', r.classes.join(' - '), r.students, r.records, r.pages, r.assignments, r.attendance_marks, r.manual_points, r.last_login || ''])]);
};

// ---------- المعلمون (المشرف) ----------
const TC = { list: [], perms: {} };
route('/teachers', async () => { await loadTeachers(); return teachersView(); });
async function loadTeachers() { const r = await GET('/api/teachers'); TC.list = r.teachers; TC.perms = r.perms; }
const className = id => (S.classes.find(c => c.id === id) || {}).name || '';
function teachersView() {
  return html`${pageHead('المعلمون والمشرفون', html`<button class="btn" data-act="tc-new">${icon('plus')} إضافة معلم</button>`)}
  <div class="card">${TC.list.length ? html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>الاسم</th><th>الدور</th><th>الفصول</th><th class="hide-m">الصلاحيات</th><th class="hide-m">آخر دخول</th><th></th></tr></thead><tbody>${TC.list.map(t => html`<tr><td><b>${t.name}</b>${t.active ? '' : html` <span class="chip red">موقوف</span>`}</td><td>${t.role === 'admin' ? html`<span class="chip gold">مشرف عام</span>` : html`<span class="chip">معلم</span>`}</td>
    <td>${t.role === 'admin' ? 'جميع الفصول' : t.class_ids.length ? t.class_ids.map(className).join('، ') : html`<span class="muted">لم يُسنَد فصل</span>`}</td><td class="hide-m small">${t.role === 'admin' ? 'كاملة' : t.permissions.length + ' من ' + Object.keys(TC.perms).length}</td><td class="hide-m small">${t.last_login ? relDay(t.last_login.slice(0, 10)) : 'لم يدخل بعد'}</td>
    <td><div class="row" style="flex-wrap:nowrap;gap:4px"><button class="btn sm sec iconbtn" data-act="tc-edit" data-id="${t.id}" aria-label="تعديل" title="تعديل">${icon('edit')}</button><button class="btn sm sec iconbtn" data-act="tc-reset" data-id="${t.id}" aria-label="كود جديد" title="كود دخول جديد">${icon('key')}</button><button class="btn sm danger iconbtn" data-act="tc-del" data-id="${t.id}" aria-label="حذف" title="حذف">${icon('trash')}</button></div></td></tr>`)}</tbody></table></div>` : emptyState('لا يوجد معلمون')}</div>
  <p class="hint">الكود يُعرض مرة واحدة عند الإنشاء أو إعادة التوليد، ويُخزَّن مُشفَّرًا. لا يرى المعلم إلا الفصول المسندة إليه.</p>`;
}
function openTeacherModal(t) {
  openModal({
    title: t ? 'تعديل حساب' : 'إضافة معلم', wide: true, body: html`<form data-form="teacher" data-id="${t ? t.id : ''}">
    <div class="cols2"><div class="field"><label class="f">الاسم</label><input name="name" type="text" required minlength="2" maxlength="80" value="${t ? t.name : ''}" placeholder="الأستاذ …"></div>
    <div class="field"><label class="f">الدور</label><select name="role"><option value="teacher" ${!t || t.role === 'teacher' ? 'selected' : ''}>معلم حلقة</option><option value="admin" ${t && t.role === 'admin' ? 'selected' : ''}>مشرف عام (صلاحيات كاملة)</option></select></div></div>
    <div class="field"><label class="f">الفصول التي يشرف عليها</label><div class="chips">${S.classes.map(c => html`<label class="chip" style="cursor:pointer"><input type="checkbox" name="class_ids[]" value="${c.id}" ${t && t.class_ids.includes(c.id) ? 'checked' : ''}> ${c.name}</label>`)}</div></div>
    <div class="field"><label class="f">الصلاحيات (للمعلم فقط)</label>${Object.entries(TC.perms).map(([k, v]) => html`<label class="small row" style="gap:8px;margin:3px 0"><input type="checkbox" name="permissions[]" value="${k}" ${(t ? t.permissions.includes(k) : true) ? 'checked' : ''}> ${v}</label>`)}</div>
    ${t ? html`<label class="small row" style="gap:8px"><input type="checkbox" name="active" ${t.active ? 'checked' : ''}> الحساب فعّال (أزل العلامة لإيقاف دخوله)</label>` : html`<div class="field"><label class="f">كود الدخول (اتركه فارغًا لتوليد كود عشوائي آمن)</label><input name="code" type="text" class="ltr" maxlength="20" autocomplete="off" placeholder="اختياري: 6–20 حرفًا/رقمًا"></div>`}
    <div class="err" hidden role="alert"></div><div class="row"><button class="btn">${t ? 'حفظ' : 'إنشاء الحساب'}</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
  });
}
ACT['tc-new'] = () => openTeacherModal(null);
ACT['tc-edit'] = el => openTeacherModal(TC.list.find(t => t.id === +el.dataset.id));
FORM.teacher = async f => {
  const err = $('.err', f); err.hidden = true; const id = f.dataset.id, o = formObj(f);
  const body = { name: o.name, role: o.role, class_ids: (o.class_ids || []).map(Number), permissions: o.permissions || [] };
  if (id) body.active = !!o.active; else if (o.code) body.code = o.code;
  await busy($('.btn', f), async () => {
    try {
      const r = id ? await PUT('/api/teachers/' + id, body) : await POST('/api/teachers', body);
      ACT['close-modal'](); await loadTeachers(); setView(teachersView());
      if (!id) showCode({ title: 'تم إنشاء الحساب', name: body.name, code: r.code, note: 'سلّم هذا الكود للمعلم ليدخل به.' }); else toast('تم حفظ التعديلات');
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};
ACT['tc-reset'] = async el => {
  const t = TC.list.find(x => x.id === +el.dataset.id);
  if (!await confirmBox(`توليد كود جديد لـ«${t.name}»؟ سيتوقف كوده القديم وتنتهي جلساته الحالية.`, { ok: 'توليد كود جديد' })) return;
  try { const r = await POST(`/api/teachers/${t.id}/reset-code`); showCode({ title: 'كود جديد', name: t.name, code: r.code }); } catch (e) { errToast(e); }
};
ACT['tc-del'] = async el => {
  const t = TC.list.find(x => x.id === +el.dataset.id);
  if (!await confirmBox(`حذف حساب «${t.name}» نهائيًا؟ تبقى إنجازات الطلاب التي سجلها محفوظة.`, { danger: true, ok: 'حذف الحساب' })) return;
  try { await DEL('/api/teachers/' + t.id); toast('تم حذف الحساب'); await loadTeachers(); setView(teachersView()); } catch (e) { errToast(e); }
};

// ---------- الفصول (المشرف) ----------
route('/classes', async () => classesView((await GET('/api/classes')).classes));
function classesView(list) {
  return html`${pageHead('الفصول', html`<button class="btn" data-act="cl-new">${icon('plus')} إضافة فصل</button>`)}
  <div class="grid auto">${list.map(c => html`<div class="card"><div class="row between"><h2 style="margin:0">${c.name}</h2><span class="chip">${c.students} طالب</span></div>
    <div class="small muted" style="margin:8px 0">المعلمون: ${c.teachers.length ? c.teachers.map(t => t.name).join('، ') : 'لم يُسنَد معلم بعد'}</div>
    <div class="row"><a class="btn sm" href="#/students" data-act="open-students" data-cid="${c.id}">الطلاب</a><button class="btn sm sec" data-act="cl-edit" data-id="${c.id}" data-name="${c.name}">${icon('edit')} إعادة تسمية</button><button class="btn sm danger" data-act="cl-del" data-id="${c.id}" data-name="${c.name}" data-n="${c.students}">${icon('trash')}</button></div></div>`)}</div>
  <p class="hint">لإضافة معلم لفصل: من صفحة «المعلمون» اختر الفصول المسندة إليه. لنقل طالب بين الفصول: من «الطلاب» ← تعديل.</p>`;
}
function classModal(c) {
  openModal({ title: c ? 'إعادة تسمية الفصل' : 'إضافة فصل جديد', body: html`<form data-form="class" data-id="${c ? c.id : ''}"><div class="field"><label class="f">اسم الفصل</label><input name="name" type="text" required minlength="2" maxlength="60" value="${c ? c.name : ''}"></div><div class="err" hidden role="alert"></div><div class="row"><button class="btn">حفظ</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>` });
}
ACT['cl-new'] = () => classModal(null);
ACT['cl-edit'] = el => classModal({ id: el.dataset.id, name: el.dataset.name });
FORM.class = async f => {
  const err = $('.err', f); err.hidden = true;
  await busy($('.btn', f), async () => {
    try { f.dataset.id ? await PUT('/api/classes/' + f.dataset.id, { name: f.name.value }) : await POST('/api/classes', { name: f.name.value }); ACT['close-modal'](); await App.loadMe(); toast('تم الحفظ'); App.render(); }
    catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};
ACT['cl-del'] = async el => {
  if (+el.dataset.n > 0) { toast('الفصل فيه طلاب؛ انقلهم إلى فصل آخر أولًا', true); return; }
  if (!await confirmBox(`حذف فصل «${el.dataset.name}»؟`, { danger: true, ok: 'حذف' })) return;
  try { await DEL('/api/classes/' + el.dataset.id); await App.loadMe(); toast('تم الحذف'); App.render(); } catch (e) { errToast(e); }
};

// ---------- الإعدادات (المشرف) ----------
route('/settings', async () => settingsView(await GET('/api/settings')));
function settingsView(s) {
  const pr = s.points_rates, rf = s.rating_factors, pa = s.points_attendance;
  return html`${pageHead('إعدادات التطبيق')}<div class="stack">
  <form class="card" data-form="set-general"><h3>بيانات المدرسة والتطبيق</h3><div class="cols3"><div class="field"><label class="f">اسم المدرسة</label><input name="school_name" type="text" required maxlength="80" value="${s.school_name}"></div>
    <div class="field"><label class="f">اسم التطبيق</label><input name="app_name" type="text" required maxlength="40" value="${s.app_name}"></div><div class="field"><label class="f">اسم المشرف (على الشهادات)</label><input name="supervisor_name" type="text" required maxlength="80" value="${s.supervisor_name}"></div></div>
    <div class="cols2"><div class="field"><label class="f">فرق التوقيت عن UTC (الرياض = 3)</label><input name="tz_offset" type="number" min="-12" max="14" value="${s.tz_offset}"></div>
    <div class="field"><label class="f">أيام العطلة الأسبوعية (لا تقطع سلسلة الأيام المتتالية)</label><div class="chips">${WEEKDAYS.map((d, i) => html`<label class="chip" style="cursor:pointer"><input type="checkbox" name="wd[]" value="${i}" ${s.weekend_days.includes(i) ? 'checked' : ''}> ${d}</label>`)}</div></div></div>
    <div class="err" hidden role="alert"></div><button class="btn">حفظ</button></form>
  <form class="card" data-form="set-points"><h3>نظام النقاط</h3><p class="hint" style="margin-top:0">نقاط الإنجاز = عدد الأوجه × نقاط الوجه × معامل التقدير (مع تقريب). تُحتسب النقاط الجديدة بالقيم الحالية، ولا تتغير نقاط الإنجازات القديمة إلا إن عُدِّلت.</p>
    <div class="cols3">${Object.entries(TYPE).map(([k, v]) => html`<div class="field"><label class="f">نقاط وجه ${v}</label><input name="r_${k}" type="number" min="0" max="1000" value="${pr[k]}" required></div>`)}</div>
    <div class="cols3" style="grid-template-columns:repeat(5,1fr)">${[5, 4, 3, 2, 1].map(k => html`<div class="field"><label class="f">معامل «${RATING[k]}»</label><input name="f_${k}" type="number" step="0.05" min="0" max="3" value="${rf[k]}" required></div>`)}</div>
    <div class="cols3" style="grid-template-columns:repeat(5,1fr)">${[['present', 'حضور'], ['late', 'تأخر'], ['absent', 'غياب'], ['excused', 'استئذان']].map(([k, v]) => html`<div class="field"><label class="f">نقاط ${v}</label><input name="a_${k}" type="number" min="-100" max="1000" value="${pa[k]}" required></div>`)}<div class="field"><label class="f">مكافأة إتمام الواجب</label><input name="hw" type="number" min="0" max="1000" value="${s.points_homework_bonus}" required></div></div>
    <div class="field"><label class="f">المستويات (سطر لكل مستوى: الاسم | النقاط المطلوبة — يبدأ الأول من 0)</label><textarea name="levels" rows="6">${s.levels.map(l => l.name + ' | ' + l.at).join('\n')}</textarea></div>
    <div class="err" hidden role="alert"></div><button class="btn">حفظ النقاط والمستويات</button></form>
  <div class="card"><h3>النسخ الاحتياطي والأمان</h3><p class="small muted" style="margin-top:0">يحفظ الخادم نسخة احتياطية تلقائية يوميًا في مجلد <span class="ltr">data/backups</span> (آخر 30 يومًا). يمكنك تنزيل نسخة الآن وحفظها خارج الخادم.</p>
    <div class="row"><a class="btn" href="/api/admin/backup" download>${icon('download')} تنزيل نسخة احتياطية</a><button class="btn sec" data-act="my-account">${icon('key')} تغيير كود دخولي</button><button class="btn sec" data-act="show-activity">${icon('clock')} سجل النشاط</button></div></div></div>`;
}
FORM['set-general'] = async f => {
  const err = $('.err', f); err.hidden = true; const o = formObj(f);
  await busy($('.btn', f), async () => {
    try { await PUT('/api/settings', { school_name: o.school_name, app_name: o.app_name, supervisor_name: o.supervisor_name, tz_offset: +o.tz_offset, weekend_days: (o.wd || []).map(Number) }); await App.loadMe(); App.showApp(); toast('تم حفظ الإعدادات'); }
    catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};
FORM['set-points'] = async f => {
  const err = $('.err', f); err.hidden = true;
  const levels = f.levels.value.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [n, a] = l.split('|'); return { name: (n || '').trim(), at: parseInt((a || '').trim(), 10) }; });
  if (levels.some(l => !l.name || isNaN(l.at))) { err.textContent = 'صيغة المستويات: الاسم | النقاط (سطر لكل مستوى)'; err.hidden = false; return; }
  const body = { points_rates: { hifz: +f.r_hifz.value, muraja: +f.r_muraja.value, tilawa: +f.r_tilawa.value }, rating_factors: Object.fromEntries([5, 4, 3, 2, 1].map(k => [k, +f['f_' + k].value])),
    points_attendance: { present: +f.a_present.value, late: +f.a_late.value, absent: +f.a_absent.value, excused: +f.a_excused.value }, points_homework_bonus: +f.hw.value, levels };
  await busy($('.btn', f), async () => { try { await PUT('/api/settings', body); await App.loadMe(); toast('تم حفظ نظام النقاط'); } catch (e) { err.textContent = e.message; err.hidden = false; } });
};
ACT['show-activity'] = async () => {
  try {
    const r = await GET('/api/admin/activity');
    openModal({ title: 'سجل النشاط (آخر 200 عملية)', wide: true, body: html`<div class="tbl-wrap" style="max-height:60vh"><table class="tbl"><tbody>${r.activity.map(a => html`<tr><td class="nowrap tiny">${new Date(a.ts).toLocaleString("ar-SA-u-ca-gregory-nu-latn")}</td><td class="small">${a.actor}</td><td><b>${a.action}</b><div class="tiny muted">${a.detail}</div></td></tr>`)}</tbody></table></div>` });
  } catch (e) { errToast(e); }
};
