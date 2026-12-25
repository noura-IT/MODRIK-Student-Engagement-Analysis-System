import { get, post } from '../api.js';
import { h, clear, pageHead, dataTable, field, select, errorNotice, toast, confirmDialog, when, int, RULE_LABEL, ROLE_LABEL } from '../ui.js';

export async function mount(main) {
  main.appendChild(pageHead('Engagement settings', 'The formula weights, level cutoffs, recommendation thresholds and routing. Changes are versioned: you save a new version, preview its effect, and only then activate it.'));
  const active = await get('/configurations/active');
  const versions = h('div', { 'aria-live': 'polite' });
  const previewBox = h('div', { 'aria-live': 'polite' });
  const num = (v, a = {}) => h('input', { type: 'number', step: 'any', value: v, ...a });
  const s = active.settings;
  const w = { attendance: num(s.scoring.weights.attendance, { min: 0, max: 1 }), academic: num(s.scoring.weights.academic, { min: 0, max: 1 }), study: num(s.scoring.weights.study, { min: 0, max: 1 }) };
  const sc = { ref: num(s.scoring.study_reference_hours, { min: 1, max: 168 }), low: num(s.scoring.level_low_below, { min: 0, max: 100 }), high: num(s.scoring.level_high_at_or_above, { min: 0, max: 100 }) };
  const th = { attendance: num(s.rules.thresholds.attendance, { min: 0, max: 100 }), academic: num(s.rules.thresholds.academic, { min: 0, max: 100 }), study: num(s.rules.thresholds.study, { min: 0, max: 100 }) };
  const ru = { esc: num(s.rules.escalate_at_concerns, { min: 1, max: 3, step: 1 }), comp: h('input', { type: 'checkbox', id: 'cmp', checked: s.rules.include_component_detail }) };
  const routeGrid = h('ul', {}, Object.entries(s.routing).filter(([rule]) => rule in RULE_LABEL).map(([rule, roles]) => h('li', {}, `${RULE_LABEL[rule]}: ${roles.map((r) => ROLE_LABEL[r]).join(', ')}`)));
  const sumNote = h('p', { class: 'small', 'aria-live': 'polite' });
  const updateSum = () => {
    const t = Number(w.attendance.value) + Number(w.academic.value) + Number(w.study.value);
    sumNote.textContent = `Weights add up to ${t.toFixed(4)}${Math.abs(t - 1) < 1e-9 ? ' ✓' : ' – they must add up to exactly 1.'}`;
    sumNote.className = `small ${Math.abs(t - 1) < 1e-9 ? '' : 'muted'}`;
  };
  Object.values(w).forEach((i) => i.addEventListener('input', updateSum)); updateSum();

  const collect = () => {
    const wv = (k) => Number(w[k].value);
    const routing = s.routing;   // fixed by the role responsibilities
    return {
      scoring: { weights: { attendance: wv('attendance'), academic: wv('academic'), study: wv('study') }, study_reference_hours: Number(sc.ref.value),
        level_low_below: Number(sc.low.value), level_high_at_or_above: Number(sc.high.value) },
      rules: { thresholds: { attendance: Number(th.attendance.value), academic: Number(th.academic.value), study: Number(th.study.value) }, escalate_at_concerns: Number(ru.esc.value),
        watch_margin: s.rules.watch_margin, positive_feedback: s.rules.positive_feedback, include_component_detail: ru.comp.checked, follow_up_days: s.rules.follow_up_days },
      routing,
    };
  };
  const note = h('input', { type: 'text', maxlength: 500, placeholder: 'What is this version for?' });

  async function preview() {
    clear(previewBox);
    previewBox.appendChild(h('p', { class: 'loading' }, 'Calculating the effect on all students…'));
    try {
      const p = await post('/configurations/preview', { settings: collect() });
      clear(previewBox);
      const rowsLv = ['Low', 'Medium', 'High'].map((k) => ({ k, cur: p.current.levels[k], now: p.proposed.levels[k] }));
      const rules = [...new Set([...Object.keys(p.current.recommendations_by_rule), ...Object.keys(p.proposed.recommendations_by_rule)])].sort();
      previewBox.appendChild(h('section', { class: 'card', 'aria-labelledby': 'pv' }, h('h2', { id: 'pv' }, 'Preview: effect of the proposed settings'),
        h('p', { class: 'muted' }, `Nothing has been saved or changed. ${int(p.students)} students were evaluated. ${int(p.students_changing_level)} would change level${p.students_changing_level ? ` (${Object.entries(p.level_changes).map(([k, v]) => `${k}: ${int(v)}`).join('; ')})` : ''}.`),
        dataTable([{ label: 'Engagement level', render: (r) => r.k }, { label: 'Students now', num: true, render: (r) => int(r.cur) }, { label: 'Students with proposed settings', num: true, render: (r) => int(r.now) },
          { label: 'Change', num: true, render: (r) => `${r.now - r.cur > 0 ? '+' : ''}${int(r.now - r.cur)}` }], rowsLv, { caption: 'Level counts' }),
        h('h3', {}, 'Recommendations'),
        dataTable([{ label: 'Type', render: (r) => RULE_LABEL[r] || r }, { label: 'Active now', num: true, render: (r) => int(p.current.recommendations_by_rule[r] || 0) },
          { label: 'With proposed settings', num: true, render: (r) => int(p.proposed.recommendations_by_rule[r] || 0) }], rules, { caption: 'Recommendations by type' }),
        h('p', {}, `Students with an action recommendation: ${int(p.current.students_with_action)} now, ${int(p.proposed.students_with_action)} with the proposed settings.`)));
    } catch (err) { clear(previewBox); previewBox.appendChild(errorNotice(err)); }
  }

  async function loadVersions() {
    clear(versions);
    try {
      const list = await get('/configurations');
      versions.appendChild(dataTable([
        { label: 'Version', num: true, render: (v) => v.id }, { label: 'Created', render: (v) => when(v.created_at) }, { label: 'Note', render: (v) => v.note || '–' },
        { label: 'Weights A / P / S', render: (v) => ['attendance', 'academic', 'study'].map((k) => v.settings.scoring.weights[k]).join(' / ') },
        { label: 'Level cutoffs', render: (v) => `${v.settings.scoring.level_low_below} / ${v.settings.scoring.level_high_at_or_above}` },
        { label: 'Status', render: (v) => v.is_active ? h('span', { class: 'badge high' }, 'Active') : h('span', { class: 'badge neutral' }, 'Inactive') },
        { label: '', render: (v) => v.is_active ? '' : h('button', { class: 'secondary', onclick: () => activate(v) }, 'Activate') },
      ], list.slice().reverse(), { caption: 'Configuration versions' }));
    } catch (err) { versions.appendChild(errorNotice(err)); }
  }
  async function activate(v) {
    if (!(await confirmDialog(`Activate version ${v.id}?`, 'Every student’s score, level and recommendations will be recomputed with these settings. Recommendations whose concern no longer applies disappear.', 'Activate and recompute', true))) return;
    try { const r = await post(`/configurations/${v.id}/activate`); toast(`Version ${v.id} is active. ${int(r.students)} students recomputed.`, 'ok'); setTimeout(() => location.reload(), 900); }
    catch (err) { toast(err.message, 'error'); }
  }

  main.appendChild(h('form', { class: 'stack', onsubmit: (e) => e.preventDefault() },
    h('section', { class: 'card' }, h('h2', {}, 'Engagement Percentage formula'),
      h('div', { class: 'fieldgrid' }, field('Attendance weight', w.attendance), field('Academic performance weight', w.academic), field('Study Commitment weight', w.study),
        field('Study reference (hours per week)', sc.ref, 'Study Commitment = hours ÷ this × 100, capped at 100.')), sumNote,
      h('div', { class: 'fieldgrid' }, field('Low engagement below', sc.low), field('High engagement at or above', sc.high))),
    h('section', { class: 'card' }, h('h2', {}, 'Recommendation rules'),
      h('p', { class: 'muted small' }, 'A dimension is a concern when its 0–100 score is strictly below its threshold.'),
      h('div', { class: 'fieldgrid' }, field('Attendance concern below', th.attendance), field('Academic concern below', th.academic), field('Study concern below', th.study),
        field('Raise priority at this many concerns', ru.esc)),
      h('div', { class: 'checkrow' }, ru.comp, h('label', { for: 'cmp' }, 'Name the weakest grade component in academic recommendations'))),
    h('section', { class: 'card' }, h('h2', {}, 'Who is responsible for each recommendation type'),
      h('p', { class: 'muted small' }, 'Fixed by the role responsibilities: academic grade concerns go to the Academic Advisor; attendance, Engagement Percentage and Study Commitment concerns go to the Instructor. Staff see the recommendations of their assigned students, and only for data their role may view.'), routeGrid),
    h('section', { class: 'card' }, h('h2', {}, 'Preview and save'),
      h('div', { class: 'actions' }, h('button', { type: 'button', onclick: preview }, 'Preview effect'), field('Note for the new version', note),
        h('button', { type: 'button', class: 'secondary', onclick: async () => {
          try { const v = await post('/configurations', { settings: collect(), note: note.value.trim() }); toast(`Saved as version ${v.id}. It is not active yet.`, 'ok'); loadVersions(); }
          catch (err) { toast(err.message, 'error'); }
        } }, 'Save as new version')))));
  main.appendChild(previewBox);
  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'ver' }, h('h2', { id: 'ver' }, 'Versions'), versions));
  await loadVersions();
}
