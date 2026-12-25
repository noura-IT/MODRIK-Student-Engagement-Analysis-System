import { get } from '../api.js';
import { h, clear, pageHead, dataTable, field, select, pager, errorNotice, when } from '../ui.js';

// Login History and Logout History: the same audit records as the Audit log, shown as two focused pages.
const LOGIN_RESULT = { 'login.success': ['Successful', 'high'], 'login.failure': ['Failed', 'medium'], 'login.locked': ['Locked out', 'low'] };

export function mountLogin(main) {
  main.appendChild(pageHead('Login History', 'Every sign-in attempt: successful, failed and locked-out. Entries cannot be edited.'));
  const state = { result: '', page: 1, pageSize: 50 };
  const result = select([['', 'All attempts'], ['login.success', 'Successful'], ['login.failure', 'Failed'], ['login.locked', 'Locked out']], '');
  const box = h('div', { 'aria-live': 'polite' });
  main.appendChild(h('form', { class: 'filters', role: 'search', onsubmit: (e) => { e.preventDefault(); state.result = result.value; state.page = 1; load(); } },
    field('Result', result), h('button', { type: 'submit' }, 'Apply')));
  main.appendChild(box);
  async function load() {
    clear(box);
    try {
      const d = await get('/audit', { action: state.result || 'login.*', page: state.page, page_size: state.pageSize });
      box.appendChild(dataTable([
        { label: 'When', render: (r) => when(r.at) },
        { label: 'User', render: (r) => (r.details && r.details.username) || r.actor },
        { label: 'Result', render: (r) => { const [t, c] = LOGIN_RESULT[r.action] || [r.action, 'neutral']; return h('span', { class: `badge ${c}` }, t); } },
        { label: 'Details', render: (r) => (r.details && r.details.reason) ? String(r.details.reason).replace(/_/g, ' ') : '' },
      ], d.items, { caption: 'Login History', empty: 'No sign-in attempts match.' }));
      if (d.total) box.appendChild(pager(state, d.total, (p) => { state.page = p; load(); }));
    } catch (err) { box.appendChild(errorNotice(err)); }
  }
  return load();
}

export function mountLogout(main) {
  main.appendChild(pageHead('Logout History', 'Every time a user signed out. A session that simply expires after inactivity is not a sign-out and is not listed. Entries cannot be edited.'));
  const state = { page: 1, pageSize: 50 };
  const box = h('div', { 'aria-live': 'polite' });
  main.appendChild(box);
  async function load() {
    clear(box);
    try {
      const d = await get('/audit', { action: 'logout', page: state.page, page_size: state.pageSize });
      box.appendChild(dataTable([
        { label: 'When', render: (r) => when(r.at) },
        { label: 'User', render: (r) => r.actor },
      ], d.items, { caption: 'Logout History', empty: 'No sign-outs have been recorded.' }));
      if (d.total) box.appendChild(pager(state, d.total, (p) => { state.page = p; load(); }));
    } catch (err) { box.appendChild(errorNotice(err)); }
  }
  return load();
}
