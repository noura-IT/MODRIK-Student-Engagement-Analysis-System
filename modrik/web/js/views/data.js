import { post, downloadText } from '../api.js';
import { h, pageHead, toast, confirmDialog, int } from '../ui.js';

export async function mount(main, ctx) {
  main.appendChild(pageHead('Dataset Update', 'Export the calculated results, refresh all calculations, and see how the dataset is imported.'));
  main.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Export scores'),
    h('p', {}, 'Downloads a CSV with every active student’s Attendance Score, Academic Performance Score, Study Commitment Score, Engagement Percentage and Engagement Level, using the active settings.'),
    h('p', { class: 'muted small' }, 'The file contains student IDs and scores but no names. Treat it as confidential.'),
    h('button', { onclick: async (e) => { e.currentTarget.disabled = true; try { await downloadText('/export/scores.csv', 'engagement_scores.csv'); toast('Export started.', 'ok'); } catch (err) { toast(err.message, 'error'); } finally { e.currentTarget.disabled = false; } } }, 'Download scores (CSV)')));
  main.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Recompute all scores'),
    h('p', {}, 'Recalculates every student’s score, level and recommendations from the stored records and the active settings. This normally happens automatically; use it if you suspect something is out of date.'),
    h('button', { class: 'secondary', onclick: async (e) => {
      if (!(await confirmDialog('Recompute all scores?', 'This re-evaluates every active student and updates recommendations.', 'Recompute'))) return;
      e.target.disabled = true;
      try { const r = await post('/recompute'); toast(`Recomputed ${int(r.students)} students.`, 'ok'); } catch (err) { toast(err.message, 'error'); } finally { e.target.disabled = false; }
    } }, 'Recompute now')));
  main.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Importing the dataset'),
    h('p', {}, 'The primary dataset is imported once from the command line, which checks the file’s SHA-256 fingerprint, validates every row and verifies the result. It is deliberately not available from this screen.'),
    h('p', { class: 'mono small' }, 'python -m modrik.cli import-dataset "<path to Students Performance Dataset.csv>"')));
}
