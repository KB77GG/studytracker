// Only the assigned desk's one HTMLAudioElement. No second decoder, fetch,
// cached recording or deferred play. The original URL is always exact.
(() => {
  'use strict';
  function choose(time, lane, period) {
    // Each non-initial decoder entry is rounded down by <36 ms. Leave
    // ample margin for seek rounding, reservoir refill and synthesis state.
    const first = lane * period / 2;
    if (time < first - .25) return lane;
    return (time - first + .25) % period <= 3.25 ? 3 - lane : lane;
  }

  function attach(media, section, options) {
    if (!options || location.protocol !== 'https:' || !section ||
        !document.body.hasAttribute('data-desktop-listening')) return null;
    const {versions, period} = options;
    const base = location.pathname + '/audio/';
    const clock = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
    if (!clock?.get || !clock.set || Object.hasOwn(media, 'currentTime') || period !== 30 ||
        !Array.isArray(versions) || versions.length !== 3 || new Set(versions).size !== 3 ||
        !versions.every(v => /^[0-9a-f]{64}$/.test(v)) || section.audio !== base + versions[0])
      return null;
    const urls = versions.map(v => location.origin + base + v);
    let lane = 1, changing = false, requested = 0;
    let deadline, expired = false, returnTime;
    const owns = () => expired ? !media.hasAttribute('src') : media.src === urls[lane] &&
      (!media.currentSrc || media.currentSrc === media.src || changing && urls.includes(media.currentSrc));
    const pending = () => changing && owns() && !media.error;
    function clear() {
      clearTimeout(deadline);
      deadline = undefined;
    }
    function expire() {
      if (deadline == null) return;
      clear();
      if (!owns()) return;
      changing = false;
      expired = true;
      // Abort the in-flight native play and detach the resource. A late 206
      // cannot start playback or disturb a subsequent explicit retry.
      media.pause();
      media.removeAttribute('src');
      media.load();
      media.dispatchEvent(new Event('deskseektimeout'));
    }
    function replace(next,time,running) {
      clear();
      deadline = setTimeout(expire,8000);
      const rate = media.playbackRate;
      changing = true;
      lane = next;
      media.src = urls[lane];
      media.load();
      // Setting the native default playback start while HAVE_NOTHING makes
      // subsequent drags supersede this request. pause() always cancels play.
      clock.set.call(media,time);
      media.playbackRate = rate;
      if (running) media.play().catch(() => {});
    }

    function position(time) {
      if (!owns() || !lane) return clock.set.call(media,time);
      time = Number(time);
      if (!Number.isFinite(time) || time < 0) return clock.set.call(media,time);
      requested = time;
      returnTime = undefined;
      if (expired) return;
      const next = choose(time,lane,period);
      if (next === lane) return clock.set.call(media,time);
      replace(next,time,!media.paused && !media.ended && !document.hidden && !window.PracticeAccount?.stale);
    }

    // All existing writers (slider, rewind, retry, resume and study) must use
    // the same gate, including direct currentTime assignments during a seek.
    // Delegate the clock to the browser and leave the shared prototype alone.
    try {
      Object.defineProperty(media,'currentTime',{configurable:true,get:clock.get,set:position});
    } catch { return null; }
    media.addEventListener('loadedmetadata', () => { changing = false; });
    media.addEventListener('error', () => { changing = false; clear(); });
    for (const name of ['loadeddata','seeked','canplay']) {
      media.addEventListener(name, () => {
        if (media.readyState >= 2 && !media.seeking && owns()) clear();
      });
    }
    media.addEventListener('emptied', () => { if (!owns()) clear(); });
    window.addEventListener('pagehide',expire);
    return {
      url:() => urls[lane], owns, pending,
      same:source => urls.includes(source) && owns(),
      timedOut:() => expired && owns(),
      cancelSwitch:expire,
      restore(source,time) {
        if (!owns() || !urls.includes(source)) return;
        requested = time;
        if (expired || media.error) {
          returnTime = time;
          return;
        }
        if (deadline != null) {
          // Retire the dialog request even if its lane could play this time.
          replace(choose(time,urls.indexOf(source),period),time,false);
        } else position(time);
      },
      // Explicit retry only. The common player's token and timeout own the
      // deferred seek, and a failed exact reload stays paused for the learner.
      retry(position) {
        if (!lane || !owns() || window.PracticeAccount?.stale || document.hidden) return null;
        media.pause();
        clear();
        expired = false;
        lane = 0;
        changing = false;
        media.src = urls[0];
        return {time:returnTime ?? (position || requested)};
      },
      // Draft identity is the original version, independent of the last seek.
      resume:{
        get src() { return owns() ? urls[0] : media.src; },
        // During a source change, preserve the latest user position if a
        // pause checkpoint runs before native metadata becomes available.
        get readyState() { return media.readyState || (owns() && (expired || changing) ? 1 : 0); },
        get duration() { return media.duration; },
        get currentTime() { return owns() && (expired || changing) ? requested : media.currentTime; },
        set currentTime(time) { media.currentTime = time; },
        pause:() => media.pause(),
        addEventListener:(...args) => media.addEventListener(...args)
      }
    };
  }
  window.DesktopListeningCadence = {attach};
})();
