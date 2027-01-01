export const entry = '/practice/desktop/';
export const passwordPath = entry + 'password';
export const title = 'Sage Path · 学习桌';
export const partition = 'sage-path-lab';
export const serviceOrigin = 'https://desk.studytracker.xin';

export type InstalledTarget =
  | {kind: 'trial'; origin: string; ca: string}
  | {kind: 'release'; origin: typeof serviceOrigin; ca?: never};

// Read only from the app archive. A release never accepts a lab certificate.
export function installedTarget(value: unknown): InstalledTarget {
  if (value && typeof value === 'object') {
    const data = value as Record<string, unknown>;
    if (data.kind === 'release' && data.origin === serviceOrigin && Object.keys(data).length === 2)
      return {kind: 'release', origin: serviceOrigin};
    if (data.kind === 'trial' && typeof data.ca === 'string' && data.ca.length > 0 &&
        Object.keys(data).length === 3)
      return {kind: 'trial', origin: validateSecureOrigin(data.origin), ca: data.ca};
  }
  throw new Error('Invalid packaged destination');
}

export function validateOrigin(raw: unknown): string {
  if (typeof raw === 'string' && /^http:\/\/127\.0\.0\.1:[1-9]\d{3,4}$/.test(raw)) {
    const url = new URL(raw);
    if (url.origin === raw && Number(url.port) >= 1024) return raw;
  }
  throw new Error('Missing or invalid lab origin');
}

// Loopback HTTPS requires a CA from the lab ticket or the packaged trial.
export function validateSecureOrigin(raw: unknown): string {
  if (typeof raw === 'string' && /^https:\/\/127\.0\.0\.1:[1-9]\d{3,4}$/.test(raw)) {
    const url = new URL(raw);
    if (url.origin === raw && Number(url.port) >= 1024) return raw;
  }
  throw new Error('Missing or invalid secure lab origin');
}

function parse(raw: string, origin: string): URL | undefined {
  if (!raw.startsWith(origin + '/')) return undefined;
  try {
    const url = new URL(raw);
    if (url.origin !== origin || url.username || url.password) return undefined;
    if (origin === serviceOrigin) return url;
    if (url.protocol === 'https:') validateSecureOrigin(origin);
    else validateOrigin(origin);
    return url;
  } catch { /* malformed URLs are denied */ }
}

const exam = /^([/]practice[/]desktop[/]exams[/][1-9][0-9]{0,14})(?:[/]|$)/;
export function examPath(path: string) { return path.match(exam)?.[1]; }

const words = entry + 'words/';
const taskWords = words + 'tasks/[1-9][0-9]{0,14}';
const dailyWords = words + 'review';
const wordPage = new RegExp('^(?:' + taskWords + '|' + dailyWords + ')$');
const wordMedia = new RegExp('^(?:' + taskWords + '|' + dailyWords + ')/audio/[a-f0-9]{64}$');
const wordAction = /^(sync|recover|review\/(?:claim|answers|corrections|settle))$/;
function allowWords(path: string, method: string): boolean {
  const match = path.match(/^(.*?\/words\/(?:tasks\/[0-9]+|review))\/(.+)$/);
  if (!match?.[1] || !match[2] || !wordPage.test(match[1])) return false;
  const action = match[2];
  if (method === 'GET') return action === 'state';
  return method === 'POST' && (wordAction.test(action) || (match[1] === dailyWords
    ? action === 'review/continue' : /^(familiarity|answers|corrections|settle)$/.test(action)));
}

const qr = '/api/practice/qr-login/';
function allowQr(url: URL, method: string): boolean {
  const action = url.pathname.slice(qr.length);
  if (method === 'GET') return action === 'status' && /^\?ticket=[1-9][0-9]{0,14}$/.test(url.search);
  return method === 'POST' && !url.search && /^(?:create|consume|browser\/cancel)$/.test(action);
}

const passage = '/practice/desktop/reading/[1-9][0-9]{0,14}/ielts[1-9][0-9]?_test[1-4]_reading/[1-3]';
const section = '/practice/desktop/listening/[1-9][0-9]{0,14}/(?:ielts[1-9][0-9]?_test[1-4]|ielts12_test[5-8])/[1-4]';
const audio = new RegExp('^' + section + '/audio/[a-f0-9]{64}$');
const assignment = '(?:' + passage + '|' + section + ')';
const paper = new RegExp('^' + assignment + '$');
const submit = new RegExp('^' + assignment + '/submit$');
const receipt = new RegExp('^' + assignment + '/submission$');

export function pageAllowed(raw: string, origin: string, installed = false): boolean {
  const url = parse(raw, origin);
  if (!url) return false;
  return raw === origin + url.pathname &&
    (examPath(url.pathname) === url.pathname || url.pathname === entry || url.pathname === entry + 'logout' ||
     url.pathname === '/login' || wordPage.test(url.pathname) || paper.test(url.pathname) ||
     (installed && url.protocol === 'https:' && url.pathname === passwordPath));
}

const api = new Set(['tasks', 'recent', 'mock-exams', 'history', 'identity'].map(name => '/api/practice/' + name));
const assets = /^\/static\/(?:brand|css|js|vendor)\/[a-zA-Z0-9_/-]+\.(?:css|js|svg|png|jpg|json|woff2)$/;

export function allowRequest(origin: string, raw: string, method: string, type: string, installed = false): boolean {
  const url = parse(raw, origin);
  if (!url) return false;
  if (type === 'mainFrame') {
    return pageAllowed(raw, origin, installed) &&
      (method === 'GET' || (method === 'POST' && (url.pathname === '/login' || url.pathname === passwordPath)));
  }
  if (type === 'subFrame' || raw !== origin + url.pathname + url.search + url.hash) return false;
  if (url.hash && (!url.pathname.endsWith('.svg') || !/^#[a-zA-Z0-9_-]+$/.test(url.hash))) return false;
  const base = examPath(url.pathname);
  if (base) {
    if (url.search || url.hash) return false;
    const path = url.pathname.slice(base.length);
    if (method === 'POST') return type === 'xhr' &&
      (path === '/listening/complete' ||
       /^[/](listening|reading)[/](prepare|start|resume|event|save|submit|expire)$/.test(path));
    if (method !== 'GET' && method !== 'HEAD') return false;
    return type === 'media' ? /^[/]listening[/]audio[/][1-4]$/.test(path)
      : type === 'image' && /^[/](listening|reading)[/]image[/][1-9][0-9]?$/.test(path);
  }
  if (url.pathname.startsWith(words)) {
    if (wordMedia.test(url.pathname))
      return type === 'media' && !url.search && (method === 'GET' || method === 'HEAD');
    return type === 'xhr' && !url.search && allowWords(url.pathname, method);
  }
  if (url.pathname.startsWith(qr)) return type === 'xhr' && allowQr(url, method);
  if (submit.test(url.pathname)) return type === 'xhr' && method === 'POST' && !url.search;
  if (receipt.test(url.pathname)) return type === 'xhr' && method === 'GET' &&
    (!url.search || /^\?round_id=[a-zA-Z0-9_-]{1,96}$/.test(url.search));
  if (method !== 'GET' && method !== 'HEAD') return false;
  if (audio.test(url.pathname)) return type === 'media' && !url.search;
  if (api.has(url.pathname)) return type === 'xhr' && (!url.search ||
    (url.pathname === '/api/practice/history' && url.search === '?limit=10'));
  return assets.test(url.pathname) && (!url.search || /^\?v=[a-zA-Z0-9_.-]+$/.test(url.search));
}

export function channelHeaders(origin: string, raw: string, method: string, type: string,
                               headers: Record<string, string>, version: string, installed = false, resume = false) {
  if (!allowRequest(origin, raw, method, type, installed)) return undefined;
  const client = 'X-StudyTracker-Client';
  const password = 'X-StudyTracker-Password';
  const keep = 'X-StudyTracker-Resume';
  const listening = 'X-StudyTracker-Listening';
  // Strip capability headers on every request, including redirects and older lab sessions.
  const filtered = Object.entries(headers).filter(([key]) =>
    ![client, password, keep, listening].some(name => key.toLowerCase() === name.toLowerCase()));
  const result: Record<string, string> = { ...Object.fromEntries(filtered), [client]: 'desktop/' + version };
  // Older builds refuse Cambridge 12 tests 5–8 at navigation time.
  if (type === 'xhr' && method === 'GET' && raw === origin + '/api/practice/tasks') result[listening] = '1';
  if (installed && origin.startsWith('https://') && type === 'mainFrame' &&
      (raw === origin + entry || raw === origin + passwordPath)) result[password] = '1';
  if (resume && installed && origin === serviceOrigin && type === 'mainFrame' &&
      (raw === origin + entry || raw === origin + '/login')) result[keep] = '1';
  return result;
}
