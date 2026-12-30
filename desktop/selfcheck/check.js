function renderPoint(sample) {
  const {start, expected, landed, peak, rms, at, wall, media, clock, match} = sample;
  const n = value => value.toFixed(3);
  const row = document.createElement("li");
  row.dataset.start = start;
  const label = document.createElement("b");
  const signal = document.createElement("span");
  const timing = document.createElement("span");
  label.textContent = start + " 秒 · " + (match ? "声音匹配" : rms <= 0.06 ? "信号过弱" : "声音不符") +
    "，" + (clock ? "时钟正常" : "时钟异常");
  signal.textContent = "目标 " + expected + " Hz，实测 " + n(peak) + " Hz，强度 RMS " + n(rms);
  timing.textContent = "落点 " + n(landed) + " 秒，取样 " + n(at) + " 秒。实际经过 " + n(wall) +
    " 秒，播放推进 " + n(media) + " 秒。";
  row.append(label, signal, timing);
  return row;
}

function explain(rows) {
  if (rows.some(row => !row.clock)) return "播放计时异常";
  if (rows.some(row => row.rms <= 0.06)) return "信号过弱";
  const missed = rows.filter(row => !row.match);
  if (!missed.length) return "三处都匹配";
  if (missed[0].start === 0) return "开头信号不符";
  return "第 " + missed.map(row => row.start / 60).join("、") + " 分钟错位";
}

function drawTrack(id, state, results) {
  const node = byId(id);
  const rows = results?.[id];
  const details = node.querySelector("details");
  details.open = false;
  details.hidden = !rows;
  node.querySelector("ol").replaceChildren(...(rows ? rows.map(renderPoint) : []));
  node.querySelector("strong").textContent = rows ? explain(rows) :
    ["cancelled", "error"].includes(state) ? "未完成" : "未检查";
  node.dataset.result = !rows ? "pending" :
    rows.every(row => row.clock && row.match) ? "match" : "miss";
}

function show(state, title, hint, results) {
  const running = state === "running";
  byId("check").dataset.state = state;
  byId("start").hidden = running;
  byId("cancel").hidden = !running;
  byId("about").disabled = running;
  byId("duration").textContent = running ? "请保持页面在前台" : "约 5–10 秒";
  byId("start").querySelector("span").textContent = state === "done" ? "重新检查" : "重试静音检查";
  byId("status").textContent = title;
  byId("advice").textContent = hint;
  byId("scope").hidden = running;
  byId("progress").hidden = !running;
  byId("progress").value = results ? 6 : 0;
  for (const id of formats) drawTrack(id, state, results);
  if (!document.hidden) byId(running ? "cancel" : "start").focus({preventScroll: true});
}

function report(results) {
  const all = formats.flatMap(id => results[id]);
  if (all.some(r => !r.clock || r.rms <= 0.06 || (!r.start && !r.match))) {
    show("done", "播放或信号异常", "本次无法可靠判断跳转位置。请关闭其他播放页面，保持本页在前台重试。", results);
  } else if (all.some(r => !r.match)) {
    show("done", "检测到跳转偏差",
      "进度条到了目标时间，声音却没对上。练习时可以从前一段开始顺听，或换个浏览器复查。", results);
  } else {
    show("done", "本次六个位置都匹配", "两份样本的声音和时钟都符合预期。开始练习前，请另行试听实际材料。", results);
  }
}

function progress(completed, id, start) {
  byId("progress").value = completed;
  byId("status").textContent = "正在检查 " + (completed + 1) + " / 6";
  byId("advice").textContent = id.toUpperCase() + " · " + (start ? "跳到第 " + start / 60 + " 分钟" : "从开头播放");
  if (id === "cbr") byId("vbr").querySelector("strong").textContent = "已取样";
  byId(id).querySelector("strong").textContent = "检查中";
}

function failure(code) {
  if (code === unsupported) {
    show("unsupported", "无法检测", "当前浏览器无法确认静音输出或完成必要校验。请用支持静音输出的桌面版 Chromium 浏览器重试。");
  } else if (code === "cancelled" || code === "hidden") {
    show("cancelled", code === "hidden" ? "页面离开前台，检查已停止" : "已取消检查",
      "本次没有完整结果。保持页面在前台，即可重新检查。");
  } else {
    const hint = {
      sample: "样本校验失败。请用完整的原始离线文件重试。",
      silent: "未读到有效声音信号。请换个支持静音输出的浏览器重试。",
      timeout: "等待超时。请保持页面在前台，稍后重试。"
    }[code];
    show("error", "无法检测", hint || "播放中断或读取失败。请重新打开文件，或换个浏览器重试。");
  }
}

function init() {
  let current;
  let reader;
  function cancel(code) {
    if (!current) return;
    const old = current;
    current = null;
    old.dispose(code);
    failure(code);
  }

  async function start(event) {
    if (!event.isTrusted || current || !byId("library").hidden) return;
    try { preflight(); } catch { return failure(unsupported); }
    const session = current = new Probe();
    show("running", "正在准备静音检查", "核对静音输出和本页的两份合成样本。");
    try {
      const results = await session.run(progress);
      if (session !== current) return;
      session.dispose("complete");
      report(results);
    } catch (error) {
      if (session === current) failure(error.message);
    } finally {
      session.dispose("ended");
      if (session === current) current = null;
    }
  }

  byId("start").onclick = start;
  byId("cancel").onclick = () => cancel("cancelled");
  byId("about").onclick = () => {
    if (current) return;
    reader ??= createReader();
    reader();
  };
  document.addEventListener("keydown", e => {
    if (current && !e.isComposing && e.key === "Escape") cancel("cancelled");
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) cancel("hidden");
  });
  document.addEventListener("freeze", () => cancel("hidden"));
  window.addEventListener("pagehide", () => cancel("hidden"));
  for (const type of ["drop", "dragover"]) window.addEventListener(type, e => e.preventDefault());
  byId("guard").hidden = true;
  byId("check").hidden = false;
}

if (location.protocol === "file:" && window.top === window) init();
