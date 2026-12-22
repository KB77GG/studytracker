> **D1.3 历史记录** · 对应交接提交 24cb33f297ce。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path 桌面端 D1.3 主审验收

**2026-12-21，Mac arm64 本机隔离验收通过。** 学生可从桌面学习桌打开本人单篇剑雅阅读作业，续答、交卷，按服务器回执定位错题和精读原文，再从已完成任务回看同一轮。使用临时 SQLite、合成学生和自编材料。未接触学生真实记录或线上服务。

[双栏作答](media/paper.png) · [错题回执](media/result.png) · [精读对照](media/deep.png) · [执行自验](README.md) · [匿名结果](evidence.json) · [文件清单](files.json)

## 实机与交叉验证

在 `/ORIGINAL_TREE/d1-3` 的 `codex/sage-d13-reading-20261221@a7c7c85cb1694abe76dfc997925aad37da07b1cd` 工作区独立验证。所有 Electron 窗口保持隐藏，无系统输入和抢焦点。由主审从本树重新编译，在三份独立的临时资料目录里按断网重试、正常提交、断网重试的顺序执行。

| 观察项 | 核实的结果 |
| --- | --- |
| 学习桌和草稿 | 选择同一学生同篇的第二份任务，填一题后刷新，恢复原答案。第一份仍为空。回到首页，主按钮指向正在做的第二份。 |
| 真实提交 | 一对一错，答对 1/2，第 4 题错误。正常提交只发送一次。断网时保留提交内容，服务恢复后先查本轮回执再按界面提示重试。每轮临时库各有一个轮次、一次作答、一份提交和一条成绩，提交的学生、任务、篇次及回执一致。 |
| 精读 | 错题页标出原句，核对作答与正确答案。两句证据可来回切换，各自保留刚写下的理解。展开对照可见译文、答案和解析。返回再打开取得原回执，关闭精读后临时理解清空。 |
| 最小窗口 | 常规验收内容区 1024×700。另按 Mac 窗口外框 1024×700 运行，实测内容区 1024×668。四个页面无横向溢出，短句和参考译文同步完整可见。上方三张图片来自这一轮合成页面的窗口内容。 |
| 独立服务端用例 | 另造含三篇的材料，指定第二篇，第 17 题正确、第 18 题错误。网页及桌面同为 50%。跨任务回执隔离，同轮同答重发不增加记录，异答返回 409。撤权后读写拒绝。材料改版后只能查原成绩，旧回执不附新版精读证据。 |
| 只读和日期 | 首页、任务摘要、材料与回执在交卷前共四轮读取，监听到写入 0，无网页凭据补发。不能提前或超期作答。未交卷内容不含解析或其他篇章。 |
| 渠道与清理 | 三轮 D13_PASS 与 evidence.json 中对应的 mac.offlineRetry 或 mac.online 对象逐项一致。使用最小外框的两轮附加验收结果也一致。正常提交每轮 4 份子进程报告，断网重试每轮 5 份。非回环尝试、真实微信、额外端口连接、扫码行、模考会话、下载文件和残留进程均为 0，收到 D13_CLEAN_EXIT。 |

## 代码审阅和兼容性

- 主审实测同篇任务 101、102 时，首页主按钮曾选择无草稿的 101。修后优先最近仍可进入的草稿 102，原网页顺序保留。精读浮层核对译文时曾裁掉半行原文，已按桌面可用高度修正。
- 早期改动让 9 个原网页脚本用例无法解析，也改变了模考阅读页面。已恢复 D1.2 阅读模板并用 `cmp` 核对原件和旧测试。桌面渲染在注入任务数据前通过 `services/desktop_reading_template.py` 适配已有阅读模板，依赖源文件中特定片段。原模板将来更新时应同步复验。定位片段变化会使适配失败。判分、轮次和回执仍复用既有服务端逻辑。
- 一次精读自动化超时发生在切换错题视图时。驱动改为等待筛选刷新后再点击。未经修改的旧脚本、模考和渲染对照均复跑通过。
- D1.2 的 117 项及上游 PWA 的 377 项工作区清单已核对。继承 104 份源码、配置、测试和渠道说明，UI 资源 5 份只临时引用。独立回归快照包含 110 份工作区改动，摘要 `c1813704125a49139a410e355485fc4fc5dfdef64f589074264defb7ab222e76`，不包括两份交接与本阶段验收目录。Electron 服务端输入 446 份，摘要 `8ac2b756961fc905fb0bfb1d388fe6ea8adbcdccb0fb83ce3284baba37d87354`。只取 HEAD 无法复现。
- Electron 45.8.2 与独立安装目录的直接依赖吻合。离线核验 154 个锁文件包的来源与完整性字段，另在临时目录执行 `node_modules/.bin/tsc --project tsconfig.json --outDir "$tmp/compare"`，5 份 JS 与运行文件逐字节相同。

| 独立复跑组 | 结论 |
| --- | --- |
| D0 兼容 | 63/63，W6_D0_COMPAT_OK、W6_D0_ALL_PASS，4 个反例均被识别 |
| 服务端专项 | 175 项通过，5 项预留，网络调用 0 |
| Node 专项与桌面策略 | 189/189 和 8/8 |
| 2H 与渠道专项 | 模拟小程序 13×4×4 共 208 次读取，另有 40 项通过、5 项预留 |
| 2G 回归 | Node 633/633，Python 470 项通过和 5 项跳过，渲染等补充测试 22/22 |

各组覆盖有重叠。暂停准入、最低版本、扫码两项和双名单的五项尚未启用。**仅隔离版**。未提交的草稿可在本次运行期间恢复，完全退出会清除。精读中的理解只保留到关闭面板。未开放桌面重做、自由选卷或扫码。未验实际可见窗口、真实题库、Windows、iPad 或安装分发。仅本机，未提交、推送、合并、部署或发布，前后端线上服务、生产库和小程序均未改动。下一候选为同样范围的单节听力，优先验证播放、续答、交卷与同义替换，另行启动。

## 复跑

以下均从本树根目录以 Bash 执行。先按 [README](README.md) 核对清单和本地依赖。测试只能使用临时库和专用回环服务。

```bash
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-3
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/ruff" check --no-cache "$T" api/{practice_desktop,desktop_reading,study_desk}.py services/{practice_feedback,practice_rounds,desktop_reading_template}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app}.py
"$B/ruff" format --check --no-cache "$T" api/desktop_reading.py services/desktop_reading_template.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app}.py
for f in "$T"/*.sh; do bash -n "$f"; done
for f in "$T/driver.cjs" desktop/test/policy.test.cjs static/js/{desk,desk_v2,practice_account,practice_delivery,paper,reading_v2,review_reading}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
git diff --check
bash "$T/backend.sh"
bash "$T/node.sh" 2>&1 | grep -E '^(ℹ (tests|pass|fail|skipped)|✖|Error:|.*[Ee]rror |v[0-9])'
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-3
bash "$D/run.sh"
bash "$D/run.sh" --online
bash "$D/run.sh"
```

<details>
<summary>主审独立材料、四轮读取、D0 与跨模块回归</summary>

先核实工作区摘要。每个模式都从当前分支和本机改动创建独立临时副本，结束即清理。两项主审测试只加入临时副本。broad 沿用本地 2G 的参考模板和 2H 的模拟渠道脚本。

```bash
set -eu
for REPLAY in reading baseline broad; do
export REPLAY
cd /ORIGINAL_TREE/d1-3
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
import textwrap
mode=os.environ['REPLAY']
assert mode in ('baseline','broad','reading')
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd13.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-3')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-3/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d13-reading-20261221'
    git('clone','--quiet','--shared','--single-branch','--no-tags','--branch','codex/sage-d13-reading-20261221',str(source),str(work))
    sourceHash=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    orig={}
    for raw in git('status','--porcelain=v1','-zuall').split('\0'):
        if not raw:continue
        assert raw[:3] in (' M ','?? '),raw[:3]
        name=raw[3:]
        if name.startswith('docs/') and name!='docs/reviews/student-practice-w6-20261218/d0/CHANNEL_ISOLATION.md':continue
        assert name in ['app.py','config.py','docs/reviews/student-practice-w6-20261218/d0/CHANNEL_ISOLATION.md'] or name.startswith(('api/','services/','templates/','static/js/','static/css/','tests/','desktop/'))
        path=source/name
        assert path.is_file() and path.resolve()==path and not path.is_symlink()
        assert path.suffix in ('.py','.html','.css','.js','.json','.ts','.cjs','.md') or name=='desktop/.gitignore'
        orig[name]=sourceHash(path)
        (work/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,work/name)
        assert sourceHash(work/name)==orig[name]
    for name,digest in inv['temporaryUiAssets'].items():
        assert name.startswith('static/brand/') and (origin/name).resolve()==origin/name and digest==sourceHash(origin/name)
        (work/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(origin/name,work/name)
        assert sourceHash(work/name)==digest
    assert not any((work/x).exists() for x in ['.env','app.db','instance','desktop/node_modules'])
    assert (work/'services/practice_channel.py').exists()
    print('D13 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==110
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='c1813704125a49139a410e355485fc4fc5dfdef64f589074264defb7ab222e76'
    if mode=='baseline':
        out=t/'evidence'
        with subprocess.Popen(['bash','docs/reviews/student-practice-w6-20261218/d0/run_d0.sh',out],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as run:
            count=0
            for line in run.stdout:
                if line.startswith('PASS '):count+=1
                if line.startswith(('FAIL ','W6_D0','Ran ','OK','PRIVATE_CONFIG_OK','PASS compat_main','PASS isolated_env','PASS d0_new_tests','PASS checkout_unchanged','PASS counterexample_web_submit_500 ','PASS counterexample_teacher_total_plus_one ')):print(line.strip()[:185],flush=True)
        print('D0_PASS_COUNT',count,'rc',run.returncode)
        assert count == 63
        rc=run.returncode
    elif mode=='broad':
        channels=Path('docs/reviews/student-practice-pwa2-20261219/2h/channels')
        units=Path('docs/reviews/student-practice-pwa2-20261219/2g')
        (work/channels).mkdir(parents=True,exist_ok=True)
        (work/units).mkdir(parents=True,exist_ok=True)
        for name in [channels/'check.py',channels/'run.py',units/'exam_render.py',units/'unit_checks.zsh']:
            shutil.copyfile(origin/name,work/name)
        def run(args,wd=work,settings=env):
            r=subprocess.run(args,cwd=wd,env=settings,text=True,capture_output=True,timeout=500)
            for line in (r.stdout+'\n'+r.stderr).splitlines():
                if line.startswith(('FAIL','Ran ','OK','CHANNELS_OK','PRIVATE_CONFIG_OK','TEMP_REMOVED','MINI_BASE_URLS_FIXED','AssertionError:','ModuleNotFoundError:','ERROR:','RuntimeError:')): print(line[:140],flush=True)
            return r.returncode
        codes=[run([sys.executable,'-B',channels/'run.py'])]
        action=[sys.executable,'-B','docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py','export','--source',work,'--worktree','--dest',t/'snapshot']
        codes.append(run(action))
        tests=['tests.test_practice_standalone_scope_app','tests.test_practice_install_app','tests.test_practice_channel_isolation_app','tests.test_pwa2g_isolation_app']
        codes.append(run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py',*tests],wd=t/'snapshot'))
        codes.append(run(['/bin/zsh',units/'unit_checks.zsh',t/'units'],settings={**env,'HOME':'/ORIGINAL_MAC','U':str(work),'B':'/ORIGINAL_TREE/daily'}))
        for group in ['node','py','extra']:
            path=t/('units/'+group+'.log')
            if path.exists():
                print(group, [line[:126] for line in path.read_text(errors='replace').splitlines() if re.match(r'^(?:Ran |OK|FAIL|ERROR:|PRIVATE_CONFIG_OK|AssertionError:|TypeError:|ImportError:|✖|[ℹ#] (?:tests|pass|fail|skipped))',line)][:16],flush=True)
        print('GROUP RESULTS',codes)
        rc=any(codes)
    else:
        probe=work/'tests/test_d13_main_reading.py'
        assert not probe.exists()
        probe.write_text(textwrap.dedent('''
    from unittest.mock import patch
    from pathlib import Path
    from tests import test_practice_channel_isolation_app as ch
    from models import Task, StudentProfile, ReadingTestSubmission, PracticeRound, PracticeSubmissionAttempt, db
    from services.task_date_gate import beijing_today
    from services.practice_versions import version
    from practice_tables import normalize_practice_tables
    import json, uuid

    BOOK='ielts19_test3_reading'
    PAGE='/reading/test/'+BOOK
    SUB='/api'+PAGE+'/submit'
    REC='/api'+PAGE+'/submission'
    H=ch.DESKTOP_MARKERS
    SENTENCE='A thin sheet of basalt covers the central slope.'
    EXPLANATION='ReviewBaselineSource877'
    def paper_file():
        def part(n):
            left=n*10-3
            other='Another region on the far side of the valley.'
            content='The ridge is mostly bare. '+SENTENCE+' A river runs below the path.' if n==2 else other
            qs=[dict(id=str(left),number=left,title='Rock type',answer='basalt',analysis='The rock is named in the second sentence.'),
                dict(id=str(left+1),number=left+1,title='Where?',answer='slope',analysis=EXPLANATION,
                     central_sentences=[dict(sentence=SENTENCE,translation='薄薄一层玄武岩覆盖着中央坡面。')])]
            return dict(passage=n,title='Field notes '+str(n),content=dict(paragraphs=[dict(text=content)]),groups=[dict(type=1,title='Write one word',questions=qs)])
        return dict(id=BOOK,source='idictation_reading',title='A mountain survey',passages=[part(n) for n in (1,2,3)])

    class Compare(ch._DesktopCase):
        def setUp(self):
            super().setUp()
            options=self.config('desktop_only')
            options.update({'PRACTICE_APP_'+kind+'_V2_ENABLED':True for kind in ('UI','READING','REVIEW','LIBRARY')})
            self.enterContext(patch.dict(self.app.config,options))
            self.file=Path(self.app.static_folder)/'reading_tests'/(BOOK+'.json')
            doc=paper_file()
            self.file.write_text(json.dumps(doc))
            with self.app.app_context():
                self.assertIn('practice-batch1-tests-',db.engine.url.database)
                self.v=version(normalize_practice_tables(doc),'reading',2)
                def put(key,web=False):
                    person=StudentProfile.query.filter_by(user_id=self.ids[key]).one()
                    t=Task(student_name=person.full_name,practice_student_id=person.id,category='雅思阅读',
                        detail='合成阅读',date=beijing_today().isoformat(),status='pending',created_by=self.ids['teacher'],
                        grading_mode='reading_test',reading_test_id=BOOK,reading_passage_number=2,
                        reading_access_token=uuid.uuid4().hex if web else None)
                    db.session.add(t)
                    db.session.flush()
                    self.task_ids.append(t.id)
                    return t.id
                self.web=put('desktop',True)
                self.a=put('desktop')
                self.b=put('desktop')
                self.other=put('both')
                db.session.commit()
                self.initial=Task.query.count()
                self.link=db.session.get(Task,self.web).reading_access_token
            self.d=self.signed_in('desktop')
            self.browser=self.signed_in('desktop',base='http://localhost')
            self.key=self.d.get('/api/practice/identity',base_url=ch.LAB,headers=H).json['owner_key']
            self.round=uuid.uuid4().hex
            self.addCleanup(self.remove)

        def remove(self):
            with self.app.app_context():
                attempts=db.session.query(PracticeSubmissionAttempt.id).filter(PracticeSubmissionAttempt.task_id.in_(self.task_ids))
                PracticeRound.query.filter(PracticeRound.attempt_id.in_(attempts)).delete(synchronize_session=False)
                for m in [PracticeSubmissionAttempt,ReadingTestSubmission]:
                    m.query.filter(m.task_id.in_(self.task_ids)).delete(synchronize_session=False)
                db.session.commit()

        def body(self,task):
            return dict(answers={'17':'basalt','18':'marsh'},duration_seconds=19,task_id=task,passage_number=2,
                        round_id=self.round,redo=False,material_version=self.v,owner_key=self.key)

        def check_response(self,data,task):
            self.assertTrue(data['ok'] and data['synced'])
            self.assertEqual(data['task']['id'],task)
            score=data['result']
            self.assertEqual((score['total'],score['correct'],score['wrong_numbers']),(2,1,[18]))
            self.assertEqual([x['passage'] for x in data['review']['passages']],[2])
            self.assertIn(EXPLANATION,json.dumps(data['review']))
            self.assertIn(SENTENCE,json.dumps(data['review']))
            self.assertNotIn('Another region on',json.dumps(data['review']))
            return (score['correct'],score['total'],score['accuracy'],score['wrong_numbers'])

        def control(self):
            body={**self.body(self.web),'token':self.link}
            r=self.browser.post(SUB,json=body)
            self.assertEqual(r.status_code,200)
            score=self.check_response(r.json,self.web)
            print('REVIEW_WEB',score)
            return score

        def test_compare(self):
            control=self.control()
            def url(t):
                return f'/practice/desktop/reading/{t}/{BOOK}/2'
            def read(task,round_id=None,client=self.d):
                params={}
                if round_id:params['round_id']=round_id
                return client.get(url(task)+'/submission',query_string=params,base_url=ch.LAB,headers=H)

            def submit(body,client=self.d):
                return client.post(url(self.a)+"/submit",json=body,base_url=ch.LAB,headers=H)

            def expected(task_count):
                with self.app.app_context():
                    self.assertEqual(Task.query.count(),self.initial)
                    for n in (self.a,self.b,self.other):
                        sent=(n==self.a and task_count==1)
                        task=db.session.get(Task,n)
                        self.assertEqual(task.status,'done' if sent else 'pending')
                        self.assertFalse(task.reading_access_token)
                        records=ReadingTestSubmission.query.filter_by(task_id=n).all()
                        self.assertEqual(len(records),int(sent))
                        attempts=PracticeSubmissionAttempt.query.filter_by(task_id=n).all()
                        self.assertEqual(len(attempts),int(sent))
                        if sent:
                            self.assertEqual(records[0].attempt_count,1)
                            self.assertEqual((records[0].correct_count,records[0].total_count),(1,2))
                            self.assertEqual(attempts[0].scope_number,2)
                            self.assertEqual(PracticeRound.query.filter_by(attempt_id=attempts[0].id).count(),1)

            original=self.body(self.a)
            expected(0)
            before=read(self.a,self.round)
            self.assertEqual(before.status_code,200)
            self.assertIs(before.json['received'],False)
            self.assertNotIn(EXPLANATION,before.get_data(as_text=True))
            for changed in (dict(task_id=self.other),dict(passage_number=1),dict(material_version='outdated')):
                denied=submit({**original,**changed})
                self.assertIn(denied.status_code,(400,403,404,409))
                self.assertNotIn(EXPLANATION,denied.get_data(as_text=True))
            expected(0)
            done=submit(original)
            self.assertEqual(done.status_code,200,(done.status_code,(done.json or {}).get('error')))
            data=done.json
            self.assertEqual(self.check_response(data,self.a),control)
            self.assertTrue(data['newly_completed'])
            saved=data['attempt_id']
            self.assertTrue(saved)
            expected(1)
            for result in (submit({**original,'duration_seconds':23}),read(self.a,self.round)):
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json['attempt_id'],saved)
                self.assertTrue(result.json['replayed'])
                self.assertFalse(result.json['newly_completed'])
                self.assertEqual(self.check_response(result.json,self.a),control)
            self.assertEqual(submit({**original,'answers':{'17':'moss','18':'slope'}}).status_code,409)
            for empty in (read(self.b,self.round),read(self.a,uuid.uuid4().hex)):
                self.assertEqual(empty.status_code,200)
                self.assertIs(empty.json['received'],False)
                self.assertIsNone(empty.json['submission'])
            self.assertIn(read(self.a,self.round,self.signed_in('both')).status_code,(403,404))
            self.assertIn(submit(original,self.signed_in('both')).status_code,(403,404,409))
            with patch.dict(self.app.config,PRACTICE_DESKTOP_USER_IDS=''):
                for denied in [read(self.a,self.round),submit(original)]:
                    self.assertEqual(denied.status_code,403)
                    self.assertNotIn(EXPLANATION,denied.get_data(as_text=True))
            latest=read(self.a)
            self.assertEqual(latest.status_code,200)
            self.assertEqual(latest.json['submission']['task_id'],self.a)
            self.assertEqual(latest.json['attempt_id'],saved)
            replacement=paper_file()
            replacement['passages'][1]['groups'][0]['questions'][1]['analysis']='New text should not be visible'
            self.file.write_text(json.dumps(replacement))
            stale=read(self.a,self.round)
            self.assertEqual(stale.status_code,200)
            self.assertEqual(stale.json.get('review_unavailable'),'material_changed')
            self.assertFalse(stale.json.get('review'))
            self.assertEqual(stale.json['attempt_id'],saved)
            expected(1)
            print('REVIEW_DESKTOP 1/2 wrong Q18 | unchanged sibling | one round | retry | revocation | stale version')

        def test_desk_projection(self):
            from sqlalchemy import event
            from datetime import timedelta
            address=f'/practice/desktop/reading/{self.a}/{BOOK}/2'
            def get(path,code=200):
                r=self.d.get(path,base_url=ch.LAB,headers=H)
                self.assertEqual(r.status_code,code)
                self.assertIn('no-store',r.headers.get('Cache-Control',''))
                self.assertNotIn(self.link.encode(),r.data)
                self.assertNotIn(EXPLANATION.encode(),r.data)
                self.assertNotIn(b'Another region on',r.data)
                return r
            def watch():
                with self.app.app_context():
                    engine=db.engine
                writes=[]
                def observe(conn,cursor,stmt,params,ctx,many):
                    op=stmt.lstrip().split(' ',1)[0].upper()
                    if op in {'INSERT','UPDATE','DELETE','REPLACE'}:writes.append(op)
                event.listen(engine,'before_cursor_execute',observe)
                try:
                    for _ in range(2):
                        get(ch.DESKTOP_ENTRY)
                        tasks=get('/api/practice/tasks').json['groups']
                        own={r['id']:r for group in tasks.values() for r in group}
                        self.assertIn(self.a,own)
                        self.assertNotIn(self.other,own)
                        details=own[self.a]['desktop_reading']
                        self.assertEqual((details['material'],details['scope']),(BOOK,2))
                        page=get(address)
                        self.assertIn(SENTENCE.encode(),page.data)
                        self.assertNotIn(b'ReviewBaselineSource877',page.data)
                        get(address+'/submission')
                        for path in ch.DESK_READS:
                            if 'library' not in path:
                                get(path)
                finally:
                    event.remove(engine,'before_cursor_execute',observe)
                self.assertFalse(writes)
            watch()
            for gap in [1,-9]:
                with self.app.app_context():
                    t=db.session.get(Task,self.a)
                    t.date=(beijing_today()+timedelta(days=gap)).isoformat()
                    db.session.commit()
                get(address,403)
                get(address+'/submission',403)
                r=self.d.post(address+'/submit',base_url=ch.LAB,headers=H,json=self.body(self.a))
                self.assertEqual(r.status_code,403)
            with self.app.app_context():
                t=db.session.get(Task,self.a)
                t.date=beijing_today().isoformat()
                db.session.commit()
            watch()
            with self.app.app_context():
                self.assertIsNone(db.session.get(Task,self.a).reading_access_token)
                self.assertIsNone(db.session.get(Task,self.a).reading_test_submission)
            print('REVIEW_DESK two cycles twice | no writes | dates enforced | scoped material | no solution before submission')
    '''))
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_d13_main_reading'],cwd=work,env=env,capture_output=True,text=True,timeout=90)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        rc=result.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
done
```

</details>

<details>
<summary>额外复核 Mac 最小外框与精读关闭后状态</summary>

保留验收程序原有的登录、提交、前后端核对及清理。只在临时目录生成专门的驱动副本，将窗口外框调至最小尺寸。图像只取当前合成学习页，不含登录页。以下命令在新的临时目录生成复查画面并在退出时清理。

```bash
cd /ORIGINAL_TREE/d1-3
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
screens=$(mktemp -d /private/tmp/sage-d13-main.XXXXXXXX)
here=/ORIGINAL_TREE/d1-3/docs/reviews/student-practice-w6-20261218/d1-3
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd13.XXXXXXXX)
cleanup() {
  rm -r -- "$root" "$screens"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
  GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
  "$python" -I -B - "$here" "$screens" <<'PY'
from pathlib import Path
import sys,json
folder=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(folder))
import check as m
assert m.HERE==folder
temp=m.LAB/'main-driver.cjs'
driver=folder/'driver.cjs'
raw=driver.read_text()
assert raw.count("path.resolve(__dirname, '../../../../desktop')")==1
raw=raw.replace("path.resolve(__dirname, '../../../../desktop')",json.dumps(str(m.DESKTOP)))
def once(old,new):
    global raw
    assert raw.count(old)==1,old
    raw=raw.replace(old,new)
once('  win.setContentSize(1024, 700);', """
  assert(!win.isVisible() && !win.isFocused());
  win.setSize(1024,700);
  await sleep(160);
  assert(!win.isVisible() && !win.isFocused());
  const inspect=async name=>{
    await sleep(630);
    assert(!win.isVisible() && !win.isFocused());
    const geom=await wc.executeJavaScript('({width:innerWidth,height:innerHeight,bodyWidth:document.documentElement.scrollWidth})');
    assert(geom.width<=1024 && geom.width>=980 && geom.bodyWidth<=geom.width+1);
    mark('main-'+name+'-'+geom.width+'x'+geom.height);
    if(name==='deep') {
      const fits=await wc.executeJavaScript(`(() => {
        const rect = selector=>document.querySelector(selector).getBoundingClientRect();
        const pane=rect('#spReadDialog .sr-scroll'), sentence=rect('#spReadSentence'), translation=rect('#spReadReference p');
        return sentence.top>=pane.top-1 && sentence.bottom<=pane.bottom+1 &&
          translation.top>=pane.top-1 && translation.bottom<=pane.bottom+1;
      })()`);
      assert(fits,'sentence and translation fit');
      mark('main-original-and-translation-in-view');
    }
    if (OUT) {
      const shot=await wc.capturePage();
      assert(!shot.isEmpty());
      fs.writeFileSync(path.join(OUT,name+'.png'),shot.toPNG());
    }
  };
  await inspect('home');""".replace('OUT',json.dumps(sys.argv[2])))
once("  await fill(q3, 'April');","  await inspect('paper');\n  await fill(q3, 'April');")
once("    await click('#spReadDeep');","    await inspect('result');\n    await click('#spReadDeep');")
once("  await click('#spReadCheck');","  await click('#spReadCheck');\n  await inspect('deep');")
once("  assert.equal(await review(), receipt);","""  assert.equal(await review(), receipt);
  assert(await run('!document.querySelector("#spReadDraft").value'));
  mark('main-reopened-clean-note');""")
once('innerHeight === 700','innerHeight === 668')
once('visible-1024x700','visible-1024x668')
sys.argv[1:]=['--online']
assert not temp.exists()
temp.write_text(raw)
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D13_CLEAN_EXIT

ONLINE
```

</details>
