import { bindJournal, clearJournals } from './exam-journal';
import { app, session } from 'electron';
import { device, observe, withinExam } from './exam';
import { offlinePage } from './offline';
import { allowRequest, channelHeaders, examPath, partition } from './policy';

export function labSession(origin: string) {
  const isolated = session.fromPartition(partition, { cache: false });
  isolated.setPermissionCheckHandler(() => false);
  isolated.setPermissionRequestHandler((_contents, _permission, answer) => answer(false));
  isolated.setDevicePermissionHandler(() => false);
  isolated.setDisplayMediaRequestHandler((_request, answer) => answer(null));
  isolated.on('will-download', event => event.preventDefault());

  const id = device();
  const offline = offlinePage(origin);
  isolated.webRequest.onBeforeRequest(({ url, method, resourceType }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && url === offline) return answer({});
    answer({ cancel: !allowRequest(origin, url, method, resourceType) || !withinExam(isolated, origin, url, resourceType) });
  });
  const { version } = require('../../package.json');
  isolated.webRequest.onBeforeSendHeaders(({ url, method, resourceType, requestHeaders }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && url === offline) return answer({});
    const headers: Record<string, string> | undefined = channelHeaders(origin, url, method, resourceType, requestHeaders, version);
    if (headers && examPath(new URL(url).pathname)) {
      for (const key of Object.keys(headers)) if (key.toLowerCase() === 'x-desktop-device') delete headers[key];
      Object.assign(headers, { 'X-Desktop-Device': id });
    }
    answer(headers ? { requestHeaders: headers } : { cancel: true });
  });
  isolated.webRequest.onHeadersReceived(({ url, responseHeaders, resourceType, statusCode }, answer) => {
    const state = Object.entries(responseHeaders ?? {}).find(([k]) => k.toLowerCase() === 'x-desktop-exam');
    observe(isolated, origin, url, state?.[1]?.[0]);
    if (resourceType !== 'mainFrame' || url === offline) return answer({});
    const scope = Object.entries(responseHeaders ?? {}).find(([k]) => k.toLowerCase() === 'x-desktop-exam-scope');
    bindJournal(isolated, origin, url, scope?.[1]?.[0]);
    if (url === origin + '/practice/desktop/logout' && statusCode === 302) {
      try { clearJournals(app.getPath('userData')); } catch { return answer({cancel:true}); }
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
