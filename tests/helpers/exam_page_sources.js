'use strict';
// Reads [{section, unit}], each unit as the exam page receives it, and prints for each of them the
// addresses from which the page itself gets the recording and the images.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { templateRuntime } = require('./practice_template_runtime');

const decode = text => text.replace(/&(lt|gt|quot|#0?39|amp);/g, (_all, name) =>
  ({ lt: '<', gt: '>', quot: '"', amp: '&' })[name] || "'");
const served = text => decode(text).replace("{{ url_for('static', filename='') }}", '/static/');
const images = html => [...html.matchAll(/<img\b[^>]*?\bsrc="([^"]*)"/g)].map(([, source]) => served(source));

function open(section) {
  const container = section === 'listening' ? 'sections' : 'passages';
  const page = templateRuntime(section, { [container]: [] });
  const name = path.join(__dirname, `../../templates/${section}/test_practice.html`);
  const template = fs.readFileSync(name, 'utf8');
  const cut = (first, last) => {
    const start = template.indexOf(first);
    if (start < 0) throw Error(`Missing ${first}`);
    return template.slice(start, template.indexOf(last, start) + last.length);
  };
  vm.runInContext(section === 'listening'
    ? `const audioBase = '/static/listening/';\n${cut('function sectionAudioUrl(', '\n}')}`
    : `${cut('const renderFigure = image => {', '\n  };')}\nglobalThis.renderFigure = renderFigure;`, page);
  return unit => {
    (section === 'listening' ? page.test : page.testData)[container] = [unit];
    const figures = section === 'reading' ? unit.content?.images || [] : [];
    return {
      recording: section === 'listening' ? page.sectionAudioUrl(unit) : null,
      images: [...figures.map(entry => page.renderFigure(entry)), ...unit.groups.map(group => page.renderGroup(group, 0))].flatMap(images)
    };
  };
}

const pages = {};
const rows = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(rows.map(({ section, unit }) => (pages[section] ||= open(section))(unit))));
