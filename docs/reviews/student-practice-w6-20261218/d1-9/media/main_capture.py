import sys, shutil, json, contextlib, importlib.util, fcntl
from pathlib import Path

source=Path('/ORIGINAL_TREE/d1-8')
d=source/'docs/reviews/student-practice-w6-20261218/d1-8'
out=Path(sys.argv[1])
assert out.is_absolute() and out.resolve()==out and not out.exists()
out.mkdir(mode=0o700)
choice=sys.argv[2]
assert choice in ('before','after')
current=source if choice=='before' else Path('/ORIGINAL_TREE/d1-9')
suite=d if choice=='before' else current/'docs/reviews/student-practice-w6-20261218/d1-9'
sys.path.insert(0,str(suite))
import lab
# Keep the original synthetic 40 + 40 pair and the exact D1.8 short-case assertions.
def load_file(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
check=load_file("baseline_check",d/"check.py")
old_pair=load_file("baseline_pair",d/"pair.py")
assert lab.ROOT==current and check.DESKTOP==current/"desktop"
lab.pair=old_pair
assert lab.candidate is check.candidate
assert not (current/".env").exists()
temp=check.LAB
original=check.process
driver=temp/'driver.cjs'
script=(d/'driver.cjs').read_text()
def change(a,b):
    global script
    assert script.count(a)==1,a
    script=script.replace(a,b)
change("path.resolve(__dirname, '../../../../desktop')",json.dumps(str(current/'desktop')))
for name in ('wire','signals','native'):
    change("'./"+name+".cjs'",json.dumps(str(d/(name+'.cjs'))))
change("async function start(listening) {",r"""
async function capture(id) {
  for (const [suffix,w,h] of [['',1280,840],['-compact',1024,700]]) {
    win.setSize(w,h,false);
    await wait('innerWidth === '+w);
  if(win.isVisible()||win.isFocused()||!wc.getURL().startsWith(origin+'/practice/desktop/'))throw Error('unexpected page');
  await run("document.fonts.ready.then(()=>true)");
  // A hidden macOS window can still be presenting the previous frame.
  wc.invalidate();
  await wc.capturePage(undefined,{stayHidden:true});
  await sleep(425);
  const metrics=await run(`(()=>{
    const h=document.documentElement, visible=e=>e.getClientRects().length>0;
    return {width:innerWidth,height:innerHeight,sw:h.scrollWidth,sh:h.scrollHeight,
      reduced:matchMedia('(prefers-reduced-motion:reduce)').matches,
      entry:[...document.querySelectorAll('#examSchedule a b, #examSchedule a small,#examSchedule a .tt')].filter(visible).map(e=>[e.tagName,e.clientWidth,e.scrollWidth,e.clientHeight,e.scrollHeight]),
      anim:document.getAnimations().filter(x=>x.playState==='running').length, frame:[...document.querySelectorAll('#examSchedule,#examSchedule a,#guard,#save,#clock,#manual,#player,#start,#prepare,#retry,#intro,#blocked,footer,nav,#count,#units')].filter(visible).map(e=>{
        const r=e.getBoundingClientRect(),s=getComputedStyle(e);
        return [e.id||e.tagName,Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height),s.fontSize,s.color];
      }),over:[...document.querySelectorAll('body,header,aside,main,nav,footer,button,.panel,.unit,article')].filter(e=>visible(e)&&e.scrollWidth>e.clientWidth+2).map(e=>e.id||e.tagName)};
  })()`);
  const p=await wc.capturePage(undefined,{stayHidden:true});
  assert(!p.isEmpty()&&!win.isVisible()&&!win.isFocused());
  const base=path.join(lab,id+suffix);
  fs.writeFileSync(base+'.json',JSON.stringify(metrics));
  fs.writeFileSync(base+'.png',p.toPNG());
  }
  win.setSize(1280,840,false);
  await wait('innerWidth === 1280');
}
async function start(listening) {""")
change("  if(listening) {","  await capture(listening?'02-check':'05-read-check');\n  if(listening) {")
change("  await click('#start');","  if(listening) await capture('03-ready');\n  await click('#start');")
change("  await click('#examSchedule a');","  await see('#examSchedule a');\n  await capture('01-desk');\n  await click('#examSchedule a');")
change("  await fill(true);","  await capture('04-listen');\n  await fill(true);")
change("  await fill(false);","  await capture('06-read');\n  await fill(false);")
change("    await request('restart');","    await capture('07-offline');\n    await request('restart');")
change("  mark('first-lock');","  await capture('08-locked');\n  mark('first-lock');")
change("  result.receipt=true;","  await capture('09-receipt');\n  result.receipt=true;")
change("let win, wc, wire, disconnected=false;", "let win, wc, wire, disconnected=false; let lastEvent=0, pendingEvents=new Set();")
change("    wire.sent(d);","    wire.sent(d); if(d.url.endsWith('/event'))pendingEvents.add(d.id);")
change("    const row=wire.terminal(d);","    if(pendingEvents.delete(d.id))lastEvent=performance.now(); const row=wire.terminal(d);")
change("    const row=wire.terminal(d,true);","    if(pendingEvents.delete(d.id))lastEvent=performance.now(); const row=wire.terminal(d,true);")
change("  assert(result.lockedClockDrop>0);","  assert(result.lockedClockDrop>0);\n  const since=performance.now();\n  await until(()=>lastEvent>since && pendingEvents.size===0 && performance.now()-lastEvent>145,9500);")
if choice=='after':
    # This is a fresh test driver. It never sends input to the user's active application.
    change_marker="  result.receipt=true;"
    assert script.count(change_marker)==1
    script=script.replace(change_marker,r"""
  const compare={};
  for(const key of ['reading','listening']) {
    await click('[data-check="'+key+'"]');
    await wait("document.activeElement?.id === 'check-"+key+"'");
    const headline=await run("document.activeElement.getBoundingClientRect().top");
    assert(headline>=0 && headline<200);
    compare[key]=Math.round(headline);
  }
  result.headingFocus=compare;
  result.receipt=true;
""")
    assert script.count("  mark('second-lock');")==1
    script=script.replace("  await signals.leave(mode==='seconds'?3:4,2500);",r"""
  result.afterUnlock=await run("!document.querySelector('#desk').hidden && !document.querySelector('#notice').textContent.includes('请等待解锁') && document.querySelector('#answered').value===40");
  assert(result.afterUnlock);
  await signals.leave(mode==='seconds'?3:4,2500);""")
    assert "result.afterUnlock=" in script
    script=script.replace("  await capture('04-listen');",r"""
  await capture('04-listen');
  result.choice=await run(`(()=>{
    const el=document.createElement('section');
    el.hidden=false;
    el.setAttribute("aria-hidden","true");
    el.innerHTML=DesktopExamPaper.groupHtml({title:'',response_layout:'combined_multi',max_selections:2,bank:[{key:'A',text:'Apple'},{key:'B',text:'Banana'}],questions:[{id:'1',number:1},{id:'2',number:2}]},'',{});
    document.querySelector('#units article').appendChild(el);
    try {
      const labels=[...el.querySelectorAll('[data-limit] label')];
      return {names:labels.map(l=>l.querySelector('input').getAttribute('aria-label')),rows:labels.map(l=>Math.round(l.getBoundingClientRect().top))};
    } finally {el.remove()}
  })()`);
  assert(result.choice.rows[1]>result.choice.rows[0]&&result.choice.names[0].includes("Apple")&&result.choice.names[1].includes("Banana"));
""")
driver.write_text(script)
@contextlib.contextmanager
def process(entry):
    assert entry==d/'driver.cjs'
    with original(driver) as child:
        yield child
if choice=='after':
    old_candidate=check.candidate
    @contextlib.contextmanager
    def measured(report):
        report.update(outages=[],unlocks=0)
        assert report["mode"]=="short"
        report["mode"]="online"  # D1.9 short-case seed, also 60 s per subject
        with old_candidate(report) as triple:
            report["mode"]="short"
            yield triple
            # D1.9 checks the child count according to the observed server stops and unlock.
            assert report["beforeReconnect"]["locks"]==0 and report["afterReconnect"]["locks"]==1
            assert report["events"]["unlock"]==1 and report["client"]["offlineFailures"]>0
            report.update(outages=[report["client"]["offlineClockDrop"]],unlocks=report["events"]["unlock"])
    check.candidate=measured
    f_lock=(suite/'check.py').open()
    fcntl.flock(f_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    print('D19_VISUAL_SNAPSHOT',lab.PATCHES['export'])
check.process=process
sys.argv=['check.py','--short']
try:
    check.main()
finally:
    for p in sorted(temp.glob('[0-9][0-9]-*')):
        if p.suffix in ('.png','.json') and p.is_file() and not p.is_symlink():
            shutil.copyfile(p,out/p.name)
            print("CAPTURE",p.name,p.stat().st_size)
