> **D1.8 历史记录** · 对应交接提交 76fef8695f91。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.8 雅思听读模考独立验收

2026-12-21，Mac arm64，Electron 45.8.2。范围是桌面端本机隔离开发版。对照[执行记录](README.md)及[三轮实施证据](evidence.json)，主审在同一版上独立运行了两个原生窗口场次和一个大音频短场和两个完整时长场次，见[主审证据](MAIN_EVIDENCE.json)。各场均附独立只读抽查，时间字段均采用 UTC。下文时刻为本机时间（UTC+8）。

## 复现与修复

- 执行对话在同一 Mac 上两次复现 D1.7 的窗口漏报。非激活窗口通过 `showInactive` 显示、隐藏约 2.45 秒再恢复。窗口可见状态确实发生变化，但主进程未收到 `hide/show` 事件。第二次同时核到页面也没有可见性变化信号。两次均未计为离开。原生最小化与恢复仍能计次。
- 本轮产品只改 [桌面主进程](../../../../desktop/src/main/exam.ts)。保留原生事件，在服务端确认进行中的对应考试页面，每 150 毫秒核对本窗口可见和最小化状态。从实际显示过的窗口开始，状态变化时补送现有通知。加载主页面时暂停核对，完成加载后重新确认。收卷、离开页面或窗口销毁时停止。窗口重新显示不会清掉尚未恢复的失焦标记。未采集其他应用、屏幕或剪贴板内容。采样接近 2 秒计次边界时存在采样间隔和任务调度带来的误差。
- 主审用相同的模拟窗口状态驱动 D1.7 和 D1.8 编译版，连接实际页面监考模块。没有显隐事件时，旧版本没有上报，新版本发出一组离开与返回。另测失焦与最小化重叠，直到恢复焦点才结束同一次离开，离开考试后不再轮询。此对照为逻辑测试，下面两轮才是 Mac 原生窗口短场。
- 已覆盖真实隐藏、最小化及恢复。窗口在测试期间不接收鼠标输入、不取得键盘焦点。未接管用户的前台工作，也没有操作其他应用。页面会在隐藏时一并发送 `blur`，不能用服务端的该项记录证明实际切换了应用。真实失焦、回焦以及 Cmd+Tab 尚未验收。

## 原生窗口复验

| 验收项 | 第 3 次离开锁定 | 累计满 60 秒锁定 |
| --- | --- | --- |
| 首次锁定时累计 | 3 次，8.640 秒 | 2 次，63.516 秒 |
| 实测原因 | 离开次数达到上限 | 累计离开时间达到上限 |
| 模拟授权解锁后的再次锁定 | 第 4 次离开 | 第 3 次离开 |
| 锁定期间拒绝写入 | 3 次 | 3 次 |
| 断开本机测试服务 | 恢复后补记一次离开 | 全程在线 |
| 听力、阅读时限 | 60 秒、60 秒 | 60 秒、120 秒 |
| 到时收卷延迟 | 3.156 秒、2.177 秒 | 2.904 秒、2.748 秒 |
| 复盘数 | 1 | 1 |

第一次短场在听力期间实测窗口不可见 2.456 秒，服务端记录 2.432 秒，听力未暂停。阅读阶段 0.245 秒内的隐藏恢复未增加有效次数。接着真实最小化、恢复各有一条原生事件，只增加一次离开。离线期间的隐藏恢复与重连后计次也对应。第二次短场的两次有效离开分别记为 2.584 秒和 60.931 秒，未达 3 次便按时长锁定。两次短场均核对了锁定状态能跨刷新保留、授权解锁后恢复 40 道阅读答案、再次离开重锁、到时自动收卷。


## 两场全长模考与网络核查

两次全长均按真实 32 分钟听力和 60 分钟阅读计时。四段自制 WAV 各 450 秒，另留 120 秒检查。Electron 静音、窗口隐藏，离开与恢复用测试信号触发。只有前述两场短场使用真实窗口操作。考试时钟、媒体播放、前端、隔离服务、断开和重连、临时库及收卷均实际运行，没有缩短倒计时。

**第一场保留失败结论。** 17:42:00.337 开始，19:14:03.248 交卷，历时 5522.911 秒。独立读库看到 582 次活动时间变化，两科收卷分别晚于截止 2.155 秒和 0.609 秒。科间隔 0.147 秒，判对 30/40 与 35/40，生成一份复盘。刷新后 80 行回执检查通过，旧版 `driver.cjs` 第 264 行的错误列表断言未通过。三次 `ERR_FAILED` 与一次 `ERR_CONNECTION_RESET` 缺少逐请求记录，无法逐条回溯原因。主驱动退出码 1，独立观察退出码 0，未出现成功清理标记。外层核对临时目录已删除，未见该场进程残留。

**补充取证。** 仅修改验收工具和文档，增加匿名请求分类、发起与结束时刻、状态码、媒体进度、播放器错误和 5 项反例测试。主审另跑 `--bulk`，4 段各 10 秒的合成大 WAV 都出现首次 GET 收到 HTTP 206 后报告 `ERR_FAILED`，同段新请求相隔 13、3、8、6 毫秒，全都成功。受控中断期间得到 1 次连接重置和 2 次拒绝连接，重连只补记 1 次离开。该复现不能确证第一场各请求的原因。

仅接受同段开头单次、马上重发成功且完整播放的特定媒体错误。断开期间仅允许同一测试服务上阅读监考 POST 从发起到失败都在受控停服窗口内的拒绝或重置。其余请求错误和媒体播放错误仍会使验收失败。详见 [请求检查](wire.cjs)、[反例](wire.test.cjs) 和[执行侧诊断](diagnostics.json)。

**第二场通过。** 19:25:58.736 至 20:58:00.582 共 5521.846 秒。产品、素材生成参数、考试时限与第一场相同。以第二场实际记录逐项核对。

| 科目 | 开始 | 截止 | 提交 | 延迟 | 正确数 | 分数 |
| --- | --- | --- | --- | --- | --- | --- |
| 听力 | 19:25:58.736 | 19:57:58.736 | 19:57:59.642 | 0.906 秒 | 30/40 | 7.0 |
| 阅读 | 19:57:59.787 | 20:57:59.787 | 20:58:00.582 | 0.794 秒 | 35/40 | 8.0 |

- 四段从开始到播放结束实耗 450.018、450.040、450.055、450.039 秒，各收到 1695 次进度更新，均未变速或触发播放器错误。进入检查时显示剩余 119 秒。第一、三、四段分别相隔 4、6、2 毫秒重发媒体请求，原请求和新请求均已收到 206，新请求成功结束。第二段一次成功。
- 科间间隔 0.146 秒。听力离开时提示期间播放仍前进 2.54 秒。阅读重连前有 2 次有效离开，停服窗口内阅读监考 POST 有 3 次拒绝连接，本场无连接重置。重连后只补记 1 次离开，第 3 次累计 8.108 秒即按次数锁定。断线和锁定抽查时倒计时分别减少 5、2 秒。刷新仍锁定，授权解锁后读取全部 40 道原答案，第 4 次离开又锁定并保持至到时收卷。3 次被锁定拒绝的保存和 1 次锁定状态的恢复请求均返回 409。页面未请求手动交卷。
- 两科均为自动提交。回执为 7.5 分、两处到时收卷和 80 行答案，刷新后仍满足同样的断言，临时库仅 1 份复盘。只读观察 5524.076 秒，发现 587 次活动时间更新，最近活动最大间隔采样 4.782 秒，时钟最大偏移 0.015 秒。成功监考事件请求分别 616、1166，估计心跳下界 612、1153。19 条保留的请求记录已独立逐条核对，涵盖异常、媒体和关键节点，正常心跳等按计数保存。
- 主驱动和只读观察均返回 0。5 份子进程报告齐全，外呼尝试、微信调用、额外窗口、前台聚焦、残留进程和仓库意外变更均为 0。端口已关闭、临时路径已删除，成功标记与清理标记齐全。两场原生短场和大 WAV 短场也均通过独立核验。

## 对照与复跑

- 本轮没有改动后端、监考规则、判分、网站、PWA 或小程序。沿用 D1.7 的合成材料隔离约束。主审复跑后端 164 项、前端 82 项及 11 项补充用例，均通过。6 项依赖真题的测试跳过。没有重跑依赖原题的固定基线，不把上一阶段 D0 的 87 处合成材料差异计为已解决。
- 新增 [8 项窗口检查](../../../../desktop/test/exam-visibility.test.cjs) 在补修前通过 2 项，补修后全部通过。主审复跑桌面和页面 25/25，补入音频及网络反例后 33/33。核对 154 条依赖锁记录。7 个独立 TypeScript 编译产物与试跑版本逐字节一致。分组可能重叠，不相加。
- 主审对每场另启只读 SQLite 观察。检查本次临时路径与文件身份，以 `mode=ro` 和 `query_only` 读取状态、时刻、得分与事件计数。首次成功保存、锁定后的写入、服务停启和最终复盘另由驱动断言。普通心跳不逐条落库，`lastSeenSamples` 仅为观察到最后活动时间变化的采样数。监考连接的请求数下界另按驱动的成功事件请求扣除离开和换科消息估计。没有保存测试库、学生资料或登录字段。
- 验收材料为独立合成账号、合成 WAV 和自编试题。未测试真人听感、真实题库与压缩音源、系统休眠、Windows、iPad、分发或生产环境。系统外的行为及第二台设备不在本次检测范围。考试规则触发记录应供人工核查。


## 工作树和交接

- 本轮在 `/ORIGINAL_TREE/d1-8`，`codex/sage-d18-duration-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。初始 41 M、106 ??，其中包含 [D1.7 继承清单](inherited.json)。实施短测后 43 M、119 ??，补充取证后 43 M、122 ??。主审新增本报告及证据，更新交接、README 和清单，最终 43 M、124 ??。[完整清单](files.json) 排除自己，[19 项增量](delta.json) 排除两份生成清单。147 份代码和测试的合并摘要为 `f44a36880937d0d5c0134eec5a14c6c67f6b6aeee93f28b9a719e92dd9c13909`，465 份服务侧导出文件的合并摘要为 `acf65cd5faaaa64af0131fc1f68180d582a3a279545e525dc4419d1cde87beaa`。
- 只读来源 `/ORIGINAL_TREE/d1-7`，`codex/sage-d17-exam-20261221@a7c7c85c`，43 M、128 ??。只读 PWA `/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker`，`codex/pwa2h-nav-20261221@a7c7c85c`，30 M、347 ??。日用入口 `/ORIGINAL_TREE/daily`，`main@6ded77d2`，按本机记录落后 origin/main 265，8 M、2726 ??。只追加日用两份交接索引。详见[本树交接](../../../CODEX_HANDOFF.md)与[日用交接](../../../CODEX_HANDOFF.md)。
- 当前仅本机可见，未暂存、提交、推送、合并、签名、打包、部署或发布。未改生产库或外部服务，未上传、提审或发布小程序。尚未开始下阶段。建议优先验证模考强退重开、长时间离线及到时恢复，真实应用焦点切换需另选不影响日常使用的时间。

## 独立复跑命令

在这台 Mac 的上述工作树串行执行。每个命令块用独立 Bash 进程，前置依赖见 [README](README.md)。第一场及两次原生短场使用补充取证前的驱动，其脚本摘要保存在主审证据的 `beforeRequestDiagnostics`。下列命令使用现有版本。旧场次保持当时的证据与结论。

<details><summary>沿用 D1.7 已核对的临时导出，跑两组回归</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-8
/ORIGINAL_TREE/daily/.venv/bin/python -IB - <<'PY'
from pathlib import Path
import hashlib, re, subprocess
p=Path('/ORIGINAL_TREE/d1-7/docs/reviews/student-practice-w6-20261218/d1-7/MAIN_REVIEW.md')
assert hashlib.sha256(p.read_bytes()).hexdigest()=='f3ef6b54b8996e9c2e26d623672f528415ad3d9b3794d358fe82f0bbc2ea3d88'
commands=re.findall(r'```bash\n(.*?)\n```',p.read_text(),re.S)
assert len(commands)==6
s=commands[4].replace('sage-d17-exam-20261221','sage-d18-duration-20261221')
s=s.replace('d1-7/inherited','d1-8/inherited').replace('D17 SNAPSHOT','D18 SNAPSHOT')
s=s.replace("prefix='spd17.'","prefix='d18-observer.'").replace('len(orig)==146','len(orig)==147')
s=s.replace('33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff','f44a36880937d0d5c0134eec5a14c6c67f6b6aeee93f28b9a719e92dd9c13909')
for mode in ['cases','exams']:
    cmd=s.replace('export REPLAY=cases','export REPLAY='+mode)
    subprocess.run(['/bin/bash'],input=cmd,text=True,check=True)
PY
```

</details>

<details><summary>对照两版主进程与页面监考逻辑</summary>

```bash
set -eu
for root in /ORIGINAL_TREE/d1-7 /ORIGINAL_TREE/d1-8; do
node - "$root" <<'JS'
const {EventEmitter}=require('node:events')
const {setTimeout:pause}=require('node:timers/promises')
const assert=require('node:assert/strict')
const path=require('node:path')
const root=process.argv[2]
const {monitor,observe}=require(path.join(root,'desktop/dist/main/exam.js'))
require(path.join(root,'static/js/desktop_exam_guard.js'))
const origin='http://127.0.0.1:59111'
const url=origin+'/practice/desktop/exams/1'
const state={url,shown:false,min:false,focus:false,dead:false,reads:0}
const page=new EventTarget(), doc=new EventTarget()
const notices=[], signals=[]
const wc=Object.assign(new EventEmitter(),{
  session:{},isDestroyed:()=>state.dead,getURL:()=>state.url,isLoadingMainFrame:()=>false,
  send:(channel,flag)=>{
    assert.equal(channel,'exam-focus')
    notices.push(flag)
    page.dispatchEvent(new CustomEvent(channel,{detail:flag}))
  }
})
const win=Object.assign(new EventEmitter(),{
  isVisible:()=>{state.reads++;return state.shown},
  isFocused:()=>state.focus,isMinimized:()=>state.min,isDestroyed:()=>state.dead,webContents:wc
})
const cfg={win:page,doc,active:()=>true,exempt:()=>false,send:e=>signals.push(e),warn:()=>{}}
const watcher=DesktopExamGuard.watch(cfg)
function visibility(hidden){doc.hidden=hidden;doc.dispatchEvent(new Event('visibilitychange'))}
const samples=[]
const sample=x=>samples.push([x,watcher.away(),signals.length])
;(async()=>{
  monitor(win,origin)
  wc.emit('did-finish-load')
  observe(wc.session,origin,url+'/listening/start','active')
  await pause(520)
  assert(!watcher.away())
  state.shown=true
  await pause(520)
  sample('shown')
  state.shown=false
  await pause(2420)
  sample('no-event-hide')
  state.shown=true
  await pause(520)
  sample('no-event-return')
  state.focus=true
  win.emit('focus')
  state.focus=false
  win.emit('blur')
  state.min=true
  win.emit('minimize')
  visibility(true)
  await pause(420)
  state.min=false
  win.emit('restore')
  visibility(false)
  await pause(570)
  sample('blurred-after-restore')
  state.focus=true
  win.emit('focus')
  await pause(360)
  sample('focused')
  state.url=origin+'/practice/desktop/'
  wc.emit('did-navigate',{},state.url)
  wc.emit('did-finish-load')
  await pause(380)
  const reads=state.reads
  state.shown=false
  await pause(600)
  assert.equal(reads,state.reads)
  state.dead=true; wc.emit('destroyed'); win.emit('closed')
  await pause(400)
  assert.equal(state.reads,reads)
  const old=root.includes('sage-d17-exam-')
  const n=old?0:3
  console.log(old?'SOURCE':'CANDIDATE',JSON.stringify(samples),JSON.stringify(signals))
  assert.deepEqual(samples.map(s=>s.slice(1)),[[false,0],[!old,old?0:2],[false,n],[true,n+2],[false,n+3]])
  assert.deepEqual(signals,Array(old?1:2).fill(['blur','hidden','visible']).flat())
})().catch(e=>{console.error(e);process.exit(1)})
JS
done
```

</details>

<details><summary>核对锁文件、桌面与页面用例及本地编译</summary>

```bash
cd /ORIGINAL_TREE/d1-8
set -euo pipefail
node --test tests/test_practice_desktop_exam.js desktop/test/*.test.cjs | grep -E '^(ℹ|#) (tests|pass|fail|skipped)'
(
cd desktop
node - <<'JS'
const assert=require('node:assert/strict')
const pkg=require('./package.json'),lock=require('./package-lock.json'),pkgs=Object.entries(lock.packages).filter(([k])=>k)
assert(pkg.private); assert.deepEqual(pkg.devDependencies,lock.packages[''].devDependencies)
for (const [k,v] of Object.entries(pkg.devDependencies))assert.equal(lock.packages['node_modules/'+k].version,v)
for (const [k,p] of pkgs){assert(p.integrity?.startsWith('sha512-'),k);assert(p.resolved?.startsWith('https://registry.npmjs.org/'),k)}
console.log('lock ok',lock.lockfileVersion,pkgs.length,pkgs.filter(([,p])=>p.hasInstallScript).map(([k])=>k))
JS
cat .gitignore; git diff --check
)
set -eu
cd desktop
node --version
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import os, pathlib, tempfile, subprocess, filecmp
with tempfile.TemporaryDirectory(prefix='d18-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D18_MATCHED_JS',len(js))
PY
```

</details>

<details><summary>补充取证后的测试与静态检查</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-8
E=docs/reviews/student-practice-w6-20261218/d1-8
BIN=/ORIGINAL_TREE/daily/.venv/bin
node --test desktop/test/*.test.cjs tests/test_practice_desktop_exam.js tests/test_simulation_audio.js "$E/wire.test.cjs"
"$BIN/ruff" check --no-cache "$E"
"$BIN/ruff" format --check --no-cache "$E"
bash -n "$E/run.sh"
for f in "$E"/*.cjs; do node --check "$f"; done
git diff --check
git diff --cached --quiet
```

</details>

<details><summary>单场运行与独立观察。第三行的 full 可依次替换为 native、seconds 或 bulk，每次只跑一场</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-8
/ORIGINAL_TREE/daily/.venv/bin/python -IBu - full <<'PY'
import pathlib,sys,subprocess,time
mode=sys.argv[1]
assert mode in ("full","native","short","seconds","bulk")
observer = r"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic,sleep
import json,os,re,sqlite3,sys

mode=sys.argv[1]
assert mode in ('full','short','native','seconds','bulk')
listening=1920 if mode=='full' else 60
reading=3600 if mode=='full' else 120 if mode=='seconds' else 60
db = Path(sys.stdin.readline().strip())
assert __debug__ and db.resolve()==db and db.is_file() and db.stat().st_uid==os.getuid()
assert re.fullmatch(r'/private/tmp/spd1[78]\.[A-Za-z0-9]+/temp/w6-d0-env-[A-Za-z0-9_-]+/data/app\.sqlite',str(db))
assert (db.parent/'mode').read_text()==mode
identity=db.stat().st_ino
def poll():
    assert db.is_file() and db.resolve()==db and db.stat().st_ino==identity
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=0.15)) as con:
        con.execute('PRAGMA query_only=ON')
        con.execute('BEGIN')
        assert con.execute('SELECT mode,max_leaves,max_hidden_seconds FROM exam_integrity_policy').fetchall()==[('enforce',3,60)]
        fields = 'started_at deadline_at submitted_at duration_seconds auto_submitted correct total ielts_score'.split()
        columns = ', '.join(k+'_'+f for k in ['listening','reading'] for f in fields)
        (row,)=con.execute('SELECT current_section, status, '+columns+' FROM mock_exam_session').fetchall()
        state = con.execute('SELECT last_seen_at,leave_count,is_locked,unlock_count,exempt,device_conflict_count,locked_reason FROM exam_integrity_state').fetchall()
        events = con.execute("SELECT type,section,COUNT(*) FROM exam_integrity_event WHERE type IN ('desktop_start','locked','unlock','heartbeat_gap','leave') GROUP BY type,section ORDER BY type,section").fetchall()
        reviews = con.execute('SELECT count(*) FROM mock_exam_review').fetchone()[0]
    return row,state,events,reviews
clock = {}
lockSamples={}
firstSample=None
maxDrift=0
counts = {'listening':0,'reading':0}
changes = 0
ageHigh = 0
beg = monotonic()
lastSeen = lastStatus = None
emit = 0
busy = 0
ts=datetime.fromisoformat
def utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)
while monotonic()-beg < 5950:
    try:
        row, state, events, reviews=poll()
    except sqlite3.OperationalError as exc:
        if 'locked' not in str(exc):raise
        busy+=1
        sleep(.25)
        continue
    now=utc()
    if not row[2] or not state:
        sleep(.25)
        continue
    ((seen, leaves, locked, unlocked, exempt, conflict, reason),)=state
    assert not exempt and not conflict
    if firstSample is None:
        firstSample=(now,monotonic())
    maxDrift=max(maxDrift,abs((now-firstSample[0]).total_seconds()-(monotonic()-firstSample[1])))
    if locked:
        assert reason in ('离开次数达到上限','累计离开时间达到上限')
        lockSamples.setdefault(str(unlocked),[leaves,reason])
    if seen and seen!=lastSeen:
        changes+=1
        lastSeen=seen
    phase, status=row[:2]
    if seen and status!='submitted' and phase in counts:
        ageHigh=max(ageHigh,(now-ts(seen)).total_seconds())
        counts[phase]+=1
    remaining=0
    for k, offset, expected in (('listening',2,listening), ('reading',10,reading)):
        start, end, sent, secs, auto, correct, total, score=row[offset:offset+8]
        if not start: continue
        seconds=(ts(end)-ts(start)).total_seconds()
        assert seconds==expected
        p=clock.setdefault(k,{'start':start,'end':end,'duration':seconds})
        assert (start,end)==(p['start'],p['end'])
        if sent:
            delay=(ts(sent)-ts(end)).total_seconds()
            result=[sent,round(delay,4),secs,auto,correct,total,score]
            assert p.setdefault('submission',result)==result
            assert delay>=0 and int((ts(sent)-ts(start)).total_seconds())==secs and auto==1 and total==40
        else:
            assert not auto and total is None
            remaining=(ts(end)-now).total_seconds()
    if status!='submitted': assert reviews==0
    short=(phase,status,leaves,locked,unlocked)
    if short!=lastStatus or monotonic()>=emit:
        print('OBS',utc().isoformat(timespec='seconds')+'Z',*short,'remaining',round(remaining,1),'lastSeenSamples',changes,'maxAge',round(ageHigh,2),'reviews',reviews,flush=True)
        lastStatus=short
        emit=monotonic()+(300 if mode=="full" else 30)
    if status=='submitted':
        assert phase=='finished' and reviews==1 and set(clock)==set(counts)
        a,b=clock['listening'],clock['reading']
        gap=(ts(b['start'])-ts(a['submission'][0])).total_seconds()
        full=(ts(b['submission'][0])-ts(a['start'])).total_seconds()
        assert gap>=0 and full>=listening+reading and min(counts.values())>0
        assert sorted((s,n) for t,s,n in events if t=='desktop_start')==[('listening',1),('reading',1)]
        print('D18_READ_ONLY',json.dumps(dict(clocks=clock,examSeconds=full,transitionSeconds=gap,watchSeconds=round(monotonic()-beg,3),counts=counts,lastSeenSamples=changes,maxSeenAge=round(ageHigh,3),busy=busy,lockSamples=lockSamples,maxDrift=round(maxDrift,3),events=events,reviews=reviews),sort_keys=True),flush=True)
        break
    sleep(.15 if remaining<=3 else min(1 if mode!="full" or 1765 < remaining < 1830 else 10,remaining-2.5))
else:
    raise TimeoutError()
"""
assert sys.flags.isolated and __debug__
here=pathlib.Path('docs/reviews/student-practice-w6-20261218/d1-8')
assert pathlib.Path.cwd()==pathlib.Path('/ORIGINAL_TREE/d1-8')
started=time.monotonic()
watcher=None
clean=passed=False
with subprocess.Popen(['/bin/bash',str(here/'run.sh'),'--'+mode],stdout=subprocess.PIPE,text=True,bufsize=1) as driver:
    for raw in driver.stdout:
        s=raw.strip()
        if s.startswith('D18_PRIVATE_DB '):
            db=s.split()[1]
            if watcher is None:
                watcher=subprocess.Popen([sys.executable,'-IBu','-c',observer,mode],stdin=subprocess.PIPE,text=True)
                watcher.stdin.write(db+'\n')
                watcher.stdin.close()
            print("READ_ONLY_OBSERVER_STARTED",flush=True)
        else:
            if s.startswith('D18_PASS '):passed=True
            if s=='D18_CLEAN_EXIT':clean=True
            print(s,flush=True)
    rc=driver.wait()
if watcher is not None:
    try:
        observed=watcher.wait(timeout=15)
    except subprocess.TimeoutExpired:
        watcher.terminate()
        observed=watcher.wait(timeout=10)
else:
    observed=None
removed=watcher is not None and not pathlib.Path(db).parents[3].exists()
print("D18_SUPERVISED",rc,observed,clean,passed,removed,round(time.monotonic()-started,3),flush=True)
assert rc==0 and observed==0 and clean and passed and removed
PY
```

</details>
