export const entry = '/practice/desktop/';
export const title = 'Sage Path Lab · 隔离测试版';
export const partition = 'sage-path-lab';

export function validateOrigin(raw: unknown): string {
  if (typeof raw === 'string' && /^http:\/\/127\.0\.0\.1:[1-9]\d{3,4}$/.test(raw)) {
    const url = new URL(raw);
    if (url.origin === raw && Number(url.port) >= 1024) return raw;
  }
  throw new Error('Missing or invalid lab origin');
}

function parse(raw: string, origin: string): URL | undefined {
  if (!raw.startsWith(origin + '/')) return undefined;
  try {
    const url = new URL(raw);
    if (url.protocol === 'http:' && url.origin === origin && !url.username && !url.password) {
      return url;
    }
  } catch { /* malformed URLs are denied */ }
}

export function pageAllowed(raw: string, origin: string): boolean {
  const url = parse(raw, origin);
  if (!url) return false;
  return !url.search && !url.hash &&
    (url.pathname === entry || url.pathname === entry + 'logout' || url.pathname === '/login');
}

const api = new Set(['tasks', 'recent', 'mock-exams', 'history', 'identity'].map(name => '/api/practice/' + name));
const assets = /^\/static\/(?:brand|css|js|vendor)\/[a-zA-Z0-9_/-]+\.(?:css|js|svg|png|jpg|json|woff2)$/;

export function allowRequest(origin: string, raw: string, method: string, type: string): boolean {
  const url = parse(raw, origin);
  if (!url) return false;
  if (type === 'mainFrame') {
    return pageAllowed(raw, origin) &&
      (method === 'GET' || (method === 'POST' && url.pathname === '/login'));
  }
  if (type === 'subFrame' || (method !== 'GET' && method !== 'HEAD')) return false;
  return api.has(url.pathname) || assets.test(url.pathname);
}

export function channelHeaders(origin: string, raw: string, method: string, type: string,
                               headers: Record<string, string>, version: string) {
  if (!allowRequest(origin, raw, method, type)) return undefined;
  const client = 'X-StudyTracker-Client';
  const filtered = Object.entries(headers).filter(([key]) => key.toLowerCase() !== client.toLowerCase());
  return { ...Object.fromEntries(filtered), [client]: 'desktop/' + version };
}
