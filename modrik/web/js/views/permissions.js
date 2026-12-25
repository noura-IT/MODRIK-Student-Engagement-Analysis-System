import { get, put, del } from '../api.js';
import { h, clear, pageHead, field, select, errorNotice, toast, when, ROLE_LABEL, PERMISSION_LABEL } from '../ui.js';

const SCOPES = [['none', 'No access'], ['assigned', 'Assigned students'], ['department', 'Own department'], ['all', 'Everything']];
const ROLES = ['instructor', 'academic_advisor', 'department_coordinator'];

export async function mount(main) {
  main.appendChild(pageHead('Roles and permissions', 'What the Instructor, Academic Advisor and Coordinator may do. Anything not granted is denied. Changes apply immediately and are recorded in the audit log.'));
  main.appendChild(h('div', { class: 'notice ok' }, h('strong', {}, 'The Administrator is not listed here. '), 'Administrator access is built into MODRIK: it is always full, does not depend on this table and cannot be removed or restricted from this screen.'));
  main.appendChild(h('div', { class: 'notice warn' }, 'Instructors work with Engagement Percentage, grades, attendance and Study Commitment; Academic Advisors with grades only; the Coordinator with statistics only. Cells marked “Not allowed” are fixed limits of the role and cannot be changed.'));
  const box = h('div', { 'aria-live': 'polite' });
  const grants = h('div', {});
  main.appendChild(box); main.appendChild(grants);
  let locked = {};
  try {
    const rows = await get('/permissions/matrix');
    const by = {};
    rows.forEach((r) => { (by[r.permission] ||= {})[r.role] = r.scope; (locked[r.role] ||= new Set()); if (r.locked) locked[r.role].add(r.permission); });
    const head = h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Permission'), ROLES.map((r) => h('th', { scope: 'col' }, ROLE_LABEL[r]))));
    const body = h('tbody', {}, Object.keys(by).map((perm) => h('tr', {}, h('th', { scope: 'row' }, PERMISSION_LABEL[perm] || perm, h('div', { class: 'small muted mono' }, perm)),
      ROLES.map((role) => {
        if (locked[role].has(perm)) return h('td', { class: 'lockcell' }, 'Not allowed');
        const sel = select(SCOPES, by[perm][role], { 'aria-label': `${ROLE_LABEL[role]}: ${PERMISSION_LABEL[perm] || perm}` });
        sel.addEventListener('change', async () => {
          try { await put('/permissions/matrix', { role, permission: perm, scope: sel.value }); toast('Permission updated.', 'ok'); by[perm][role] = sel.value; }
          catch (e) { toast(e.message, 'error'); sel.value = by[perm][role]; }
        });
        return h('td', {}, sel);
      }))));
    box.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Role permissions'), h('div', { class: 'tablewrap' }, h('table', {}, h('caption', { class: 'visually-hidden' }, 'Role permission matrix'), head, body))));
  } catch (err) { box.appendChild(errorNotice(err)); }
  await mountGrants(grants, locked);
}

async function mountGrants(box, locked) {
  const users = (await get('/users').catch(() => [])).filter((u) => u.role !== 'administrator');
  const sel = select(users.map((u) => [u.id, `${u.username} (${ROLE_LABEL[u.role]})`]), users[0] && users[0].id, { 'aria-label': 'User' });
  const list = h('div', { 'aria-live': 'polite' });
  const perm = select(Object.entries(PERMISSION_LABEL), 'student.view_academic');
  const scope = select(SCOPES.slice(1), 'assigned');
  const expires = h('input', { type: 'datetime-local' });
  const note = h('input', { type: 'text', maxlength: 500, placeholder: 'Why?' });
  async function load() {
    clear(list);
    if (!sel.value) return;
    try {
      const gs = await get(`/permissions/grants/${sel.value}`);
      if (!gs.length) list.appendChild(h('p', { class: 'muted' }, 'This user has no individual grants.'));
      gs.forEach((g) => list.appendChild(h('div', { class: 'actions' }, h('span', {}, `${PERMISSION_LABEL[g.permission] || g.permission}: ${g.scope}${g.expires_at ? `, until ${when(g.expires_at)}` : ''}${g.note ? ` (${g.note})` : ''}`),
        h('button', { class: 'secondary', onclick: async () => { try { await del(`/permissions/grants/${g.user_id}/${g.permission}`); toast('Grant removed.', 'ok'); load(); } catch (e) { toast(e.message, 'error'); } } }, 'Revoke'))));
    } catch (e) { list.appendChild(errorNotice(e)); }
  }
  sel.addEventListener('change', load);
  box.appendChild(h('section', { class: 'card', 'aria-labelledby': 'gr' }, h('h2', { id: 'gr' }, 'Individual grants'),
    h('p', { class: 'muted' }, 'A grant gives one Instructor, Advisor or Coordinator a permission beyond their role’s default, within the role’s fixed limits. Grants can expire.'),
    field('User', sel), list,
    h('form', { class: 'stack', onsubmit: async (e) => {
      e.preventDefault();
      try {
        await put(`/permissions/grants/${sel.value}`, { permission: perm.value, scope: scope.value, expires_at: expires.value ? new Date(expires.value).toISOString() : null, note: note.value.trim() });
        toast('Grant saved.', 'ok'); load();
      } catch (err) { toast(err.message, 'error'); }
    } }, h('div', { class: 'fieldgrid' }, field('Permission', perm), field('Scope', scope), field('Expires (optional)', expires), field('Reason', note)), h('div', { class: 'actions' }, h('button', { type: 'submit' }, 'Add or update grant')))));
  await load();
}
