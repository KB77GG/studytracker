if (location.protocol === "file:" && window.top === window) {
  const byId = id => document.getElementById(id);
  const {rows, mit, blockers} = JSON.parse(byId("data").textContent);
  const list = byId("results");
  const query = byId("query");
  const dialog = document.querySelector("dialog");
  const clearDrill = setupDrill(byId);

  for (const {id, gap} of blockers) {
    const item = document.createElement("li");
    const identifier = document.createElement("code");
    item.textContent = gap;
    identifier.textContent = id;
    item.append(identifier);
    byId("limits").append(item);
  }

  function openText(title, origin, content) {
    byId("title").textContent = title;
    byId("origin").textContent = origin;
    byId("text").textContent = content;
    dialog.showModal();
    byId("text").scrollTop = 0;
  }

  byId("mit").onclick = () => openText("Electron 45.8.2 · MIT", "LICENSE", mit);
  byId("close").onclick = () => dialog.close();
  dialog.onclose = () => {
    // A queued close event can follow a new showModal() on this same reader.
    if (!dialog.open) byId("text").textContent = "";
  };

  // One tab stop for the directory. Keep each occurrence, including repeated names.
  let active;
  function select(node) {
    if (active) active.tabIndex = -1;
    active = node;
    if (node) node.tabIndex = 0;
  }

  const items = rows.map(row => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    const number = document.createElement("span");
    number.textContent = "#" + row.no;
    button.append(number, row.title);
    button.tabIndex = -1;
    button.onfocus = () => select(button);
    button.onclick = () => openText("#" + row.no + "　" + row.title,
      "LICENSES.chromium.html", row.text);
    li.append(button);
    return {li, button, row};
  });

  let visible = [];
  function filter() {
    const term = query.value.trim().normalize("NFKC").toLowerCase();
    const range = term.match(/^(?:(.+?)\s+#|#?)(\d+)(?:\s*[-–—至]\s*#?(\d+))?$/);
    const name = range ? (range[1] || "").trim() : term;
    const first = range ? Number(range[2]) : 1;
    const last = range ? Number(range[3] || range[2]) : rows.length;
    visible = items.filter(({row}) => row.no >= first && row.no <= last &&
      row.title.normalize("NFKC").toLowerCase().includes(name));
    select(visible[0]?.button);
    list.replaceChildren(...visible.map(item => item.li));
    list.scrollTop = 0;
    list.hidden = visible.length === 0;
    byId("empty").hidden = !list.hidden;
    byId("count").textContent = visible.length + " / " + rows.length + " 项";
  }

  function search(text) {
    query.value = text;
    filter();
    query.focus();
  }

  query.oninput = filter;
  query.onkeydown = e => {
    if (e.isComposing || !active) return;
    if (e.key === "ArrowDown" || e.key === "Enter") {
      e.preventDefault();
      active.focus();
      if (e.key === "Enter") active.click();
    }
  };
  list.onkeydown = e => {
    const last = visible.length - 1;
    const i = visible.findIndex(item => item.button === active);
    const next = {ArrowUp: i - 1, ArrowDown: i + 1, Home: 0, End: last}[e.key];
    if (typeof next !== "number") return;
    e.preventDefault();
    if (next < 0) query.focus();
    else visible[Math.min(last, next)].button.focus();
  };
  byId("clear").onclick = () => search("");
  byId("ff").onclick = () => search("#108");
  byId("sym").onclick = () => search("398–409");

  function panel(access) {
    if (!access) clearDrill();
    byId("sources").hidden = !access;
    byId("notices").hidden = access;
    byId("read").setAttribute("aria-pressed", String(!access));
    byId("access").setAttribute("aria-pressed", String(access));
    byId(access ? "access" : "read").focus({preventScroll: true});
    window.scrollTo(0, 0);
  }

  function exit() {
    if (dialog.open) dialog.close();
    query.value = "";
    filter();
    clearDrill();
    document.querySelectorAll("details").forEach(node => { node.open = false; });
    byId("library").hidden = true;
    byId("about").hidden = false;
    byId("enter").focus({preventScroll: true});
    window.scrollTo(0, 0);
  }

  byId("enter").onclick = () => {
    byId("about").hidden = true;
    byId("library").hidden = false;
    panel(false);
  };
  byId("back").onclick = exit;
  byId("read").onclick = () => panel(false);
  byId("access").onclick = byId("to-access").onclick = () => panel(true);
  window.addEventListener("keydown", e => {
    if (e.key !== "Escape" || e.isComposing || dialog.open || byId("library").hidden) return;
    if (e.target === query && query.value) search("");
    else if (!byId("sources").hidden) panel(false);
    else exit();
  });
  for (const type of ["drop", "dragover"]) window.addEventListener(type, e => e.preventDefault());
  window.addEventListener("pagehide", exit);
  filter();
  byId("guard").hidden = true;
  byId("about").hidden = false;
}
