import { get } from '../api.js';
import { h, pageHead, select, field, clear } from '../ui.js';
import { statsPanel } from './stats.js';

export async function mount(main, ctx) {
  const depts = ctx.departments;
  let current = depts[0] && depts[0].id;
  const body = h('div', {});
  const picker = select(depts.map((d) => [d.id, d.name]), current, { 'aria-label': 'Department' });
  main.appendChild(pageHead('Department dashboard', 'Aggregated figures for one department. Individual student records are not shown here.', field('Department', picker)));
  main.appendChild(body);
  async function load() {
    clear(body);
    body.appendChild(h('p', { class: 'loading' }, 'Loading…'));
    const s = await get(`/departments/${current}/statistics`);
    clear(body);
    body.appendChild(statsPanel(s, { title: s.department }));
  }
  picker.addEventListener('change', () => { current = Number(picker.value); load(); });
  await load();
}
