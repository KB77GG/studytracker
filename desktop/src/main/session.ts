import { session } from 'electron';
import { offlinePage } from './offline';
import { allowRequest, partition } from './policy';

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
  isolated.webRequest.onHeadersReceived(({ url, responseHeaders, resourceType }, answer) => {
    if (resourceType !== 'mainFrame' || url === offline) return answer({});
    answer({
      responseHeaders: {
        ...responseHeaders,
        'Content-Security-Policy': [
          ...(responseHeaders?.['Content-Security-Policy'] ?? []),
          // The two pinned templates have one inline script each. No general inline JS.
          "default-src 'self'; script-src 'self' " +
          "'sha256-SPVHouqg7LYw18uOOV5UnItRKGAnc8e3GsVTnLx3H8o=' " +
          "'sha256-kY3kyRVOZMb/m/RwV6gPCevc0zyY0xXutcx3og3Ajg4='; style-src 'self' 'unsafe-inline'; " +
          "img-src 'self' data:; frame-src 'none'; object-src 'none'; worker-src 'none'; " +
          "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        ],
        'X-DNS-Prefetch-Control': ['off'],
      },
    });
  });
  return isolated;
}
