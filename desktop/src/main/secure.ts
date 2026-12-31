import type { Session, WebContents } from 'electron';
import { X509Certificate } from 'node:crypto';
import { request } from 'node:https';
import type { TLSSocket } from 'node:tls';
import { type Failure, offlinePage } from './offline';
import { entry, examPath, passwordPath, validateSecureOrigin } from './policy';

const host = '127.0.0.1';
const { version } = require('../../package.json');
const marker = 'x-studytracker-desktop';

function current(cert: X509Certificate) {
  const now = Date.now();
  return cert.validFromDate.getTime() <= now && now < cert.validToDate.getTime();
}

function rootCertificate(pem: string) {
  if (typeof pem !== 'string' || pem.length > 16384) throw Error();
  const ca = new X509Certificate(pem);
  // The CA field is a single public certificate, never a bundle or a key.
  if (!ca.ca || ca.toString().trim() !== pem.trim().replace(/\r\n/g, '\n')) throw Error();
  return ca;
}

function single(values: string[] | undefined) {
  return values?.length === 1 ? values[0] : undefined;
}

function field(headers: Record<string, string[]> | undefined, name: string) {
  const found = Object.entries(headers ?? {}).filter(([key]) => key.toLowerCase() === name);
  return found.length === 1 ? single(found[0]?.[1]) : undefined;
}

// Only the desk and the server-selected exam are redirect destinations.
// Never let Chromium repeat a write on a 307/308 or redirect an API request.
export function desktopResponse(origin: string, url: string, type: string, status: number,
                                headers?: Record<string, string[]>, installed = false) {
  const asset = url.startsWith(origin + '/static/');
  if (!asset && field(headers, marker) !== '1') return false;
  const password = url === origin + passwordPath;
  if (password && (!installed || type !== 'mainFrame')) return false;
  // A server failure cannot confirm a grade or revoke access. Reject this
  // fetch so the paper retains the pending round and offers receipt recovery.
  if (type === 'xhr' && status >= 500 &&
      (url.startsWith(origin + entry + 'reading/') || url.startsWith(origin + entry + 'listening/')) &&
      /\/(?:submit|submission)$/.test(new URL(url).pathname)) return false;
  if (status >= 300 && status < 400) {
    if (status === 304) return asset;
    if (type !== 'mainFrame' || status !== 302) return false;
    const target = field(headers, 'location');
    if (!target) return false;
    const path = target.startsWith(origin + '/') ? target.slice(origin.length) : target;
    return path === entry || examPath(path) === path;
  }
  // Desktop admission and task refusals have their own localised HTML.
  if (type === 'mainFrame' && status === 429) return url === origin + '/login' || password;
  return type !== 'mainFrame' || [200,400,401,403,404,409,426,503].includes(status);
}

// Classify only responses already rejected by the protocol checks. A
// marked 503 from the desktop itself still renders its admission notice.
export function rejectionReason(status?: number): Failure {
  return status === 502 || status === 503 || status === 504 ? 'connection' : 'incompatible';
}

function compatibility(body: string, leaf: X509Certificate): Failure | X509Certificate {
  try {
    // All four keys and values are colon-free. JSON.parse alone accepts
    // duplicate fields, silently keeping the last conflicting value.
    if (body.split(':').length !== 5) return 'incompatible';
    const data = JSON.parse(body);
    if (Object.keys(data).length === 4 && data.protocol === 1 && data.channel === 'desktop' &&
        data.version === version) {
      if (data.status === 'disabled') return 'disabled';
      if (['ready','desktop_paused','client_upgrade_required'].includes(data.status)) return leaf;
    }
  } catch { /* Never display an upstream diagnostic. */ }
  return 'incompatible';
}

function peer(socket: TLSSocket) {
  try {
    const cert = socket.getPeerX509Certificate();
    if (socket.authorized && cert && !cert.ca && current(cert) && cert.checkIP(host) === host)
      return cert;
  } catch { /* The connection can disappear before the headers are dispatched. */ }
}

// Separate from Chromium, with no cookie jar, redirect handling, pooled TLS
// sessions or ambient trust roots. A single deadline includes the response body.
function probe(origin: string, ca: string): Promise<Failure | X509Certificate> {
  return new Promise(resolve => {
    const req = request(origin + entry + 'compat', {
      agent: false, ca, rejectUnauthorized: true,
      headers: { 'X-StudyTracker-Client': 'desktop/' + version, Accept: 'application/json' },
    }, res => {
      res.on('error', () => finish('connection'));
      const leaf = peer(res.socket as TLSSocket);
      if (!leaf) return finish('connection');
      const fields = res.headersDistinct;
      const type = single(fields['content-type']);
      if (res.statusCode !== 200 || single(fields[marker]) !== '1' ||
          !type || !/^application\/json(?:;\s*charset=utf-8)?$/i.test(type) ||
          fields['set-cookie'] || fields.location || fields['content-encoding'])
        return finish(rejectionReason(res.statusCode));
      let body = '';
      res.on('data', (chunk: Buffer) => {
        if (body.length + chunk.length > 1024) return finish('incompatible');
        body += chunk.toString('latin1');
      });
      res.once('end', () => finish(res.complete ? compatibility(body, leaf) : 'connection'));
    });
    const deadline = setTimeout(() => finish('connection'), 5000);
    let settled = false;
    function finish(result: Failure | X509Certificate) {
      if (settled) return;
      settled = true;
      clearTimeout(deadline);
      resolve(result);
      req.destroy();
    }
    req.on('error', () => finish('connection'));
    req.end();
  });
}

// The pin lasts for the lifetime of this process. Chromium
// caches verifier results, so recheck validity at the request boundary too.
export class SecureLab {
  private readonly ca: X509Certificate;
  private leaf?: X509Certificate;
  private window?: WebContents;
  private checking = false;
  private active = false;
  page?: string;

  constructor(readonly origin: string, private readonly pem: string, isolated: Session,
              private readonly exiting: () => boolean) {
    validateSecureOrigin(origin);
    this.ca = rootCertificate(pem);
    isolated.setCertificateVerifyProc(({hostname, certificate}, answer) => {
      let ok = false;
      try {
        ok = hostname === host && this.permitted() &&
          this.leaf!.raw.equals(new X509Certificate(certificate.data).raw);
      } catch { /* An unreadable peer certificate cannot match. */ }
      answer(ok ? 0 : -2);
    });
  }

  permitted() {
    return this.active && !!this.leaf && current(this.leaf) && current(this.ca);
  }

  destination() {
    return this.origin + entry + (this.exiting() ? 'logout' : '');
  }

  async enter(contents: WebContents) {
    if (this.window === contents && this.checking) return;
    this.window = contents;
    this.active = false;
    this.checking = true;
    const result = await probe(this.origin, this.pem).catch(() => 'connection' as const);
    if (contents.isDestroyed() || contents !== this.window) return;
    this.checking = false;
    this.page = undefined;
    if (typeof result === 'string') return this.fail(contents, result);
    if (this.leaf && !this.leaf.raw.equals(result.raw)) return this.fail(contents, 'connection');
    this.leaf = result;
    this.active = true;
    if (!this.permitted()) return this.fail(contents, 'connection');
    void contents.loadURL(this.destination()).catch(() => {});
  }

  fail(contents?: WebContents | null, reason: Failure = 'connection') {
    contents ??= this.window;
    if (!contents || contents !== this.window || contents.isDestroyed() || this.checking || this.page) return;
    this.active = false;
    this.page = offlinePage(this.origin, this.exiting(), reason);
    void contents.loadURL(this.page).catch(() => {});
  }
}
