(function practiceShellModule(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.PracticeShell = api;
}(typeof globalThis !== "undefined" ? globalThis : this, function buildPracticeShell() {
  "use strict";

  const CONTEXT_KEY = "practice:return-context:v2";
  const LIST_STATE_PREFIX = "practice:list-state:v2:";
  const HUB_CONTEXT_PREFIX = "practice:hub-context:v2:";
  const LEGACY_CONTEXT_KEY = "practice:return-context:v1";
  const NAVIGATION_PARAMS = ["practice_return", "practice_exit", "practice_source", "practice_identity"];
  const LIMIT = 15000; // for one save. The server itself waits for a busy database, but not as long.
  const PRACTICE_PAGE_PATH = /^(?:\/practices?(?:\/|$)|\/listening(?:\/|$)|\/reading(?:\/|$)|\/exam(?:\/|$)|\/writing(?:\/|$)|\/tasks\/question-types(?:\/|$))/;

  function safeStorage(storage, method, key, value) {
    try {
      if (method === "get") return storage.getItem(key);
      if (method === "remove") storage.removeItem(key);
      else storage.setItem(key, value);
    } catch (_error) {
      return method === "get" ? null : false;
    }
    return method === "get" ? null : true;
  }

  function readJson(storage, key, fallback = null) {
    const raw = safeStorage(storage, "get", key);
    if (!raw) return fallback;
    try {
      return JSON.parse(raw);
    } catch (_error) {
      return fallback;
    }
  }

  function writeJson(storage, key, value) {
    return safeStorage(storage, "set", key, JSON.stringify(value));
  }

  function currentUrl(win) {
    const location = win.location || {};
    const path = `${location.pathname || "/"}${location.search || ""}${location.hash || ""}`;
    return new URL(location.href || path, location.origin || "http://localhost");
  }

  function safeLocalUrl(value, origin, fallback = "") {
    if (!value) return fallback;
    try {
      const url = new URL(String(value), origin);
      if (url.origin !== origin || url.username || url.password || url.pathname.startsWith("//") || url.pathname.includes("\\")) return fallback;
      return url.pathname + url.search + url.hash;
    } catch (_error) {
      return fallback;
    }
  }

  function cleanNavigationUrl(value, origin) {
    const url = new URL(value || "/", origin);
    NAVIGATION_PARAMS.forEach((key) => url.searchParams.delete(key));
    return url;
  }

  function cleanLocalPath(value, origin, fallback = "") {
    const safe = safeLocalUrl(value, origin, fallback);
    if (!safe) return fallback;
    const url = cleanNavigationUrl(safe, origin);
    return url.pathname + url.search + url.hash;
  }

  function sourceModeForPath(pathname) {
    if (/^\/student\/today(?:\/|$)/.test(pathname)) return "student_today";
    if (/^\/tasks\/question-types(?:\/|$)/.test(pathname)) return "question_type_teacher";
    if (/^\/tasks(?:\/|$)/.test(pathname)) return "staff_tasks";
    if (/^\/practice\/question-types(?:\/|$)/.test(pathname)) return "question_type_catalog";
    if (/^\/practice\/sprint\/(?:listening|reading)(?:\/|$)/.test(pathname)) return "exam_sprint";
    if (/^\/practice\/mock-exams(?:\/|$)/.test(pathname)) return "mock_exam_review";
    if (/^\/exam\/[^/]+\/session\/[^/]+\/review(?:\/|$)/.test(pathname)) return "mock_exam_review";
    if (/^\/exam\/.+\/session\//.test(pathname)) return "mock_exam_process";
    if (pathname === "/practice") return "practice_library";
    if (/^\/listening\/tests/.test(pathname)) return "listening_tests";
    if (/^\/reading\/tests/.test(pathname)) return "reading_tests";
    if (/^\/listening\/jijing/.test(pathname)) return "listening_jijing";
    if (/^\/reading\/jijing/.test(pathname)) return "reading_jijing";
    if (/^\/writing(?:\/|$)/.test(pathname)) return "writing_library";
    if (/^\/(?:practices|listening)$/.test(pathname)) return "intensive_library";
    return PRACTICE_PAGE_PATH.test(pathname) ? "practice_library" : "external";
  }

  function returnLabel(mode) {
    const labels = {
      student_today: "返回今日计划",
      staff_tasks: "返回任务中心",
      question_type_teacher: "返回任务中心",
      question_type_catalog: "返回题型专项",
      exam_sprint: "返回考前冲刺",
      mock_exam_process: "返回模考流程",
      mock_exam_review: "返回模考复盘",
      mock_exam_result: "返回成绩",
      task_detail: "返回任务详情",
      practice_library: "返回练习中心",
      listening_tests: "返回剑雅听力",
      reading_tests: "返回剑雅阅读",
      listening_jijing: "返回听力机经",
      reading_jijing: "返回阅读机经",
      writing_library: "返回写作题库",
      intensive_library: "返回精听列表"
    };
    return labels[mode] || "返回练习中心";
  }

  function exitLabel(identityMode, exitPath, exitMode, fallbackLabel) {
    if (exitMode !== "external") return returnLabel(exitMode);
    if (identityMode === "classroom" && ["/login", "/logout"].includes(exitPath)) return "退出课堂刷题";
    if (identityMode === "staff" && exitPath === "/") return "返回工作台";
    if ((identityMode === "guest" || identityMode === "verified_student") && exitPath === "/login") return "退出刷题";
    return fallbackLabel || "退出刷题";
  }

  function mergedOptions(win, options = {}) {
    const defaults = win.PRACTICE_NAVIGATION_DEFAULTS || {};
    return {
      identityMode: options.identityMode || defaults.identityMode || defaults.identity_mode || "guest",
      moduleRootUrl: options.moduleRootUrl || defaults.moduleRootUrl || defaults.module_root_url || "/practice",
      moduleExitUrl: options.moduleExitUrl || defaults.moduleExitUrl || defaults.module_exit_url || "/login",
      moduleExitLabel: options.moduleExitLabel || defaults.moduleExitLabel || defaults.module_exit_label || "退出刷题",
      ...options
    };
  }

  function isPracticeModulePath(pathname) {
    return PRACTICE_PAGE_PATH.test(pathname);
  }

  function collectFilters(doc) {
    const rows = {};
    doc.querySelectorAll("[data-practice-filter], input[type=search], select[data-filter]").forEach((control) => {
      const key = control.dataset.practiceFilter || control.name || control.id;
      if (key) rows[key] = control.value;
    });
    rows.__openTests = Array.from(doc.querySelectorAll("details[data-test-id][open]"))
      .map((details) => details.dataset.testId)
      .filter(Boolean);
    return rows;
  }

  function restoreFilters(doc, filters = {}) {
    doc.querySelectorAll("[data-practice-filter], input[type=search], select[data-filter]").forEach((control) => {
      const key = control.dataset.practiceFilter || control.name || control.id;
      if (key && Object.prototype.hasOwnProperty.call(filters, key)) control.value = filters[key];
    });
    const openTests = new Set(Array.isArray(filters.__openTests) ? filters.__openTests.map(String) : []);
    doc.querySelectorAll("details[data-test-id]").forEach((details) => {
      details.open = openTests.has(String(details.dataset.testId));
    });
  }

  function contextParts(value, origin, fallback = "/practice") {
    const safe = cleanLocalPath(value, origin, fallback);
    const url = new URL(safe, origin);
    return { path: url.pathname, search: url.search, hash: url.hash };
  }

  function sameStudent(win, context) {
    return !win.PracticeAccount || (context?.studentId || "") === win.PracticeAccount.owner;
  }

  function storedContext(win) {
    const context = readJson(win.sessionStorage, CONTEXT_KEY, null)
      || readJson(win.sessionStorage, LEGACY_CONTEXT_KEY, null);
    return sameStudent(win, context) ? context : null;
  }

  function captureListState(win, options = {}) {
    const doc = win.document;
    const settings = mergedOptions(win, options);
    const origin = win.location.origin;
    const browserUrl = currentUrl(win);
    const current = cleanNavigationUrl(browserUrl, origin);
    const currentPath = current.pathname + current.search + current.hash;
    const targetPath = cleanLocalPath(options.targetPath || "", origin, "");
    const previous = storedContext(win);
    const previousTargetsCurrent = Boolean(
      previous
      && cleanLocalPath(previous.targetPath || "", origin, "") === currentPath
    );
    const previousSourceIsCurrent = Boolean(
      previous
      && cleanLocalPath(
        `${previous.sourcePath || ""}${previous.sourceSearchParams || ""}${previous.sourceHash || ""}`,
        origin,
        ""
      ) === currentPath
    );

    const explicitExit = safeLocalUrl(browserUrl.searchParams.get("practice_exit"), origin, "");
    let moduleExit = contextParts(explicitExit || settings.moduleExitUrl, origin, "/login");
    let moduleExitLabel = exitLabel(settings.identityMode, moduleExit.path, sourceModeForPath(moduleExit.path), settings.moduleExitLabel);
    if (!isPracticeModulePath(current.pathname) && targetPath && isPracticeModulePath(new URL(targetPath, origin).pathname)) {
      moduleExit = { path: current.pathname, search: current.search, hash: current.hash };
      moduleExitLabel = returnLabel(sourceModeForPath(current.pathname));
    } else if ((previousTargetsCurrent || previousSourceIsCurrent) && previous.moduleExitPath) {
      moduleExit = {
        path: previous.moduleExitPath,
        search: previous.moduleExitSearchParams || "",
        hash: previous.moduleExitHash || ""
      };
      moduleExitLabel = previous.moduleExitLabel || moduleExitLabel;
    }

    const context = {
      version: 2,
      sourcePath: current.pathname,
      sourceSearchParams: current.search,
      sourceHash: current.hash,
      studentId: options.studentId || win.PracticeAccount?.owner || "",
      identityMode: settings.identityMode,
      activeTab: options.activeTab || decodeURIComponent(current.hash.replace(/^#/, "")),
      filters: options.filters || collectFilters(doc),
      page: Number(options.page || doc.documentElement.dataset.page || 1),
      scrollPosition: Math.max(0, Math.round(win.scrollY || 0)),
      sourceMode: options.sourceMode || sourceModeForPath(current.pathname),
      targetPath,
      moduleExitPath: moduleExit.path,
      moduleExitSearchParams: moduleExit.search,
      moduleExitHash: moduleExit.hash,
      moduleExitLabel,
      returning: false,
      capturedAt: Date.now()
    };
    writeJson(win.sessionStorage, CONTEXT_KEY, context);
    writeJson(win.sessionStorage, LIST_STATE_PREFIX + current.pathname + current.search, context);
    return context;
  }

  function linkTarget(link, win) {
    try {
      return new URL(link.href || link.dataset.href, currentUrl(win));
    } catch (_error) {
      return null;
    }
  }

  function isPracticeEntry(link, win) {
    if (!link || link.hasAttribute("download")) return false;
    // Return/exit/home links already have a destination; capturing them as a new
    // entry would replace the parent with the page we are leaving.
    if (["practiceModuleBack", "practiceModuleExit", "practiceBack", "practiceHome"]
      .some((key) => link.dataset[key] !== undefined)) return false;
    const url = linkTarget(link, win);
    if (!url || url.origin !== win.location.origin) return false;
    const current = cleanNavigationUrl(currentUrl(win), win.location.origin);
    const target = cleanNavigationUrl(url, win.location.origin);
    if (target.pathname === current.pathname && target.search === current.search) return false;
    if (link.dataset.practiceNav !== undefined && target.pathname === "/practice") return false;
    return link.dataset.practiceEntry !== undefined || isPracticeModulePath(url.pathname);
  }

  function contextUrl(context, origin) {
    const fallbackHash = context.activeTab ? `#${encodeURIComponent(context.activeTab)}` : "";
    const path = `${context.sourcePath || "/practice"}${context.sourceSearchParams || ""}${context.sourceHash || fallbackHash}`;
    return cleanLocalPath(path, origin, "/practice");
  }

  function moduleExitUrl(context, origin) {
    const path = `${context.moduleExitPath || "/login"}${context.moduleExitSearchParams || ""}${context.moduleExitHash || ""}`;
    return cleanLocalPath(path, origin, "/login");
  }

  function decorateTarget(target, context, win) {
    if (!target || target.origin !== win.location.origin) return target;
    NAVIGATION_PARAMS.forEach((key) => target.searchParams.delete(key));
    target.searchParams.set("practice_return", contextUrl(context, win.location.origin));
    target.searchParams.set("practice_exit", moduleExitUrl(context, win.location.origin));
    target.searchParams.set("practice_source", context.sourceMode || "practice_library");
    target.searchParams.set("practice_identity", context.identityMode || "guest");
    return target;
  }

  function installListContext(options = {}, win = window) {
    if (win.__practiceListContextInstalled) return;
    win.__practiceListContextInstalled = true;
    const settings = mergedOptions(win, options);
    const current = cleanNavigationUrl(currentUrl(win), win.location.origin);
    const restoreKey = LIST_STATE_PREFIX + current.pathname + current.search;
    const saved = readJson(win.sessionStorage, restoreKey, null);
    if (saved && saved.returning && sameStudent(win, saved)) {
      if (saved.activeTab && !win.location.hash) win.history.replaceState(win.history.state, "", `#${encodeURIComponent(saved.activeTab)}`);
      restoreFilters(win.document, saved.filters);
      win.requestAnimationFrame(() => win.requestAnimationFrame(() => {
        restoreFilters(win.document, saved.filters);
        win.scrollTo(0, Number(saved.scrollPosition || 0));
      }));
      saved.returning = false;
      writeJson(win.sessionStorage, restoreKey, saved);
      writeJson(win.sessionStorage, CONTEXT_KEY, saved);
    }

    win.document.addEventListener("click", (event) => {
      const link = event.target.closest("a[href], [data-href]");
      if (!isPracticeEntry(link, win) || event.defaultPrevented) return;
      const target = linkTarget(link, win);
      const cleanTarget = target ? cleanNavigationUrl(target, win.location.origin) : null;
      const currentSettings = mergedOptions(win, options);
      const context = captureListState(win, {
        ...currentSettings,
        activeTab: currentSettings.activeTab || decodeURIComponent(win.location.hash.replace(/^#/, "")),
        targetPath: cleanTarget ? cleanTarget.pathname + cleanTarget.search + cleanTarget.hash : ""
      });
      if (target && target.origin === win.location.origin) {
        const decorated = decorateTarget(target, context, win);
        if (link.href !== undefined) link.href = decorated.href;
        else link.dataset.href = decorated.href;
      }
    }, true);

    const hasPracticeEntries = Array.from(win.document.querySelectorAll("a[href], [data-href]"))
      .some((entry) => isPracticeEntry(entry, win));
    if (hasPracticeEntries) {
      let scrollTimer = 0;
      win.addEventListener("scroll", () => {
        win.clearTimeout(scrollTimer);
        scrollTimer = win.setTimeout(() => captureListState(win, mergedOptions(win, options)), 120);
      }, { passive: true });
    }
  }

  function samePracticeFlow(targetPath, currentPath) {
    const patterns = [
      /^(\/practice\/question-types\/task\/\d+)/,
      /^(\/exam\/\d+\/session\/[^/]+)/,
      /^(\/listening\/test\/[^/?#]+)/,
      /^(\/reading\/test\/[^/?#]+)/
    ];
    return patterns.some((pattern) => {
      const target = String(targetPath || "").match(pattern);
      const current = String(currentPath || "").match(pattern);
      return target && current && target[1] === current[1];
    });
  }

  function resolveContext(win, fallbackUrl, fallbackMode, options = {}) {
    // A task detail is a mini-program screen, not a destination on this website.
    // Explicit and captured source contexts below still take precedence.
    const miniProgram = win.__wxjs_environment === "miniprogram"
      || /\bminiProgram\b/i.test(win.navigator?.userAgent || "");
    if (fallbackMode === "task_detail" && !miniProgram) {
      fallbackUrl = "/practice#practiceAssignedTasks";
      fallbackMode = "practice_library";
    }
    const settings = mergedOptions(win, options);
    const origin = win.location.origin;
    const browserUrl = currentUrl(win);
    const current = cleanNavigationUrl(browserUrl, origin);
    const currentPath = current.pathname + current.search + current.hash;
    const explicitReturn = safeLocalUrl(browserUrl.searchParams.get("practice_return"), origin, "");
    const explicitExit = safeLocalUrl(browserUrl.searchParams.get("practice_exit"), origin, "");
    const explicitSource = explicitReturn ? cleanNavigationUrl(explicitReturn, origin) : null;
    if (explicitSource && (explicitSource.pathname !== current.pathname || explicitSource.search !== current.search)) {
      const source = contextParts(explicitReturn, origin, fallbackUrl || settings.moduleRootUrl);
      const exit = contextParts(explicitExit || settings.moduleExitUrl, origin, settings.moduleExitUrl);
      const exitMode = sourceModeForPath(exit.path);
      const identityMode = browserUrl.searchParams.get("practice_identity") || settings.identityMode;
      return {
        version: 2,
        sourcePath: source.path,
        sourceSearchParams: source.search,
        sourceHash: source.hash,
        sourceMode: browserUrl.searchParams.get("practice_source") || fallbackMode || sourceModeForPath(source.path),
        studentId: win.PracticeAccount?.owner || "",
        identityMode,
        activeTab: source.hash.replace(/^#/, ""),
        filters: {},
        page: 1,
        scrollPosition: 0,
        targetPath: currentPath,
        moduleExitPath: exit.path,
        moduleExitSearchParams: exit.search,
        moduleExitHash: exit.hash,
        moduleExitLabel: exitLabel(identityMode, exit.path, exitMode, settings.moduleExitLabel),
        returning: false,
        capturedAt: Date.now()
      };
    }

    const stored = storedContext(win);
    const storedTarget = stored ? cleanLocalPath(stored.targetPath || "", origin, "") : "";
    const storedSource = stored ? cleanLocalPath(contextUrl(stored, origin), origin, "") : "";
    const isFresh = stored && (Date.now() - Number(stored.capturedAt || 0)) < 4 * 60 * 60 * 1000;
    if (isFresh && storedSource !== currentPath && (!storedTarget || storedTarget === currentPath || samePracticeFlow(storedTarget, currentPath))) return stored;

    const fallback = contextParts(fallbackUrl || settings.moduleRootUrl, origin, settings.moduleRootUrl);
    const exit = contextParts(settings.moduleExitUrl, origin, "/login");
    return {
      version: 2,
      sourcePath: fallback.path,
      sourceSearchParams: fallback.search,
      sourceHash: fallback.hash,
      studentId: win.PracticeAccount?.owner || "",
      identityMode: settings.identityMode,
      activeTab: fallback.hash.replace(/^#/, ""),
      filters: {},
      page: 1,
      scrollPosition: 0,
      sourceMode: fallbackMode || sourceModeForPath(fallback.path),
      targetPath: currentPath,
      moduleExitPath: exit.path,
      moduleExitSearchParams: exit.search,
      moduleExitHash: exit.hash,
      moduleExitLabel: settings.moduleExitLabel,
      returning: false,
      capturedAt: Date.now()
    };
  }

  function assign(win, target) {
    if (typeof win.location.assign === "function") win.location.assign(target);
    else win.location.href = target;
  }

  function navigate(targetUrl, options = {}, win = window) {
    const settings = mergedOptions(win, options);
    const target = new URL(targetUrl, currentUrl(win));
    const cleanTarget = cleanNavigationUrl(target, win.location.origin);
    const context = captureListState(win, {
      ...settings,
      targetPath: cleanTarget.pathname + cleanTarget.search + cleanTarget.hash
    });
    assign(win, decorateTarget(target, context, win).href);
    return context;
  }

  function installHub(options = {}, win = window) {
    const marker = win.document.querySelector("[data-practice-hub]");
    if (!marker || win.__practiceHubInstalled) return null;
    win.__practiceHubInstalled = true;
    const settings = mergedOptions(win, options);
    const isRoot = marker.dataset.practiceHub === "root" || win.location.pathname === new URL(settings.moduleRootUrl, win.location.origin).pathname;
    const origin = win.location.origin;
    const current = cleanNavigationUrl(currentUrl(win), origin);
    const currentPath = current.pathname + current.search + current.hash;
    const cacheKey = HUB_CONTEXT_PREFIX + current.pathname + current.search;
    const savedParent = readJson(win.sessionStorage, cacheKey, null);
    const previous = storedContext(win);
    const returningToCurrent = previous && cleanLocalPath(contextUrl(previous, origin), origin) === currentPath;
    let context = resolveContext(win, settings.moduleRootUrl, undefined, settings);
    // Details return to a clean catalog URL. Keep that catalog's own parent
    // separately from the details' list-state record, so a second Back still
    // reaches (for example) the reading sprint rather than losing a level.
    if (!currentUrl(win).searchParams.has("practice_return") && returningToCurrent
      && savedParent && sameStudent(win, savedParent) && Date.now() - Number(savedParent.capturedAt || 0) < 4 * 60 * 60 * 1000
      && cleanLocalPath(contextUrl(savedParent, origin), origin) !== currentPath) {
      context = savedParent;
    }
    function parentChainCycles(parent) {
      const visited = new Set([cacheKey]);
      let cursor = parent;
      // Catalogs are few, but do not trust old browser storage to be acyclic.
      for (let depth = 0; cursor && depth < 32; depth += 1) {
        const source = cleanNavigationUrl(contextUrl(cursor, origin), origin);
        const key = HUB_CONTEXT_PREFIX + source.pathname + source.search;
        if (visited.has(key)) return true;
        visited.add(key);
        cursor = readJson(win.sessionStorage, key, null);
        if (cursor && Date.now() - Number(cursor.capturedAt || 0) >= 4 * 60 * 60 * 1000) return false;
      }
      return Boolean(cursor);
    }

    if (!isRoot && parentChainCycles(context)) {
      // Revisiting a catalog through the main tabs closes that navigation loop.
      // Keep its original parent instead of overwriting A -> root with A -> B -> A.
      if (savedParent && Date.now() - Number(savedParent.capturedAt || 0) < 4 * 60 * 60 * 1000
        && !parentChainCycles(savedParent)) {
        context = savedParent;
      } else {
        const root = contextParts(settings.moduleRootUrl, origin, "/practice");
        context = {
          ...context, sourcePath: root.path, sourceSearchParams: root.search,
          sourceHash: root.hash, sourceMode: sourceModeForPath(root.path),
          activeTab: root.hash.replace(/^#/, "")
        };
      }
    }
    if (!isRoot) writeJson(win.sessionStorage, cacheKey, context);
    const backUrl = contextUrl(context, origin);
    let bypassPopState = false;

    function go(target, returning = false) {
      if (returning) {
        const listKey = LIST_STATE_PREFIX + context.sourcePath + (context.sourceSearchParams || "");
        const savedList = readJson(win.sessionStorage, listKey, null);
        const returned = { ...(savedList && sameStudent(win, savedList) ? savedList : context), returning: true };
        writeJson(win.sessionStorage, listKey, returned);
        writeJson(win.sessionStorage, CONTEXT_KEY, returned);
      }
      bypassPopState = true;
      assign(win, target);
    }

    win.document.querySelectorAll("[data-practice-module-back]").forEach((button) => {
      button.hidden = isRoot;
      button.textContent = `← ${returnLabel(context.sourceMode)}`;
      if (button.href !== undefined) button.href = backUrl;
      button.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        go(backUrl, true);
      });
    });
    win.document.querySelectorAll("[data-practice-module-exit]").forEach((button) => {
      button.textContent = context.moduleExitLabel || settings.moduleExitLabel;
      if (button.href !== undefined) button.href = moduleExitUrl(context, origin);
      button.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        go(moduleExitUrl(context, origin));
      });
    });

    win.history.replaceState({ ...(win.history.state || {}), practiceHubBase: true }, "", win.location.href);
    win.history.pushState({ practiceHubGuard: true }, "", win.location.href);
    win.addEventListener("popstate", () => {
      if (bypassPopState) return;
      go(isRoot ? moduleExitUrl(context, origin) : backUrl, !isRoot);
    });
    return { context };
  }

  function init(options = {}, win = window) {
    const doc = win.document;
    const settings = mergedOptions(win, options);
    const backButtons = Array.from(doc.querySelectorAll("[data-practice-back]"));
    const examExitButtons = Array.from(doc.querySelectorAll("[data-practice-exam-exit]"));
    const moduleExitButtons = Array.from(doc.querySelectorAll("[data-practice-module-exit]"));
    const saveStatus = doc.querySelector("[data-practice-save-status]");
    const retryButton = doc.querySelector("[data-practice-save-retry]");
    const dialog = doc.getElementById("practiceExitDialog");
    const context = resolveContext(win, options.fallbackUrl || settings.moduleRootUrl, options.fallbackMode, settings);
    // Every edit is counted. The receipt of a save confirms the edits which were in it, so an
    // edit made meanwhile stays unsaved and goes out in a save of its own.
    let edits = 0;
    let confirmed = 0;
    let parting = 0; // the edits which a closing page sent
    const dirty = () => confirmed < edits;
    const closing = reason => reason === "pagehide" || reason === "visibilitychange";
    const pause = Number(options.debounceMs || 450);
    const longest = Math.max(pause, 3000); // for an edit to wait while the student types on
    const timed = typeof options.remaining === "function"; // an exam, with the ms until its end
    const quarter = () => timed ? options.remaining() / 4 : NaN;
    // The server puts what it receives in order, so nothing has to wait for a save without an answer.
    const ordered = options.ordered === true;
    let saveTimer = 0;
    let lateTimer = 0;
    let saving = null;
    let sending = []; // the saves without an answer yet, the oldest first
    let failed = false;
    let awaited = false; // somebody waits until all is confirmed
    let bypassPopState = false;
    let pendingTarget = "back";
    // A page that keeps no answers (a classroom room, staff) shows this instead of a
    // save status in every state, and never offers a save, a retry or a wait for one.
    const noSaveNotice = String(options.noSaveNotice || "").trim();

    doc.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-practice-entry], [data-href][data-practice-entry]");
      if (!link || event.defaultPrevented) return;
      const target = linkTarget(link, win);
      if (!target || target.origin !== win.location.origin) return;
      const cleanTarget = cleanNavigationUrl(target, win.location.origin);
      const nextContext = captureListState(win, {
        ...settings,
        targetPath: cleanTarget.pathname + cleanTarget.search + cleanTarget.hash
      });
      const decorated = decorateTarget(target, nextContext, win);
      if (link.href !== undefined) link.href = decorated.href;
      else link.dataset.href = decorated.href;
    }, true);

    // ``onStatus`` hears "waiting" for an edit, "saving", "saved", "error" or "restored".
    function setStatus(label, tone = "", state = tone) {
      if (state) options.onStatus?.(state);
      if (!saveStatus) return;
      if (noSaveNotice) {
        label = noSaveNotice;
        tone = "unsaved";
      }
      saveStatus.textContent = label;
      saveStatus.dataset.tone = tone;
      saveStatus.setAttribute("aria-label", `自动保存状态：${label}`);
      if (retryButton) retryButton.hidden = tone !== "error";
    }

    function savedStatus() {
      const now = new Date();
      const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
      setStatus(`已保存 ${time}`, "saved");
    }

    // ``save`` returns false when it failed, and null when nothing can be saved just now.
    async function saveOnce(reason) {
      const sent = edits;
      if (closing(reason)) parting = sent;
      const stop = ordered ? new win.AbortController() : null;
      const timer = stop && win.setTimeout(() => stop.abort(), LIMIT);
      const one = { reason, sent, stop };
      sending.push(one);
      try {
        const result = typeof options.save === "function" ? await options.save(reason, stop?.signal) : true;
        if (result === false || result === null) return result;
      } catch (_error) {
        return false;
      } finally {
        win.clearTimeout(timer);
        sending = sending.filter(other => other !== one);
      }
      confirmed = Math.max(confirmed, sent);
      return true;
    }

    async function saveAll(reason) {
      do {
        setStatus("保存中", "saving");
        win.clearTimeout(lateTimer);
        lateTimer = 0;
        if (timed) insist();
        const saved = await saveOnce(reason);
        failed = !saved && (dirty() || reason === "force");
        if (failed) {
          if (saved === false) setStatus("保存失败，点击重试", "error");
          return false;
        }
      } while (dirty() && awaited);
      // Over a slow connection every save comes back to a newer edit. That one waits for a pause
      // again, or a class which types would send one save after the other.
      if (dirty()) saveSoon();
      else savedStatus();
      return true;
    }

    // Comes back for what is still unsaved when the student types without a pause. In an exam it
    // does so within a quarter of the time which is left, and also after a save which failed. Near
    // the end it does not wait for a save without an answer either: the newest answers go out
    // beside it. Once the time is up it stops, nothing late would count.
    function insist() {
      if (lateTimer) return;
      const most = failed ? 5000 : longest;
      const soon = quarter();
      lateTimer = win.setTimeout(() => {
        lateTimer = 0;
        if (!dirty() || quarter() <= 0) return;
        if (!saving) flush("debounce");
        else if (ordered && quarter() < longest) saveBeside();
        if (timed) insist();
      }, soon < most ? Math.max(500, soon) : most); // a whole class may be typing until the end
    }

    // Answers which are on their way go out once more, as the first save may be lost. Newer ones
    // always go out. They contain what the older saves have, so the oldest of those makes room:
    // a browser opens no more than six connections to a site.
    async function saveBeside() {
      if (sending.filter(one => one.sent === edits).length > 1) return;
      const others = sending.filter(one => one.reason === "beside");
      if (others.length > 2) others[0].stop.abort();
      if (await saveOnce("beside") && !dirty()) savedStatus();
    }

    // Resolves to true once everything is confirmed, including what was edited meanwhile. Only an
    // automatic save ("debounce") leaves that to the next one.
    async function flush(reason = "manual") {
      win.clearTimeout(saveTimer);
      if (noSaveNotice) return true;
      if (!dirty() && reason !== "force") return true;
      if (reason !== "debounce") awaited = true;
      if (!saving) {
        saving = saveAll(reason).finally(() => { saving = null; awaited = false; });
      } else if (closing(reason) && parting < edits) {
        // A closing page cannot wait for the save under way, which the browser may cut off.
        const saved = await saveOnce(reason);
        if (!saved) parting = 0;
        else if (!saving && !dirty()) savedStatus();
        return saved;
      }
      return saving;
    }

    function saveSoon() {
      setStatus("保存中", "saving", "waiting");
      win.clearTimeout(saveTimer);
      saveTimer = win.setTimeout(() => flush("debounce"), pause);
      insist();
    }

    function markDirty() {
      if (noSaveNotice) return;
      edits += 1;
      saveSoon();
    }

    // ``upTo``: the version() which was submitted. What was edited since then is not saved yet.
    function markSaved(upTo = edits) {
      confirmed = Math.max(confirmed, upTo);
      if (dirty()) saveSoon();
      else savedStatus();
    }

    function markRestored(label = "已恢复草稿") {
      // A late read must not clear a newer edit, a running save, or its error.
      if (dirty() || saving || saveStatus?.dataset.tone === "error") return false;
      setStatus(label, "", "restored");
      return true;
    }

    async function leave(targetKind = "back") {
      if (typeof options.beforeLeave === "function" && await options.beforeLeave() === false) return false;
      const saved = await flush("exit");
      if (!saved) return false;
      const returning = targetKind === "back";
      context.returning = returning;
      writeJson(win.sessionStorage, CONTEXT_KEY, context);
      if (returning) {
        writeJson(win.sessionStorage, LIST_STATE_PREFIX + context.sourcePath + (context.sourceSearchParams || ""), context);
      }
      bypassPopState = true;
      assign(win, targetKind === "module" ? moduleExitUrl(context, win.location.origin) : contextUrl(context, win.location.origin));
      return true;
    }

    function requestExit(targetKind = "back") {
      pendingTarget = targetKind;
      const needsConfirmation = typeof options.confirmExit === "function"
        ? options.confirmExit({ dirty: dirty(), saving: Boolean(saving) })
        : options.confirmExit;
      if (needsConfirmation && dialog && typeof dialog.showModal === "function") {
        dialog.showModal();
        return;
      }
      leave(targetKind);
    }

    backButtons.forEach((button) => {
      const label = returnLabel(context.sourceMode);
      if (button.textContent.trim() === "×") button.setAttribute("aria-label", label); // no room for words
      else button.textContent = `← ${label}`;
      button.addEventListener("click", (event) => {
        event.preventDefault();
        requestExit("back");
      });
    });
    examExitButtons.forEach((button) => button.addEventListener("click", (event) => {
      event.preventDefault();
      requestExit("back");
    }));
    moduleExitButtons.forEach((button) => {
      button.textContent = context.moduleExitLabel || settings.moduleExitLabel;
      button.addEventListener("click", (event) => {
        event.preventDefault();
        requestExit("module");
      });
    });
    if (retryButton) {
      // Blurring a text input fires change first, which can hide the retry button
      // before its click is dispatched. Keep focus until the explicit save starts.
      retryButton.addEventListener("pointerdown", event => event.preventDefault());
      retryButton.addEventListener("click", () => flush("force"));
    }
    if (dialog) {
      dialog.querySelector("[data-practice-exit-cancel]")?.addEventListener("click", () => dialog.close());
      dialog.querySelector("[data-practice-exit-confirm]")?.addEventListener("click", () => {
        dialog.close();
        leave(pendingTarget);
      });
    }

    win.history.replaceState({ ...(win.history.state || {}), practiceBase: true }, "", win.location.href);
    win.history.pushState({ practiceGuard: true }, "", win.location.href);
    win.addEventListener("popstate", () => {
      if (bypassPopState) return;
      requestExit("back");
    });
    win.addEventListener("pagehide", () => { flush("pagehide"); });
    doc.addEventListener("visibilitychange", () => {
      if (doc.visibilityState === "hidden") flush("visibilitychange");
    });

    setStatus(options.initialSaved === true ? "已同步" : "尚未保存");
    return {
      context, flush, leave, markDirty, markSaved, markRestored, setStatus, version: () => edits
    };
  }

  const unique = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

  /* Two saves may overtake each other on the way, also those of a page which was closed and of the
     one which followed it. The number says which one this browser sent later. */
  function numbering(win = window) {
    let last = { browser: unique(), save: 0 };
    function current() {
      const { browser, save } = readJson(win.localStorage, "practice-save") || {};
      if (browser && save >= last.save) last = { browser, save };
      return last;
    }
    function next() {
      last = { browser: current().browser, save: last.save + 1 };
      writeJson(win.localStorage, "practice-save", last);
      return last;
    }
    next.browser = () => current().browser;
    return next;
  }

  // Don't interrupt audio or a running clock with a modal. Answers are text, never markup.
  function showDraftChoice(doc, rows, choose, label) {
    // Below the bar at the top: that one has the volume, the time and what is saved.
    const bar = doc.querySelector(".topbar") || doc.querySelector(".exam-mode-shell");
    if (!bar || !rows.length) return null;
    const box = doc.createElement("details");
    box.dataset.draftChoice = "";
    box.style.cssText = "position:absolute;top:calc(100% + 8px);right:12px;z-index:1000;max-width:calc(100vw - 24px);" +
      "box-sizing:border-box;padding:10px 14px;border:1px solid #97c5bc;border-radius:12px;" +
      "background:#fff;color:#193e39;box-shadow:0 4px 16px #193e3920;font:14px/1.6 system-ui,sans-serif";
    const summary = doc.createElement("summary");
    summary.style.cursor = "pointer";
    summary.textContent = `已显示服务器答案 · 查看 ${rows.length} 处草稿差异`;
    const list = doc.createElement("div");
    list.style.cssText = "overflow:auto;max-height:30vh;overflow-wrap:anywhere;margin:8px 0";
    for (const {id, local, remote} of rows) {
      const item = doc.createElement("div");
      item.textContent = `题号 ${label(id) || id}　服务器 ${remote || "（空）"}　原本机 ${local}`;
      list.append(item);
    }
    box.append(summary, list);
    for (const restore of [false, true]) {
      const button = doc.createElement("button");
      button.type = "button";
      button.textContent = restore ? "恢复本机旧答案" : "保留当前答案";
      button.style.cssText = "cursor:pointer;padding:7px 10px;border-radius:8px;margin:3px;border:1px solid #277c78;" +
        (restore ? "background:white;color:#215f59" : "background:#215f59;color:white");
      button.addEventListener("click", async () => {
        button.disabled = true;
        const ok = await choose(restore);
        button.disabled = false;
        if (ok === false) button.textContent = "核对失败，重试恢复";
      });
      box.append(button);
    }
    bar.append(box);
    return box;
  }

  /* The draft of a paper which the server keeps. Every save replaces all of it, and another
     computer or tab may have saved as well. So the draft is read before anything is sent, and
     again when the page comes back to the front.

     ``merge(answers, known)`` shows what was read. An answer in the page which is not as the
     server last had it (``known``) was not sent yet and stays. For the others the server is right.
     If the server then lacks some of what the page has (``shown``), the page's ``shell`` saves it.
     ``skip`` says that there is nothing to read, as when a student starts over.
     ``label`` gives the number which the paper shows for the key of an answer.

     For a practice task the server also names each draft (``version``) and says whose save it was
     (``writer``). It refuses a save which is older than its draft or did not know of it, see
     services/question_type_drafts.py. */
  function serverDraft({
    url, key, skip, merge, shown = () => ({}), shell = () => null, submitting = () => false, label = () => ""
  }, win = window) {
    const name = `${key}:server`;
    const receipt = readJson(win.localStorage, name);
    const valid = value => value && typeof value === "object" && !Array.isArray(value);
    let known = valid(receipt) ? receipt : {};
    // Old clients left no receipt. Capture their cache BEFORE any typing, even if the first
    // read fails. A real empty receipt means the local answers are new, not an old cache.
    let legacy = valid(receipt) ? null : readJson(win.localStorage, key);
    const choiceKey = `${key}:choice`;
    let choices = readJson(win.localStorage, choiceKey);
    let notice = null;
    const next = numbering(win);
    const page = unique();
    let base; // the version of ``known``
    let tried = []; // {answers, save}: what this page sent and has no receipt for, the oldest first
    let receipts = 0;
    let newest = 0; // the number of the latest save which was answered
    let current = null; // the read under way, or the last one if it succeeded
    let begun = false; // it has been read once
    let waiting = false;
    let finished = false;

    function keep(answers, version) {
      known = answers;
      base = version;
      legacy = null;
      if (!finished) writeJson(win.localStorage, name, answers);
    }

    const same = (one, other) => (one || "") === (other || "");

    function offer(rows) {
      if (!rows.length) return;
      const saved = readJson(win.localStorage, choiceKey, choices);
      choices = Array.isArray(saved) ? saved : [];
      for (const row of rows) {
        if (!choices.some(old => old?.id === row.id && old.local === row.local && old.remote === row.remote)) {
          choices.push(row);
        }
      }
      writeJson(win.localStorage, choiceKey, choices);
    }

    // Two tabs share the local draft. When an older tab edits one question and
    // closes, do not cache its untouched fields over another tab's newer receipt.
    // Only question-type tasks have a version. Exam snapshots stay unchanged.
    function local(answers, beforeSave = false) {
      if (!base || finished || skip()) return answers;
      const latest = readJson(win.localStorage, name);
      if (!valid(latest)) return answers;
      const pending = tried[tried.length - 1]?.answers;
      const shared = pending && readJson(win.localStorage, key);
      const snapshot = { ...answers };
      const rows = [];
      for (const id of Object.keys({ ...known, ...latest })) {
        const local = answers[id], remote = latest[id] || "";
        if (same(local, known[id])) snapshot[id] = remote;
        // This page cached its input before sending. If the shared copy has
        // since been replaced by a confirmed answer, an unchanged retry loses.
        else if (!same(remote, local) && valid(shared) && same(local, pending[id]) && same(remote, shared[id])) {
          snapshot[id] = remote;
          rows.push({ id, local, remote });
        }
      }
      if (rows.length) {
        offer(rows.filter(row => row.local));
        // A change back to the original answer has the same server version.
        // Do not rely on a refusal to correct the outgoing whole-paper save.
        if (beforeSave) {
          merge(snapshot, answers);
          displayChoices(snapshot);
        }
      }
      return snapshot;
    }

    function dismiss() {
      notice?.remove();
      notice = null;
      choices = null;
      safeStorage(win.localStorage, "remove", choiceKey);
    }

    async function choose(restore) {
      if (!restore) return dismiss();
      if (finished || skip() || submitting()) return;
      // A PUT sends the entire paper. Another device may have filled in other questions
      // while the student was comparing answers. Retain the choice if this GET fails.
      if (!await refresh()) return false;
      if (finished || skip() || submitting() || !choices) return;
      const rows = choices;
      dismiss();
      const now = { ...shown() };
      const wanted = { ...now };
      for (const {id, local, remote} of rows) {
        // Never undo input made while looking at the difference or a newer server receipt.
        if (now[id] === remote && known[id] === remote) wanted[id] = local;
      }
      if (!has(now, wanted)) {
        merge(wanted, now);
        if (!has(now, shown())) shell()?.markDirty();
      }
    }

    /* This page and somebody else changed the same answers. The later ones count. One browser
       numbers what it sends: an answer is as old as the first save which had it, since the last
       change. Of another device nothing is known: what the server has is shown then, and the own
       answer can be restored. */
    function follow(answers, before, had, { writer, refused }) {
      const rows = [];
      for (const [id, remote] of Object.entries(answers)) {
        const local = had[id];
        if (same(remote, before[id]) || same(remote, local)) continue;
        const first = tried.reduce((found, one) => (same(one.answers[id], local) ? found || one : null), null);
        const older = writer?.browser === next.browser() ? first && first.save < writer.save : refused ? first : writer;
        // Matching text alone cannot identify a writer. An earlier refusal
        // may have contained exactly what another device just chose.
        if (tried.some(one => same(one.answers[id], remote) &&
            (!writer || (writer.browser === next.browser() && writer.save === one.save)))) before[id] = remote;
        else if (older) {
          if (local && !same(local, before[id])) rows.push({id, local, remote});
          before[id] = local;
        }
      }
      offer(rows);
    }

    function reconcile(answers, before, initial, had, news = {}) {
      // What another page took away, when a student started over, is an empty answer.
      if (news.version) Object.keys(before).forEach(id => { if (!(id in answers)) answers[id] = ""; });
      if (valid(legacy)) {
        choices = [];
        for (const [id, local] of Object.entries(legacy)) {
          const remote = answers[id];
          if (typeof remote !== "string" || typeof local !== "string") continue;
          // Unchanged old fields follow the server. A local-only field or an edit during
          // this read stays with the student, including an intentional clear.
          before[id] = local;
          if (local && local !== remote && initial[id] === local && had[id] === local) choices.push({id, local, remote});
        }
        // Cache the differences before merge writes the server values into the local draft.
        if (choices.length) writeJson(win.localStorage, choiceKey, choices);
      } else follow(answers, before, had, news);
      for (const id of Object.keys(had)) {
        if (had[id] !== initial[id]) before[id] = initial[id];
      }
      merge(answers, before);
      displayChoices(answers);
    }

    function displayChoices(answers) {
      if (!Array.isArray(choices)) return;
      const page = shown();
      choices = choices.filter(row => row && typeof row.local === "string" && typeof row.remote === "string"
        && page[row.id] === row.remote && answers[row.id] === row.remote);
      if (!choices.length) return dismiss();
      writeJson(win.localStorage, choiceKey, choices);
      const expanded = notice?.open;
      notice?.remove();
      notice = showDraftChoice(win.document, choices, choose, label);
      if (notice && expanded) notice.open = true;
    }

    const has = (answers, wanted) => Object.keys(wanted).every(id => (wanted[id] || "") === (answers[id] || ""));

    async function load() {
      if (finished || skip()) {
        dismiss();
        return true;
      }
      // A save which is confirmed while this read is under way may or may not be in it.
      const before = { ...known };
      const initial = { ...shown() };
      const confirmed = receipts;
      const stop = new win.AbortController();
      const timer = win.setTimeout(() => stop.abort(), 10000);
      waiting = true;
      try {
        const response = await win.fetch(url, {
          credentials: "same-origin",
          cache: "no-store", // else the browser lets the saves to this address through one by one
          signal: stop.signal
        });
        if (response.status === 409) {
          dismiss();
          return true; // Handed in or void. The next save is told so.
        }
        const { ok, answers, confirmed: stored, version, writer } = await response.json();
        if (!response.ok || !ok || !answers || typeof answers !== "object" || Array.isArray(answers)) return false;
        if (finished || skip()) return true;
        const had = { ...shown() };
        reconcile(answers, before, initial, had, { version, writer });
        if (confirmed === receipts) keep(answers, version);
        const news = !receipts || !has(had, answers);
        if (stored === false || !has(answers, shown())) shell()?.markDirty();
        else if (news && Object.values(answers).some(value => String(value || "").trim())) shell()?.markRestored();
        return true;
      } catch (_error) {
        return false;
      } finally {
        waiting = false;
        win.clearTimeout(timer);
      }
    }

    // Resolves to true once the draft has been read. After a failure the next caller tries again.
    // A save beside another one, near the end, waits for no second look at the draft.
    function read(reason) {
      if (reason === "beside") return Promise.resolve(begun);
      current = current || load().then((done) => {
        if (done) begun = true;
        else current = null;
        return done;
      });
      return current;
    }

    function refresh() {
      if (!waiting) current = null;
      return read();
    }

    // The later one of two answers counts, whichever comes first. False for the other.
    function answered(save, answers, version) {
      if (save < newest) return false;
      newest = save;
      receipts += 1;
      keep(answers, version);
      return true;
    }

    function sent(answers, { save = newest } = {}, version) {
      if (answered(save, answers, version)) tried = tried.filter(one => one.save > save);
    }

    function put(answers, number, reason, signal) {
      const alike = tried[tried.length - 1]?.answers;
      if (!alike || !has(alike, answers) || !has(answers, alike)) {
        tried = tried.slice(-7).concat({ answers, save: number.save });
      }
      return win.fetch(url, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        cache: "no-store",
        keepalive: reason === "pagehide" || reason === "visibilitychange",
        signal,
        body: JSON.stringify({ answers, ...number, page, base })
      });
    }

    // For the shell: true once the server has all answers, false when that failed, and null when
    // nothing can be saved just now. After a refusal the page has what the server has, and only
    // what is newer here goes out again.
    async function save(reason, signal) {
      try {
        if (base && tried.length && !submitting()) local({ ...shown() }, true);
        for (let turn = 0; turn < 3; turn += 1) {
          const answers = { ...shown() };
          const number = next();
          const response = await put(answers, number, reason, signal);
          const data = await response.json();
          if (data.submitted && data.next_url) {
            win.location.replace(data.next_url);
            return null;
          }
          if (response.ok && data.ok) {
            sent(answers, number, data.version);
            return true;
          }
          if (data.error !== "draft_changed" || !valid(data.answers)) return false;
          if (finished || submitting()) return null;
          const had = { ...shown() };
          const before = { ...known };
          if (!answered(number.save, data.answers, data.version)) return true; // a later save is stored
          reconcile(data.answers, before, had, had, { ...data, refused: true });
          tried = tried.filter(one => one.save > number.save);
          if (has(data.answers, shown())) return true;
        }
      } catch (_error) { /* offline, or given up */ }
      return false;
    }

    win.document.addEventListener("visibilitychange", () => {
      if (win.document.visibilityState === "visible") refresh();
    });

    return {
      read,
      refresh,
      save,
      local,
      number: next,
      has: answers => has(known, answers),
      sent, // pages from before ``save`` report their receipts
      forget() {
        finished = true;
        dismiss();
        safeStorage(win.localStorage, "remove", name);
      }
    };
  }

  return {
    CONTEXT_KEY,
    LIST_STATE_PREFIX,
    captureListState,
    cleanLocalPath,
    contextUrl,
    init,
    installHub,
    installListContext,
    isPracticeModulePath,
    moduleExitUrl,
    navigate,
    numbering,
    resolveContext,
    returnLabel,
    safeLocalUrl,
    serverDraft,
    sourceModeForPath
  };
}));
