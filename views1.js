'use strict';
/* الإطار العام، الدخول، الرئيسية، الحلقة اليومية، نوافذ الإنجاز والواجب */

const ACT = {}, FORM = {}, CHG = {}, ROUTES = [];
function route(pattern, fn) { ROUTES.push([new RegExp('^' + pattern.replace(/:(\w+)/g, '(?<$1>[^/]+)') + '$'), fn]); }
const setView = h => { const v = $('#view'); if (v) v.innerHTML = val(h); };
const store = { get(k, d) { try { const v = localStorage.getItem('taahado_' + k); return v == null ? d : v; } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem('taahado_' + k, v); } catch (e) { /* تجاهل */ } } };
const classSelect = (name, selected, extra = '', all = false) => html`<select name="${name}" ${raw(extra)}>${all ? raw('<option value="">كل الفصول</option>') : ''}${S.classes.map(c => html`<option value="${c.id}" ${+selected === c.id ? 'selected' : ''}>${c.name}</option>`)}</select>`;
const pageHead = (title, actions = '') => html`<div class="page-head"><h1>${title}</h1><div class="row">${actions}</div></div>`;

const App = {
  async boot() {
    try { const pub = await GET('/api/public'); App.pub = pub; document.title = pub.app_name + ' — ' + pub.school_name; } catch (e) { App.pub = { app_name: 'تعاهدوا', school_name: '' }; }
    try { await App.loadMe(); App.showApp(); } catch (e) { App.showLogin(); }
  },
  async loadMe() {
    const me = await GET('/api/me'); S.me = me; S.cfg = me.config;
    S.classes = me.role === 'student' ? [{ id: me.class_id, name: me.class_name }] : me.classes;
    if (!S.quran) S.quran = (await GET('/api/quran')).surahs;
    document.title = S.cfg.app_name + ' — ' + S.cfg.school_name;
  },
  showLogin(msg) {
    const p = App.pub || { app_name: 'تعاهدوا', school_name: '' };
    $('#root').innerHTML = `<div class="login-wrap"><form class="login" data-form="login" autocomplete="off">
      <div class="logo">${LOGO}</div><h1>${esc(p.app_name)}</h1><div class="school">${esc(p.school_name)} · حلقات القرآن الكريم</div>
      <div class="hadith">«تَعَاهَدُوا هَذَا الْقُرْآنَ، فَوَالَّذِي نَفْسِي بِيَدِهِ لَهُوَ أَشَدُّ تَفَلُّتًا مِنَ الْإِبِلِ فِي عُقُلِهَا»<small>متفق عليه</small></div>
      <div class="field"><label class="f" for="code">كود الدخول</label><input id="code" name="code" type="text" inputmode="text" autocapitalize="characters" autocorrect="off" spellcheck="false" maxlength="24" placeholder="مثال: AB12-CD34" required></div>
      <div class="err" id="login-err" ${msg ? '' : 'hidden'} role="alert">${esc(msg || '')}</div>
      <button class="btn block" style="margin-top:12px;min-height:50px;font-size:1.1rem">دخول</button>
      <p class="hint" style="margin-top:14px">أدخل الكود الذي سلّمه لك المشرف أو معلم الحلقة. إن نسيته فاطلب كودًا جديدًا منهم.</p></form></div>`;
    const i = $('#code'); if (i) i.focus();
    location.hash = '#/login';
  },
  showApp() {
    const r = S.me.role;
    const items = App.navItems();
    const link = (it, cls) => `<a href="${it[0]}" data-nav="${it[0]}" class="${cls || ''}">${icon(it[1])}<span>${esc(it[2])}</span></a>`;
    const primary = r === 'student' ? items : items.filter(i => ['#/home', '#/halaqa', '#/students', '#/leaderboard'].includes(i[0]));
    const more = r === 'student' ? [] : items.filter(i => !primary.includes(i));
    $('#root').innerHTML = `<div class="app">
      <aside class="side"><div class="brand">${LOGO}<div><b>${esc(S.cfg.app_name)}</b><span>${esc(S.cfg.school_name)}</span></div></div>
        <nav class="nav" aria-label="القائمة الرئيسية">${items.map(i => link(i)).join('')}</nav></aside>
      <div class="main"><header class="top"><div class="grow"><div class="title" id="page-title">${esc(S.cfg.app_name)}</div><div class="date">${esc(dayName(todayS()))} ${esc(fmtD(todayS()))} · ${esc(fmtH(todayS()))}</div></div>
        <div class="userchip" id="userchip" tabindex="0" role="button" aria-haspopup="true"><span class="avatar">${esc(initial(S.me.name))}</span><span class="hide-m">${esc(S.me.name)}</span></div></header>
        <main id="view"></main></div>
      <nav class="tabbar" aria-label="التنقل">${primary.map(i => link(i)).join('')}${more.length ? `<button data-act="more" aria-label="المزيد">${icon('grid')}<span>المزيد</span></button>` : ''}</nav></div>`;
    App.more = more;
    App.render();
  },
  navItems() {
    const r = S.me.role;
    if (r === 'student') return [['#/me', 'home', 'الرئيسية'], ['#/me/assignments', 'clipboard', 'واجباتي'], ['#/me/records', 'book', 'سجلي'], ['#/leaderboard', 'trophy', 'الترتيب'], ['#/me/certs', 'award', 'شهاداتي']];
    const it = [['#/home', 'home', 'الرئيسية'], ['#/halaqa', 'mosque', 'حلقة اليوم'], ['#/students', 'users', 'الطلاب'], ['#/homework', 'clipboard', 'الواجبات'], ['#/leaderboard', 'trophy', 'الترتيب'], ['#/certs', 'award', 'الشهادات']];
    if (can('reports')) it.push(['#/reports', 'chart', 'التقارير']);
    if (r === 'admin') it.push(['#/teachers', 'shield', 'المعلمون'], ['#/classes', 'grid', 'الفصول'], ['#/settings', 'settings', 'الإعدادات']);
    return it;
  },
  token: 0,
  async render() {
    if (!S.me) return;
    const h = location.hash.replace(/^#/, '') || (S.me.role === 'student' ? '/me' : '/home');
    if (h === '/login') { location.hash = S.me.role === 'student' ? '#/me' : '#/home'; return; }
    const tk = ++App.token;
    $$('[data-nav]').forEach(a => { const t = a.dataset.nav.slice(1); a.classList.toggle('on', h === t || (t !== '/home' && t !== '/me' && h.startsWith(t + '/')) || (t === '/students' && h.startsWith('/student/')) || (t === '/me' && h === '/me')); });
    const v = $('#view'); if (!v) return;
    v.innerHTML = val(spinner());
    for (const [rx, fn] of ROUTES) {
      const m = rx.exec(h); if (!m) continue;
      try { const out = await fn(m.groups || {}); if (tk === App.token && out != null) setView(out); }
      catch (e) { if (tk === App.token) v.innerHTML = val(html`<div class="card"><div class="err">${e.message || 'حدث خطأ'}</div><p><button class="btn sec" data-act="reload">إعادة المحاولة</button></p></div>`); }
      const a = $('.nav a.on'); $('#page-title') && ($('#page-title').textContent = a ? a.textContent : S.cfg.app_name);
      window.scrollTo(0, 0);
      return;
    }
    v.innerHTML = val(html`<div class="card">${emptyState('الصفحة غير موجودة')}</div>`);
  },
  home() { return S.me.role === 'student' ? '#/me' : '#/home'; },
};

// ---------- الدخول والخروج وقائمة المستخدم ----------
FORM.login = async f => {
  const btn = $('button', f), err = $('#login-err');
  err.hidden = true;
  await busy(btn, async () => {
    try { await POST('/api/login', { code: f.code.value }); await App.loadMe(); location.hash = S.me.role === 'student' ? '#/me' : '#/home'; App.showApp(); }
    catch (e) { err.textContent = e.message; err.hidden = false; f.code.select(); }
  });
};
ACT.logout = async () => { try { await POST('/api/logout'); } catch (e) { /* تجاهل */ } S.me = null; App.showLogin(); };
ACT.reload = () => App.render();
ACT.more = () => {
  const m = openModal({ title: 'المزيد', body: html`<div class="grid g2 keep">${App.more.map(i => html`<a class="btn sec" href="${i[0]}" data-act="close-modal">${icon(i[1])} ${i[2]}</a>`)}</div>` });
};
ACT['close-modal'] = () => { while (modals.length) modals[modals.length - 1].close(); };
function toggleMenu() {
  const old = $('.menu'); if (old) { old.remove(); return; }
  const m = document.createElement('div'); m.className = 'menu';
  m.innerHTML = `${S.me.role !== 'student' ? `<button data-act="my-account">${val(icon('key'))} حسابي وكود الدخول</button>` : ''}<button data-act="logout">${val(icon('logout'))} تسجيل الخروج</button>`;
  document.body.appendChild(m);
}
document.addEventListener('click', e => { const chip = e.target.closest('#userchip'); const menu = e.target.closest('.menu'); if (chip) toggleMenu(); else if (!menu || e.target.closest('.menu button')) { const o = $('.menu'); if (o) o.remove(); } });
ACT['my-account'] = () => {
  const m = openModal({
    title: 'حسابي', body: html`<p><b>${S.me.name}</b> — ${S.me.role === 'admin' ? 'مشرف عام' : 'معلم'}</p>
    <form data-form="change-code"><div class="field"><label class="f">الكود الحالي</label><input name="current_code" type="text" class="ltr" autocomplete="off" required></div>
    <div class="field"><label class="f">الكود الجديد (6 إلى 20 حرفًا أو رقمًا)</label><input name="new_code" type="text" class="ltr" autocomplete="off" required minlength="6" maxlength="20"></div>
    <div class="err" hidden></div><button class="btn">تغيير الكود</button></form>`
  });
};
FORM['change-code'] = async f => {
  const err = $('.err', f); err.hidden = true;
  try { await POST('/api/me/code', { current_code: f.current_code.value, new_code: f.new_code.value }); ACT['close-modal'](); toast('تم تغيير كود الدخول'); }
  catch (e) { err.textContent = e.message; err.hidden = false; }
};

// ---------- الرئيسية (معلم/مشرف) ----------
route('/home', async () => {
  const d = await GET('/api/dashboard');
  const t = d.totals;
  const stat = (ic, n, label, cls = '') => html`<div class="card stat"><div class="ic ${cls}">${icon(ic)}</div><div><b class="num">${fnum(n)}</b><span>${label}</span></div></div>`;
  return html`<div class="stack">
    <div class="card" style="background:linear-gradient(135deg,var(--g50),var(--gold-50))"><h2 style="margin:0">السلام عليكم ورحمة الله، ${S.me.name}</h2>
      <div class="muted">${S.me.role === 'admin' ? 'لوحة المشرف العام — نظرة شاملة على جميع الحلقات' : 'لوحة المعلم — فصولك وطلابك'}</div></div>
    <div class="grid g4">${stat('users', t.students, 'طالبًا في فصولك')}${stat('check', t.present_today, 'حاضرون اليوم', 'blue')}${stat('book', t.records_today, 'إنجازات مسجلة اليوم', 'gold')}${stat('star', t.week_points, 'نقاط هذا الأسبوع')}</div>
    <div><h3>الحلقات</h3>${d.classes.length ? html`<div class="grid auto">${d.classes.map(c => html`<div class="card"><div class="row between"><h3 style="margin:0">${c.name}</h3><span class="chip">${c.students} طالب</span></div>
      <div class="small muted" style="margin:8px 0">الحضور اليوم: <b>${c.present_today}</b> من ${c.students} · الإنجازات: <b>${c.records_today}</b></div>
      ${c.top ? html`<div class="small">نجم الأسبوع: <b>${c.top.name}</b> <span class="chip gold">${c.top.points} نقطة</span></div>` : html`<div class="small muted">لا نقاط هذا الأسبوع بعد</div>`}
      <div class="row" style="margin-top:12px"><a class="btn sm" href="#/halaqa" data-act="open-halaqa" data-cid="${c.id}">${icon('mosque')} فتح الحلقة</a><a class="btn sm sec" href="#/students" data-act="open-students" data-cid="${c.id}">الطلاب</a></div></div>`)}</div>`
      : html`<div class="card">${emptyState(S.me.role === 'admin' ? 'لا توجد فصول بعد.' : 'لم يُسنَد إليك فصل بعد؛ تواصل مع المشرف العام.')}</div>`}</div>
    <div class="grid g2"><div class="card"><h3>${icon('trophy')} نجوم هذا الأسبوع</h3>${d.stars.length ? d.stars.map((s, i) => html`<div class="lb-row"><span class="rank-badge rank-${i + 1}">${i + 1}</span><a class="grow" href="#/student/${s.student_id}"><b>${s.name}</b><div class="tiny muted">${s.class_name}</div></a><span class="chip gold">${s.points}</span></div>`) : emptyState('ستظهر النجوم عند تسجيل أول إنجاز هذا الأسبوع', 'star')}</div>
    <div class="card"><h3>${icon('clock')} يحتاجون متابعة <span class="tiny muted">(بلا إنجاز منذ أسبوع)</span></h3>${d.needs_follow.length ? d.needs_follow.map(s => html`<div class="lb-row"><a class="grow" href="#/student/${s.id}"><b>${s.name}</b><div class="tiny muted">${s.class_name}</div></a><span class="chip ${s.last_record ? 'amber' : 'red'}">${s.last_record ? 'آخر إنجاز ' + relDay(s.last_record) : 'لم يسجل بعد'}</span></div>`) : emptyState('ما شاء الله، الجميع منتظمون', 'check')}</div></div></div>`;
});
ACT['open-halaqa'] = el => store.set('halaqa_class', el.dataset.cid);
ACT['open-students'] = el => store.set('students_class', el.dataset.cid);

// ---------- الحلقة اليومية ----------
const H = { classId: null, date: null, data: null };
route('/halaqa', async () => {
  if (!S.classes.length) return html`<div class="card">${emptyState('لا توجد فصول مسندة إليك')}</div>`;
  const saved = +store.get('halaqa_class', 0);
  H.classId = S.classes.some(c => c.id === saved) ? saved : S.classes[0].id;
  H.date = H.date || todayS();
  await loadHalaqa();
  return halaqaView();
});
async function loadHalaqa() { H.data = await GET('/api/halaqa?' + qs({ class_id: H.classId, date: H.date })); }
async function refreshHalaqa() { try { await loadHalaqa(); setView(halaqaView()); } catch (e) { errToast(e); } }
function halaqaView() {
  const d = H.data, sm = d.summary;
  return html`${pageHead('حلقة اليوم', html`<button class="btn gold" data-act="all-present">${icon('check')} تحضير الجميع حاضرين</button>`)}
  <div class="card" style="margin-bottom:14px"><div class="row">
    <div style="min-width:170px"><label class="f">الفصل</label><select data-change="halaqa-class">${S.classes.map(c => html`<option value="${c.id}" ${c.id === H.classId ? 'selected' : ''}>${c.name}</option>`)}</select></div>
    <div><label class="f">التاريخ</label><div class="row" style="flex-wrap:nowrap"><button class="btn sec iconbtn" data-act="day-prev" aria-label="اليوم السابق">${icon('chevr')}</button><input type="date" value="${H.date}" max="${todayS()}" data-change="halaqa-date" style="width:auto"><button class="btn sec iconbtn" data-act="day-next" aria-label="اليوم التالي" ${H.date >= todayS() ? 'disabled' : ''}>${icon('chevl')}</button></div></div>
    <div class="grow"></div><div class="chips"><span class="chip">حاضر ${sm.present}</span><span class="chip amber">متأخر ${sm.late}</span><span class="chip red">غائب ${sm.absent}</span><span class="chip blue">مستأذن ${sm.excused}</span><span class="chip gray">لم يُحضَّر ${sm.unmarked}</span><span class="chip gold">${sm.records} إنجاز</span></div></div>
    <div class="tiny muted" style="margin-top:6px">${dayName(H.date)} ${fmtD(H.date)} · ${fmtH(H.date)}</div></div>
  ${d.students.length ? html`<div class="stack">${d.students.map(stuCard)}</div>` : html`<div class="card">${emptyState('لا يوجد طلاب في هذا الفصل. أضفهم من صفحة «الطلاب».', 'users')}</div>`}`;
}
function stuCard(s) {
  return html`<div class="card stu-card" id="stu-${s.id}">
    <div class="stu-head"><span class="avatar">${initial(s.name)}</span><a href="#/student/${s.id}"><b>${s.name}</b></a>${s.points_today ? html`<span class="chip gold">${s.points_today > 0 ? '+' : ''}${s.points_today} اليوم</span>` : ''}
      <div class="grow"></div><div class="att" role="group" aria-label="الحضور">${Object.entries(ATT).map(([k, v]) => html`<button data-act="att" data-sid="${s.id}" data-s="${k}" class="${s.attendance === k ? 'on' : ''}" aria-pressed="${s.attendance === k}">${v}</button>`)}</div></div>
    ${s.assignments.map(a => html`<div class="asg ${a.status}">${typeChip(a.type)}<span class="grow">${rangeText(a) || a.notes || 'واجب'}${a.pages ? html` <span class="muted small">(${fnum(a.pages)} وجه)</span>` : ''}${a.overdue ? html` <span class="chip amber">من ${fmtDs(a.date)}</span>` : ''}${a.notes && rangeText(a) ? html`<div class="tiny muted">${a.notes}</div>` : ''}</span>${asgChip(a.status)}
      ${a.status === 'pending' ? html`<button class="btn sm" data-act="rec-asg" data-sid="${s.id}" data-aid="${a.id}">${icon('check')} تسجيل</button><button class="btn sm danger" data-act="asg-missed" data-aid="${a.id}">لم يُنجِز</button>` : ''}
      ${a.status === 'missed' ? html`<button class="btn sm sec" data-act="asg-pending" data-aid="${a.id}">إعادة</button>` : ''}</div>`)}
    ${s.records.map(r => html`<div class="rec">${typeChip(r.type)}<span class="grow">${rangeText(r) || ''} <span class="muted small">· ${fnum(r.pages)} وجه</span>${r.mistakes ? html` <span class="chip red">${r.mistakes} أخطاء</span>` : ''}</span>${ratingChip(r.rating)}${r.completion === 'partial' ? html`<span class="chip amber">جزئي</span>` : ''}<span class="chip gold">+${r.points}</span>
      <button class="btn sm sec iconbtn" data-act="rec-edit" data-sid="${s.id}" data-rid="${r.id}" aria-label="تعديل">${icon('edit')}</button>${can('records_delete') ? html`<button class="btn sm danger iconbtn" data-act="rec-del" data-rid="${r.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div>`)}
    <div class="row"><button class="btn sm" data-act="rec-new" data-sid="${s.id}">${icon('plus')} تسجيل إنجاز</button><button class="btn sm sec" data-act="asg-new" data-sid="${s.id}">${icon('clipboard')} واجب</button></div></div>`;
}
CHG['halaqa-class'] = el => { H.classId = +el.value; store.set('halaqa_class', el.value); refreshHalaqa(); };
CHG['halaqa-date'] = el => { if (el.value && el.value <= todayS()) { H.date = el.value; refreshHalaqa(); } };
ACT['day-prev'] = () => { H.date = addDaysL(H.date, -1); refreshHalaqa(); };
ACT['day-next'] = () => { if (H.date < todayS()) { H.date = addDaysL(H.date, 1); refreshHalaqa(); } };
ACT.att = async el => {
  const sid = +el.dataset.sid, st = el.dataset.s, cur = H.data.students.find(s => s.id === sid).attendance;
  try { await PUT('/api/attendance', { student_id: sid, date: H.date, status: cur === st ? null : st }); await refreshHalaqa(); } catch (e) { errToast(e); }
};
ACT['all-present'] = async () => {
  try { const r = await POST('/api/attendance/bulk', { class_id: H.classId, date: H.date, status: 'present', only_empty: true }); toast(r.updated ? `تم تحضير ${r.updated} طالبًا` : 'الجميع محضَّرون مسبقًا'); await refreshHalaqa(); } catch (e) { errToast(e); }
};
const hStudent = id => H.data.students.find(s => s.id === id);
ACT['rec-new'] = el => openRecordModal({ student: hStudent(+el.dataset.sid), date: H.date, onSaved: refreshHalaqa });
ACT['rec-asg'] = el => { const s = hStudent(+el.dataset.sid); openRecordModal({ student: s, date: H.date, assignment: s.assignments.find(a => a.id === +el.dataset.aid), onSaved: refreshHalaqa }); };
ACT['rec-edit'] = el => { const s = hStudent(+el.dataset.sid); openRecordModal({ student: s, record: s.records.find(r => r.id === +el.dataset.rid), date: H.date, onSaved: refreshHalaqa }); };
ACT['rec-del'] = async el => { if (await confirmBox('حذف هذا الإنجاز؟ ستُخصم نقاطه أيضًا.', { danger: true, ok: 'حذف' })) { try { await DEL('/api/records/' + el.dataset.rid); toast('تم الحذف'); await refreshHalaqa(); } catch (e) { errToast(e); } } };
ACT['asg-new'] = el => openAssignModal({ student: hStudent(+el.dataset.sid), date: H.date, onSaved: refreshHalaqa });
ACT['asg-missed'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'missed' }); await refreshHalaqa(); } catch (e) { errToast(e); } };
ACT['asg-pending'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'pending' }); await refreshHalaqa(); } catch (e) { errToast(e); } };

// ---------- نافذة تسجيل الإنجاز ----------
function ayahFields(prefix, surah, ayah) {
  const mx = surah ? S.quran[surah - 1].ayahs : 286;
  return html`<div class="cols2"><div><label class="f">السورة</label><select name="${prefix}_surah" data-change="surah-change" data-p="${prefix}">${raw(surahOptions(surah))}</select></div>
  <div><label class="f">الآية</label><input name="${prefix}_ayah" type="number" min="1" max="${mx}" value="${ayah || 1}" inputmode="numeric" required></div></div>`;
}
CHG['surah-change'] = el => {
  const f = el.form, p = el.dataset.p, s = +el.value, mx = S.quran[s - 1].ayahs;
  const ay = f[p + '_ayah']; ay.max = mx; if (+ay.value > mx) ay.value = mx;
  if (p === 'from') { if (+f.to_surah.value < s || f.to_surah.dataset.auto !== '0') { f.to_surah.value = s; f.to_ayah.max = mx; if (+f.to_ayah.value < +f.from_ayah.value) f.to_ayah.value = f.from_ayah.value; } }
  else f.to_surah.dataset.auto = '0';
};
function openRecordModal({ student, assignment, record, date, onSaved }) {
  const r = record || assignment || {};
  const type = r.type || 'hifz', editing = !!record;
  const rating = record ? record.rating : 5;
  const m = openModal({
    title: (editing ? 'تعديل إنجاز — ' : 'تسجيل إنجاز — ') + student.name, wide: false,
    body: html`<form data-form="record" data-sid="${student.id}" data-rid="${record ? record.id : ''}" data-aid="${assignment ? assignment.id : (record && record.assignment_id) || ''}">
      ${assignment ? html`<div class="asg" style="margin-bottom:12px">${typeChip(assignment.type)}<span>الواجب: ${rangeText(assignment) || assignment.notes}</span></div>` : ''}
      <div class="field"><label class="f">النوع</label><div class="seg full" role="radiogroup">${Object.entries(TYPE).map(([k, v]) => html`<button type="button" data-act="seg-type" data-v="${k}" class="${k === type ? 'on' : ''}" ${(assignment || (record && record.assignment_id)) && k !== type ? 'disabled' : ''}>${v}</button>`)}</div><input type="hidden" name="type" value="${type}"></div>
      <div class="field"><label class="f">التاريخ</label><input type="date" name="date" value="${record ? record.date : date}" max="${todayS()}" required></div>
      <div class="field"><label class="f" style="color:var(--g700)">من</label>${ayahFields('from', r.from_surah, r.from_ayah)}</div>
      <div class="field"><label class="f" style="color:var(--g700)">إلى</label>${ayahFields('to', r.to_surah, r.to_ayah)}</div>
      <div class="field"><label class="f">المقدار (بالأوجه)</label><div class="row"><input name="pages" type="number" step="0.25" min="0.25" max="604" value="${record ? record.pages : (assignment && assignment.pages) || 1}" inputmode="decimal" style="width:110px" required>
        ${[0.5, 1, 2, 5].map(v => html`<button type="button" class="btn sm sec" data-act="pages-set" data-v="${v}">${v}</button>`)}</div><div class="hint">وجه المصحف = صفحة واحدة (الجزء 20 وجهًا). يُحتسب 0.25 كحد أدنى للتقسيم.</div></div>
      <div class="field"><label class="f">التقدير</label><div class="seg full" role="radiogroup">${[5, 4, 3, 2, 1].map(k => html`<button type="button" data-act="seg-rating" data-v="${k}" class="${k === rating ? 'on' : ''}">${RATING[k]}</button>`)}</div><input type="hidden" name="rating" value="${rating}"></div>
      ${(assignment || (record && record.assignment_id)) ? html`<div class="field"><label class="f">حالة الواجب</label><select name="completion"><option value="done" ${!record || record.completion === 'done' ? 'selected' : ''}>أنجز الواجب كاملًا (+${S.cfg.points_homework_bonus} مكافأة)</option><option value="partial" ${record && record.completion === 'partial' ? 'selected' : ''}>أنجز جزءًا منه</option></select></div>` : ''}
      <div class="cols2"><div class="field"><label class="f">عدد الأخطاء</label><input name="mistakes" type="number" min="0" max="500" value="${record ? record.mistakes : 0}" inputmode="numeric"></div>
      <div class="field"><label class="f">ملاحظة للطالب (اختياري)</label><input name="notes" type="text" maxlength="500" value="${record ? record.notes : ''}"></div></div>
      <div class="err" hidden role="alert"></div>
      <div class="hint" id="pts-preview" style="margin:6px 0"></div>
      <div class="row"><button class="btn">${editing ? 'حفظ التعديل' : 'تسجيل الإنجاز'}</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
  });
  m.onSaved = onSaved; m.box._onSaved = onSaved;
  previewPoints($('form', m.el));
}
function previewPoints(f) {
  if (!f || !f.rating || !f.pages) return;
  const t = f.type.value, p = parseFloat(f.pages.value) || 0, rt = +f.rating.value;
  let pts = Math.round(p * (S.cfg.points_rates[t] || 0) * (S.cfg.rating_factors[rt] ?? .5)); if (pts < 1 && p > 0) pts = 1;
  const bonus = f.dataset.aid && f.completion && f.completion.value === 'done' ? S.cfg.points_homework_bonus : 0;
  const el = $('#pts-preview', f); if (el) el.textContent = `النقاط المتوقعة: ${pts + bonus}`;
}
document.addEventListener('input', e => { const f = e.target.closest && e.target.closest('form[data-form=record]'); if (f) previewPoints(f); });
document.addEventListener('change', e => { const f = e.target.closest && e.target.closest('form[data-form=record]'); if (f) previewPoints(f); });
ACT['seg-type'] = el => { const f = el.closest('form'); if (el.disabled) return; f.type.value = el.dataset.v; $$('[data-act=seg-type]', f).forEach(b => b.classList.toggle('on', b === el)); previewPoints(f); };
ACT['seg-rating'] = el => { const f = el.closest('form'); f.rating.value = el.dataset.v; $$('[data-act=seg-rating]', f).forEach(b => b.classList.toggle('on', b === el)); previewPoints(f); };
ACT['pages-set'] = el => { const f = el.closest('form'); f.pages.value = el.dataset.v; previewPoints(f); };
FORM.record = async f => {
  const err = $('.err', f); err.hidden = true;
  const body = { student_id: +f.dataset.sid, date: f.date.value, type: f.type.value, from_surah: +f.from_surah.value, from_ayah: +f.from_ayah.value, to_surah: +f.to_surah.value, to_ayah: +f.to_ayah.value, pages: parseFloat(f.pages.value), rating: +f.rating.value, mistakes: +f.mistakes.value || 0, notes: f.notes.value };
  if (f.dataset.aid) { body.completion = f.completion ? f.completion.value : 'done'; if (!f.dataset.rid) body.assignment_id = +f.dataset.aid; }
  const cb = f.closest('.modal')._onSaved;
  await busy($('.btn', f), async () => {
    try {
      const r = f.dataset.rid ? await PUT('/api/records/' + f.dataset.rid, body) : await POST('/api/records', body);
      ACT['close-modal'](); toast(`تم الحفظ — ${r.points} نقطة`); if (cb) cb();
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};

// ---------- نافذة الواجب ----------
async function openAssignModal({ student, classId, date, onSaved }) {
  const cid = classId || (student ? null : S.classes[0] && S.classes[0].id);
  const m = openModal({
    title: student ? 'واجب جديد — ' + student.name : 'إضافة واجب',
    body: html`<form data-form="assign" data-sid="${student ? student.id : ''}">
      ${student ? '' : html`<div class="field"><label class="f">الفصل</label>${classSelect('class_id', cid, 'data-change="asg-class"')}</div>
        <div class="field"><div class="seg full"><button type="button" class="on" data-act="asg-mode" data-v="class">كل طلاب الفصل</button><button type="button" data-act="asg-mode" data-v="students">طلاب محددون</button></div><input type="hidden" name="mode" value="class">
        <div id="asg-students" hidden style="max-height:180px;overflow:auto;margin-top:8px" class="card flat"></div></div>`}
      <div class="field"><label class="f">النوع</label><div class="seg full">${Object.entries(TYPE).map(([k, v], i) => html`<button type="button" data-act="seg-type" data-v="${k}" class="${i === 0 ? 'on' : ''}">${v}</button>`)}</div><input type="hidden" name="type" value="hifz"></div>
      <div class="field"><label class="f">لتاريخ</label><input type="date" name="date" value="${date || todayS()}" required></div>
      <div class="field"><label class="f"><input type="checkbox" name="has_range" data-change="asg-range"> تحديد نطاق من المصحف</label>
        <div id="asg-range" hidden><div class="field">${ayahFields('from', 1, 1)}</div><div class="field">${ayahFields('to', 1, 7)}</div></div></div>
      <div class="cols2"><div class="field"><label class="f">المقدار بالأوجه (اختياري)</label><input name="pages" type="number" step="0.25" min="0.25" max="604"></div>
      <div class="field"><label class="f">وصف / ملاحظة</label><input name="notes" type="text" maxlength="500" placeholder="مثال: مراجعة جزء عم"></div></div>
      <div class="err" hidden role="alert"></div>
      <div class="row"><button class="btn">إضافة الواجب</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
  });
  m.box._onSaved = onSaved;
}
CHG['asg-range'] = el => { $('#asg-range', el.form).hidden = !el.checked; };
ACT['asg-mode'] = async el => {
  const f = el.closest('form'); f.mode.value = el.dataset.v; $$('[data-act=asg-mode]', f).forEach(b => b.classList.toggle('on', b === el));
  const box = $('#asg-students', f); box.hidden = el.dataset.v !== 'students'; if (!box.hidden) await loadAsgStudents(f);
};
CHG['asg-class'] = el => { if (el.form.mode.value === 'students') loadAsgStudents(el.form); };
async function loadAsgStudents(f) {
  const box = $('#asg-students', f); box.innerHTML = val(spinner());
  try { const r = await GET('/api/students?class_id=' + f.class_id.value); box.innerHTML = val(r.students.length ? r.students.map(s => html`<label style="display:flex;gap:8px;padding:4px"><input type="checkbox" name="sid[]" value="${s.id}"> ${s.name}</label>`) : html`<div class="muted small">لا يوجد طلاب</div>`); } catch (e) { box.textContent = e.message; }
}
FORM.assign = async f => {
  const err = $('.err', f); err.hidden = true;
  const body = { type: f.type.value, date: f.date.value, notes: f.notes.value };
  if (f.pages.value) body.pages = parseFloat(f.pages.value);
  if (f.has_range.checked) Object.assign(body, { from_surah: +f.from_surah.value, from_ayah: +f.from_ayah.value, to_surah: +f.to_surah.value, to_ayah: +f.to_ayah.value });
  if (f.dataset.sid) body.student_ids = [+f.dataset.sid];
  else if (f.mode.value === 'class') body.class_id = +f.class_id.value;
  else { body.student_ids = $$('input[name="sid[]"]:checked', f).map(x => +x.value); }
  const cb = f.closest('.modal')._onSaved;
  await busy($('.btn', f), async () => {
    try { const r = await POST('/api/assignments', body); ACT['close-modal'](); toast(`تمت إضافة الواجب لـ ${r.created} طالب`); if (cb) cb(); }
    catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};
