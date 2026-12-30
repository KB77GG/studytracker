"use strict";
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

const {N, TMPDIR, CHROME} = process.env;
const work = fs.realpathSync(path.join(N, "work"));
assert(fs.realpathSync(TMPDIR).startsWith(work + path.sep));
const temp = fs.mkdtempSync(path.join(TMPDIR, "d515-"));
const copy = path.join(temp, "离线 查阅页.html");
fs.copyFileSync(path.join(work, "Sage-Path-D5.15.html"), copy);
const url = pathToFileURL(copy).href;
const sha = buffer => createHash("sha256").update(buffer).digest("hex");

async function fits(page) {
  const overflow = await page.evaluate(() => {
    const nodes = [document.documentElement, ...document.querySelectorAll(
      "main, button, aside, details, code, #results, #samples, dialog, pre")];
    return nodes.filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 1)
      .map(n => n.id || n.tagName);
  });
  assert.deepEqual(overflow, []);
}

async function reader(page) {
  const focus = selector => page.$eval(selector, el => el === document.activeElement);
  await page.keyboard.press("Tab");
  assert(await focus("#enter"));
  await page.keyboard.press("Enter");
  assert(await focus("#read"));
  assert.equal(await page.locator("#results button").count(), 501);

  // Verify actual rendered text for every row, including duplicates and escaped markup.
  const opened = await page.evaluate(() => {
    const data = JSON.parse(document.getElementById("data").textContent);
    const text = document.getElementById("text");
    const buttons = Array.from(document.querySelectorAll("#results button"));
    return buttons.every((button, i) => {
      const row = data.rows[i];
      button.click();
      const matches = text.textContent === row.text && text.childElementCount === 0 &&
        button.textContent === "#" + row.no + row.title && document.querySelector("dialog").open;
      document.getElementById("close").click();
      return matches;
    });
  });
  assert(opened);
  await page.click("#ff");
  // A queued close event from FFmpeg must not erase the newly opened MIT body.
  await page.evaluate(() => {
    document.querySelector("#results button").click();
    document.querySelector("#close").click();
    document.querySelector("#mit").click();
  });
  await page.waitForTimeout(100);
  assert.equal(sha(await page.textContent("#text")),
    "5154e165bd6c2cc0cfbcd8916498c7abab0497923bafcd5cb07673fe8480087d");
  await page.keyboard.press("Escape");
  await page.fill("#query", "FFmPeG");
  await page.keyboard.press("Enter");
  assert(await focus("#close"));
  assert.equal(sha(await page.textContent("#text")),
    "903a6faa336b60d419bc6eb2bcffe4ca8bd9446735e5de4fcc901c80e9f22327");
  await page.keyboard.press("Tab");
  assert(await focus("#text"));
  await page.keyboard.press("Escape");
  assert(await focus("#results button"));
  for (const term of ["Symphonia", "#398–409", "398-#409", "Symphonia #398–409"]) {
    await page.fill("#query", term);
    assert.deepEqual(await page.locator("#results span").allTextContents(),
      Array.from({length:12}, (_,i) => "#" + (398+i)));
  }
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  assert.match(await page.textContent("#title"), /#409/);
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowUp");
  assert.equal(await page.textContent(":focus span"), "#408");
  await page.fill("#query", "BoringSSL");
  assert.equal(await page.locator("#results button").count(), 2);
  await page.fill("#query", "<img src=x>");
  assert(await page.isVisible("#empty"));
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#results button").count(), 501);
  await page.keyboard.press("Escape");
  assert(await focus("#enter"));
  console.log("OK · 501 rendered bodies, MIT / FFmpeg rapid switch, search, keyboard and focus");
}

async function layouts(page) {
  for (const width of [1280, 768, 390, 320]) {
    await page.setViewportSize({width, height:780});
    await fits(page);
    await page.click("#enter");
    await fits(page);
    await page.click("#mit");
    await fits(page);
    await page.click("#close");
    assert(await page.$eval("#mit", el => el === document.activeElement));
    for (const no of ["#72", "１０８", "FFmpeg #108", "398", "#501"]) {
      await page.fill("#query", no);
      await page.click("#results button");
      await fits(page);
      await page.keyboard.press("Escape");
    }
    await page.click("#sym");
    assert.equal(await page.locator("#results button").count(), 12);
    await page.click("#clear");
    await page.click("#access");
    for (const s of await page.locator("#sources summary").all()) await s.click();
    assert.equal(await page.locator("#limits li").count(), 12);
    assert.match(await page.innerText("#sources"), /deliverable=false/);
    await fits(page);
    await page.click("#back");
  }
  console.log("OK · 1280 / 768 / 390 / 320 about, notices, long texts and expanded details");
}

async function save(page) {
  const files = [];
  for (const button of await page.locator("#samples button").all()) {
    const pending = page.waitForEvent("download");
    await button.click();
    const download = await pending;
    const name = download.suggestedFilename();
    assert.match(name, /^demo-(list|notes|guide)\.txt$/);
    const file = path.join(temp, name);
    await download.saveAs(file);
    const actual = fs.readFileSync(file);
    const reference = await page.locator("#samples li").nth(files.length).textContent();
    assert(reference.includes(sha(actual)) && reference.includes(actual.length + " 字节"));
    assert.match(actual.toString(), /^SAGE-PATH-DEMO-ONLY\nversion=SIM-A\nbuild=TRY-07\narch=PAPER\n/);
    files.push(file);
  }
  assert.equal(new Set(files).size, 3);
  return files;
}

async function drill(page) {
  await page.click("#enter");
  await page.click("#access");
  const saved = await save(page);
  const openPicker = async () => {
    const pending = page.waitForEvent("filechooser");
    await page.click("#choose");
    return pending;
  };
  const settled = async () => {
    await page.waitForFunction(() => /演练未通过|3 件合成文本均匹配/.test(
      document.getElementById("outcome").textContent));
    assert.equal(await page.$eval("#files", e => e.files.length), 0);
  };
  const cleared = async () => {
    assert.doesNotMatch(await page.textContent("#practice"), /均匹配|已匹配|实测|未通过/);
    assert.equal(await page.$eval("#files", e => e.files.length), 0);
  };
  const valid = async () => {
    const picker = await openPicker();
    await cleared();
    await picker.setFiles([...saved].reverse());
    await settled();
    assert.match(await page.textContent("#outcome"), /3 件合成文本均匹配.*不得分发/);
    for (const note of await page.locator("#samples span").allTextContents()) {
      assert.match(note, /已匹配.*SHA-256 一致/);
    }
    await fits(page);
  };
  await valid();
  await page.click("#reset");
  await cleared();
  await valid();
  await openPicker();
  await cleared();
  await page.dispatchEvent("#files", "cancel");
  await cleared();
  await valid();
  await page.keyboard.press("Escape");
  await cleared();
  await page.click("#access");

  const mock = (name, buffer) => ({name, mimeType:"text/plain", buffer:Buffer.from(buffer)});
  const original = saved.map(file => mock(path.basename(file), fs.readFileSync(file)));
  const [list, notes, guide] = original;
  const modified = (from, to) => {
    const value = notes.buffer.toString().replace(from, to);
    assert.notEqual(value, notes.buffer.toString());
    return [list, mock(notes.name, value), guide];
  };
  const cases = [
    [modified("SIM-A", "SIM-B"), /版本不符/],
    [modified("TRY-07", "TRY-08"), /构建号不符/],
    [modified("PAPER", "OTHER"), /架构不符/],
    [modified("demo-notes", "demo-guide"), /文件名标识不符/],
    [modified("月升", "日落"), /SHA-256 不符/],
    [modified("晚星", ""), /长度不符/],
    [modified("SAGE-PATH-DEMO-ONLY", "Sage Path 0.5.11 (511) arm64"), /演练标识不符/],
    [[list, guide], /缺件/],
    [[list, list, guide], /文件重复/],
    [[list, notes, guide, notes], /文件重复/],
    [[list, mock(notes.name, Buffer.alloc(257)), guide], /文件过长/],
    [[list, mock(notes.name, Buffer.alloc(0)), guide], /长度不符/],
    [[mock(list.name, list.buffer.toString().replace("guide", "other")), notes, guide], /SHA-256 不符/],
    [[mock("demo-list (1).txt", list.buffer), notes, guide], /文件名不符/],
    [[...original, mock("manifest.json", '{"deliverable":true}')], /第 4 件未读取/],
    [[...original, mock("official.zip", "mock")], /多件/],
    [Array(13).fill(notes), /文件过多/],
  ];
  for (const [files, pattern] of cases) {
    await page.setInputFiles("#files", files);
    await settled();
    assert.match(await page.textContent("#outcome"), /演练未通过.*备用联系方式尚未设置/);
    assert.match(await page.textContent("#practice"), pattern);
    assert.doesNotMatch(await page.textContent("#practice"), /均匹配|deliverable":true/);
    await fits(page);
  }
  console.log("OK · saved and reselected 3 files, independently checked bytes, " + cases.length + " rejected sets");
  await valid();
  await page.click("#back");
  await cleared();
  await page.click("#enter");
  await page.click("#access");
  // Hold three successful reads until after a newer failed selection or a reset.
  await page.evaluate(() => {
    const read = File.prototype.arrayBuffer;
    window.resumeReads = [];
    File.prototype.arrayBuffer = async function() {
      const result = await read.call(this);
      if (window.resumeReads.length < 3) {
        await new Promise(resolve => window.resumeReads.push(resolve));
      }
      return result;
    };
  });
  for (const reset of [true, false]) {
    await page.setInputFiles("#files", original);
    await page.waitForFunction(() => window.resumeReads.length === 3);
    if (reset) await page.click("#reset");
    else {
      await page.setInputFiles("#files", [notes]);
      await settled();
    }
    await page.evaluate(() => window.resumeReads.splice(0).forEach(resolve => resolve()));
    await page.waitForTimeout(100);
    if (reset) await cleared();
    else assert.match(await page.textContent("#outcome"), /演练未通过/);
  }
  await page.evaluate(() => {
    File.prototype.arrayBuffer = async () => { throw new Error("fixture failure"); };
  });
  await page.setInputFiles("#files", original);
  await settled();
  assert.match(await page.textContent("#samples"), /无法读取/);
  assert.match(await page.textContent("#outcome"), /备用联系方式/);
  await page.click("#reset");
  await cleared();
  console.log("OK · cancel / reset / exit, late results discarded, read failure");
}

async function run() {
  const browser = await chromium.launch({
    executablePath:CHROME, headless:true, chromiumSandbox:true,
    args:["--mute-audio", "--disable-background-networking"]
  });
  try {
    const context = await browser.newContext({offline:true, serviceWorkers:"block", acceptDownloads:true});
    const page = await context.newPage();
    page.setDefaultTimeout(4000);
    const issues = [];
    const requests = [];
    page.on("console", m => issues.push(m.text().slice(0, 140)));
    page.on("pageerror", e => issues.push(e.message.slice(0, 140)));
    page.on("popup", p => { issues.push("popup"); p.close(); });
    context.on("request", request => requests.push(request.url()));
    await context.route("**/*", r => r.request().url() === url ? r.continue() : r.abort());
    await page.goto(url);
    await reader(page);
    await layouts(page);
    await drill(page);
    assert.equal(await page.locator("a, iframe, img, link, form, [src], [href]").count(), 0);
    assert.deepEqual(await context.storageState({indexedDB:true}), {cookies:[], origins:[]});
    assert.deepEqual(issues, []);
    assert.deepEqual(requests, [url]);
    console.log("OK · sandboxed offline Chromium " + browser.version() + ", one file request, no page errors");
    await context.close();
  } finally {
    await browser.close();
  }
}

run().catch(error => {console.error(error); process.exitCode = 1;});
