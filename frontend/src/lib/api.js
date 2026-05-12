const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

let accessToken = sessionStorage.getItem('sim_admin_token') || '';

export function setAccessToken(token) {
  accessToken = token || '';
  if (token) {
    sessionStorage.setItem('sim_admin_token', token);
  } else {
    sessionStorage.removeItem('sim_admin_token');
  }
}

export function oidcLoginUrl(provider) {
  const base = API_BASE.replace(/\/api\/v1\/?$/, '');
  return `${base}/api/v1/auth/oidc/${provider}/login`;
}

export async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has('content-type')) {
    headers.set('content-type', 'application/json');
  }
  if (accessToken) {
    headers.set('authorization', `Bearer ${accessToken}`);
  }
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    ...options,
    headers
  });
  const contentType = response.headers.get('content-type') || '';
  const body = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    throw new Error(formatApiError(body, response.status));
  }
  return body;
}

function formatApiError(body, status) {
  if (Array.isArray(body?.detail)) {
    return body.detail.map((item) => item.msg || JSON.stringify(item)).join('; ');
  }
  if (typeof body?.detail === 'string') {
    return body.detail;
  }
  if (body?.detail && typeof body.detail === 'object') {
    return JSON.stringify(body.detail);
  }
  if (typeof body?.error === 'string') {
    return body.error;
  }
  if (typeof body === 'string' && body) {
    return body;
  }
  return `Request failed with ${status}`;
}

export function reportUrl(path) {
  return `${API_BASE}${path}`;
}
