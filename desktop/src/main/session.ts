import { bindJournal, clearJournals } from './exam-journal';
import { app, session, type Session, type WebContents } from 'electron';
import { device, observe, withinExam } from './exam';
import { type Failure, offlinePage } from './offline';
import { allowRequest, channelHeaders, entry, examPath, installedTarget, partition, validateOrigin } from './policy';
import { RememberLogin } from './remember';
import { desktopResponse, rejectionReason, SecureLab } from './secure';

// A Mac window may close before a request even leaves the renderer. Keep only
// the intent and the latest request id, in the lifetime of this lab session.
const exits = new WeakMap<Session, number | null>();
export const signingOut = (isolated: Session) => exits.has(isolated);
export function beginLogout(isolated: Session) {
  if (!signingOut(isolated)) exits.set(isolated, null);
}

const labs = new WeakMap<Session, {origin: string, secure?: SecureLab, remember?: RememberLogin}>();
export function secureLab(isolated: Session, origin: string) {
  const lab = labs.get(isolated);
  if (!lab || lab.origin !== origin) throw Error();
  return lab.secure;
}

export function labSession(origin: string, labCaPem?: string) {
  if (app.isPackaged) throw Error();
  if (labCaPem === undefined) validateOrigin(origin);
  return configure(origin, partition, labCaPem);
}

export async function installedSession(build: unknown, expiredExam?: () => void) {
  if (!app.isPackaged) throw Error();
  const target = installedTarget(build);
  const name = target.kind === 'trial' ? 'persist:sage-path-trial' : 'persist:sage-path';
  const isolated = configure(target.origin, name, target.ca, expiredExam);
  // Always discard the cookie jar first. Only a release may restore one sealed login.
  await isolated.clearStorageData({storages: ['cookies']});
  const remember = labs.get(isolated)?.remember;
  await remember?.start();
  app.on('will-quit', () => {
    isolated.flushStorageData();
    // Preserve the previous full-relogin rule for a quit during a protected exam.
    if (remember && !signingOut(isolated) && withinExam(isolated, target.origin, target.origin + '/login', 'mainFrame'))
      remember.quit();
  });
  return isolated;
}

function configure(origin: string, name: string, labCaPem?: string, expiredExam?: () => void) {
  const installed = app.isPackaged;
  const isolated = session.fromPartition(name, { cache: false });
  // Never reconfigure a live partition with different hooks, trust or origin.
  if (labs.has(isolated)) throw Error();
  const secure = labCaPem === undefined ? undefined :
    new SecureLab(origin, labCaPem, isolated, () => signingOut(isolated));
  const remember = installed && !secure ? new RememberLogin(isolated) : undefined;
  labs.set(isolated, {origin, secure, remember});
  isolated.setPermissionCheckHandler(() => false);
  isolated.setPermissionRequestHandler((_contents, _permission, answer) => answer(false));
  isolated.setDevicePermissionHandler(() => false);
  isolated.setDisplayMediaRequestHandler((_request, answer) => answer(null));
  isolated.on('will-download', event => event.preventDefault());

  const id = device();
  const offline = offlinePage(origin);
  const recovery = offlinePage(origin, false, 'recovery');
  const retryExit = offlinePage(origin, true);
  const logout = origin + entry + 'logout';
  const isFallback = (url: string) => secure ? url === secure.page
    : signingOut(isolated) ? url === retryExit : url === offline || url === recovery;
  let expiry: ReturnType<typeof setTimeout> | undefined;
  function failedExit(requestId: number, contents?: WebContents | null, reason: Failure = 'connection') {
    if (exits.get(isolated) !== requestId) return;
    clearTimeout(expiry);
    // Retire this request before navigating. Its late response (and the
    // cancellation caused by loadURL) may not release or replace a later one.
    exits.set(isolated, null);
    if (secure) return secure.fail(contents, reason);
    if (contents && !contents.isDestroyed()) void contents.loadURL(retryExit).catch(() => {});
  }
  isolated.webRequest.onBeforeRequest(({ url, method, resourceType, id: requestId, webContents }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && isFallback(url)) return answer({});
    if (!allowRequest(origin, url, method, resourceType, installed) || !withinExam(isolated, origin, url, resourceType))
      return answer({ cancel: true });
    if (secure && !secure.permitted()) {
      answer({ cancel: true });
      if (resourceType === 'mainFrame') secure.fail(webContents);
      return;
    }
    if (resourceType === 'mainFrame' && url === logout) {
      clearTimeout(expiry);
      exits.set(isolated, requestId);
      expiry = setTimeout(() => failedExit(requestId, webContents), 8000);
    } else if (signingOut(isolated)) return answer({ cancel: true });
    remember?.before(url, method, requestId);
    answer({});
  });
  isolated.webRequest.onErrorOccurred(({ url, resourceType, id, webContents, error }) => {
    // Fetch, audio and background saves have their own recovery paths. Their
    // errors can also arrive late, after a different document has loaded.
    if (resourceType !== 'mainFrame') return;
    if (url === logout) return failedExit(id, webContents);
    if (secure && !signingOut(isolated) && url.startsWith(origin + '/') &&
        /^net::ERR_(?:CERT_|SSL_|CONNECTION_|INTERNET_DISCONNECTED|TIMED_OUT|FAILED|EMPTY_RESPONSE)/.test(error))
      secure.fail(webContents);
  });
  const { version } = require('../../package.json');
  isolated.webRequest.onBeforeSendHeaders(({ url, method, resourceType, requestHeaders }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && isFallback(url)) return answer({});
    if (secure && !secure.permitted()) return answer({ cancel: true });
    const headers = channelHeaders(origin, url, method, resourceType, requestHeaders, version, installed, remember?.available);
    if (headers && examPath(new URL(url).pathname)) {
      for (const key of Object.keys(headers)) if (key.toLowerCase() === 'x-desktop-device') delete headers[key];
      Object.assign(headers, { 'X-Desktop-Device': id });
    }
    answer(headers ? { requestHeaders: headers } : { cancel: true });
  });
  isolated.webRequest.onBeforeRedirect(({ id, url, resourceType, statusCode, redirectURL }) => {
    if (resourceType === 'mainFrame' && url === logout && exits.get(isolated) === id &&
        statusCode === 302 && redirectURL === origin + entry) {
      clearTimeout(expiry);
      exits.delete(isolated);
    }
  });
  isolated.webRequest.onHeadersReceived(({ url, responseHeaders, resourceType, statusCode, id, webContents }, answer) => {
    if (isFallback(url)) return answer({});
    if (url === logout && exits.get(isolated) !== id) return answer({cancel:true});
    if (secure || installed) {
      if ((secure && !secure.permitted()) || (signingOut(isolated) && url !== logout)) return answer({cancel:true});
      // Reject before any redirect, cookie, exam state or logout is accepted.
      if (!desktopResponse(origin, url, resourceType, statusCode, responseHeaders, installed)) {
        // A disabled dedicated host deliberately returns an unmarked 404.
        if (url === origin + entry && [401, 403, 404].includes(statusCode)) remember?.forget();
        answer({cancel:true});
        if (resourceType !== 'mainFrame') return;
        const reason = rejectionReason(statusCode);
        if (url === logout) return failedExit(id, webContents, reason);
        if (secure) return secure.fail(webContents, reason);
        if (webContents && !webContents.isDestroyed())
          void webContents.loadURL(offline).catch(() => {});
        return;
      }
    }
    remember?.response(url, id, statusCode, responseHeaders);
    const state = Object.entries(responseHeaders ?? {}).find(([k]) => k.toLowerCase() === 'x-desktop-exam');
    if (statusCode === 401) {
      // Only the server for this sitting can require a full application restart.
      // No exam state, journal or navigation permission changes on a refusal.
      if (installed && expiredExam && state?.[1]?.length === 1 && state[1][0] === 'login_required' &&
          (resourceType === 'mainFrame' || resourceType === 'xhr') && url.startsWith(origin + entry + 'exams/')) {
        const paper = examPath(new URL(url).pathname);
        if (paper && !withinExam(isolated, origin, origin + '/login', 'mainFrame') &&
            withinExam(isolated, origin, origin + paper, 'mainFrame')) expiredExam();
      }
    } else observe(isolated, origin, url, state?.[1]?.[0]);
    if (resourceType !== 'mainFrame') return answer({});
    const scope = Object.entries(responseHeaders ?? {}).find(([k]) => k.toLowerCase() === 'x-desktop-exam-scope');
    bindJournal(isolated, origin, url, scope?.[1]?.[0]);
    if (url === logout) {
      const target = Object.entries(responseHeaders ?? {}).find(([k]) => k.toLowerCase() === 'location')?.[1];
      const failed = () => {
        answer({cancel:true});
        failedExit(id, webContents);
      };
      if (statusCode !== 302 || target?.length !== 1 ||
          (target[0] !== entry && target[0] !== origin + entry)) return failed();
      try { clearJournals(app.getPath('userData')); } catch { return failed(); }
    }
    const nonce = Object.entries(responseHeaders ?? {}).find(
      ([name]) => name.toLowerCase() === 'x-desktop-script-nonce'
    )?.[1]?.[0];
    const assigned = ['reading', 'listening'].some(kind => url.startsWith(origin + '/practice/desktop/' + kind + '/'));
    const inline = assigned && nonce && /^[a-f0-9]{48}$/.test(nonce)
      ? "'nonce-" + nonce + "'" : "'sha256-SPVHouqg7LYw18uOOV5UnItRKGAnc8e3GsVTnLx3H8o='";
    answer({
      responseHeaders: {
        ...responseHeaders,
        'Content-Security-Policy': [
          ...(responseHeaders?.['Content-Security-Policy'] ?? []),
          // One response nonce for the assigned template, fixed toggle hash elsewhere.
          "default-src 'self'; script-src 'self' " +
          inline + "; style-src 'self' 'unsafe-inline'; " +
          "img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; " +
          "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        ],
        'X-DNS-Prefetch-Control': ['off'],
      },
    });
  });
  return isolated;
}
