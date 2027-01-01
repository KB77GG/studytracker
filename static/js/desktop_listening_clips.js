// Receipt-scoped presentation only. No paper fields, browser storage or media requests.
// The server has matched each reviewed question to rows in this exact projection.
(() => {
  'use strict';
  let bound;
  function clear() {
    bound = null;
    window.DesktopListeningStudy?.dismiss?.();
  }

  function questionsFor(section, id) {
    let found;
    for (const group of section.groups) {
      for (const q of group.questions || []) {
        if (q.id == null || String(q.id) !== id) continue;
        if (found) return null;
        found = group.response_layout === 'combined_multi' ? group.questions : [q];
      }
    }
    return found;
  }

  function submittedValue(answers, key, ids) {
    if (answers[key] != null) return answers[key];
    // Older checkbox receipts may store individual choices. Follow the
    // scorer's order, and never substitute display numbers for question IDs.
    const parts = ids.map(id => answers[id] ?? '');
    if (parts.some(part => typeof part !== 'string')) return null;
    return parts.map(part => part.trim()).filter(Boolean).join(',') || parts[0];
  }

  // A combined checkbox group has one scored result, but each question may
  // have its own evidence (or none). Never use the group's first clip as a fallback.
  function scored(section, initial, sub, id) {
    const questions = questionsFor(section,id), original = questionsFor(initial,id);
    if (!questions || questions.length !== original?.length) return null;
    const ids = questions.map(q => String(q.id)), key = ids.join(',');
    const matches = sub.results.filter(row => row?.answer_key === key ||
      ids.includes(row?.answer_key) || (Array.isArray(row?.ids) && ids.some(qid => row.ids.includes(qid))));
    if (matches.length !== 1 || new Set(ids).size !== ids.length) return null;
    const [unit] = matches;
    const {marks,awarded,correct,answer,value,status} = unit;
    if (unit.section !== section.section - 1 || unit.answer_key !== key ||
        !Array.isArray(unit.ids) || unit.ids.length !== ids.length ||
        !Array.isArray(unit.numbers) || unit.numbers.length !== ids.length ||
        marks !== ids.length || !Number.isSafeInteger(awarded) || awarded < 0 || awarded > marks ||
        status !== (awarded === marks ? 'correct' : awarded ? 'partial' : 'incorrect') ||
        correct !== (awarded === marks) || typeof answer !== 'string' || !answer.trim() ||
        typeof value !== 'string' || (awarded && !value.trim()) || value !== submittedValue(sub.answers,key,ids)) return null;
    for (const [i,q] of questions.entries()) {
      const before = original[i];
      if (q.id == null || q.id !== before.id || q.number !== before.number || q.title !== before.title ||
          !Number.isSafeInteger(q.number) || q.number < 1 || q.answer !== answer ||
          unit.ids[i] !== ids[i] || unit.numbers[i] !== q.number) return null;
    }
    return Object.freeze({value,answer,status});
  }

  function clipFor(link, transcript, result, receipt) {
    const {start,end,duration} = link;
    const passage = link.kind === 'passage';
    if (Object.hasOwn(link,passage ? 'row_index' : 'start_row_index')) return null;
    const index = passage ? link.start_row_index : link.row_index;
    // Older receipts supply a single row and a measured duration. A partial
    // range declaration never qualifies for that compatibility path.
    const legacy = !Object.hasOwn(link,'kind') && !Object.hasOwn(link,'end_row_index');
    const kind = legacy ? 'sentence' : link.kind, endIndex = legacy ? index : link.end_row_index;
    if (!Number.isSafeInteger(index) || index < 0 ||
        !Number.isSafeInteger(endIndex) || endIndex >= transcript.length ||
        !(kind === 'sentence' && index === endIndex || kind === 'passage' && index < endIndex) ||
        !Number.isFinite(start) || !Number.isFinite(end) || !Number.isFinite(duration) ||
        start < 0 || start >= end || end > duration || end - start > 60 + 1e-9) return null;
    const rows = [];
    for (let i = index; i <= endIndex; i++) {
      const row = transcript[i];
      if (typeof row?.en !== 'string' || !row.en.trim() || (row.cn != null && typeof row.cn !== 'string')) return null;
      rows.push(Object.freeze({en:row.en,cn:row.cn}));
    }
    return Object.freeze({kind,start,end,index,endIndex,rows:Object.freeze(rows),result,
      en:rows.map(row => row.en).join(' '),receipt,expectedDuration:duration});
  }

  function bind(data) {
    bound = null;
    const {answer_clips:links, submission:sub, attempt_id:attempt, material_version:version} = data;
    const owner = window.PracticeAccount;
    if (!links || typeof links !== 'object' || Array.isArray(links) ||
        location.protocol !== 'https:' || !practiceContext.desktop_listening ||
        !practiceContext.read_only || typeof owner?.owner !== 'string' || !owner.owner.trim() ||
        owner.stale || data.ok !== true || data.synced !== true ||
        !Number.isSafeInteger(attempt) || attempt < 1 || data.review_unavailable ||
        version !== rawTest.material_version || !/^[a-f0-9]{64}$/.test(version) ||
        !Array.isArray(sub?.results) || !sub.answers || typeof sub.answers !== 'object' || Array.isArray(sub.answers) ||
        sub.test_id !== rawTest.id || test.id !== rawTest.id || sub.task_id !== practiceContext.task_id ||
        test.sections.length !== 1 || rawTest.sections.length !== 1) return;
    const section = test.sections[0], initial = rawTest.sections[0];
    const path = '/practice/desktop/listening/' + sub.task_id + '/' + test.id + '/' + assignedSectionNumber;
    const source = path + '/audio/' + version;
    if (location.pathname !== path || section.section !== assignedSectionNumber ||
        initial.section !== section.section || initial.audio !== source || section.audio !== source ||
        !Array.isArray(section.transcript) || !Array.isArray(section.groups) || !Array.isArray(initial.groups)) return;

    const clips = new Map();
    for (const [id,link] of Object.entries(links)) {
      if (!link || typeof link !== 'object' || !/^[A-Za-z0-9_-]+$/.test(id)) continue;
      const result = scored(section,initial,sub,id);
      const clip = result && clipFor(link,section.transcript,result,String(attempt));
      if (clip) clips.set(id,clip);
    }
    bound = {clips,section,owner,ownerKey:owner.owner,path,version,source:location.origin + source};
  }

  function current(section, id, track) {
    const clip = bound?.clips.get(id);
    if (!clip || !practiceContext.desktop_listening || !practiceContext.read_only ||
        document.body.dataset.receipt !== clip.receipt ||
        !document.body.classList.contains('result-mode') || bound.owner !== window.PracticeAccount ||
        bound.owner.stale || bound.owner.owner !== bound.ownerKey || location.pathname !== bound.path ||
        bound.version !== test.material_version || bound.version !== rawTest.material_version ||
        section !== bound.section || section !== test.sections[activeSectionIndex] ||
        bound.source !== location.origin + section.audio || audio.error || !audio.readyState ||
        !Number.isFinite(audio.duration) || audio.duration < clip.end ||
        Math.abs(audio.duration - clip.expectedDuration) > .75) return null;
    if (track ? !track.same(bound.source) || track.timedOut() :
        audio.src !== bound.source || (audio.currentSrc && audio.currentSrc !== bound.source)) return null;
    return clip.rows.every((saved,i) => {
      const row = section.transcript?.[clip.index+i];
      return row?.en === saved.en && row.cn === saved.cn;
    }) ? clip : null;
  }

  window.addEventListener('pagehide',clear);
  window.DesktopListeningClips = {bind,clear,current};
})();
