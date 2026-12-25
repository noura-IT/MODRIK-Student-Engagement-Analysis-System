import { get, post, patch, del } from '../api.js';
import { h, clear, pageHead, dataTable, field, select, pager, fmt, int, when, levelBadge, priorityBadge, errorNotice, toast, ROLE_LABEL } from '../ui.js';
import { dimensionBars } from '../charts.js';
import { pdfButton } from './recommendations.js';
import { studentSearch } from '../search.js';

const view = { search: '', department_id: '', level: '', has_concern: '', sort: 'student_id', order: 'asc', page: 1, pageSize: 25 };

export async function mount(main, ctx, rest) {
  if (rest && rest[0]) return mountDetail(main, ctx, decodeURIComponent(rest[0]));
  return mountList(main, ctx);
}

function sortOptions(ctx) {
  const o = [['student_id', 'Student ID']];
  if (ctx.can('student.view_identity')) o.push(['last_name', 'Last name']);
  if (ctx.can('student.view_attendance')) o.push(['attendance', 'Attendance']);
  if (ctx.can('student.view_academic')) o.push(['total_score', 'Total Grade']);
  if (ctx.can('student.view_study')) o.push(['study_hours', 'Study hours']);
  if (ctx.can('student.view_score')) o.push(['engagement_score', 'Engagement Percentage'], ['level', 'Engagement level']);
  return o;
}

async function mountList(main, ctx) {
  const isAdmin = ctx.me.role === 'administrator';
  main.appendChild(pageHead(isAdmin ? 'Students' : 'My Students', isAdmin ? 'Every active student.' : 'The students you are responsible for.'));
  const results = h('div', { 'aria-live': 'polite' });
  const f = {
    dept: isAdmin ? select([['', 'All departments'], ...ctx.departments.map((d) => [d.id, d.name])], view.department_id) : null,
    level: ctx.can('student.view_score') ? select([['', 'Any level'], ['Low', 'Low'], ['Medium', 'Medium'], ['High', 'High']], view.level) : null,
    rec: ctx.can('recommendation.view') ? select([['', 'Any'], ['true', 'With concerns'], ['false', 'Without concerns']], view.has_concern) : null,
    sort: select(sortOptions(ctx), view.sort), order: select([['asc', 'Ascending'], ['desc', 'Descending']], view.order),
  };
  // Search as you type: partial names or IDs (with or without the S) and small spelling mistakes; best matches first.
  const sb = studentSearch({ placeholder: ctx.can('student.view_identity') ? 'Name or ID, e.g. willi or 1004' : 'Student ID, e.g. 1004', value: view.search,
    onPick: (it) => { location.hash = `#/students/${encodeURIComponent(it.student_id)}`; },
    onType: (v) => { if (v !== view.search) { view.search = v; view.page = 1; load(); } },
    onSubmit: () => apply() });
  f.search = sb.input;
  const apply = () => {
    view.search = f.search.value.trim(); view.department_id = f.dept ? f.dept.value : ''; view.level = f.level ? f.level.value : '';
    view.has_concern = f.rec ? f.rec.value : ''; view.sort = f.sort.value; view.order = f.order.value; view.page = 1; load();
  };
  main.appendChild(h('form', { class: 'filters', role: 'search', onsubmit: (e) => { e.preventDefault(); apply(); } },
    field('Search', sb.box), f.dept ? field('Department', f.dept) : null, f.level ? field('Engagement level', f.level) : null,
    f.rec ? field('Concerns', f.rec) : null, field('Sort by', f.sort), field('Order', f.order), h('button', { type: 'submit' }, 'Apply')));
  main.appendChild(results);

  async function load() {
    clear(results);
    results.appendChild(h('p', { class: 'loading' }, 'Loading…'));
    try {
      const data = await get('/students', { search: view.search, department_id: view.department_id, level: view.level,
        has_concern: view.has_concern, sort: view.sort, order: view.order, page: view.page, page_size: view.pageSize });
      clear(results);
      const cols = [{ label: 'Student', render: (s) => h('a', { href: `#/students/${encodeURIComponent(s.student_id)}` }, s.student_id) }];
      if (ctx.can('student.view_identity')) cols.push({ label: 'Name', render: (s) => `${s.first_name || ''} ${s.last_name || ''}`.trim() || '–' });
      cols.push({ label: 'Department', render: (s) => s.department });
      if (ctx.can('student.view_attendance')) cols.push({ label: 'Attendance %', num: true, render: (s) => fmt(s.attendance) });
      if (ctx.can('student.view_academic')) cols.push({ label: 'Total Grade', num: true, render: (s) => fmt(s.total_score) }, { label: 'Letter grade', render: (s) => s.grade });
      if (ctx.can('student.view_study')) cols.push({ label: 'Study hours / week', num: true, render: (s) => fmt(s.study_hours, 1) });
      if (ctx.can('student.view_score')) cols.push({ label: 'Engagement Percentage', num: true, render: (s) => fmt(s.engagement_score) }, { label: 'Level', render: (s) => levelBadge(s.level) });
      const noneYet = !data.total && !isAdmin && !view.search && !view.department_id && !view.level && !view.has_concern;
      results.appendChild(dataTable(cols, data.items, { caption: 'Students',
        empty: noneYet ? 'No students are assigned to you yet. An administrator assigns students to staff; once that is done they appear here.' : 'No students match these filters.' }));
      if (data.total) results.appendChild(pager(view, data.total, (p) => { view.page = p; load(); }));
    } catch (err) { clear(results); results.appendChild(errorNotice(err)); }
  }
  await load();
}

// ---------------------------------------------------------------------------------------------- detail
const EDIT_FIELDS = [['attendance', 'Attendance (%)', 0, 100], ['total_score', 'Total Grade', 0, 100], ['study_hours', 'Study hours per week', 0, 168],
  ['midterm_score', 'Midterm', 0, 100], ['final_score', 'Final', 0, 100], ['assignments_avg', 'Assignments', 0, 100], ['quizzes_avg', 'Quizzes', 0, 100],
  ['participation_score', 'Participation', 0, 100], ['projects_score', 'Projects', 0, 100]];
const COMPONENTS = [['midterm_score', 'Midterm'], ['final_score', 'Final'], ['assignments_avg', 'Assignments'], ['quizzes_avg', 'Quizzes'],
  ['participation_score', 'Participation'], ['projects_score', 'Projects']];

function initials(s, name) {
  const src = name || s.student_id;
  const parts = src.split(/\s+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : src.slice(0, 2)).toUpperCase();
}

async function mountDetail(main, ctx, id) {
  main.appendChild(h('p', {}, h('a', { href: '#/students' }, ctx.me.role === 'administrator' ? '← Back to students' : '← Back to My Students')));
  let s;
  try { s = await get(`/students/${encodeURIComponent(id)}`); } catch (err) { main.appendChild(errorNotice(err)); return; }
  const hasIdentity = ctx.can('student.view_identity') && s.first_name !== undefined;
  const name = hasIdentity ? `${s.first_name || ''} ${s.last_name || ''}`.trim() : '';
  const peers = await get(`/students/${encodeURIComponent(id)}/peers`).catch(() => ({ means: {}, students: 0 }));

  // header with the key figures the role may see
  const kpis = [];
  if (ctx.can('student.view_academic') && s.total_score !== undefined) kpis.push(['Total Grade', fmt(s.total_score, 1)], ['Letter grade', s.grade]);
  if (ctx.can('student.view_attendance') && s.attendance !== undefined) kpis.push(['Attendance', `${fmt(s.attendance, 1)}%`]);
  if (ctx.can('student.view_score') && s.engagement_score !== undefined) kpis.push(['Engagement', fmt(s.engagement_score, 1)]);
  main.appendChild(h('header', { class: 'profilehead' },
    h('div', { class: 'avatar', 'aria-hidden': 'true' }, initials(s, name)),
    h('div', { class: 'grow' }, h('h1', { id: 'pagetitle', tabindex: '-1' }, name || `Student ${s.student_id}`),
      h('div', { class: 'meta' }, h('span', {}, `ID ${s.student_id}`), h('span', {}, s.department),
        hasIdentity ? h('span', {}, `E-mail: ${s.email || '–'}`) : null)),
    kpis.map(([l, v]) => h('div', { class: 'kpi' }, h('div', { class: 'v' }, v), h('div', { class: 'l' }, l)))));
  const body = h('div', {});
  main.appendChild(body);

  if (ctx.can('recommendation.view')) { const box = h('div', {}); body.appendChild(box); await loadConcerns(box, id); }

  const cols = h('div', { class: 'twocol' });
  body.appendChild(cols);
  if (ctx.can('student.view_academic') && s.total_score !== undefined) cols.appendChild(gradeCard(s, peers));

  const side = h('div', {});
  cols.appendChild(side);
  if (ctx.can('student.view_score') && s.engagement_score !== undefined) {
    const cs = await get('/configurations/active').catch(() => null);
    const thr = cs ? cs.settings.rules.thresholds : null;
    side.appendChild(h('section', { class: 'card', 'aria-labelledby': 'eng' }, h('h2', { id: 'eng' }, 'Engagement'),
      h('div', { class: 'actions' }, h('span', { class: 'stat' }, h('span', { class: 'label' }, 'Engagement Percentage '), h('span', { class: 'value' }, fmt(s.engagement_score))), levelBadge(s.level)),
      dimensionBars([{ label: 'Attendance', value: s.attendance_score ?? 0 }, { label: 'Academic performance', value: s.academic_score ?? 0 },
        { label: 'Study Commitment', value: s.study_commitment_score ?? 0 }], { label: 'Dimension scores out of 100', threshold: thr ? thr.attendance : 60 }),
      h('p', { class: 'muted small' }, 'Study Commitment is the self-reported study hours as a share of a 30-hour reference. Computed ', when(s.computed_at), '.')));
  }
  const facts = [];
  if (ctx.can('student.view_attendance') && s.attendance !== undefined) facts.push(['Attendance', `${fmt(s.attendance)} %${peers.means.attendance != null ? ` (department average ${fmt(peers.means.attendance, 1)} %)` : ''}`]);
  if (ctx.can('student.view_study') && s.study_hours !== undefined) facts.push(['Study hours per week', `${fmt(s.study_hours, 1)}${peers.means.study_hours != null ? ` (department average ${fmt(peers.means.study_hours, 1)})` : ''}`]);
  if (hasIdentity) facts.push(['E-mail', s.email || '–'], ['Internet access at home', s.internet_access_at_home || '–']);
  facts.push(['Department', s.department]);
  side.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Student information'), h('dl', { class: 'kv' }, facts.map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]))));

  if (ctx.me.role === 'administrator') { const sbox = h('div', {}); body.appendChild(sbox); await staffCard(sbox, id); }
  if (ctx.can('student.edit')) body.appendChild(editCard(ctx, s, () => { clear(main); mountDetail(main, ctx, id); }));

  const histBox = h('section', { class: 'card', 'aria-labelledby': 'hist' }, h('h2', { id: 'hist' }, 'Change history'));
  body.appendChild(histBox);
  try {
    const hist = await get(`/students/${encodeURIComponent(id)}/history`);
    histBox.appendChild(dataTable([{ label: 'When', render: (r) => when(r.changed_at) }, { label: 'By', render: (r) => r.actor }, { label: 'Field', render: (r) => r.field },
      { label: 'From', render: (r) => r.old_value ?? '–' }, { label: 'To', render: (r) => r.new_value ?? '–' }, { label: 'Note', render: (r) => r.note || '' }], hist, { caption: 'Change history', empty: 'No changes have been recorded.' }));
  } catch (err) { histBox.appendChild(errorNotice(err)); }
}

function gradeCard(s, peers) {
  const rows = COMPONENTS.filter(([k]) => s[k] !== undefined).map(([k, l]) => ({ key: k, label: l, value: s[k], mean: peers.means[k] }));
  const sorted = rows.slice().sort((a, b) => a.value - b.value);
  const weakest = sorted[0] && sorted[0].key, strongest = sorted.length > 1 ? sorted[sorted.length - 1].key : null;
  // widths are set through the CSS object model: the page's content security policy forbids inline style attributes
  const pctOf = (v) => `${Math.max(0, Math.min(100, v))}%`;
  const bar = (r) => {
    const fill = h('div', { class: `fill${r.value < 60 ? ' below' : ''}` }); fill.style.width = pctOf(r.value);
    const track = h('div', { class: 'track', title: r.mean != null ? `Department average ${fmt(r.mean, 1)}` : null }, fill);
    if (r.mean != null) { const tick = h('div', { class: 'tick' }); tick.style.left = pctOf(r.mean); track.appendChild(tick); }
    return track;
  };
  const body = rows.map((r) => h('tr', {}, h('th', { scope: 'row' }, r.label, r.key === weakest ? h('span', { class: 'tag weak' }, 'weakest') : null, r.key === strongest ? h('span', { class: 'tag strong' }, 'strongest') : null),
    h('td', { class: 'num' }, fmt(r.value, 1)), h('td', { class: 'barcell' }, bar(r)), h('td', { class: 'num muted' }, r.mean != null ? fmt(r.mean, 1) : '–')));
  const total = { value: s.total_score, mean: peers.means.total_score };
  body.push(h('tr', { class: 'total' }, h('th', { scope: 'row' }, 'Total Grade', h('span', { class: 'muted small' }, ` · letter grade ${s.grade}`)), h('td', { class: 'num' }, fmt(total.value, 1)),
    h('td', { class: 'barcell' }, bar(total)), h('td', { class: 'num' }, total.mean != null ? fmt(total.mean, 1) : '–')));
  return h('section', { class: 'card', 'aria-labelledby': 'aca' }, h('h2', { id: 'aca' }, 'Academic performance'),
    h('div', { class: 'tablewrap' }, h('table', { class: 'gradetable' }, h('caption', { class: 'visually-hidden' }, 'Grade components'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Component'), h('th', { scope: 'col', class: 'num' }, 'Score'), h('th', { scope: 'col' }, 'Out of 100'), h('th', { scope: 'col', class: 'num' }, 'Dept. avg'))),
      h('tbody', {}, body))),
    h('p', { class: 'muted small' }, 'Bars in red are below 60. The green tick on each bar marks the department average',
      peers.students ? ` (${int(peers.students)} students).` : '.', ' Each score is a single value per student, so trends over time are not available.'));
}

async function loadConcerns(box, id) {
  clear(box);
  let recs;
  try { recs = await get(`/students/${encodeURIComponent(id)}/recommendations`); }
  catch (err) { box.appendChild(errorNotice(err)); return; }
  if (!recs.length) { box.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Recommendations'), h('p', { class: 'muted' }, 'No concerns are currently raised for this student.'))); return; }
  box.appendChild(h('section', { class: 'card concerncard', 'aria-labelledby': 'rec' }, h('h2', { id: 'rec' }, `Recommendations (${recs.length})`),
    recs.map((r) => h('div', { class: 'card subcard' }, h('div', { class: 'actions' }, h('strong', {}, r.concern), priorityBadge(r.priority),
      r.responsible_role ? h('span', { class: 'badge concern' }, `For the ${r.responsible_role}`) : null),
      h('p', { class: 'why' }, r.reason), h('p', { class: 'muted' }, h('strong', {}, 'Suggested action: '), r.action),
      h('div', { class: 'actions' }, pdfButton(r, 'Generate PDF report'))))));
}

// Administrator: which staff are responsible for this student (the same assignment the Users screen manages).
async function staffCard(box, id) {
  clear(box);
  const card = h('section', { class: 'card', 'aria-labelledby': 'staff' }, h('h2', { id: 'staff' }, 'Responsible staff'));
  box.appendChild(card);
  let d;
  try { d = await get(`/students/${encodeURIComponent(id)}/staff`); } catch (err) { card.appendChild(errorNotice(err)); return; }
  card.appendChild(d.assigned.length
    ? h('ul', { class: 'stafflist' }, d.assigned.map((u) => h('li', { class: 'actions' }, h('span', {}, `${u.full_name} (${ROLE_LABEL[u.role]}, ${u.username})`),
      h('button', { class: 'secondary', onclick: async () => { try { await del(`/users/${u.id}/students`, { student_ids: [id] }); toast('Removed.', 'ok'); staffCard(box, id); } catch (e) { toast(e.message, 'error'); } } }, 'Remove'))))
    : h('p', { class: 'warnline' }, 'No staff member is assigned to this student, so nobody sees this student or their recommendations.'));
  if (d.available.length) {
    const pick = select(d.available.map((u) => [u.id, `${u.full_name} (${ROLE_LABEL[u.role]})`]), d.available[0].id, { 'aria-label': 'Staff member to assign' });
    card.appendChild(h('div', { class: 'actions' }, pick, h('button', { onclick: async () => {
      try { await post(`/users/${pick.value}/students`, { student_ids: [id] }); toast('Assigned.', 'ok'); staffCard(box, id); } catch (e) { toast(e.message, 'error'); }
    } }, 'Assign to this student')));
  }
}

function editCard(ctx, s, onSaved) {
  const inputs = {};
  const fields = EDIT_FIELDS.filter(([k]) => s[k] !== undefined).map(([k, l, lo, hi]) => {
    inputs[k] = h('input', { type: 'number', step: 'any', min: lo, max: hi, value: s[k] });
    return field(l, inputs[k]);
  });
  const grade = select([['A', 'A'], ['B', 'B'], ['C', 'C'], ['D', 'D'], ['F', 'F']], s.grade);
  const note = h('textarea', { rows: 2, maxlength: 500, placeholder: 'Why is this being changed?' });
  const out = h('div', { 'aria-live': 'polite' });
  const form = h('form', { class: 'stack', novalidate: true, onsubmit: async (e) => {
    e.preventDefault(); clear(out);
    const changes = {};
    for (const [k] of EDIT_FIELDS) if (inputs[k] && Number(inputs[k].value) !== Number(s[k])) changes[k] = Number(inputs[k].value);
    if (grade.value !== s.grade) changes.grade = grade.value;
    if (!Object.keys(changes).length) { out.appendChild(h('div', { class: 'notice warn' }, 'Nothing was changed.')); return; }
    try { await patch(`/students/${encodeURIComponent(s.student_id)}`, { ...changes, note: note.value.trim() }); toast('Student record updated. Scores and recommendations were recomputed.', 'ok'); onSaved(); }
    catch (err) { out.appendChild(errorNotice(err)); }
  } }, h('div', { class: 'fieldgrid' }, fields, field('Letter grade', grade)), field('Reason for the change', note), out, h('div', { class: 'actions' }, h('button', { type: 'submit' }, 'Save changes')));
  return h('section', { class: 'card', 'aria-labelledby': 'edit' }, h('h2', { id: 'edit' }, 'Edit record (administrator)'),
    h('p', { class: 'muted small' }, 'Every change is recorded in the history and the audit log, and the score, level and recommendations are recomputed.'), form);
}
