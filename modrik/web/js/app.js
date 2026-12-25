// MODRIK application shell: session check, role-based menu, hash routing.
import { get, post } from './api.js';
import { h, clear, ROLE_LABEL, toast, brandLogo } from './ui.js';
import { mountLogin, mountPasswordChange } from './views/account.js';

const app = document.getElementById('app');
const state = { me: null, departments: [] };

const ROUTES = [  // key = menu key from /me; view loaded on demand so each screen is its own module
  { key: 'university_statistics', path: 'overview', label: 'Overview', load: () => import('./views/overview.js') },
  { key: 'department_statistics', path: 'department', label: 'Department', load: () => import('./views/department.js') },
  { key: 'students', path: 'students', label: 'Students', load: () => import('./views/students.js') },
  { key: 'recommendations', path: 'recommendations', label: 'Recommendations', load: () => import('./views/recommendations.js') },
  { key: 'users', path: 'users', label: 'Users and assignments', load: () => import('./views/users.js') },
  { key: 'permissions', path: 'permissions', label: 'Roles and permissions', load: () => import('./views/permissions.js') },
  { key: 'configuration', path: 'settings', label: 'Engagement settings', load: () => import('./views/settings.js') },
  { key: 'audit', path: 'audit', label: 'Audit log', load: () => import('./views/audit.js') },
  { key: 'login_history', path: 'login-history', label: 'Login History', load: () => import('./views/history.js').then((m) => ({ mount: m.mountLogin })) },
  { key: 'logout_history', path: 'logout-history', label: 'Logout History', load: () => import('./views/history.js').then((m) => ({ mount: m.mountLogout })) },
  { key: 'data', path: 'data', label: 'Dataset Update', load: () => import('./views/data.js') },
];

export const ctx = {
  get me() { return state.me; },
  can: (perm) => Boolean(state.me && state.me.permissions[perm]),
  scope: (perm) => (state.me && state.me.permissions[perm]) || 'none',
  navigate: (hash) => { location.hash = hash; },
  get departments() { return state.departments; },
};

function allowedRoutes() {
  const keys = new Set(state.me.menu.map((m) => m.key));
  const role = state.me.role;
  return ROUTES.filter((r) => keys.has(r.key)).map((r) => {
    if (r.key === 'students' && role !== 'administrator') return { ...r, label: 'My Students' };
    if (r.key === 'university_statistics' && role === 'department_coordinator') return { ...r, label: 'University dashboard' };
    return r;
  });
}

function landing() { const r = allowedRoutes()[0]; return r ? r.path : 'account'; }

async function showLogin(message) {
  state.me = null;
  clear(app);
  app.appendChild(mountLogin({ message, onSuccess: async (me) => { state.me = me; await start(); } }));
}

async function showForcedPasswordChange() {
  clear(app);
  app.appendChild(mountPasswordChange({ forced: true, me: state.me, onDone: () => showLogin('Password changed. Please sign in with your new password.') }));
}

async function logout() {
  try { await post('/auth/logout'); } catch { /* the session may already be gone */ }
  showLogin('You have been signed out.');
}

function shell() {
  clear(app);
  const nav = h('nav', { class: 'sidenav', id: 'sidenav', 'aria-label': 'Main' }, h('a', { class: 'navbrand', href: `#/${landing()}`, 'aria-label': 'MODRIK home' }, brandLogo('brandlogo side')), h('ul', {}, [
    ...allowedRoutes().map((r) => h('li', {}, h('a', { href: `#/${r.path}`, 'data-route': r.path }, r.label))),
    h('li', {}, h('a', { href: '#/about', 'data-route': 'about' }, 'About')),
    h('li', {}, h('a', { href: '#/account', 'data-route': 'account' }, 'My account')),
  ]), h('div', { class: 'navfoot' }, h('button', { type: 'button', class: 'secondary signout', onclick: logout }, 'Sign out')));
  const deptName = state.me.role !== 'department_coordinator' && state.me.department_id ? (state.departments.find((d) => d.id === state.me.department_id) || {}).name : null;
  const toggle = h('button', { class: 'secondary navtoggle', 'aria-expanded': 'false', 'aria-controls': 'sidenav', onclick: (e) => {
    const open = nav.classList.toggle('open'); e.currentTarget.setAttribute('aria-expanded', String(open));
  } }, 'Menu');
  app.appendChild(h('div', { class: 'shell' },
    h('header', { class: 'topbar' }, toggle, h('a', { class: 'wordmark', href: `#/${landing()}`, 'aria-label': 'MODRIK home' }, 'MODRIK'), h('div', { class: 'spacer' }),
      h('div', { class: 'who' }, h('strong', {}, state.me.full_name), `${ROLE_LABEL[state.me.role] || state.me.role}${deptName ? ` · ${deptName}` : ''}`)),
    nav,
    h('main', { id: 'main', tabindex: '-1' })));
}

let navToken = 0;
async function route() {
  if (!state.me) return;
  const main = document.getElementById('main');
  if (!main) return;
  const hash = location.hash.replace(/^#\/?/, '') || landing();
  const [path, ...rest] = hash.split('/');
  document.querySelectorAll('.sidenav a').forEach((a) => {
    if (a.dataset.route === path) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  document.getElementById('sidenav').classList.remove('open');
  const token = ++navToken;
  clear(main);
  main.appendChild(h('p', { class: 'loading' }, 'Loading…'));
  try {
    let mod;
    if (path === 'account') mod = await import('./views/account.js').then((m) => ({ mount: m.mountAccount }));
    else if (path === 'about') mod = await import('./views/about.js').then((m) => ({ mount: m.mountAbout }));
    else {
      const r = allowedRoutes().find((x) => x.path === path);
      if (!r) { location.hash = `#/${landing()}`; return; }
      mod = await r.load();
    }
    if (token !== navToken) return;
    clear(main);
    await mod.mount(main, ctx, rest);
    const title = main.querySelector('#pagetitle');
    document.title = `${title ? title.textContent : 'MODRIK'} · MODRIK`;
    (title || main).focus({ preventScroll: true });
  } catch (err) {
    if (token !== navToken) return;
    clear(main);
    main.appendChild(h('div', { class: 'notice error', role: 'alert' }, err && err.message ? err.message : 'This screen could not be loaded.'));
  }
}

async function start() {
  try { state.departments = await get('/departments'); } catch { state.departments = []; }
  if (state.me.must_change_password) { await showForcedPasswordChange(); return; }
  shell();
  if (!location.hash) location.hash = `#/${landing()}`;
  await route();
}

window.addEventListener('hashchange', route);
window.addEventListener('modrik:unauthorized', () => { if (state.me) showLogin('Your session has ended. Please sign in again.'); });

(async function boot() {
  try {
    state.me = await get('/me');
    await start();
  } catch (err) {
    if (err.status === 401) showLogin();
    else { clear(app); app.appendChild(h('div', { class: 'loginwrap' }, h('div', { class: 'notice error' }, err.message))); }
  }
})();

export { toast };
