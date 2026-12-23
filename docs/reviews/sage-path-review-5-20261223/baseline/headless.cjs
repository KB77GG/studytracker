const assert=require('node:assert/strict')
const {chromium}=require(process.env.PW)
const {spawn}=require('node:child_process')
const readline=require('node:readline')
const origin='http://127.0.0.1:33458'
async function run(){
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME,args:['--no-default-browser-check','--disable-background-networking','--disable-sync','--disable-component-update']})
 const context=await browser.newContext({serviceWorkers:'block',viewport:{width:1340,height:865}})
 const page=await context.newPage()
 page.setDefaultTimeout(3200)
 console.log('Chromium',browser.version())
 const child=spawn(process.env.PY,['-IB','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_live_clock.Bridge'],{stdio:['pipe','pipe','inherit']})
 const writes=[], states=[]
 const queue=[];let ready;
 const init=new Promise(resolve=>ready=resolve)
 queue.push(ready)
 const closed=new Promise(resolve=>child.on('close',resolve))
 const send=data=>new Promise(resolve=>{queue.push(resolve);child.stdin.write(JSON.stringify(data)+'\n')})
 readline.createInterface({input:child.stdout}).on('line',line=>{if(line.startsWith('BRIDGE '))queue.shift()(JSON.parse(line.slice(7)));else if(line.startsWith('PRIVATE_CONFIG'))console.log(line)})
 let committed
 const done=new Promise(resolve=>committed=resolve)
 const timeout=setTimeout(()=>{console.error('timeout');child.kill();browser.close()},22000)
 try{
   await context.route('**/*',async route=>{
      const req=route.request(),u=new URL(req.url())
      if (u.origin!==origin) return route.abort()
      // Do not load the next section after the actual grade is stored.
      if(req.isNavigationRequest() && writes.some(w=>w.remaining<=0))
        return route.fulfill({status:200,contentType:'text/html',body:'<html></html>'})
      const url=u.pathname+u.search,method=req.method(),body=req.postData()
      const resp=await send({url,method,body,type:req.headers()['content-type']})
      if(resp.status>=400) console.log('Response status',resp.status)
      if(method==='PUT'||url.endsWith('/submit-reading')){
        const item={method,remaining:resp.remaining,status:resp.status,answers:JSON.parse(body).answers}
        writes.push(item)
        console.log('WRITE',JSON.stringify(item))
      }
      const headers=resp.location?{location:resp.location}:{}
      await route.fulfill({status:resp.status,contentType:resp.type,headers,body:Buffer.from(resp.body,'base64')})
      if(url.endsWith('/submit-reading')) committed()
      if(method==='PUT' && resp.status===409 && resp.remaining<=0) setTimeout(committed,250)
   })
   page.on('pageerror',err=>console.log('Page error',err.message))
   const r=await init
   await page.goto(origin+r.path,{waitUntil:'load',timeout:6000})
   console.log('controls',await page.locator('#questionPanel input').evaluateAll(es=>es.map(e=>[e.type,e.value,e.dataset.qid])))
   const status=async()=>{
      const sample=await page.evaluate(()=>({
        countdown:document.querySelector('#examCountdown').textContent,
        label:document.querySelector('#examSavedIndicator').innerText,
        visible:document.querySelector('#examSavedIndicator').getBoundingClientRect().width>0,
        first:document.querySelector('input[data-qid="1"]').value,
        second:document.querySelector('input[data-qid="2"]').value,
        remaining_ms:Math.round(Date.parse(examContext.deadline_at)-Date.now())
      }))
      states.push(sample)
      console.log('STATE', JSON.stringify(sample))
   }
   await page.locator('input[data-qid="1"]').fill("FALSE")
   await page.waitForFunction(()=>document.querySelector('#examSavedIndicator').textContent==='Saved')
   await status()
   await page.waitForFunction(()=>Date.parse(examContext.deadline_at)-Date.now()<5000)
   await page.locator('input[data-qid="1"]').fill("TRUE")
   const box=page.locator('input[data-qid="2"]')
   await box.focus()
   let i=0
   for(const letter of 'learning matters'){
     await page.keyboard.type(letter)
     if([2,8,14,16].includes(++i))await status()
     if(i<16)await page.waitForTimeout(process.env.CONTROL ? 210 : 299)
   }
   await done
   const result=await send({result:true})
   console.log('RESULT',JSON.stringify(result))
   const control=Boolean(process.env.CONTROL)
   const last=states.at(-1)
   assert.ok(last.visible && last.label==='Saved' && last.remaining_ms>0)
   assert.equal(last.first,'TRUE')
   assert.equal(last.second,'learning matters')
   const early=writes.filter(w=>w.remaining>0)
   const late=writes.filter(w=>w.remaining<=0)
   assert.deepEqual(early.map(w=>w.method),control?['PUT','PUT']:['PUT'])
   assert.ok(early.every(w=>w.status===200))
   assert.ok(late.length>0)
   for (const w of late) {
      assert.equal(w.status,w.method==='PUT'?409:200)
      assert.deepEqual(w.answers,{'1':'TRUE','2':'learning matters'})
   }
   assert.ok(result.auto && result.submitted)
   assert.deepEqual(result.score,control?[2,2]:[0,2])
 } finally {
   child.stdin.end('{"stop":true}\n');await browser.close();clearTimeout(timeout)
   assert.equal(await closed,0)
 }
}
run().catch(err=>{console.error('Run failed',err.name,err.message.split('\n')[0].slice(0,100));process.exitCode=1})
