"use strict";
// One offline, sandboxed page per measurement. Only fixture responses and
// policy-approved static assets, never a listening server or system speakers.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {chromium} = require("playwright");
const {CHROME, HOME, CFFIXED_USER_HOME, TMPDIR} = process.env;
const job = JSON.parse(fs.readFileSync(0,"utf8"));
const {allowRequest} = require(path.join(job.tree,"desktop/src/main/policy.ts"));
const origin = "https://127.0.0.1:19472";
const env = {HOME,CFFIXED_USER_HOME,TMPDIR,LANG:"en_US.UTF-8",PATH:"/usr/bin:/bin:/usr/sbin:/sbin"};
assert.equal(HOME,CFFIXED_USER_HOME);
assert.equal(HOME,TMPDIR);
assert.equal(fs.realpathSync(HOME),HOME);
assert.equal(fs.statSync(HOME).mode & 0o777,0o700);
assert.equal(createHash("sha256").update(fs.readFileSync(CHROME)).digest("hex"),
  "11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3");
const flags = ["--headless","--mute-audio","--disable-audio-input","--disable-audio-output",
  "--disable-background-networking","--disable-sync","--no-first-run","--enable-automation",
  "--remote-debugging-pipe","--user-data-dir=" + path.join(HOME,"profile")];

async function playback({target,fast,receipt}) {
  const a = document.getElementById("audio");
  const ctx = new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  const ana = ctx.createAnalyser(), g = ctx.createGain(), source = ctx.createMediaElementSource(a);
  ana.fftSize = 4096;
  ana.smoothingTimeConstant = 0;
  g.gain.value = 0;
  source.connect(ana).connect(g).connect(ctx.destination);
  await ctx.resume();
  if (ctx.sinkId.type !== "none" || ctx.sampleRate !== 48000 || navigator.onLine) throw Error("unsafe");
  const delay = ms => new Promise(r=>setTimeout(r,ms));
  const now = () => performance.now();
  const get = name => document.querySelector('[data-lr="'+name+'"]');
  const click = name => get(name).click();
  const move = (el,t) => { el.value=t; el.dispatchEvent(new Event("input",{bubbles:true})); };
  const seek = t => move(get("seek"),t);
  const slider = t => move(document.getElementById("spSeek"),t);
  const settled = t => a.readyState>=2 && a.paused && !a.seeking && Math.abs(a.currentTime-t)<.03;
  const until = async (ok,label) => {
    const start = now();
    while (!ok()) {
      if (now()-start>5500) throw Error([label,a.currentTime,a.seeking,a.paused,a.readyState,
        a.error?.code,get("status")?.textContent].join("/"));
      await delay(4);
    }
  };
  const jumps=[], hz=[], cycles=[], silence=[], switches=[];
  try {
    for (const t of [target,target-9,target,target-8,target]) {
      const start = now();
      slider(t);
      await until(()=>settled(t),"slider");
      await a.play();
      if (t===target) {
        jumps.push(now()-start);
        await delay(185);
        const bins=new Float32Array(ana.frequencyBinCount);
        ana.getFloatFrequencyData(bins);
        hz.push(bins.indexOf(Math.max(...bins))*48000/ana.fftSize);
      }
      a.pause();
    }
    if (fast) {
      for (const t of [15,30,45.1,60]) {
        const before=a.src, start=now();
        slider(t);
        await until(()=>settled(t),"phase");
        if (a.src===before) throw Error("unsafe phase");
        switches.push(now()-start);
      }
    }
    showListeningReceipt(receipt);
    await until(()=>get("open") && !get("open").disabled,"review");
    click("open");
    if (fast) {
      seek(15); click("a"); seek(30); click("b"); click("play"); click("play");
      await until(()=>settled(15),"cancel at A");
      click("reset");
      seek(30); click("play"); click("close");
      await until(()=>!get("dialog") && settled(60),"close");
      click("open");
    }
    seek(target); click("a"); seek(target+.4); click("b");
    await until(()=>settled(target),"A");
    // Capture actual output gaps, independently of seeked/playing event times.
    const processor=ctx.createScriptProcessor(512,1,1);
    let count=0,last=-1,pause;
    processor.onaudioprocess = e => {
      for (const sample of e.inputBuffer.getChannelData(0)) {
        if (Math.abs(sample)>.002) {
          if (last>=0 && count-last>48) silence.push((count-last-1)/48);
          last=count;
        }
        count++;
      }
    };
    source.connect(processor).connect(g);
    a.addEventListener("pause",()=>{pause=now();});
    a.addEventListener("playing",()=>{if(pause!=null) cycles.push(now()-pause);});
    click("loop"); click("play");
    await until(()=>cycles.length>=4,"repeat");
    await delay(140);
    click("play");
    await delay(80);
    if (!a.paused || g.gain.value!==0 || !get("answer").hidden) throw Error("stop");
    processor.disconnect();
    click("close");
    if (document.querySelector('.answer-input[data-id=q12]').value!=="pier") throw Error("answer");
    return {jumps,hz,cycles,silence,switches};
  } finally { a.pause(); await ctx.close(); }
}

async function wave({points,rate}) {
  const a=document.getElementById("audio"), ctx=new AudioContext({sampleRate:rate,sinkId:{type:"none"}});
  const g=ctx.createGain(), source=ctx.createMediaElementSource(a);
  g.gain.value=0;
  g.connect(ctx.destination);
  await ctx.resume();
  if (ctx.sinkId.type!=="none" || ctx.sampleRate!==rate || navigator.onLine) throw Error("unsafe");
  const rows=[];
  const event=name=>new Promise((resolve,reject)=>{
    const timeout=setTimeout(()=>reject(Error("timeout "+name+" "+a.currentTime)),4000);
    a.addEventListener(name,()=>{clearTimeout(timeout);resolve();},{once:true});
  });
  try {
    for (const target of points) {
      const before=a.src, ready=event("seeked");
      a.currentTime=target;
      await ready;
      const landed=a.currentTime, ana=ctx.createAnalyser();
      if (Math.abs(landed-target)>.002) throw Error("landing");
      ana.fftSize=32768;
      source.connect(ana).connect(g);
      await a.play();
      if (a.duration-target<.18) {
        if (!a.ended) await event("ended");
        // Include a full post-signal frame even when ended is dispatched early.
        await new Promise(r=>setTimeout(r,75));
      } else await new Promise(r=>setTimeout(r,211));
      const pcm=new Float32Array(ana.fftSize);
      ana.getFloatTimeDomainData(pcm);
      rows.push({target,landed,clock:a.currentTime,ended:a.ended,duration:a.duration,
        changed:before!==a.src,pcm:new Uint8Array(pcm.buffer).toBase64()});
      a.pause();
      source.disconnect(ana);
      ana.disconnect();
    }
    return {rows};
  } finally { a.pause(); await ctx.close(); }
}

async function faults({receipt}) {
  const a=document.getElementById("audio"), retry=document.getElementById("spRetry");
  const get=k=>document.querySelector('[data-lr="'+k+'"]');
  const delay=ms=>new Promise(r=>setTimeout(r,ms));
  const until=async (ok,label)=>{
    for(let i=0;i<500 && !ok();i++) await delay(10);
    if (!ok()) throw Error([label,a.paused,a.seeking,a.readyState,a.currentTime,a.error?.code].join("/"));
  };
  const move=(el,t)=>{el.value=t;el.dispatchEvent(new Event("input",{bubbles:true}));};
  const seek=t=>move(document.getElementById("spSeek"),t);
  const settled=t=>!a.error && a.readyState>=2 && !a.seeking && a.paused && Math.abs(a.currentTime-t)<.03;
  const change=(el,v)=>{el.value=v;el.dispatchEvent(new Event("change",{bubbles:true}));};
  a.muted=true;
  a.volume=.37;
  change(document.getElementById("spRate"),"2");
  const initial=a.src;
  seek(20);
  await until(()=>settled(20),"20s");
  document.getElementById("spRewind").click();
  await until(()=>settled(15) && a.src!==initial,"rewind");
  await a.play();
  seek(30);
  await until(()=>a.src===initial && !a.paused && !a.seeking && a.currentTime>30.03,"playing switch");
  seek(45);
  a.pause();
  await until(()=>settled(45),"cancel moving");
  if (a.playbackRate!==2 || !a.muted || a.volume!==.37) throw Error("preferences");
  for (const t of [30,15,60,45,30,60,45,30]) seek(t);
  await until(()=>settled(30),"rapid");
  showListeningReceipt(receipt);
  await until(()=>get("open") && !get("open").disabled,"review");
  get("open").click();
  change(get("rate"),"0.5");
  move(get("seek"),15);
  await until(()=>settled(15) && a.playbackRate===.5,"study rate");
  get("a").click();
  move(get("seek"),30);
  await until(()=>settled(30),"mark B");
  get("b").click();
  get("play").click();
  await until(()=>!a.paused && !a.seeking && a.currentTime>15.03 && a.currentTime<16,"cross-phase A");
  get("close").click();
  await until(()=>settled(30) && a.playbackRate===2,"restore paper");
  return {src:a.src,initial};
}

async function run(browser) {
  const page=await browser.newPage({offline:true,permissions:[],serviceWorkers:"block",acceptDownloads:false});
  const errors=[],requests=[];
  let fail=false, hold=false;
  const delayed=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",msg=>{if(msg.type()==="error") console.error(msg.text());});
  await page.route("**/*",route=>{
    const req=route.request(), url=req.url(), key=new URL(url).pathname;
    const type=({document:"mainFrame",fetch:"xhr"})[req.resourceType()]||req.resourceType();
    if (allowRequest(origin,url,req.method(),type)) {
      if (key===job.page) return route.fulfill({contentType:"text/html",body:job.html,
        headers:{"content-security-policy":job.csp}});
      if (key.startsWith("/static/")) return route.fulfill({path:path.join(job.tree,key)});
      if (key===job.page+"/submission") return route.fulfill({json:{ok:true,received:false,submission:null}});
      if (key==="/api/practice/identity") return route.fulfill({json:{ok:true,owner_key:"synthetic"}});
      const file=job.media[key], span=/^bytes=(\d+)-$/.exec(req.headers().range);
      if (file && span && type==="media") {
        const body=fs.readFileSync(path.join(HOME,file.file)), start=Number(span[1]);
        assert(start<body.length);
        requests.push([Object.keys(job.media).indexOf(key),start]);
        if (fail) return route.abort();
        const send=()=>route.fulfill({status:206,headers:{...file.headers,
          "Content-Length":String(body.length-start),
          "Content-Range":"bytes "+start+"-"+(body.length-1)+"/"+body.length},body:body.subarray(start)});
        if (hold) return delayed.push(send);
        return send();
      }
    }
    errors.push("denied "+key);
    return route.abort();
  });
  await page.goto(origin+job.page);
  const cdp=await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.overrideNetworkState",{offline:true,latency:0,downloadThroughput:-1,uploadThroughput:-1});
  await page.waitForFunction(()=>document.getElementById("audio")?.readyState>=1,null,{timeout:6000});
  await page.fill('.answer-input[data-id=q12]',"pier");
  const {target,fast,receipt}=job;
  if (job.hang) {
    const canonical=origin+Object.keys(job.media)[0];
    await page.evaluate(async ({receipt,study})=>{
      audio.muted=true;
      await audio.play();
      if (study) {
        audio.pause();
        showListeningReceipt(receipt);
      }
    },{receipt,study:job.hang.startsWith("study")});
    if (job.hang==="study9" || job.hang==="studyError9") {
      await page.evaluate(()=>{ audio.currentTime=9.3; });
      await page.waitForFunction(()=>!audio.seeking && Math.abs(audio.currentTime-9.3)<.01);
    }
    const original=await page.evaluate(()=>audio.currentTime);
    if (job.hang.startsWith("study")) {
      await page.click('[data-lr=open]');
      await page.fill('[data-lr=input]',"test entry");
    }
    fail=job.hang.startsWith("studyError");
    hold=!fail;
    const start=await page.evaluate(study=>{
      const node=document.querySelector(study ? '[data-lr=seek]' : '#spSeek');
      node.value=15.2;
      node.dispatchEvent(new Event("input",{bubbles:true}));
      if (study) document.querySelector('[data-lr=play]').click();
      return performance.now();
    },job.hang.startsWith("study"));
    if (fail) {
      await page.waitForFunction(()=>audio.error && !document.getElementById("spRetry").hidden);
    } else await page.waitForFunction(()=>audio.paused && !audio.hasAttribute("src") &&
      !document.getElementById("spRetry").hidden,null,{timeout:10500});
    const elapsed=await page.evaluate(t=>performance.now()-t,start);
    if (!fail) {
      assert(elapsed>7800 && elapsed<10500);
      assert(delayed.length>0);
    }
    hold=false;
    fail=false;
    for (const release of delayed) await release();
    await page.waitForTimeout(200);
    assert(await page.evaluate(()=>audio.paused && audio.readyState===0));
    if (job.hang.startsWith("study")) {
      assert.equal(await page.inputValue('[data-lr=input]'),"test entry");
      await page.click('[data-lr=close]');
    }
    await page.click("#spRetry");
    await page.waitForTimeout(300);
    await page.waitForFunction(({url,at})=>audio.src===url && !audio.seeking && audio.paused &&
      audio.readyState>=2 && Math.abs(audio.currentTime-at)<.07,
      {url:canonical,at:job.hang.startsWith("study")?original:15.2},{timeout:5500});
    assert.deepEqual(errors,[]);
    return {mode:job.hang,requests,elapsed,original,restored:await page.evaluate(()=>audio.currentTime),
      status:"PASS paused, exact retry"};
  }
  if (job.faults) {
    assert(fast);
    const canonical=origin+Object.keys(job.media)[0];
    const check=await page.evaluate(faults,{receipt});
    assert.equal(check.src,check.initial);
    fail=true;
    await page.evaluate(()=>{audio.currentTime=45;});
    await page.waitForFunction(()=>audio.error && !document.getElementById("spRetry").hidden);
    fail=false;
    await page.click("#spRetry");
    await page.waitForFunction(url=>audio.src===url && !audio.seeking && audio.paused &&
      audio.readyState>=2 && Math.abs(audio.currentTime-45)<.05,canonical,{timeout:5000});
    await page.waitForTimeout(150);
    assert(await page.evaluate(()=>audio.paused && audio.muted && audio.playbackRate===2));
    assert.deepEqual(errors,[]);
    return {requests,status:"PASS rewind, rates, cancellation, review, explicit exact retry"};
  }
  const result=job.points ? await page.evaluate(wave,{points:job.points,rate:job.rate}) :
    await page.evaluate(playback,{target,fast,receipt});
  assert.deepEqual(errors,[]);
  return {version:browser.version(),requests,...result};
}

(async()=>{
  const browser=await chromium.launch({executablePath:CHROME,headless:true,chromiumSandbox:true,
    args:flags,ignoreDefaultArgs:true,env,timeout:12000});
  try {
    const cdp=await browser.newBrowserCDPSession();
    const {arguments:args}=await cdp.send("Browser.getBrowserCommandLine");
    assert(flags.every(f=>args.includes(f)));
    assert(!args.some(a=>/no-sandbox|disable-.*sandbox|disable-web-security|remote-debugging-port/.test(a)));
    console.log(JSON.stringify(await run(browser)));
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
