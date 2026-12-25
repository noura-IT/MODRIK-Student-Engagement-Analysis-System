import { get, getBlob } from '../api.js';
import { studentSearch } from '../search.js';
import { renderPdf, printPages } from '../pdfview.js';
import { h, clear, pageHead, dataTable, field, select, pager, priorityBadge, errorNotice, toast, modal, int, RULE_LABEL } from '../ui.js';

const NEEDS = { ATT_LOW: 'student.view_attendance', ACA_LOW: 'student.view_academic', STUDY_LOW: 'student.view_study', LEVEL_LOW: 'student.view_score' };
const view = { rule_id: '', department_id: '', search: '', page: 1, pageSize: 25 };

export async function mount(main, ctx) {
  const isAdmin = ctx.me.role === 'administrator';
  main.appendChild(pageHead('Recommendations', isAdmin
    ? 'Current concerns for all students, routed to the responsible staff. A recommendation disappears by itself when its concern no longer applies.'
    : 'Current concerns about the students assigned to you. A recommendation disappears by itself when its concern no longer applies.'));
  const chips = h('div', { class: 'chips', 'aria-live': 'polite' });
  const results = h('div', { 'aria-live': 'polite' });
  const f = {
    // only concern types the role may see are offered (each needs the matching data permission)
    rule: select([['', 'Any concern'], ...Object.entries(RULE_LABEL).filter(([k]) => ctx.can(NEEDS[k]))], view.rule_id),
    dept: isAdmin ? select([['', 'All departments'], ...ctx.departments.map((d) => [d.id, d.name])], view.department_id) : null,
  };
  const sb = studentSearch({ placeholder: ctx.can('student.view_identity') ? 'Name or ID' : 'Student ID', value: view.search,
    onPick: (it) => { location.hash = `#/students/${encodeURIComponent(it.student_id)}`; },
    onType: (v) => { if (v !== view.search) { view.search = v; view.page = 1; load(); } }, onSubmit: () => apply() });
  f.search = sb.input;
  const apply = () => { view.rule_id = f.rule.value; view.department_id = f.dept ? f.dept.value : ''; view.search = f.search.value.trim(); view.page = 1; load(); };
  main.appendChild(h('form', { class: 'filters', role: 'search', onsubmit: (e) => { e.preventDefault(); apply(); } },
    field('Concern', f.rule), f.dept ? field('Department', f.dept) : null, field('Student', sb.box), h('button', { type: 'submit' }, 'Apply')));
  main.appendChild(chips);
  main.appendChild(results);

  function drawChips(counts, labels) {
    clear(chips);
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    const mk = (key, label, n) => h('button', { type: 'button', class: `chip${view.rule_id === key ? ' on' : ''}`, 'aria-pressed': String(view.rule_id === key),
      onclick: () => { f.rule.value = key; apply(); } }, `${label} `, h('strong', {}, int(n)));
    chips.appendChild(mk('', 'All concerns', total));
    Object.keys(labels || {}).forEach((k) => chips.appendChild(mk(k, labels[k], counts[k] || 0)));
  }

  async function load() {
    clear(results); results.appendChild(h('p', { class: 'loading' }, 'Loading…'));
    try {
      const d = await get('/recommendations', { rule_id: view.rule_id, department_id: view.department_id, search: view.search, page: view.page, page_size: view.pageSize });
      clear(results);
      drawChips(d.counts, d.labels);
      const empty = !ctx.can('recommendation.view') ? 'Nothing to show.'
        : (isAdmin ? 'No recommendations match these filters.' : 'No recommendations match these filters. If you expect to see students here, ask an administrator to assign students to you.');
      results.appendChild(dataTable([
        { label: 'Student', render: (r) => h('div', {}, h('a', { href: `#/students/${encodeURIComponent(r.student_id)}` }, r.student_name || r.student_id),
          h('div', { class: 'small muted' }, [r.student_name ? r.student_id : null, r.department].filter(Boolean).join(' · '))) },
        { label: 'Concern', render: (r) => h('div', {}, h('strong', {}, r.concern), h('div', {}, priorityBadge(r.priority))) },
        { label: 'Explanation', render: (r) => r.reason },
        { label: 'Suggested action', render: (r) => r.action },
        { label: 'Responsible', render: (r) => responsible(r, isAdmin) },
        { label: '', render: (r) => h('div', { class: 'actions' },
          h('a', { class: 'btn-link', href: `#/students/${encodeURIComponent(r.student_id)}` }, 'Open student'),
          pdfButton(r, 'Generate PDF')) },
      ], d.items, { caption: 'Recommendations', empty }));
      if (d.total) results.appendChild(pager(view, d.total, (p) => { view.page = p; load(); }));
    } catch (err) { clear(results); results.appendChild(errorNotice(err)); }
  }
  await load();
}

function responsible(r, isAdmin) {
  if (!isAdmin) return r.responsible_role || '–';
  const names = r.responsible_staff || [];
  return h('div', {}, r.responsible_role, h('div', { class: `small ${names.length ? 'muted' : 'warnline'}` }, names.length ? names.join(', ') : `No ${String(r.responsible_role || 'staff member').toLowerCase()} assigned`));
}

// The report is read through the API and shown INSIDE the page in a viewer, so nothing is downloaded and a download manager
// (which only reacts to real downloads and links) has nothing to intercept. Print and Save are available in the viewer.
export function pdfButton(r, label = 'Generate PDF') {
  return h('button', { type: 'button', class: 'secondary', onclick: (e) => openPdf(e.currentTarget, r) }, label);
}

async function openPdf(btn, r) {
  btn.disabled = true;
  try {
    const blob = await getBlob(`/recommendations/${r.id}/report.pdf`);
    const bytes = await blob.arrayBuffer();
    const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
    const pages = h('div', { class: 'pdfframe pdfpages', tabindex: '0', 'aria-label': 'Report pages' }, h('p', { class: 'loading' }, 'Preparing the report…'));
    let canvases = [];
    modal(`${r.concern}: ${r.student_name || r.student_id}`, h('div', {}, pages,
      h('p', { class: 'muted small' }, 'The report is drawn inside MODRIK. Use Print to print it, or Open in a new tab to save it with your browser.')), [
      { label: 'Print', kind: 'secondary', onclick: () => { if (canvases.length) printPages(canvases); else toast('The report is still loading.', 'error'); } },
      { label: 'Open in a new tab', kind: 'secondary', onclick: () => { window.open(url, '_blank', 'noopener'); } },
      { label: 'Close', onclick: (close) => close() }], { onClose: () => setTimeout(() => URL.revokeObjectURL(url), 500) });
    try { clear(pages); canvases = await renderPdf(bytes, pages); }
    catch (err) { clear(pages); pages.appendChild(h('p', { class: 'warnline' }, err.message || 'The report could not be shown. Use Open in a new tab.')); }
  } catch (e) { toast(e.message, 'error'); } finally { btn.disabled = false; }
}
