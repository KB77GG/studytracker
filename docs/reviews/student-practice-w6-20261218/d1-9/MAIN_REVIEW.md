> **D1.9 历史记录** · 对应交接提交 a2a491e97e72。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.9 · Mac 模考异常恢复与界面独立复验

2026-12-21。主审复跑的五种短场通过。验收范围是学生端 Mac 隔离开发版。参考 [实施与场景命令](README.md)、[独立观察与驱动结果](MAIN_EVIDENCE.json)、[界面评估](UI_AUDIT.md)和[逐页截图对照](media/Sage-Path-D1.9.html)。

## 恢复规则与审阅

- 主审检查 [桌面恢复记录](../../../../desktop/src/main/exam-journal.ts)、[页面](../../../../static/js/desktop_exam.js)、[桌面监考服务](../../../../services/desktop_exam_guard.py)及[收卷](../../../../services/desktop_exam.py)。主进程按当前已核验的页面、用户和科目区分恢复记录。只保留页标识、待送监考事件和未确认状态，无答题文本、账号凭据或剪贴板内容。强退丢失的未确认改答不会当作已交给服务器的答案。已核验的草稿、截止时刻与锁定状态仍由后端决定。
- 听读两科合计达到 3 次或 60 秒，阅读时锁定。听力只警告并继续计时。解锁后再次有效离开或再累计 30 秒会重锁。超过 60 秒的纯监考心跳缺口留记录，不单独计离开。服务器在首个有效请求上处理过期并按上次确认的草稿结算，离线期间本地先停答，恢复联网后才可能写库。不保证断线时服务端已有回执。
- 首轮代码能把 17 秒前才开始的阅读计为离开 75 秒。主审将合成用例策略设为 3 次或 60 秒，重现并要求修复。当前以科目开始和截止为边界，示例计入约 13 秒，不锁卷。另核验离线修改、早于开考、跨截止、重复补报和晚到的保存请求。

## 五场独立复跑

| 场景 | 停服秒数 | 强退 | 离开 | 锁定 | 断线记录 | 听 / 读交卷 | 听 / 读答对数（各 40 题） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| online | 无 | 0 | 0 | 0 | 0 | 手动 / 手动 | 30 / 35 |
| crash | 6.347、3.503 | 3 | 3 | 1 | 0 | 手动 / 手动 | 30 / 35 |
| locked | 3.027、44.126 | 0 | 4 | 2 | 0 | 手动 / 自动 | 30 / 35 |
| deadline | 46.701、63.171 | 0 | 2 | 0 | 1 | 自动 / 自动 | 30 / 35 |
| long | 63.017 | 0 | 0 | 0 | 1 | 手动 / 手动 | 30 / 34 |

- 在线基线两科手动交卷。强退场由控制器三次停止自有进程组，保留本次临时资料后另起新进程重新登录。听力在第 1 段 7.111 秒处强退，重启时第 2 段已到 1.872 秒，后续请求只含第 2、3、4 段，未重置时限。阅读在尚未解锁时两次保存都被拒绝，模拟授权解锁后恢复原稿。
- 锁定场在断网重连后按第 3 次离开锁定，解锁并核对原稿后，第 4 次再次锁定。又停服 44.126 秒跨过截止点。客户端零秒冻结并移除无效核验操作，在截止后 6.326 秒收到服务器结算记录。
- 两科都跨截止场的两次离开各记录一次。倒计时归零时关闭手动交卷弹窗并冻结输入。听力与阅读恢复后分别于截止后 6.277 秒、6.254 秒由服务器按原稿自动结算，没有把未获确认的改答计入。
- 纯断网场阅读停服 63.017 秒，同页编辑在截止前重连得到确认，阅读正确数由对照的 35 变为预期的 34。没有记为离开。服务端累计一条超过 60 秒的心跳缺口。断线列统计心跳缺口事件，非每次停服。
- 每场回执均有 80 行答案，刷新后仍通过检查，独立读库每场仅一份复盘。另开只读观察进程用 SQLite `mode=ro` 与 `PRAGMA query_only` 抽样，检查两科起止时间在恢复前后不变、分数、是否自动收卷、锁定、缺口、复盘和清理。五场共 24 份服务侧子进程报告齐全，无非回环请求或微信调用，临时库、测试进程及端口均释放。未使用前台按键，离开事件由驱动模拟。

## 回归与版本

- 本次 149 份候选代码与测试摘要 `5814724f4f86cc23e637789e6f1a4e0a692e227a6865b04d1ee108592d24e017`，其中相对 D1.8 有 17 项变更（新增 2 项）。服务导出摘要 `06b9e103534c279afb695d322b14cca18d1e8adaa62c0eb2d204ad77ae71c5c0`，编译摘要 `96959341a000be886529e4dc483902f6ea982a2c389e7aea5eea77e692531c44`。独立离线编译的 8 个 JS 产物均逐字节匹配，154 条依赖锁记录已核对。
- 复跑 `--unit`，177 项中 172 通过、5 项沿用能力声明跳过。桌面、监考和页面脚本 114/114。主审另跑后端 164 项、脚本 82 项、11 项独立听读检查及 5 项恢复边界，均通过。6 项依赖原材料的测试未执行。各组可能重叠，不相加。D1.7 的旧用例原本在刚开考时补报数十秒离开，D1.9 的开始边界会截断它，因此只在临时合成测试数据中将这些场景的科目起点提前，保留原断言。没有修改真实考试时钟。主审新增用例初版沿用夹具的单次锁定阈值，已显式改为产品默认的 3 次或 60 秒，再复现并验证前述误锁修复。
- `git diff --check`、空暂存区、Ruff 检查与格式、脚本语法、D1.8 继承摘要及本树清单通过。详见下方命令和[本树交接](../../../CODEX_HANDOFF.md)。

## 限制与建议

使用自编 40 + 40 题和合成 WAV，模拟离开信号，真实静音 Electron 进程、私有客户端资料、随机回环服务及临时 SQLite。未使用前台、个人浏览器、真实账户或正式音频。没有在 D1.9 再跑 92 分钟，D1.8 的全长结果不替代本版。尚未覆盖系统休眠、实际 Cmd+Tab 和失焦、真人听感、真题、Windows、iPad 或发布状态下的行为。截图和代码检查不等于完整读屏验收。旧 D0 材料相关 87 项差异未重验。短场检查仅能说明当前覆盖范围内的规则执行与恢复行为。建议下一阶段优先验证系统睡眠后恢复时间和断续播放，真实切换应用只在另约的空闲窗口做。

## 工作树与交接

- 项目 `/ORIGINAL_TREE/d1-9`。分支 `codex/sage-d19-recovery-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游，稀疏检出。初始化从 D1.8 核对并带入 147 份未提交的代码与测试，加 [inherited.json](inherited.json) 共 41 M、107 ??。实施交接时 43 M、153 ??。主审新增本报告、[独立证据](MAIN_EVIDENCE.json)、[界面评估](UI_AUDIT.md)，更新 README、交接、工作日志和清单。最终 43 M、156 ??，[全部 199 项路径](files.json) 排除清单自身，[本轮 64 项增量](delta.json) 排除两份生成清单。不能用 HEAD 代替本机成果。
- 只读参考树 `/ORIGINAL_TREE/d1-8`，`codex/sage-d18-duration-20261221@a7c7c85c`，43 M、124 ??。隔离工具来源 `/ORIGINAL_TREE/d1-7`，`codex/sage-d17-exam-20261221@a7c7c85c`，43 M、128 ??。PWA `/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker`，`codex/pwa2h-nav-20261221@a7c7c85c`，30 M、347 ??。日用 `/ORIGINAL_TREE/daily`，`main@6ded77d2`，本机记录落后 origin/main 265，8 M、2726 ??。本轮只在日用树的两份交接文件顶部追加索引。另有本轮本机视觉附件 `/ORIGINAL_MAC/visuals/d19`，含合成截图、页面布局数据、可复跑脚本和离线对照页。
- 全部成果仅本机可见。未暂存、提交、推送、合并、签名、打包、部署或发布。生产数据库、线上后端、网站、PWA、微信小程序与外部服务没有变更。未上传、提审或开启真实扫码。开发树内的共享文件仅在桌面分支下返回额外的开考状态和渲染模考入口，外观限定在桌面专属区域。

## 独立复跑命令

按 [README](README.md) 准备已有离线依赖。以下每个代码块均用独立的 Bash 进程，Electron 入口必须串行。观察脚本向子进程传入本场临时库路径，不写入交接。UI 的双版本复跑另见[页面测量与复跑](UI_AUDIT.md)。

<details><summary>独立观察。第三行 online 分别替换成 crash、locked、deadline、long，每次一场</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-9
/ORIGINAL_TREE/daily/.venv/bin/python -IBu - online <<'PY'
import pathlib,sys,subprocess,time
mode=sys.argv[1]
assert mode in ("online","crash","long","deadline","locked")
observer = r"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic,sleep
import json,os,re,sqlite3,sys

mode=sys.argv[1]
assert mode in ('online','crash','long','deadline','locked')
listening=60
reading=120 if mode=='long' else 60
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
while monotonic()-beg < 350:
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
            assert int((ts(sent)-ts(start)).total_seconds())==secs and total==40
            expected_auto=mode=='deadline' or mode=='locked' and k=='reading'
            assert (delay>=0)==expected_auto and bool(auto)==expected_auto
            assert correct==(30 if k=='listening' else 34 if mode=='long' else 35)
        else:
            assert not auto and total is None
            remaining=(ts(end)-now).total_seconds()
    if status!='submitted': assert reviews==0
    short=(phase,status,leaves,locked,unlocked)
    if short!=lastStatus or monotonic()>=emit:
        print('OBS',utc().isoformat(timespec='seconds')+'Z',*short,'remaining',round(remaining,1),'lastSeenSamples',changes,'maxAge',round(ageHigh,2),'reviews',reviews,flush=True)
        lastStatus=short
        emit=monotonic()+30
    if status=='submitted':
        assert phase=='finished' and reviews==1 and set(clock)==set(counts)
        a,b=clock['listening'],clock['reading']
        gap=(ts(b['start'])-ts(a['submission'][0])).total_seconds()
        full=(ts(b['submission'][0])-ts(a['start'])).total_seconds()
        assert gap>=0 and full>0 and min(counts.values())>0
        assert leaves==dict(crash=3,deadline=2,locked=4).get(mode,0)
        assert bool(locked)==(mode=='locked')
        assert sum(n for t,s,n in events if t=='heartbeat_gap')==int(mode in ('long','deadline'))
        assert sum(n for t,s,n in events if t=='locked')==dict(crash=1,locked=2).get(mode,0)
        assert sorted((s,n) for t,s,n in events if t=='desktop_start')==[('listening',1),('reading',1)]
        print('D19_READ_ONLY',json.dumps(dict(clocks=clock,examSeconds=full,transitionSeconds=gap,watchSeconds=round(monotonic()-beg,3),counts=counts,lastSeenSamples=changes,maxSeenAge=round(ageHigh,3),busy=busy,lockSamples=lockSamples,maxDrift=round(maxDrift,3),events=events,reviews=reviews),sort_keys=True),flush=True)
        break
    sleep(.08)
else:
    raise TimeoutError()
"""
assert sys.flags.isolated and __debug__
here=pathlib.Path('docs/reviews/student-practice-w6-20261218/d1-9')
assert pathlib.Path.cwd()==pathlib.Path('/ORIGINAL_TREE/d1-9')
started=time.monotonic()
watcher=None
clean=passed=False
with subprocess.Popen(['/bin/bash',str(here/'run.sh'),'--'+mode],stdout=subprocess.PIPE,text=True,bufsize=1) as driver:
    for raw in driver.stdout:
        s=raw.strip()
        if s.startswith('D19_PRIVATE_DB '):
            db=s.split()[1]
            if watcher is None:
                watcher=subprocess.Popen([sys.executable,'-IBu','-c',observer,mode],stdin=subprocess.PIPE,text=True)
                watcher.stdin.write(db+'\n')
                watcher.stdin.close()
            print("READ_ONLY_OBSERVER_STARTED",flush=True)
        else:
            if s.startswith('D19_PASS '):passed=True
            if s=='D19_CLEAN_EXIT':clean=True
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
print("D19_SUPERVISED",rc,observed,clean,passed,removed,round(time.monotonic()-started,3),flush=True)
assert rc==0 and observed==0 and clean and passed and removed
PY
```

</details>

<details><summary>服务端 177 项，5 项按原有声明跳过</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-9
bash "docs/reviews/student-practice-w6-20261218/d1-9/run.sh" --unit
```

</details>

<details><summary>五项额外恢复边界。仅在临时导出中追加测试</summary>

```bash
set -eu
umask 077
cd /ORIGINAL_TREE/d1-9
/ORIGINAL_TREE/daily/.venv/bin/python -IB - <<'PY'
from pathlib import Path
import tempfile, subprocess,sys,os
assert Path.cwd()==Path('/ORIGINAL_TREE/d1-9')
s=Path("docs/reviews/student-practice-w6-20261218/d1-9/unit.py").resolve()
src=s.read_text()
target=src[src.index('selected = ['):src.index('        result = subprocess.run(')].rstrip()
assert src.count(target)==1
extras="\"\"\"Additional local scenarios for the D1.9 review. Only in the synthetic export.\"\"\"\nimport json\nfrom datetime import datetime,timedelta\nfrom tests import test_practice_desktop_exam_app as src\nfrom models import db, ExamIntegrityState, ExamIntegrityEvent, MockExamSession, MockExamReview\n\n\ndef event(kind, t, seconds):\n    return dict(type=kind, client_ts=t, queued_ms=int(seconds*1000))\n\n\nclass Verify(src.Exam):\n    def check_final(self, count, leaves, gap):\n        with self.app.app_context():\n            row=db.session.get(MockExamSession,self.sid)\n            self.assertEqual(row.status,'submitted')\n            self.assertTrue(row.reading_auto_submitted)\n            self.assertEqual(json.loads(row.reading_answers_json),{'q1':'April'})\n            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(),1)\n            state=ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()\n            self.assertIsNone(state.hidden_at)\n            self.assertEqual(state.leave_count,count)\n            self.assertAlmostEqual(state.hidden_seconds,leaves,delta=0.6)\n            self.assertEqual(ExamIntegrityEvent.query.filter_by(state_id=state.id,type='heartbeat_gap').count(),gap)\n        print(\"REVIEW_FINAL\",count,leaves,gap)\n\n    def saved(self):\n        with self.app.app_context():\n            src.service.set_policy(self.exam,'enforce',max_leaves=3,max_hidden_seconds=60)\n        self.reading()\n        self.post('save',answers={'q1':'April'})\n\n    def test_readonly_then_late_save(self):\n        self.saved()\n        self.offline(104,21)\n        self.read(self.client,self.path,200,self.headers)\n        with self.app.app_context():\n            self.assertFalse(db.session.get(MockExamSession,self.sid).reading_submitted_at)\n        self.assertEqual(self.post('save',answers={'q1':'Late'})['next'],'finished')\n        for op in ['expire','resume','expire']:\n            self.assertEqual(self.post(op)['next'],'finished')\n        self.check_final(0,0,1)\n\n    def test_return_after_cutoff_and_lost_receipt(self):\n        self.saved()\n        self.offline(96,12)\n        trail=[event('blur',4,70),event('hidden',5,70),event('visible',6,3)]\n        for op in ['expire','expire','resume']:\n            self.assertEqual(self.post(op,trail=trail)['next'],'finished')\n        self.check_final(1,58,1)\n\n    def test_many_events_before_and_after_cutoff(self):\n        self.saved()\n        self.offline(115,10)\n        trail=[event(kind,i+1,d) for i,(kind,d) in enumerate([\n            ('hidden',95),('visible',94),('hidden',79),('visible',69),\n            ('hidden',25),('visible',17),('hidden',8),('visible',2)])]\n        self.assertEqual(self.post('resume',trail=trail)['next'],'finished')\n        self.check_final(2,18,1)\n\n    def test_redelivery_before_expiry(self):\n        self.saved()\n        self.offline(82)\n        events=[event('hidden',1,34),event('visible',2,28)]\n        a=self.post('resume',trail=events)\n        for _ in range(2):\n            again=self.post('resume',trail=events)\n            self.assertEqual(again['deadline'],a['deadline'])\n            self.assertEqual(again['guard']['leave_count'],1)\n            self.assertFalse(again['guard']['is_locked'])\n            self.assertEqual(again['answers'],{'q1':'April'})\n        self.post('save',answers={'q1':'June'})\n        self.assertEqual(self.post('resume')['answers'],{'q1':'June'})\n        print(\"REVIEW_REDELIVERY one leave, original deadline, later draft saved\")\n\n    def test_no_time_before_start_charged(self):\n        self.saved()\n        self.offline(17)\n        # A client wall-clock adjustment can overstate a backlog. Never charge\n        # the student more time away than the duration of this exam section.\n        self.post('resume',trail=[event('hidden',1,79),event('visible',2,4)])\n        with self.app.app_context():\n            state=ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()\n            self.assertLessEqual(state.hidden_seconds,17.5)\n            self.assertFalse(state.is_locked)\n        print('REVIEW_CLAMPED no time charged before the section started')\n"
src=src.replace(target,'''(tree/'tests/test_review_recovery.py').write_text('''+repr(extras)+''')
        selected=['tests.test_review_recovery.Verify.test_'+i for i in ['readonly_then_late_save','return_after_cutoff_and_lost_receipt','many_events_before_and_after_cutoff','redelivery_before_expiry','no_time_before_start_charged']]''').replace('"Ran ",','"REVIEW_", "Ran ",')
with tempfile.TemporaryDirectory(prefix="sp-review-",dir='/private/tmp') as root:
    env=dict(HOME=root,TMPDIR=root,PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1')
    r=subprocess.run([sys.executable,'-IB','-'],input='__file__='+repr(str(s))+'\n'+src,cwd='/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker',text=True,env=env)
assert not Path(root).exists()
print('REVIEW_TEMP_REMOVED')
sys.exit(r.returncode)
PY
```

</details>

<details><summary>既有监考、判分、听力与竞态检查。使用已校验的本机 D1.7 测试程序</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-9
/ORIGINAL_TREE/daily/.venv/bin/python -IB - <<'PY'
from pathlib import Path
import hashlib, re, subprocess
p=Path('/ORIGINAL_TREE/d1-7/docs/reviews/student-practice-w6-20261218/d1-7/MAIN_REVIEW.md')
assert hashlib.sha256(p.read_bytes()).hexdigest()=='f3ef6b54b8996e9c2e26d623672f528415ad3d9b3794d358fe82f0bbc2ea3d88'
commands=re.findall(r'```bash\n(.*?)\n```',p.read_text(),re.S)
assert len(commands)==6
s=commands[4].replace('sage-d17-exam-20261221','sage-d19-recovery-20261221')
s=s.replace('d1-7/inherited','d1-9/inherited').replace('D17 SNAPSHOT','D19 SNAPSHOT')
s=s.replace("prefix='spd17.'","prefix='d19-review.'").replace('len(orig)==146','len(orig)==149')
s=s.replace('33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff','5814724f4f86cc23e637789e6f1a4e0a692e227a6865b04d1ee108592d24e017')
# D1.9 clamps queued events to the section's start. The D1.7 test clock must
# already be running before the simulated away intervals are queued.
for case in ('test_lock','test_limit','test_refresh_after_loss'):
    prefix='    def '+case+'(self):\n        self.advance()'
    assert s.count(prefix)==1
    s=s.replace(prefix,prefix+'\n        self.warp(110)')
prefix='        self.event(\'blur\')\n        self.event(\'heartbeat\')'
assert s.count(prefix)==1
s=s.replace(prefix,'        self.warp(45)\n'+prefix)
for mode in ['cases','exams']:
    cmd=s.replace('export REPLAY=cases','export REPLAY='+mode)
    subprocess.run(['/bin/bash'],input=cmd,text=True,check=True)
PY
```

</details>

<details><summary>桌面、页面、对比度、锁文件、编译一致性与静态检查</summary>

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-9
node --test desktop/test/*.test.cjs tests/test_practice_desktop_exam.js tests/test_practice_desktop_home.js tests/test_simulation_audio.js tests/test_exam_guard.js tests/test_exam_reading_restore.js tests/test_mock_exam_review_frames.js tests/test_mock_review_paper.js | tail -9
set -eu
cd /ORIGINAL_TREE/d1-9
E=docs/reviews/student-practice-w6-20261218/d1-9
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/python" -IB - <<'PY'
from pathlib import Path
import re
css=Path('static/css/desktop_exam.css').read_text()
def lum(h):
    cs=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4) for w,c in zip([.2126,.7152,.0722],cs))
for a,b in [('#152137','#fffefa'),('#526073','#fffefa'),('#006e67','#ffffff'),('#8c470b','#fff3dc'),('#982929','#ffffff'),('#ffdf9f','#103f3d'),('#b47311','#ffffff')]:
    assert a in css and (b in css or b=='#ffffff')
    x,y=sorted([lum(a),lum(b)])
    ratio=(y+.05)/(x+.05)
    print(a,b,round(ratio,2))
    assert ratio>=(3 if a=='#b47311' else 4.5)
PY
"$B/ruff" check --no-cache "$E" api/desktop_exam.py services/desktop_exam{,_guard}.py tests/test_practice_desktop_exam_app.py
"$B/ruff" format --check --no-cache "$E" api/desktop_exam.py services/desktop_exam{,_guard}.py tests/test_practice_desktop_exam_app.py
for f in "$E"/*.cjs; do node --check "$f"; done
bash -n "$E/run.sh"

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
with tempfile.TemporaryDirectory(prefix='d19-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D19_MATCHED_JS',len(js))
PY
cd ..
node --test tests/test_simulation_audio.js tests/test_*desk*js desktop/test/*.test.cjs | tail -n 10
git diff --check
git diff --cached --quiet
```

</details>
