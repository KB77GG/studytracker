/* Render only the server's simulation projection. No grading or solution data. */
(function (root) {
  'use strict';
  const {escapeHtml: esc, richText: rich, withStructuredPlaceholders} = root.PracticeTable;
  const choiceKey = option => String(option.key || option.title || '');
  const optionLabel = option => esc([choiceKey(option),option.text || option.content].filter(Boolean).join('  '));
  function control(id, label, options, multiple, limit, value) {
    const attrs = 'data-answer="' + esc(id) + '" aria-label="Q' + esc(label) + '"';
    if (!options.length) return `<input type="text" ${attrs} autocomplete="off" maxlength="1024" value="${esc(value)}">`;
    if (!multiple) return `<select ${attrs}><option value="">请选择</option>${options.map(o =>
      `<option value="${esc(choiceKey(o))}" ${value === choiceKey(o) ? 'selected':''}>${optionLabel(o)}</option>`).join('')}</select>`;
    const selected = String(value || '').split(',');
    return `<div data-limit="${Number(limit)}">${options.map(o => `<label><input type="checkbox" data-answer="${esc(id)}" aria-label="Q${esc(label)} ${optionLabel(o)}"
      value="${esc(choiceKey(o))}" ${selected.includes(choiceKey(o))?'checked':''}>${optionLabel(o)}</label>`).join('')}</div>`;
  }

  function groupHtml(g, base, answers) {
    const seen = new Set();
    const qs = g.questions;
    const bank = g.bank.map(o => `<div>${optionLabel(o)}</div>`).join('');
    const prompt = [g.title,g.desc,g.question_title].filter(Boolean).map(t=>`<h3>${rich(t)}</h3>`).join('');
    const image = g.image ? `<img src="${base}/image/${g.image}" alt="Question diagram">` : '';
    if (g.response_layout === 'combined_multi') {
      const id = qs.map(q=>q.id).join(',');
      const label = qs.map(q=>q.number).join(', ');
      const value = answers[id] || qs.map(q=>answers[q.id]).filter(Boolean).join(',');
      return `<section class="group">${prompt}${image}<b>Q${esc(label)}</b>
        ${rich(qs[0].title || '')}${control(id,label,g.bank,true,g.max_selections,value)}</section>`;
    }
    function render(q) {
      if (!q || seen.has(q.id)) return '____';
      seen.add(q.id);
      const options = q.response_kind === 'group_select' ? g.bank : q.options;
      return `<b>${esc(q.number)}</b> ${control(q.id,q.number,options,q.response_kind === 'multiple_choice_multiple',q.max_selections,answers[q.id])}`;
    }
    function text(value) {
      const clean = root.PracticeRenderers.collapseRepeatedBlanks(value || '');
      return withStructuredPlaceholders(clean.text, id=>render(qs.find(q=>q.id===id)));
    }
    const collect = text(g.collect);
    const table = g.rows?.map(row=>`<tr>${row.map(cell =>
      `<td colspan="${Number(cell.colspan)||1}" rowspan="${Number(cell.rowspan)||1}">${text(cell.text)}</td>`).join('')}</tr>`).join('');
    const rest = qs.filter(q=>!seen.has(q.id)).map(q=>`<div class="question"><div>${rich(q.title || '')}</div>${render(q)}</div>`).join('');
    return `<section class="group">${prompt}${image}${bank ? '<b>'+esc(g.bankTitle)+'</b>'+bank : ''}${collect}${table?'<table>'+table+'</table>':''}${rest}</section>`;
  }

  function render(units, base, answers, onEdit) {
    const tabs = document.querySelector('#tabs');
    const fields = document.querySelector('#units');
    const listening = !units[0].paragraphs;
    tabs.innerHTML = units.map((_,i)=>`<button type="button" aria-pressed="${i===0}">${listening?'Part':'Passage'} ${i+1}</button>`).join('');
    fields.innerHTML = units.map((u,i)=>{
      let position=-1;
      const used=new Set();
      const figure=f=>`<img src="${base}/image/${f.index}" alt="Passage figure">`;
      const passage = listening ? '' : u.paragraphs.map(p=>{
        const intro=p.label==='pre-A';
        if (!intro) position++;
        const images=u.figures.filter(f=>!intro && f.after_paragraph===position);
        images.forEach(f=>used.add(f));
        return `<p><b>${intro?'':esc(p.label)}</b> ${rich(p.text)}</p>`+images.map(figure).join('');
      }).join('') + u.figures.filter(f=>!used.has(f)).map(figure).join('');
      const title = `<h2>${esc(u.title)}</h2>`;
      return `<div class="unit ${listening?'':'split'}" ${i?'hidden':''}>
        ${passage ? '<article>'+title+passage+'</article>':''}<article>${listening?title:''}
        ${u.groups.map(g=>groupHtml(g,base,answers)).join('')}</article></div>`;
    }).join('');
    Array.from(tabs.children).forEach((tab,i)=>{
      tab.onclick = () => Array.from(tabs.children).forEach((t,n)=>{
        t.setAttribute('aria-pressed',String(i===n));
        fields.children[n].hidden = i!==n;
      });
    });
    const total = units.flatMap(u=>u.groups.flatMap(g=>g.questions)).length;
    function count() {
      const n = Object.entries(answers).reduce((sum,[key,value])=>sum+
        (key.includes(',') ? value.split(',').filter(Boolean).length : Number(!!value.trim())),0);
      const progress=document.querySelector('#answered');
      progress.max=total;
      progress.value=n;
      document.querySelector('#count').textContent = `已答 ${n} / ${total}`;
    }
    count();
    fields.oninput = ({target})=>{
      const key = target.dataset.answer;
      if (!key) return;
      let value = target.value;
      if (target.type==='checkbox') {
        const holder = target.closest('[data-limit]');
        const checked = Array.from(holder.querySelectorAll(':checked'));
        if (checked.length>Number(holder.dataset.limit)) { target.checked=false; return; }
        value = checked.map(o=>o.value).join(',');
        if (key.includes(',')) key.split(',').forEach(id=>delete answers[id]);
      }
      answers[key] = value;
      count();
      onEdit();
    };
  }
  function receipt(scores) {
    const band = score=>score==null?'未折算':Number(score).toFixed(1);
    const sections = ['listening','reading'];
    const summary = sections.map((k,i)=>{
      const s=scores[k];
      const score = s.total==null ? '待老师核对' : `${esc(s.correct)} / ${esc(s.total)}`;
      return `<button type="button" data-check="${k}"><span><b>${i?'阅读':'听力'}</b>　${score}　·　${s.auto?'到时收卷':'手动交卷'}</span>
        <strong>${esc(band(s.band))}</strong><small>核对答案 ↓</small></button>`;
    }).join('');
    return `<small>IELTS　/　听读模考</small><h1>已交卷 · 两科综合 ${esc(band(scores.overall))}</h1><div class="scores">${summary}</div>` +
      sections.map((k,i)=>{
        const s = scores[k];
        return `<h2 id="check-${k}" tabindex="-1">${i?'阅读':'听力'}答案</h2>
          <table><tr><th>题号</th><th>我的答案</th><th>参考答案</th><th>得分</th></tr>
          ${s.checks.map(q=>`<tr><td>${esc(q.q)}</td><td>${esc(q.value || '未作答')}</td>
            <td>${esc(q.answer)}</td><td>${esc(q.awarded)} / ${esc(q.marks)}</td></tr>`).join('')}</table>`;
      }).join('')+'<a href="/practice/desktop/">返回学习桌</a>';
  }
  root.DesktopExamPaper = {render,receipt,groupHtml};
})(globalThis);
