"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");
const sha = data => createHash("sha256").update(data).digest("hex");
const {S, CHROME, NODE_PATH} = process.env;
const work = path.join(S, "work");
assert.equal(work, "/Users/REVIEW_USER/.local/share/studytracker/sage-selfcheck-20261228/work");
assert.equal(fs.realpathSync(work), work);
assert.equal(fs.statSync(work).mode & 0o777, 0o700);
assert.equal(sha(fs.readFileSync(CHROME)), "11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3");
const temp = fs.mkdtempSync(path.join(work, "check-"));
const copy = path.join(temp, "学习桌 离线自检.html");
const url = pathToFileURL(copy).href;
const env = {HOME:temp, CFFIXED_USER_HOME:temp, TMPDIR:temp, LANG:"en_US.UTF-8", PATH:"/usr/bin:/bin:/usr/sbin:/sbin"};
Object.assign(process.env, env);
const flags = ["--headless", "--mute-audio", "--disable-audio-input", "--disable-audio-output",
  "--disable-background-networking", "--disable-sync", "--no-first-run", "--enable-automation",
  "--remote-debugging-pipe", "--user-data-dir=" + path.join(temp, "profile")];

async function run() {
  const {chromium} = require(path.join(NODE_PATH, "playwright"));
  fs.copyFileSync(path.join(work, "Sage-Path-D5.21.html"), copy);
  const browser = await chromium.launch({
    executablePath:CHROME, headless:true, chromiumSandbox:true, args:flags,
    ignoreDefaultArgs:true, env, timeout:12000
  });
  try {
    const cdp = await browser.newBrowserCDPSession();
    const {arguments: args} = await cdp.send("Browser.getBrowserCommandLine");
    assert(flags.every(f => args.includes(f)));
    assert(!args.some(a => /no-sandbox|disable-.*sandbox|disable-web-security|remote-debugging-port/.test(a)));
    const context = await browser.newContext({offline:true, permissions:[], serviceWorkers:"block", acceptDownloads:false});
    const issues = [];
    const allowed = request => request.method() === "GET" &&
      (request.url() === url || request.url().startsWith("blob:"));
    context.on("request", r => { if (!allowed(r)) issues.push("external request"); });
    await context.route("**/*", r => allowed(r.request()) ? r.continue() : r.abort());
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on("console", m => issues.push(m.text().slice(0, 160)));
    page.on("pageerror", e => issues.push(e.message.slice(0, 160)));
    page.on("popup", () => issues.push("popup"));
    page.on("download", () => issues.push("download"));
    await page.addInitScript(observe);
    await page.goto(url);
    const session = await context.newCDPSession(page);
    await session.send("Network.enable");
    await session.send("Network.overrideNetworkState", {
      offline:true, latency:0, downloadThroughput:-1, uploadThroughput:-1
    });
    assert(await page.evaluate(() => !navigator.onLine));
    assert.deepEqual(issues, []);
    await tests(page);
    await corruptFile(page,session);
    assert.equal(page.url(), url);
    assert.equal(context.pages().length, 1);
    assert.deepEqual(await context.storageState({indexedDB:true}), {cookies:[], origins:[]});
    assert.deepEqual(issues, []);
    await context.close();
    console.log("OK · offline sandboxed Chromium", browser.version());
  } finally {
    await browser.close();
  }
}

// Measurements in normal mode are observed without altering playback or analyser data.
// Failure modes live in the test harness only. No application test hooks.
function observe() {
  const stats = window.stats = {plays:[], created:[], revoked:[], faults:[], readings:[]};
  const contexts = [], elements = [];
  const graph = new WeakMap(), gains = new WeakMap();
  const Context = window.AudioContext;
  const {play, canPlayType} = HTMLMediaElement.prototype;
  const {createMediaElementSource, createGain, resume} = Context.prototype;
  const {createObjectURL, revokeObjectURL} = URL;
  const {getFloatFrequencyData, getFloatTimeDomainData} = AnalyserNode.prototype;
  const digest = crypto.subtle.digest.bind(crypto.subtle);
  const mode = () => window.failureTest;
  window.AudioContext = new Proxy(Context, {
    construct(Target, args, ctor) {
      if (args[0]?.sinkId?.type !== "none") {
        stats.faults.push("sink");
        throw Error();
      }
      const ctx = Reflect.construct(Target, args, ctor);
      contexts.push(ctx);
      if (mode() === "sink") Object.defineProperty(ctx, "sinkId", {value:""});
      return ctx;
    }
  });
  Context.prototype.createGain = function () {
    if (mode() === "gain") throw Error();
    const gain = createGain.call(this);
    gains.set(this, gain);
    return gain;
  };
  Context.prototype.createMediaElementSource = function (el) {
    elements.push(el);
    graph.set(el, this);
    return createMediaElementSource.call(this, el);
  };
  Context.prototype.resume = function () {
    return mode() === "stall" ? new Promise(() => {}) : resume.call(this);
  };
  HTMLMediaElement.prototype.canPlayType = function (type) {
    return mode() === "codec" ? "" : canPlayType.call(this, type);
  };
  HTMLMediaElement.prototype.play = function () {
    const ctx = graph.get(this);
    if (ctx?.sinkId?.type !== "none" || gains.get(ctx)?.gain.value !== 0 || !this.disableRemotePlayback) {
      stats.faults.push("output");
      throw Error();
    }
    stats.plays.push(this.currentTime);
    if (mode() === "denied") return Promise.reject(Error());
    if (mode() === "media") {
      queueMicrotask(() => this.dispatchEvent(new Event("error")));
      return new Promise(() => {});
    }
    if (mode() === "late") return new Promise(resolve => { window.resumeOld = resolve; });
    return play.call(this);
  };
  AnalyserNode.prototype.getFloatFrequencyData = function (bins) {
    if (mode() === "analyser") throw Error();
    getFloatFrequencyData.call(this, bins);
    const max = Math.max(...bins);
    if (Number.isFinite(max)) stats.readings.push(bins.indexOf(max) * this.context.sampleRate / this.fftSize);
  };
  AnalyserNode.prototype.getFloatTimeDomainData = function (pcm) {
    getFloatTimeDomainData.call(this, pcm);
    if (mode() === "silence") pcm.fill(0);
  };
  crypto.subtle.digest = (...args) => mode() === "digest" ? Promise.reject(Error()) : digest(...args);
  URL.createObjectURL = blob => {
    const uri = createObjectURL(blob);
    if (blob.type !== "audio/mpeg") stats.faults.push("unexpected blob");
    stats.created.push(uri);
    return uri;
  };
  URL.revokeObjectURL = uri => { stats.revoked.push(uri); revokeObjectURL(uri); };
  for (const method of ["getUserMedia", "enumerateDevices", "getDisplayMedia"]) {
    if (navigator.mediaDevices) navigator.mediaDevices[method] = () => {
      stats.faults.push("device access");
      throw Error();
    };
  }
  window.clean = () => contexts.every(ctx => ctx.state === "closed") &&
    elements.every(el => el.paused && !el.getAttribute("src")) &&
    stats.created.length === stats.revoked.length &&
    stats.created.every(uri => stats.revoked.includes(uri));
}

const state = (page, expected) => page.waitForFunction(
  name => document.querySelector("#check").dataset.state === name, expected, {timeout:9500});
const focus = (page, selector) => page.$eval(selector, el => document.activeElement === el);

async function fits(page) {
  const widths = [[320,668],[390,844],[660,360],[768,1024],[1280,720,2],[1280,720]];
  for (const [width,height,zoom=1] of widths) {
    await page.setViewportSize({width,height});
    const overflows = await page.evaluate(scale => {
      document.body.style.zoom = scale;
      const nodes = [document.documentElement, ...document.querySelectorAll(
        "main,.wrap,h1,h2,h3,.action,button,.line,.report,.track,details,dialog,#list,#text")];
      return nodes.filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 1).map(n => n.id || n.tagName);
    }, zoom);
    assert.deepEqual(overflows, [], "overflow at " + width + " x " + zoom + ": " + overflows);
  }
}

async function released(page) {
  await page.waitForFunction(() => window.clean());
  assert.deepEqual(await page.evaluate(() => window.stats.faults), []);
}

async function actual(page) {
  await state(page,"idle");
  await fits(page);
  await page.evaluate(() => document.getElementById("start").click());
  assert.deepEqual(await page.evaluate(() => [stats.plays.length,stats.created.length]),[0,0]);
  await page.keyboard.press("Tab");
  assert(await focus(page,"#start"));
  await page.keyboard.press("Enter");
  await state(page,"running");
  assert(await focus(page,"#cancel"));
  assert(await page.isDisabled("#about"));
  await state(page,"done");
  assert(await focus(page,"#start"));
  await released(page);
  const log = await page.evaluate(() => ({
    ...stats,
    rows:[...document.querySelectorAll(".track li")].map(row => [row.dataset.start,
      ...Array.from(row.children, child => child.textContent)])
  }));
  assert.equal(log.created.length,2);
  assert.equal(log.plays.length,6);
  assert.equal(log.rows.length,6);
  const peaks = [433.594,234.375,234.375,433.594,996.094,1722.656];
  assert.deepEqual(log.readings.map(hz => +hz.toFixed(3)),peaks);
  log.rows.forEach(([start,label,signal,timing],i) => {
    const seconds = [0,300,600][i%3];
    assert.equal(start,String(seconds));
    assert(Math.abs(log.plays[i] - seconds) < .08);
    assert(label.includes([1,2].includes(i) ? "声音不符" : "声音匹配"));
    assert(label.includes("时钟正常"));
    assert(signal.includes("目标 " + [431,997,1723][i%3] + " Hz，实测 " + peaks[i].toFixed(3)));
    assert(Number(signal.split("RMS ")[1]) > .06);
    const [landed, at, wall, media] = timing.match(/\d+\.\d+/g).map(Number);
    assert(Math.abs(landed-seconds) < .08 && at-seconds > .08 && at-seconds < .65);
    assert(media > .25 && Math.abs(wall-media) < .13);
  });
  assert.match(await page.innerText("#status"),/偏差/);
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  assert(await page.isVisible("#vbr li"));
  await page.click("#cbr summary");
  await fits(page);
  console.log("Chromium D5.19 control reproduced (VBR miss at 300 and 600 s)",JSON.stringify(log.rows));
}

async function noResult(page) {
  assert.equal(await page.locator(".track li, [data-result=match]").count(), 0);
  assert.equal(await page.locator(".track details:visible").count(), 0);
  assert(!/都匹配/.test(await page.innerText("#check")));
}

async function interruptions(page) {
  const begin = async mode => {
    const before = await page.evaluate(mode => {
      window.failureTest = mode;
      return stats.plays.length;
    }, mode);
    await page.click("#start");
    await state(page,"running");
    await page.waitForFunction(n => stats.plays.length > n,before);
    await noResult(page);
  };
  await begin("late");
  await page.click("#cancel");
  await state(page,"cancelled");
  await released(page);
  await begin("");
  await page.evaluate(() => window.resumeOld());
  await page.waitForFunction(() => document.querySelector("#progress").value >= 1);
  await state(page,"running");
  await page.keyboard.press("Escape");
  await state(page,"cancelled");
  await released(page);
  await noResult(page);
  for (const kind of ["pagehide","visibilitychange","freeze"]) {
    await begin("");
    await page.evaluate(kind => {
      if (kind === "pagehide") window.dispatchEvent(new PageTransitionEvent("pagehide"));
      if (kind === "visibilitychange") {
        Object.defineProperty(document, "hidden", {configurable:true, value:true});
        document.dispatchEvent(new Event(kind));
        delete document.hidden;
      }
      if (kind === "freeze") document.dispatchEvent(new Event(kind));
    },kind);
    await state(page,"cancelled");
    await released(page);
    await noResult(page);
  }
  console.log("OK · cancel, retry, delayed play, Esc, pagehide, hidden, freeze");
}

async function negatives(page) {
  for (const mode of ["sink","gain","codec","analyser","digest","stall","denied","media","silence"]) {
    const before = await page.evaluate(mode => {
      window.failureTest = mode;
      return stats.plays.length;
    },mode);
    await page.click("#start");
    const unsupported = ["sink","gain","codec","analyser","digest"].includes(mode);
    await state(page,unsupported ? "unsupported" : "error");
    const plays = await page.evaluate(() => stats.plays.length);
    assert.equal(plays-before, ["denied","media","silence"].includes(mode) ? 1 : 0, mode);
    assert.match(await page.innerText("#status"),/无法检测/);
    if (mode === "stall") assert.match(await page.innerText("#advice"),/超时/);
    await released(page);
    await noResult(page);
  }
  await page.evaluate(() => {window.failureTest = "";});
  console.log("OK · 9 failures, no play for failed preflight, no stale results, resources released");
}

async function reader(page) {
  const before = await page.evaluate(() => stats.plays.length);
  await page.click("#about");
  assert(await focus(page,"#back"));
  assert.equal(await page.locator("#list button").count(),501);
  await fits(page);
  await page.keyboard.press("Tab");
  assert(await focus(page,"#search"));
  await page.keyboard.type("FFmpeg");
  await page.keyboard.press("Enter");
  assert(await focus(page,"#close"));
  assert.equal(sha(await page.textContent("#text")),"903a6faa336b60d419bc6eb2bcffe4ca8bd9446735e5de4fcc901c80e9f22327");
  await page.keyboard.press("Tab");
  assert(await focus(page,"#text"));
  await page.keyboard.press("Escape");
  assert(await focus(page,"#list button[data-no='108']"));
  await page.fill("#search","Symphonia #３９８–４０９");
  assert.equal(await page.locator("#list button").count(),12);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  assert.match(await page.textContent("#title"),/#409/);
  await page.keyboard.press("Escape");
  await page.fill("#search","Mozilla public license");
  assert.equal(await page.locator("#list button[data-no='354']").count(),1);
  await page.click("#list button[data-no='354']");
  await fits(page);
  assert(await page.$eval("#text",el => {
    el.scrollTop = el.scrollHeight;
    return el.scrollTop > 0 && el.scrollTop + el.clientHeight + 1 >= el.scrollHeight;
  }));
  await page.click("#close");
  await page.fill("#search","Copyright (c) Electron");
  assert(await page.isVisible("#mit"));
  await page.fill("#search","</script><img src=x>");
  assert(await page.isVisible("#empty"));
  await page.keyboard.press("Escape");
  assert.equal(await page.inputValue("#search"),"");
  assert(await page.evaluate(() => {
    const rows = JSON.parse(document.getElementById("data").textContent).rows;
    const text = document.getElementById("text");
    const buttons = [...document.querySelectorAll("#list button")];
    return buttons.length === 501 && buttons.every((button,i) => {
      button.click();
      const ok = document.querySelector("dialog").open && text.textContent === rows[i].text &&
        text.childElementCount === 0 && button.textContent === "#" + rows[i].no + rows[i].title;
      document.getElementById("close").click();
      return ok;
    });
  }));
  await page.evaluate(() => {
    document.querySelector("#list button").click();
    document.getElementById("close").click();
    document.getElementById("mit").click();
  });
  await page.waitForTimeout(100);
  assert.equal(sha(await page.textContent("#text")),"5154e165bd6c2cc0cfbcd8916498c7abab0497923bafcd5cb07673fe8480087d");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  assert(await focus(page,"#about"));
  assert.equal(await page.evaluate(() => stats.plays.length),before);
  console.log("OK · MIT + 501 notices, search, keyboard, long text, late close, 320–1280 px and CSS zoom");
}

async function corruptFile(page,session) {
  const bytes = fs.readFileSync(copy);
  const needle = Buffer.from('id="cbr-mp3">');
  const offset = bytes.indexOf(needle) + needle.length;
  assert(offset > needle.length);
  bytes[offset] = bytes[offset] === 65 ? 66 : 65;
  fs.writeFileSync(copy,bytes);
  await page.reload();
  await session.send("Network.overrideNetworkState", {
    offline:true, latency:0, downloadThroughput:-1, uploadThroughput:-1
  });
  await page.click("#start");
  await state(page,"error");
  assert.match(await page.innerText("#advice"),/校验失败/);
  assert.deepEqual(await page.evaluate(() => [stats.plays.length,stats.created.length]),[0,0]);
  await released(page);
  await noResult(page);
  console.log("OK · local copy with one altered CBR byte rejected before either track plays");
}

async function tests(page) {
  await actual(page);
  await interruptions(page);
  await negatives(page);
  await reader(page);
  await page.click("#start");
  await state(page,"done");
  assert.match(await page.innerText("#status"),/偏差/);
  await released(page);
  assert.equal(await page.locator("a, [href], [src], [download], form, [type=file], iframe").count(),0);
}
run().catch(error => {console.error(error);process.exitCode = 1;})
  .finally(() => fs.rmSync(temp, {recursive:true, force:true}));
