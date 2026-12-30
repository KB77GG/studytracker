// Local DMG only. Inputs are a verified Electron ZIP directory and a new output directory.
// node package-mac.mjs <zipdir> <out> <arm64|x64> trial <https-loopback-origin> <public-ca.pem>
// node package-mac.mjs <zipdir> <out> <arm64|x64> release
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash, X509Certificate} from 'node:crypto';
import {mkdirSync, readdirSync, readFileSync, renameSync, symlinkSync, unlinkSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {extractFile} from '@electron/asar';
import {packager} from '@electron/packager';

const require = createRequire(import.meta.url);
const manifest = require('./package.json');
const version = manifest.devDependencies.electron;
const [zip, output, arch, kind, origin, caFile, ...extra] = process.argv.slice(2);
assert(process.platform === 'darwin' && zip && output && ['arm64', 'x64'].includes(arch));
assert(!extra.length && (kind === 'trial' ? origin && caFile : kind === 'release' && !origin));
const electronZipDir = resolve(zip);
const archive = 'electron-v' + version + '-darwin-' + arch + '.zip';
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
  dir: source, out: join(out, 'app'), name, platform: 'darwin', arch,
  electronVersion: version, electronZipDir, prune: false, asar: true,
  appBundleId: 'xin.studytracker.sagepath' + (kind === 'trial' ? '.trial' : ''),
  appVersion: manifest.version, buildVersion: '1',
  osxSign: false, osxNotarize: false, overwrite: false,
});
assert(folder);
const app = join(folder, name + '.app');
const resources = join(app, 'Contents/Resources');
const asar = join(resources, 'app.asar');
// Dragging the application into Applications must carry the notices with it.
const notices = join(resources, 'Electron');
mkdirSync(notices);
for (const file of ['LICENSE', 'LICENSES.chromium.html', 'version']) {
  renameSync(join(folder, file), join(notices, file));
}
// Packager can rewrite package.json. The server checks the full client version.
assert.equal(JSON.parse(extractFile(asar, 'package.json')).version, manifest.version);
assert.deepEqual(JSON.parse(extractFile(asar, 'dist/main/target.json')), target);
if (target.kind === 'trial') {
  // Local ad hoc signatures only. Re-seal the renamed helpers before the outer app.
  const frameworks = join(app, 'Contents/Frameworks');
  const codesign = args => execFileSync('/usr/bin/codesign', args, {stdio: 'inherit'});
  const sign = path => codesign(['--force', '--sign', '-', '--timestamp=none', path]);
  for (const item of readdirSync(frameworks)) {
    if (item.endsWith('.app') || item.endsWith('.framework')) sign(join(frameworks, item));
  }
  sign(app);
  codesign(['--verify', '--deep', '--strict', app]);
}
symlinkSync('/Applications', join(folder, 'Applications'));
const dmg = join(out, name + '-' + arch + '.dmg');
const image = args => execFileSync('/usr/bin/hdiutil', args, {stdio: 'inherit'});
const guide = join(out, 'install-layout');
execFileSync('/usr/bin/clang', ['-fobjc-arc', '-framework', 'AppKit', '-framework', 'CoreServices',
  '-Wno-deprecated-declarations', join(import.meta.dirname, 'mac-install.m'), '-o', guide], {stdio:'inherit'});
// Create the background alias on the final filesystem. Do not script Finder
// or touch any other mounted copy of the application.
const working = join(out, 'layout.dmg');
const volume = name + ' Install';
image(['create', '-srcfolder', folder, '-volname', volume, '-fs', 'HFS+', '-format', 'UDRW', working]);
const mounted = execFileSync('/usr/bin/hdiutil',
  ['attach', '-noautoopen', '-nobrowse', '-readwrite', '-plist', working]);
const info = JSON.parse(execFileSync('/usr/bin/plutil', ['-convert', 'json', '-o', '-', '-'], {input:mounted}));
const partition = info['system-entities'].find(item => item['mount-point']);
assert(partition);
try {
  const root = partition['mount-point'];
  assert(root.startsWith('/Volumes/' + volume));
  execFileSync(guide, [root, name], {stdio:'inherit'});
} finally {
  image(['detach', partition['dev-entry']]);
}
image(['convert', working, '-format', 'UDZO', '-o', dmg]);
image(['verify', dmg]);
unlinkSync(working);
console.log(dmg);
