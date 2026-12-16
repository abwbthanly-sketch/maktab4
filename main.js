'use strict';
/* ربط الأحداث العامة وتشغيل التطبيق (متوافق مع سياسة CSP: بلا أحداث مضمنة) */
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]');
  if (el && ACT[el.dataset.act]) ACT[el.dataset.act](el, e);
});
document.addEventListener('change', e => {
  const el = e.target.closest('[data-change]');
  if (el && CHG[el.dataset.change]) CHG[el.dataset.change](el, e);
});
document.addEventListener('submit', e => {
  const f = e.target.closest('form[data-form]');
  if (f) { e.preventDefault(); if (FORM[f.dataset.form]) FORM[f.dataset.form](f, e); }
});
window.addEventListener('hashchange', () => { if (S.me) App.render(); });
window.addEventListener('error', e => { if (S.me) console.error(e.message); });
App.boot();
