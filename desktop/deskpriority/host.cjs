'use strict';
const assert=require('node:assert/strict');
const {native,prevented}=require('../desksession/native.cjs');
const {Exit,exact,origin,entry,out,home}=require('../deskexit/session.cjs');
const {html}=require('../deskexit/views.cjs');
const {pipe}=require('./transport.cjs');
const {screens}=require('./screens.cjs');

const seat=path=>/^\/practice\/desktop\/exams\/[1-9]\d{0,14}$/.test(path);
const denied=state=>({state,status:403,headers:{},body:'{}'});
const redirect=path=>({status:302,headers:{Location:path},body:''});
const matches=(before,meta)=>before && meta.path===before.next &&
  before.networkId && before.networkId===meta.networkId && before.requestId===meta.redirectedRequestId;
const scope='X-Desktop-Exam-Scope', status='X-Desktop-Exam';

class Host {
  constructor(n,lang) {
    this.lang=lang;
    this.gate=new Exit(n);
    this.child=pipe(lang);
    this.send=packet=>{
      if (packet.op==='control') this.revision++;
      return this.child.send(packet);
    };
    this.ui=screens(lang);
    this.calls=[]; this.trace=[]; this.writes=[]; this.hooks=[];
    this.version=0;
    this.revision=0;
    this.dispatched=false;
    this.next=null;
    this.stage=null;
    this.token=null;
    this.leaving=false;
    this.retry=false;
    this.draft=false;
    this.issue=false;
  }
  once=(path,fn)=>this.hooks.push({path,fn});
  control=async(name,...args)=>{
    assert.deepEqual(await this.send({op:'control',name,args}),{ok:true});
  };
  async alter(path,result,body) {
    const at=this.hooks.findIndex(h=>h.path===path);
    if (at>=0) return this.hooks.splice(at,1)[0].fn(result,body);
  }
  note(value) {
    if (this.gate.exam || this.stage || !this.token) return;
    if (value==='trial') this.draft=true;
    if (['settled','uncertain','intent'].includes(value)) this.gate.note(value);
  }
  block(reason) {
    this.trace.push('hold:'+reason);
    this.retry=reason==='exit';
    const pinned=this.gate.locked() && seat(this.stage?.path) &&
      this.gate.win.wc.getURL()===origin+this.stage.path;
    return this.ui.block(reason,this.issue || this.gate.unresolved,pinned?this.stage.path:entry);
  }
  takeover() {
    const g=this.gate;
    this.issue ||= g.unresolved;
    g.takeover();
    this.token=null;
    return !g.n.exiting();
  }
  handoff() {
    if (!this.takeover()) return this.block('locked');
    // Only a neutral return to HOME. No guessed seat or synthetic exam redirect.
    this.trace.push('return:home');
    return html('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url='+entry+
      '"><a href="'+entry+'">'+(this.lang==='zh'?'重新核对考试入口':'Check exam entrance')+'</a>');
  }
  fail(turn) {
    this.gate.fail(turn);
    return this.block('exit');
  }
  async logout(meta,live) {
    const g=this.gate;
    g.pending=true;
    const before=await this.send({op:'access'});
    if (!live()) return null;
    if (before.state==='exam' || g.exam || g.locked()) return this.handoff();
    // A reload of the failure document has the same URL as the action.
    // Require a fresh top-frame link activation, never URL equality alone.
    if (this.retry && !meta.explicitRetry) return this.block('exit');
    if (await this.alter('before-exit',before)==='drop') return this.block('exit');
    const {turn,result}=await this.child.exclusive(async ask=>{
      const result=await ask({op:'access'});
      if (!live() || g.locked() || g.exam || result.state==='exam' ||
          !(result.state==='desk' || result.state==='guest' && this.retry && this.dispatched) ||
          (g.unresolved || g.n.exiting()) && !this.retry)
        return {result};
      if (this.retry) g.note('settled');
      this.retry=false;
      const turn=g.begin(meta);
      if (!turn) return {result};
      this.dispatched=true;
      this.trace.push('native:logout');
      const headers=turn.req.headers({}).requestHeaders;
      return {turn,result:await ask({op:'main',path:out,headers})};
    });
    if (!live()) return null;
    if (result.state==='exam' || g.exam || g.locked()) return this.handoff();
    if (!turn) return this.block(['guest','changed'].includes(result.state)?'changed':'exit');
    const action=await this.alter(out,result);
    if (!live()) return null;
    if (action==='timeout') g.n.clock.fire(8000);
    if (action==='drop' || !g.receive(turn,result) || action==='noFollow') return this.fail(turn);
    this.trace.push('exit:302');
    return redirect(entry);
  }
  follow(meta,request,result) {
    const locations=result.headers.Location;
    const path=locations?.[0];
    if (result.status!==302 || locations?.length!==1 || !seat(path) ||
        prevented(this.gate.win.wc,'will-redirect',{url:origin+path,isMainFrame:true}))
      return this.block('exam');
    this.next={...meta,next:path};
    request.redirect(origin+path);
    this.trace.push(meta.path===entry?'home:exam':'exam:next');
    return redirect(path);
  }
  async document(meta,form) {
    const {path,method,type}=meta, g=this.gate, win=g.win;
    if (type!=='Document' || !win || !meta.requestId || !meta.networkId ||
        method!==(path==='/login'?'POST':'GET') ||
        (![entry,out,'/login'].includes(path) && !seat(path))) return null;
    // A locked exam can reload its own URL, including to receive "finished".
    // A different navigation must not even invalidate this document.
    const reload=this.stage?.path===path && seat(path) && !meta.redirectedRequestId;
    if (seat(path) && !reload && !matches(this.next,meta)) return null;
    if (g.locked() && !reload && !matches(this.next,meta)) return null;
    if (path===out && (this.leaving || g.active || this.stage)) return null;
    if (this.leaving) return null;
    const version=++this.version;
    const live=()=>this.version===version && g.win===win;
    this.token=null;
    if (path===out) {
      this.leaving=true;
      try { return await this.logout(meta,live); }
      finally { this.leaving=false; }
    }
    const turn=g.active;
    const previous=this.next;
    this.next=null;
    if (g.n.exiting() && !turn) {
      const state=await this.send({op:'access'});
      if (!live()) return null;
      if (state.state==='exam' || g.exam) return this.handoff();
      return this.block('exit');
    }
    if (turn) {
      if (!g.follow(turn,meta)) return this.fail(turn);
      this.trace.push('exit:follow');
    } else if (previous && !matches(previous,meta)) return this.block('unavailable');
    if (path==='/login' && (g.pending || g.exam)) return this.block('changed');
    if (seat(path)) return this.examPage(meta,live);
    const target=origin+path;
    if (!win.frame(target)) return this.block('unavailable');
    const request=win.begin(target,'mainFrame',method);
    if (!request.allowed) return this.block('unavailable');
    const headers=request.headers({}).requestHeaders;
    const result=await this.send({op:'main',path,headers,form});
    const action=await this.alter(path,result,form);
    if (!live()) return null;
    if (action==='drop') return turn?this.fail(turn):this.block('unavailable');
    const response=request.receive(result.status,result.headers);
    if (response.cancel) return turn?this.fail(turn):this.block('unavailable');
    if (path==='/login') {
      if (!exact(result)) return this.block('changed');
      this.next={...meta,next:entry};
      request.redirect(home);
      return redirect(entry);
    }
    if (result.state==='exam') {
      if (!this.takeover()) return this.block('locked');
      return this.follow(meta,request,result);
    }
    if (turn && (result.state!=='guest' || result.status!==200)) return this.fail(turn);
    if (g.exam || g.locked()) {
      // No general path out of the rehearsal after an exam takes over.
      // In particular never offer an unusable logout link from preparation.
      if (result.state==='desk') return this.block('review');
      if (result.state==='guest' || result.state==='changed') return this.block('changed');
      return this.block('exam');
    }
    if (!turn && (g.pending || g.unresolved)) return this.block('exit');
    if (!['desk','guest'].includes(result.state))
      return this.block(result.state==='changed'?'changed':'unavailable');
    const mount=await this.send({op:'mount',expected:result.state,confirmed:!!turn});
    if (!live()) return null;
    if (mount.state==='exam') return this.handoff();
    if (turn) {
      if (!g.finish(turn,result,mount)) return this.fail(turn);
      this.trace.push('exit:anonymous');
      this.retry=this.issue=this.draft=this.dispatched=false;
    }
    if (mount.state!==result.state || mount.status) return this.block('changed');
    win.commit(home);
    this.token=mount.token;
    return html(mount.state==='guest'?this.ui.guest(mount.choice):mount.body,
      response.responseHeaders['Content-Security-Policy'][0]);
  }
  async examPage(meta,live) {
    const {win}=this.gate, {path}=meta, url=origin+path;
    if (!this.takeover() || !win.frame(url)) return this.block('locked');
    const request=win.begin(url);
    if (!request.allowed) return this.block('exam');
    const headers=request.headers({}).requestHeaders;
    const revision=this.revision;
    let result=await this.send({op:'exam',path,headers});
    const action=await this.alter(path,result);
    if (!live()) return null;
    if (action==='drop') return this.block('exam');
    // A delayed main-frame read can cross expiry, re-login or replacement.
    // Re-read the same server-selected URL before delivering any such page.
    if (this.revision!==revision) {
      result=await this.send({op:'exam',path,headers});
      if (!live()) return null;
    }
    const state=result.headers[status]?.[0];
    const response=request.receive(result.status,result.headers);
    if (response.cancel) return this.block('exam');
    if (result.status===302 && state==='finished' && !this.gate.locked()) {
      this.trace.push('finished:'+path);
      this.stage=null;
      return this.follow(meta,request,result);
    }
    if (result.status===401 || result.status===403) return this.block('changed');
    if (result.status!==200 || !result.headers[scope] ||
        this.gate.locked()!==(state==='active')) return this.block('exam');
    const config=JSON.parse(result.body.match(/data-exam='([^']+)'/)[1]);
    if (!!config.started && state!=='active' && state!=='finished') return this.block('exam');
    this.stage={path,state:state || 'preparation',section:config.section};
    this.trace.push(this.stage.state+':'+path);
    win.commit(url);
    let body=result.body;
    if (this.issue || this.draft) {
      const note=this.issue?this.ui.notes:this.ui.info;
      body=body.replace('<main>','<main><p id="priorityNotice" role="status">'+note+'</p>');
    }
    return html(body,response.responseHeaders['Content-Security-Policy'][0]);
  }
  async mock(path,method,token,body) {
    const version=this.version, g=this.gate;
    if (g.exam || g.locked()) return denied('exam');
    if (g.n.exiting()) return denied('locked');
    if (this.leaving || g.active || token && token!==this.token) return denied('stale');
    const probe=path==='/priority' && method==='GET';
    const result=await this.send(probe?{op:'probe',token}:{op:'mock',path,method,token,body});
    if (version===this.version && result.state==='exam') this.takeover();
    if (path==='/change') this.writes.push([body.scope,body.action,result.status]);
    const action=await this.alter(path,result,body);
    if (version!==this.version || action==='drop') return null;
    let state=result.state;
    if (token && ['desk','mock','closed'].includes(state)) {
      const current=await this.send({op:'check',token});
      if (current!=='desk') state=current;
    }
    if (version!==this.version) return null;
    if (state==='exam' || g.exam || g.locked()) { this.takeover(); return denied('exam'); }
    if (!['desk','mock'].includes(state)) return denied(state);
    assert(!result.body.includes('PRIVATE_SENTINEL'));
    return result;
  }
}
module.exports={Host,pipe,create:async lang=>new Host(await native(),lang)};
