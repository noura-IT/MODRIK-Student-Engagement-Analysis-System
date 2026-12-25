// Small DOM helpers. All data is inserted as text (never as HTML), so values from the server cannot inject markup.
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, String(v));
  }
  add(el, children);
  return el;
}

export function add(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

export const fmt = (n, d = 2) => (n === null || n === undefined || Number.isNaN(n)) ? '–' : Number(n).toFixed(d);
export const pct = (n) => (n === null || n === undefined) ? '–' : `${Number(n).toFixed(1)}%`;
export const int = (n) => (n === null || n === undefined) ? '–' : Number(n).toLocaleString('en-US');
export function when(iso) {
  if (!iso) return '–';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
}
export function day(iso) {
  if (!iso) return '–';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleDateString('en-GB', { dateStyle: 'medium' });
}

export const ROLE_LABEL = {
  administrator: 'Administrator', instructor: 'Instructor', academic_advisor: 'Academic Advisor', department_coordinator: 'Coordinator',
};
export const RULE_LABEL = {
  ATT_LOW: 'Low attendance', ACA_LOW: 'Low academic grades', STUDY_LOW: 'Low study commitment', LEVEL_LOW: 'Low Engagement Percentage',
};
export const PRIORITY_LABEL = { 1: 'Urgent', 2: 'Standard', 3: 'Low', 4: 'Informational' };
export const PERMISSION_LABEL = {
  'student.access': 'See student records at all', 'student.view_identity': 'View names, e-mail, internet access',
  'student.view_academic': 'View grades (Total Grade and the six components)', 'student.view_attendance': 'View attendance',
  'student.view_study': 'View study hours and Study Commitment', 'student.view_score': 'View Engagement Percentage and Level',
  'student.edit': 'Edit student records', 'recommendation.view': 'View recommendations and generate PDF reports',
  'stats.department': 'Statistics of one department', 'stats.compare_departments': 'Compare departments', 'stats.university': 'University-wide statistics',
  'users.manage': 'Manage user accounts', 'assignments.manage': 'Assign students to staff', 'config.manage': 'Manage engagement settings',
  'permissions.manage': 'Manage roles and permissions', 'audit.view': 'View audit log', 'data.import': 'Import data', 'data.export': 'Export data',
};

export function levelBadge(level) {
  if (!level) return '–';
  return h('span', { class: `badge ${level.toLowerCase().slice(0, 6)}` }, `${level} engagement`);
}
export function priorityBadge(p) { return h('span', { class: `badge p${p}` }, PRIORITY_LABEL[p] || `P${p}`); }

/** The official MODRIK logo, shown at its original proportions (265 x 348). Size is set in CSS by class; height follows the width. */
export function brandLogo(cls = 'brandlogo') {
  return h('img', { src: '/app/img/logo.png', alt: 'MODRIK logo', width: 265, height: 348, class: cls, decoding: 'async' });
}

export function stat(label, value, sub) {
  return h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value' }, value), sub ? h('div', { class: 'sub' }, sub) : null);
}

/** columns: [{key, label, num, render(row)}]; rows: array. Renders a table that stacks into cards on phones. */
export function dataTable(columns, rows, { caption, empty = 'Nothing to show.' } = {}) {
  if (!rows.length) return h('p', { class: 'muted' }, empty);
  const table = h('table', { class: 'stack' },
    caption ? h('caption', { class: 'visually-hidden' }, caption) : null,
    h('thead', {}, h('tr', {}, columns.map((c) => h('th', { scope: 'col', class: c.num ? 'num' : '' }, c.label)))),
    h('tbody', {}, rows.map((r) => h('tr', {}, columns.map((c) => h('td', { 'data-label': c.label, class: c.num ? 'num' : '' }, c.render ? c.render(r) : r[c.key]))))));
  return h('div', { class: 'tablewrap' }, table);
}

export function field(label, input, hint) {
  const id = input.id || `f${Math.random().toString(36).slice(2, 9)}`;
  input.id = id;
  return h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('span', { class: 'hint' }, hint) : null);
}

export function select(options, value, attrs) {
  const s = h('select', attrs || {}, options.map(([v, l]) => h('option', { value: v }, l)));
  s.value = value === undefined || value === null ? '' : String(value);
  return s;
}

export function toast(message, kind = '') {
  const box = document.getElementById('toasts');
  const t = h('div', { class: `toast ${kind}`, role: kind === 'error' ? 'alert' : 'status' }, message);
  box.appendChild(t);
  setTimeout(() => t.remove(), kind === 'error' ? 8000 : 4500);
}

export function errorNotice(err) {
  return h('div', { class: 'notice error', role: 'alert' }, err && err.message ? err.message : 'Something went wrong.');
}

/** Opens a modal dialog. body: Node; buttons: [{label, kind, onclick(close)}]. Returns {close, el}. */
export function modal(title, body, buttons = [], { onClose } = {}) {
  const dlg = h('dialog', { 'aria-labelledby': 'dlgtitle' });
  const close = () => { dlg.close(); dlg.remove(); if (onClose) onClose(); };
  dlg.appendChild(h('div', { class: 'dlg-head', id: 'dlgtitle' }, title));
  dlg.appendChild(h('div', { class: 'dlg-body' }, body));
  dlg.appendChild(h('div', { class: 'dlg-foot' }, buttons.map((b) => h('button', {
    type: 'button', class: b.kind || '', onclick: async (e) => {
      const btn = e.currentTarget; btn.disabled = true;
      try { await b.onclick(close); } finally { btn.disabled = false; }
    },
  }, b.label))));
  dlg.addEventListener('cancel', () => { dlg.remove(); if (onClose) onClose(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  return { close, el: dlg };
}

export function confirmDialog(title, message, confirmLabel = 'Confirm', danger = false) {
  return new Promise((resolve) => {
    modal(title, h('p', {}, message), [
      { label: 'Cancel', kind: 'secondary', onclick: (close) => { close(); resolve(false); } },
      { label: confirmLabel, kind: danger ? 'danger' : '', onclick: (close) => { close(); resolve(true); } },
    ], { onClose: () => resolve(false) });
  });
}

export function pager(state, total, onChange) {
  const pages = Math.max(1, Math.ceil(total / state.pageSize));
  return h('nav', { class: 'pager', 'aria-label': 'Pagination' },
    h('button', { class: 'secondary', disabled: state.page <= 1, onclick: () => onChange(state.page - 1) }, 'Previous'),
    h('span', {}, `Page ${state.page} of ${pages} · ${int(total)} total`),
    h('button', { class: 'secondary', disabled: state.page >= pages, onclick: () => onChange(state.page + 1) }, 'Next'));
}

export function pageHead(title, subtitle, ...right) {
  return h('div', { class: 'pagehead' }, h('div', {}, h('h1', { id: 'pagetitle', tabindex: '-1' }, title), subtitle ? h('p', { class: 'muted' }, subtitle) : null), h('div', { class: 'actions' }, right));
}
