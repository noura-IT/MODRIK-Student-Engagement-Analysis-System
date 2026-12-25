// Student search box with live suggestions. As the user types, the best matches (ranked by the server) appear under the
// box: name, ID and department, so the right student can be chosen even when several share a name.
// Keyboard: Arrow keys move through the suggestions, Enter opens the highlighted one (or applies the search), Escape closes.
import { get } from './api.js';
import { h, clear, int } from './ui.js';

let counter = 0;

export function studentSearch({ placeholder = 'Name or ID', value = '', onPick, onType, onSubmit, delay = 200 } = {}) {
  const listId = `suggest-${++counter}`;
  const input = h('input', { type: 'search', placeholder, value, autocomplete: 'off', spellcheck: 'false', role: 'combobox',
    'aria-autocomplete': 'list', 'aria-expanded': 'false', 'aria-controls': listId });
  const list = h('ul', { class: 'suggest', id: listId, role: 'listbox', hidden: true });
  const status = h('div', { class: 'visually-hidden', 'aria-live': 'polite' });
  const box = h('div', { class: 'searchbox' }, input, list, status);
  let timer = null, seq = 0, active = -1, items = [];

  const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); active = -1; };
  const highlight = (i) => {
    active = i;
    [...list.querySelectorAll('[role=option]')].forEach((li, k) => li.setAttribute('aria-selected', String(k === i)));
    if (i >= 0) input.setAttribute('aria-activedescendant', `${listId}-${i}`); else input.removeAttribute('aria-activedescendant');
  };
  const pick = (it) => { close(); if (onPick) onPick(it); };

  function render(d, q) {
    clear(list); items = d.items;
    if (!d.items.length) {
      list.appendChild(h('li', { class: 'empty' }, `No students match “${q}”.`));
      status.textContent = 'No matching students.';
    } else {
      d.items.forEach((it, i) => list.appendChild(h('li', { role: 'option', id: `${listId}-${i}`, 'aria-selected': 'false',
        onmousedown: (e) => { e.preventDefault(); pick(it); } },
        h('span', { class: 'who' }, it.name || it.student_id), h('span', { class: 'meta' }, [it.name ? it.student_id : null, it.department].filter(Boolean).join(' · ')),
        it.approximate ? h('span', { class: 'approx' }, 'similar') : null)));
      if (d.total > d.items.length) list.appendChild(h('li', { class: 'more' }, `${int(d.total)} matches. Keep typing to narrow down, or press Enter to see them all in the list.`));
      status.textContent = `${d.total} matching students.`;
    }
    list.hidden = false; input.setAttribute('aria-expanded', 'true'); active = -1;
  }

  async function suggest() {
    const q = input.value.trim();
    if (q.length < 2) { close(); return; }
    const mine = ++seq;
    try {
      const d = await get('/students/search', { q, limit: 8 });
      if (mine === seq && input.value.trim() === q) render(d, q);     // ignore answers to older keystrokes
    } catch { if (mine === seq) close(); }
  }

  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => { suggest(); if (onType) onType(input.value.trim()); }, delay);
  });
  input.addEventListener('keydown', (e) => {
    const n = items.length;
    if (e.key === 'ArrowDown' && !list.hidden && n) { e.preventDefault(); highlight((active + 1) % n); }
    else if (e.key === 'ArrowUp' && !list.hidden && n) { e.preventDefault(); highlight((active - 1 + n) % n); }
    else if (e.key === 'Enter') {
      if (!list.hidden && active >= 0) { e.preventDefault(); pick(items[active]); }
      else { clearTimeout(timer); close(); if (onSubmit) { e.preventDefault(); onSubmit(input.value.trim()); } }
    } else if (e.key === 'Escape') close();
  });
  input.addEventListener('blur', () => setTimeout(close, 150));
  input.addEventListener('focus', () => { if (items.length && input.value.trim().length >= 2) { list.hidden = false; input.setAttribute('aria-expanded', 'true'); } });
  return { box, input };
}
