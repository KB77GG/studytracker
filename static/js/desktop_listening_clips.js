// Receipt-scoped presentation only. No paper fields, browser storage or media requests.
// The server has matched each reviewed question to a row in this exact projection.
(() => {
  'use strict';
  let bound;
  function clear() {
    bound = null;
    window.DesktopListeningStudy?.dismiss?.();
  }

  function single(section, id) {
    const matches = section.groups.flatMap(g => g.questions || []).filter(q => String(q.id) === id);
    return matches.length === 1 ? matches[0] : null;
  }

  function bind(data) {
    bound = null;
    const {answer_clips:links, submission:sub, attempt_id:attempt, material_version:version} = data;
    const owner = window.PracticeAccount;
    if (!links || location.protocol !== 'https:' || !practiceContext.desktop_listening ||
        !practiceContext.read_only || !owner?.owner || owner.stale || !data.ok || !data.synced ||
        !Number.isSafeInteger(attempt) || attempt < 1 || data.review_unavailable ||
        version !== rawTest.material_version || !/^[a-f0-9]{64}$/.test(version) ||
        sub.test_id !== rawTest.id || test.id !== rawTest.id || sub.task_id !== practiceContext.task_id ||
        test.sections.length !== 1 || rawTest.sections.length !== 1) return;
    const section = test.sections[0], initial = rawTest.sections[0];
    const path = '/practice/desktop/listening/' + sub.task_id + '/' + test.id + '/' + assignedSectionNumber;
    const source = path + '/audio/' + version;
    if (location.pathname !== path || section.section !== assignedSectionNumber ||
        initial.section !== section.section || initial.audio !== source || section.audio !== source ||
        !Array.isArray(section.transcript)) return;

    const clips = new Map();
    for (const [id,link] of Object.entries(links)) {
      if (!link || !/^[A-Za-z0-9_-]+$/.test(id)) continue;
      const {row_index:index,start,end,duration} = link;
      const line = section.transcript[index];
      const units = sub.results.filter(r => r.answer_key === id || r.ids?.includes(id));
      const unit = units[0], q = single(section,id), original = single(initial,id);
      if (!Number.isSafeInteger(index) || index < 0 || !Number.isFinite(start) || !Number.isFinite(end) ||
          start < 0 || start >= end || !Number.isFinite(duration) || end > duration ||
          typeof line?.en !== 'string' || !line.en.trim() ||
          !q || !original || q.number !== original.number || q.title !== original.title ||
          units.length !== 1 || !['correct','incorrect'].includes(unit.status) ||
          unit.correct !== (unit.status === 'correct') || unit.marks !== 1 || unit.awarded !== Number(unit.correct) ||
          unit.ids?.length !== 1 || unit.ids[0] !== id || unit.answer_key !== id ||
          unit.numbers?.length !== 1 || unit.numbers[0] !== q.number || unit.section !== section.section - 1 ||
          typeof unit.value !== 'string' || (unit.correct && !unit.value.trim()) || unit.value !== (sub.answers[id] ?? '') ||
          typeof unit.answer !== 'string' || unit.answer !== q.answer) continue;
      clips.set(id,Object.freeze({start,end,index,en:line.en,cn:line.cn,submitted:unit.value.trim() ? unit.value : '',
        correct:unit.answer,receipt:String(attempt),expectedDuration:duration}));
    }
    bound = {clips,section,owner,version,source:location.origin + source};
  }

  function current(section, id, track) {
    const clip = bound?.clips.get(id);
    if (!clip || document.body.dataset.receipt !== clip.receipt || !practiceContext.read_only ||
        !document.body.classList.contains('result-mode') || bound.owner !== window.PracticeAccount ||
        bound.owner.stale || bound.version !== test.material_version ||
        section !== bound.section || section !== test.sections[activeSectionIndex] ||
        bound.source !== location.origin + section.audio || audio.error || !audio.readyState ||
        !Number.isFinite(audio.duration) || audio.duration < clip.end ||
        Math.abs(audio.duration - clip.expectedDuration) > .75) return null;
    if (track ? !track.same(bound.source) || track.timedOut() :
        audio.src !== bound.source || (audio.currentSrc && audio.currentSrc !== bound.source)) return null;
    const row = section.transcript?.[clip.index];
    return row?.en === clip.en && row.cn === clip.cn ? clip : null;
  }

  window.addEventListener('pagehide',clear);
  window.DesktopListeningClips = {bind,clear,current};
})();
