'use strict';
/* الطلاب، ملف الطالب (يستخدمه المعلم والمشرف والطالب نفسه)، الشهادات المطبوعة، بطاقات الدخول */

// ---------- طباعة بطاقات الدخول وعرض الأكواد ----------
function cardsHTML(list) {
  return html`<div class="cards-grid">${list.map(s => html`<div class="idcard"><b class="app">${S.cfg.app_name}</b><div class="small">${S.cfg.school_name}</div><hr style="border:0;border-top:1px dashed #bbb">
    <b>${s.name}</b><div class="small muted">${s.class_name || ''}</div><div class="code">${s.code}</div>
    <div class="tiny">للدخول: افتح ${location.host}<br>ثم أدخل الكود أعلاه — احتفظ به ولا تشاركه</div></div>`)}</div>`;
}
function showCode({ title, name, class_name, code, note }) {
  openModal({
    title: title || 'كود الدخول',
    body: html`<p style="margin-top:0"><b>${name}</b>${class_name ? html` — ${class_name}` : ''}</p><div class="codebox" id="the-code">${code}</div>
    <div class="err" style="margin-top:12px;background:var(--amber-50);color:#7a4a00;border-color:#f1d9a5">يظهر هذا الكود الآن فقط ولا يمكن استرجاعه لاحقًا (يُخزَّن مُشفَّرًا). سلّمه لصاحبه أو اطبعه؛ وإن ضاع فأعد توليد كود جديد.${note ? ' ' + note : ''}</div>`,
    footer: html`<button class="btn" data-act="copy-code" data-code="${code}">${icon('copy')} نسخ الكود</button><button class="btn sec" data-act="print-card" data-name="${name}" data-class="${class_name || ''}" data-code="${code}">${icon('print')} طباعة بطاقة</button>`
  });
}
ACT['copy-code'] = el => copyText(el.dataset.code);
ACT['print-card'] = el => printHTML(cardsHTML([{ name: el.dataset.name, class_name: el.dataset.class, code: el.dataset.code }]));

// ---------- قائمة الطلاب ----------
const ST = { cid: '', q: '', archived: false, list: [] };
route('/students', async () => {
  const saved = store.get('students_class', '');
  ST.cid = S.classes.some(c => String(c.id) === saved) ? saved : '';
  await loadStudents();
  return studentsView();
});
async function loadStudents() { ST.list = (await GET('/api/students?' + qs({ class_id: ST.cid, q: ST.q, archived: ST.archived ? 1 : '' }))).students; }
async function refreshStudents() { try { await loadStudents(); const b = $('#stu-body'); if (b) b.innerHTML = val(studentRows()); const c = $('#stu-count'); if (c) c.textContent = ST.list.length + ' طالب'; } catch (e) { errToast(e); } }
function studentRows() {
  if (!ST.list.length) return html`<tr><td colspan="7">${emptyState(ST.q ? 'لا نتائج مطابقة للبحث' : ST.archived ? 'لا يوجد طلاب مؤرشفون' : 'لا يوجد طلاب بعد. اضغط «إضافة طالب» للبدء.', 'users')}</td></tr>`;
  return ST.list.map(s => html`<tr><td>${s.rank ? html`<span class="rank-badge ${s.rank <= 3 ? 'rank-' + s.rank : ''}">${s.rank}</span>` : ''}</td>
    <td><a href="#/student/${s.id}"><b>${s.name}</b></a>${s.active ? '' : html` <span class="chip gray">مؤرشف</span>`}</td><td class="hide-m">${s.class_name}</td>
    <td><span class="chip gold num">${s.points}</span></td><td class="hide-m">${s.last_record ? relDay(s.last_record) : html`<span class="muted">لم يسجل</span>`}</td><td class="hide-m num">${s.records_7d}</td>
    <td><div class="row" style="flex-wrap:nowrap;gap:4px"><a class="btn sm sec iconbtn" href="#/student/${s.id}" aria-label="الملف" title="الملف">${icon('user')}</a>
      ${can('students_manage') ? html`<button class="btn sm sec iconbtn" data-act="stu-edit" data-id="${s.id}" aria-label="تعديل" title="تعديل / نقل">${icon('edit')}</button><button class="btn sm sec iconbtn" data-act="stu-reset" data-id="${s.id}" aria-label="كود جديد" title="كود دخول جديد">${icon('key')}</button>` : ''}
      ${can('students_delete') ? html`<button class="btn sm danger iconbtn" data-act="stu-del" data-id="${s.id}" aria-label="حذف" title="حذف">${icon('trash')}</button>` : ''}</div></td></tr>`);
}
function studentsView() {
  return html`${pageHead('الطلاب', can('students_manage') ? html`<button class="btn" data-act="stu-new">${icon('plus')} إضافة طالب</button><button class="btn sec" data-act="stu-bulk">${icon('users')} إضافة مجموعة</button>` : '')}
  <div class="card"><div class="row" style="margin-bottom:12px"><div class="seg"><button data-act="stu-class" data-v="" class="${ST.cid === '' ? 'on' : ''}">الكل</button>${S.classes.map(c => html`<button data-act="stu-class" data-v="${c.id}" class="${String(c.id) === ST.cid ? 'on' : ''}">${c.name}</button>`)}</div>
    <input type="search" placeholder="ابحث بالاسم…" value="${ST.q}" data-change="stu-search" style="max-width:240px" aria-label="بحث"><label class="small row" style="gap:6px"><input type="checkbox" data-change="stu-arch" ${ST.archived ? 'checked' : ''}> المؤرشفون</label><span class="chip gray grow" style="max-width:90px" id="stu-count">${ST.list.length} طالب</span></div>
  <div class="tbl-wrap"><table class="tbl"><thead><tr><th>الترتيب</th><th>الاسم</th><th class="hide-m">الفصل</th><th>النقاط</th><th class="hide-m">آخر إنجاز</th><th class="hide-m">إنجازات 7 أيام</th><th></th></tr></thead><tbody id="stu-body">${studentRows()}</tbody></table></div></div>`;
}
ACT['stu-class'] = el => { ST.cid = el.dataset.v; store.set('students_class', ST.cid); $$('[data-act=stu-class]').forEach(b => b.classList.toggle('on', b === el)); refreshStudents(); };
let searchT; CHG['stu-search'] = el => { ST.q = el.value.trim(); clearTimeout(searchT); searchT = setTimeout(refreshStudents, 150); };
document.addEventListener('input', e => { if (e.target.dataset && e.target.dataset.change === 'stu-search') CHG['stu-search'](e.target); });
CHG['stu-arch'] = el => { ST.archived = el.checked; refreshStudents(); };
ACT['stu-new'] = () => openStudentModal(null);
ACT['stu-edit'] = el => openStudentModal(ST.list.find(s => s.id === +el.dataset.id));
function openStudentModal(s, after) {
  const m = openModal({
    title: s ? 'تعديل بيانات الطالب' : 'إضافة طالب جديد',
    body: html`<form data-form="student" data-id="${s ? s.id : ''}"><div class="field"><label class="f">اسم الطالب</label><input name="name" type="text" required minlength="2" maxlength="80" value="${s ? s.name : ''}"></div>
    <div class="field"><label class="f">الفصل ${s ? html`<span class="muted small">(غيّره لنقل الطالب)</span>` : ''}</label>${classSelect('class_id', s ? s.class_id : (ST.cid || (S.classes[0] || {}).id))}</div>
    <div class="field"><label class="f">جوال ولي الأمر (اختياري)</label><input name="phone" type="text" class="ltr" maxlength="30" value="${s ? s.phone : ''}" inputmode="tel"></div>
    <div class="field"><label class="f">ملاحظات المعلم (لا تظهر للطالب)</label><textarea name="notes" maxlength="500">${s ? s.notes : ''}</textarea></div>
    ${s ? html`<div class="field"><label class="small row" style="gap:8px"><input type="checkbox" name="active" ${s.active ? 'checked' : ''}> طالب نشط (أزل العلامة لأرشفته وإيقاف دخوله وإخراجه من الترتيب)</label></div>` : ''}
    <div class="err" hidden role="alert"></div><div class="row"><button class="btn">${s ? 'حفظ' : 'إضافة'}</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
  });
  m.box._after = after;
}
FORM.student = async f => {
  const err = $('.err', f); err.hidden = true; const id = f.dataset.id, after = f.closest('.modal')._after;
  const body = { name: f.name.value, class_id: +f.class_id.value, phone: f.phone.value, notes: f.notes.value };
  if (id) body.active = f.active.checked;
  await busy($('.btn', f), async () => {
    try {
      const r = id ? await PUT('/api/students/' + id, body) : await POST('/api/students', body);
      ACT['close-modal']();
      if (id) { toast('تم حفظ التعديلات'); } else { const cn = (S.classes.find(c => c.id === body.class_id) || {}).name; showCode({ title: 'تمت إضافة الطالب', name: body.name, class_name: cn, code: r.code }); }
      if (after) after(); else if (ST.list && $('#stu-body')) refreshStudents(); else App.render();
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};
ACT['stu-reset'] = async el => {
  const s = ST.list.find(x => x.id === +el.dataset.id);
  if (!await confirmBox(`توليد كود جديد للطالب «${s.name}»؟ سيتوقف كوده القديم فورًا.`, { ok: 'توليد كود جديد' })) return;
  try { const r = await POST(`/api/students/${s.id}/reset-code`); showCode({ title: 'كود جديد', name: r.name, class_name: r.class_name, code: r.code }); } catch (e) { errToast(e); }
};
ACT['stu-del'] = async el => {
  const s = ST.list.find(x => x.id === +el.dataset.id);
  if (!await confirmBox(`سيُحذف الطالب «${s.name}» نهائيًا مع كل إنجازاته ونقاطه وشهاداته. للاحتفاظ بسجله يمكنك أرشفته بدل الحذف. هل تريد الحذف؟`, { danger: true, ok: 'حذف نهائي', title: 'حذف طالب' })) return;
  try { await DEL('/api/students/' + s.id); toast('تم حذف الطالب'); refreshStudents(); } catch (e) { errToast(e); }
};
ACT['stu-bulk'] = () => openModal({
  title: 'إضافة مجموعة طلاب', body: html`<form data-form="bulk"><div class="field"><label class="f">الفصل</label>${classSelect('class_id', ST.cid || (S.classes[0] || {}).id)}</div>
  <div class="field"><label class="f">أسماء الطلاب (اسم في كل سطر)</label><textarea name="names" rows="8" placeholder="عبدالله محمد&#10;يوسف أحمد&#10;..." required></textarea><div class="hint">يمكنك لصق قائمة من ملف أو واتساب. تُتجاهل الأسماء المكررة. حتى 200 اسم.</div></div>
  <div class="err" hidden role="alert"></div><div class="row"><button class="btn">إضافة</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
});
FORM.bulk = async f => {
  const err = $('.err', f); err.hidden = true;
  const names = f.names.value.split(/\r?\n/).map(x => x.replace(/^[\s\d.\-–)(]+/, '').trim()).filter(Boolean);
  await busy($('.btn', f), async () => {
    try {
      const r = await POST('/api/students/bulk', { class_id: +f.class_id.value, names });
      ACT['close-modal']();
      const list = r.created.map(x => ({ ...x, class_name: r.class_name }));
      openModal({
        title: `تمت إضافة ${list.length} طالب`, wide: true,
        body: html`${r.skipped.length ? html`<div class="err" style="background:var(--amber-50);color:#7a4a00;border-color:#f1d9a5;margin-bottom:10px">تم تجاهل ${r.skipped.length}: ${r.skipped.map(x => x.name + ' (' + x.reason + ')').join('، ')}</div>` : ''}
        <div class="err" style="background:var(--amber-50);color:#7a4a00;border-color:#f1d9a5;margin-bottom:10px">أكواد الدخول تظهر هنا مرة واحدة فقط — اطبع البطاقات أو نزّل الملف الآن.</div>
        <div class="tbl-wrap"><table class="tbl"><thead><tr><th>الاسم</th><th>الكود</th></tr></thead><tbody>${list.map(x => html`<tr><td>${x.name}</td><td class="ltr"><b>${x.code}</b></td></tr>`)}</tbody></table></div>`,
        footer: html`<button class="btn" id="bulk-print">${icon('print')} طباعة البطاقات</button><button class="btn sec" id="bulk-csv">${icon('download')} تنزيل CSV</button>`,
        onOpen: m => { $('#bulk-print', m.el).onclick = () => printHTML(cardsHTML(list)); $('#bulk-csv', m.el).onclick = () => downloadCSV('أكواد-الطلاب.csv', [['الاسم', 'الفصل', 'الكود'], ...list.map(x => [x.name, x.class_name, x.code])]); }
      });
      if ($('#stu-body')) refreshStudents();
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};

// ---------- الشهادة ----------
function certPage(c) {
  const corner = '<svg class="corner" style="POS" viewBox="0 0 100 100"><path d="M10 10h60M10 10v60M20 20h40M20 20v40" stroke="#b8902f" stroke-width="3" fill="none"/><circle cx="14" cy="14" r="5" fill="#0f5c4d"/></svg>';
  const body = c.reason || 'نظير تميّزه وجدّه واجتهاده في حلقات القرآن الكريم، وحرصه على تعاهد كتاب الله حفظًا ومراجعة وتلاوة.';
  return html`<div class="cert"><div class="frame">${raw(corner.replace('POS', 'top:3mm;right:3mm'))}${raw(corner.replace('POS', 'top:3mm;left:3mm;transform:scaleX(-1)'))}${raw(corner.replace('POS', 'bottom:3mm;right:3mm;transform:scaleY(-1)'))}${raw(corner.replace('POS', 'bottom:3mm;left:3mm;transform:scale(-1,-1)'))}
    <div><div class="bism">بسم الله الرحمن الرحيم</div><h1>${c.title}</h1><div class="sub">تتشرف حلقات القرآن الكريم بـ${S.cfg.school_name} بمنح هذه الشهادة للطالب</div></div>
    <div><div class="name">${c.student_name}</div><div class="sub">${c.class_name}</div></div>
    <div class="body">${body}<br>نسأل الله أن يبارك فيه، وأن يجعل القرآن ربيع قلبه ونور صدره.</div>
    <div><div class="sigs"><div>${c.issued_by}<br><span style="font-size:.9rem">معلم الحلقة</span></div><div>${S.cfg.supervisor_name}<br><span style="font-size:.9rem">المشرف على الحلقات</span></div></div>
    <div class="serial" style="margin-top:6px">${fmtD(c.date)} م — ${fmtH(c.date)} · رقم الشهادة: T-${String(c.id).padStart(5, '0')}</div></div></div></div>`;
}
function printCert(c) { printHTML(certPage(c), 'landscape'); }
ACT['cert-print'] = async el => {
  try { const r = await GET('/api/certificates?' + qs({ student_id: el.dataset.sid })); const c = r.certificates.find(x => x.id === +el.dataset.id); if (c) printCert(c); } catch (e) { errToast(e); }
};
ACT['cert-del'] = async el => { if (await confirmBox('حذف هذه الشهادة؟', { danger: true, ok: 'حذف' })) { try { await DEL('/api/certificates/' + el.dataset.id); toast('تم الحذف'); App.render(); } catch (e) { errToast(e); } } };
const CERT_DEFAULTS = { excellence: ['شهادة تفوق', 'لتفوقه وتميّزه في الحفظ والمراجعة والتلاوة.'], monthly_star: ['نجم الشهر', 'لحصوله على المركز الأول في ترتيب الحلقة هذا الشهر.'], weekly_star: ['نجم الأسبوع', 'لحصوله على المركز الأول في ترتيب الحلقة هذا الأسبوع.'], juz: ['شهادة إتمام جزء', 'لإتمامه حفظ جزء كامل من كتاب الله تعالى.'], commitment: ['شهادة التزام', 'لالتزامه وانتظامه في أداء واجباته اليومية.'], attendance: ['شهادة مواظبة', 'لمواظبته على حضور الحلقة دون انقطاع.'], custom: ['شهادة شكر وتقدير', ''] };
async function openCertModal({ student, kind = 'excellence', reason } = {}) {
  const d = CERT_DEFAULTS[kind];
  const m = openModal({
    title: 'إصدار شهادة', body: html`<form data-form="cert" data-sid="${student ? student.id : ''}">
    ${student ? html`<p style="margin-top:0">الطالب: <b>${student.name}</b></p>` : html`<div class="cols2"><div class="field"><label class="f">الفصل</label>${classSelect('class_id', (S.classes[0] || {}).id, 'data-change="cert-class"')}</div><div class="field"><label class="f">الطالب</label><select name="student_id" id="cert-student" required><option value="">…</option></select></div></div>`}
    <div class="field"><label class="f">نوع الشهادة</label><select name="kind" data-change="cert-kind">${Object.entries(CERT_KINDS).map(([k, v]) => html`<option value="${k}" ${k === kind ? 'selected' : ''}>${v}</option>`)}</select></div>
    <div class="field"><label class="f">عنوان الشهادة</label><input name="title" type="text" required maxlength="80" value="${d[0]}"></div>
    <div class="field"><label class="f">سبب المنح (يظهر في الشهادة)</label><textarea name="reason" maxlength="300">${reason || d[1]}</textarea></div>
    <div class="field"><label class="f">التاريخ</label><input name="date" type="date" value="${todayS()}" max="${todayS()}"></div>
    <div class="err" hidden role="alert"></div><div class="row"><button class="btn">${icon('award')} إصدار</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
  });
  if (!student) loadCertStudents($('form', m.el));
}
async function loadCertStudents(f) { const sel = $('#cert-student', f); try { const r = await GET('/api/students?class_id=' + f.class_id.value); sel.innerHTML = '<option value="">اختر الطالب…</option>' + r.students.map(s => `<option value="${s.id}">${esc(s.name)}</option>`).join(''); } catch (e) { errToast(e); } }
CHG['cert-class'] = el => loadCertStudents(el.form);
CHG['cert-kind'] = el => { const d = CERT_DEFAULTS[el.value]; el.form.title.value = d[0]; el.form.reason.value = d[1]; };
FORM.cert = async f => {
  const err = $('.err', f); err.hidden = true;
  const sid = +(f.dataset.sid || f.student_id.value);
  if (!sid) { err.textContent = 'اختر الطالب'; err.hidden = false; return; }
  await busy($('.btn', f), async () => {
    try {
      const r = await POST('/api/certificates', { student_id: sid, kind: f.kind.value, title: f.title.value, reason: f.reason.value, date: f.date.value });
      ACT['close-modal']();
      const list = (await GET('/api/certificates?student_id=' + sid)).certificates, c = list.find(x => x.id === r.id);
      openModal({ title: 'تم إصدار الشهادة', body: html`<p>أُصدرت الشهادة للطالب <b>${c.student_name}</b>. يمكنك طباعتها أو حفظها بصيغة PDF من نافذة الطباعة.</p>`, footer: html`<button class="btn gold" id="cert-now">${icon('print')} طباعة / PDF</button><button class="btn sec" data-act="close-modal">إغلاق</button>`, onOpen: m => { $('#cert-now', m.el).onclick = () => printCert(c); } });
      if (/\/certs$/.test(location.hash) || /\/student\//.test(location.hash) || /\/me/.test(location.hash)) App.render();
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  });
};

// ---------- ملف الطالب ----------
const P = { id: null, d: null, tab: 'overview', ro: false, recType: '', recs: [], recTotal: 0 };
route('/student/:id', g => profile(g.id, 'overview', false));
route('/student/:id/:tab', g => profile(g.id, g.tab, false));
route('/me', () => profile(S.me.id, 'overview', true));
route('/me/:tab', g => profile(S.me.id, g.tab, true));
async function profile(id, tab, ro) {
  P.id = +id; P.tab = tab; P.ro = ro;
  P.d = await GET('/api/students/' + id);
  return profileView();
}
const TABS = [['overview', 'نظرة عامة'], ['assignments', 'الواجبات'], ['records', 'سجل الإنجازات'], ['points', 'النقاط والحضور'], ['certs', 'الشهادات']];
const base = () => (P.ro ? '#/me' : '#/student/' + P.id);
function profileView() {
  const d = P.d, s = d.student, st = d.stats, lv = d.level, rk = d.rank;
  return html`<div class="stack">
  ${!P.ro ? html`<div><a href="#/students" class="small">← الطلاب</a></div>` : ''}
  <div class="hero"><span class="avatar lg">${initial(s.name)}</span><div style="min-width:190px"><h1>${s.name}</h1><div class="row" style="margin:4px 0"><span class="chip gold">${s.class_name}</span><span class="chip" style="background:rgba(255,255,255,.18);color:#fff">${icon('star')} ${lv.name}</span>${s.active ? '' : html`<span class="chip gray">مؤرشف</span>`}</div>
    <div class="small" style="max-width:300px">${lv.next_name ? html`<div class="row between tiny"><span>${fnum(st.total_points)} نقطة</span><span>${lv.next_name} عند ${fnum(lv.next_at)}</span></div><div class="progress"><i style="width:${lv.progress}%"></i></div>` : 'بلغ أعلى مستوى 🌟'}</div></div>
    <div class="kpis"><div class="kpi"><b class="num">${fnum(st.total_points)}</b><span>مجموع النقاط</span></div><div class="kpi"><b class="num">${rk.class_rank || '—'}<small style="font-size:.8rem"> / ${rk.class_size}</small></b><span>الترتيب في الفصل</span></div><div class="kpi"><b class="num">${rk.school_rank || '—'}<small style="font-size:.8rem"> / ${rk.school_size}</small></b><span>الترتيب في المدرسة</span></div><div class="kpi"><b class="num">${st.streak}</b><span>أيام متتالية 🔥</span></div></div></div>
  ${!P.ro ? html`<div class="row"><button class="btn" data-act="p-rec">${icon('plus')} تسجيل إنجاز</button><button class="btn sec" data-act="p-asg">${icon('clipboard')} واجب</button>${can('points_manual') ? html`<button class="btn sec" data-act="p-pts">${icon('star')} نقاط</button>` : ''}${can('certificates') ? html`<button class="btn sec" data-act="p-cert">${icon('award')} شهادة</button>` : ''}<button class="btn sec" data-act="p-report">${icon('print')} تقرير الطالب</button>${can('students_manage') ? html`<button class="btn sec" data-act="p-edit">${icon('edit')} تعديل / نقل</button>` : ''}</div>` : ''}
  <div class="tabs" role="tablist">${TABS.map(([k, v]) => html`<button role="tab" data-act="ptab" data-v="${k}" class="${P.tab === k ? 'on' : ''}" aria-selected="${P.tab === k}">${v}</button>`)}</div>
  <div id="ptab-body">${raw('')}</div></div>`;
}
function mountTab() { const b = $('#ptab-body'); if (!b) return; $$('[data-act=ptab]').forEach(x => { x.classList.toggle('on', x.dataset.v === P.tab); }); b.innerHTML = val(spinner()); tabLoaders[P.tab] ? tabLoaders[P.tab](b) : (b.innerHTML = ''); }
const _origRender = App.render.bind(App);
App.render = async function () { await _origRender(); if ($('#ptab-body')) mountTab(); };
ACT.ptab = el => { P.tab = el.dataset.v; history.replaceState(null, '', base() + (P.tab === 'overview' ? '' : '/' + P.tab)); mountTab(); };
const avgLabel = a => a == null ? '—' : a >= 4.5 ? 'ممتاز' : a >= 3.5 ? 'جيد جدًا' : a >= 2.5 ? 'جيد' : a >= 1.5 ? 'مقبول' : 'ضعيف';
const tabLoaders = {
  overview(b) {
    const d = P.d, st = d.stats, hp = st.hifz_progress;
    b.innerHTML = val(html`<div class="stack"><div class="grid g2">
      <div class="card"><h3>${icon('book')} مسيرة الحفظ</h3><div class="row" style="flex-wrap:nowrap;gap:16px"><div>${ring(hp.percent, hp.percent + '%', 'من المصحف')}</div>
        <div class="small stack"><div><b class="num">${fnum(hp.pages)}</b> وجهًا محفوظًا من 604</div><div>ما يعادل <b class="num">${hp.juz}</b> جزءًا</div>
        <div class="chips"><span class="chip t-hifz">حفظ ${fnum(st.hifz_pages)}</span><span class="chip t-muraja">مراجعة ${fnum(st.muraja_pages)}</span><span class="chip t-tilawa">تلاوة ${fnum(st.tilawa_pages)}</span></div></div></div></div>
      <div class="card"><h3>${icon('chart')} المستوى والالتزام</h3><div class="grid g2 keep small">
        <div>متوسط التقدير (30 يومًا)<br><b>${avgLabel(st.avg_rating)}</b></div><div>نسبة الحضور<br><b class="num">${st.attendance.rate == null ? '—' : st.attendance.rate + '%'}</b> <span class="muted tiny">(${st.attendance.total} يوم)</span></div>
        <div>إنجاز الواجبات<br><b class="num">${st.homework.rate == null ? '—' : st.homework.rate + '%'}</b> <span class="muted tiny">(${st.homework.done}/${st.homework.done + st.homework.partial + st.homework.missed})</span></div><div>أفضل سلسلة<br><b class="num">${st.best_streak}</b> يومًا</div>
        <div>نقاط الأسبوع<br><b class="num">${fnum(st.week_points)}</b></div><div>نقاط الشهر<br><b class="num">${fnum(st.month_points)}</b></div></div></div></div>
    <div class="grid g2"><div class="card"><h3>الأوجه المنجزة أسبوعيًا</h3>${barChart(d.weekly)}</div><div class="card"><h3>تطور الترتيب في الفصل</h3>${rankChart(d.rank_history, 'class_rank')}<h3 style="margin-top:12px">تطور الترتيب في المدرسة</h3>${rankChart(d.rank_history, 'school_rank')}</div></div>
    <div class="card"><h3>${icon('clipboard')} ${P.ro ? 'المطلوب منك' : 'الواجبات المعلّقة'}</h3>${d.pending_assignments.length ? d.pending_assignments.map(a => html`<div class="asg" style="margin-bottom:8px">${typeChip(a.type)}<span class="grow">${rangeText(a) || a.notes || 'واجب'}${a.pages ? html` <span class="muted small">(${fnum(a.pages)} وجه)</span>` : ''}${a.notes && rangeText(a) ? html`<div class="tiny muted">${a.notes}</div>` : ''}</span><span class="chip ${a.overdue ? 'amber' : 'gold'}">${a.overdue ? 'متأخر من ' + fmtDs(a.date) : 'اليوم'}</span>${!P.ro ? html`<button class="btn sm" data-act="p-rec-asg" data-aid="${a.id}">تسجيل</button>` : ''}</div>`) : emptyState('لا توجد واجبات معلّقة 🎉', 'check')}</div>
    <div class="card"><h3>${icon('award')} الشارات <span class="tiny muted">${d.badges.filter(x => x.earned).length} من ${d.badges.length}</span></h3><div class="badges">${d.badges.map(x => html`<div class="badge ${x.tier} ${x.earned ? 'on' : ''}" title="${x.desc}"><span class="em">${x.icon}</span><b>${x.name}</b><span>${x.desc}</span></div>`)}</div></div>
    <div class="card"><h3>آخر الإنجازات</h3>${d.recent_records.length ? recordsTable(d.recent_records, false) : emptyState('لا توجد إنجازات مسجلة بعد', 'book')}</div></div>`);
  },
  async assignments(b) {
    try {
      const r = (await GET('/api/assignments?student_id=' + P.id)).assignments;
      b.innerHTML = val(html`<div class="card">${r.length ? html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>التاريخ</th><th>النوع</th><th>المطلوب</th><th>الحالة</th>${!P.ro ? html`<th></th>` : ''}</tr></thead><tbody>${r.map(a => html`<tr><td class="nowrap">${fmtDs(a.date)}</td><td>${typeChip(a.type)}</td><td>${rangeText(a) || a.notes || '—'}${a.pages ? html` <span class="muted small">(${fnum(a.pages)} وجه)</span>` : ''}${a.notes && rangeText(a) ? html`<div class="tiny muted">${a.notes}</div>` : ''}</td><td>${asgChip(a.status)}</td>
        ${!P.ro ? html`<td><div class="row" style="flex-wrap:nowrap;gap:4px">${a.status === 'pending' ? html`<button class="btn sm" data-act="p-rec-asg" data-aid="${a.id}">تسجيل</button><button class="btn sm danger" data-act="p-asg-missed" data-aid="${a.id}">لم يُنجِز</button>` : ''}${a.status === 'missed' ? html`<button class="btn sm sec" data-act="p-asg-pending" data-aid="${a.id}">إعادة</button>` : ''}${can('records_delete') ? html`<button class="btn sm danger iconbtn" data-act="p-asg-del" data-aid="${a.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div></td>` : ''}</tr>`)}</tbody></table></div>` : emptyState('لا توجد واجبات', 'clipboard')}</div>`);
      P.asgs = r;
    } catch (e) { b.innerHTML = val(html`<div class="err">${e.message}</div>`); }
  },
  async records(b) { P.recs = []; P.recTotal = 0; await loadRecs(true); },
  async points(b) {
    try {
      const [pt, at] = await Promise.all([GET(`/api/students/${P.id}/points`), GET(`/api/students/${P.id}/attendance`)]);
      P.pts = pt.points;
      b.innerHTML = val(html`<div class="grid g2"><div class="card"><div class="row between"><h3>سجل النقاط <span class="chip gold num">${fnum(pt.total)}</span></h3></div>${pt.points.length ? html`<div class="tbl-wrap" style="max-height:480px"><table class="tbl"><tbody>${pt.points.map(p => html`<tr><td class="nowrap tiny">${fmtDs(p.date)}</td><td>${p.reason || ''}<div class="tiny muted">${{ record: 'إنجاز', bonus: 'مكافأة', attendance: 'حضور', manual: 'يدوي' }[p.kind]}${p.teacher_name ? ' · ' + p.teacher_name : ''}</div></td><td><span class="chip ${p.amount < 0 ? 'red' : 'gold'} num ltr">${p.amount > 0 ? '+' : ''}${p.amount}</span></td>${!P.ro && p.kind === 'manual' && can('points_manual') ? html`<td><button class="btn sm danger iconbtn" data-act="p-pts-del" data-id="${p.id}" aria-label="حذف">${icon('trash')}</button></td>` : html`<td></td>`}</tr>`)}</tbody></table></div>` : emptyState('لا توجد نقاط بعد', 'star')}</div>
      <div class="card"><h3>الحضور (آخر الأيام)</h3>${at.attendance.length ? html`<div class="chips">${at.attendance.map(a => html`<span class="chip ${{ present: '', late: 'amber', absent: 'red', excused: 'blue' }[a.status]}" title="${ATT[a.status]}">${fmtDs(a.date)} · ${ATT[a.status]}</span>`)}</div>` : emptyState('لا يوجد سجل حضور', 'calendar')}</div></div>`);
    } catch (e) { b.innerHTML = val(html`<div class="err">${e.message}</div>`); }
  },
  async certs(b) {
    try {
      const r = (await GET('/api/certificates?student_id=' + P.id)).certificates;
      b.innerHTML = val(r.length ? html`<div class="grid auto">${r.map(c => html`<div class="card" style="border-color:var(--gold-l);background:linear-gradient(180deg,#fff9e6,#fff)"><div style="font-size:2rem">🏅</div><h3 style="margin:0">${c.title}</h3><div class="small muted">${fmtD(c.date)}</div><p class="small">${c.reason}</p><div class="row"><button class="btn sm gold" data-act="cert-print" data-id="${c.id}" data-sid="${P.id}">${icon('print')} عرض / طباعة</button>${!P.ro && can('certificates') ? html`<button class="btn sm danger iconbtn" data-act="cert-del" data-id="${c.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div></div>`)}</div>` : html`<div class="card">${emptyState('لا توجد شهادات بعد. واصل الاجتهاد! 🌟', 'award')}</div>`);
    } catch (e) { b.innerHTML = val(html`<div class="err">${e.message}</div>`); }
  },
};
function recordsTable(list, actions) {
  return html`<div class="tbl-wrap"><table class="tbl"><thead><tr><th>التاريخ</th><th>النوع</th><th>النطاق</th><th>الأوجه</th><th>التقدير</th><th class="hide-m">الأخطاء</th><th>النقاط</th>${actions ? html`<th></th>` : ''}</tr></thead><tbody>${list.map(r => html`<tr><td class="nowrap">${fmtDs(r.date)}</td><td>${typeChip(r.type)}</td><td style="min-width:150px">${rangeText(r)}${r.notes ? html`<div class="tiny muted">${r.notes}</div>` : ''}${r.teacher_name ? html`<div class="tiny muted">المعلم: ${r.teacher_name}</div>` : ''}</td><td class="num">${fnum(r.pages)}${r.completion === 'partial' ? html` <span class="chip amber">جزئي</span>` : ''}</td><td>${ratingChip(r.rating)}</td><td class="hide-m num">${r.mistakes}</td><td><span class="chip gold num">+${r.points}</span></td>
    ${actions ? html`<td><div class="row" style="flex-wrap:nowrap;gap:4px"><button class="btn sm sec iconbtn" data-act="p-rec-edit" data-rid="${r.id}" aria-label="تعديل">${icon('edit')}</button>${can('records_delete') ? html`<button class="btn sm danger iconbtn" data-act="p-rec-del" data-rid="${r.id}" aria-label="حذف">${icon('trash')}</button>` : ''}</div></td>` : ''}</tr>`)}</tbody></table></div>`;
}
async function loadRecs(reset) {
  const b = $('#ptab-body');
  try {
    const r = await GET(`/api/students/${P.id}/records?` + qs({ type: P.recType, limit: 40, offset: P.recs.length }));
    P.recs = P.recs.concat(r.records); P.recTotal = r.total;
    b.innerHTML = val(html`<div class="card"><div class="row between" style="margin-bottom:10px"><div class="seg"><button data-act="rec-filter" data-v="" class="${P.recType === '' ? 'on' : ''}">الكل</button>${Object.entries(TYPE).map(([k, v]) => html`<button data-act="rec-filter" data-v="${k}" class="${P.recType === k ? 'on' : ''}">${v}</button>`)}</div><span class="chip gray">${P.recTotal} إنجاز</span></div>
      ${P.recs.length ? recordsTable(P.recs, !P.ro) : emptyState('لا توجد إنجازات', 'book')}${P.recs.length < P.recTotal ? html`<div class="center" style="margin-top:12px"><button class="btn sec" data-act="rec-more">عرض المزيد</button></div>` : ''}</div>`);
  } catch (e) { b.innerHTML = val(html`<div class="err">${e.message}</div>`); }
}
ACT['rec-filter'] = el => { P.recType = el.dataset.v; P.recs = []; loadRecs(); };
ACT['rec-more'] = () => loadRecs();
const pStudent = () => ({ id: P.id, name: P.d.student.name });
const pRefresh = async () => { const t = P.tab; await App.render(); };
ACT['p-rec'] = () => openRecordModal({ student: pStudent(), date: todayS(), onSaved: pRefresh });
ACT['p-asg'] = () => openAssignModal({ student: pStudent(), date: todayS(), onSaved: pRefresh });
ACT['p-rec-asg'] = async el => {
  let a = P.d.pending_assignments.find(x => x.id === +el.dataset.aid) || (P.asgs || []).find(x => x.id === +el.dataset.aid);
  openRecordModal({ student: pStudent(), date: todayS(), assignment: a, onSaved: pRefresh });
};
ACT['p-rec-edit'] = el => openRecordModal({ student: pStudent(), record: P.recs.find(r => r.id === +el.dataset.rid), date: todayS(), onSaved: pRefresh });
ACT['p-rec-del'] = async el => { if (await confirmBox('حذف هذا الإنجاز؟ ستُخصم نقاطه أيضًا.', { danger: true, ok: 'حذف' })) { try { await DEL('/api/records/' + el.dataset.rid); toast('تم الحذف'); pRefresh(); } catch (e) { errToast(e); } } };
ACT['p-asg-missed'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'missed' }); pRefresh(); } catch (e) { errToast(e); } };
ACT['p-asg-pending'] = async el => { try { await POST(`/api/assignments/${el.dataset.aid}/status`, { status: 'pending' }); pRefresh(); } catch (e) { errToast(e); } };
ACT['p-asg-del'] = async el => { if (await confirmBox('حذف هذا الواجب؟', { danger: true, ok: 'حذف' })) { try { await DEL('/api/assignments/' + el.dataset.aid); toast('تم الحذف'); pRefresh(); } catch (e) { errToast(e); } } };
ACT['p-pts-del'] = async el => { if (await confirmBox('حذف قيد النقاط هذا؟', { danger: true, ok: 'حذف' })) { try { await DEL('/api/points/' + el.dataset.id); toast('تم الحذف'); pRefresh(); } catch (e) { errToast(e); } } };
ACT['p-cert'] = () => openCertModal({ student: pStudent() });
ACT['p-edit'] = () => { const s = P.d.student; openStudentModal({ ...s }, () => App.render()); };
ACT['p-pts'] = () => openModal({
  title: 'نقاط يدوية — ' + P.d.student.name, body: html`<form data-form="pts"><div class="field"><div class="seg full"><button type="button" class="on" data-act="pts-sign" data-v="1">منح نقاط</button><button type="button" data-act="pts-sign" data-v="-1">خصم نقاط</button></div><input type="hidden" name="sign" value="1"></div>
  <div class="cols2"><div class="field"><label class="f">عدد النقاط</label><input name="amount" type="number" min="1" max="1000" value="10" required inputmode="numeric"></div><div class="field"><label class="f">السبب</label><input name="reason" type="text" required maxlength="120" placeholder="مثال: مشاركة متميزة"></div></div>
  <div class="err" hidden role="alert"></div><div class="row"><button class="btn">حفظ</button><button type="button" class="btn sec" data-act="close-modal">إلغاء</button></div></form>`
});
ACT['pts-sign'] = el => { const f = el.closest('form'); f.sign.value = el.dataset.v; $$('[data-act=pts-sign]', f).forEach(b => b.classList.toggle('on', b === el)); };
FORM.pts = async f => {
  const err = $('.err', f); err.hidden = true;
  await busy($('.btn', f), async () => { try { await POST('/api/points', { student_id: P.id, amount: (+f.sign.value) * (+f.amount.value), reason: f.reason.value }); ACT['close-modal'](); toast('تم تسجيل النقاط'); pRefresh(); } catch (e) { err.textContent = e.message; err.hidden = false; } });
};
ACT['p-report'] = async () => {
  try {
    const d = P.d, s = d.student, st = d.stats;
    const recs = (await GET(`/api/students/${P.id}/records?limit=200`)).records;
    printHTML(html`<div class="rep-title"><h1>${S.cfg.school_name} — ${S.cfg.app_name}</h1><h2>تقرير الطالب: ${s.name}</h2><div class="muted">${s.class_name} · ${fmtD(todayS())}</div></div>
    <table class="tbl" style="margin-bottom:14px"><tbody><tr><td>مجموع النقاط: <b>${st.total_points}</b></td><td>المستوى: <b>${d.level.name}</b></td><td>الترتيب في الفصل: <b>${d.rank.class_rank}/${d.rank.class_size}</b></td><td>الترتيب في المدرسة: <b>${d.rank.school_rank}/${d.rank.school_size}</b></td></tr>
    <tr><td>الحفظ: <b>${fnum(st.hifz_pages)}</b> وجه</td><td>المراجعة: <b>${fnum(st.muraja_pages)}</b> وجه</td><td>التلاوة: <b>${fnum(st.tilawa_pages)}</b> وجه</td><td>الحضور: <b>${st.attendance.rate == null ? '—' : st.attendance.rate + '%'}</b></td></tr></tbody></table>
    <h3>سجل الإنجازات (آخر ${recs.length})</h3>${recordsTable(recs, false)}`);
  } catch (e) { errToast(e); }
};
