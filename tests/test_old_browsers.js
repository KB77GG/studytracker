/* Some students still have a browser of 2020: Chrome 84, or an iPad which was never updated. A name
   which such a browser does not have stops the page at that line, and with ||= in a script it runs
   none of the lines. So nothing a student opens may need one. The staff pages and the desktop app,
   which brings its own browser, are free to. The TOEFL mock exam was like this before the practice
   pages were renewed, and is left as it was. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const root = path.join(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const under = folder => fs.readdirSync(path.join(root, folder), {withFileTypes: true}).flatMap(entry =>
  entry.isDirectory() ? under(folder + '/' + entry.name) : [folder + '/' + entry.name]);
const templates = under('templates'), scripts = under('static/js');

const PAGES = /^templates\/(?:(?:auth|exam|listening|practice|question_type_practice|reading|toefl|writing)\/|(?:base|classroom_gate|index|login|student_today)\.html$)/;
const NEWER = /(?:\|\||&&|\?\?)=|Object\.hasOwn|\.(?:at|replaceAll|replaceChildren|findLast(?:Index)?|to(?:Sorted|Reversed|Spliced))\(|structuredClone\(|AbortSignal\.(?:timeout|any)|Promise\.any|\(\?<[=!]/g;
// Asking a document for one of these is an error. A style sheet only leaves the rule out.
const SELECTORS = /:(?:is|where|has)\(|:focus-visible/g;

// The pages, what they include, and the scripts which either of them loads.
function opened() {
  const seen = new Set();
  const add = files => files.filter(file => !seen.has(file) && !/\/desktop_|\/toefl_mock\.js/.test(file)).forEach(file => {
    seen.add(file);
    const source = read(file);
    add([...source.matchAll(/["'/]([\w-]+\/[\w-]+\.html|[\w-]+\.html)["']/g)]
      .map(match => 'templates/' + match[1]).filter(name => templates.includes(name)));
    add([...source.matchAll(/js\/([\w.-]+?)(\.js|' ~ name)/g)].flatMap(([, name, end]) => scripts.filter(script =>
      end === '.js' ? script === `static/js/${name}.js` : script.startsWith('static/js/' + name))));
  });
  add(templates.filter(file => PAGES.test(file)));
  return [...seen].sort();
}

function uses(file) {
  const source = read(file);
  return [NEWER, ...(file.endsWith('.js') ? [SELECTORS] : [])].flatMap(names => [...source.matchAll(names)].map(match =>
    `${file}:${source.slice(0, match.index).split('\n').length} ${match[0]}`));
}

test('no page of a student needs a browser which is newer than 2020', () => {
  const files = opened();
  for (const script of ['practice_delivery', 'practice_shell', 'practice_renderers', 'simulation_audio', 'login-atlas', 'listening_intensive',
    'practice_vocabulary_render', 'practice_vocabulary_render_details', 'selection-highlight', 'mock_exam_clock', 'exam_guard'])
    assert.ok(files.includes(`static/js/${script}.js`), script);
  assert.deepEqual(files.flatMap(uses), []);
});
