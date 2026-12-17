const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

function player(mode, response) {
  const events = {}, calls = [], modals = [];
  let page;
  const audio = {currentTime: 21.6};
  for (const name of ['Canplay','TimeUpdate','Seeked','Pause','Error','Play','Stop','Ended']) {
    audio['on'+name] = handler => { events[name] = handler; };
  }
  const context = {
    Page: p => { page = p; },
    getApp: () => ({globalData:{}}),
    wx: {createInnerAudioContext: () => audio, showModal: v => modals.push(v), setInnerAudioOption() {}},
    require: () => ({LEVELS:[], request: async url => { calls.push(url); return response; }}),
    clearTimeout, clearInterval
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../miniprogram/pages/student/listening', mode, 'index.js'), 'utf8'), context);
  const base = 'http://127.0.0.1';
  const track = {audio:'a.mp3?play=old'};
  Object.assign(page.data, {rootUrl:base, taskId:21, token:'local', activeSectionIndex:0,
    activeSection:track, exercise:track, audioBaseUrl:base+'/static/listening/', answers:{1:'unsent'}, currentIndex:3});
  page.setData = data => Object.assign(page.data,data);
  page.initAudio();
  return {page, audio, calls, modals, events};
}

for (const mode of ['cambridge','practice']) {
  test(mode+' renews the active task once without reloading responses', async () => {
    const track = {audio:'a.mp3?play=renewed'};
    const {page, audio, calls, modals, events} = player(mode,{ok:true, test:{sections:[track]},exercise:track});
    events.Error();
    events.Error();
    await new Promise(setImmediate);
    assert.equal(calls.length,1);
    assert.match(calls[0],mode==='cambridge'?/cambridge\/21\?.+rich_v2/:/listening\/task\/21\?/);
    assert.equal(audio.src,'http://127.0.0.1/static/listening/a.mp3?play=renewed');
    assert.equal(audio.startTime,21.6);
    assert.equal(modals.length,0);
    events.Canplay();
    assert.equal(page.data.audioReady,true);
    events.Error();
    await new Promise(setImmediate);
    assert.equal(calls.length,1);
    assert.equal(modals.length,1);
    assert.equal(page.data.answers[1],'unsent');
    assert.equal(page.data.currentIndex,3);
  });
  test(mode+' keeps the form on a revoked task or changed material',async () => {
    for (const response of [{ok:false},{ok:true,exercise:{audio:'other.mp3'},test:{sections:[{audio:'other.mp3'}]}}]) {
      const {page,audio,events,calls,modals} = player(mode,response);
      events.Error();
      await new Promise(setImmediate);
      assert.equal(calls.length,1);
      assert.equal(audio.src,undefined);
      assert.equal(page.data.answers[1],'unsent');
      assert.match(modals[0].content,/当前页面的答案仍保留/);
    }
  });
}
