(function (root) {
  'use strict';
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const key = () => root.crypto?.randomUUID?.() || `draft_${Date.now()}_${Math.random().toString(36).slice(2)}`;
  const sameDraft = (a,b) => a.action === b.action && a.student_id === b.student_id && (a.action === 'makeup' ? a.source_task_id === b.source_task_id && a.date === b.date : a.action === 'manual' ? a.series_id === b.series_id : a.action === 'cancel_entry' ? a.entry_id === b.entry_id : a.id === b.id);
  const fingerprints = rows => Object.fromEntries(rows.filter(r => r.status === 'ok').map(r => [r.id, r.fingerprint]));
  const api = {escape, sameDraft, fingerprints};
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (!root.document) return;
  const $ = id => document.getElementById(id);
  if (!$('dailyDesk')) return;
  let boot, rows = [], checked = [], students = [], page = 0, revision = 0, busy = false, boardVersion = 0, capture = false, fromDesk = false;
  const tell = (message, error=false) => { $('dailyMessage').textContent = message; $('dailyMessage').className = error ? 'daily-error' : ''; };
  const storageKey = () => `studytracker.daily-desk.v1:${boot?.actor_id}`;
  const save = () => { try { sessionStorage.setItem(storageKey(), JSON.stringify(rows)); } catch (_) { tell('草稿暂时无法保存在浏览器中，请保持本页打开。'); } };
  const request = async (path, body) => {
    const response = await fetch('/api/task-daily/' + path, {method: body ? 'POST' : 'GET', credentials: 'same-origin',
      headers: {'Content-Type':'application/json', 'X-CSRF-Token':boot?.csrf_token || ''}, body:body ? JSON.stringify(body) : undefined});
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) throw new Error(data.message || (response.status === 401 ? '登录已过期，请重新登录；草稿会保留。' : '读取失败，请稍后重试'));
    return data;
  };
  function invalidate() { revision++; checked = []; save(); renderDrafts(); }
  function setBusy(value) {
    busy = value;
    $('dailyPreview').disabled = value || !rows.length;
    $('dailyCommit').disabled = value || !checked.some(r => r.status === 'ok');
    document.querySelectorAll('#dailyDrafts input, #dailyDrafts button').forEach(el => { el.disabled = value; });
  }
  function add(row) {
    if (busy) { tell('正在处理清单，请稍候。'); return; }
    if (!boot) { tell('学生名单尚未加载，请稍后重试。',true); return; }
    if (rows.length >= boot.max_rows) { tell(`每次最多${boot.max_rows}项，请先处理当前清单。`,true); return; }
    if (rows.some(r => sameDraft(r,row))) { tell('这项已经在待确认清单中。'); return; }
    rows.push({id:key(), ...row}); invalidate(); tell(`已加入清单，共${rows.length}项，尚未布置。`);
  }
  const student = id => students.find(s => s.id === Number(id));
  const task = (id,sid) => { const s=student(sid); return s && [...s.pending,...s.today,...s.recent].find(t => t.id === Number(id)); };
  function taskMarkup(t,s,kind) {
    const makeup = t.makeup ? `<button type="button" class="btn btn-secondary" data-daily="makeup" data-student="${s.id}" data-task="${t.id}">加入补做</button>` : '';
    return `<div class="daily-task"><div><strong>${escape(t.title)}</strong><small>${escape(t.date)} · ${escape(t.label)}${t.can_continue ? ' · 原任务仍可继续' : ''}</small></div><div class="daily-task-actions">${kind==='pending' && t.makeup ? `<label><input type="checkbox" class="daily-pick" data-student="${s.id}" value="${t.id}" aria-label="选择补做 ${escape(t.title)}">选择</label>`:''}${makeup}${t.status==='completed'?`<button type="button" class="btn btn-secondary" data-daily="suggest" data-student="${s.id}" data-task="${t.id}">建议下一份</button>`:''}<button type="button" class="btn btn-secondary" data-daily="edit" data-student="${s.id}" data-task="${t.id}">原位选题 / 调整</button><button type="button" class="btn btn-secondary" data-daily="detail" data-student="${s.id}" data-task="${t.id}">查看进度</button></div></div>`;
  }
  function renderStudents() {
    const visible = $('dailyAttention').checked ? students.filter(s=>s.pending_count || !s.today.length) : students;
    $('dailyStudents').innerHTML = visible.map(s=>s.error?`<article class="daily-student"><h3>${escape(s.name)}</h3><p class="daily-error">${escape(s.error)}</p></article>`:`<article class="daily-student"><div class="daily-student-head"><h3>${escape(s.name)} <span class="daily-badge ${s.pending_count?'attention':''}">${s.pending_count}项未完成</span> <span class="daily-badge">当日已安排${s.today.length}项</span></h3><button type="button" class="btn btn-secondary" data-daily="new" data-student="${s.id}">机动选题</button></div><details ${s.pending_count?'open':''}><summary>待处理 ${s.pending_count} 项</summary>${s.pending.map(t=>taskMarkup(t,s,'pending')).join('')||'<p>没有待补做的历史任务。</p>'}${s.pending_count>s.pending.length?'<p>先展示最近30项，其他历史任务可在下方任务记录中查看。</p>':''}<button class="btn btn-secondary" type="button" data-daily="selected" data-student="${s.id}">将勾选项加入补做</button></details><details ${s.today.length?'open':''}><summary>当日已有任务 ${s.today.length} 项</summary>${s.today.map(t=>taskMarkup(t,s,'today')).join('')||'<p>当日尚未安排。</p>'}</details><details><summary>最近已提交 / 已完成</summary>${s.recent.map(t=>taskMarkup(t,s,'recent')).join('')||'<p>暂无近期完成记录。</p>'}</details><details><summary>自动待发安排 ${s.entries.length} 项</summary><p>改为人工将取消所选学习线全部未发布安排，保留已布置任务。确认前会逐项列出影响。</p>${s.series.map(l=>`<div class="daily-task"><strong>${escape(l.name)}</strong><button type="button" class="btn btn-secondary" data-daily="manual" data-student="${s.id}" data-series="${l.id}">加入“改为人工”</button></div>`).join('')}${s.entries.map(e=>`<div class="daily-task"><div>${escape(e.date)} · ${escape(e.title)}<small>${e.series_id?'属于上方学习线':'独立待发安排'}</small></div>${!e.series_id?`<button type="button" class="btn btn-secondary" data-daily="cancel" data-student="${s.id}" data-entry="${e.id}">加入取消待发</button>`:''}</div>`).join('')}</details></article>`).join('') || '<p>当前筛选没有学生；可取消“只看我负责的”或更换搜索条件。</p>';
  }
  async function loadBoard() {
    if (!boot) return;
    const mine=$('dailyMine').checked, query=$('dailySearch').value.trim().toLowerCase();
    const filtered=boot.students.filter(s=>(!mine||s.mine)&&[s.name,s.pinyin,s.initials].some(v=>String(v||'').toLowerCase().includes(query)));
    page=Math.max(0,Math.min(page,Math.max(0,Math.ceil(filtered.length/15)-1)));
    const ids=filtered.slice(page*15,page*15+15).map(s=>s.id), version=++boardVersion;
    $('dailyPage').textContent=`${filtered.length}名学生 · 第${page+1}/${Math.max(1,Math.ceil(filtered.length/15))}组`;
    $('dailyPrev').disabled=page===0; $('dailyNext').disabled=(page+1)*15>=filtered.length;
    tell('正在读取完成情况…');
    try { const data=await request('board',{student_ids:ids,date:$('dailyDate').value}); if(version!==boardVersion)return; students=data.students;renderStudents();tell('情况已更新。清单中的任务需检查后确认布置。'); }
    catch(e){ if(version===boardVersion)tell(e.message,true); }
  }
  function renderDrafts() {
    $('dailyCount').textContent=rows.length;
    $('dailyDrafts').innerHTML=rows.map(r=>{
      const result=checked.find(c=>c.id===r.id), label=result?.title||r.title||'待检查的任务';
      return `<div class="daily-draft"><div><strong>${escape(r.student_name)} · ${escape(label)}</strong><p class="${result?.status==='error'?'daily-error':result?.status==='done'?'daily-success':''}">${escape(result?.message||(result?.status==='done'?'已经处理，无需重复':result?.status==='ok'?'检查通过，待确认':'尚未检查'))}</p>${result?.impacts?.length?`<div class="daily-impact">将取消以下${result.impacts.length}条待发安排：<br>${result.impacts.map(e=>escape(e.date+' · '+e.title)).join('<br>')}</div>`:''}</div><div class="daily-draft-controls">${['new','makeup'].includes(r.action)?`<label>日期 <input type="date" data-edit="date" data-id="${r.id}" value="${escape(r.date)}"></label><label>分钟 <input type="number" min="1" max="180" data-edit="minutes" data-id="${r.id}" value="${r.minutes||20}" style="width:76px"></label>`:''}<button type="button" class="btn btn-secondary" data-remove="${r.id}">移除</button></div></div>`;
    }).join('')||'<p>从学生任务中选择补做，或点击“机动选题”添加今天的安排。</p>';
    $('dailyCommit').textContent=`确认处理 ${checked.filter(r=>r.status==='ok').length} 项`;
    setBusy(busy);
  }
  function openForm(s,t) {
    if (busy) return;
    fromDesk=true;  // only drawers opened from 今日处理 add to the queue
    $('openTaskAssignment').click();
    if(s){$('taskStudent').value=s.name;document.querySelectorAll('[name="question_type_student_names"]').forEach(el=>{el.checked=el.value===s.name;});}
    $('taskDate').value=$('dailyDate').value;
    if(t) root.taskDailyRepeatPreset?.(s.name,{...t,title:t.title,repeat:{...t.repeat,material_value:t.repeat.material_id}});
    updateCaptureNote();
  }
  function updateCaptureNote() {
    let note=$('dailyFormNote');
    if(!note){note=document.createElement('p');note.id='dailyFormNote';note.className='daily-form-note';$('taskForm').prepend(note);}
    note.textContent=capture?'当前选题将加入今日处理的待确认清单，不会立即布置。':'当前使用原任务管理的直接布置。';
    $('taskForm').querySelectorAll('button[type="submit"]').forEach(el=>{ if(!el.dataset.originalLabel)el.dataset.originalLabel=el.textContent;el.textContent=capture?'加入待确认清单':el.dataset.originalLabel;});
    if($('taskQtaPublish'))$('taskQtaPublish').textContent=capture?'加入待确认清单':'发布冻结快照';
  }
  function captureForms(forms) {
    if(!capture)return false;
    if(busy){tell('正在处理清单，请稍候。',true);return true;}
    if(!boot){tell('尚未读取学生信息，请刷新后重试。',true);return true;}
    const prepared=[];
    for(const form of forms){
      const matches=boot.students.filter(s=>s.name===form.student_name);
      if(matches.length!==1){alert('请选择唯一且有效的学生姓名。');return true;}
      prepared.push({action:'new',student_id:matches[0].id,student_name:matches[0].name, date:form.date||form.due_date||$('dailyDate').value,
        minutes:Number(form.planned_minutes)||20,note:form.note||'',title:form.detail||'机动选题',form});
    }
    if(rows.length+prepared.length>boot.max_rows){alert(`最多${boot.max_rows}项，请先处理清单。`);return true;}
    prepared.forEach(add);$('closeTaskAssignment').click();$('dailyQueueTitle').scrollIntoView({behavior:'smooth',block:'center'});return true;
  }
  root.taskDailyCaptureForm=form=>captureForms([form]);
  root.taskDailyCaptureQuestion=form=>captureForms(form.student_names.map(name=>({...form,student_name:name,confirm_repeat:$('taskQtaConfirmRepeat')?.checked,force_reason:$('taskQtaForceReason')?.value||''})));
  $('dailyStudents').addEventListener('click',async event=>{
    const button=event.target.closest('[data-daily]'); if(!button||busy)return;
    const s=student(button.dataset.student),t=task(button.dataset.task,s?.id),action=button.dataset.daily;
    if(action==='new'||action==='edit'){openForm(s,t);return;}
    if(action==='detail'){
      let dialog=$('dailyProgressDialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='dailyProgressDialog';dialog.style='width:min(1100px,95vw);height:85vh;border:1px solid #cbd9d1;border-radius:14px;padding:15px';document.body.append(dialog);}
      dialog.replaceChildren();const close=document.createElement('button');close.textContent='关闭进度';close.className='btn btn-secondary';close.onclick=()=>dialog.close();const detail=document.createElement('div'); const p=t.progress||{};
      detail.innerHTML=`<h3>${escape(t.title)}</h3><p>${escape(s.name)} · ${escape(t.date)} · ${escape(t.label)}</p><dl><dt>记录的完成率</dt><dd>${p.completion==null?'尚无记录':escape(p.completion)+'%'}</dd><dt>正确率</dt><dd>${p.accuracy==null?'尚无结果':escape(p.accuracy)+'%'}</dd><dt>已记录用时</dt><dd>${Math.floor((p.seconds||0)/60)}分${(p.seconds||0)%60}秒</dd><dt>任务说明</dt><dd>${escape(p.note||'无')}</dd><dt>批改反馈</dt><dd>${escape(p.feedback||'暂无')}</dd></dl><p>${t.can_continue?'原任务仍可继续，请让学生从现有任务入口进入。':'补做会新建完整任务，保留这份任务的记录。'}</p>`;dialog.append(close,detail);dialog.showModal();return;
    }
    if(action==='suggest'){button.disabled=true;try{const data=await request('suggest',{student_id:s.id,source_task_id:t.id,date:$('dailyDate').value});add({action:'new',...data.suggestion});tell(data.suggestion.basis+'；下一份已加入清单，请核对。');}catch(e){tell(e.message,true);}finally{button.disabled=false;}return;}
    if(action==='makeup')add({action:'makeup',student_id:s.id,student_name:s.name,source_task_id:t.id,date:$('dailyDate').value,minutes:t.minutes||20,title:t.title});
    if(action==='selected')document.querySelectorAll(`.daily-pick[data-student="${s.id}"]:checked`).forEach(el=>{const pick=task(el.value,s.id);add({action:'makeup',student_id:s.id,student_name:s.name,source_task_id:pick.id,date:$('dailyDate').value,minutes:pick.minutes||20,title:pick.title});});
    if(action==='manual'){const line=s.series.find(l=>l.id===Number(button.dataset.series));add({action:'manual',student_id:s.id,student_name:s.name,series_id:line.id,title:'改为人工：'+line.name});}
    if(action==='cancel'){const entry=s.entries.find(e=>e.id===Number(button.dataset.entry));add({action:'cancel_entry',student_id:s.id,student_name:s.name,entry_id:entry.id,title:'取消待发：'+entry.title});}
  });
  $('dailyDrafts').addEventListener('click',event=>{const b=event.target.closest('[data-remove]');if(b&&!busy){rows=rows.filter(r=>r.id!==b.dataset.remove);invalidate();}});
  $('dailyDrafts').addEventListener('change',event=>{const el=event.target;if(!el.dataset.edit||busy)return;const r=rows.find(r=>r.id===el.dataset.id);r[el.dataset.edit]=el.value;invalidate();});
  $('dailyPreview').addEventListener('click',async()=>{
    if(busy||!rows.length)return;setBusy(true);const version=revision;
    try{const data=await request('preview',{rows});if(version!==revision)return;checked=data.rows;renderDrafts();tell(`检查完成：${checked.filter(r=>r.status==='ok').length}项可处理，${checked.filter(r=>r.status==='error').length}项需调整。请核对名单、日期和取消影响。`);}
    catch(e){tell(e.message,true);}finally{setBusy(false);}
  });
  $('dailyCommit').addEventListener('click',async()=>{
    const valid=checked.filter(r=>r.status==='ok');if(busy||!valid.length)return;
    const studentCount=new Set(valid.map(r=>r.student_id)).size;
    const cancelled=valid.reduce((n,r)=>n+(r.impacts?.length||0)+(r.action==='cancel_entry'?1:0),0);
    const creates=valid.filter(r=>['new','makeup'].includes(r.action)).length;
    if(!confirm(`确认处理${studentCount}名学生：新增${creates}条任务，取消${cancelled}条未发布安排？\n请以清单中的名单、日期、内容为准。原任务和成绩保留；有问题的项目不会执行。`))return;
    setBusy(true);
    try{const data=await request('commit',{rows,fingerprints:fingerprints(checked)});checked=data.results;const success=new Set(checked.filter(r=>['published','done'].includes(r.status)).map(r=>r.id));rows=rows.filter(r=>!success.has(r.id));checked=checked.filter(r=>!success.has(r.id));save();renderDrafts();await loadBoard();tell(`已处理${success.size}项，剩余${rows.length}项。失败项保留在清单中，请检查后重试。`);}
    catch(e){checked=[];renderDrafts();tell(e.message+' 请先重新检查清单；服务器会识别已成功的任务。',true);}
    finally{setBusy(false);}
  });
  $('dailyAdd').onclick=()=>openForm(null,null);
  $('dailyToggle').onclick=()=>{const hidden=!$('dailyBody').hidden;$('dailyBody').hidden=hidden;if(hidden)capture=false;$('dailyToggle').textContent=hidden?'展开今日处理':'收起今日处理';updateCaptureNote();};
  // The ordinary 布置新任务 button keeps publishing directly (with its WeChat reminder).
  $('openTaskAssignment').addEventListener('click',()=>{capture=fromDesk;fromDesk=false;updateCaptureNote();});
  $('dailyRefresh').onclick=loadBoard;
  $('dailyAttention').onchange=renderStudents;
  for(const id of ['dailyMine','dailyDate'])$(id).onchange=()=>{page=0;loadBoard();};
  let searchTimer;$('dailySearch').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{page=0;loadBoard();},250);};
  $('dailyPrev').onclick=()=>{page--;loadBoard();};$('dailyNext').onclick=()=>{page++;loadBoard();};
  (async()=>{try{boot=await request('bootstrap');$('dailyDate').value=boot.today;try{const saved=JSON.parse(sessionStorage.getItem(storageKey())||'[]');if(Array.isArray(saved)&&saved.length<=boot.max_rows)rows=saved;}catch(_){}renderDrafts();updateCaptureNote();await loadBoard();}catch(e){tell(e.message,true);}})();
})(typeof window==='undefined'?globalThis:window);
