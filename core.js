'use strict';
/* تعاهدوا — النواة: أدوات العرض الآمن، الاتصال بالخادم، النوافذ، الرسوم، الأيقونات */

// ---------- عرض آمن (كل قيمة تُهرَّب تلقائيًا إلا إن كانت html`` ) ----------
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const raw = s => new Safe(String(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const val = v => v == null || v === false ? '' : v instanceof Safe ? v.s : Array.isArray(v) ? v.map(val).join('') : esc(v);
function html(strings, ...vals) { let o = ''; strings.forEach((s, i) => { o += s; if (i < vals.length) o += val(vals[i]); }); return new Safe(o); }
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

// ---------- الحالة العامة ----------
const S = { me: null, cfg: null, quran: null, classes: [] };
const TYPE = { hifz: 'حفظ', muraja: 'مراجعة', tilawa: 'تلاوة' };
const RATING = { 5: 'ممتاز', 4: 'جيد جدًا', 3: 'جيد', 2: 'مقبول', 1: 'ضعيف' };
const ATT = { present: 'حاضر', late: 'متأخر', absent: 'غائب', excused: 'مستأذن' };
const AST = { pending: 'بانتظار الإنجاز', done: 'أُنجز', partial: 'أُنجز جزئيًا', missed: 'لم يُنجَز' };
const CERT_KINDS = { excellence: 'شهادة تفوق', monthly_star: 'نجم الشهر', weekly_star: 'نجم الأسبوع', juz: 'إتمام جزء', commitment: 'شهادة التزام', attendance: 'شهادة مواظبة', custom: 'شهادة شكر وتقدير' };
const PERM_LABELS = { students_manage: 'إضافة الطلاب وتعديلهم ونقلهم', students_delete: 'حذف الطلاب', points_manual: 'منح/خصم النقاط يدويًا', certificates: 'إصدار الشهادات', reports: 'الاطلاع على التقارير', records_delete: 'حذف الإنجازات والواجبات' };
const WEEKDAYS = ['الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد'];

// ---------- الأيقونات ----------
const ICONS = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
  book: '<path d="M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2z"/><path d="M4 21V5"/><path d="M9 7h6"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.5 3-6 6.5-6s6.5 2.5 6.5 6"/><circle cx="17.5" cy="9" r="2.5"/><path d="M17 14c2.8 0 4.5 2 4.5 5"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9z"/><path d="M9 12h6M9 16h4"/>',
  trophy: '<path d="M8 4h8v6a4 4 0 01-8 0z"/><path d="M8 6H4v2a4 4 0 004 4M16 6h4v2a4 4 0 01-4 4"/><path d="M12 14v4M8 21h8M10 18h4"/>',
  award: '<circle cx="12" cy="9" r="6"/><path d="M8.5 14L7 22l5-3 5 3-1.5-8"/>',
  chart: '<path d="M4 20V4"/><path d="M4 20h16"/><rect x="7" y="11" width="3" height="6"/><rect x="12" y="7" width="3" height="10"/><rect x="17" y="13" width="2.5" height="4"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9"/><path d="M16 7l3 3"/>',
  print: '<path d="M7 9V3h10v6"/><rect x="4" y="9" width="16" height="8" rx="2"/><path d="M7 14h10v7H7z"/>',
  logout: '<path d="M10 4H5v16h5"/><path d="M16 8l4 4-4 4M20 12H9"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
  star: '<path d="M12 3l2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2 6.4 20.3l1.2-6.3L3 9.6l6.3-.8z"/>',
  flame: '<path d="M12 3c1 4 5 5.5 5 10a5 5 0 01-10 0c0-2 1-3 2-4 .5 2 1.5 2.5 2 2.5-.5-3 .5-6 1-8.5z"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
  download: '<path d="M12 4v11"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/>',
  swap: '<path d="M4 8h14l-3-3M20 16H6l3 3"/>',
  calendar: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M8 3v4M16 3v4M4 10h16"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.5-7 8-7s8 3 8 7"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2"/>',
  more: '<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  chevr: '<path d="M9 6l6 6-6 6"/>', chevl: '<path d="M15 6l-6 6 6 6"/>',
  arrowup: '<path d="M12 19V5M6 11l6-6 6 6"/>', arrowdown: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  mosque: '<path d="M12 3c-2 2-3 3.5-3 5.5a3 3 0 006 0C15 6.5 14 5 12 3z"/><path d="M5 21V12h14v9"/><path d="M3 21h18M10 21v-4h4v4"/>',
  inbox: '<path d="M4 13l3-8h10l3 8v6H4z"/><path d="M4 13h5l1 2h4l1-2h5"/>',
};
function icon(n, cls = '') { return raw(`<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ''}</svg>`); }

const LOGO = `<svg viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="lg1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e9cf7e"/><stop offset="1" stop-color="#b8902f"/></linearGradient></defs>
<g><rect x="14" y="14" width="72" height="72" rx="6" fill="url(#lg1)"/><rect x="14" y="14" width="72" height="72" rx="6" fill="url(#lg1)" transform="rotate(45 50 50)"/></g>
<circle cx="50" cy="50" r="27" fill="#0f5c4d"/><circle cx="50" cy="50" r="27" fill="none" stroke="#f4e7b4" stroke-width="1.5"/>
<path d="M32 58c0-9 6-14 14-14 3 0 6 1 8 3-8 1-12 6-12 12 0 4 2 7 5 9-9 1-15-3-15-10z" fill="#f4e7b4" transform="translate(4 -4)"/>
<path d="M50 60l-9-3v-10l9 3 9-3v10z" fill="#fff" opacity=".95" transform="translate(0 6)"/><path d="M50 51v10" stroke="#0f5c4d" stroke-width="1.5" transform="translate(0 6)"/></svg>`;

// ---------- الاتصال بالخادم ----------
class ApiErr extends Error { constructor(status, msg) { super(msg); this.status = status; } }
async function api(method, path, body) {
  const opt = { method, headers: { 'X-Requested-With': 'taahado' }, credentials: 'same-origin' };
  if (method !== 'GET') { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body || {}); }
  let r;
  try { r = await fetch(path, opt); } catch (e) { throw new ApiErr(0, 'تعذّر الاتصال بالخادم. تحقق من الشبكة ثم أعد المحاولة.'); }
  let j = null; try { j = await r.json(); } catch (e) { /* قد يكون الرد ملفًا */ }
  if (!r.ok) {
    if (r.status === 401 && path !== '/api/login' && S.me) { S.me = null; App.showLogin('انتهت الجلسة، سجّل الدخول من جديد.'); }
    throw new ApiErr(r.status, (j && j.error) || 'حدث خطأ غير متوقع');
  }
  return j;
}
const GET = (p) => api('GET', p), POST = (p, b) => api('POST', p, b), PUT = (p, b) => api('PUT', p, b), DEL = (p) => api('DELETE', p);
const qs = (o) => Object.entries(o).filter(([, v]) => v !== '' && v != null && v !== false).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');

// ---------- تنسيق ----------
const nf = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const fnum = n => n == null ? '—' : nf.format(n);
const pdate = s => new Date(s + 'T12:00:00');
const fmtD = s => s ? new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { day: 'numeric', month: 'long', year: 'numeric' }).format(pdate(s)) : '—';
const fmtDs = s => s ? new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { day: 'numeric', month: 'short' }).format(pdate(s)) : '—';
const fmtH = s => new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura-nu-latn', { day: 'numeric', month: 'long', year: 'numeric' }).format(pdate(s)).replace(' هـ', '') + ' هـ';
const dayName = s => new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { weekday: 'long' }).format(pdate(s));
const todayS = () => S.cfg ? S.cfg.today : new Date().toISOString().slice(0, 10);
function addDays(s, n) { const d = pdate(s); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10).replace(/^(\d+)/, (m) => m); }
function ymd(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
function addDaysL(s, n) { const d = pdate(s); d.setDate(d.getDate() + n); return ymd(d); }
function weekStartS(s) { const d = pdate(s); d.setDate(d.getDate() - d.getDay()); return ymd(d); }   // الأحد
function monthStartS(s) { return s.slice(0, 8) + '01'; }
function daysAgo(s) { if (!s) return null; return Math.round((pdate(todayS()) - pdate(s)) / 86400000); }
function relDay(s) { const n = daysAgo(s); if (n == null) return 'لا يوجد'; if (n <= 0) return 'اليوم'; if (n === 1) return 'أمس'; if (n === 2) return 'قبل يومين'; if (n <= 10) return 'قبل ' + n + ' أيام'; return 'قبل ' + n + ' يومًا'; }
function surahName(n) { return S.quran && S.quran[n - 1] ? S.quran[n - 1].name : ''; }
function rangeText(r) {
  if (!r || !r.from_surah) return '';
  if (r.from_surah === r.to_surah) return `سورة ${surahName(r.from_surah)}: ${r.from_ayah}${r.to_ayah !== r.from_ayah ? ' – ' + r.to_ayah : ''}`;
  return `من ${surahName(r.from_surah)} ${r.from_ayah} إلى ${surahName(r.to_surah)} ${r.to_ayah}`;
}
const typeChip = t => html`<span class="chip t-${t}">${TYPE[t]}</span>`;
const ratingChip = r => html`<span class="chip ${r >= 4 ? '' : r === 3 ? 'blue' : r === 2 ? 'amber' : 'red'}">${RATING[r]}</span>`;
const asgChip = s => html`<span class="chip ${s === 'done' ? '' : s === 'partial' ? 'amber' : s === 'missed' ? 'red' : 'gold'}">${AST[s]}</span>`;
const initial = n => (n || '؟').trim().charAt(0);
const can = p => S.me && (S.me.role === 'admin' || (S.me.permissions || []).includes(p));
const isStaff = () => S.me && S.me.role !== 'student';

// ---------- واجهة: تنبيهات ونوافذ ----------
function toast(msg, isErr) {
  let box = $('.toasts'); if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
  const t = document.createElement('div'); t.className = 'toast' + (isErr ? ' err' : ''); t.textContent = msg; box.appendChild(t);
  setTimeout(() => t.remove(), isErr ? 5000 : 2800);
}
const errToast = e => toast(e && e.message ? e.message : 'حدث خطأ', true);

const modals = [];
function openModal({ title, body, footer, wide, onOpen, onClose }) {
  const back = document.createElement('div'); back.className = 'modal-back';
  back.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}"><header><h3>${esc(title)}</h3><button class="btn ghost iconbtn" data-close aria-label="إغلاق">${icon('x')}</button></header><div class="mbody">${val(body)}</div>${footer ? `<footer>${val(footer)}</footer>` : ''}</div>`;
  document.body.appendChild(back);
  const m = { el: back, box: $('.modal', back), close(res) { back.remove(); const i = modals.indexOf(m); if (i >= 0) modals.splice(i, 1); if (onClose) onClose(res); } };
  back.addEventListener('mousedown', e => { if (e.target === back) m.close(); });
  $('[data-close]', back).addEventListener('click', () => m.close());
  modals.push(m);
  const f = $('input:not([type=hidden]):not([type=radio]):not([type=checkbox]), select, textarea', $('.mbody', back)); if (f && !('ontouchstart' in window)) f.focus();
  if (onOpen) onOpen(m);
  return m;
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && modals.length) modals[modals.length - 1].close(); });
function confirmBox(msg, { ok = 'تأكيد', danger = false, title = 'تأكيد الإجراء' } = {}) {
  return new Promise(res => {
    const m = openModal({
      title, body: html`<p style="margin:0">${msg}</p>`,
      footer: html`<button class="btn ${danger ? 'danger' : ''}" data-ok>${ok}</button><button class="btn sec" data-close2>إلغاء</button>`,
      onClose: r => res(r === true)
    });
    $('[data-ok]', m.el).addEventListener('click', () => m.close(true));
    $('[data-close2]', m.el).addEventListener('click', () => m.close(false));
  });
}
async function busy(btn, fn) {
  if (btn) { btn.disabled = true; }
  try { return await fn(); } finally { if (btn && btn.isConnected) btn.disabled = false; }
}
function formObj(form) {
  const o = {};
  for (const el of Array.from(form.elements)) {
    if (!el.name || el.disabled) continue;
    if (el.type === 'checkbox') { if (el.name.endsWith('[]')) { (o[el.name.slice(0, -2)] ||= []); if (el.checked) o[el.name.slice(0, -2)].push(el.value); } else o[el.name] = el.checked; }
    else if (el.type === 'radio') { if (el.checked) o[el.name] = el.value; }
    else o[el.name] = el.value;
  }
  return o;
}
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); toast('تم النسخ'); }
  catch (e) { const ta = document.createElement('textarea'); ta.value = t; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); toast('تم النسخ'); } catch (e2) { toast('انسخ الكود يدويًا', true); } ta.remove(); }
}
function downloadCSV(name, rowsArr) {
  const body = rowsArr.map(r => r.map(c => { c = c == null ? '' : String(c); return /[",\n]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c; }).join(',')).join('\r\n');
  const blob = new Blob(['﻿' + body], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}
function printHTML(content, cls = '') {
  let pa = $('#print-area'); if (!pa) { pa = document.createElement('div'); pa.id = 'print-area'; document.body.appendChild(pa); }
  pa.className = cls; pa.innerHTML = val(content);
  setTimeout(() => { window.print(); }, 150);
}

// ---------- مكوّنات مشتركة ----------
const emptyState = (msg, ic = 'inbox') => html`<div class="empty">${icon(ic)}${msg}</div>`;
const spinner = () => html`<div class="spinner" role="status" aria-label="جارٍ التحميل"></div>`;
function surahOptions(sel) { return (S.quran || []).map(s => `<option value="${s.n}" ${+sel === s.n ? 'selected' : ''}>${s.n}. ${esc(s.name)}</option>`).join(''); }

function ring(pct, label, sub) {
  const r = 52, c = 2 * Math.PI * r, p = Math.max(0, Math.min(100, pct));
  return html`<svg viewBox="0 0 130 130" width="130" height="130" role="img" aria-label="${label} ${p}%"><circle cx="65" cy="65" r="${r}" fill="none" stroke="#e8e2cc" stroke-width="12"/>
  <circle cx="65" cy="65" r="${r}" fill="none" stroke="url(#rg)" stroke-width="12" stroke-linecap="round" stroke-dasharray="${(c * p / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 65 65)"/>
  <defs><linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1a9479"/><stop offset="1" stop-color="#b8902f"/></linearGradient></defs>
  <text x="65" y="64" text-anchor="middle" font-size="22" font-weight="800" style="fill:#0a3b33;font-family:var(--font-head)">${label}</text><text x="65" y="84" text-anchor="middle" font-size="10" style="fill:#66786f">${sub}</text></svg>`;
}
function barChart(weekly) {
  const W = 380, H = 190, pl = 28, pb = 26, pt = 10, n = weekly.length;
  const tot = weekly.map(w => w.hifz + w.muraja + w.tilawa), mx = Math.max(4, ...tot);
  const bw = (W - pl) / n, ih = H - pb - pt;
  let g = '';
  [0, .5, 1].forEach(f => { const y = pt + ih - ih * f; g += `<line x1="${pl}" x2="${W}" y1="${y}" y2="${y}" stroke="#ece5cf" stroke-width="1"/><text x="${pl - 4}" y="${y + 3}" text-anchor="end">${Math.round(mx * f)}</text>`; });
  weekly.forEach((w, i) => {
    let y = pt + ih; const x = pl + i * bw + bw * .18, bwid = bw * .64;
    [['hifz', '#137a66'], ['muraja', '#c9a227'], ['tilawa', '#4a86b0']].forEach(([k, col]) => {
      const h = ih * w[k] / mx; if (h > 0) { y -= h; g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bwid.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${col}"><title>${TYPE[k]}: ${fnum(w[k])} وجه</title></rect>`; }
    });
    if (i % 2 === n % 2) g += `<text x="${(x + bwid / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(fmtDs(w.week_start))}</text>`;
  });
  return html`<svg class="chart" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="الأوجه المنجزة أسبوعيًا خلال 8 أسابيع">${raw(g)}</svg>
  <div class="chips small" style="justify-content:center"><span class="chip t-hifz">حفظ</span><span class="chip t-muraja">مراجعة</span><span class="chip t-tilawa">تلاوة</span></div>`;
}
function rankChart(hist, key) {
  const pts = hist.map(h => h[key]); const valid = pts.filter(x => x != null);
  if (!valid.length) return html`<div class="empty small">لا توجد بيانات كافية بعد</div>`;
  const W = 380, H = 170, pl = 30, pb = 26, pt = 14, n = hist.length, mn = 1, mx = Math.max(3, ...valid), ih = H - pb - pt, step = (W - pl - 14) / (n - 1 || 1);
  const Y = r => pt + ih * (r - mn) / (mx - mn || 1);
  let g = '', d = '';
  for (let r = mn; r <= mx; r += Math.max(1, Math.ceil((mx - mn) / 4))) g += `<line x1="${pl}" x2="${W}" y1="${Y(r)}" y2="${Y(r)}" stroke="#ece5cf"/><text x="${pl - 5}" y="${Y(r) + 3}" text-anchor="end">${r}</text>`;
  hist.forEach((h, i) => {
    const x = W - 14 - (n - 1 - i) * step; const v = h[key];
    // الاتجاه العربي: الأحدث على اليسار؟ نبقي الأقدم يمينًا والأحدث يسارًا
    const xx = pl + 14 + (n - 1 - i) * step;
    if (v != null) { d += (d ? 'L' : 'M') + xx.toFixed(1) + ' ' + Y(v).toFixed(1) + ' '; g += `<circle cx="${xx.toFixed(1)}" cy="${Y(v).toFixed(1)}" r="4" fill="#b8902f"><title>الترتيب ${v} — ${fmtDs(h.week_end)}</title></circle>`; }
    if (i % 2 === 0 || i === n - 1) g += `<text x="${xx.toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(fmtDs(h.week_end))}</text>`;
  });
  g = `<path d="${d}" fill="none" stroke="#137a66" stroke-width="2.5" stroke-linejoin="round"/>` + g;
  return html`<svg class="chart" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="تطور الترتيب">${raw(g)}</svg><div class="tiny muted center">الأعلى في الرسم = ترتيب أفضل</div>`;
}
