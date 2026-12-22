> **D1.10 历史记录** · 对应交接提交 b055c22c7198。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# 返回顺序补充检查

下面的命令在本树根目录使用已编译 monitor 和正式页面的 DesktopExamGuard。窗口与电源为 Node EventEmitter，IPC 替身只转发与 preload 相同的固定字段。这个检查验证聚合逻辑，与真实 Electron 证据分开。六路信号全部触发后，对 720 种排列逐一发送返回。窗口、电源和文档可见返回各发送两次。每种排列都必须等到最后一项才结束离开，只有一对 hidden / visible 及一个 blur。销毁后不留电源监听器。

```bash
node - <<'JS'
const assert=require('node:assert/strict');
const {EventEmitter}=require('node:events');
const {monitor}=require('./desktop/dist/main/exam');
require('./static/js/desktop_exam_guard.js');
function* permutations(list) {
  if(!list.length) yield [];
  for(const name of list) for(const suffix of permutations(list.filter(x=>x!==name)))yield [name,...suffix];
}
let total=0;
for(const back of permutations(['focus','show','restore','unlock-screen','resume','document'])){
  const power=new EventEmitter(), win=new EventEmitter(), wc=win.webContents=new EventEmitter();
  const doc=new EventTarget(),page=new EventTarget(),events=[];
  const origin='http://127.0.0.1:32844';
  wc.session={}; wc.getURL=()=>origin+'/practice/desktop/exams/4';wc.isDestroyed=win.isDestroyed=()=>false;
  const watcher=DesktopExamGuard.watch({doc,win:page,active:()=>true,exempt:()=>false,warn:()=>{},send:k=>events.push(k)});
  wc.send=(channel,away,stamp,asleep,powerEdge)=>page.dispatchEvent(new CustomEvent(channel,{detail:JSON.stringify({away,stamp,asleep,powerEdge})}));
  monitor(win,origin,power);
  const hide=x=>{doc.hidden=x;doc.dispatchEvent(new Event('visibilitychange'));};
  win.emit('blur');win.emit('minimize');win.emit('hide');power.emit('lock-screen');power.emit('suspend');hide(true);
  for(const k of back){
    assert(watcher.away());
    if(k==='document') {hide(false);hide(false);}else for(let i=0;i<2;i++) (k==='resume'||k==='unlock-screen'?power:win).emit(k);
  }
  assert(!watcher.away());assert.deepEqual(events,['blur','hidden','visible']);
  wc.emit('destroyed');assert.deepEqual(power.eventNames(),[]);
  total++;
}
console.log('D110_FOREGROUND_PERMUTATIONS_OK',total);
JS
```

本次输出为 `D110_FOREGROUND_PERMUTATIONS_OK 720`。
