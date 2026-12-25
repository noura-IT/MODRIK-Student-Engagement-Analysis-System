import { post, get } from '../api.js';
import { h, field, errorNotice, toast, pageHead, clear, brandLogo } from '../ui.js';

export function mountLogin({ message, onSuccess }) {
  const out = h('div', { 'aria-live': 'polite' }, message ? h('div', { class: 'notice warn' }, message) : null);
  const user = h('input', { type: 'text', name: 'username', autocomplete: 'username', required: true, autocapitalize: 'none', spellcheck: 'false' });
  const pw = h('input', { type: 'password', name: 'password', autocomplete: 'current-password', required: true });
  const btn = h('button', { type: 'submit' }, 'Sign in');
  const form = h('form', { class: 'stack', novalidate: true, onsubmit: async (e) => {
    e.preventDefault();
    clear(out);
    if (!user.value.trim() || !pw.value) { out.appendChild(h('div', { class: 'notice error', role: 'alert' }, 'Enter your username and password.')); return; }
    btn.disabled = true;
    try {
      const me = await post('/auth/login', { username: user.value.trim(), password: pw.value });
      pw.value = '';
      await onSuccess(me);
    } catch (err) {
      pw.value = '';
      out.appendChild(h('div', { class: 'notice error', role: 'alert' }, err.status === 429 ? 'Too many attempts. Please wait a few minutes and try again.'
        : err.status === 401 ? 'Invalid username or password.' : err.message));
      pw.focus();
    } finally { btn.disabled = false; }
  } }, field('Username', user), field('Password', pw), btn);
  return h('div', { class: 'loginwrap' }, h('main', { id: 'main', class: 'card logincard' },
    brandLogo('brandlogo login'), h('span', { class: 'wordmark' }, 'MODRIK'), h('p', { class: 'tagline' }, 'Student Engagement Analysis System'),
    h('h1', { class: 'visually-hidden', id: 'pagetitle' }, 'Sign in'), out, form,
    h('p', { class: 'muted small' }, 'Accounts are created by an administrator. New accounts must change their temporary password at first sign-in.')));
}

export function passwordForm({ forced, onDone }) {
  const cur = h('input', { type: 'password', autocomplete: 'current-password', required: true });
  const next = h('input', { type: 'password', autocomplete: 'new-password', required: true });
  const again = h('input', { type: 'password', autocomplete: 'new-password', required: true });
  const out = h('div', { 'aria-live': 'polite' });
  const btn = h('button', { type: 'submit' }, 'Change password');
  const form = h('form', { class: 'stack', novalidate: true, onsubmit: async (e) => {
    e.preventDefault(); clear(out);
    if (next.value !== again.value) { out.appendChild(h('div', { class: 'notice error', role: 'alert' }, 'The new passwords do not match.')); return; }
    btn.disabled = true;
    try {
      await post('/auth/change-password', { current_password: cur.value, new_password: next.value });
      toast('Password changed. Please sign in again.', 'ok');
      onDone();
    } catch (err) {
      out.appendChild(errorNotice(err));
    } finally { cur.value = ''; next.value = ''; again.value = ''; btn.disabled = false; }
  } },
  field(forced ? 'Temporary password' : 'Current password', cur),
  field('New password', next, 'At least 12 characters. Not a common or predictable password, and it must not contain your username.'),
  field('Repeat new password', again), out, btn);
  return form;
}

export function mountPasswordChange({ forced, me, onDone }) {
  return h('div', { class: 'loginwrap' }, h('main', { id: 'main', class: 'card logincard' },
    h('span', { class: 'wordmark' }, 'MODRIK'),
    h('h1', { id: 'pagetitle', class: 'visually-hidden' }, 'Change your password'),
    h('div', { class: 'notice warn' }, `Welcome, ${me.full_name}. You are using a temporary password, so you must choose a new one before continuing.`),
    passwordForm({ forced, onDone })));
}

export async function mountAccount(main, ctx) {
  const me = ctx.me;
  main.appendChild(pageHead('My account', 'Your sign-in details and password.'));
  main.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Profile'), h('dl', { class: 'kv' },
    h('dt', {}, 'Name'), h('dd', {}, me.full_name), h('dt', {}, 'Username'), h('dd', {}, me.username),
    h('dt', {}, 'Role'), h('dd', {}, { administrator: 'Administrator', instructor: 'Instructor', academic_advisor: 'Academic Advisor', department_coordinator: 'Coordinator' }[me.role]))));
  main.appendChild(h('section', { class: 'card' }, h('h2', {}, 'Change password'),
    h('p', { class: 'muted' }, 'Changing your password signs you out everywhere, including this device.'),
    passwordForm({ forced: false, onDone: () => { location.reload(); } })));
}
