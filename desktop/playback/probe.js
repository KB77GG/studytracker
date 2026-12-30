'use strict';

// The two hosts run exactly these checks. All media events come from HTMLAudioElement.
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const round = n => Math.round(n * 1000) / 1000;
function check(ok, code) {
  if (!ok) throw Error(code);
}
async function until(condition, code, timeout = 2000) {
  const due = performance.now() + timeout;
  while (!condition()) {
    check(performance.now() < due, code);
    await wait(15);
  }
}
function once(audio, event) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error(event + '-timeout')), 2000);
    audio.addEventListener(event, () => { clearTimeout(timer); resolve(); }, {once: true});
  });
}

async function readSignal(audio, context, analyser, hz, sample) {
  await wait(250);
  const spectrum = new Float32Array(analyser.frequencyBinCount);
  const pcm = new Float32Array(analyser.fftSize);
  analyser.getFloatFrequencyData(spectrum);
  analyser.getFloatTimeDomainData(pcm);
  const bin = spectrum.indexOf(Math.max(...spectrum));
  const peak = bin * context.sampleRate / analyser.fftSize;
  const rms = Math.sqrt(pcm.reduce((sum, v) => sum + v * v, 0) / pcm.length);
  Object.assign(sample, {at: round(audio.currentTime), expectedHz: hz, peakHz: round(peak), rms: round(rms)});
  sample.match = !audio.paused && !audio.seeking && rms > 0.06 && Math.abs(peak - hz) < 20;
}

async function clock(audio, rate, record) {
  const t = performance.now();
  const start = audio.currentTime;
  await wait(380);
  const wall = (performance.now() - t) / 1000;
  const media = audio.currentTime - start;
  Object.assign(record, {wall: round(wall), media: round(media), rate: audio.playbackRate});
  check(!audio.paused && audio.playbackRate === rate && media > 0.25 &&
    Math.abs(media - wall * rate) < 0.13, 'clock');
}

async function track(audio, signal, row, name, duration) {
  const mime = {'pulse.wav': 'audio/wav', 'seek.mp3': 'audio/mpeg', 'control.mp3': 'audio/mpeg',
    'pulse.m4a': 'audio/mp4; codecs="mp4a.40.2"'};
  row.advertised = audio.canPlayType(mime[name]);
  audio.src = name;
  row.duration = round(await SimulationAudio.waitForMetadata(audio, 2200));
  check(Math.abs(row.duration - duration) < 0.09, 'duration');
  row.markers = [];
  for (const [start, hz] of [[0, 431], [(duration - 3) / 2, 997], [duration - 3, 1723]]) {
    const sample = {start};
    row.markers.push(sample);
    try {
      if (start) {
        const seeked = once(audio, 'seeked');
        audio.currentTime = start;
        await seeked;
        sample.landed = round(audio.currentTime);
        check(Math.abs(audio.currentTime - start) < 0.08, 'seek');
      }
      await audio.play();
      await signal(hz, sample);
      check(sample.at > start + 0.08 && sample.at < start + 0.65, 'location');
      await clock(audio, 1, sample);
      audio.pause();
      if (start === 0) {
        const pausedAt = audio.currentTime;
        await wait(180);
        row.pauseDrift = round(Math.abs(audio.currentTime - pausedAt));
        check(audio.paused && row.pauseDrift < 0.025, 'pause');
        await audio.play();
        await clock(audio, 1, row.resumed = {});
        audio.pause();
      }
      check(sample.match, 'signal');
      sample.ok = true;
    } catch (e) {
      sample.ok = false;
      sample.error = failure(e);
    } finally {
      audio.pause();
    }
  }
  const missed = row.markers.find(marker => !marker.ok);
  check(!missed, missed?.error);
}

function failure(e) {
  return /^[a-zA-Z0-9_-]{1,50}$/.test(e.message) ? e.message : e.name;
}

async function damaged(audio, _signal, row) {
  try {
    await SimulationAudio.preflightResources([{url: 'bad.mp3'}],
      {createMedia: () => audio, timeoutMs: 2200});
  } catch (e) { row.rejection = e.message; }
  row.code = audio.error?.code;
  try { await audio.play(); } catch (e) { row.playError = e.name; }
  check(row.rejection === 'audio_metadata_failed' && [3, 4].includes(row.code) &&
    row.playError && audio.paused && !Number.isFinite(audio.duration), 'corrupt-accepted');
}

async function clip(audio, signal, row, mismatch) {
  const statuses = row.statuses = [];
  let plays = 0;
  audio.addEventListener('play', () => plays++);
  const player = ListeningClipPlayer.create({
    audio, selectSection(index, keep) {
      check(index === 1 && keep, 'section');
      audio.src = 'pulse.wav';
    },
    onStatus: (message, tone) => statuses.push({message, tone})
  });
  try {
    player.playWindow({sectionIndex: 1, start: 3, end: 4.65, strict: true,
      expectedDuration: mismatch ? 10 : 9, onInvalid: reason => { row.invalid = reason; }});
    await until(() => statuses.length, 'clip-load');
    if (mismatch) {
      await wait(300);
      row.plays = plays;
      check(row.invalid === 'audio_version_mismatch' && plays === 0 && audio.paused &&
        statuses.length === 1 && statuses[0].tone === 'error' &&
        !player.state().boundary && audio.currentTime === 0, 'strict');
      return;
    }
    await until(() => !audio.paused && audio.currentTime > 3.02, 'clip-start');
    await signal(997, row);
    check(row.match, 'signal');
    check(row.at < 3.65 && row.at > 3, 'clip-location');
    audio.playbackRate = 1.5;
    await once(audio, 'ratechange');
    await clock(audio, 1.5, row.accelerated = {});
    await until(() => audio.paused, 'clip-stop');
    row.stopped = round(audio.currentTime);
    check(Math.abs(row.stopped - 4.65) < 0.12 && !player.state().boundary &&
      plays === 1 && statuses.at(-1).message === '定位片段播放完毕。', 'boundary');
  } finally {
    player.cancel();
  }
}

async function simulation(audio, signal, row, name) {
  const resources = await SimulationAudio.preflightResources(
    [{url: 'first.wav'}, {url: 'next.wav'}], {timeoutMs: 2200});
  const durations = row.durations = resources.map(r => r.duration);
  check(durations[0] === 2 && durations[1] === 3, 'preflight');
  const states = row.states = [];
  const sections = row.sections = [];
  let plays = 0;
  audio.addEventListener('play', () => plays++);
  const timed = name === 'resume' || name === 'expired';
  const epoch = 100000;
  const position = ms => SimulationAudio.timelinePosition(durations, epoch, epoch + ms);
  const initial = position(timed ? 2280 : 0);
  const playlist = SimulationAudio.createLockedPlaylist({
    audio, resources, timeoutMs: 2200,
    onState: (state, detail) => states.push({state, index: detail.sectionIndex, offset: detail.resumedAt}),
    onSectionChange: index => sections.push(index),
    onError: error => { row.rejection = error.message; },
    onComplete: () => { row.completed = true; },
    offsetAtMetadata: timed ? index => {
      const pos = row.rechecked = position(name === 'resume' ? 2890 : 5020);
      return pos.complete || pos.sectionIndex !== index ? NaN : pos.offsetSeconds;
    } : undefined
  });
  try {
    const loaded = await playlist.loadSection(initial.sectionIndex, initial.offsetSeconds);
    if (name === 'expired') {
      await wait(220);
      row.plays = plays;
      check(!loaded && row.rechecked.complete && !playlist.snapshot().started && !sections.length &&
        row.rejection === 'expired_audio_slot' && states[0]?.state === 'error' &&
        audio.paused && !plays, 'expired');
      return;
    }
    check(loaded && states[0]?.state === 'playing', 'playlist');
    if (name === 'sequence') {
      await signal(431, row.first = {});
      check(row.first.match, 'signal');
      await until(() => states[1]?.state === 'playing', 'next', 3600);
      await signal(1723, row.second = {});
      check(row.second.match, 'signal');
      await until(() => row.completed, 'complete', 4000);
      check(sections.join() === '0,1' && states.map(s => s.state).join() === 'playing,playing,complete' &&
        playlist.snapshot().complete && plays === 2 && audio.ended, 'order');
    } else if (name === 'resume') {
      row.initial = initial;
      await signal(1723, row);
      check(row.match, 'signal');
      check(sections.join() === '1' && Math.abs(states[0].offset - 0.89) < 0.01 &&
        row.at > 0.98 && row.at < 1.45, 'timeline');
      await clock(audio, 1, row.progress = {});
    } else {
      await until(() => playlist.snapshot().lastAllowedTime > 0.15, 'initial-clock');
      const before = row.before = round(playlist.snapshot().lastAllowedTime);
      if (name === 'seekLock') {
        audio.currentTime = row.attempt = 1.66;
        check(audio.seeking, 'seek-attempt');
        await until(() => !audio.seeking, 'seek-ended');
      } else if (name === 'pauseLock') {
        audio.pause();
        check(audio.paused, 'pause-attempt');
        await until(() => !audio.paused && plays >= 2, 'pause-lock');
      } else {
        audio.playbackRate = 1.75;
        check(audio.playbackRate === 1.75, 'speed-attempt');
        await until(() => audio.playbackRate === 1, 'rate-lock');
      }
      row.after = round(audio.currentTime);
      check(Math.abs(row.after - before) < 0.35 && !audio.paused, 'position-lock');
      await clock(audio, 1, row.progress = {});
      check(sections.join() === '0' && !row.completed, 'skip');
    }
    check(!row.rejection, 'simulation-error');
  } finally {
    playlist.destroy();
  }
}

async function runChecks() {
  const cases = {};
  const context = new AudioContext({sinkId: {type: 'none'}});
  check(context.sinkId?.type === 'none', 'silent-sink');
  await context.resume();
  const zero = context.createGain();
  zero.gain.value = 0;
  zero.connect(context.destination);
  async function test(name, fn, ...args) {
    const row = cases[name] = {ok: false};
    const audio = document.body.appendChild(new Audio());
    const source = context.createMediaElementSource(audio);
    const analyser = context.createAnalyser();
    analyser.fftSize = 4096;
    analyser.smoothingTimeConstant = 0;
    source.connect(analyser).connect(zero);
    try {
      await fn(audio, (hz, sample) => readSignal(audio, context, analyser, hz, sample), row, ...args);
      row.ok = true;
    } catch (e) {
      row.error = failure(e);
      row.mediaError = audio.error?.code;
    } finally {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      audio.remove();
      source.disconnect();
      analyser.disconnect();
    }
  }
  try {
    for (const file of ['pulse.wav', 'seek.mp3', 'control.mp3', 'pulse.m4a']) {
      await test(file, track, file, file.endsWith('.mp3') ? 603 : 9);
    }
    await test('damaged', damaged);
    await test('clip', clip, false);
    await test('wrongVersion', clip, true);
    for (const name of ['sequence', 'seekLock', 'pauseLock', 'rateLock', 'resume', 'expired']) {
      await test(name, simulation, name);
    }
    return cases;
  } finally {
    await context.close();
  }
}
