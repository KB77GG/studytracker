/* The map beside the account form. The list of schools is no part of the repository, so a server may
   not have it: then there is only the map, and no line about a failure which nobody can mend. */
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const test = require('node:test');
const {runInNewContext} = require('node:vm');

const source = readFileSync(require.resolve('../static/js/login-atlas.js'), 'utf8');

async function hint(reply) {
  const parts = {'.tools': {}, '.details': {}, '#mapHint': {textContent: '英国与美国院校'}};
  const atlas = {dataset: {schools: '/static/brand/atlas/schools.json'}, classList: {remove() {}}, querySelector: name => parts[name]};
  runInNewContext(source, {URL, Error, fetch: async () => reply(),
    document: {baseURI: 'https://example.test/login', querySelector: () => atlas}});
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual([parts['.tools'].hidden, parts['.details'].hidden], [true, true]);
  return parts['#mapHint'].textContent;
}

test('without the list of schools there is only the map', async () => {
  assert.equal(await hint(() => ({ok: false, status: 404})), '');
});

test('a list which cannot be read now is said to be missing for now', async () => {
  for (const reply of [() => ({ok: false, status: 503}), () => { throw new TypeError('offline'); }])
    assert.match(await hint(reply), /暂时不可用，仍可正常登录/);
});
