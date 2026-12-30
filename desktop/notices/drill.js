"use strict";

// Synthetic fixtures only. Never accept pins, roles or filenames from a selected file.
function setupDrill(byId) {
  const fixtures = [
    ["demo-list.txt", "目录样例 / demo-list.txt, demo-notes.txt, demo-guide.txt",
      138, "af6925f4012b9aae03791338a138be22e2edecfe54d1bd9b96cf5e6c2ca9116d"],
    ["demo-notes.txt", "变更样例 / 将虚构书名《月升》改为《晚星》。",
      142, "aab4061c463d00b4a506031bbbc294bc392264ca03d79156a547fad8ddc98ebf"],
    ["demo-guide.txt", "说明样例 / 核对三张纸签，读完后收回书架。",
      139, "4f7d6193867ecd6f74d0414ba653eeecb661f6c1d027a4f99d84cab5d49b55fd"]
  ];
  const header = ["SAGE-PATH-DEMO-ONLY", "version=SIM-A", "build=TRY-07", "arch=PAPER"];
  const keys = ["演练标识", "版本", "构建号", "架构", "文件名标识"];
  const input = byId("files");
  const report = byId("outcome");
  let revision = 0;

  function append(parent, tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }

  function download(name, line) {
    clear();
    const body = [...header, "file=" + name, line, ""].join("\n");
    const url = URL.createObjectURL(new Blob([body], {type: "text/plain;charset=utf-8"}));
    const link = document.createElement("a");
    link.download = name;
    link.href = url;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const slots = fixtures.map(([name, content, size, hash]) => {
    const li = append(byId("samples"), "li", "");
    const details = append(li, "details", "");
    append(details, "summary", name);
    append(details, "small", "内置对照 · " + size + " 字节 · SHA-256");
    append(details, "code", hash);
    const measured = append(details, "code", "");
    const button = append(li, "button", "保存文本");
    button.setAttribute("aria-label", "保存文本 " + name);
    button.addEventListener("click", () => download(name, content));
    const note = append(li, "span", "");
    return {name, size, hash, note, measured, details};
  });

  function clear(message = "待选择文件。展开文件名可查看固定字节数和 SHA-256。") {
    revision++;
    input.value = "";
    report.className = "";
    report.textContent = message;
    for (const slot of slots) {
      slot.note.textContent = "待核验";
      slot.note.className = "";
      slot.measured.textContent = "";
      slot.details.open = false;
    }
  }

  async function verify(slot, files) {
    const matches = files.filter(f => f.name === slot.name);
    if (!matches.length) return {error: "缺件 · 请补选此文件"};
    if (matches.length !== 1) return {error: "文件重复 · 请只选一份"};
    const [file] = matches;
    if (file.size > 256) return {error: "文件过长 · 超过 256 字节，未读取"};
    try {
      const bytes = await file.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const sha = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
      const measured = "实测 " + bytes.byteLength + " 字节 · SHA-256 " + sha;
      const lines = new TextDecoder().decode(bytes).split("\n");
      const expected = [...header, "file=" + slot.name];
      const mismatch = expected.findIndex((value, index) => lines[index] !== value);
      const errors = [];
      if (mismatch >= 0) errors.push(keys[mismatch] + "不符");
      if (file.size !== slot.size || bytes.byteLength !== slot.size) errors.push("长度不符");
      if (sha !== slot.hash) errors.push("SHA-256 不符");
      return {measured, error: errors.join(" · ")};
    } catch {
      return {error: "无法读取或核验 · 请用支持本地 SHA-256 的浏览器重试"};
    }
  }

  function reject(reason) {
    report.className = "warning";
    report.textContent = "演练未通过。" + reason +
      "请按上方提示，在空文件夹重新保存并只选这三份原件。不能替换清单或混入正式材料。备用联系方式尚未设置。";
  }

  async function check() {
    const selected = input.files;
    if (!selected.length) return clear();
    if (selected.length > 12) {
      clear();
      return reject("文件过多，全部未读取。");
    }
    const files = Array.from(selected);
    clear("正在核对本次选择…");
    const current = revision;
    const extras = [];
    files.forEach((file, i) => {
      if (!slots.some(s => s.name === file.name)) extras.push(i + 1);
    });
    const results = await Promise.all(slots.map(s => verify(s, files)));
    if (current !== revision) return;
    results.forEach(({measured, error}, i) => {
      const slot = slots[i];
      slot.measured.textContent = measured || "";
      slot.note.textContent = error || "已匹配 · 版本、构建、架构及文件名一致 · " + slot.size + " 字节 · SHA-256 一致";
      if (error) slot.note.className = "warning";
    });
    if (extras.length) return reject("多件或文件名不符，第 " + extras.join("、") + " 件未读取。");
    if (results.some(r => r.error)) return reject("");
    report.className = "matched";
    report.textContent = "3 件合成文本均匹配。仅完成模拟取件，正式资料仍未提供，12 项限制不变，不得分发。";
  }

  input.addEventListener("change", check);
  input.addEventListener("click", () => clear("等待选择文件…"));
  input.addEventListener("cancel", () => clear("已取消选择，未保留结果。"));
  byId("choose").addEventListener("click", () => input.click());
  byId("reset").addEventListener("click", () => { clear(); byId("choose").focus(); });
  clear();
  return clear;
}
