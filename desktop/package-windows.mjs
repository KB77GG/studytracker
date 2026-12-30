// MAKENSIS=/path/to/makensis node package-windows.mjs <zipdir> <out> trial <https-loopback-origin> <public-ca.pem>
// The NSIS build uses only the fresh x64 package. No Wine or Windows VM required.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync, readdirSync, writeFileSync} from 'node:fs';
import {join, relative, sep} from 'node:path';
import {packageApp} from './package-app.mjs';

const [zip, output, ...args] = process.argv.slice(2);
const {folder, name, out, target, manifest} = await packageApp('win32', [zip, output, 'x64', ...args]);
const exe = readFileSync(join(folder, name + '.exe'));
const pe = exe.readUInt32LE(0x3c);
assert(exe.readUInt32LE(pe) === 0x4550 && exe.readUInt16LE(pe + 4) === 0x8664);

// Remove just the files we ship. A recursive wipe could delete a user's own files.
const cleanup = [], folders = [];
function walk(root) {
  for (const item of readdirSync(root, {withFileTypes:true})) {
    assert(/^[a-z0-9_. -]+$/i.test(item.name) && !item.isSymbolicLink());
    const child = join(root, item.name);
    const dest = '$INSTDIR\\' + relative(folder, child).split(sep).join('\\');
    if (item.isDirectory()) {
      walk(child);
      folders.push('RMDir "' + dest + '"');
    } else {
      assert(item.isFile());
      // The installer checks the main executable separately to catch a running copy.
      if (child === join(folder, name + '.exe')) continue;
      cleanup.push('Delete "' + dest + '"');
    }
  }
}
walk(folder);
writeFileSync(join(out, 'remove-files.nsh'), cleanup.join('\n') + '\n');
writeFileSync(join(out, 'remove-folders.nsh'), folders.join('\n') + '\n');
const setup = name.replaceAll(' ', '-') + '-Setup-x64.exe';
execFileSync(process.env.MAKENSIS || 'makensis', [
  '-NOCD', '-V3', '-WX', '-INPUTCHARSET', 'UTF8', '-DPRODUCT=' + name, '-DOUTPUT=' + setup,
  '-DVERSION=' + manifest.version.split('-')[0], '-DPAYLOAD=' + relative(out, folder),
  ...(target.kind === 'trial' ? ['-DTRIAL'] : []), join(import.meta.dirname, 'install-windows.nsi'),
], {cwd:out, stdio:'inherit'});
console.log(join(out, setup));
