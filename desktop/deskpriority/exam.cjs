'use strict';
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {stripTypeScriptTypes}=require('node:module');
const {origin}=require('../deskexit/session.cjs');

const read=name=>readFileSync(join(__dirname,name),'utf8');
const typescript=read('../src/main/preload.ts');
const preload=stripTypeScriptTypes(typescript,{mode:'transform'})
  .replace(/^import .* from 'electron';/m,'');
const staticFiles=new Set(['css/desktop_exam.css','css/desktop_theme.css',
  ...['practice_table','practice_renderers','simulation_audio','desktop_exam_paper',
    'desktop_exam_guard','desktop_exam'].map(name=>'js/'+name+'.js')].map(path=>'/static/'+path));

// Run the original preload body at the mapped lab location. The private
// closure passes a single fixed journal operation to the native TS handler.
// No IPC object, filesystem or destination chooser is published to the page.
function init() {
  return `(() => {
    if (window!==top) return;
    const bridge={
      on(name,fn) {
        if (name==='exam-focus' || name==='exam-close')
          addEventListener('fixture-'+name,e=>fn({},...e.detail));
      },
      sendSync(name,value) {
        if (name!=='exam-journal') return false;
        const x=new XMLHttpRequest();
        x.open('POST',location.pathname+'/fixture-journal',false);
        x.send(JSON.stringify(value===undefined?null:value));
        return JSON.parse(x.responseText);
      }
    };
    ((ipcRenderer,process,location)=>{ ${preload} })(bridge,{isMainFrame:true},
      new URL('${origin}'+location.pathname));
  })()`;
}

function forward(win,page,errors) {
  const send=win.wc.send.bind(win.wc);
  win.wc.send=(name,...args)=>{
    send(name,...args);
    if (!['exam-focus','exam-close'].includes(name) || page.isClosed()) return;
    const path=new URL(win.wc.getURL()).pathname;
    page.evaluate(({name,args,path})=>{
      if (location.pathname===path)
        dispatchEvent(new CustomEvent('fixture-'+name,{detail:args}));
    },{name,args,path}).catch(e=>{
      if (!page.isClosed() && !/context was destroyed|has been closed/.test(e.message)) errors.push(e.stack);
    });
  };
}

function resource(body,kind,status=200) {
  return {body,status,headers:{'Content-Type':kind,'Cache-Control':'no-store'}};
}

async function examResource(host,path,type,method,headers,data) {
  const {stage,gate,version}=host, {win}=gate;
  if (!stage || win.wc.getURL()!==origin+stage.path) return null;
  if (type==='XHR' && method==='POST' && path===stage.path+'/fixture-journal') {
    if (data!==null && (typeof data!=='string' || data.length>64000)) return null;
    const value=data===null?win.sync('exam-journal'):win.sync('exam-journal',data);
    return resource(JSON.stringify(value),'application/json');
  }
  if (method==='GET' && staticFiles.has(path)) {
    const js=path.endsWith('.js');
    const req=win.begin(origin+path,js?'script':'stylesheet');
    if (!req.allowed || req.headers({}).cancel || req.receive(200).cancel) return null;
    return resource(read('../..'+path),js?'text/javascript':'text/css');
  }
  if (!['Fetch','XHR'].includes(type) || method!=='POST' || !path.startsWith(stage.path+'/'+stage.section+'/')) return null;
  const request=win.begin(origin+path,'xhr','POST');
  if (!request.allowed) return null;
  const actual=request.headers({Origin:origin,'X-Practice-Owner':headers['x-practice-owner']}).requestHeaders;
  // Only the synthetic reading projection and guard requests reach Flask.
  // Submission experiments disconnect *before* delivery. No fake receipt.
  if (host.disconnected || !/\/(prepare|resume|event|save)$/.test(path) ||
      path.endsWith('/listening/prepare')) return null;
  const result=await host.send({op:'exam',path,method,headers:actual,body:data});
  const action=await host.alter(path,result,data);
  if (action==='drop' || version!==host.version || win!==gate.win ||
      request.receive(result.status,result.headers).cancel) return null;
  return resource(result.body,'application/json',result.status);
}
module.exports={init,forward,resource,examResource};
