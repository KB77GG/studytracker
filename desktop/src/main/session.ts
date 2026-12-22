import { session } from 'electron';
import { offlinePage } from './offline';
import { allowRequest, channelHeaders, partition } from './policy';

export function labSession(origin: string) {
  const isolated = session.fromPartition(partition, { cache: false });
  isolated.setPermissionCheckHandler(() => false);
  isolated.setPermissionRequestHandler((_contents, _permission, answer) => answer(false));
  isolated.setDevicePermissionHandler(() => false);
  isolated.setDisplayMediaRequestHandler((_request, answer) => answer(null));
  isolated.on('will-download', event => event.preventDefault());

  const offline = offlinePage(origin);
  isolated.webRequest.onBeforeRequest(({ url, method, resourceType }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && url === offline) return answer({});
    answer({ cancel: !allowRequest(origin, url, method, resourceType) });
  });
  const { version } = require('../../package.json');
  isolated.webRequest.onBeforeSendHeaders(({ url, method, resourceType, requestHeaders }, answer) => {
    if (resourceType === 'mainFrame' && method === 'GET' && url === offline) return answer({});
    const headers = channelHeaders(origin, url, method, resourceType, requestHeaders, version);
    answer(headers ? { requestHeaders: headers } : { cancel: true });
  });
  isolated.webRequest.onHeadersReceived(({ url, responseHeaders, resourceType }, answer) => {
    if (resourceType !== 'mainFrame' || url === offline) return answer({});
    answer({
      responseHeaders: {
        ...responseHeaders,
        'Content-Security-Policy': [
          ...(responseHeaders?.['Content-Security-Policy'] ?? []),
          // Only the shared password toggle is inline.
          "default-src 'self'; script-src 'self' " +
          "'sha256-SPVHouqg7LYw18uOOV5UnItRKGAnc8e3GsVTnLx3H8o='; style-src 'self' 'unsafe-inline'; " +
          "img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; " +
          "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        ],
        'X-DNS-Prefetch-Control': ['off'],
      },
    });
  });
  return isolated;
}
