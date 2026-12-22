'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {route,monitor,playbackProven,handover,outage}=require('./wire.cjs');

const origin='http://127.0.0.1:12345';
const url=origin+'/practice/desktop/exams/7';
const interruption={route:'reading-event',method:'POST',resource:'xhr',sent:10,at:12,
  status:null,plannedSend:true,planned:true,error:'ERR_CONNECTION_RESET'};
const tracks=[1,2,3,4].map(part=>({part,first:0,last:10000,duration:10,started:part*11000,
  ended:part*11000+10000,midpoint:5020,updates:38,rateChanges:0}));
const open={route:'media',method:'GET',resource:'media',part:1,status:206,error:'ERR_FAILED',
  sent:11000,response:11002,at:11005,plannedSend:false,planned:false,
  playback:{source:1,position:0,ms:11010,mediaError:0}};
const ok={...open,sent:11008,response:11010,at:11012,error:null};
const accepted=(first=open,second=ok,t=tracks,errors=[])=>handover(first,[first,second],t,10,errors);

test('only same-origin exact route, no path data in categories',()=>{
  assert.deepEqual(route(origin,url+'/reading/event'),{route:'reading-event'});
  assert.deepEqual(route(origin,url+'/listening/audio/4'),{route:'media',part:4});
  for(const bad of [url+'/reading/event?x',url+'/reading/event/',url.replace('12345','12346')+'/reading/event',
     url+'/reading/audio/1',url+'/reading/submit',url+'/listening/event',url+'/listening/audio/5']){
    const tag=route(origin,bad);
    assert(!outage({...interruption,...tag}));
    assert.notEqual(tag.route,'media');
  }
});
test('only controlled offline reading event transport failures can await DB reconciliation',()=>{
  assert(outage(interruption));
  assert(outage({...interruption,error:'ERR_CONNECTION_REFUSED'}));
  for(const mutation of [{planned:false},{plannedSend:false},{sent:null},{status:503},{resource:'other'},
    {method:'GET'},{route:'external'},{route:'reading-save'},{route:'listening-event'},
    {error:'ERR_FAILED'},{error:'ERR_ABORTED'},{error:'ERR_BLOCKED_BY_CLIENT'}])
    assert(!outage({...interruption,...mutation}));
});
test('one failed opening needs a fresh successful same-part 206',()=>{
  assert(accepted());
  for(const mutation of [{route:'other'},{resource:'xhr'},{method:'POST'},{sent:null},{response:null},
    {status:200},{planned:true},{plannedSend:true},{playback:null},{playback:{...open.playback,source:2}},
    {playback:{...open.playback,mediaError:2}},{playback:{...open.playback,position:5000}}]){
    assert(!accepted({...open,...mutation}));
    if(!mutation.playback?.position) assert(!accepted(open,{...ok,...mutation}));
  }
  assert(!accepted({...open,error:'ERR_CONNECTION_RESET'}));
  assert(!handover(open,[open],tracks,10,[]));
  assert(!accepted(open,{...ok,part:2}));
  assert(!accepted(open,{...ok,sent:15200}));
  assert(!accepted(open,{...ok,error:'ERR_FAILED'}));
  assert(!handover(open,[ok,open,ok],tracks,10,[]));
});
test('no exception for incomplete, sped-up, errored, or out-of-order tracks',()=>{
  assert(playbackProven(tracks,10,[]));
  assert(!accepted(open,ok,tracks,[{code:2}]));
  assert(!accepted(open,ok,tracks.slice(0,3)));
  for(const mutation of [{last:9999},{ended:0},{ended:44001},{first:2400},{updates:1},{rateChanges:1},
      {part:1},{midpoint:0},{started:43000,ended:53000,part:3}]){
    assert(!accepted(open,ok,[...tracks.slice(0,3),{...tracks[3],...mutation}]));
  }
});
test('only terminal error callback creates failure, sanitized evidence retains HTTP start status',async()=>{
  const report={};
  const wire=monitor(origin,{executeJavaScript:async()=>null},()=>false,report,()=>{});
  const request={id:5678,url:url+'/listening/audio/1',method:'GET',resourceType:'media',
    requestHeaders:{example:'NEVER'},uploadData:['NEVER'],responseHeaders:{example:'NEVER'}};
  wire.sent(request);
  wire.response({...request,statusCode:206});
  wire.terminal({...request,error:'net::ERR_FAILED'},true);
  wire.sent(request);
  wire.response({...request,statusCode:206});
  wire.terminal({...request,error:'net::OK',statusCode:206});
  await wire.drain();
  const encoded=JSON.stringify(report);
  for(const key of ['NEVER','127.0.0.1','/exams/','5678','Headers','uploadData']) assert(!encoded.includes(key));
  assert.deepEqual(report.network.map(r=>[r.error,r.status]),[['ERR_FAILED',206],[null,206]]);
});
