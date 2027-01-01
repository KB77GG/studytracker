// Only the installed release can keep an opt-in password login. Flask stays
// authoritative. No persistent browser cookie, password, draft or exam payload.
import { app, safeStorage, type Session } from 'electron';
import { existsSync, renameSync, unlinkSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { readProfileFile } from './exam-journal';
import { entry, passwordPath, serviceOrigin as origin } from './policy';

const home = origin + entry;
const login = origin + '/login';
const lifetime = 7 * 24 * 60 * 60 * 1000;
const name = 'session';

export class RememberLogin {
  private readonly file = join(app.getPath('userData'), 'desktop-login.v1');
  private encrypted?: Buffer;
  private generation = 0;
  private loginRequest?: number;
  private pending = false;
  available = false;

  constructor(private readonly session: Session) {}

  async start() {
    // Consume before use. Even a crash, offline logout or interrupted switch
    // cannot cause a previous sign-in to be loaded on the next launch.
    let saved: Buffer | undefined;
    const spent = this.file + '.spent';
    try {
      if (existsSync(spent)) unlinkSync(spent);
      if (existsSync(this.file)) {
        renameSync(this.file, spent);
        try { saved = Buffer.from(readProfileFile(spent, 32768), 'base64'); }
        finally { unlinkSync(spent); }
      }
    } catch {
      // Never restore from a spent file, including after failed cleanup.
      // If even retiring the original failed, discard it before signing in.
      if (existsSync(this.file)) unlinkSync(this.file);
      return;
    }
    try {
      this.available = (process.platform === 'darwin' || process.platform === 'win32') &&
        await safeStorage.isAsyncEncryptionAvailable();
      if (!this.available || !saved) return;
      const {result, shouldReEncrypt} = await safeStorage.decryptStringAsync(saved);
      const data = JSON.parse(result);
      const age = Date.now() - data.at;
      if (data.origin !== origin || !Number.isSafeInteger(data.at) || age < 0 || age >= lifetime ||
          typeof data.value !== 'string' || !/^[A-Za-z0-9._-]{1,4096}$/.test(data.value)) return;
      const encrypted = shouldReEncrypt ? await safeStorage.encryptStringAsync(result) : saved;
      await this.session.cookies.set({
        url: origin, name, value: data.value, path: '/', httpOnly: true, secure: true, sameSite: 'lax',
      });
      this.encrypted = encrypted;
    } catch { /* Keychain unavailable, expired or corrupt. Continue with a fresh login. */ }
  }

  quit() {
    if (!this.encrypted) return;
    try {
      writeFileSync(this.file, this.encrypted.toString('base64'), {flag: 'wx', mode: 0o600});
    } catch { /* A failed write never falls back to plaintext. */ }
  }

  forget() {
    this.generation++;
    this.loginRequest = undefined;
    this.encrypted = undefined;
    this.pending = false;
  }

  before(url: string, method: string, id: number) {
    if (url === home + 'logout' || (method === 'POST' &&
        [login, origin + passwordPath, origin + '/api/practice/qr-login/consume'].includes(url))) {
      this.forget();
      if (url === login && this.available) this.loginRequest = id;
    }
  }

  response(url: string, id: number, status: number, headers?: Record<string, string[]>) {
    if (status === 401 || status === 403 || (url === home && status === 404)) return this.forget();
    if (url !== login && url !== home) return;
    const values = Object.entries(headers ?? {}).filter(([k]) => k.toLowerCase() === 'x-desktop-resume');
    const flag = values.length === 1 && values[0]?.[1].length === 1 ? values[0][1][0] : undefined;
    if (url === login && this.loginRequest === id) {
      this.loginRequest = undefined;
      this.pending = status === 302 && flag === 'requested';
    }
    if (url !== home || status !== 200) return;
    if (flag !== 'admitted') return this.forget();
    if (this.pending) {
      this.pending = false;
      void this.capture(this.generation);
    }
  }

  private async capture(generation: number) {
    // Wait until the redirected GET has passed student, password version,
    // whitelist and active-exam checks. Ignore late completions after logout.
    try {
      const cookies = await this.session.cookies.get({url: home, name});
      const cookie = cookies[0];
      if (cookies.length !== 1 || !cookie?.hostOnly || !cookie.httpOnly || !cookie.session ||
          cookie.domain !== new URL(origin).hostname || cookie.path !== '/' ||
          cookie.sameSite !== 'lax' || !cookie.value || generation !== this.generation) return;
      const payload = JSON.stringify({origin, at: Date.now(), value: cookie.value});
      const encrypted = await safeStorage.encryptStringAsync(payload);
      if (generation === this.generation) this.encrypted = encrypted;
    } catch { /* The ordinary login is still valid in this process. */ }
  }
}
