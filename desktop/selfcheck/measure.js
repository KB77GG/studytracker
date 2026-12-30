// Only the browser's live media element is sampled. No decoded buffer or expected result is replayed.
const points = [[0, 431], [300, 997], [600, 1723]];
const formats = ["vbr", "cbr"];
const byId = id => document.getElementById(id);
const unsupported = "unsupported";

function requireCheck(ok, reason = unsupported) {
  if (!ok) throw Error(reason);
}

function preflight() {
  const Context = window.AudioContext;
  requireCheck(window.AbortSignal?.prototype.throwIfAborted && Context && "sinkId" in Context.prototype && window.isSecureContext &&
    window.crypto?.subtle?.digest && window.performance?.now && window.AbortController &&
    window.Audio && window.Blob && window.atob && window.URL?.createObjectURL &&
    URL.revokeObjectURL && window.AnalyserNode?.prototype.getFloatTimeDomainData &&
    AnalyserNode.prototype.getFloatFrequencyData && document.visibilityState === "visible");
  for (const name of ["close", "resume", "createMediaElementSource", "createAnalyser", "createGain"]) {
    requireCheck(typeof Context.prototype[name] === "function");
  }
}

async function verifiedBytes(id) {
  const bytes = Uint8Array.from(atob(byId(id + "-mp3").textContent), c => c.charCodeAt(0));
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const hex = Array.from(digest, b => b.toString(16).padStart(2, "0")).join("");
  requireCheck(hex === pins[id], "sample");
  return bytes;
}

function spectrum(analyser) {
  const bins = new Float32Array(analyser.frequencyBinCount).fill(NaN);
  const pcm = new Float32Array(analyser.fftSize).fill(NaN);
  analyser.getFloatFrequencyData(bins);
  analyser.getFloatTimeDomainData(pcm);
  const max = Math.max(...bins);
  const peak = bins.indexOf(max) * analyser.context.sampleRate / analyser.fftSize;
  const rms = Math.sqrt(pcm.reduce((sum, n) => sum + n * n, 0) / pcm.length);
  requireCheck(Number.isFinite(max) && Number.isFinite(rms) && rms > 0 && peak > 0, "silent");
  return {peak, rms};
}

// Every wait, including a stalled play/resume/digest, ends on cancellation or timeout.
class Probe {
  constructor() {
    this.stop = new AbortController();
    this.signal = this.stop.signal;
    this.tracks = [];
    this.nodes = [];
    this.deadline = performance.now() + 16000;
    this.watchdog = setTimeout(() => this.dispose("timeout"), 16000);
  }

  wait(start, timeout = 2600) {
    const {signal} = this;
    return new Promise((resolve, reject) => {
      if (signal.aborted) return reject(signal.reason);
      const abort = () => finish(reject, signal.reason);
      const timer = setTimeout(() => finish(reject, Error("timeout")), timeout);
      function finish(done, result) {
        clearTimeout(timer);
        signal.removeEventListener("abort", abort);
        done(result);
      }
      signal.addEventListener("abort", abort, {once: true});
      try {
        start(value => finish(resolve, value), error => finish(reject, error));
      } catch (error) {
        finish(reject, error);
      }
    });
  }

  task(fn) {
    return this.wait((resolve, reject) => fn().then(resolve, reject));
  }

  delay(ms) {
    return this.wait(resolve => {
      const timer = setTimeout(resolve, ms);
      this.signal.addEventListener("abort", () => clearTimeout(timer), {once: true});
    });
  }

  event(audio, type, action) {
    return this.wait(resolve => {
      audio.addEventListener(type, resolve, {once: true, signal: this.signal});
      action();
    });
  }

  guard() {
    this.signal.throwIfAborted();
    requireCheck(performance.now() < this.deadline, "timeout");
    requireCheck(document.visibilityState === "visible", "hidden");
    requireCheck(this.ctx.sinkId?.type === "none" && this.zero.gain.value === 0 &&
      this.ctx.state === "running" && this.ctx.sampleRate === 48000);
  }

  attach(id) {
    const audio = new Audio();
    const track = {id, audio};
    this.tracks.push(track);
    requireCheck(["maybe", "probably"].includes(audio.canPlayType("audio/mpeg")) &&
      typeof audio.play === "function" && typeof audio.load === "function" &&
      typeof audio.pause === "function" && "currentTime" in audio && "disableRemotePlayback" in audio);
    audio.disableRemotePlayback = true;
    audio.preload = "auto";
    const source = this.ctx.createMediaElementSource(audio);
    this.nodes.push(source);
    const analyser = this.ctx.createAnalyser();
    this.nodes.push(analyser);
    analyser.fftSize = 4096;
    analyser.smoothingTimeConstant = 0;
    requireCheck(source.mediaElement === audio && analyser.frequencyBinCount === 2048 &&
      typeof analyser.getFloatFrequencyData === "function" &&
      typeof analyser.getFloatTimeDomainData === "function");
    source.connect(analyser);
    analyser.connect(this.zero);
    track.analyser = analyser;
    audio.addEventListener("error", () => this.dispose("media"), {signal: this.signal});
  }

  async prepare() {
    this.ctx = new AudioContext({sinkId: {type: "none"}, sampleRate: 48000});
    requireCheck(this.ctx.sinkId?.type === "none");
    this.zero = this.ctx.createGain();
    this.nodes.push(this.zero);
    this.zero.gain.value = 0;
    requireCheck(this.zero.gain.value === 0);
    this.zero.connect(this.ctx.destination);
    const checkSink = () => {
      try { this.guard(); } catch { this.dispose(unsupported); }
    };
    this.ctx.addEventListener("sinkchange", checkSink, {signal: this.signal});
    for (const id of formats) this.attach(id);
    await this.task(() => this.ctx.resume());
    this.guard();
    this.ctx.addEventListener("statechange", checkSink, {signal: this.signal});
    // Untouched arrays or a throwing API mean no usable analyser, even if its methods exist.
    for (const {analyser} of this.tracks) {
      const bins = new Float32Array(analyser.frequencyBinCount).fill(NaN);
      const pcm = new Float32Array(analyser.fftSize).fill(NaN);
      analyser.getFloatFrequencyData(bins);
      analyser.getFloatTimeDomainData(pcm);
      requireCheck(!bins.includes(NaN) && pcm.every(Number.isFinite));
    }
    // Authenticate BOTH embedded files before creating the first playback URL.
    const files = await this.task(() => Promise.all(formats.map(verifiedBytes)));
    for (const [i, track] of this.tracks.entries()) {
      this.guard();
      const {audio} = track;
      track.url = URL.createObjectURL(new Blob([files[i]], {type: "audio/mpeg"}));
      requireCheck(track.url.startsWith("blob:"), "sample");
      await this.event(audio, "loadedmetadata", () => { audio.src = track.url; });
      requireCheck(Math.abs(audio.duration - 603) < 0.09 && audio.paused && audio.readyState >= 1,
        "sample");
    }
  }

  async measure({audio, analyser}, start, expected) {
    this.guard();
    if (start) await this.event(audio, "seeked", () => { audio.currentTime = start; });
    this.guard();
    const landed = audio.currentTime;
    requireCheck(!audio.seeking && audio.paused && Number.isFinite(landed), "media");
    await this.task(() => audio.play());
    this.guard();
    await this.delay(250);
    this.guard();
    const {peak, rms} = spectrum(analyser);
    const at = audio.currentTime;
    const moving = !audio.paused && !audio.seeking && audio.playbackRate === 1;
    const t = performance.now();
    await this.delay(380);
    this.guard();
    const wall = (performance.now() - t) / 1000;
    const media = audio.currentTime - at;
    const steady = moving && !audio.paused && !audio.seeking && audio.playbackRate === 1;
    audio.pause();
    requireCheck(audio.paused && [at, media, wall].every(Number.isFinite), "media");
    const clock = steady && Math.abs(landed - start) < 0.08 &&
      at > start + 0.08 && at < start + 0.65 && media > 0.25 && Math.abs(media - wall) < 0.13;
    const match = rms > 0.06 && Math.abs(peak - expected) < 20;
    return {start, expected, landed, peak, rms, at, wall, media, clock, match};
  }

  async run(progress) {
    try {
      await this.prepare();
    } catch (error) {
      if (this.signal.aborted) throw this.signal.reason;
      if (["sample", "timeout", "media"].includes(error.message)) throw error;
      throw Error(unsupported);
    }
    const results = {};
    let completed = 0;
    for (const track of this.tracks) {
      const samples = results[track.id] = [];
      for (const [start, expected] of points) {
        this.guard();
        progress(completed, track.id, start);
        samples.push(await this.measure(track, start, expected));
        completed++;
      }
    }
    this.guard();
    requireCheck(completed === 6, "media");
    return results;
  }

  dispose(reason) {
    if (this.signal.aborted) return;
    clearTimeout(this.watchdog);
    this.stop.abort(Error(reason));
    // A failure in one browser cleanup operation must not skip the others.
    const clean = fn => { try { fn(); } catch { /* continue releasing resources */ } };
    for (const {audio, url} of this.tracks) {
      clean(() => audio.pause());
      clean(() => audio.removeAttribute("src"));
      clean(() => audio.load());
      if (url) clean(() => URL.revokeObjectURL(url));
    }
    for (const node of this.nodes) clean(() => node.disconnect());
    if (this.ctx) clean(() => this.ctx.close().catch(() => {}));
  }
}
