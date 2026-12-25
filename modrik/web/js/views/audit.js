import { get } from '../api.js';
import { h, clear, pageHead, dataTable, field, select, pager, errorNotice, when } from '../ui.js';

const view = { action: '', entity: '', page: 1, pageSize: 50 };
const ENTITIES = ['', 'student', 'user', 'configuration', 'recommendation', 'role_permission', 'dataset', 'students', 'scores'];

export async function mount(main) {
  main.appendChild(pageHead('Audit log', 'Important actions: sign-ins, account and permission changes, student edits, configuration changes and data exports. Entries cannot be edited.'));
  const action = h('input', { type: 'text', placeholder: 'e.g. login.failure', value: view.action });
  const entity = select(ENTITIES.map((e) => [e, e || 'Any']), view.entity);
  const box = h('div', { 'aria-live': 'polite' });
  main.appendChild(h('form', { class: 'filters', role: 'search', onsubmit: (e) => { e.preventDefault(); view.action = action.value.trim(); view.entity = entity.value; view.page = 1; load(); } },
    field('Action', action), field('Entity', entity), h('button', { type: 'submit' }, 'Apply')));
  main.appendChild(box);
  async function load() {
    clear(box);
    try {
      const d = await get('/audit', { action: view.action, entity: view.entity, page: view.page, page_size: view.pageSize });
      box.appendChild(dataTable([
        { label: 'When', render: (r) => when(r.at) }, { label: 'Who', render: (r) => r.actor }, { label: 'Action', render: (r) => h('span', { class: 'mono' }, r.action) },
        { label: 'Entity', render: (r) => `${r.entity}${r.entity_id ? ` ${r.entity_id}` : ''}` },
        { label: 'Details', render: (r) => h('span', { class: 'small mono' }, Object.keys(r.details || {}).length ? JSON.stringify(r.details).slice(0, 240) : '') },
      ], d.items, { caption: 'Audit log', empty: 'No entries match.' }));
      if (d.total) box.appendChild(pager(view, d.total, (p) => { view.page = p; load(); }));
    } catch (err) { box.appendChild(errorNotice(err)); }
  }
  await load();
}
