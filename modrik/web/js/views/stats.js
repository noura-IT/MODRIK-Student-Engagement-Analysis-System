// Shared statistics panel used by the Administrator and Coordinator overview and the Department dashboards.
// Everything here is aggregated: no student can be identified from these figures.
import { h, stat, fmt, pct, int, RULE_LABEL } from '../ui.js';
import { hbars, stackedBar, levelLegend, levelSegments, histogram } from '../charts.js';

export function statsPanel(s, { title = '' } = {}) {
  const lv = s.levels, def = s.level_definition || { low_below: 60, high_at_or_above: 80 };
  const c = s.concerns;
  const typeItems = Object.entries(c.by_type).map(([k, v]) => ({ label: RULE_LABEL[k] || k, value: v, cls: 'f-neutral' }));
  const withC = c.students_with_concerns, without = Math.max(0, s.students - withC);
  return h('div', {},
    h('div', { class: 'grid cols-4' },
      stat('Students', int(s.students), title),
      stat('Students with concerns', int(withC), `${pct(c.share_of_students)} of students`),
      stat('Low engagement', int(lv.Low), pct(s.level_shares.Low)),
      stat('High engagement', int(lv.High), pct(s.level_shares.High))),
    h('div', { class: 'grid cols-4' },
      stat('Mean Engagement Percentage', fmt(s.mean_engagement_score), 'out of 100'),
      stat('Mean attendance', fmt(s.mean_attendance), '%'),
      stat('Mean Total Grade', fmt(s.mean_total_score), 'academic performance'),
      stat('Mean Study Commitment', fmt(s.mean_study_commitment), 'self-reported hours / 30')),
    h('div', { class: 'grid cols-2' },
      h('section', { class: 'card', 'aria-labelledby': 'ctype' }, h('h2', { id: 'ctype' }, 'Concerns by type'),
        h('p', { class: 'muted small' }, 'How many students currently have each kind of concern. A student can have more than one.'),
        c.total ? hbars(typeItems, { label: 'Concerns by type' }) : h('p', { class: 'muted' }, 'No concerns at the moment.')),
      h('section', { class: 'card', 'aria-labelledby': 'cshare' }, h('h2', { id: 'cshare' }, 'Students with and without concerns'),
        stackedBar([{ label: 'With concerns', value: withC, cls: 'f-low' }, { label: 'Without concerns', value: without, cls: 'f-high' }],
          { label: `Students with concerns: ${withC}, without: ${without}` }),
        h('ul', { class: 'legend' }, h('li', {}, h('span', { class: 'sw low' }), `With concerns: ${int(withC)}`), h('li', {}, h('span', { class: 'sw high' }), `Without concerns: ${int(without)}`)))),
    h('section', { class: 'card', 'aria-labelledby': 'lvl' },
      h('h2', { id: 'lvl' }, 'Engagement levels'),
      h('p', { class: 'muted small' }, `Low is below ${def.low_below}, Medium from ${def.low_below} to under ${def.high_at_or_above}, High is ${def.high_at_or_above} or above.`),
      stackedBar(levelSegments(lv), { label: `Engagement levels: Low ${lv.Low}, Medium ${lv.Medium}, High ${lv.High}` }), levelLegend(lv)),
    h('section', { class: 'card', 'aria-labelledby': 'dist' },
      h('h2', { id: 'dist' }, 'Distribution of Engagement Percentages'),
      histogram(s.histogram, { label: 'Histogram of Engagement Percentages in 5-point bands', markers: [{ x: def.low_below, label: `Low < ${def.low_below}` }, { x: def.high_at_or_above, label: `High ≥ ${def.high_at_or_above}` }] })));
}
