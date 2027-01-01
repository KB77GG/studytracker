// Local DMG only. Inputs are a verified Electron ZIP directory and a new output directory.
// node package-mac.mjs <zipdir> <out> <arm64|x64> trial <https-loopback-origin> <public-ca.pem>
// node package-mac.mjs <zipdir> <out> <arm64|x64> release
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync, readdirSync, renameSync, symlinkSync, unlinkSync} from 'node:fs';
import {join} from 'node:path';
import {packageApp} from './package-app.mjs';

assert.equal(process.platform, 'darwin');
const arch = process.argv[4];
const {folder, name, out, resources} = await packageApp('darwin', process.argv.slice(2));
const app = join(folder, name + '.app');
// Dragging the application into Applications must carry the notices with it.
const notices = join(resources, 'Electron');
mkdirSync(notices);
for (const file of ['LICENSE', 'LICENSES.chromium.html', 'version']) {
  renameSync(join(folder, file), join(notices, file));
}
// Both local builds need a fresh resource seal after packaging. This ad hoc
// signature is not a Developer ID signature or notarization for distribution.
function signLocalApp(app) {
  const frameworks = join(app, 'Contents/Frameworks');
  const codesign = args => execFileSync('/usr/bin/codesign', args, {stdio: 'inherit'});
  const sign = path => codesign(['--force', '--sign', '-', '--timestamp=none', path]);
  for (const item of readdirSync(frameworks)) {
    if (item.endsWith('.app') || item.endsWith('.framework')) sign(join(frameworks, item));
  }
  sign(app);
  codesign(['--verify', '--deep', '--strict', app]);
}
signLocalApp(app);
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
