'use strict';
// Isolated adapter over the real session/window hooks. Only the test parent
// holds the request objects and evaluates redirect and landing evidence.
const {home, origin, logout, exam} = require('../desksession/native.cjs');
const entry = new URL(home).pathname, out = entry+'logout';

function exact(response) {
  const fields = Object.entries(response.headers || {}).filter(([k])=>k.toLowerCase()==='location');
  const values = fields[0]?.[1];
  return response.status===302 && fields.length===1 && Array.isArray(values) &&
    values.length===1 && [home,entry].includes(values[0]);
}

class Exit {
  constructor(native) {
    this.n = native;
    this.pending = this.unresolved = this.exam = false;
    this.open();
  }
  open() {
    this.win = this.n.open();
    this.active = null;
    if (this.locked()) this.takeover();
    if (this.exam) return entry;
    if (this.unresolved) return entry; // display a decision, never replay
    return this.pending || this.n.exiting() ? out : entry;
  }
  close() {
    if (!this.win.close()) return false;
    this.fail(this.active);
    this.win = null;
    return true;
  }
  locked() {
    return !this.n.get('exam').withinExam(this.n.session,origin,logout,'mainFrame');
  }
  takeover() {
    this.exam = true;
    this.fail(this.active);
    return entry;
  }
  note(event) {
    if (event==='uncertain') this.unresolved=true;
    if (event==='settled') this.unresolved=false;
    if (event==='intent') this.pending=true;
  }
  begin(meta) {
    if ((meta.path!==undefined && meta.path!==out) || (meta.method!==undefined && meta.method!=='GET') ||
        (meta.type!==undefined && meta.type!=='Document') || this.exam || this.locked() || this.unresolved || this.active ||
        !meta.requestId || !meta.networkId || !this.win?.frame(logout)) return null;
    this.pending = true;
    const req = this.win.begin(logout);
    if (!req.allowed) return null;
    const {requestId,networkId}=meta;
    return this.active = {req,requestId,networkId,phase:'request'};
  }
  live(turn,phase) {
    return !!turn && this.active===turn && turn.phase===phase && !this.exam && !this.locked();
  }
  fail(turn) {
    if (turn && turn===this.active) {
      this.active = null;
      turn.req.fail();
    }
    return false;
  }
  receive(turn,result) {
    if (!this.live(turn,'request')) return false;
    // The HTTP lab handler reads one case-insensitive Location key. Reject
    // duplicate spellings before it can clear the synthetic exam journal.
    if (Object.keys(result.headers || {}).filter(k=>k.toLowerCase()==='location').length>1)
      return this.fail(turn);
    if (turn.req.receive(result.status,result.headers).cancel || !exact(result) ||
        !this.n.exiting()) return this.fail(turn);
    turn.phase='redirect';
    return true;
  }
  follow(turn,meta) {
    if (!this.live(turn,'redirect') || meta.redirectedRequestId!==turn.requestId ||
        meta.networkId!==turn.networkId || meta.path!==entry || meta.method!=='GET' ||
        meta.type!=='Document' || !this.n.exiting()) return false;
    // Only a real matching redirected request may emit this native event.
    turn.req.redirect(home);
    if (this.n.exiting()) return this.fail(turn);
    turn.phase='landing';
    return true;
  }
  finish(turn,landing,mount) {
    if (!this.live(turn,'landing') || this.n.exiting()) return false;
    if (landing.status!==200 || landing.state!=='guest' || mount.state!=='guest' || !mount.choice)
      return this.fail(turn);
    this.active=null;
    this.pending=false;
    return true;
  }
}

module.exports={Exit,exact,entry,out,origin,home,logout,exam};
