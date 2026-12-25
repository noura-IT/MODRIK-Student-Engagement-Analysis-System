import { get, post, patch, del } from '../api.js';
import { h, clear, pageHead, dataTable, field, select, errorNotice, toast, modal, confirmDialog, when, ROLE_LABEL } from '../ui.js';

const ROLE_OPTIONS = Object.entries(ROLE_LABEL);

export async function mount(main, ctx) {
  main.appendChild(pageHead('Users and student assignments', 'Create accounts, assign roles and departments, reset passwords and choose which students each Instructor or Academic Advisor is responsible for (their "My Students").',
    h('button', { onclick: () => createDialog(ctx, load) }, 'Create user')));
  const box = h('div', { 'aria-live': 'polite' });
  main.appendChild(box);
  async function load() {
    clear(box);
    try {
      const users = await get('/users');
      const deptName = (id) => (ctx.departments.find((d) => d.id === id) || {}).name || '–';
      box.appendChild(dataTable([
        { label: 'Username', render: (u) => h('span', { class: 'mono' }, u.username) },
        { label: 'Name', render: (u) => u.full_name },
        { label: 'Role', render: (u) => ROLE_LABEL[u.role] || u.role },
        { label: 'Department', render: (u) => deptName(u.department_id) },
        { label: 'Status', render: (u) => h('span', { class: `badge ${u.is_active ? 'high' : 'p3'}` }, u.is_active ? 'Active' : 'Deactivated') },
        { label: 'Last sign-in', render: (u) => when(u.last_login_at) },
        { label: 'Actions', render: (u) => h('div', { class: 'actions' },
          h('button', { class: 'secondary', onclick: () => editDialog(ctx, u, load) }, 'Edit'),
          h('button', { class: 'secondary', onclick: () => resetDialog(u) }, 'Reset password'),
          ['instructor', 'academic_advisor'].includes(u.role) ? h('button', { class: 'secondary', onclick: () => assignDialog(ctx, u) }, 'Students') : null) },
      ], users, { caption: 'User accounts' }));
    } catch (err) { box.appendChild(errorNotice(err)); }
  }
  await load();
}

function deptSelect(ctx, value) {
  return select([['', 'None'], ...ctx.departments.map((d) => [d.id, d.name])], value ?? '');
}

function showSecret(title, intro, username, secret) {
  modal(title, h('div', {}, h('p', {}, intro), h('p', { class: 'small muted' }, 'Username'), h('p', { class: 'mono' }, username),
    h('p', { class: 'small muted' }, 'Temporary password (shown only once)'), h('p', { class: 'secret' }, secret),
    h('p', { class: 'small muted' }, 'Give it to the user over a safe channel. They must choose a new password at first sign-in.')),
  [{ label: 'Copy', kind: 'secondary', onclick: async () => { try { await navigator.clipboard.writeText(secret); toast('Copied.', 'ok'); } catch { toast('Select the password and copy it manually.', 'error'); } } },
    { label: 'Done', onclick: (close) => close() }]);
}

function createDialog(ctx, reload) {
  const f = { username: h('input', { type: 'text', autocapitalize: 'none', spellcheck: 'false' }), name: h('input', { type: 'text' }), email: h('input', { type: 'email' }),
    role: select(ROLE_OPTIONS, 'instructor'), dept: deptSelect(ctx) };
  const err = h('div', { 'aria-live': 'polite' });
  const dept = field('Department', f.dept, 'Optional. Not used for the Coordinator, who covers the whole university (only one Coordinator can be active).');
  modal('Create user', h('div', { class: 'stack' }, field('Username', f.username, '3–50 characters: letters, digits, dot, dash, underscore.'), field('Full name', f.name),
    field('E-mail (optional)', f.email), field('Role', f.role), dept, err), [
    { label: 'Cancel', kind: 'secondary', onclick: (c) => c() },
    { label: 'Create', onclick: async (close) => {
      clear(err);
      try {
        const u = await post('/users', { username: f.username.value.trim(), full_name: f.name.value.trim(), role: f.role.value,
          department_id: f.role.value === 'department_coordinator' || !f.dept.value ? null : Number(f.dept.value), email: f.email.value.trim() || null });
        close(); await reload(); showSecret('User created', 'The account was created.', u.username, u.temporary_password);
      } catch (e) { err.appendChild(errorNotice(e)); }
    } }]);
}

function editDialog(ctx, u, reload) {
  const f = { name: h('input', { type: 'text', value: u.full_name }), email: h('input', { type: 'email', value: u.email || '' }), role: select(ROLE_OPTIONS, u.role),
    dept: deptSelect(ctx, u.department_id), active: h('input', { type: 'checkbox', checked: u.is_active, id: 'isactive' }) };
  const err = h('div', { 'aria-live': 'polite' });
  modal(`Edit ${u.username}`, h('div', { class: 'stack' }, field('Full name', f.name), field('E-mail', f.email), field('Role', f.role), field('Department', f.dept),
    h('div', { class: 'checkrow' }, f.active, h('label', { for: 'isactive' }, 'Account is active')),
    h('p', { class: 'small muted' }, 'Deactivating an account signs the user out immediately.'), err), [
    { label: 'Cancel', kind: 'secondary', onclick: (c) => c() },
    { label: 'Save', onclick: async (close) => {
      clear(err);
      try {
        await patch(`/users/${u.id}`, { full_name: f.name.value.trim(), email: f.email.value.trim() || null, role: f.role.value,
          department_id: f.role.value === 'department_coordinator' || !f.dept.value ? null : Number(f.dept.value), is_active: f.active.checked });
        close(); toast('User updated.', 'ok'); reload();
      } catch (e) { err.appendChild(errorNotice(e)); }
    } }]);
}

async function resetDialog(u) {
  if (!(await confirmDialog(`Reset password for ${u.username}?`, 'This signs the user out everywhere and creates a new temporary password that must be changed at the next sign-in.', 'Reset password', true))) return;
  try { const r = await post(`/users/${u.id}/reset-password`); showSecret('Password reset', 'A new temporary password was created.', r.username, r.temporary_password); }
  catch (e) { toast(e.message, 'error'); }
}

async function assignDialog(ctx, u) {
  const listBox = h('div', { 'aria-live': 'polite' });
  const ids = h('textarea', { rows: 3, placeholder: 'Student IDs separated by spaces, commas or new lines, e.g. S1000 S1001' });
  const err = h('div', { 'aria-live': 'polite' });
  const dep = select([['', 'Choose a department…'], ...ctx.departments.map((d) => [d.id, d.name])], '');
  async function refresh() {
    clear(listBox);
    try {
      const list = await get(`/users/${u.id}/students`);
      listBox.appendChild(h('p', {}, `${list.length} student${list.length === 1 ? '' : 's'} assigned.`));
      if (list.length) listBox.appendChild(h('p', { class: 'mono small' }, list.slice(0, 60).join(' ') + (list.length > 60 ? ` … and ${list.length - 60} more` : '')));
    } catch (e) { listBox.appendChild(errorNotice(e)); }
  }
  const parse = () => ids.value.split(/[\s,;]+/).map((x) => x.trim().toUpperCase()).filter(Boolean);
  const run = (fn, okText) => async () => {
    clear(err);
    const list = parse();
    if (!list.length) { err.appendChild(h('div', { class: 'notice error', role: 'alert' }, 'Enter at least one student ID.')); return; }
    try { const r = await fn(list); ids.value = ''; toast(okText(r), 'ok'); refresh(); } catch (e) { err.appendChild(errorNotice(e)); }
  };
  const byDept = (fn, okText) => async () => {
    clear(err);
    if (!dep.value) { err.appendChild(h('div', { class: 'notice error', role: 'alert' }, 'Choose a department first.')); return; }
    try { const r = await fn(Number(dep.value)); toast(okText(r), 'ok'); refresh(); } catch (e) { err.appendChild(errorNotice(e)); }
  };
  modal(`Students for ${u.username} (their "My Students")`, h('div', { class: 'stack' }, listBox,
    field('Student IDs', ids, 'Add or remove individual students.'),
    h('div', { class: 'actions' }, h('button', { type: 'button', onclick: run((l) => post(`/users/${u.id}/students`, { student_ids: l }), (r) => `${r.added.length} added.`) }, 'Add IDs'),
      h('button', { type: 'button', class: 'secondary', onclick: run((l) => del(`/users/${u.id}/students`, { student_ids: l }), (r) => `${r.removed.length} removed.`) }, 'Remove IDs')),
    field('Or a whole department', dep, 'Adds or removes every active student of the department at once.'),
    h('div', { class: 'actions' }, h('button', { type: 'button', onclick: byDept((d) => post(`/users/${u.id}/students`, { department_id: d }), (r) => `${r.added.length} added.`) }, 'Add whole department'),
      h('button', { type: 'button', class: 'secondary', onclick: byDept((d) => del(`/users/${u.id}/students`, { department_id: d }), (r) => `${r.removed.length} removed.`) }, 'Remove whole department')),
    err), [{ label: 'Close', kind: 'secondary', onclick: (c) => c() }]);
  refresh();
}
