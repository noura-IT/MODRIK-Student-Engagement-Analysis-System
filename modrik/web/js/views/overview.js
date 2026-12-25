import { get } from '../api.js';
import { h, pageHead, dataTable, fmt, pct, int, RULE_LABEL } from '../ui.js';
import { stackedBar, levelLegend, levelSegments, hbars } from '../charts.js';
import { statsPanel } from './stats.js';

export async function mount(main, ctx) {
  const s = await get('/statistics/university');
  const coordinator = ctx.me.role === 'department_coordinator';
  main.appendChild(pageHead(coordinator ? 'University dashboard' : 'University overview',
    coordinator ? 'Consolidated statistics and comparisons across all departments. Individual students are not shown to your role.' : 'All departments, all active students.'));
  main.appendChild(statsPanel(s, { title: 'all departments' }));
  const rows = s.departments;
  main.appendChild(h('div', { class: 'grid cols-2' },
    h('section', { class: 'card', 'aria-labelledby': 'cmp1' }, h('h2', { id: 'cmp1' }, 'Mean Engagement Percentage by department'),
      hbars(rows.map((d) => ({ label: d.department, value: Number(fmt(d.mean_engagement_score)), cls: 'f-neutral' })), { label: 'Mean Engagement Percentage by department', max: 100 })),
    h('section', { class: 'card', 'aria-labelledby': 'cmp2' }, h('h2', { id: 'cmp2' }, 'Students with concerns by department (%)'),
      hbars(rows.map((d) => ({ label: d.department, value: d.concerns.share_of_students, cls: 'f-low' })), { label: 'Share of students with concerns by department', unit: '%', max: 100 }))));
  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'dep' },
    h('h2', { id: 'dep' }, 'Department comparison'),
    h('div', {}, rows.map((d) => h('div', {}, h('h3', {}, `${d.department} (${int(d.students)} students)`),
      stackedBar(levelSegments(d.levels), { label: `${d.department}: Low ${d.levels.Low}, Medium ${d.levels.Medium}, High ${d.levels.High}`, height: 26 })))),
    levelLegend(s.levels),
    h('div', {}, dataTable([
      { label: 'Department', render: (d) => d.department },
      { label: 'Students', num: true, render: (d) => int(d.students) },
      { label: 'Mean Engagement', num: true, render: (d) => fmt(d.mean_engagement_score) },
      { label: 'Mean attendance', num: true, render: (d) => fmt(d.mean_attendance) },
      { label: 'Mean Total Grade', num: true, render: (d) => fmt(d.mean_total_score) },
      { label: 'Low engagement', num: true, render: (d) => pct(d.level_shares.Low) },
      { label: 'High engagement', num: true, render: (d) => pct(d.level_shares.High) },
      { label: 'With concerns', num: true, render: (d) => `${int(d.concerns.students_with_concerns)} (${pct(d.concerns.share_of_students)})` },
      ...Object.entries(RULE_LABEL).map(([k, l]) => ({ label: l, num: true, render: (d) => int(d.concerns.by_type[k]) })),
    ], rows, { caption: 'Department comparison' }))));
}
