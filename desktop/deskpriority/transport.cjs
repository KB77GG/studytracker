'use strict';
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {join}=require('node:path');

// A single client. All simulated teacher changes also join this queue.
// An exclusive callback may do the last admission read, native begin and
// dispatch without any other packet (including "run") interleaving.
function pipe(lang) {
  const child=spawn(process.env.P,['-IB',join(__dirname,'bridge.py'),'--offline-fixture',lang],
    {stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const exit=new Promise(resolve=>child.once('exit',resolve));
  async function ask(value) {
    child.stdin.write(JSON.stringify(value)+'\n');
    const line=await lines.next();
    assert(!line.done,'Flask fixture stopped');
    return JSON.parse(line.value);
  }
  let queue=Promise.resolve();
  const exclusive=fn=>queue=queue.then(()=>fn(ask));
  return {exclusive,send:value=>exclusive(ask=>ask(value)),async close(){
    try { await queue; } finally { child.stdin.end(); assert.equal(await exit,0); }
  }};
}
module.exports={pipe};
