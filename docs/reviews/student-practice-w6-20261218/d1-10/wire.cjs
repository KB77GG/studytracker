'use strict';
// Fixed categories only. Never persist an address, request ID, headers, or body.
function route(origin,url) {
  if(!url.startsWith(origin+'/')) return {route:'external'};
  const p=url.slice(origin.length);
  const exam=/^\/practice\/desktop\/exams\/[1-9]\d{0,14}(?:\/(reading|listening)\/(event|save|resume|prepare|start|expire|complete|submit|audio\/([1-4])))?$/.exec(p);
  if(exam) return exam[3]?{route:exam[1]==='listening'?'media':'other',part:Number(exam[3])}:
    {route:exam[1]?exam[1]+'-'+exam[2]:'exam'};
  if(p.startsWith('/static/')) return {route:'static'};
  if(p==='/login') return {route:'login'};
  if(p==='/practice/desktop/') return {route:'desk'};
  if(p.startsWith('/api/practice/')) return {route:'practice'};
  return {route:'other'};
}

function monitor(origin,wc,planned,report,save) {
  const inflight=new Map(), pending=new Set();
  const start=performance.now();
  const now=()=>Math.round(performance.now()-start);
  const net=report.network=[];
  function sent(d){
    const tag=route(origin,d.url);
    inflight.set(d.id,{...tag,method:/^(GET|POST|HEAD)$/.test(d.method)?d.method:'other',
      resource:/^(mainFrame|media|xhr|script|stylesheet|image|font)$/.test(d.resourceType)?d.resourceType:'other',
      sent:now(),plannedSend:planned()});
  }
  function response(d){
    const row=inflight.get(d.id);
    if(row) Object.assign(row,{response:now(),status:d.statusCode});
  }
  function terminal(d,failed=false){
    let row=inflight.get(d.id);
    if(!row) {
      sent(d);
      row=inflight.get(d.id);
      row.sent=null;
    }
    inflight.delete(d.id);
    const {route:kind,part}=route(origin,d.url);
    if(kind!==row.route || part!==row.part) row.route='mismatch';
    const code=failed ? (/^net::ERR_[A-Z0-9_]+$/.test(d.error)?d.error.slice(5):'UNKNOWN') : null;
    Object.assign(row,{at:now(),status:d.statusCode || row.status || null,planned:planned(),error:code});
    if(code || row.status>=400 || row.part || row.planned || row.plannedSend || /-(expire|start|complete)$/.test(kind)){
      net.push(row);
      save();
      if(row.part || code) {
        const sample=wc.executeJavaScript(`(()=>{
          const a=document.querySelector('#audio');
          if(!a || !window.d18) return null;
          const t=window.d18.at(-1);
          const source=Number(a.currentSrc.split('/').pop());
          return {source:[1,2,3,4].includes(source)?source:0,part:t?.part||0,position:Math.round(a.currentTime*1000),ms:Math.round(performance.now()),
            ended:t?.ended||null,mediaError:a.error?.code||0};
        })()`).then(value=>{row.playback=value;},()=>{row.playback=null;}).finally(()=>{pending.delete(sample);save();});
        pending.add(sample);
      }
    }
    return row;
  }
  return {sent,response,terminal,drain:()=>Promise.all([...pending])};
}
module.exports={route,monitor};

// A transport failure remains in the report even if the end-to-end proof succeeds.
function outage(row) {
  return row.route==='reading-event' && row.method==='POST' && row.resource==='xhr' &&
    row.sent!=null && row.plannedSend && row.planned && row.status===null &&
    ['ERR_CONNECTION_RESET','ERR_CONNECTION_REFUSED'].includes(row.error);
}
function ranged(row) {
  return row.route==='media' && row.method==='GET' && row.resource==='media' &&
    row.status===206 && row.sent!=null && row.response!=null && !row.planned && !row.plannedSend;
}
function playbackProven(tracks,seconds,mediaErrors) {
  return mediaErrors?.length===0 && tracks?.length===4 && tracks.every((t,i)=>
    t.part===i+1 && t.duration===seconds && t.first>=0 && t.first<1000 &&
    t.updates>seconds && t.midpoint>=500*seconds && t.midpoint<seconds*800 && t.rateChanges===0 &&
    t.last===seconds*1000 && t.ended>t.started && Math.abs(t.ended-t.started-seconds*1000)<5000 &&
    (!i || t.started>=tracks[i-1].ended));
}
function handover(row,net,tracks,seconds,mediaErrors) {
  if(row.error!=='ERR_FAILED' || !ranged(row) || !playbackProven(tracks,seconds,mediaErrors)) return false;
  const part=net.filter(n=>n.part===row.part);
  const next=part[1];
  // Require a single failed opening response followed immediately by another
  // 206 for the same part that finished successfully. No mid-track exceptions.
  return part.length>=2 && part[0]===row && part.slice(1).every(n=>!n.error && ranged(n)) &&
    row.at>=row.response && row.at-row.sent<=1000 && next.sent>=row.at && next.sent-row.at<=1000 &&
    row.playback?.source===row.part && row.playback.mediaError===0 && row.playback.position<1000 &&
    next.playback?.source===row.part && next.playback.mediaError===0 &&
    row.playback.ms<=tracks[row.part-1].started+1000 && next.playback.ms<=tracks[row.part-1].ended;
}
Object.assign(module.exports,{outage,handover,playbackProven,ranged});
