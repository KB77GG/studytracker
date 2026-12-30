// Crash recovery for the private lab profile. The authenticated main-frame
// response selects the scope. The renderer cannot select a file or read a
// different exam. Never persist answers, clipboard data, credentials or cookies.
import type { Session, WebContents } from 'electron';
import { createHash, randomBytes } from 'node:crypto';
import { existsSync, readdirSync, lstatSync, readFileSync, renameSync, unlinkSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { examPath } from './policy';

const scopes = new WeakMap<Session, {url: string, prefix: string, section: string}>();
const limit = 64000;

export function bindJournal(session: Session, origin: string, url: string, header?: string) {
  scopes.delete(session);
  const path = new URL(url).pathname;
  if (!header || url !== origin + path || examPath(path) !== path ||
      !/^[a-f0-9]{32}\/(listening|reading|finished)$/.test(header)) return;
  const [owner, section] = header.split('/');
  const prefix = createHash('sha256').update(url + '/' + owner).digest('hex');
  scopes.set(session, {url, prefix, section:section!});
}

function validEvent(e: any, last: number) {
  if (!e || !Number.isSafeInteger(e.client_ts) || e.client_ts <= last || e.client_ts > 1e15) return false;
  if (Object.keys(e).length === 2) return ['blur','hidden','visible'].includes(e.type);
  return Object.keys(e).length === 3 && (
    (e.type === 'copy_blocked' && ['cut','copy'].includes(e.signal)) ||
    (e.type === 'paste_blocked' && ['paste','drop','beforeinput'].includes(e.signal)));
}

function checked(raw: string) {
  if (typeof raw !== 'string' || raw.length > limit) throw Error();
  const item = JSON.parse(raw);
  if (Object.keys(item).length !== 4 || typeof item.page !== 'string' || !/^[a-f0-9]{32}$/.test(item.page) ||
      typeof item.pending !== 'boolean' || typeof item.dirty !== 'boolean' ||
      !Array.isArray(item.events) || item.events.length > 512 ||
      !item.events.every((e:any,i:number)=>validEvent(e, i ? item.events[i-1].client_ts : 0))) throw Error();
  return JSON.stringify(item);
}

// The per-user Electron profile inherits the Windows account's ACL. Node's
// POSIX mode bits and uid do not represent that ACL on win32.
export function readProfileFile(path: string, maxBytes: number) {
  const stat = lstatSync(path);
  if (!stat.isFile() || stat.nlink !== 1 || stat.size > maxBytes) throw Error();
  if (process.platform !== 'win32' &&
      (stat.uid !== process.getuid?.() || (stat.mode & 0o077))) throw Error();
  return readFileSync(path, 'utf8');
}

export function attachJournal(wc: WebContents, profile: string) {
  wc.ipc.on('exam-journal', (event, raw?: string) => {
    try {
      const scope = scopes.get(wc.session);
      if (!scope || event.senderFrame !== wc.mainFrame || wc.mainFrame.url !== scope.url) throw Error();
      const file = (key:string) => join(profile, 'exam-' + scope.prefix + '-' + key);
      const path = file(scope.section);
      if (raw === undefined) {
        // A subsequent subject or the receipt is authoritative, including
        // when the previous POST committed but the reply never arrived.
        for (const key of ['listening','reading']) {
          if ((scope.section === 'finished' || (key === 'listening' && scope.section === 'reading')) &&
              existsSync(file(key))) unlinkSync(file(key));
        }
        if (!existsSync(path)) { event.returnValue = ''; return; }
        event.returnValue = checked(readProfileFile(path, limit));
      } else {
        if (scope.section === 'finished') throw Error();
        const data = checked(raw);
        const temp = path + '-' + randomBytes(8).toString('hex');
        writeFileSync(temp, data, {flag:'wx', mode:0o600});
        renameSync(temp, path);
        event.returnValue = true;
      }
    } catch {
      event.returnValue = false;
    }
  });
}

export function clearJournals(profile: string) {
  for (const name of readdirSync(profile)) {
    if (/^exam-[a-f0-9]{64}-(reading|listening)(-[a-f0-9]{16})?$/.test(name)) unlinkSync(join(profile,name));
  }
}
