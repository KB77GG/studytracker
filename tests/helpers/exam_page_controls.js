'use strict';
// Reads [{section, unit}], each unit as the exam page receives it, and prints for every group
// what the page itself renders: {key: {kind, values, limit, joiner}}.
const { templateRuntime } = require('./practice_template_runtime');

const decode = text => text.replace(/&(lt|gt|quot|#0?39|amp);/g, (_all, name) =>
  ({ lt: '<', gt: '>', quot: '"', amp: '&' })[name] || "'");

function kindOf(tag, attrs) {
  if (attrs['data-separator']) return 'pair';
  if (attrs['data-kind'] === 'checkbox-set') return 'together';
  if (attrs['data-max-selections']) return 'many';
  return tag === 'input' ? 'text' : 'one';
}

function read(html) {
  const found = {};
  let last;
  for (const [source, tag] of html.matchAll(/<(input|select|option|div|span)\b[^>]*>/g)) {
    const attrs = Object.fromEntries([...source.matchAll(/([\w-]+)="([^"]*)"/g)]
      .map(([, name, value]) => [name, decode(value)]));
    const unit = String(attrs.class || '').split(' ').includes('answer-unit');
    const key = attrs['data-qid'] ?? (unit ? attrs['data-id'] : undefined);
    if (key !== undefined) {
      const kind = kindOf(tag, attrs);
      const joiner = (attrs['data-separator'] || '').match(/\b(and|or|to)\s*$/i)?.[1] || '';
      const limit = Number(attrs['data-max-selections'] || (kind === 'one' ? 1 : 0));
      if (found[key]) throw Error(`Two controls for ${key}`);
      found[key] = last = { kind, values: [], limit, joiner: joiner.toLowerCase() };
    } else if (tag === 'option' ? attrs.value : ['radio', 'checkbox'].includes(attrs.type)) {
      last.values.push(attrs.value);
    }
  }
  return found;
}

const pages = {};
const rows = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(rows.map(({ section, unit }) => {
  const container = section === 'listening' ? 'sections' : 'passages';
  const page = pages[section] ||= templateRuntime(section, { [container]: [] });
  (section === 'listening' ? page.test : page.testData)[container] = [unit];
  return unit.groups.map(group => read(page.renderGroup(group, 0)));
})));
