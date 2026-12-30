// Keep the original order and duplicate titles. Search only the normalized reading index.
function createReader() {
  const {mit, rows} = JSON.parse(byId("data").textContent);
  const dialog = byId("reader");
  const text = byId("text");
  const search = byId("search");
  const list = byId("list");
  const license = byId("mit");
  const normalize = s => s.normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();

  function read(title, content) {
    byId("title").textContent = title;
    text.textContent = content;
    dialog.showModal();
    text.scrollTop = 0;
  }
  license.onclick = () => read(license.textContent, mit);
  byId("close").onclick = () => dialog.close();
  dialog.onclose = () => {
    if (!dialog.open) text.textContent = "";
  };

  let active;
  let visible;
  function select(button) {
    if (active) active.tabIndex = -1;
    if (button) button.tabIndex = 0;
    active = button;
  }

  const mitIndex = normalize(license.textContent + " " + mit);
  const entries = rows.map(({no, title, text}) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    const code = document.createElement("span");
    code.textContent = "#" + no;
    button.append(code, title);
    button.dataset.no = no;
    button.tabIndex = -1;
    button.onfocus = () => select(button);
    button.onclick = () => read("#" + no + "　" + title, text);
    li.append(button);
    return {no, li, button, name: normalize(title), body: normalize(text)};
  });

  function filter() {
    const term = normalize(search.value);
    const range = term.match(/^(?:(.+?)\s+#|#?)(\d+)(?:\s*[-–—至]\s*#?(\d+))?$/);
    const word = range ? (range[1] || "").trim() : term;
    const first = range ? Number(range[2]) : 1;
    const last = range ? Number(range[3] || range[2]) : rows.length;
    visible = entries.filter(item => item.no >= first && item.no <= last &&
      (item.name.includes(word) || item.body.includes(word)));
    license.hidden = Boolean(range) || !mitIndex.includes(word);
    const best = visible.find(item => item.name.includes(word)) || visible[0];
    select(best?.button);
    list.replaceChildren(...visible.map(item => item.li));
    list.scrollTop = 0;
    list.hidden = !visible.length;
    byId("empty").hidden = !!visible.length || !license.hidden;
    byId("count").textContent = "第三方声明　" + visible.length + " / " + rows.length + " 条";
  }

  function clear() {
    search.value = "";
    filter();
    search.focus();
  }
  byId("clear").onclick = clear;
  search.oninput = filter;
  search.onkeydown = e => {
    if (e.isComposing || !["Enter", "ArrowDown"].includes(e.key)) return;
    const first = !license.hidden && (!active || normalize(license.textContent).includes(normalize(search.value)))
      ? license : active;
    if (!first) return;
    e.preventDefault();
    first.focus();
    if (e.key === "Enter") first.click();
  };
  license.onkeydown = e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      (e.key === "ArrowDown" && active ? active : search).focus();
    }
  };
  list.onkeydown = e => {
    const i = visible.findIndex(item => item.button === active);
    const last = visible.length - 1;
    const next = {ArrowUp: i - 1, ArrowDown: i + 1, Home: 0, End: last}[e.key];
    if (typeof next !== "number") return;
    e.preventDefault();
    if (next < 0) (license.hidden ? search : license).focus();
    else visible[Math.min(last, next)].button.focus();
  };

  function exit() {
    if (dialog.open) dialog.close();
    search.value = "";
    byId("library").hidden = true;
    byId("check").hidden = false;
    byId("about").focus();
  }
  byId("back").onclick = exit;
  document.addEventListener("keydown", e => {
    if (byId("library").hidden || dialog.open || e.isComposing || e.key !== "Escape") return;
    e.preventDefault();
    if (e.target === search && search.value) clear();
    else exit();
  });
  window.addEventListener("pagehide", () => {
    if (!byId("library").hidden) exit();
  });
  return () => {
    byId("check").hidden = true;
    byId("library").hidden = false;
    filter();
    byId("back").focus({preventScroll: true});
    window.scrollTo(0, 0);
  };
}
