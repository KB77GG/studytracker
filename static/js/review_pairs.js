// Work from the currently released paper. No audio coordinates, scoring or storage.
(() => {
  'use strict';
  const words = text => [...text.matchAll(/[a-zA-Z0-9]+(?:[’'-][a-zA-Z0-9]+)*/g)];
  const normalize = value => value.trim().replace(/’/g,"'").replace(/\s+/g,' ').toLowerCase();

  // Only a unique English quotation repeated in the explanation is a hint.
  // It points to a line to read, never to a presumed matching expression.
  function quotedLine(lines, analysis) {
    const quotes = analysis.match(/[a-z0-9][a-z0-9 \n\r“”’'"(),:;!?.\-]{16,}/gi) || [];
    for (const quote of quotes) {
      const tokens = words(quote);
      if (tokens.length < 5) continue;
      const last = tokens[tokens.length - 1];
      const full = normalize(quote.slice(0, last.index + last[0].length));
      const hits = lines.filter(line => normalize(line).includes(full));
      if (hits.length === 1) return hits[0];
    }
    return null;
  }

  function range(text, first, last) {
    const tokens = words(text);
    const a = tokens[Math.min(first, last)], b = tokens[Math.max(first, last)];
    return a && b ? text.slice(a.index, b.index + b[0].length) : '';
  }

  function verdict(cue, phrase, pair) {
    if (!cue || !phrase) return 'incomplete';
    if (normalize(cue) === normalize(phrase)) return 'same';
    if (!pair) return 'manual';
    return normalize(pair.cue) === normalize(cue) && normalize(pair.phrase) === normalize(phrase)
      ? 'match' : 'compare';
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = {range, verdict, quotedLine};
    return;
  }
  const make = (tag, value, className) => {
    const node = document.createElement(tag);
    if (value) node.textContent = value;
    if (className) node.className = className;
    return node;
  };
  function open(options, model) {
    const {q, lines, addWords} = options;
    const dialog = make('dialog', '', 'sp-pairs');
    dialog.setAttribute('aria-labelledby','pairsTitle');
    dialog.innerHTML = '<header><div><h2 id="pairsTitle">找同义替换</h2><span data-pair="number"></span></div>' +
      '<button type="button" data-pair="close" autofocus>返回原题</button></header>' +
      '<div class="pp-guide"><span data-pair="instruction"></span><button data-pair="hint">定位参考句</button></div>' +
      '<div class="pp-main"><section class="pp-left"><h3>题干与选项</h3><div class="pp-prompt" lang="en"></div>' +
      '<h3>我的对应</h3><div class="pp-choice" aria-live="polite"><small>题目表达</small><strong data-pair="cue"></strong>' +
      '<small>原文表达</small><strong data-pair="phrase"></strong></div>' +
      '<div class="pp-feedback" role="status" hidden></div></section>' +
      '<section class="pp-right"><div class="pp-search"><h3>录音原文</h3>' +
      '<input data-pair="search" type="search" aria-label="搜索原文" autocomplete="off" placeholder="搜索原文"></div>' +
      '<div class="pp-lines" tabindex="0" aria-label="录音原文，选择词语" lang="en"></div></section></div>' +
      '<footer><button type="button" data-pair="clear">重选</button>' +
      '<button type="button" data-pair="next">下一组</button>' +
      '<button type="button" data-pair="check">核对表达</button></footer>';
    const $ = key => dialog.querySelector('[data-pair="'+key+'"]');
    const feedback = dialog.querySelector('.pp-feedback');
    const list = dialog.querySelector('.pp-lines');
    const stem = dialog.querySelector('.pp-prompt');
    const analysis = typeof q.analysis === 'string' ? q.analysis.trim() : '';
    const {prompt,pairs} = model;
    const custom = !words(prompt).length;
    const manualHint = pairs.length ? null : quotedLine(lines,analysis);
    const selected = {cue:null, phrase:null};
    const desktop = document.body.hasAttribute('data-desktop-listening')
      ? window.DesktopReview?.listening(dialog, selected, feedback) : null;
    let index = 0;
    function update() {
      $('cue').textContent = selected.cue?.value || (custom?'输入题目关键词':'点选题目中的表达');
      $('phrase').textContent = selected.phrase?.value || '点选原文中的表达';
      for (const key of ['cue','phrase']) $(key).classList.toggle('pp-placeholder',!selected[key]);
      feedback.hidden = true;
      feedback.textContent = '';
      $('check').textContent = pairs.length ? '核对表达' : analysis ? '对照解析' : '自主核对';
      desktop?.progress();
      $('clear').disabled = !selected.cue && !selected.phrase;
    }
    function paint(key, item) {
      const old = selected[key];
      old?.line?.querySelectorAll('.pp-picked').forEach(el => el.classList.remove('pp-picked'));
      selected[key] = item;
      if(item?.line) for(const button of item.line.querySelectorAll('button')){
        const i = +button.dataset.word;
        if(i >= Math.min(item.a,item.b) && i <= Math.max(item.a,item.b)) button.classList.add('pp-picked');
      }
      update();
    }
    // One tap chooses a word. The second picks the other end in either direction.
    function row(text, key, initial) {
      const line = make('p');
      let offset = 0;
      const tokens = words(text);
      for(const [i, token] of tokens.entries()){
        line.append(text.slice(offset,token.index));
        const word = make('button',token[0]);
        word.type = 'button';
        word.dataset.word = i;
        word.tabIndex = i===0 && initial ? 0 : -1;
        line.append(word);
        offset = token.index + token[0].length;
      }
      line.append(text.slice(offset));
      line.onclick = e => {
        const word = e.target.closest('[data-word]');
        if(!word)return;
        const b = +word.dataset.word, prev = selected[key];
        const a = prev?.line===line && !prev.complete ? prev.a : b;
        paint(key,{line,a,b,complete:a!==b,value:range(text,a,b)});
      };
      return line;
    }
    const transcripts = lines.map((text,i)=>row(text,'phrase',i===0));
    list.append(...transcripts);
    for(const area of [list,stem]){
      area.onkeydown = e => {
        if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)) return;
        const visible = [...area.querySelectorAll('p:not([hidden]) button')];
        const current = visible.indexOf(document.activeElement);
        if(current<0)return;
        e.preventDefault();
        const next = visible[current+(['ArrowRight','ArrowDown'].includes(e.key)?1:-1)];
        if(next){ visible[current].tabIndex=-1; next.tabIndex=0; next.focus(); }
      };
    }
    const empty = make('p','没有匹配的原文，换个词试试。','pp-empty');
    empty.hidden=true;
    list.append(empty);
    function search() {
      const term=normalize($('search').value);
      let tab=false;
      transcripts.forEach((node,i)=>{
        node.hidden=!normalize(lines[i]).includes(term);
        node.classList.remove('pp-hint');
        for(const word of node.querySelectorAll('button')){
          word.tabIndex=!node.hidden&&!tab?0:-1;
          if(!node.hidden)tab=true;
        }
      });
      empty.hidden=transcripts.some(el=>!el.hidden);
      list.scrollTop=0;
      desktop?.results(transcripts, term);
    }
    function locate(line) {
      $('search').value='';
      search();
      const node = transcripts[lines.indexOf(line)];
      if(!node)return;
      node.classList.add('pp-hint');
      desktop?.locate(node);
      node.scrollIntoView({block:'center',behavior:'instant'});
    }
    function reset(){
      const pair = pairs[index];
      $('number').textContent = '第 '+q.number+' 题 · '+(pair?(pairs.length===1?'参考练习':'第 '+(index+1)+' / '+pairs.length+' 组'):'自主对照');
      $('instruction').textContent = (pair?'找出下方标记词在录音中的另一种说法。':'从题目和原文中各选一处意思相近的表达。')+
        '点一下选单词，依次点首尾选短语。';
      if(custom) $('instruction').textContent='输入本题关键词，再从原文中点选对应表达。依次点首尾可选短语。';
      $('hint').hidden = !pair&&!manualHint;
      $('hint').textContent = pair?'定位参考句':'定位解析引句';
      $('next').hidden = pairs.length < 2;
      $('search').value='';
      search();
      stem.textContent = '';
      stem.append(...prompt.split('\n').filter(Boolean).map((text,i)=>row(text,'cue',i===0)));
      if(custom){
        const field = make('input');
        field.dataset.pair='keyword';
        field.autocomplete='off';
        field.maxLength=128;
        field.placeholder='输入题图或表格中的关键词';
        field.setAttribute('aria-label','自填题目关键词');
        field.oninput=()=>paint('cue',field.value.trim()?{value:field.value.trim()}:null);
        stem.textContent = '';
        stem.append(field);
      }
      paint('phrase',null);
      paint('cue',null);
      if(pair){
        for(const line of stem.children){
          const pos=line.textContent.indexOf(pair.cue);
          if(pos<0)continue;
          const tokens=words(line.textContent);
          const a=tokens.findIndex(t=>t.index>=pos);
          const b=tokens.filter(t=>t.index<pos+pair.cue.length).length-1;
          if(a>=0 && b>=a)paint('cue',{line,a,b,complete:true,value:pair.cue});
          break;
        }
      }
      dialog.querySelector('.pp-left').scrollTop=0;
      dialog.querySelector('.pp-main').scrollTop=0;
    }
    function compare(){
      const pair=pairs[index];
      const cue=selected.cue?.value, phrase=selected.phrase?.value;
      const result=verdict(cue,phrase,pair);
      feedback.hidden=false;
      feedback.textContent = '';
      const labels={
        incomplete:'先在题目和原文各选一处表达。',
        same:'两边是同一个表达。试试找出意思相近、用词不同的说法。',
        manual:'请根据上下文自行判断两种说法是否表达了同一层意思。',
        compare:'你选择的表达与参考不同，可以结合语境再比较。',
        match:'找到了，这组表达与本题解析一致。'
      };
      feedback.append(make('b',labels[result]));
      if(result!=='incomplete' && result!=='same'){
        if(pair){
          feedback.append(make('p','参考对应','pp-label'),make('strong',pair.cue+' → '+pair.phrase));
          feedback.append(make('p',pair.line,'pp-source'));
        }
        if(analysis){
          const more=make('details');
          more.append(make('summary','本题解析'),make('p',analysis));
          more.open=!pair;
          feedback.append(more);
        } else feedback.append(make('p','这道题暂无文字解析。'));
        addWords?.(feedback,phrase);
      }
      if (desktop) desktop.compare(result);
      else feedback.scrollIntoView({block:'nearest'});
    }
    $('search').oninput=search;
    $('hint').onclick=()=>locate(pairs[index]?.line||manualHint);
    $('clear').onclick=()=>{if(custom)$('keyword').value='';paint('cue',null);paint('phrase',null);desktop?.restart();};
    $('next').onclick=()=>{index=(index+1)%pairs.length;reset();desktop?.restart();};
    $('check').onclick=compare;
    $('close').onclick=()=>dialog.close();
    const dispose=()=>{if(dialog.open)dialog.close();dialog.remove();};
    dialog.addEventListener('close',()=>{
      dispose();
      if (desktop && options.entry?.isConnected && !document.querySelector('dialog[open]'))
        options.entry.focus();
    },{once:true});
    document.body.append(dialog);
    dialog.showModal();
    reset();
    return dispose;
  }

  function mount(options) {
    const {box,q,group,material} = options;
    const lines = (options.lines || []).filter(line => typeof line==='string'&&line.trim());
    if(!box || !q || !lines.length || !window.SagePairData || typeof HTMLDialogElement==='undefined')return;
    const input={q,group,material,lines};
    let model;
    try{model=window.SagePairData.build(input);}catch(_){return;}
    if(!lines.some(line=>/[A-Za-z]/.test(line)))return;
    const entry=make('button','找同义替换','sp-pairs-open');
    entry.type='button';
    entry.dataset.pair='open';
    entry.setAttribute('aria-haspopup','dialog');
    let dispose;
    entry.onclick=async()=>{
      if(!entry.isConnected || entry.disabled || window.PracticeAccount?.stale)return;
      entry.disabled=true;
      try{
        dispose?.();
        options.onOpen?.();
        let verified;
        try{ verified=await window.SagePairData.buildVerified?.(input); }catch(_){}
        if(!entry.isConnected || window.PracticeAccount?.stale)return;
        dispose=open({...options,lines,entry},verified || {prompt:model.prompt,pairs:[]});
      }finally{ entry.disabled=false; }
    };
    box.append(entry);
    return ()=>{dispose?.();entry.remove();};
  }
  window.SageListeningPairs={mount};
})();
