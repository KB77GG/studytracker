(function listeningClipPlayerModule(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.ListeningClipPlayer = api;
}(typeof globalThis !== "undefined" ? globalThis : this, function buildListeningClipPlayer() {
  "use strict";

  function finite(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  const REASON_MESSAGES = {
    metadata_unavailable: "音频尚未就绪或已损坏，无法定位本句。",
    audio_version_mismatch: "音频版本与时间轴不一致，已停止播放。",
    invalid_window: "本句时间轴无效，已停止播放。",
    window_out_of_range: "本句时间超出音频长度，已停止播放。"
  };

  function validateWindow({ start, end, duration, expectedDuration = null, tolerance = 0.75 }) {
    const numericStart = Number(start);
    const numericEnd = Number(end);
    const numericDuration = Number(duration);
    const numericExpected = expectedDuration === null || expectedDuration === undefined
      ? null
      : Number(expectedDuration);
    if (!finite(numericDuration) || numericDuration <= 0) {
      return { ok: false, reason: "metadata_unavailable" };
    }
    if (finite(numericExpected) && Math.abs(numericDuration - numericExpected) > Number(tolerance)) {
      return { ok: false, reason: "audio_version_mismatch" };
    }
    if (!finite(numericStart) || !finite(numericEnd) || numericStart < 0 || numericEnd <= numericStart) {
      return { ok: false, reason: "invalid_window" };
    }
    if (numericStart >= numericDuration || numericEnd > numericDuration + 0.25) {
      return { ok: false, reason: "window_out_of_range" };
    }
    return {
      ok: true,
      start: numericStart,
      end: Math.min(numericEnd, numericDuration)
    };
  }

  function defaultTimers() {
    const host = typeof globalThis !== "undefined" ? globalThis : {};
    return {
      set: typeof host.setTimeout === "function" ? host.setTimeout.bind(host) : null,
      clear: typeof host.clearTimeout === "function" ? host.clearTimeout.bind(host) : () => {}
    };
  }

  function create({ audio, selectSection = () => {}, onStatus = () => {}, timers = defaultTimers() }) {
    if (!audio || typeof audio.addEventListener !== "function") {
      throw new Error("audio_element_required");
    }
    let revision = 0;
    let boundary = null;
    let timer = null;

    function clearTimer() {
      if (timer !== null) timers.clear(timer);
      timer = null;
    }

    // timeupdate alone can overshoot a sentence end by ~250 ms; a timer aimed at
    // the remaining (rate-adjusted) time stops close to the declared end.
    function scheduleStop() {
      clearTimer();
      if (!boundary || boundary.token !== revision || !timers.set || audio.paused) return;
      const rate = Number(audio.playbackRate) > 0 ? Number(audio.playbackRate) : 1;
      const remaining = (boundary.end - Number(audio.currentTime)) / rate;
      const token = boundary.token;
      timer = timers.set(() => {
        timer = null;
        if (!boundary || boundary.token !== token || token !== revision) return;
        if (Number(audio.currentTime) >= boundary.end - 0.03) stopAtBoundary();
        else scheduleStop();
      }, Math.max(0, Math.min(remaining * 1000 - 15, 60000)));
    }

    function stopAtBoundary() {
      clearTimer();
      pause();
      boundary = null;
      report("定位片段播放完毕。", "ok");
    }

    function report(message, tone = "") {
      onStatus(message, tone);
    }

    function pause() {
      try { audio.pause(); } catch (_error) { /* no-op */ }
    }

    function play(token) {
      if (token !== revision) return;
      const promise = audio.play();
      if (promise && typeof promise.catch === "function") {
        promise.catch(() => {
          if (token === revision) report("音频播放失败，请重试完整 Section。", "error");
        });
      }
    }

    function playFullSection(sectionIndex, { fallback = false } = {}) {
      const token = ++revision;
      boundary = null;
      clearTimer();
      pause();
      selectSection(sectionIndex, true);
      const apply = () => {
        if (token !== revision) return;
        try { audio.currentTime = 0; } catch (_error) { /* metadata may still be settling */ }
        report(
          fallback ? "题目定位不可用，已回退播放完整 Section。" : "正在播放完整 Section。",
          fallback ? "warn" : ""
        );
        play(token);
      };
      if (audio.readyState >= 1) apply();
      else audio.addEventListener("loadedmetadata", apply, { once: true });
      return token;
    }

    function playWindow({
      sectionIndex,
      start,
      end,
      expectedDuration = null,
      tolerance = 0.75,
      label = "定位片段",
      strict = false,
      onInvalid = null
    }) {
      const token = ++revision;
      boundary = null;
      clearTimer();
      pause();
      selectSection(sectionIndex, true);
      // strict callers (sentence intensive listening) must never be shown a
      // different window: an invalid window stops with an explicit error.
      const reject = reason => {
        report(REASON_MESSAGES[reason] || REASON_MESSAGES.invalid_window, "error");
        if (typeof onInvalid === "function") onInvalid(reason);
      };
      const apply = () => {
        if (token !== revision) return;
        const window = validateWindow({ start, end, duration: audio.duration, expectedDuration, tolerance });
        if (!window.ok) {
          if (strict) reject(window.reason);
          else playFullSection(sectionIndex, { fallback: true });
          return;
        }
        try { audio.currentTime = window.start; } catch (_error) {
          if (strict) reject("metadata_unavailable");
          else playFullSection(sectionIndex, { fallback: true });
          return;
        }
        boundary = { token, start: window.start, end: window.end };
        report(`正在播放${label}。`, "ok");
        play(token);
      };
      if (audio.readyState >= 1) apply();
      else audio.addEventListener("loadedmetadata", apply, { once: true });
      return token;
    }

    function playFrom({ sectionIndex, start, expectedDuration = null, label = "定位位置" }) {
      const token = ++revision;
      boundary = null;
      clearTimer();
      pause();
      selectSection(sectionIndex, true);
      const apply = () => {
        if (token !== revision) return;
        const numericStart = Number(start);
        if (
          !finite(numericStart)
          || numericStart < 0
          || !finite(Number(audio.duration))
          || (
            expectedDuration !== null
            && expectedDuration !== undefined
            && finite(Number(expectedDuration))
            && Math.abs(Number(audio.duration) - Number(expectedDuration)) > 0.75
          )
          || numericStart >= Number(audio.duration)
        ) {
          playFullSection(sectionIndex, { fallback: true });
          return;
        }
        try { audio.currentTime = numericStart; } catch (_error) {
          playFullSection(sectionIndex, { fallback: true });
          return;
        }
        report(`正在播放${label}。`, "ok");
        play(token);
      };
      if (audio.readyState >= 1) apply();
      else audio.addEventListener("loadedmetadata", apply, { once: true });
      return token;
    }

    function cancel({ pauseAudio = true } = {}) {
      revision += 1;
      boundary = null;
      clearTimer();
      if (pauseAudio) pause();
    }

    audio.addEventListener("timeupdate", () => {
      if (!boundary || boundary.token !== revision) return;
      if (Number(audio.currentTime) < boundary.end) return;
      stopAtBoundary();
    });
    ["playing", "ratechange", "seeked"].forEach(name => audio.addEventListener(name, () => {
      if (!boundary || boundary.token !== revision) return;
      const now = Number(audio.currentTime);
      // A learner dragging the native control far outside the sentence takes over.
      if (name === "seeked" && (now < boundary.start - 0.5 || now > boundary.end + 0.5)) {
        boundary = null;
        clearTimer();
        return;
      }
      scheduleStop();
    }));
    audio.addEventListener("pause", clearTimer);
    audio.addEventListener("ended", () => {
      boundary = null;
      clearTimer();
      report("音频播放完毕。", "ok");
    });
    audio.addEventListener("error", () => {
      boundary = null;
      clearTimer();
      report("音频加载失败，请检查网络后重试。", "error");
    });

    return {
      cancel,
      playFullSection,
      playFrom,
      playWindow,
      state: () => ({ revision, boundary: boundary ? { ...boundary } : null })
    };
  }

  return { create, validateWindow, REASON_MESSAGES };
}));
