(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const desk = el('desk'), root = el('content'), host = window.SageHost, session = window.SageResume;
  const sheet = 'style,link[rel="stylesheet"]';
  const first = document.querySelector('meta[name="desk-styles"]');
  const last = document.querySelector('meta[name="route-styles"]');
  const before = (node,other) => !!(node.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING);
  if (!first || !last) return;
  const styles = [...document.head.querySelectorAll(sheet)];
  const reader = styles.filter(s=>before(s,first)).slice(-12);
  const original = styles.filter(s=>before(first,s) && before(s,last));
  // A failed same-origin link can still have a CSSStyleSheet with no rules.
  function loaded(node) {
    try { return node.sheet.cssRules.length>0; } catch { return false; }
  }
  if (reader.length!==12 || original.length!==7 || ![...reader,...original].every(loaded) ||
      getComputedStyle(desk).getPropertyValue('--routes-ready').trim()!=='yes') return;

  function surface(name) {
    const active = name==='desk';
    el('rail').lang=el('appbar').lang='zh-CN';
    for (const node of reader) node.sheet.disabled = active;
    for (const node of original) node.sheet.disabled = !active;
    document.title = active ? '学习桌 · Sage Path' : name==='paper' ? '阅读作业 · Sage Path' :
      document.documentElement.lang==='en' ? 'Sage Path · Reading Study' : '逐句精读 · Sage Path';
    document.body.dataset.surface = name;
    const warning=el('record-care');
    if (active) el('deskReading').after(warning);
    else if (warning.parentNode===desk) el('gate').before(warning);
    desk.hidden = !active;
    el('paper').hidden = name!=='paper';
    el('routeWait').hidden = name!=='wait';
  }
  surface('reader');
  if (![host,session,window.DesktopDesk,window.DesktopTasks,window.DesktopRecords,
    window.PracticeResume?.standing,window.PracticeDeskV2,el('menuBtn').onclick,
    window.SageShelf,window.SageMarks,window.SageContexts,window.SageNotes,window.SageCare,
    window.SageTaskdesk,window.SageTaskResume,window.SageTaskReview,window.SageRetain].every(Boolean)) return;
  const masked = () => window.SageDeskEntry.shielded();
  const valid = (stamp) => generation===stamp && session.active();
  const positive = n => Number.isSafeInteger(n) && n>0;
  let generation = 0, board, landing, stop, pulse, arm, reload, opening;
  const drafts = new Map();
  const actions = el('accountActions').content; // The rail detaches its template on first use.
  let selected, sequence=0;

  function captions() {
    surface('reader');
    el('chooseSample').textContent = document.documentElement.lang==='en' ?
      'The study desk is in Chinese. Open independent reading for the English edition.' :
      '在学习桌选独立精读、答题或查看已交作业。这里不会交卷。';
  }

  function identify(name) {
    const title = desk.querySelector('h1');
    title.title = title.textContent = name ? '你好，'+name : '学习桌';
    el('who').setAttribute('aria-label',name ? '当前学生，'+name : '当前学生');
    el('who').querySelector('b').textContent = name;
    el('who').querySelector('.avatar').textContent = name.slice(-1);
    const details = actions.querySelectorAll('.student-info');
    details[0].querySelector('b').textContent = name;
    details[1].textContent = '本机演练 · 只展示样例作业和回执。试选不会交卷，退出账号即清除试选。';
  }

  function clearPaper() {
    landing = null;
    el('paperOwner').textContent = '';
    el('paperContent').replaceChildren();
  }

  function retire(holdDrafts=false) {
    generation++;
    clearTimeout(pulse);
    stop?.();
    board = stop = opening = null;
    if (!holdDrafts) drafts.clear();
    clearPaper();
    host.forget();
    root.replaceChildren();
    root.dispatchEvent(new Event('desk-unavailable'));
    document.querySelectorAll('[data-desk-private]').forEach(node=>node.hidden=true);
    el('whoMenu').replaceChildren();
    el('whoMenu').hidden = true;
    el('who').setAttribute('aria-expanded','false');
    el('railTip').textContent = '';
    el('rail').querySelector('.rail-body').scrollTop = 0;
    identify('');
  }

  function reset(active,failed) {
    generation++;
    clearTimeout(pulse);
    clearPaper();
    el('deskReading').hidden = true;
    surface('reader');
    if (!active) {
      selected=null;
      el('routeMessage').textContent='';
    }
    if (!active || failed || opening) retire();
    if (!el('scrim').hidden) el('railToggle').click();
  }

  function wait(text, retry=false) {
    surface('wait');
    el('routeMessage').textContent = text;
    el('routeRetry').hidden = !retry;
    if (retry) el('routeRetry').focus({preventScroll:true});
    scrollTo(0,0);
  }

  function failed(stamp,error) {
    if (!valid(stamp)) return;
    surface('wait');
    el('deskReading').hidden=true;
    for (const key of ['deskResume','deskTaskResume']) {
      const button=el(key), fresh=button.cloneNode(false);
      fresh.hidden=true;
      button.replaceWith(fresh);
    }
    const temporary=error?.status===503 || error?.name==='TimeoutError' || error?.name==='AbortError';
    const lost=!temporary && drafts.size>0;
    el('deskFree').onclick=el('deskTasks').onclick=null;
    retire(temporary);
    wait(temporary ? '学习桌暂时无法核对。重新核对后，可继续同一份作业的试选。' :
      '学习桌信息已变化或暂时无法核对。'+(lost?'本次试选已清除。':'')+'请重新打开。',true);
  }

  async function check(binding) {
    const answer = await session.request('/routes/check',binding);
    if (answer.ok!==true || answer.owner!==binding.owner || answer.revision!==binding.revision)
      throw Error('Invalid confirmation');
  }

  // A first-load check can straddle a suspension when the desk has not
  // mounted yet. Recheck after that boundary before exposing this response.
  async function confirmView(binding, stamp) {
    while (valid(stamp)) {
      const turn=SageDeskEntry.turn();
      try { await check(binding); }
      catch (error) { if (turn===SageDeskEntry.turn()) throw error; }
      if (turn===SageDeskEntry.turn()) return;
    }
  }

  // D5.42 performs its own live check, including on the desk and in the trial.
  // Require both checks before removing its full-page shield.
  async function verify() {
    if (!board || document.body.dataset.surface==='reader') return;
    const stamp=generation, current=landing || board;
    const turn=SageDeskEntry.turn(), request=++sequence;
    try { await check(current.binding); }
    catch (error) {
      // A later foreground check or a new pause supersedes both a previous
      // wake and the idle timer, even if they checked the very same paper.
      if (valid(stamp) && turn===SageDeskEntry.turn() && request===sequence &&
          current===(landing || board)) failed(stamp,error);
    }
  }

  function monitor(stamp) {
    clearTimeout(pulse);
    pulse = setTimeout(async () => {
      if (!valid(stamp)) return;
      if (!masked()) await verify();
      if (valid(stamp)) monitor(stamp);
    },1200);
  }

  function validate(snapshot) {
    const {owner, revision, name, api} = snapshot;
    const sample = selected;
    if (!sample || el('student').textContent!==el('login'+sample.toUpperCase()).textContent)
      throw Error('Account unavailable');
    const lang = document.documentElement.lang==='en' ? 'en' : 'zh';
    const identity = api['/api/practice/identity'];
    if (owner!=='demo-'+sample+'-'+lang || name!==(sample==='a'?'学员甲':'学员乙') ||
        !revision || typeof revision!=='string' || identity?.ok!==true || identity.owner_key!==owner ||
        !Array.isArray(api['/api/practice/mock-exams']?.sessions) ||
        api['/api/practice/mock-exams'].sessions.length!==0) throw Error('Desk unavailable');
    const groups=api['/api/practice/tasks'].groups;
    if (Object.keys(groups).length!==1 || Object.keys(api).length!==5) throw Error('Unexpected data');
    const rows = groups.today, records = api['/api/practice/recent'].records;
    if (!Array.isArray(rows) || !Array.isArray(records) ||
        !Array.isArray(api['/api/practice/history?limit=10'].records)) throw Error('Incomplete desk');
    const list=new Map(), details=new Map(), receipts=new Set(), binding={owner,revision};
    for (const row of rows) {
      const {id,status,desktop_reading:p}=row, review=status==='done';
      if (!positive(id) || list.has(id) || !positive(p?.version) || row.desktop_listening ||
          typeof row.title!=='string' || !row.title.trim() || row.category!=='阅读' || p.score_only ||
          row.date!==document.body.dataset.today ||
          row.desktop_words || !['pending','done'].includes(status) || row.can_start!==!review ||
          !/^ielts[1-9][0-9]?_test[1-4]_reading$/.test(p.material) || ![1,2,3].includes(p.scope))
        throw Error('Invalid assignment');
      if (review) {
        const hits=records.filter(r=>r.id===p.attempt);
        const r=hits[0];
        if (!positive(p.attempt) || receipts.has(p.attempt) || hits.length!==1 || r.task!==id ||
            r.kind!=='reading' || r.scope!==p.scope || r.material!==p.material ||
            r.correct!==p.correct || r.total!==p.total || r.wrong!==p.total-p.correct ||
            r.title!==row.title || r.date!==row.date || !positive(p.round)) throw Error('Unmatched receipt');
        receipts.add(p.attempt);
      } else if (['attempt','correct','total','round'].some(key=>key in p)) throw Error('Unexpected receipt');
      details.set(id,{title:row.title,correct:p.correct,round:p.round});
      const path='/practice/desktop/reading/'+id+'/'+p.material+'/'+p.scope;
      list.set(id,{...binding,id,path,version:p.version,mode:review?'review':'answer',attempt:p.attempt??null});
    }
    const history=api['/api/practice/history?limit=10'].records;
    if (records.length!==receipts.size || history.length!==receipts.size ||
        new Set(history.map(r=>r.id)).size!==history.length) throw Error('History unavailable');
    for (const record of history) {
      const original=records.find(r=>r.id===record.id);
      if (!original || ['task','kind','material','scope','correct','total','wrong','title','date']
        .some(k=>record[k]!==original[k]) || record.total!==1 || ![0,1].includes(record.correct))
        throw Error('History changed');
    }
    return {binding,list,name,history,details};
  }

  function sameBinding(left,right) {
    return left && right && Object.keys(left).length===Object.keys(right).length &&
      Object.keys(left).every(k=>right[k]===left[k]);
  }

  function updateDraft(id) {
    const text=drafts.has(id)?'继续试答':'开始答题';
    const go=el('heroGo');
    if (go && +go.dataset.taskId===id) go.textContent=text;
    root.querySelector('#taskResults a[data-task-id="'+id+'"] .badge').textContent=text;
  }

  function decorate() {
    // The existing task review screen already owns #reviewTitle.
    const title=root.querySelector('#reviewTitle');
    title.id='ledgerTitle';
    el('deskReviews').setAttribute('aria-labelledby',title.id);
    title.textContent='学习记录 · 查看原作答';
    el('tasksTitle').textContent='作业答题';
    const recent=[...el('recent').querySelectorAll('.recent-entry')];
    const sorted=[...board.history].sort((a,b)=>b.date.localeCompare(a.date));
    recent.forEach((item,i)=>{
      const record=sorted[i];
      const name='作业 #'+record.task, result='答对 '+record.correct+' / '+record.total;
      item.title=name+' · '+record.title+' · '+result;
      item.querySelector('b').textContent=name;
      item.querySelector('small').textContent=result;
    });
    const go=el('heroGo');
    if (go) {
      go.querySelector('svg')?.remove();
      go.textContent='开始答题';
      root.querySelector('.kicker').textContent='本机试答 · 不交卷';
      const meta=root.querySelector('.sp-hero .meta');
      meta.title=meta.textContent='合成样题 · 作业 #'+go.dataset.taskId;
    }
    for (const row of root.querySelectorAll('#taskResults a[data-task-id]')) {
      const meta=row.querySelector('.tt small');
      meta.title=meta.textContent='合成样题 · 作业 #'+row.dataset.taskId;
      if (row.dataset.status==='pending') updateDraft(+row.dataset.taskId);
    }
    for (const row of root.querySelectorAll('a[data-task-id]')) {
      row.draggable=false;
      const b=board.list.get(+row.dataset.taskId);
      if (b?.mode==='review') {
        const label=row.querySelector('.review-go,.badge');
        label.textContent=label.classList.contains('review-go')?'精读复盘 · 原作答':'已交卷 · 看原作答';
      }
    }
  }

  async function present(reveal) {
    const stamp=++generation;
    wait('正在核对学习桌…');
    const ready = () => {
      if (!valid(stamp)) return;
      opening=null;
      identify(board.name);
      el('deskReading').hidden=false;
      surface('desk');
      reveal();
      monitor(stamp);
    };
    try {
      if (board) {
        await confirmView(board.binding,stamp);
        return ready();
      }
      const snapshot=await session.request('/routes/snapshot');
      if (!valid(stamp)) return;
      const next=validate(snapshot);
      await confirmView(next.binding,stamp);
      if (!valid(stamp)) return;
      // Keep a trial through a transient outage only after rechecking the
      // complete login, snapshot, task, path, mode, version and receipt.
      for (const [id,draft] of drafts) {
        if (!sameBinding(draft.binding,next.list.get(id))) drafts.delete(id);
      }
      board=next;
      opening=() => {
        try { decorate(); ready(); } catch (error) { failed(stamp,error); }
      };
      stop=host.launch(snapshot,()=>failed(stamp));
    } catch (error) { failed(stamp,error); }
  }

  function node(tag,text,id) {
    const item=document.createElement(tag);
    if (id) item.id=id;
    item.textContent=text;
    return item;
  }

  function drawPaper(reply,source) {
    const b=source.binding, review=b.mode==='review';
    const {answer,correct,round,choices,passage,question,title,binding}=reply;
    const index=n=>Number.isInteger(n) && n>=0 && n<choices.length;
    const details=board.details.get(b.id);
    if (!sameBinding(b,binding) || title!==details.title ||
        ![passage,question].every(v=>typeof v==='string' && v.trim()) ||
        !Array.isArray(choices) || choices.length!==3 || !choices.every(v=>typeof v==='string' && v) ||
        (review ? round!==details.round || !index(answer) || !index(correct) ||
          Number(answer===correct)!==details.correct :
          [answer,correct,round].some(v=>v!==undefined))) throw Error('Invalid paper');
    const body=el('paperContent');
    const heading=node('h1',title,'paperHeading'), quote=node('blockquote',passage);
    heading.lang=quote.lang='en';
    const meta='作业 #'+b.id+(review?' · 第 '+round+' 次提交 · 回执 #'+b.attempt:' · 本机试答');
    body.replaceChildren(node('p',meta),heading,quote);
    const prompt=node('h2',question);
    prompt.lang='en';
    body.append(prompt);
    const option=i=>String.fromCharCode(65+i)+'  '+choices[i];
    if (review) {
      body.append(node('h3','精读复盘 · 查看原作答'),
        node('p','我的答案　'+option(answer),'myAnswer'),node('p','正确答案　'+option(correct),'correctAnswer'),
        node('p','原句中的 only one hand 表示这座钟只有一根指针。'));
    } else {
      const group=document.createElement('fieldset'), note=node('p','','draftNote');
      note.setAttribute('role','status');
      const explain=()=> { note.textContent=drafts.has(b.id)?'试选已暂存，退出账号后清除。':'只在本次登录中试选，不会交卷。'; };
      group.append(node('legend','选一个答案'));
      choices.forEach((_,i)=>{
        const input=document.createElement('input'),label=document.createElement('label');
        input.type='radio';
        input.name='trial';
        input.value=i;
        input.checked=drafts.get(b.id)?.choice===i;
        input.onchange=()=>{
          if (landing!==source || masked() || !input.checked) return;
          drafts.set(b.id,{choice:i,binding:b});
          updateDraft(b.id);
          explain();
        };
        label.append(input,node('span',option(i)));
        group.append(label);
      });
      explain();
      body.append(group,note);
    }
    el('paperOwner').textContent=board.name;
    surface('paper');
    scrollTo(0,0);
    el('paperBack').focus({preventScroll:true});
  }

  async function launch(button) {
    const stamp=++generation;
    const binding=board.list.get(Number(button.dataset.taskId));
    try {
      const path=button.getAttribute('href'), saved=host.take(path);
      if (!saved || !binding || binding.path!==path || binding.id!==saved.id ||
          binding.owner!==saved.owner || binding.attempt!==saved.attempt ||
          saved.review!==!!button.closest('#deskReviews') || (saved.review && binding.mode!=='review'))
        throw Error('Route changed');
      landing={binding,button,view:SageShelf.viewport(button)};
      arm();
      wait('正在核对这份作业…');
      const reply=await session.request('/routes/paper',binding);
      if (!valid(stamp)) return;
      await confirmView(binding,stamp);
      if (!valid(stamp)) return;
      drawPaper(reply,landing);
      monitor(stamp);
    } catch (error) { failed(stamp,error); }
  }

  function back() {
    if (!landing) return false;
    if (masked()) return true;
    const {button,view}=landing;
    const stamp=++generation;
    clearPaper();
    wait('正在核对学习桌…');
    confirmView(board.binding,stamp).then(()=>{
      if (!valid(stamp)) return;
      surface('desk');
      SageShelf.restore(button,view);
      monitor(stamp);
    }).catch(error=>failed(stamp,error));
    return true;
  }

  function mount(armHistory,reopen) {
    for (const key of ['a','b']) {
      const button=el('login'+key.toUpperCase());
      button.addEventListener('click',()=>{ if (!session.active() && !button.disabled) selected=key; });
    }
    arm=armHistory;
    reload=reopen;
    const logout=()=>el('logout').click();
    el('routeRetry').onclick=()=>{ if (el('routeRetry').hidden) return; el('routeRetry').hidden=true; reload(); };
    el('routeLogout').onclick=el('paperLogout').onclick=logout;
    el('paperBack').onclick=back;
    root.addEventListener('desk-ready',()=>opening?.());
    root.addEventListener('desk-unavailable',()=>{ if (opening) failed(generation); });
    const link=event=>event.target.closest('#desk a, #rail a');
    document.addEventListener('click', event=>{
      const button=link(event);
      if (!button) return;
      const allowed=board && !desk.hidden && !masked() && !opening && !landing;
      if (allowed && button.matches('a[data-task-id]') && event.detail<2) return host.forget();
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!allowed) return;
      if (button.getAttribute('href')==='/practice/desktop/logout') return logout();
      if (button.getAttribute('href')==='/practice/desktop/') {
        if (!el('scrim').hidden) el('railToggle').click();
        desk.focus({preventScroll:true});
        scrollTo(0,0);
      }
    },true);
    // Let DesktopTasks write the exact note first, then consume it synchronously.
    document.addEventListener('click',event=>{
      const button=link(event);
      if (!button || !button.matches('a[data-task-id]')) return;
      event.preventDefault();
      launch(button);
    });
    for (const name of ['auxclick','contextmenu','dragstart']) {
      document.addEventListener(name,event=>{ if (link(event)) event.preventDefault(); },true);
    }
  }
  window.SageRoutes={captions,mount,present,reset,back,verify};
})();
