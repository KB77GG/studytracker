"use strict";

// Replay only the 206 fixtures prepared by Flask. No live origin or local file URL.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {chromium} = require("playwright");
const {CHROME, HOME, CFFIXED_USER_HOME, TMPDIR} = process.env;
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const origin = "https://practice.invalid";
const env = {HOME, CFFIXED_USER_HOME, TMPDIR, LANG:"en_US.UTF-8", PATH:"/usr/bin:/bin:/usr/sbin:/sbin"};
assert.equal(HOME, CFFIXED_USER_HOME);
assert.equal(HOME, TMPDIR);
assert.equal(fs.realpathSync(HOME), HOME);
assert.equal(fs.statSync(HOME).mode & 0o777, 0o700);
assert.equal(createHash("sha256").update(fs.readFileSync(CHROME)).digest("hex"),
  "11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3");
const flags = ["--headless", "--mute-audio", "--disable-audio-input", "--disable-audio-output",
  "--disable-background-networking", "--disable-sync", "--no-first-run", "--enable-automation",
  "--remote-debugging-pipe", "--user-data-dir=" + path.join(HOME, "profile")];

async function measure({rate, url, points, noise}) {
  const ctx = new AudioContext({sampleRate:rate, sinkId:{type:"none"}});
  const audio = new Audio();
  const analyser = ctx.createAnalyser(), zero = ctx.createGain();
  zero.gain.value = 0;
  analyser.fftSize = noise ? 32768 : 4096;
  analyser.smoothingTimeConstant = 0;
  audio.disableRemotePlayback = true;
  audio.preload = "auto";
  function guard() {
    if (ctx.sinkId?.type !== "none" || ctx.sampleRate !== rate || zero.gain.value !== 0)
      throw Error("no silent measurement");
  }
  const event = (name, action) => new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error("timeout " + name + " at " + audio.currentTime + " state " + audio.readyState)), 5000);
    audio.onerror = () => reject(Error(audio.error?.message));
    audio.addEventListener(name, () => { clearTimeout(timer); resolve(); }, {once:true});
    action();
  });
  const rows = [];
  try {
    guard();
    ctx.createMediaElementSource(audio).connect(analyser).connect(zero).connect(ctx.destination);
    await ctx.resume();
    await event("loadedmetadata", () => {audio.src = url;});
    for (const target of points) {
      const start = performance.now();
      await event("seeked", () => {audio.currentTime = target;});
      const landed = audio.currentTime;
      await audio.play();
      const ms = performance.now() - start;
      const tail = audio.duration - target < 0.18;
      if (tail) {
        if (!audio.ended) await event("ended", () => {});
      } else {
        await new Promise(r => setTimeout(r, noise ? 211 : 250));
      }
      guard();
      const clock = audio.currentTime;
      const pcm = new Float32Array(analyser.fftSize);
      analyser.getFloatTimeDomainData(pcm);
      const rms = Math.sqrt(pcm.reduce((sum, n) => sum + n*n, 0) / pcm.length);
      const row = {target, landed, ms, clock, rms, duration:audio.duration, ended:audio.ended};
      if (noise) {
        row.pcm = new Uint8Array(pcm.buffer).toBase64();
      } else {
        const bins = new Float32Array(analyser.frequencyBinCount);
        analyser.getFloatFrequencyData(bins);
        row.hz = bins.indexOf(Math.max(...bins)) * rate / analyser.fftSize;
      }
      audio.pause();
      rows.push(row);
    }
  } finally {
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
    await ctx.close();
  }
  return rows;
}

async function runCase(browser, job) {
  const context = await browser.newContext({
    offline:true, permissions:[], serviceWorkers:"block", acceptDownloads:false
  });
  const body = fs.readFileSync(path.join(HOME, job.file));
  const issues = [];
  const ranges = [];
  try {
    await context.route("**/*", route => {
      const request = route.request();
      if (request.method() === "GET" && request.url() === origin + "/" &&
          request.resourceType() === "document") {
        return route.fulfill({contentType:"text/html", body:"<button>start</button>"});
      }
      const span = /^bytes=([0-9]+)-$/.exec(request.headers().range);
      if (request.method() === "GET" && request.url() === origin + job.url &&
          request.resourceType() === "media" && span && Number(span[1]) < body.length) {
        const offset = Number(span[1]);
        ranges.push(offset);
        const headers = {...job.headers, "Content-Length":String(body.length - offset),
          "Content-Range":"bytes " + offset + "-" + (body.length - 1) + "/" + body.length};
        return route.fulfill({status:206, headers, body:body.subarray(offset)});
      }
      console.error("denied", request.resourceType(), request.headers().range);
      issues.push(request.resourceType());
      return route.abort();
    });
    const page = await context.newPage();
    page.on("pageerror", err => issues.push(err.message));
    await page.goto(origin + "/");
    const cdp = await context.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.overrideNetworkState", {
      offline:true, latency:0, downloadThroughput:-1, uploadThroughput:-1
    });
    await page.click("button");
    assert(await page.evaluate(() => !navigator.onLine));
    // A fresh silent graph for each waveform leaves no samples from an earlier play.
    const groups = job.noise ? job.points.map(t => [t]) : [job.points];
    const rows = [];
    for (const points of groups) {
      rows.push(...await page.evaluate(measure, {url:job.url, rate:job.rate, noise:job.noise, points}));
    }
    assert(ranges.length >= 1);
    assert.deepEqual(issues, []);
    return {name:job.name, ranges, rows};
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch({
    executablePath:CHROME, headless:true, chromiumSandbox:true, args:flags,
    ignoreDefaultArgs:true, env, timeout:12000
  });
  try {
    const cdp = await browser.newBrowserCDPSession();
    const {arguments:args} = await cdp.send("Browser.getBrowserCommandLine");
    assert(flags.every(f => args.includes(f)));
    assert(!args.some(a => /no-sandbox|disable-.*sandbox|disable-web-security|remote-debugging-port/.test(a)));
    const results = [];
    for (const job of cases) results.push(await runCase(browser, job));
    console.log(JSON.stringify({version:browser.version(), results}));
  } finally {
    await browser.close();
  }
})().catch(err => {console.error(err); process.exitCode = 1;});
