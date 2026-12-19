// Extra observations on synthetic data. Only loaded by verify.py in a temporary copy.
test('CX1', 'CX', 'Old Cambridge listening link, sign-in, actual hand-in and read-back', async () => {
  await use('F5');
  const ctx=await context(), teacher=await context();
  try {
    const page=await ctx.newPage(), task=boot.tasks.a.listening;
    const link='/listening/test/'+L+'?task_id='+task.id+'&token='+encodeURIComponent(task.listening_access_token)+'&section=2';
    assert.equal((await page.goto(link)).status(),403);
    await page.getByRole('link',{name:'账号登录'}).click();
    assert.ok(await nextOf(page)===link,'wrong login destination');
    await loginForm(page,'a');
    await page.waitForURL(url=>url.pathname+url.search===link);
    const audio=page.locator('audio').first();
    await audio.waitFor({state:'attached'});
    assert.ok(await audio.evaluate(a=>/ielts10_test1_s2\.mp3/.test(a.currentSrc||a.src||'')), 'incorrect listening section');
    const expected=await passageIds('listening',L,2);
    const shown=await page.locator('[data-id][data-q]:visible').evaluateAll(nodes =>
      [...new Set(nodes.flatMap(n => n.dataset.id.split(',')))].sort());
    assert.equal(expected.length,10);
    assert.deepEqual(shown,expected.slice().sort(),'expected the whole section including grouped questions');
    assert.equal((await db('attempts',{task:task.id})).length,0);
    const sent=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submit')&&r.request().method()==='POST');
    await page.locator('#submitBtn').click();
    await page.locator('#spConfirm').click();
    assert.equal((await sent).status(),200);
    await page.locator('body.result-mode').waitFor();
    await page.reload();
    await page.locator('body.result-mode').waitFor();
    await pause(1000);
    const attempts=await db('attempts',{task:task.id});
    assert.equal(attempts.length,1);
    assert.equal(attempts[0].scope_number,2);
    assert.equal(attempts[0].attempt_number,1);
    assert.equal(attempts[0].correct_count,0);
    assert.equal(attempts[0].total_count,10);
    assert.equal((await db('listening_submission',{task:task.id}))[0].attempt_count,1);
    await login(teacher,'teacher');
    assert.equal((await teacher.request.get('/api/staff/tasks/'+task.id+'/attempt-history')).status(),200);
    guard(ctx);guard(teacher);
    return {after_refresh:attempts.length, section:2, items:attempts[0].total_count, shown:shown.length, expected:expected.length};
  } finally {await ctx.close(); await teacher.close();}
});

test('CX2', 'CX', 'Student and teacher read exact values after web listening submission', async () => {
  const id=boot.tasks.a.listening.id, student=await phone('a'), teacher=await phone('teacher');
  try {
    const detail=await student.get('/api/miniprogram/student/tasks/'+id);
    const result=await teacher.get('/api/miniprogram/teacher/homework/'+id+'/result');
    assert.equal(detail.status,200);assert.equal(result.status,200);
    assert.equal(detail.body.task.id,id);assert.equal(result.body.task_id,id);
    assert.equal((await db('task',{task:id}))[0].status,'done');
    assert.equal(detail.body.task.status,'completed');
    const score=result.body.practice_result;
    assert.equal(score.total_count,10);assert.equal(score.correct_count,0);
    assert.equal(score.wrong_count,10);
    assert.equal(score.attempt_overview.attempt_count,1);
    const numbers=score.wrong_details.flatMap(d=>(d.question_label.match(/\d+/g)||[]).map(Number));
    assert.deepEqual(numbers,[11,12,13,14,15,16,17,18,19,20]);
    return {id_matches:true,status:detail.body.task.status,total:10,wrong:10,ordered:true};
  } finally {await student.close();await teacher.close();}
});

test('CX3','CX','Desk navigation, actual review and return link',async()=>{
  await use('F5');
  const ctx=await context();
  try {
    await login(ctx,'a');const page=await ctx.newPage();
    await page.goto(START);await desk(page,'a');
    for (const [route,label] of [['words','词汇'],['mock','模考'],['review','练习复盘']]) {
      await page.locator('a[data-route='+route+']').click();
      await page.locator('#content h2').filter({hasText:label}).waitFor();
      assert.ok(new URL(page.url()).hash==='#'+route);
      if(route!=='review') {
        await page.getByRole('link',{name:'返回首页'}).click();
        await desk(page,'a');await page.locator('#practiceAssignedTasks').waitFor();
      }
    }
    const review=page.locator('#content a[href*="/listening/test/"]').first();
    await review.click();
    await page.locator('body.result-mode').waitFor();
    assert.ok(new URL(page.url()).searchParams.get('practice_return')===START+'#review','review return destination');
    await page.locator('[data-practice-back]').first().click();
    await page.locator('#content h2').filter({hasText:'练习复盘'}).waitFor();
    await page.getByRole('link',{name:'返回首页'}).click();
    await page.locator('#practiceAssignedTasks').waitFor();
    assert.equal(path(page),START);
    guard(ctx);
    return {roundtrip:true};
  } finally {await ctx.close();}
});

test('CX4','CX','Interrupted task fetch after connectivity returns',async()=>{
  await use('F5');const ctx=await context();
  let pending;
  try {
    const page=await appPage(ctx,NO_NATIVE);
    await login(ctx,'a');
    let sent=0;
    await page.route('**/api/practice/tasks',route=>{if(++sent===1)pending=route;else return route.continue();});
    await page.goto(START);
    await page.getByText(/仍在加载/).waitFor({timeout:8000});
    const head=page.waitForResponse(r=>r.request().method()==='HEAD'&&r.url().endsWith('manifest.webmanifest'));
    await page.evaluate(()=>window.dispatchEvent(new Event('online')));
    assert.equal((await head).status(),200);
    await pause(26000);
    const retry=page.getByText('重试',{exact:true});
    const stalled=await page.locator('#content[aria-busy=true]').count()>0;
    const offered=await retry.isVisible();
    const visible=await page.locator('[data-task-id]').count()>0;
    if(pending) await pending.abort('timedout').catch(()=>{});
    if(!visible){await retry.waitFor();await retry.click();}
    await desk(page,'a');
    assert.ok(await page.locator('[data-task-id]').count()>0);
    guard(ctx);
    return {after_30s:{stalled,retry:offered,visible},after_network_timeout:'recovered',requests:sent};
  } finally {if(pending)await pending.abort().catch(()=>{});await ctx.close();}
});
