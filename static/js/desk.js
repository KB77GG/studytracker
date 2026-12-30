(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const root = $('#content'), subject = document.body.dataset.subject;
  const today = document.body.dataset.today;
  const appWindow = document.body.hasAttribute('data-app-window');
  const desktop = location.pathname === '/practice/desktop/' && document.body.dataset.desktopHome === location.pathname;
  if (desktop) {
    // Do not request a snapshot or read drafts without the account and desktop renderers.
    if (!window.PracticeAccount?.owner || !window.PracticeResume?.standing || !window.PracticeDeskV2 ||
        !window.DesktopDesk || !window.DesktopTasks?.create) return;
    root.dataset.deskStarted = '';
    root.setAttribute('aria-busy', 'true');
    root.textContent = '加载中…';
  }
  const owner = PracticeAccount.owner;
  const params = new URLSearchParams(location.search);
  const html = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const icon = name => `<svg class="sp-icon" aria-hidden="true"><use href="/static/vendor/lucide/desk.svg#${name}"/></svg>`;
  const labels = {reading:'阅读', listening:'听力'};
  const part = (kind,n) => n ? (kind === 'reading' ? 'Passage ' : 'Section ') + n : '整套';
  const symbol = k => k === 'reading' ? 'BookOpen' : k === 'listening' ? 'Headphones' : 'Layers';
  const paper = (k,id,n) => `/${k}/test/${encodeURIComponent(id)}` + (n ? (k === 'reading' ? '?passage=' : '?section=') + n : '');
  const track = (url, returnPath) => {
    if (!url) return '#';
    const u = new URL(url,location.href);
    if (u.origin !== location.origin) return '#';
    u.searchParams.set('practice_return',returnPath || library?.returnPath(location.hash) || location.pathname + location.search + location.hash);
    u.searchParams.set('practice_source',subject ? subject+'_tests' : 'practice_library');
    return html(u.pathname + u.search + u.hash);
  };
  // Bound the initial snapshot for both app windows.
  const firstLoadLimit = appWindow && (desktop || location.pathname === '/practice/app/') && !subject ? 15000 : 0;
  const appView = firstLoadLimit && document.body.hasAttribute('data-desk-v2') && window.PracticeDeskV2;
  const library = appView && document.body.hasAttribute('data-library-v2') ? window.PracticeLibraryV2 : null;
  const reviewHub = appView && document.body.hasAttribute('data-review-v2') ? window.PracticeReviewV2 : null;
  const wordsHub = library && document.body.hasAttribute('data-words-v2') && window.PracticeTaskLists && window.PracticeWordsV2;
  let closeWords;
  let attempt = 0;
  const get = async (url, signal) => {
    const options = signal ? {cache:'no-store', signal} : {cache:'no-store'};
    if (appWindow && (desktop || location.pathname === '/practice/app/')) options.headers = {'X-Practice-Owner':owner};
    const response = await fetch(url, options);
    if (desktop && [401, 403, 426].includes(response.status)) PracticeAccount.leaveDesk();
    if (!response.ok) throw Error('load');
    return response.json();
  };
  const read = k => {try {return JSON.parse(localStorage.getItem(k)) || {};} catch {return {};}};
  let tasks, records, recent, mocks, books, history;
  function reference(url) {
    const u = new URL(url || '/', location.href);
    const [,kind,material] = u.pathname.match(/^\/(reading|listening)\/test\/([^/]+)$/) || [];
    return {kind, material, scope:Number(u.searchParams.get('passage') || u.searchParams.get('section') || 0)};
  }
  function draft(kind,material,task,scope,desktopTask=false,version) {
    const key = ['paper-v2',owner,kind,material,task || 'free',scope || 0].join(':');
    const active = read(key);
    if (!active.id || active.done) return null;
    const standing = desktopTask ? PracticeResume.standing(key,active,version) : 'open';
    if (standing === 'old') return null;
    const prefix = key+':'+active.id;
    const progress = read(prefix+':progress');
    const sized = progress.total && (!appView || (owner && Number.isSafeInteger(progress.total) && progress.total > 0));
    if (!sized && standing === 'open') return null;
    const rows = read(prefix+':answers');
    // Shared listening choices store several printed questions under one key.
    const shared = (desktopTask || (library && document.body.hasAttribute('data-listening-count-v2'))) &&
      kind === 'listening' && /^(ielts|jfdr)\d+_test\d+$/.test(material);
    const count = shared ? Object.entries(rows).reduce((sum, [ids, value]) => {
      const slots = ids.split(',').length;
      const answer = String(value ?? '').trim();
      const choices = slots === 1 ? Number(Boolean(answer)) : answer.split(',').filter(item => item.trim()).length;
      return sum + Math.min(slots, choices);
    }, 0) : Object.values(rows).filter(x=>String(x??'').trim()).length;
    if (appView && sized && count > progress.total) return null;
    return {...progress,count,kind,material,scope,redo:active.redo,unconfirmed:standing !== 'open'};
  }
  function heading(x) {
    const m = x.material?.match(/^ielts(\d+)_test(\d+)/);
    return m ? `剑雅 ${m[1]} · Test ${m[2]} · ${labels[x.kind]}` : x.title;
  }
  function renderTask(t) {
    const status = t.draft ? '进行中' : t.status === 'done' ? '已完成' : !t.can_start ? t.status_label : t.status === 'pending' ? '待开始' : t.status_label;
    const link = t.url && (t.can_start || t.status==='done');
    const state = t.draft ? 'active' : t.status === 'done' ? 'done' : '';
    return `<a class="practice-task" data-task-id="${t.id}" data-status="${html(t.status)}" ${link ? 'href="'+track(t.url)+'"' : 'aria-disabled="true"'}>
      <i>${icon(symbol(t.kind || (t.category.includes('听') ? 'listening' : '')))}</i>
      <span>${html(heading(t))}${t.scope ? ' <small>'+part(t.kind,t.scope)+'</small>' : ''}</span>
      <em class="${state}">${state==='done'?icon('Check'):''}${html(status)}${t.draft?" "+t.draft.count+"/"+t.draft.total:""}</em></a>`;
  }
  function rows(items) { return items.map(renderTask).join('') || '<p>暂无任务</p>'; }
  // Campus photography is independent of the selected task and its progress.
  const campuses = [
    ['cam', '剑桥 · 康河'],
    ['radcliffe', '牛津 · 拉德克利夫圆楼'],
    ['hoover', '斯坦福 · 胡佛塔'],
    ['kings', '剑桥 · 国王学院'],
  ];
  const campusKey = 'sage-campus:' + owner;
  const savedCampus = read(campusKey);
  let campusIndex = Math.max(0, campuses.findIndex(([id]) => id === savedCampus));
  function showCampus() {
    const frame = $('.sp-campus');
    const [id, label] = campuses[campusIndex];
    frame.dataset.campus = id;
    frame.querySelector('img').src = '/static/brand/campus/' + id + '.jpg';
    frame.querySelector('span').textContent = label;
  }
  function hero(next) {
    const current = next?.draft;
    const title = current?.title || (next && (next.scope ? labels[next.kind]+" "+part(next.kind,next.scope) : heading(next))) || '今天没有待办作业';
    const label = current ? '继续第 '+(current.number || current.count+1)+' 题' : next ? '开始练习' : '进入题库';
    return `<section class="sp-hero">
      ${appWindow ? '<img class="sp-app-mark" width="0" src="/static/brand/sagepath-mark.png" alt="">' : `<figure class="sp-campus">
        <img alt="">
        <figcaption>
          <span aria-live="polite" aria-atomic="true"></span>
          <button type="button" data-step="-1" aria-label="上一张校园照片">${icon('ChevronLeft')}</button>
          <button type="button" data-step="1" aria-label="下一张校园照片">${icon('ChevronRight')}</button>
        </figcaption>
      </figure>`}
      <div><strong>${current?'继续练习':next?'今日练习':'自主练习'}</strong>
      <h2>${html(title)}</h2>
      ${!current&&next?.scope?'<p>'+html(heading(next))+'</p>':''}
      ${current?`<p>${html(heading(next))} ${part(next.kind,next.scope)}${next.id?'':' · 自主练习'}</p>
      <div class="sp-meter"><progress value="${Number(current.count)}" max="${Number(current.total)}"></progress>已答 ${Number(current.count)} / ${Number(current.total)}</div>`:''}
      <a class="sp-btn primary" href="${next?track(next.url):'/reading/tests'}">${html(label)} ${icon('ArrowRight')}</a></div></section>`;
  }
  function freeDrafts() {
    const list=[];
    try {
      for (const key of Object.keys(localStorage)) {
        if (!key.startsWith('paper-v2:'+owner+':')) continue;
        const [, ,kind,id,task,unit,extra]=key.split(':');
        const n=Number(unit);
        if (task !== 'free' || extra || !labels[kind]) continue;
        if (appView && (!Object.keys(labels).includes(kind) || !id || !Number.isSafeInteger(n) || n < 0)) continue;
        const d=draft(kind,id,null,n);
        if (d && (d.redo || !result(kind,id,n))) list.push({...d,url:paper(kind,id,n),draft:d});
      }
    } catch { /* Storage unavailable. The server list still works. */ }
    return list;
  }
  function selection() {
    const available=tasks.filter(t=>t.can_start && t.status!=='done' && (desktop || t.url));
    const supported=t=>t.desktop_reading || t.desktop_listening || t.desktop_words;
    const current=available.filter(t=>t.draft && (!desktop || (supported(t) && (t.draft.count > 0 || t.draft.unconfirmed))))
      .sort((a,b)=>Number(Boolean(a.draft.unconfirmed))-Number(Boolean(b.draft.unconfirmed)) || b.draft.updated-a.draft.updated)[0];
    const running=mocks.find(r=>r.status==='in_progress' && (desktop || r.continue_url));
    const free=!desktop && (appView || (!running && !available.length)) ? freeDrafts().sort((a,b)=>b.updated-a.updated) : [];
    const assigned=desktop && (current || available.find(supported));
    const next=assigned || (running?{title:running.exam_name,url:running.continue_url}:current || available[0] || free[0]);
    return {available,current,next,running:assigned ? null : running,free};
  }
  function home() {
    const {available,current,next}=selection();
    const shown=[...new Set([current,...available,...tasks.filter(t=>t.date===today)].filter(Boolean))].slice(0,3);
    const wrong = Object.keys(labels).map(k => {
      const count = recent.filter(a=>a.kind===k).reduce((n,x)=>n+x.wrong,0);
      return `<a class="sp-wrong" href="#review-${k}">${icon(symbol(k))}${labels[k]}错题<span>${count} 道</span></a>`;
    }).join('');
    root.innerHTML=hero(next)+`<div class="sp-grid"><section id="practiceAssignedTasks"><h2>今日任务<a href="#tasks">查看全部</a></h2>${rows(shown)}</section>
      <section><h2>待复盘</h2>${wrong}<a class="go-review" href="#review">去复盘 ${icon('ArrowRight')}</a></section></div>
      <details id="practiceHistory"><summary>已完成任务</summary><div id="practiceHistoryTasks">${rows(tasks.filter(t=>t.status==='done'))}</div></details>`;
    if (appWindow) return;
    showCampus();
    $('.sp-campus').onclick = event => {
      const button = event.target.closest('button[data-step]');
      if (!button) return;
      campusIndex = (campusIndex + Number(button.dataset.step) + campuses.length) % campuses.length;
      showCampus();
      try { localStorage.setItem(campusKey, JSON.stringify(campuses[campusIndex][0])); }
      catch { /* The choice remains available for this page. */ }
    };
  }
  function panel(title,body) {
    root.innerHTML=`<section class="sp-panel"><h2>${title}<a href="${appWindow ? '/practice/app/' : '/practice'}">返回首页</a></h2>${body}</section>`;
  }
  function route() {
    closeWords?.();
    closeWords = null;
    const name = subject?'library':location.hash.slice(1).split('-')[0] || 'home';
    document.querySelectorAll('[data-route]').forEach(a=>a.classList.toggle('on',a.dataset.route===name || (a.dataset.route==='home' && ['tasks','practiceAssignedTasks'].includes(name))));
    if (subject) return catalog();
    const selected = appView && selection();
    const view = appView && appView({tasks,recent,records,history,today,selection:selected,track,html,icon,symbol,heading,part,readOnly:desktop,desktopWords:desktop && document.body.hasAttribute("data-desktop-words")});
    if (desktop) {
      root.innerHTML = view.home(mocks);
      view.mount?.(root, owner);
      return;
    }
    if (library?.route({root,get,selection:selected,recent,tasks,track,html,icon,part,paper})) return;
    if (name==='settings') return panel('设置',`<a href="/student/today">今日计划</a><a href="/practice?layout=classic">原练习中心</a><a href="${appWindow ? '/practice/app/logout' : '/logout'}">退出账号</a>`);
    if (name==='words') {
      if (wordsHub) {
        closeWords = wordsHub({root, tasks, owner, get, track, html, icon});
        return;
      }
      const page=Math.max(1,parseInt(location.hash.split('-')[1],10)||1);
      panel('词汇','<p>正在加载生词…</p>');
      const target=root.firstElementChild;
      get('/api/practice/saved-words?page='+page).then(data=>{
        if (!target.isConnected || PracticeAccount.stale) return;
        const review=data.review_enabled?'<a href="/practice/vocabulary/review">今日错词复习</a>':'';
        const list=data.words.map(w=>`<p><strong>${html(w.word)}</strong>　${html(w.meaning)}</p>`).join('');
        const prev=page>1?`<a href="#words-${page-1}">上一页</a>`:'';
        const next=data.more?`<a href="#words-${page+1}">下一页</a>`:'';
        panel('词汇',review+'<h3>我的生词</h3>'+(list||'<p>暂无生词，可在听读复盘中加入。</p>')+prev+next);
      }).catch(()=>{ if(target.isConnected) target.lastElementChild.textContent='暂时无法读取生词，请刷新重试。'; });
      return;
    }
    if (name==='mock') return panel('模考',mocks.map(m=>`<a href="${track(m.continue_url||m.detail_url)}">${html(m.exam_name)} · ${m.continue_url?'继续模考':'查看复盘'}</a>`).join('')||
      `<p>暂无雅思模考场次</p><a href="${library?.catalogLink?.(track, 'mock') || '/toefl/mock'}">托福模考</a>`);
    if (name==='tasks') return panel('全部任务',tasks.map(t=>`<small>${html(t.date)}　${html(t.source_label)}　${html(t.note)}</small>${renderTask(t)}`).join('')+'<a href="/student/today">查看今日计划</a>');
    if (name==='review') {
      if (reviewHub) return reviewHub({root,records,history,track,html,icon,symbol,part,library});
      // A suspended pilot or failed module may leave a bookmarked 2E filter.
      // Show the complete legacy list rather than treating the query as a subject.
      const kind=appWindow && /^#review-(?:all|reading|listening)\?/.test(location.hash)
        ? null : location.hash.split('-')[1];
      const list=records.filter(a=>!kind || (a.kind===kind && a.wrong));
      const items=list.map(a=>`<a href="${track(a.url+(kind?'&filter=wrong':''))}">${html(heading(a))} ${part(a.kind,a.scope)} · 第 ${a.number} 次 <span>${a.date}　答对 ${a.correct} / ${a.total}　错题 ${a.wrong}</span></a>`);
      if (!kind) for (const record of history) if (!record.url.includes('history_attempt')) items.push(`<a href="${track(record.url)}">${html(record.title)} · ${html(record.date)}</a>`);
      return panel('练习复盘',(kind?'<a href="#review">全部记录</a>':'')+(items.join('')||'<p>暂无对应记录</p>'));
    }
    if (view) root.innerHTML=view.home();
    else home();
  }
  function result(k,id,n) {return recent.find(a=>a.kind===k && a.material===id && +a.scope===+n);}
  function normalize(value) {
    return String(value).toLowerCase().replace(/cambridge(?: ielts)?|剑桥雅思|剑雅?|ielts/g,'c').replace(/test/g,'t')
      .replace(/passage/g,'p').replace(/section/g,'s').replace(/[^\p{L}\d]/gu,'');
  }
  function catalog() {
    const input=$('#search');
    $('a[data-kind='+subject+']').classList.add('on');
    let selected=books.find(b=>b.id===params.get('book')) || books.find(b=>b.book===10) || books[0];
    let number=Number(params.get('test')||1);
    input.value=params.get('q')||'';
    function row(book,test,unit,showName=false) {
      const id=test.id,n=unit.number;
      const task=tasks.find(t=>t.material===id && t.scope===+n && t.can_start && t.status!=='done');
      const r=task?null:result(subject,id,n);
      const d=task?task.draft:draft(subject,id,null,n);
      const link=task?.url || (d && (!r || d.redo) ? paper(subject,id,n) : r?.url || paper(subject,id,n));
      const active=d && (!r || d.redo || task);
      const title=unit.title || part(subject,n);
      return `<div class="sp-unit"><div><span>${showName?html(book.label)+' · Test '+test.test+' · ':''}${part(subject,n)}</span>
        <h3>${html(title.length>9 && title===title.toUpperCase()?title[0]+title.slice(1).toLowerCase():title)}</h3>
        <small>${unit.total} 题</small></div><span>${active?d.count+' / '+unit.total:r?'答对 '+r.correct+' / '+r.total:'未开始'}</span>
        <a class="sp-btn ${active?'primary':''}" href="${track(link)}">${active?'继续':r?'复盘':'开始'}</a></div>`;
    }
    function render() {
      const query=normalize(input.value);
      if (!selected) {root.innerHTML='<p>本学科暂无材料</p>';return;}
      const test=selected.tests.find(t=>t.test===number)||selected.tests[0];
      params.set('book',selected.id);params.set('test',test.test);
      if (query) params.set('q',input.value); else params.delete('q');
      window.history.replaceState(null,'','?'+params);
      const list=books.map(b=>`<button data-book="${html(b.id)}" class="${b===selected?'on':''}">${icon('BookOpen')}${html(b.label)}</button>`).join('');
      let detail='';
      if (query) {
        const matches=[];
        for (const b of books) for (const t of b.tests) for (const u of t.units) {
          const key=normalize(b.label+' Test '+t.test+' '+part(subject,u.number));
          if ([key, key.slice(1), normalize(u.title), normalize(u.types)].some(v=>v.includes(query)))
            matches.push([b,t,u]);
        }
        detail=`<h2>搜索结果 <button class="sp-btn" data-clear>清空</button></h2>` + (matches.map(args=>row(...args,true)).join('')||'<p>未找到匹配的篇名或题号</p>');
      } else {
        const tabs=selected.tests.map(t=>`<button data-test="${t.test}" class="${t===test?'on':''}">Test ${t.test}</button>`).join('');
        detail=`<h2>${html(selected.label)} <a class="sp-btn" href="${track(paper(subject,test.id,0))}">整套练习</a></h2>
          <div class="sp-tests">${tabs}</div>${test.units.map(u=>row(selected,test,u)).join('')||'<p>材料暂不可用，请联系老师。</p>'}`;
      }
      root.innerHTML=`<section class="sp-book"><div class="sp-shelf"><h3>剑雅真题</h3><div>${list}</div>
        <details><summary>更多来源</summary><a href="/${subject}/jijing">机经</a><a href="/practice/sprint/${subject}">七天热榜</a>
        ${subject==='listening'?'<a href="/practices">精听</a>':'<a href="/reading/tests?layout=classic">精读目录</a>'}<a href="/toefl/mock">托福</a></details>
        </div><div class="sp-list">${detail}</div></section>`;
      const active=$('[data-book].on');
      if(active){
        const shelf=active.parentElement;
        if(shelf.scrollWidth>shelf.clientWidth)shelf.scrollLeft=active.offsetLeft-shelf.clientWidth/2+active.offsetWidth/2;
        else shelf.scrollTop = active.offsetTop - active.offsetHeight*3;
      }
    }
    input.oninput=render;
    root.onclick=e=>{
      const btn=e.target.closest('button');if(!btn)return;
      if(btn.dataset.book){selected=books.find(b=>b.id===btn.dataset.book);number=1;}
      if(btn.dataset.test)number=+btn.dataset.test;
      input.value='';render();
      if(btn.dataset.book) $('[data-book].on').focus({preventScroll:true});
      if(btn.dataset.test) $('[data-test].on').focus({preventScroll:true});
    };
    document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();input.focus();input.select();}});
    render();
  }
  async function init(id, signal) {
    const [queue,archive,exam,catalogData,older,me]=await Promise.all([
      get('/api/practice/tasks',signal),get('/api/practice/recent',signal),get('/api/practice/mock-exams',signal),
      subject?get('/api/practice/library/'+subject):null,get('/api/practice/history?limit=10',signal),
      desktop || id>1?get('/api/practice/identity',signal):null
    ]);
    if (PracticeAccount.stale || id!==attempt || (desktop && signal?.aborted)) return;
    // A retry happens later than the page: if the session now belongs to someone else, re-enter.
    if (desktop && (me?.ok !== true || typeof me.owner_key !== 'string' || !me.owner_key.trim()))
      throw Error('identity_unavailable');
    if (me && me.owner_key!==owner) return PracticeAccount.leaveDesk?.();
    if (desktop) for (const item of document.querySelectorAll('[data-desk-private]')) item.hidden = false;
    records=archive.records;
    const seen=new Set();
    recent=records.filter(r=>{const k=r.kind+':'+r.material+':'+r.scope;if(seen.has(k))return false;seen.add(k);return true;});
    mocks=exam.sessions || [];
    history=older.records;
    tasks=Object.values(queue.groups).flat().map(t=>{
      const assigned=desktop && (t.desktop_reading || t.desktop_listening);
      const ref=assigned
        ? {kind:t.desktop_reading?'reading':'listening',material:assigned.material,scope:assigned.scope}
        : reference(t.url);
      const saved=t.can_start && ref.kind && draft(ref.kind,ref.material,t.id,ref.scope,desktop,assigned?.version);
      const kept=desktop && !saved?.count && !saved?.unconfirmed ? null : saved;
      // Without a draft which the paper would restore, it opens empty: a new start, whatever was begun.
      const status=assigned && !kept && t.status==='in_progress' ? 'pending' : t.status;
      return {...t,...ref,status,draft:kept};
    });
    books=catalogData?.books.map(b=>({...b,id:(b.series||'cambridge')+'-'+b.book,label:b.label || '剑雅 '+b.book})).sort((a,b)=>a.series===b.series?b.book-a.book:0);
    route();root.setAttribute('aria-busy','false');
    root.dispatchEvent(new Event('desk-ready'));
    if (desktop && id > 1 && document.activeElement === document.body)
      root.querySelector('#heroGo, #taskSearch, a[href]')?.focus();
    addEventListener('hashchange',route);
  }
  function unavailable(retry) {
    root.innerHTML='<p>未能加载练习记录</p><button class="sp-btn">重试</button>';
    const button = root.querySelector('button');
    button.onclick = retry;
    if (desktop) {
      root.querySelector('p').setAttribute('role', 'alert');
      root.setAttribute('aria-busy', 'false');
    }
    root.dispatchEvent(new Event('desk-unavailable'));
    if (desktop && document.activeElement === document.body) button.focus();
  }
  // App entry: a first load that never answers is given up after a bounded wait, then retried in
  // place on request. Read-only; nothing is resent or queued, and a late reply is ignored.
  function load() {
    const id=++attempt, controller=new AbortController();
    let timer;
    const limit=new Promise((_,fail)=>{timer=setTimeout(()=>{controller.abort();fail(Error('load'));},firstLoadLimit);});
    Promise.race([init(id,controller.signal),limit]).catch(()=>{
      controller.abort();
      if (id!==attempt || PracticeAccount.stale) return;
      unavailable(function(){
        if (this.disabled) return;
        this.disabled=true;
        root.setAttribute('aria-busy','true');root.textContent='加载中…';
        load();
      });
    }).finally(()=>clearTimeout(timer));
  }
  if (firstLoadLimit) load();
  else init(++attempt).catch(()=>unavailable(()=>location.reload()));
})();
