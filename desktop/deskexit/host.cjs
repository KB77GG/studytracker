'use strict';
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {join}=require('node:path');
const {native,prevented}=require('../desksession/native.cjs');
const {Exit,exact,entry,out,home,origin,exam}=require('./session.cjs');

function pipe(lang) {
  const proc=spawn(process.env.P,['-IB',join(__dirname,'bridge.py'),'--offline-fixture',lang],
    {stdio:['pipe','pipe','inherit']});
  const replies=createInterface({input:proc.stdout})[Symbol.asyncIterator]();
  const exit=new Promise(done=>proc.once('exit',done));
  let queue=Promise.resolve();
  const send=packet=>queue=queue.then(async()=>{
    proc.stdin.write(JSON.stringify(packet)+'\n');
    const result=await replies.next();
    assert(!result.done,'test client stopped');
    return JSON.parse(result.value);
  });
  return {send,async close(){
    try { await queue; } finally { proc.stdin.end(); assert.equal(await exit,0); }
  }};
}

const {views,html}=require('./views.cjs');

class Host {
  constructor(n,lang) {
    this.gate=new Exit(n);
    this.lang=lang;
    this.ui=views(lang);
    this.child=pipe(lang);
    this.send=this.child.send;
    this.hooks=[];
    this.calls=[];
    this.writes=[];
    this.trace=[];
    this.version=0;
    this.retry=false;
    this.login=null;
  }
  once=(path,fn)=>this.hooks.push({path,fn});
  control=async (name,...args)=>assert.deepEqual(await this.send({op:'control',name,args}),{ok:true});
  async alter(path,result,body) {
    const at=this.hooks.findIndex(h=>h.path===path);
    if (at>=0) return this.hooks.splice(at,1)[0].fn(result,body);
  }
  // D5.46 can take over here. Only HOME is offered. The server's real
  // redirect is checked but the exam itself is never mounted or fetched.
  handoff(atEntry=false) {
    this.gate.takeover();
    const locked=this.gate.n.exiting();
    this.trace.push(locked?'exam:blocked':'exam:hold');
    return this.ui.exam(atEntry,locked);
  }
  failure(turn) {
    this.gate.fail(turn);
    this.retry=true;
    this.trace.push('exit:pending');
    const raw=this.gate.n.get('offline').offlinePage(origin,true);
    return this.ui.retry(raw);
  }
  async logout(meta,live) {
    const g=this.gate;
    if (g.active) return null;
    g.pending=true;
    const access=await this.send({op:'access'});
    if (!live()) return null;
    if (access.state==='exam' || g.exam || g.locked()) return this.handoff();
    if (access.state==='changed' && !this.retry) {
      this.retry=true;
      return this.ui.blocked();
    }
    if (g.unresolved) {
      if (!this.retry) { this.retry=true; return this.ui.uncertain(); }
      g.note('settled');
    }
    const turn=g.begin(meta);
    if (!turn) return this.failure(null);
    const headers=turn.req.headers({}).requestHeaders;
    const result=await this.send({op:'main',path:out,headers,acknowledge:this.retry});
    this.retry=false;
    if (!live()) return null;
    if (result.state==='exam') return this.handoff();
    const action=await this.alter(out,result);
    if (!live()) return null;
    if (g.exam || g.locked()) return this.handoff();
    if (action==='timeout') g.n.clock.fire(8000);
    if (action==='drop' || !g.receive(turn,result) || action==='noFollow') return this.failure(turn);
    this.trace.push('exit:302');
    return {status:302,headers:{Location:entry},body:''};
  }
  async document(meta,form) {
    const g=this.gate, {win}=g, {path,method}=meta;
    if (meta.type!=='Document' || path===out && (method!=='GET' || g.active)) return null;
    const version=++this.version;
    const live=()=>this.version===version && g.win===win;
    if (path===out && method==='GET') return this.logout(meta,live);
    if (path!==entry && path!=='/login' || method!==(path===entry?'GET':'POST')) return null;
    const turn=g.active;
    if (g.locked()) g.takeover();
    if (g.exam && (path!==entry || g.n.exiting())) return this.handoff(true);
    if (!g.exam && g.unresolved) {
      const access=await this.send({op:'access'});
      if (!live()) return null;
      if (access.state==='exam') g.takeover();
      else { this.retry=true; return this.ui.uncertain(); }
    }
    if (!g.exam && g.pending && !g.follow(turn,meta)) return this.failure(turn);
    if (turn && !g.exam) this.trace.push('exit:follow');
    if (this.login) {
      const previous=this.login;
      this.login=null;
      if (meta.redirectedRequestId!==previous.requestId || meta.networkId!==previous.networkId ||
          path!==entry) return this.ui.blocked();
    }
    const target=origin+path;
    if (!win.frame(target)) return this.ui.blocked();
    const req=win.begin(target,'mainFrame',method);
    if (!req.allowed) return this.ui.blocked();
    const headers=req.headers({}).requestHeaders;
    const result=await this.send({op:'main',path,headers,form});
    const action=await this.alter(path,result,form);
    if (!live()) return null;
    if (g.locked() && !g.exam) return this.handoff();
    const response=req.receive(result.status,result.headers);
    if (path===entry && (g.exam || result.state==='exam')) {
      if (result.state==='exam') {
        assert.equal(result.status,302);
        assert.deepEqual(result.headers.Location,[exam.slice(origin.length)]);
        assert(!prevented(win.wc,'will-redirect',{url:exam,isMainFrame:true}));
        this.trace.push('home:exam');
      }
      return this.handoff(true);
    }
    if (action==='drop' || response.cancel) return turn?this.failure(turn):this.ui.blocked();
    if (path==='/login') {
      if (!exact(result) || g.pending) return this.ui.blocked();
      this.login=meta;
      return {status:302,headers:{Location:entry},body:''};
    }
    if (turn && (result.status!==200 || result.state!=='guest')) return this.failure(turn);
    if (result.status!==200 || !['desk','guest'].includes(result.state)) return this.ui.blocked();
    const mount=await this.send({op:'mount',expected:result.state,confirmed:!!turn});
    if (!live()) return null;
    if (mount.state==='exam' || g.locked()) return this.handoff();
    if (turn) {
      if (!g.finish(turn,result,mount)) return this.failure(turn);
      this.trace.push('exit:anonymous');
      this.retry=false;
    }
    if (mount.state!==result.state || mount.status) return this.ui.blocked();
    win.commit(home);
    const body=mount.state==='guest'?this.ui.guest(mount.choice):mount.body;
    return html(body,response.responseHeaders['Content-Security-Policy'][0]);
  }
  async mock(path,method,token,body) {
    const g=this.gate, version=this.version;
    if (g.exam || g.n.exiting() || g.active || g.locked()) {
      return {state:g.exam || g.locked()?'exam':'stale',status:403,headers:{},body:'{}'};
    }
    const result=await this.send({op:'mock',path,method,token,body});
    if (path==='/change') this.writes.push([body.scope,body.action,result.status]);
    const action=await this.alter(path,result,body);
    if (action==='drop' || this.version!==version) return null;
    if (token && result.state==='mock') {
      const state=await this.send({op:'check',token});
      if (state!=='desk') return {state,status:403,headers:{},body:'{}'};
    }
    assert(!result.body.includes('PRIVATE_SENTINEL'));
    return result;
  }
}
module.exports={Host,pipe,create:async lang=>new Host(await native(),lang)};
