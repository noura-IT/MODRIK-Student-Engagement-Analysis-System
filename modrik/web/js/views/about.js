import { get } from '../api.js';
import { h, pageHead, dataTable, fmt, day } from '../ui.js';

export async function mountAbout(main) {
  const a = await get('/about');
  const sc = a.scoring, w = sc.weights, ml = a.machine_learning;
  const pctw = (x) => `${Math.round(x * 1000) / 10}%`;
  // An invented student, clearly not real: shows how the numbers combine under the ACTIVE settings.
  const ex = { attendance: 80, total: 70, hours: 15 };
  const study = Math.min((ex.hours / sc.study_reference_hours) * 100, 100);
  const score = w.attendance * ex.attendance + w.academic * ex.total + w.study * study;
  const level = score < sc.level_low_below ? 'Low' : score >= sc.level_high_at_or_above ? 'High' : 'Medium';

  main.appendChild(pageHead('About MODRIK', `Methodology and calculations, based on the active settings (version ${a.configuration.id}, saved ${day(a.configuration.created_at)}).`));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a1' }, h('h2', { id: 'a1' }, 'What MODRIK is'),
    h('p', {}, 'MODRIK is a Student Engagement Analysis System for universities. It combines three measurable criteria taken from institutional records (attendance, academic performance and study commitment) into one explained measure, the Engagement Percentage, and classifies every student into an Engagement Level. It then points university staff to the students who may need attention and explains why.'),
    h('p', {}, 'The system is multi-criteria by design: no single indicator decides. A student with good grades can still have a low attendance, and a regular attendee can still be struggling in assessments, so each criterion is examined on its own and in the combined percentage.')));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a2' }, h('h2', { id: 'a2' }, 'Purpose of the system'),
    h('ul', {}, h('li', {}, 'Give staff one consistent, transparent measure of student engagement instead of separate, subjective impressions.'),
      h('li', {}, 'Identify early the students whose attendance, grades or study effort fall below the expected level, so that support can start before problems grow.'),
      h('li', {}, 'Send each concern to the person responsible: academic grade concerns to the Academic Advisor; attendance, study and low-percentage concerns to the Instructor.'),
      h('li', {}, 'Give academic management university-wide and department-level statistics and comparisons, without exposing individual students.'),
      h('li', {}, 'Protect student data: every role sees only the students and fields that belong to its responsibility, and reports contain only permitted data.'))));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a3' }, h('h2', { id: 'a3' }, 'How the Engagement Percentage is calculated'),
    h('p', {}, 'The Engagement Percentage is a weighted sum of three criteria, each on a scale from 0 to 100:'),
    dataTable([
      { label: 'Component', render: (r) => r.name }, { label: 'Weight', num: true, render: (r) => r.weight }, { label: 'What it measures', render: (r) => r.what },
    ], [
      { name: 'Attendance', weight: pctw(w.attendance), what: 'The student’s attendance percentage.' },
      { name: 'Academic performance', weight: pctw(w.academic), what: 'The Total Grade: a weighted sum of the six graded components (midterm, final, assignments, quizzes, participation and projects).' },
      { name: 'Study Commitment', weight: pctw(w.study), what: `Weekly study hours as a share of a ${sc.study_reference_hours}-hour reference, never more than 100.` },
    ], { caption: 'Engagement components and weights' }),
    h('p', { class: 'mono' }, `Engagement Percentage = ${pctw(w.attendance)} × Attendance + ${pctw(w.academic)} × Academic performance + ${pctw(w.study)} × Study Commitment`),
    h('p', { class: 'mono' }, `Study Commitment = (weekly study hours ÷ ${sc.study_reference_hours}) × 100, capped at 100`),
    h('p', {}, 'The value is calculated with full precision. ', sc.rounding),
    h('h3', {}, 'Worked example (an invented student, not real data)'),
    h('p', {}, `Attendance ${ex.attendance}, Total Grade ${ex.total} and ${ex.hours} study hours per week give a Study Commitment of ${fmt(study)}. `
      + `The Engagement Percentage is ${fmt(w.attendance * ex.attendance)} + ${fmt(w.academic * ex.total)} + ${fmt(w.study * study)} = ${fmt(score)}, which is ${level}.`),
    h('p', { class: 'muted' }, 'The weights, the study reference and the level cutoffs are settings that only an administrator can change, as a new saved version that is previewed before it is activated.')));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a4' }, h('h2', { id: 'a4' }, 'Engagement levels'),
    h('p', {}, 'The Engagement Level is a separate classification that is assigned directly from the Engagement Percentage and fixed cutoffs.'),
    dataTable([
      { label: 'Level', render: (r) => h('strong', {}, r.level) }, { label: 'Engagement Percentage', render: (r) => r.range }, { label: 'Meaning', render: (r) => r.meaning },
    ], [
      { level: 'High', range: `${sc.level_high_at_or_above} or above`, meaning: 'Strong engagement across the measured criteria. No action is needed beyond normal monitoring.' },
      { level: 'Medium', range: `${sc.level_low_below} up to, but not including, ${sc.level_high_at_or_above}`, meaning: 'Acceptable overall engagement with room for improvement. Individual criteria may still raise their own concerns.' },
      { level: 'Low', range: `below ${sc.level_low_below}`, meaning: 'Engagement is below the expected minimum. The student is flagged for the responsible staff member, with the reason and a suggested action.' },
    ], { caption: 'Engagement levels' }),
    h('p', {}, sc.boundary_rule)));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a5' }, h('h2', { id: 'a5' }, 'Concerns and recommendations'),
    h('p', {}, 'Besides the combined percentage, each criterion is compared with its own threshold. When attendance, academic grades or study commitment fall below the threshold, or the Engagement Percentage is Low, MODRIK raises a concern for that student, states the reason and suggests an action. Recommendations are simple rules, not predictions; a recommendation disappears by itself when its concern no longer applies, and a PDF report can be created from it.'),
    h('p', { class: 'muted' }, 'Staff see only recommendations about their assigned students and only for data their role is allowed to see.')));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a6' }, h('h2', { id: 'a6' }, 'Limits of the method'),
    h('ul', {}, a.limitations.map((t) => h('li', {}, t)))));

  main.appendChild(h('section', { class: 'card', 'aria-labelledby': 'a7' }, h('h2', { id: 'a7' }, 'Why a formula and not machine learning'),
    h('p', {}, h('strong', {}, ml.decision)), h('p', {}, ml.why), h('p', {}, ml.experiments),
    h('ul', {}, ml.results.map((t) => h('li', {}, t))),
    h('p', {}, h('strong', {}, 'Conclusion: '), ml.conclusion)));
}
