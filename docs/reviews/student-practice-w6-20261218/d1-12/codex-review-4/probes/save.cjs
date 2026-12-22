const shell = require(process.argv[2]);
const status={dataset:{},setAttribute(){}};
const win={location:new URL("http://localhost/exam/1/session/synthetic/reading"),setTimeout,clearTimeout,addEventListener(){},history:{pushState(){},replaceState(){}},document:{getElementById:()=>null,documentElement:{dataset:{}},querySelectorAll:()=>[],querySelector:s=>s==='[data-practice-save-status]'?status:null,addEventListener(){}}};
const wait=t=>new Promise(r=>setTimeout(r,t));
(async()=>{
let ack, answer="old";
const pending=new Promise(r=>ack=r), sent=[];
const ui=shell.init({fallbackUrl:'/exam/1',fallbackMode:'mock_exam_process',save:async reason=>{sent.push(answer);await pending;return true}},win);
ui.markDirty(); await wait(500); answer="latest";ui.markDirty();await wait(500);ack();await wait(540); await ui.flush("exit");console.log({answer,sent,status:status.textContent})
})();
