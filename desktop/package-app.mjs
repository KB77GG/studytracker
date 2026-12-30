import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash, X509Certificate} from 'node:crypto';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {extractFile} from '@electron/asar';
import {packager} from '@electron/packager';

const require = createRequire(import.meta.url);
const manifest = require('./package.json');
const version = manifest.devDependencies.electron;
// Both installers use the same allowlisted payload, pinned archive and destination.
export async function packageApp(platform, args) {
  const [zip, output, arch, kind, origin, caFile, ...extra] = args;
  assert(zip && output && (platform === 'darwin' ? ['arm64', 'x64'].includes(arch) :
    platform === 'win32' && arch === 'x64'));
  assert(!extra.length && (kind === 'trial' ? origin && caFile : kind === 'release' && !origin));
  const electronZipDir = resolve(zip);
  const archive = 'electron-v' + version + '-' + platform + '-' + arch + '.zip';
  const checksum = require('./node_modules/electron/checksums.json')[archive];
  assert.equal(createHash('sha256').update(readFileSync(join(electronZipDir, archive))).digest('hex'), checksum);

  // Build from source in a fresh folder. Never package a previous dist, lab ticket,
  // operator files, web server, repository or node_modules.
  const out = resolve(output);
  mkdirSync(out, {mode: 0o700});
  // Keep the work area private, with ordinary read/execute modes in the installed app.
  process.umask(0o022);
  const source = join(out, 'payload');
  const dist = join(source, 'dist');
  execFileSync(join(import.meta.dirname, 'node_modules/.bin/tsc'),
    ['-p', join(import.meta.dirname, 'tsconfig.json'), '--outDir', dist], {stdio: 'inherit'});
  const {installedTarget, serviceOrigin} = require(join(dist, 'main/policy.js'));
  const candidate = kind === 'release' ? {kind, origin: serviceOrigin} :
    {kind, origin, ca: readFileSync(caFile, 'utf8')};
  const target = installedTarget(candidate);
  if (target.kind === 'trial') {
    const cert = new X509Certificate(target.ca);
    assert(cert.ca && cert.toString().trim() === target.ca.trim() &&
      cert.validFromDate <= new Date() && new Date() < cert.validToDate);
  }
  const name = kind === 'trial' ? 'Sage Path Trial' : 'Sage Path';
  writeFileSync(join(source, 'package.json'), JSON.stringify({
    name: 'sage-path-' + kind, private: true, productName: name,
    main: manifest.main, version: manifest.version,
  }));
  writeFileSync(join(dist, 'main/target.json'), JSON.stringify(target));
  const preload = join(dist, 'main/preload.js');
  const js = readFileSync(preload, 'utf8');
  assert.equal(js.split('__SAGE_INSTALL_ORIGIN__').length, 2);
  writeFileSync(preload, js.replace('__SAGE_INSTALL_ORIGIN__', target.origin));

  const [folder] = await packager({
    dir: source, out: join(out, 'app'), name, platform, arch,
    electronVersion: version, electronZipDir, prune: false, asar: true,
    appBundleId: 'xin.studytracker.sagepath' + (kind === 'trial' ? '.trial' : ''),
    appVersion: manifest.version, buildVersion: '1',
    win32metadata: platform === 'win32' ? {CompanyName:'Sage Path'} : undefined,
    osxSign: false, osxNotarize: false, overwrite: false,
  });
  assert(folder);
  const resources = platform === 'darwin' ? join(folder, name + '.app/Contents/Resources') :
    join(folder, 'resources');
  const asar = join(resources, 'app.asar');
  // Packager can rewrite package.json. The server checks the full client version.
  assert.equal(JSON.parse(extractFile(asar, 'package.json')).version, manifest.version);
  assert.deepEqual(JSON.parse(extractFile(asar, 'dist/main/target.json')), target);
  return {folder, name, out, target, resources, manifest};
}
