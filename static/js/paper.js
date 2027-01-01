// The existing paper owns rendering, answers, drafts, grading, media and navigation.
// These controls sit outside the scrolling content and use the same live state.
(() => {
  'use strict';
  if (typeof module === 'object' && module.exports) {
    module.exports = {reviewModel, initialReviewFilter, textEvidence};
    return;
  }
  const read = document.currentScript.dataset.subject === 'reading';
  // Keep group scores available if the separate listening controls fail to load.
  const desktopPaper = document.body.hasAttribute('data-desktop-reading') || document.body.hasAttribute('data-desktop-listening');
  const reviewEnabled = document.body.hasAttribute('data-review-v2');
  const groupedListening = !read && (reviewEnabled || document.body.hasAttribute('data-listening-v2'));
  const material = read ? testData : test;
  const $ = selector => document.querySelector(selector);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const icon = id => `<svg aria-hidden="true" class="sp-icon"><use href="/static/vendor/lucide/desk.svg#${id}"/></svg>`;
  const esc = value => escapeHtml(String(value ?? ''));
  const idOf = q => String(q.id || q.number);
  const reviewing = () => document.body.classList.contains('result-mode');
  const key = `sage:${PracticeAccount.owner}:${read?'reading':'listening'}:${material.id}`;
  const prefs = name => {try{return localStorage.getItem(key+name);}catch{return null;}};
  const store = (name,value) => {try{localStorage.setItem(key+name,value);return true;}catch{return false;}};
  const activeUnit = () => read ? passageForQuestion(currentQuestionId) || material.passages[0] : test.sections[activeSectionIndex];
  const chips = () => $$('#questionNav button');
  const button = (id,label,symbol) => `<button id="${id}" title="${label}" aria-label="${label}">${icon(symbol)}</button>`;
  const mount = (id,markup) => {
    const box=document.createElement('div');
    box.id=id;box.innerHTML=markup;document.body.append(box);
    return box;
  };
  const move = (target,...selectors) => selectors.forEach(s=>{if ($(s)) $(target).append($(s));});
  const top=mount('spTop',`<div id="spBrand"></div><h1></h1><div id="spGrade"></div>
    <div id="spTimer">${icon('Clock')}<span>已用</span></div>
    <div id="spTools">${read?button('spPause','暂停练习','Pause'):''}
    <button id="spSize" aria-label="切换字号" title="切换字号">Aa</button>${button('spExpand','全屏','Maximize')}</div>`);
  move('#spBrand','[data-practice-back]');
  const back=$('[data-practice-back]');
  back.setAttribute('aria-label',back.textContent.trim());
  back.innerHTML=icon('ChevronLeft');
  $('#spBrand').insertAdjacentHTML('beforeend','<img alt="Sage Path" src="/static/brand/sagepath-mark.png">');
  move('#spTimer','#timerValue');
  move('#spTop','#submitBtn');
  $('#submitBtn').textContent='交卷';
  const submit=$('#submitBtn');
  let confirmed=false;
  submit.addEventListener('click',event=>{
    if(confirmed || reviewing())return;
    const empty=chips().filter(c=>!c.classList.contains('is-filled'));
    if(!empty.length)return;
    event.preventDefault();event.stopImmediatePropagation();
    if(!read)audio.pause();
    const dialog=document.createElement('dialog');
    dialog.className='sp-dialog';dialog.id='spCheck';
    dialog.innerHTML=`<h2>还有 ${empty.length} 题未答</h2><p>${esc(top.querySelector('h1').textContent)}</p>
      <div>${empty.map((c,i)=>`<button data-index="${i}">${esc(c.textContent.trim())}</button>`).join('')}</div>
      <span><button autofocus>返回检查</button><button id="spConfirm">确认交卷</button></span>`;
    document.body.append(dialog);
    dialog.onclick=e=>{
      const btn=e.target.closest('button');
      if(!btn)return;
      dialog.close();
      if(btn.id==='spConfirm'){
        confirmed=true;
        try{submit.click();}finally{confirmed=false;}
      } else empty[btn.dataset.index || 0].click();
    };
    dialog.onclose=()=>dialog.remove();
    dialog.showModal();
  },true);
  const bottom=mount('spBottom','<span id="spProgress"></span><span id="spPosition"></span>');
  move('#spProgress',read?'#scoreSummary':'.practice-bottom-score__count');
  move('#spBottom','#questionNav','#toggleQuestionFlag','#previousQuestion','#nextQuestion');
  $('#nextQuestion').insertAdjacentHTML('beforeend', icon('ArrowRight'));
  const flag=$('#toggleQuestionFlag');
  flag.setAttribute('aria-label','标记当前题'); flag.title='标记当前题';
  const tools=mount('spActions','');
  flag.innerHTML=icon('Bookmark');
  move('#spActions','[data-practice-save-status]','[data-practice-save-retry]','#readingStudyMode');
  move('#spBottom','#resetBtn');
  const panel=mount('spReview','');
  if(read) $('.layout').append(panel);
  else $('#practiceView .layout').append(panel);
  document.body.classList.add('sp-focus');
  if ((read?testData.passages:test.sections).length>1) document.body.classList.add('sp-multi');
  if(!read) player();
  const sizes=[1,1.15,1.3,.9];
  let size=Number(prefs(':size'))||0;
  function applySize(){document.body.style.setProperty('--sp-scale',sizes[size]||1);}
  applySize();
  $('#spSize').onclick=()=>{size=(size+1)%sizes.length;store(':size',size);applySize();locate($('.sp-active'));};
  if (desktopPaper) $('#spExpand').remove();
  else $('#spExpand').onclick=async()=>{
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
      else document.body.classList.toggle('sp-compact');
    } catch {document.body.classList.toggle('sp-compact');}
  };
  if (!desktopPaper) document.addEventListener('fullscreenchange',()=>{$('#spExpand').innerHTML=icon(document.fullscreenElement?'Minimize':'Maximize');});
  if(read) $('#spPause').onclick=()=>{
    const dialog=document.createElement('dialog');
    dialog.className='sp-dialog';
    dialog.innerHTML='<h2>练习已暂停</h2><button>继续练习</button>';
    document.body.append(dialog);paperResume.pause(true);dialog.showModal();
    dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.onclose=()=>{paperResume.pause(false);dialog.remove();};
  };
  function player(){
    const box=mount('spPlayer',`${button('spPlay','播放','Play')}<time>00:00</time>
      <input type="range" min="0" max="1" step=".1" value="0" aria-label="播放进度">
      <time>--:--</time>${button('spMute','静音','Volume2')}
      <input type="range" min="0" max="1" value="1" step=".01" aria-label="音量">`);
    const [seek,vol]=box.querySelectorAll('input'), [now,end]=box.querySelectorAll('time');
    const play=$('#spPlay'), mute=$('#spMute');
    // Replacing the SVG on every timeupdate can flash in the iPad player.
    const volumeIcon=document.body.hasAttribute('data-listening-v2') && mute.querySelector('use');
    let source;
    function waveform(){
      const section=test.sections[activeSectionIndex];
      if(source===section.audio)return;
      source=section.audio;
      const peaks=section.waveform;
      seek.classList.toggle('sp-wave',!!peaks?.length);
      if(!peaks?.length)return;
      const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+peaks.length*8+' 40" preserveAspectRatio="none">'+peaks.map((p,i)=>'<rect x="'+(i*8)+'" y="'+(20-p/2)+'" width="4.6" height="'+p+'" rx="2.3"/>').join('')+'</svg>';
      seek.style.setProperty('--wave','url("data:image/svg+xml,'+encodeURIComponent(svg)+'")');
    }
    const clock=n=>formatClock(n).padStart(5,'0');
    const paint=slider=>slider.style.setProperty('--played',100*slider.value/slider.max+'%');
    function refresh(){
      waveform();
      const duration=Number.isFinite(audio.duration)?audio.duration:0;
      seek.max=duration||1;seek.value=audio.currentTime;seek.disabled=!duration;
      now.textContent=clock(audio.currentTime);end.textContent=duration?clock(duration):'--:--';
      const output=window.SagePaper?.tabletVolume;
      vol.value=output?(output.muted?0:output.level):(audio.muted?0:audio.volume);
      paint(vol);paint(seek);
      const label=audio.error?'重新加载':audio.paused?'播放':'暂停';
      if(play.title!==label){play.title=label;play.setAttribute('aria-label',label);
        play.innerHTML=icon(audio.error?'RotateCcw':audio.paused?'Play':'Pause');}
      box.classList.toggle('failed',!!audio.error);
      const speaker=+vol.value?'Volume2':'VolumeX';
      if(volumeIcon){
        const href='/static/vendor/lucide/desk.svg#'+speaker;
        if(volumeIcon.getAttribute('href')!==href)volumeIcon.setAttribute('href',href);
      }else mute.innerHTML=icon(speaker);
    }
    play.onclick=async()=>{
      if(!audio.paused){audio.pause();return;}
      if(audio.error)audio.load();
      try{await audio.play();}catch{refresh();$('#audioGuidanceStatus').textContent='音频加载失败，请重试';}
    };
    mute.onclick=()=>{audio.muted=!audio.muted;};
    seek.oninput=()=>{audio.currentTime=+seek.value;paint(seek);};
    vol.oninput=()=>{audio.muted=false;audio.volume=+vol.value;paint(vol);};
    ['timeupdate','volumechange','loadedmetadata','play','pause','error','emptied','durationchange'].forEach(e=>audio.addEventListener(e,refresh));
    move('#spPlayer','#audioGuidanceStatus');
    refresh();
  }
  function locate(target){
    if(!target || reviewing())return;
    const group=target.closest('.group');
    const scroller=read?$('#questionPanel'):$('#sectionsRoot');
    const offset=node=>node.getBoundingClientRect().top-scroller.getBoundingClientRect().top;
    if(group && target.getBoundingClientRect().bottom-group.getBoundingClientRect().top < scroller.clientHeight-28){
      scroller.scrollTop+=offset(group)-(read?32:0);
    } else scroller.scrollTop+=offset(target)-scroller.clientHeight*.32;
  }
  // The software keyboard can shrink only the visual viewport. Keep the actual
  // focused field between the pinned controls after split view, zoom or rotation.
  let focusFrame, focusSettle;
  function keepFieldVisible(event){
    if(event){
      clearTimeout(focusSettle);
      focusSettle=setTimeout(keepFieldVisible,260);
    }
    cancelAnimationFrame(focusFrame);
    focusFrame=requestAnimationFrame(()=>{
      const field=document.activeElement;
      if(reviewing()||!field?.matches('#questionPanel input,#sectionsRoot input,#questionPanel textarea'))return;
      const scroller=field.closest('#questionPanel,#sectionsRoot');
      const box=scroller.getBoundingClientRect(),rect=field.getBoundingClientRect();
      const vv=window.visualViewport;
      const high=Math.max(box.top,vv?.offsetTop||0);
      const low=Math.min(box.bottom,vv?vv.offsetTop+vv.height:innerHeight);
      if(low<=high||!rect.height)return;
      if(rect.top<high+6||rect.bottom>low-6){
        scroller.scrollBy({top:(rect.top+rect.bottom-high-low)/2,behavior:'instant'});
      }
    });
  }
  window.visualViewport?.addEventListener('resize',keepFieldVisible);
  window.visualViewport?.addEventListener('scroll',keepFieldVisible);
  addEventListener('resize',keepFieldVisible);
  document.addEventListener('focusin',keepFieldVisible);
  document.addEventListener('input',keepFieldVisible);
  function decorate(){
    for(const desc of $$('.group>.desc:not([data-sp])')){
      desc.dataset.sp='1';
      const text=desc.innerText.trim();
      const match=text.match(/^(Questions?\s+\d+(?:\s*[-–]\s*\d+)?)([\s\S]*)/i);
      if(match)desc.innerHTML=`<strong>${esc(match[1].replace(/ *- */,'–'))}</strong>${esc(match[2].trim()).replace(/\b(ONE WORD ONLY|NO MORE THAN [A-Z ]+ WORDS)\b/g,'<b>$1</b>')}`;
    }
    if(!read) {
      for(const row of $$('.practice-form__line, .practice-form__content')){
        if(row.dataset.enhanced)continue;
        row.dataset.enhanced='1';
        const node=row.firstChild;
        const match=node?.nodeType===3 && node.textContent.match(/^\s*([^:：]{1,40})[:：]\s*/);
        if(match){
          const label=document.createElement('span');label.className='sp-label';
          label.textContent=match[1];node.textContent=node.textContent.slice(match[0].length);
          node.before(label);
        }
        for(const field of row.querySelectorAll('input.answer-unit')){
          if(field.closest('.sp-blank'))continue;
          const wrapper=document.createElement('label');wrapper.className='sp-blank';
          const num=document.createElement('span');num.textContent=field.dataset.q;
          field.placeholder='';field.before(wrapper);wrapper.append(num,field);
        }
      }
      return;
    }
    const article=$('#passagePanel');
    if(!article.querySelector('.sp-kicker')){
      article.insertAdjacentHTML('afterbegin',`<div class="sp-kicker">READING PASSAGE ${esc(activeUnit().passage)}</div>`);
    }
    for(const row of $$('#questionPanel .question-row:not([data-sp])')){
      row.dataset.sp='1';
      const number=row.querySelector('.question-no');
      if(number)number.textContent=row.dataset.questionNumber;
      const mark=document.createElement('button');
      mark.type='button';mark.className='sp-mark';mark.innerHTML=icon('Bookmark');
      mark.setAttribute('aria-label','标记第 '+row.dataset.questionNumber+' 题');
      mark.onclick=()=>{currentQuestionId=row.dataset.questionId;toggleCurrentQuestionFlag();};
      row.append(mark);
    }
    for(const row of $$('#questionPanel .question-row')){
      row.classList.toggle('sp-active',row.dataset.questionId===String(currentQuestionId));
      row.querySelector('.sp-mark')?.setAttribute('aria-pressed',String(flaggedQuestions.has(row.dataset.questionId)));
    }
  }
  // A request for a specific paper filter wins. Only a saved attempt opened
  // from the desk's 需复盘 list gets a suggested first category.
  function initialReviewFilter(params, items) {
    if(params.has('filter'))return params.get('filter')==='wrong'?'wrong':'all';
    const back=params.get('practice_return')||'';
    const [route,query]=back.split('?');
    if(!params.get('history_attempt') || !/^\/practice\/app\/#review-(all|listening|reading)$/.test(route) ||
        new URLSearchParams(query).get('needs')!=='1')return 'all';
    return ['wrong','partial','blank'].find(mode=>items.some(item=>item.state===mode))||'all';
  }
  let filter=reviewEnabled?null:pageParams.get('filter')==='wrong'?'wrong':'all';
  // Each question in a shared set refers to the same result row. Keep every
  // question addressable, but count and navigate partial credit once per row.
  function reviewModel(items, selected) {
    const groups = new Map();
    for (const item of items) {
      if (item.state !== 'partial') continue;
      const {row} = item;
      if (!groups.has(row)) {
        groups.set(row, {lead: item, numbers: [], points: row.awarded + '/' + row.marks + ' 分'});
      }
      groups.get(row).numbers.push(item.q.number);
    }
    if (!groups.size) return null;
    const rows = [...groups.values()];
    const current = groups.get(selected.row);
    const note = rows.map(({numbers, points}) => {
      const sequential = numbers.every((n, i) => Number(n) === Number(numbers[0]) + i);
      const range = numbers.length > 1 && sequential
        ? numbers[0] + '–' + numbers[numbers.length - 1] : numbers.join('、');
      return '第 ' + range + (numbers.length > 1 ? ' 题共用一组' : ' 题') + '，得 ' + points;
    }).join('。');
    return {leads: rows.map(group => group.lead), currentLead: current?.lead, points: current?.points, note};
  }

  let previous='',frame,restoreMode;
  const status=q=>{
    const row=(read?serverResult?.results:latestResults)?.find(r=>resultIds(r).includes(idOf(q)));
    const value=read && (!desktopPaper || row?.value == null) ? answers[idOf(q)] : row?.value;
    const state=!String(value??'').trim()?'blank':row?.correct||row?.status==='correct'?'right':row?.status==='partial'?'partial':'wrong';
    return {q,row,value,state};
  };
  const matches=(item,mode)=>mode==='all'||(mode==='marked'?flaggedQuestions.has(idOf(item.q)):mode==='saved'?!!prefs(':bookmark:'+idOf(item.q)):mode===item.state);
  let releaseStudy;
  function clearStudy(){
    releaseStudy?.();
    releaseStudy=undefined;
  }
  if(reviewEnabled){
    window.addEventListener('pagehide',clearStudy);
    window.addEventListener('pageshow',e=>{if(e.persisted){previous='';refresh();}});
  }
  function review(){
    clearStudy();
    const items=allQuestions().map(status);
    const selected=items.find(x=>idOf(x.q)===String(currentQuestionId)) || items[0];
    if(!selected)return;
    filter=filter??initialReviewFilter(pageParams,items);
    const {q,row,value,state}=selected;
    const id=idOf(q), group=activeUnit().groups.find(g=>g.questions?.some(x=>idOf(x)===id));
    const count=mode=>items.filter(x=>matches(x,mode)).length;
    const wrong=count('wrong'),blank=count('blank'),partial=count('partial');
    const score=read ? serverResult?.correct : latestResults?.reduce((n,r)=>n+Number(r.awarded||0),0);
    const credit=groupedListening ? reviewModel(items, selected) : null;
    $('#spGrade').innerHTML=`<span>${credit?'得分':'答对'} <b>${score??count('right')}</b> / ${items.length}</span><span>错题 <b>${wrong}</b></span>${blank?'<span>未答 '+blank+'</span>':''}`;
    if(desktopPaper && document.body.dataset.receipt) {
      const receipt=document.createElement('span');
      receipt.textContent='已收卷 · 回执 #' + document.body.dataset.receipt;
      $('#spGrade').append(receipt);
    }
    const byGroup=credit && filter==='partial';
    const filtered=byGroup?credit.leads:items.filter(x=>matches(x,filter));
    const index=filtered.indexOf(byGroup?credit.currentLead:selected);
    if(index<0&&filtered.length){jump(filtered[0]);return;}
    const label={all:'全部',wrong:'错题',blank:'未答',marked:'标记',saved:'收藏',partial:credit?'部分得分':'部分正确'};
    const modes=['all','wrong',...(blank?['blank']:[]),...(partial?['partial']:[]),...(count('marked')?['marked']:[]),...(!desktopPaper && count('saved')?['saved']:[])];
    $('#spPosition').textContent=byGroup?`第 ${index+1} / ${filtered.length} 组`:label[filter]+' '+(index+1)+' / '+filtered.length;
    const next=$('#nextQuestion');
    const finish=desktopPaper && index+1>=filtered.length;
    next.innerHTML=(finish?'返回学习桌':byGroup?'下一组':filter==='wrong'?'下一道错题':'下一题')+' '+icon('ArrowRight');
    next.disabled=!finish && filtered.length<2;
    next.dataset.next=!finish && filtered.length>1?idOf(filtered[(index+1)%filtered.length].q):'';
    if (desktopPaper) next.toggleAttribute('data-review-exit',finish);
    const tally=m=>credit && m==='partial'?credit.leads.length+' 组':count(m);
    const actions=modes.map(m=>`<button type="button" data-mode="${m}" class="${filter===m?'on':''}">${label[m]} ${tally(m)}</button>`).join('');
    const note=credit?`<p class="lv-partial-note">${esc(credit.note)}</p>`:'';
    const good=state==='right';
    const solve=row?.answer || q.answer || '';
    const title=q.title || group?.title || group?.question_title || group?.desc || '';
    const sentencePicker=reviewEnabled && window.SageReviewWords &&
      (read ? window.SageReadingReview : window.SageListeningPairs);
    const word=desktopPaper || sentencePicker ? null : (String(solve).match(/\b[a-zA-Z][a-zA-Z'-]{2,}\b/) || String(title).match(/\b[a-zA-Z]{5,}\b/)||[])[0];
    const mark=':bookmark:'+id;
    const bank=(q.options?.length?q.options:group?.collect_option?.list)||[];
    const answer=choice=>bank.map(o=>String(o.key||o.title)===String(choice)?(o.text||o.content):null).find(Boolean);
    const option=choice=>esc(choice)+(answer(choice)?' · '+esc(answer(choice)):'');
    const css=good?'right':state;
    const previousNote = panel.querySelector('#spNotes .answer-note');
    if (previousNote?.anchor?.isConnected) previousNote.anchor.replaceWith(previousNote);
    panel.innerHTML=`<nav>${actions}</nav>${note}`+(filtered.length?`<div class="sp-card">
      <h2>第 ${esc(q.number)} 题 <button id="spBookmark" aria-pressed="${!!prefs(mark)}">${icon('Bookmark')}<span>${prefs(mark)?'已收藏':'收藏'}</span></button></h2>
      <p class="sp-prompt">${esc(title)}</p>
      <div class="sp-answers"><div class="${css}">我的答案<strong>${value && !(desktopPaper && state==='blank')?option(value):'未作答'}</strong>${credit?.points?'本组得 '+esc(credit.points):icon(good?'Check':state==='blank'?'PenLine':'X')}</div>
      <div class="right">正确答案<strong>${option(solve)}</strong>${icon('Check')}</div></div>
      ${reviewEnabled?'<div id="spEvidence"></div>':''}<h3>答案解析</h3><div class="sp-analysis">${esc(q.analysis||q.explanation||'本题暂无解析')}</div>
      ${word?`<div class="sp-word"><strong>${esc(word)}</strong><button id="spWord">${icon('Plus')}加入生词</button></div>`:''}
      ${reviewEnabled?'':'<div id="spEvidence"></div>'}<div id="spNotes"></div></div>`:`<p>没有${label[filter]}${blank&&filter==='wrong'?'，另有 '+blank+' 题未答':''}</p>`);
    panel.scrollTop=0;
    panel.querySelectorAll('[data-mode]').forEach(b=>{
      if (desktopPaper) {
        b.setAttribute('aria-pressed',String(filter===b.dataset.mode));
        // A filter change can jump to a question and defer repaint by one frame.
        if (restoreMode===b.dataset.mode) {
          b.focus({preventScroll:true});
          if (document.activeElement===b) {
            b.dataset.restoredFocus='';
            b.onblur=()=>delete b.dataset.restoredFocus;
          }
        }
      }
      b.onclick=event=>{
        if (desktopPaper && event.detail===0 && document.activeElement===b) restoreMode=b.dataset.mode;
        filter=b.dataset.mode;
        previous='';
        refresh();
      };
    });
    restoreMode=undefined;
    if(!filtered.length)return;
    if (desktopPaper) $('#spBookmark').remove();
    else $('#spBookmark').onclick=e=>{
      const pressed=e.currentTarget.getAttribute('aria-pressed')!=='true';
      if(!store(mark,pressed?'1':''))return;
      e.currentTarget.setAttribute('aria-pressed',String(pressed));
      if(filter==='saved'&&!count('saved'))filter='all';
      previous='';refresh();
    };
    if(word)$('#spWord').onclick=async e=>{
      const btn=e.currentTarget;btn.disabled=true;
      try{
        const r=await fetch('/api/practice/save-word',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
          word,source_kind:read?'reading_test':'listening_test',source_ref:material.id
        })});
        if(!(await r.json()).ok)throw Error();
        btn.textContent='已加入生词';
      }catch{btn.disabled=false;btn.textContent='重试加入';}
    };
    const reading=read && reviewEnabled ? window.SageReadingReview?.buildReading(q,activeUnit()) : null;
    const paragraph=evidence(q,reading);
    if(reviewEnabled && !PracticeAccount.stale){
      const box=$('#spEvidence');
      // Reuse the authorized receipt and a single audio element. Never fetch
      // another paper or create a new attempt to fill missing evidence.
      const addWords=(target,line)=>window.SageReviewWords?.mount(target,line,read?'reading':'listening',material.id);
      if(read){
        releaseStudy=window.SageReadingReview?.mount({box,q,row,addWords,group,passage:activeUnit(),paragraph,reading});
      }else{
        releaseStudy=listenTools(box,q,group,row,addWords);
      }
    }
    if(!read){
      const note=document.getElementById('note_box_'+id)?.closest('.answer-note');
      if(note){
        note.anchor=document.createComment('review note');
        note.before(note.anchor);
        $('#spNotes').append(note);
      }
    }
  }
  // A verified quote can be located without loading the MP3 or clip player.
  // Ignore repeated sentences rather than guessing which occurrence was intended.
  function textEvidence(q,section){
    const review=q.audio_review;
    if(!review?.available || !review.timeline_fingerprint ||
        review.timeline_fingerprint!==section.audio_timeline?.fingerprint ||
        !Array.isArray(review.evidence))return [];
    const quotes=new Set(review.evidence.map(item=>item?.text?.trim()).filter(Boolean));
    const lines=(section.transcript||[]).map(line=>line.en?.trim());
    return lines.flatMap((text,i)=>quotes.has(text) && lines.indexOf(text)===lines.lastIndexOf(text)?[i]:[]);
  }
  function listenTools(box,q,group,row,addWords){
    const section=activeUnit(), sectionIndex=activeSectionIndex;
    const pairs=window.SageListeningPairs?.mount({
      box,q,group,lines:(section.transcript||[]).map(r=>r.en),material:material.id,addWords,
      onOpen:()=>{listeningClipPlayer?.cancel?.();audio.pause();}
    });
    const options={box,q,row,addWords,section,sectionIndex,audio,player:listeningClipPlayer,
      material:material.id,source:material.source};
    const helper=document.body.hasAttribute('data-cambridge-review') ? window.SageListeningReview : null;
    const sound=document.createElement('button');
    sound.type='button';
    const events=new AbortController();
    let listening;
    function sync(){
      sound.hidden=!!audio.error;
      if(sound.hidden)return;
      const timed=listeningClipPlayer && helper?.resolve?.(options)?.sentences?.length &&
        questionAudioWindow(q).available;
      sound.innerHTML=icon('Play')+(timed?'播放定位片段':'播放完整 Section');
      sound.onclick=()=>timed?playQuestionAudio(idOf(q),sectionIndex):playCompleteSection(sectionIndex);
    }
    box.append(sound);
    for(const type of ['error','loadedmetadata','durationchange']){
      audio.addEventListener(type,sync,{signal:events.signal});
    }
    sync();
    if(helper?.resolve)listening=helper.mount?.(options);
    if(document.body.hasAttribute('data-cambridge-review')){
      const rows=$$('#transcriptPanel .transcript-row');
      const references=textEvidence(q,section);
      for(const i of references)rows[i]?.classList.add('sp-quote');
      rows[references[0]]?.scrollIntoView({block:'center'});
    }
    return ()=>{events.abort();pairs?.();listening?.();sound.remove();};
  }
  function evidence(q,reading){
    const box=$('#spEvidence');
    if(!read){
      renderTranscript(activeUnit());
      if(reviewEnabled)return;
      const clip=questionAudioWindow(q);
      box.innerHTML=`<button>${icon('Play')}${clip.available?'播放答案句':'播放完整 Section'}</button>`;
      box.firstElementChild.onclick=()=>playQuestionAudio(idOf(q),activeSectionIndex);
      const row=$$('#transcriptPanel [data-start]').find(el=>Number(el.dataset.start)>=clip.start-.1);
      if(clip.available&&row)row.scrollIntoView({block:'center'});
      return;
    }
    for(const m of $$('#passagePanel mark.sp-proof'))m.replaceWith(...m.childNodes);
    $$('.sp-match').forEach(node=>node.classList.remove('sp-match'));
    const source=reading ? {sentence:reading.rows[reading.evidence[0]]?.refs[0]?.quote} : q.central_sentences?.[0];
    if(!source?.sentence)return;
    const matches=$$('#passagePanel .paragraph').filter(node=>node.textContent.includes(source.sentence));
    const paragraph=matches[0];
    if(reviewEnabled && matches.length!==1)return;
    if(!paragraph)return;
    const offset=paragraph.textContent.indexOf(source.sentence);
    if(reviewEnabled && offset!==paragraph.textContent.lastIndexOf(source.sentence))return;
    const walker=document.createTreeWalker(paragraph,NodeFilter.SHOW_TEXT);
    const parts=[];let pos=0;
    while(walker.nextNode()){
      const node=walker.currentNode, end=pos+node.length;
      if(end>offset && pos<offset+source.sentence.length)parts.push([node,Math.max(0,offset-pos),Math.min(node.length,offset+source.sentence.length-pos)]);
      pos=end;
    }
    for(const [node,a,b] of parts){
      const range=document.createRange();
      range.setStart(node,a);range.setEnd(node,b);
      const mark=document.createElement('mark');mark.className='sp-proof';range.surroundContents(mark);
    }
    paragraph.classList.add('sp-match');paragraph.dataset.spNumber=q.number;
    box.innerHTML='<button>定位原句</button>';
    const show=()=>paragraph.querySelector('mark.sp-proof')?.scrollIntoView({block:'center',behavior:'instant'});
    box.firstChild.onclick=()=>{document.body.dataset.readingPane='article';show();};
    requestAnimationFrame(()=>requestAnimationFrame(show));
    return paragraph;
  }
  function jump(item){
    currentQuestionId=idOf(item.q);
    if(read)goToQuestion(currentQuestionId);else openReviewCard(currentQuestionId,false,!reviewEnabled);
    previous='';refresh();
  }
  $('#nextQuestion').addEventListener('click',e=>{
    if(!reviewing())return;
    e.stopImmediatePropagation();
    if(desktopPaper && e.currentTarget.hasAttribute('data-review-exit')){
      back.click();
      return;
    }
    const q=allQuestions().find(x=>idOf(x)===e.currentTarget.dataset.next);
    if(q)jump({q});
  },true);
  $('#questionNav').addEventListener('click',e=>{
    const chip=e.target.closest('button');if(!chip||!reviewing())return;
    const q=allQuestions().find(x=>idOf(x)===(chip.dataset.id||chip.dataset.questionNav));
    if(q&&!matches(status(q),filter))filter='all';
    previous='';
  },true);
  function paint(){
    if (!desktopPaper || !flag.querySelector("svg")) flag.innerHTML=icon("Bookmark");
    decorate();
    const unit=activeUnit();
    const m=material.id.match(/^ielts(\d+)_test(\d+)/);
    const name=m?'剑雅 '+m[1]+'  /  Test '+m[2]:material.title;
    const label=(read?'阅读':'听力')+(reviewing()?'复盘':read?' Passage '+unit.passage:' Section '+unit.section);
    top.querySelector('h1').textContent=name+'  /  '+label;
    const chip=$('#questionNav .is-current');
    if(chip){
      const nav=$('#questionNav'),dx=chip.getBoundingClientRect().left-nav.getBoundingClientRect().left;
      if(dx<0 || dx+chip.offsetWidth>nav.clientWidth)nav.scrollLeft+=dx-nav.clientWidth/2;
    }
    if(reviewing()&&previous!==String(currentQuestionId)){
      previous=String(currentQuestionId);review();
    }
  }
  function refresh(){cancelAnimationFrame(frame);frame=requestAnimationFrame(paint);}
  window.SagePaper={refresh,locate};
  paint();
})();
