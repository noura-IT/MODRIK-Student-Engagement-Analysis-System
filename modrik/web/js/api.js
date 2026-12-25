// Thin client for the MODRIK API. Cookies carry the session; every request adds the CSRF header the server requires.
export class ApiError extends Error {
  constructor(status, detail, problems) {
    super(detail || `request failed (${status})`);
    this.status = status;
    this.detail = detail;
    this.problems = problems || [];
  }
}

export function qs(params) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : '';
}

async function parse(resp) {
  const text = await resp.text();
  try { return text ? JSON.parse(text) : null; } catch { return text; }
}

export async function api(method, path, body) {
  const init = { method, credentials: 'same-origin', headers: { 'X-Requested-With': 'modrik' } };
  if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
  let resp;
  try { resp = await fetch(`/api/v1${path}`, init); }
  catch { throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.'); }
  const data = await parse(resp);
  if (!resp.ok) {
    let detail = data && (data.detail || data.error) ? String(data.detail || data.error) : `request failed (${resp.status})`;
    const problems = data && data.problems ? data.problems.map((p) => `${p.loc.slice(1).join('.')}: ${p.msg}`) : [];
    if (problems.length) detail = problems.join('; ');
    if (resp.status === 401 && path !== '/auth/login') window.dispatchEvent(new CustomEvent('modrik:unauthorized'));
    throw new ApiError(resp.status, detail, problems);
  }
  return data;
}

export const get = (path, params) => api('GET', path + qs(params));
export const post = (path, body) => api('POST', path, body === undefined ? {} : body);
export const patch = (path, body) => api('PATCH', path, body);
export const put = (path, body) => api('PUT', path, body);
export const del = (path, body) => api('DELETE', path, body);

/** Reads a binary response (for example a PDF report) into memory through the authenticated API, so it can be shown inside the page. */
export async function getBlob(path) {
  let resp;
  try { resp = await fetch(`/api/v1${path}`, { credentials: 'same-origin', headers: { 'X-Requested-With': 'modrik' } }); }
  catch { throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.'); }
  if (!resp.ok) {
    const data = await parse(resp);
    throw new ApiError(resp.status, data && (data.detail || data.error) ? String(data.detail || data.error) : 'The report could not be created.');
  }
  return resp.blob();
}

export async function downloadText(path, filename) {
  const resp = await fetch(`/api/v1${path}`, { credentials: 'same-origin', headers: { 'X-Requested-With': 'modrik' } });
  if (!resp.ok) throw new ApiError(resp.status, 'download failed');
  const blob = new Blob([await resp.text()], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
