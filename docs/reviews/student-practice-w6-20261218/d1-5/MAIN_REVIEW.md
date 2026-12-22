> **D1.5 历史记录** · 对应交接提交 e20da3d19caf。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.5 单词练习与今日错词复习主审

**2026-12-21，Mac 本机隔离验收通过。** 学生可以从学习桌进入自己的文字词汇作业，先熟悉材料，再看词选义或看义拼写。今日到期错词可独立复习，也可在作业开始前完成。首答成绩由服务器记录，订正和再测不改分。

[熟悉单词](media/study.png) · [恢复选择](media/question.png) · [复习订正](media/review.png) · [作业回执](media/result.png) · [实施报告](README.md) · [实施自验记录](evidence.json)

## 真实窗口里的学生操作

主审使用 Mac arm64 的 Electron 45.8.2，隐藏、禁激活、静音，未改变系统音量。仅使用 127.0.0.1 随机端口、临时 SQLite、临时用户目录、合成学生、词条和题目。执行对话结束隐窗自验后，主审独立复跑了以下八轮。

| 入口和情形 | 主审结果 |
| --- | --- |
| 作业先复习 | 先看到复习要求。点开始后才领题，刷新仍为同一题。复习首答 0/1 并订正，进入作业后首答 1/2，订正和再测成功。 |
| 学习桌直达复习 | 完成同样的到期复习。分别在确认熟悉和提交答案时停掉测试服务，重开服务并刷新未重发。点“核对并继续”后恢复，作业仍为 1/2。 |
| 选义界面 | 内容区 1024×700，熟悉、选择、复习订正和回执无横向溢出。上方四张图来自同一界面在实施阶段的独立检查。最终快照再次验证尺寸和路径。 |
| 拼写错误 | 外框 1024×700，内容区 1024×668。输入英文，刷新保留草稿。第二词填错，反馈后直接再测，首答 1/2，作业订正 0 次。 |
| 拼写时点“忘了” | 相同最小窗口。按提示正确输入一次，完成再测。首答 1/2，作业订正 1 次。 |
| 服务器已写入，客户端收不到回执 | 在临时验收驱动内让复习、作业两种结算的首次和自动重试均收到成功 HTTP 响应，随后在交给页面前模拟网络错误。复习刷新只读，确认后重发同批次，作业刷新直接读回执，无第三次提交。两类各只有一份结算。 |
| 阅读回归 | 断网后恢复，首答 1/2，错第 4 题，精读、回执和重开通过。 |
| 听力回归 | 断网后恢复，首答 3/4，错第 12 题，播放、原文和同义替换通过。暂停、续播、切题和恢复时分别为 603、1091、1096、1411 毫秒。 |

- 六轮词汇均从合成学生的真实登录页和学习桌开始。每轮核库均为 1 个学习流程、1 份作业结算、1 个复习批次、1 份复习结算。复习题来自另一条已到期的记忆记录。当天新错词按原计划复习，回桌无到期题时不会空领。原作业回执刷新和重开均保留 50%。
- 八轮都得到 `D15_PASS` 和 `D15_CLEAN_EXIT`，42 个服务子进程报告齐全。验证单实例、无焦点、关闭再开、登录退出、名单外拒绝及冷启动离线提示。临时目录和端口已清理，非回环访问、微信调用、扫码行、额外端口连接、下载和残留进程均为零。四轮标准用例与实施记录的业务结果一致，听力媒体采样时刻有差异。
- 早期测试把普通拼写错误也当作选义错题，等待额外订正超时。按原 `vocabulary_group_learning` 规则分两轮复验，分别核对 0 次和 1 次订正。未为通过测试改变学习规则。实施中的旧摘要、导入顺序检查失败及这次超时均未计入通过结果。

## 主审发现与修复核对

1. 普通词汇任务会带模型默认的 `listening_resource_type="intensive"`。曾复现本人文字任务被误拦。现在结合实际任务类型和关联字段核对，使用默认值的网页、桌面和两种词汇目标均通过。
2. 领取作业前置复习后，重开曾退回“开始复习”。已改为只读恢复同一任务的批次。独立探针覆盖首答前、待订正、待结算，各次身份、批次和题目一致，查询期间无业务写入。已经开始的作业不会被后来到期的复习打断。
3. 修正中断恢复时发送空尝试号、首次读取失败后可能触发写入的问题。冲突重试只读取，未确认操作和未结算队列需学生确认。失效或取消任务、退出登录后的旧页面可返回学习桌，接口仍返回结构化错误。
4. 对照 D1.4，原判分、词汇调度、服务端词汇接口、原词汇测试、阅读和听力试卷模板、`app.py`、`models.py`、`config.py` 保持一致。新增桌面专属路由和方法限制，共享前端按桌面开关适配。保留原准入、身份、日期、归属和写入校验。

## 独立回归

| 组别 | 结果 |
| --- | --- |
| 桌面词汇后端 | 专项 10/10，已包含在全组的 298 项通过中。全组 303 项，5 项为原渠道预留。 |
| 前端和桌面策略 | Node 390/390 和 10/10。Ruff、脚本语法及差异检查通过。离线核对 154 个依赖包，独立编译的 5 个 JS 文件逐字节一致。 |
| 原词汇和主审探针 | 原词汇 101 项通过，锁库异常为预期的模拟用例。另在看词选义和看义拼写两组对照网页、桌面，各自首答均为 3/4。首次用时 71 秒，重复结算传入 92 秒后仍保留 71 秒。另测前置重开、未到期、空批次、撤回及作业中途新增到期题。 |
| 旧渠道 | D0 63/63，4 组故意制造的差异均被识别。2G Node 633/633、Python 470 通过及 5 预留、补充 22 通过。2H 渠道 40 通过及 5 预留，模拟小程序读取 13 种状态 × 4 类账号 × 4 次共 208 次通过。各组有重叠。 |
| 试卷探针 | 阅读、听力各两项。网页和桌面另组材料对照分别 1/2、2/3，含多选部分得分、音频分段读取、撤权、材料变化和只读回看。 |

**边界。** 文字词汇目标与今日必做复习。需听音的作业或复习批次（含自动转听音的数字词）保留原进度，未开放桌面发音、自由选书或可选巩固。草稿只覆盖本次运行内的刷新和返回，完全退出清空测试资料。未验真实教材或账号、听感、可见窗口、Windows、iPad、扫码或分发。未改生产环境，未提交、推送、合并、打包、签名、部署或发布。下一候选为单词发音与听写，等用户启动。

## 基线与复跑

开发与验收工作树 `/ORIGINAL_TREE/d1-5`，`codex/sage-d15-words-20261221@a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。从 D1.4 的 133 项中按[继承清单](inherited.json)引入 117 份文件，起始 33 M、85 ??。主审后 41 M、106 ??、暂存 0。[全路径](files.json)含自身共 147 项，[增量](delta.json)排除两个生成清单共 40 项。128 份产品、测试与渠道说明摘要 `aa661f028023af187716d869d5a933bc5decf9c0c6ec58b00b489f69ccfdfb4f`。八轮 Mac 服务快照均为 454 份，含临时引入的 5 份 PWA 界面资源，摘要 `50cfa21db5048c6fe73b5d17500dfc90443b6068b754e6d7c7e5f1e829d389d6`。跨树状态见[交接](../../../CODEX_HANDOFF.md)。

以下各段从本树根目录用 Bash 单独运行。Mac 隐窗须串行运行。使用现有本地依赖，不直接加载业务入口。

```bash
cd /ORIGINAL_TREE/d1-5
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-5
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/ruff" check --no-cache "$T" api/{practice_desktop,desktop_reading,desktop_listening,desktop_words,study_desk}.py services/{practice_feedback,practice_rounds,desktop_listening,desktop_listening_template,desktop_paper,desktop_reading_template,desktop_words}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app,test_practice_desktop_words_app}.py
"$B/ruff" format --check --no-cache "$T" api/{desktop_reading,desktop_listening,desktop_words}.py services/{desktop_reading_template,desktop_listening,desktop_listening_template,desktop_paper,desktop_words}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app,test_practice_desktop_words_app}.py
for f in "$T"/*.sh; do bash -n "$f"; done
for f in "$T"/*.cjs desktop/test/policy.test.cjs static/js/desktop_words.js static/js/practice_vocabulary_*.js static/js/{desk,desk_v2,practice_account,practice_delivery,desktop_listening,listening_v2,paper,reading_v2,review_reading}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
git diff --check
bash "$T/backend.sh" --words
bash "$T/backend.sh"
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-5
bash "$T/node.sh" 2>&1 | grep -E '^(ℹ (tests|pass|fail|skipped)|✖|Error:|.*[Ee]rror |v[0-9])'
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-5
bash "$D/run.sh" --online
bash "$D/run.sh"
bash "$D/run.sh" --reading
bash "$D/run.sh" --listening
/ORIGINAL_TREE/daily/.venv/bin/python -IB "$D/manifest.py"
```

<details><summary>锁文件和独立构建</summary>

```bash
set -eu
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
with tempfile.TemporaryDirectory(prefix='d15-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D15_MATCHED_JS',len(js))
PY
```

</details>

下段分别设置 `REPLAY` 为 `baseline`、`broad`、`word_tests`、`word_reading`、`word_writing`、`resume`、`reading`、`listening` 各运行一次。

<details><summary>八组主审探针及回归的临时副本</summary>

```bash
export REPLAY=word_reading
cd /ORIGINAL_TREE/d1-5
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
import textwrap
mode=os.environ['REPLAY']
assert mode in ('baseline','broad','reading','listening','word_tests','resume','word_reading','word_writing')
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd15.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-5')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-5/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d15-words-20261221'
    git('clone','--quiet','--shared','--single-branch','--no-tags','--branch','codex/sage-d15-words-20261221',str(source),str(work))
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
    print('D15 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==128
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='aa661f028023af187716d869d5a933bc5decf9c0c6ec58b00b489f69ccfdfb4f'
    if mode=='baseline':
        out=t/'evidence'
        with subprocess.Popen(['bash','docs/reviews/student-practice-w6-20261218/d0/run_d0.sh',out],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as run:
            count=0
            for line in run.stdout:
                if line.startswith('PASS '):count+=1
                if line.startswith(('FAIL ','W6_D0','Ran ','OK','PRIVATE_CONFIG_OK','PASS compat_main','PASS isolated_env','PASS d0_new_tests','PASS checkout_unchanged','PASS counterexample_web_submit_500 ','PASS counterexample_teacher_total_plus_one ')):print(line.strip()[:185],flush=True)
        print('D0_PASS_COUNT',count,'rc',run.returncode)
        assert count==63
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
    elif mode=='word_tests':
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_practice_vocabulary_web','tests.test_practice_vocabulary_routes','tests.test_practice_vocabulary_review_routes','tests.test_practice_vocabulary_feedback','tests.test_practice_vocabulary_recovery','tests.test_practice_vocabulary_tasks','tests.test_vocabulary_error_calendar','tests.test_word_study_v2_app','tests.test_word_history_app','tests.test_practice_words_v2_app'],cwd=work,env=env,capture_output=True,text=True,timeout=180)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        rc=result.returncode
    else:
        match mode:
            case 'reading':
                body=textwrap.dedent(r'''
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
    ''')
            case 'listening':
                body=textwrap.dedent(r'''
    from unittest.mock import patch
    from pathlib import Path
    from tests import test_practice_channel_isolation_app as ch
    from models import Task, StudentProfile, ListeningTestSubmission, PracticeRound, PracticeSubmissionAttempt, db
    from services.task_date_gate import beijing_today
    from services.practice_versions import version
    from practice_tables import normalize_practice_tables
    import json, uuid


    from services.practice_versions import prepared
    import subprocess
    BOOK='ielts18_test4'
    PAGE='/listening/test/'+BOOK
    SUB='/api'+PAGE+'/submit'
    H=ch.DESKTOP_MARKERS
    SENTENCE='The new hatchery is directly opposite the ferry stop.'
    EXPLANATION='ReviewPhrase12594'
    FILENAME='d14_crosscheck_s2.mp3'
    def paper_file():
        def part(n):
            left=10*(n-1)
            sentence=SENTENCE if n==2 else 'OtherSegment945'
            pair=[dict(id=str(left+i),number=left+i,answer='A,C',title='Choose two available tours',analysis=EXPLANATION) for i in (1,2)]
            options=[{'key':letter,'title':letter,'content':label} for letter,label in zip('ABC',['Bay','Mountain','Field'])]
            free=dict(id=str(left+3),number=left+3,title='What is across from the ferry stop?',answer='hatchery',analysis='Locate the noun.')
            return dict(section=n,question_name='Field notes',audio=FILENAME if n==2 else f'd14_unused_{n}.mp3',
                transcript=[dict(en=sentence,cn='渡口对面是新孵化场。')],
                groups=[dict(type=2,title='Choose TWO letters',collect_option={'list':options},questions=pair),dict(type=1,title='Write one word',img_local='',img_url='https://synthetic-bucket.oss-cn-example.aliyuncs.com/',questions=[free])])
        return dict(id=BOOK,source='idictation_xyy',title='Coastal tours',sections=[part(n) for n in (1,2,3,4)])
    class Compare(ch._DesktopCase):
        def setUp(self):
            super().setUp()
            options=self.config('desktop_only')
            options.update({'PRACTICE_APP_'+kind+'_V2_ENABLED':True for kind in ('UI','LISTENING','REVIEW','LIBRARY')})
            self.enterContext(patch.dict(self.app.config,options))
            self.file=Path(self.app.static_folder)/'listening_tests'/(BOOK+'.json')
            doc=paper_file()
            self.assertFalse(self.file.exists())
            self.file.write_text(json.dumps(doc))
            with self.app.app_context():
                self.assertIn('practice-batch1-tests-',db.engine.url.database)
                self.audio=self.file.parent.parent/'listening'/FILENAME
                self.audio.parent.mkdir(exist_ok=True)
                self.assertFalse(self.audio.exists())
                self.addCleanup(self.audio.unlink,missing_ok=True)
                self.addCleanup(self.file.unlink,missing_ok=True)
                subprocess.run(['/opt/homebrew/bin/ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i','sine=frequency=441:duration=1.5','-ac','1','-c:a','libmp3lame',self.audio],check=True)
                self.v=version(prepared(normalize_practice_tables(doc),'listening'),'listening',2)
                def put(key,web=False):
                    person=StudentProfile.query.filter_by(user_id=self.ids[key]).one()
                    t=Task(student_name=person.full_name,practice_student_id=person.id,category='雅思-听力-整套',
                        detail='合成听力',date=beijing_today().isoformat(),status='pending',created_by=self.ids['teacher'],
                        listening_resource_type='cambridge_test',listening_exercise_id=BOOK,
                        question_ids=json.dumps(dict(listening_section_number=2)),
                        listening_access_token=uuid.uuid4().hex if web else None)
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
                self.link=db.session.get(Task,self.web).listening_access_token
            self.d=self.signed_in('desktop')
            self.browser=self.signed_in('desktop',base='http://localhost')
            self.key=self.d.get('/api/practice/identity',base_url=ch.LAB,headers=H).json['owner_key']
            self.round=uuid.uuid4().hex
            self.addCleanup(self.remove)

        def remove(self):
            with self.app.app_context():
                attempts=db.session.query(PracticeSubmissionAttempt.id).filter(PracticeSubmissionAttempt.task_id.in_(self.task_ids))
                PracticeRound.query.filter(PracticeRound.attempt_id.in_(attempts)).delete(synchronize_session=False)
                for m in [PracticeSubmissionAttempt,ListeningTestSubmission]:
                    m.query.filter(m.task_id.in_(self.task_ids)).delete(synchronize_session=False)
                db.session.commit()


        def body(self,task):
            return dict(answers={'11,12':'A,B','13':'hatchery'},duration_seconds=19,task_id=task,section_number=2,
                        round_id=self.round,redo=False,material_version=self.v,owner_key=self.key)
        def check_response(self,data,task):
            self.assertTrue(data['ok'] and data['synced'])
            self.assertEqual(data['task']['id'],task)
            score=data['result']
            self.assertEqual((score['total'],score['correct'],score['wrong_numbers']),(3,2,[11,12]))
            self.assertEqual([x['section'] for x in data['review']['sections']],[2])
            self.assertIn(EXPLANATION,json.dumps(data['review']))
            self.assertIn(SENTENCE,json.dumps(data['review']))
            self.assertNotIn('OtherSegment945',json.dumps(data['review']))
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
                return f'/practice/desktop/listening/{t}/{BOOK}/2'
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
                        self.assertFalse(task.listening_access_token)
                        records=ListeningTestSubmission.query.filter_by(task_id=n).all()
                        self.assertEqual(len(records),int(sent))
                        attempts=PracticeSubmissionAttempt.query.filter_by(task_id=n).all()
                        self.assertEqual(len(attempts),int(sent))
                        if sent:
                            self.assertEqual(records[0].attempt_count,1)
                            self.assertEqual((records[0].correct_count,records[0].total_count),(2,3))
                            self.assertEqual(attempts[0].scope_number,2)
                            self.assertEqual(PracticeRound.query.filter_by(attempt_id=attempts[0].id).count(),1)

            original=self.body(self.a)
            expected(0)
            before=read(self.a,self.round)
            self.assertEqual(before.status_code,200)
            self.assertIs(before.json['received'],False)
            self.assertNotIn(EXPLANATION,before.get_data(as_text=True))
            for changed in (dict(task_id=self.other),dict(section_number=1),dict(material_version='outdated')):
                denied=submit({**original,**changed})
                self.assertIn(denied.status_code,(400,403,404,409))
                self.assertNotIn(EXPLANATION,denied.get_data(as_text=True))
            expected(0)
            done=submit(original)
            self.assertEqual(done.status_code,200,(done.status_code,(done.json or {}).get('error')))
            data=done.json
            self.assertEqual(self.check_response(data,self.a),control)
            self.assertEqual(data['task']['status'],'done')
            self.assertFalse(data.get('replayed'))
            saved=data['attempt_id']
            self.assertTrue(saved)
            expected(1)
            for result in (submit({**original,'duration_seconds':23}),read(self.a,self.round)):
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json['attempt_id'],saved)
                self.assertTrue(result.json['replayed'])
                self.assertFalse(result.json['newly_completed'])
                self.assertEqual(self.check_response(result.json,self.a),control)
            self.assertEqual(submit({**original,'answers':{'11,12':'A,C','13':'hatchery'}}).status_code,409)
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
            media_url=url(self.a)+'/audio/'+self.v
            def sound(code):
                res=self.d.get(media_url,base_url=ch.LAB,headers={**H,'Range':'bytes=0-12'})
                try:
                    self.assertEqual(res.status_code,code)
                    if code==206:
                        self.assertEqual(res.get_data(),self.audio.read_bytes()[:13])
                finally:
                    res.close()
            sound(206)
            self.audio.write_bytes(self.audio.read_bytes()+b'\0'*16)
            sound(403)
            stale=read(self.a,self.round)
            self.assertEqual(stale.status_code,200)
            self.assertEqual(stale.json.get('review_unavailable'),'material_changed')
            self.assertFalse(stale.json.get('review'))
            self.assertEqual(stale.json['attempt_id'],saved)
            expected(1)
            print('REVIEW_DESKTOP 2/3 partial 11,12 | unchanged sibling | one round | retry | revocation | stale version')

            self.audio.unlink()
            tasks=self.d.get('/api/practice/tasks',base_url=ch.LAB,headers=H).json['groups']
            known={r['id']:r for group in tasks.values() for r in group}
            retained=known[self.a]['desktop_listening']
            self.assertTrue(retained['score_only'])
            self.assertEqual((retained['correct'],retained['total']),(2,3))
            self.assertFalse(known.get(self.b,{}).get('desktop_listening'))
            missing=read(self.a,self.round)
            self.assertEqual(missing.status_code,200)
            self.assertEqual(missing.json.get('attempt_id'),saved)
            self.assertFalse(missing.json.get('review'))
            unavailable=self.d.get(url(self.a),base_url=ch.LAB,headers=H)
            self.assertEqual(unavailable.status_code,200)
            for item in ('成绩已保留',f'#{saved}'):
                self.assertIn(item,unavailable.get_data(as_text=True))
            self.assertNotIn(SENTENCE,unavailable.get_data(as_text=True))
            expected(1)
            print('REVIEW_UNAVAILABLE receipt only, no material after audio removed')

        def test_audio_and_progress(self):
            from datetime import timedelta
            from sqlalchemy import event
            root=f'/practice/desktop/listening/{self.a}/{BOOK}/2'
            audio=root+'/audio/'+self.v
            client=self.d
            media=self.audio.read_bytes()
            self.assertGreater(len(media),600)
            def get(path,code=200,byte_range=None,method='GET'):
                headers=dict(H)
                if byte_range:headers.update(Range='bytes='+byte_range)
                r=client.open(path,base_url=ch.LAB,headers=headers,method=method)
                self.assertEqual(r.status_code,code)
                try:
                    self.assertIn('no-store',r.headers.get('Cache-Control',''))
                    data=r.get_data()
                    for value in (EXPLANATION,SENTENCE,'OtherSegment945',self.link):
                        self.assertNotIn(value.encode(),data)
                    return data,r.headers
                finally:
                    r.close()
            with self.app.app_context():
                engine=db.engine
            writes=[]
            def observe(conn,cursor,stmt,params,ctx,many):
                op=stmt.lstrip().split(' ',1)[0].upper()
                if op in {'INSERT','UPDATE','DELETE','REPLACE'}:writes.append(op)
            event.listen(engine,'before_cursor_execute',observe)
            try:
                for cycle in range(2):
                    get(ch.DESKTOP_ENTRY)
                    rows=json.loads(get('/api/practice/tasks')[0])['groups']
                    tasks={row['id']:row for group in rows.values() for row in group}
                    self.assertNotIn(self.other,tasks)
                    for task in (self.a,self.b):
                        details=tasks[task]['desktop_listening']
                        self.assertEqual((details['material'],details['scope']),(BOOK,2))
                    page=get(root)[0]
                    self.assertIn(self.v.encode(),page)
                    self.assertNotIn(b'hatchery',page)
                    self.assertNotIn(b'synthetic-bucket',page)
                    self.assertNotIn(b'/static/listening/'+FILENAME.encode(),page)
                    get(root+'/submission')
                    body,head=get(audio,method='HEAD')
                    self.assertEqual((body,int(head['Content-Length'])),(b'',len(media)))
                    body,full=get(audio)
                    self.assertEqual(body,media)
                    self.assertEqual(full.get('Accept-Ranges'),'bytes')
                    for query,lo,hi in [('0-39',0,39),('25-70',25,70),('-55',len(media)-55,len(media)-1),('67-',67,len(media)-1)]:
                        data,headers=get(audio,206,query)
                        self.assertEqual(data,media[lo:hi+1])
                        self.assertEqual(headers['Content-Range'],f'bytes {lo}-{hi}/{len(media)}')
                    get(audio,416,str(len(media))+'-')
            finally:
                event.remove(engine,'before_cursor_execute',observe)
            self.assertFalse(writes)
            with patch.dict(self.app.config,PRACTICE_DESKTOP_USER_IDS=''):
                get(audio,403,'1-6')
            for gap in (1,-10):
                with self.app.app_context():
                    task=db.session.get(Task,self.a)
                    task.date=(beijing_today()+timedelta(days=gap)).isoformat()
                    db.session.commit()
                get(audio,403,'0-9')
                get(root,403)
                get(root+'/submission',403)
            with self.app.app_context():
                self.assertIsNone(db.session.get(Task,self.a).listening_access_token)
                self.assertIsNone(db.session.get(Task,self.a).listening_test_submission)
            print('REVIEW_AUDIO HEAD/GET, 4 byte ranges x 2, 416, date and admission gates, no writes or solution')
    ''')
            case 'resume':
                body=textwrap.dedent(r'''
    from unittest.mock import patch
    from datetime import datetime,timedelta
    import json,re
    from sqlalchemy import event
    from tests import test_practice_channel_isolation_app as ch
    from tests import test_practice_vocabulary_routes as group
    from tests import test_practice_vocabulary_review_routes as review
    from models import (db,Task,StudentProfile,User,DictationBook,DictationWord,
                        VocabularyLearningFlow,VocabularyTaskSettlement,VocabularyReviewSession,
                        VocabularyReviewAttempt,VocabularyReviewSettlement,VocabularyReviewItem,
                        VocabularyLearningQuestion,StudentVocabularyMastery)
    from services.task_date_gate import beijing_today
    from services.vocabulary_mastery import ensure_mastery,ensure_word_sense

    class Compare(ch._DesktopCase):
        _view=group.VocabularyWebRoutesTest._view
        _finish=group.VocabularyWebRoutesTest._finish
        _question_payload=group.VocabularyWebRoutesTest._question_payload
        _answer=review.VocabularyIndependentWebTest.answer

        def setUp(self):
            super().setUp()
            settings=self.config('desktop_only')
            settings.update(PRACTICE_VOCABULARY_WEB_ENABLED=True,
                             PRACTICE_APP_WORDS_V2_ENABLED=True,
                             PRACTICE_APP_WORD_STUDY_V2_ENABLED=True,
                             PRACTICE_APP_WORD_HISTORY_V2_ENABLED=True)
            self.enterContext(patch.dict(self.app.config,settings))
            with self.app.app_context():
                self.assertIn('practice-batch1-tests-',db.engine.url.database)
                book=DictationBook(title='D15 Independent',word_count=4,created_by=self.ids['teacher'],is_active=True)
                db.session.add(book)
                db.session.flush()
                words=[]
                for i,(en,cn,phrase,sentence) in enumerate([
                    ('rely','依靠','rely on','Local traders rely on the railway.'),
                    ('protect','保护','protect from','Walls protect the town from storms.'),
                    ('inspect','检查','inspect the bridge','Engineers inspect the bridge.'),
                    ('notice','注意到','notice a change','Visitors notice a change.')],1):
                    word=DictationWord(book_id=book.id,sequence=i,word=en,translation=cn,
                                       core_meaning_zh=cn,usage_pattern=phrase,example_en=sentence)
                    db.session.add(word)
                    words.append(word)
                db.session.flush()
                self.wids=[w.id for w in words]
                for key in ['plain','w5','desktop','both']:
                    task=db.session.get(Task,self.tasks[key])
                    task.dictation_book_id=book.id
                    task.dictation_word_start=1
                    task.dictation_word_end=2
                    task.category='词汇'
                    task.detail='独立合成练习'
                    task.vocabulary_goal='reading'
                    task.dictation_mode='en_to_zh'
                    user=db.session.get(User,self.ids[key])
                    for idx,days in [(2,-1),(3,3)]:
                        rec=ensure_mastery(user,words[idx],ensure_word_sense(words[idx]))
                        rec.meaning_recall_stage=0 if days<0 else 1
                        rec.meaning_recall_last_answered_at=datetime.utcnow()-timedelta(days=2)
                        rec.meaning_recall_next_due_at=datetime.utcnow()+timedelta(days=days)
                db.session.commit()

        def choose(self,key):
            self.student_id=self.ids[key]
            self.task_id=self.tasks[key]
            self.desktop=key in ('desktop','both')
            self.origin=ch.LAB if self.desktop else 'http://localhost'
            self.d=self.signed_in(key,base=self.origin)
            self.markers=ch.DESKTOP_MARKERS if self.desktop else {}
            prefix='/practice/desktop/words/' if self.desktop else '/practice/vocabulary/'
            self.page=prefix+'tasks/'+str(self.task_id)
            self.review=prefix+'review'
            self.url={}

        def open_page(self,review=False):
            path=self.review if review else self.page
            response=self.d.get(path,base_url=self.origin,headers=self.markers)
            self.assertEqual(response.status_code,200, (response.status_code,(response.get_json(silent=True) or {}).get('error')))
            html=response.get_data(as_text=True)
            raw=re.search(r'<script[^>]*id="pv-boot"[^>]*>(.*?)</script>',html,re.S)
            self.assertTrue(bool(raw))
            boot=json.loads(raw[1])
            self.url[review]=(boot['api_base'],{**self.markers,'X-CSRF-Token':boot['csrf_token'],
                              'X-Practice-Identity':boot['identity_key'],'Origin':self.origin})
            if self.desktop:
                self.assertIn('no-store',response.headers.get('Cache-Control',''))
                self.assertIn('/desktop/',boot['api_base'])

        def request(self,kind,payload=None,review=False,method='GET',expected=200):
            base,h=self.url[review]
            if self.desktop and method=='POST':
                payload=dict(payload or {})
                if kind in ('review/answers','review/corrections'):payload.update(response_kind='answer')
                if kind=='review/settle':payload.update(duration_seconds=24)
            resp=self.d.open(base+'/'+kind,method=method,headers=h,base_url=self.origin,
                             **({'json':payload or {}} if method=='POST' else {}))
            self.assertEqual(resp.status_code,expected,(kind,resp.status_code,(resp.get_json(silent=True) or {}).get('error')))
            return resp.get_json()

        def _post(self,action,payload=None,task_id=None,expected=200):
            return self.request(action,payload,False,'POST',expected)
        def rpt(self,action,payload=None):
            return self.request(action,payload,True,'POST')

        def reads(self,fn):
            with self.app.app_context():
                engine=db.engine
            writes=[]
            def record(conn,cursor,sql,params,ctx,many):
                op=sql.lstrip().split(' ',1)[0].upper()
                if op in {'INSERT','UPDATE','DELETE','REPLACE'}:writes.append(op)
            event.listen(engine,'before_cursor_execute',record)
            try:
                fn()
            finally:
                event.remove(engine,'before_cursor_execute',record)
            self.assertFalse(writes)

        def desk_status(self,phase):
            if not self.desktop:return
            r=self.d.get('/api/practice/tasks',base_url=self.origin,headers=self.markers)
            self.assertEqual(r.status_code,200)
            own={row['id']:row for rows in r.get_json()['groups'].values() for row in rows}
            self.assertTrue(self.task_id in own)
            self.assertFalse(set(own) & (set(self.tasks.values())-{self.task_id}))
            item=own[self.task_id]
            self.assertTrue(item.get('desktop_words'))
            self.assertNotIn('url',item)
            self.assertNotIn('queue_token',item)
            self.assertEqual(item['status'],{'before':'pending','partway':'in_progress','finished':'done'}[phase])

        def test_reopen(self):
            self.choose('both')
            self.open_page()
            self.open_page(True)
            self.assertEqual(self.request('state')['stage'],'review_gate')
            batch=self._post('review/claim')['review']
            def check():
                self.open_page()
                data=self.request('state')
                self.assertEqual(data['stage'],'review')
                self.assertEqual(data['review']['session_id'],batch['session_id'])
                self.assertEqual(data['review']['items'][0]['review_item_id'],batch['items'][0]['review_item_id'])
                return data['review']['items'][0]
            self.reads(check)
            def answer(action,payload):
                return self._post('review/'+action,payload)
            wrong=self._answer(batch,wrong=True)
            self.assertFalse(answer('answers',wrong)['feedback']['is_correct'])
            self.assertTrue(check()['correction_required'])
            corrected=self._answer(batch,attempt='examined-correction')
            self.assertTrue(answer('corrections',corrected)['feedback']['correction_is_correct'])
            self.assertFalse(check()['correction_required'])
            self.reads(check)
            with self.app.app_context():
                self.assertEqual(VocabularyReviewSession.query.filter_by(student_id=self.student_id).count(),1)
                self.assertEqual(VocabularyReviewSettlement.query.filter_by(student_id=self.student_id).count(),0)
                self.assertEqual(VocabularyLearningFlow.query.filter_by(task_id=self.task_id).count(),0)
            answer('settle',review.VocabularyIndependentWebTest.settlement_payload(batch))
            self.assertEqual(self.request('state')['stage'],'not_started')
            print('REVIEW_REOPEN same active batch and item, before answer, awaiting correction and before settlement')
            self.choose('desktop')
            self.open_page()
            self.open_page(True)
            def page_reachable(r):
                if r.status_code in (302,303):
                    self.assertEqual(r.location,ch.DESKTOP_ENTRY)
                else:
                    self.assertIn(r.status_code,(403,404,409))
                    self.assertEqual(r.mimetype,'text/html')
                    self.assertIn(b'href="/practice/desktop/"',r.data)
            def expired():
                for path in [self.page,self.review]:
                    response=self.app.test_client().get(path,headers=self.markers,base_url=self.origin)
                    page_reachable(response)
                with patch.dict(self.app.config,PRACTICE_DESKTOP_USER_IDS=''):
                    for path in [self.page,self.review]:
                        page_reachable(self.d.get(path,headers=self.markers,base_url=self.origin))
                        state=self.d.get(path+'/state',headers=self.markers,base_url=self.origin)
                        self.assertEqual(state.status_code,403)
                        self.assertTrue(state.is_json)
            self.reads(expired)
            with self.app.app_context():
                task=db.session.get(Task,self.task_id)
                task.cancelled_at=datetime.utcnow()
                db.session.commit()
            def closed():
                page_reachable(self.d.get(self.page,headers=self.markers,base_url=self.origin))
                state=self.d.get(self.page+'/state',headers=self.url[False][1],base_url=self.origin)
                self.assertIn(state.status_code,(403,404))
                self.assertTrue(state.is_json)
            self.reads(closed)
            print('REVIEW_UNAVAILABLE stale desk, signed out, withdrawn or cancelled, reachable home + JSON state')
    ''')
            case _:
                body=textwrap.dedent(r'''
    from unittest.mock import patch
    from datetime import datetime,timedelta
    import json,re
    from sqlalchemy import event
    from tests import test_practice_channel_isolation_app as ch
    from tests import test_practice_vocabulary_routes as group
    from tests import test_practice_vocabulary_review_routes as review
    from models import (db,Task,StudentProfile,User,DictationBook,DictationWord,
                        VocabularyLearningFlow,VocabularyTaskSettlement,VocabularyReviewSession,
                        VocabularyReviewAttempt,VocabularyReviewSettlement,VocabularyReviewItem,
                        VocabularyLearningQuestion,StudentVocabularyMastery)
    from services.task_date_gate import beijing_today
    from services.vocabulary_mastery import ensure_mastery,ensure_word_sense

    class Compare(ch._DesktopCase):
        _view=group.VocabularyWebRoutesTest._view
        _finish=group.VocabularyWebRoutesTest._finish
        _question_payload=group.VocabularyWebRoutesTest._question_payload
        _answer=review.VocabularyIndependentWebTest.answer

        def setUp(self):
            super().setUp()
            settings=self.config('desktop_only')
            settings.update(PRACTICE_VOCABULARY_WEB_ENABLED=True,
                             PRACTICE_APP_WORDS_V2_ENABLED=True,
                             PRACTICE_APP_WORD_STUDY_V2_ENABLED=True,
                             PRACTICE_APP_WORD_HISTORY_V2_ENABLED=True)
            self.enterContext(patch.dict(self.app.config,settings))
            with self.app.app_context():
                self.assertIn('practice-batch1-tests-',db.engine.url.database)
                book=DictationBook(title='D15 Independent',word_count=4,created_by=self.ids['teacher'],is_active=True)
                db.session.add(book)
                db.session.flush()
                words=[]
                for i,(en,cn,phrase,sentence) in enumerate([
                    ('rely','依靠','rely on','Local traders rely on the railway.'),
                    ('protect','保护','protect from','Walls protect the town from storms.'),
                    ('inspect','检查','inspect the bridge','Engineers inspect the bridge.'),
                    ('notice','注意到','notice a change','Visitors notice a change.')],1):
                    word=DictationWord(book_id=book.id,sequence=i,word=en,translation=cn,
                                       core_meaning_zh=cn,usage_pattern=phrase,example_en=sentence)
                    db.session.add(word)
                    words.append(word)
                db.session.flush()
                self.wids=[w.id for w in words]
                for key in ['plain','w5','desktop','both']:
                    task=db.session.get(Task,self.tasks[key])
                    task.dictation_book_id=book.id
                    task.dictation_word_start=1
                    task.dictation_word_end=2
                    task.category='词汇'
                    task.detail='独立合成练习'
                    task.vocabulary_goal='reading'
                    task.dictation_mode='en_to_zh'
                    user=db.session.get(User,self.ids[key])
                    for idx,days in [(2,-1),(3,3)]:
                        rec=ensure_mastery(user,words[idx],ensure_word_sense(words[idx]))
                        rec.meaning_recall_stage=0 if days<0 else 1
                        rec.meaning_recall_last_answered_at=datetime.utcnow()-timedelta(days=2)
                        rec.meaning_recall_next_due_at=datetime.utcnow()+timedelta(days=days)
                db.session.commit()

        def choose(self,key):
            self.student_id=self.ids[key]
            self.task_id=self.tasks[key]
            self.desktop=key in ('desktop','both')
            self.origin=ch.LAB if self.desktop else 'http://localhost'
            self.d=self.signed_in(key,base=self.origin)
            self.markers=ch.DESKTOP_MARKERS if self.desktop else {}
            prefix='/practice/desktop/words/' if self.desktop else '/practice/vocabulary/'
            self.page=prefix+'tasks/'+str(self.task_id)
            self.review=prefix+'review'
            self.url={}

        def open_page(self,review=False):
            path=self.review if review else self.page
            response=self.d.get(path,base_url=self.origin,headers=self.markers)
            self.assertEqual(response.status_code,200, (response.status_code,(response.get_json(silent=True) or {}).get('error')))
            html=response.get_data(as_text=True)
            raw=re.search(r'<script[^>]*id="pv-boot"[^>]*>(.*?)</script>',html,re.S)
            self.assertTrue(bool(raw))
            boot=json.loads(raw[1])
            self.url[review]=(boot['api_base'],{**self.markers,'X-CSRF-Token':boot['csrf_token'],
                              'X-Practice-Identity':boot['identity_key'],'Origin':self.origin})
            if self.desktop:
                self.assertIn('no-store',response.headers.get('Cache-Control',''))
                self.assertIn('/desktop/',boot['api_base'])

        def request(self,kind,payload=None,review=False,method='GET',expected=200):
            base,h=self.url[review]
            if self.desktop and method=='POST':
                payload=dict(payload or {})
                if kind in ('review/answers','review/corrections'):payload.update(response_kind='answer')
                if kind=='review/settle':payload.update(duration_seconds=24)
            resp=self.d.open(base+'/'+kind,method=method,headers=h,base_url=self.origin,
                             **({'json':payload or {}} if method=='POST' else {}))
            self.assertEqual(resp.status_code,expected,(kind,resp.status_code,(resp.get_json(silent=True) or {}).get('error')))
            return resp.get_json()

        def _post(self,action,payload=None,task_id=None,expected=200):
            return self.request(action,payload,False,'POST',expected)
        def rpt(self,action,payload=None):
            return self.request(action,payload,True,'POST')

        def reads(self,fn):
            with self.app.app_context():
                engine=db.engine
            writes=[]
            def record(conn,cursor,sql,params,ctx,many):
                op=sql.lstrip().split(' ',1)[0].upper()
                if op in {'INSERT','UPDATE','DELETE','REPLACE'}:writes.append(op)
            event.listen(engine,'before_cursor_execute',record)
            try:
                fn()
            finally:
                event.remove(engine,'before_cursor_execute',record)
            self.assertFalse(writes)

        def desk_status(self,phase):
            if not self.desktop:return
            r=self.d.get('/api/practice/tasks',base_url=self.origin,headers=self.markers)
            self.assertEqual(r.status_code,200)
            own={row['id']:row for rows in r.get_json()['groups'].values() for row in rows}
            self.assertTrue(self.task_id in own)
            self.assertFalse(set(own) & (set(self.tasks.values())-{self.task_id}))
            item=own[self.task_id]
            self.assertTrue(item.get('desktop_words'))
            self.assertNotIn('url',item)
            self.assertNotIn('queue_token',item)
            self.assertEqual(item['status'],{'before':'pending','partway':'in_progress','finished':'done'}[phase])

        def cycle(self,key):
            self.choose(key)
            def unopened():
                self.desk_status("before")
                for _ in range(2):
                    self.open_page()
                    self.open_page(True)
                    self.assertEqual(self.request('state')['stage'],'review_gate')
                    self.assertEqual(self.request('state',review=True)['stage'],'review_home')
            self.reads(unopened)
            with self.app.app_context():
                self.assertFalse(VocabularyLearningFlow.query.filter_by(task_id=self.task_id).count())
            active=self.rpt('review/claim')['review']
            self.assertEqual([i['word_id'] for i in active['items']],[self.wids[2]])
            def resumed():
                self.open_page(True)
                self.assertEqual(self.request('state',review=True)['review']['session_id'],active['session_id'])
            self.reads(resumed)
            wrong=self._answer(active,wrong=True)
            self.assertFalse(self.rpt('review/answers',wrong)['feedback']['is_correct'])
            fixed=self._answer(active,attempt='d15-correct')
            self.assertTrue(self.rpt('review/corrections',fixed)['feedback']['correction_is_correct'])
            self.reads(resumed)
            result=self.rpt('review/settle',review.VocabularyIndependentWebTest.settlement_payload(active))
            self.assertEqual(result['settlement']['correct_count'],0)
            self.assertEqual(self.rpt('review/settle',review.VocabularyIndependentWebTest.settlement_payload(active))['settlement']['correct_count'],0)
            with self.app.app_context():
                item=db.session.get(VocabularyReviewItem,active['items'][0]['review_item_id'])
                self.assertFalse(item.first_is_correct)
                self.assertEqual(VocabularyReviewSettlement.query.filter_by(session_id=active['session_id']).count(),1)
                self.assertEqual(db.session.get(Task,self.task_id).status,'pending')
                self.assertEqual(VocabularyTaskSettlement.query.filter_by(task_id=self.task_id).count(),0)
                self.assertEqual(VocabularyReviewAttempt.query.filter_by(session_id=active['session_id']).count(),2)
            self.assertEqual(self.request('state')['stage'],'not_started')
            flow=self._view()
            missed=self._question_payload(flow,forgot=True)
            self.assertFalse(self._post('answers',missed)['feedback']['is_correct'])
            self.assertFalse(self._post('answers',missed)['feedback']['is_correct'])
            def partway():
                self.desk_status("partway")
                self.open_page()
                self.assertEqual(self.request('state')['stage'],'learning' if self.desktop else 'in_progress')
            self.reads(partway)
            complete=self._finish()
            args={'queue_token':complete['queue_token'],'duration_seconds':71}
            first=self._post('settle',args)['settlement']
            again=self._post('settle',dict(args,duration_seconds=92))
            self.assertTrue(again.get('already_settled'))
            self.assertEqual(first['correct_count']+1,first['total_count'])
            self.assertEqual(first['scored_forgotten_count'],1)
            def finished():
                self.desk_status("finished")
                self.open_page()
                state=self.request('state')
                self.assertEqual(state['stage'],'result')
                self.assertEqual(state['settlement']['correct_count'],first['correct_count'])
                self.open_page(True)
                self.assertEqual(self.request('state',review=True)['stage'],'review_home')
            self.reads(finished)
            with self.app.app_context():
                from services.vocabulary_autonomous_review import _iter_due_candidates
                user=db.session.get(User,self.student_id)
                self.assertEqual(len(list(_iter_due_candidates(user,datetime.utcnow()))),0)
            with self.app.app_context():
                self.assertEqual(VocabularyTaskSettlement.query.filter_by(task_id=self.task_id).count(),1)
                self.assertEqual(db.session.get(Task,self.task_id).actual_seconds,71)
                self.assertEqual(db.session.get(Task,self.task_id).status,'done')
            print('REVIEW_'+key.upper(),'due gated, pending settlement, correction retained, forgot, duplicate, zero GET writes',first['correct_count'],first['total_count'])
            return (first['total_count'],first['correct_count'],first['accuracy'],first['scored_forgotten_count'])

        def task_started(self,key):
            self.choose(key)
            def agenda(old):
                with self.app.app_context():
                    user=db.session.get(User,self.student_id)
                    word=db.session.get(DictationWord,self.wids[2])
                    rec=ensure_mastery(user,word,ensure_word_sense(word))
                    rec.meaning_recall_stage=0 if old else 1
                    rec.meaning_recall_next_due_at=datetime.utcnow()+timedelta(days=-1 if old else 4)
                    db.session.commit()
            agenda(False)
            self.open_page()
            self.open_page(True)
            self.assertEqual(self.request('state')['stage'],'not_started')
            self.assertEqual(self.request('state',review=True)['stage'],'review_home')
            result=self.rpt('review/claim')
            self.assertTrue(result.get('empty'))
            with self.app.app_context():
                self.assertEqual(VocabularyReviewSession.query.filter_by(student_id=self.student_id).count(),0)
            flow=self._view()
            agenda(True)
            def reload():
                self.open_page()
                self.assertEqual(self.request('state')['stage'],'learning' if self.desktop else 'in_progress')
            self.reads(reload)
            continued=self._post('sync')['flow']
            self.assertEqual(continued['current_question']['learning_question_id'],flow['current_question']['learning_question_id'])
            with self.app.app_context():
                self.assertEqual(VocabularyReviewSession.query.filter_by(student_id=self.student_id).count(),0)
                self.assertEqual(VocabularyLearningFlow.query.filter_by(task_id=self.task_id).count(),1)
            print('REVIEW_'+key.upper(),'no empty claim, active assignment remained on same question')

        def test_equivalent_results(self):
            baseline=self.cycle('plain')
            self.assertEqual(self.cycle('desktop'),baseline)
            self.task_started('w5')
            self.task_started('both')
    ''')
        if mode=='word_writing':
            body=body.replace("task.vocabulary_goal='reading'","task.vocabulary_goal='writing'").replace("task.dictation_mode='en_to_zh'","task.dictation_mode='zh_to_en'")
        probe=work/'tests/test_d15_main_qa.py'
        assert not probe.exists()
        probe.write_text(body)
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_d15_main_qa'],cwd=work,env=env,capture_output=True,text=True,timeout=90)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ','subprocess.CalledProcessError','FileNotFoundError','PermissionError','OSError', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        rc=result.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
```

</details>

<details><summary>四个选义界面检查，默认不保存图片</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-5/docs/reviews/student-practice-w6-20261218/d1-5
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd15.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
  GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
  "$python" -I -B - "$here" "" <<'PY'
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
temp.write_text(raw)
addon=m.LAB/'words.cjs'
raw=(folder/'words.cjs').read_text()
anchor="  const glossary ="
once(anchor, ("""  const fs=require('node:fs'), path=require('node:path');
  const win=require('electron').BrowserWindow.fromWebContents(wc);
  const inspect=async name=>{
    await sleep(480);
    assert(!win.isVisible() && !win.isFocused());
    const geom=await run('({width:innerWidth,height:innerHeight,bodyWidth:document.documentElement.scrollWidth})');
    assert(geom.width<=1024 && geom.width>=980 && geom.bodyWidth<=geom.width+1);
    mark('main-'+name+'-'+geom.width+'x'+geom.height);
    if(OUT) {
      const shot=await wc.capturePage();
      assert(!shot.isEmpty());
      fs.writeFileSync(path.join(OUT,name+'.png'),shot.toPNG(),{flag:'wx'});
    }
  };
""").replace('OUT',json.dumps(sys.argv[2]))+anchor)
for line,name in [("await go('review_correction');",'review'),("await refresh('familiarity');",'study'),("await refresh('question');",'question'),("await refresh('result');",'result')]:
    once(line,line+"\n  await inspect('"+name+"');")
addon.write_text(raw)
sys.argv[1:]=['--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D15_CLEAN_EXIT

ONLINE
```

</details>

拼写用例先按下段运行一次，再将 `"$here" "wrong"` 改为 `"$here" "forgot"` 运行一次。只改变临时合成任务、控件操作与相应的数据库预期。

<details><summary>最小窗口内拼写和忘词后订正</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-5/docs/reviews/student-practice-w6-20261218/d1-5
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd15.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
  GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
  "$python" -I -B - "$here" "wrong" <<'PY'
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
temp.write_text(raw)
addon=m.LAB/'words.cjs'
raw=(folder/'words.cjs').read_text()
anchor="  const glossary ="
once(anchor,"""  const win = require('electron').BrowserWindow.fromWebContents(wc);
  win.setSize(1024,700);
  await sleep(150);
  const clip=await run('({w:innerWidth,h:innerHeight})');
  assert(clip.w===1024 && clip.h>600 && clip.h<=700);
  assert(!win.isVisible() && !win.isFocused());
  mark('spelling-window-'+clip.w+'x'+clip.h);
"""+anchor)
anchor='    const value = correction'
once(anchor,"""    if(await run("!!document.querySelector('#pv-answer')")) {
      const answer = correction ? prompt : Object.keys(glossary).find(k=>glossary[k]===prompt);
      assert(['abandon','benefit'].includes(answer));
      const typed = right ? answer : 'unknown';
      await run("document.querySelector('#pv-answer').focus()");
      assert(await run("document.querySelector('#pv-answer').getBoundingClientRect().bottom<=innerHeight"));
      await wc.insertText(typed);
      await wait("document.querySelector('#pv-answer')?.value === "+JSON.stringify(typed));
      mark(correction ? 'copy-corrected-spelling' : right ? 'type-spelling' : 'type-wrong-spelling');
      return typed;
    }
"""+anchor)
once("""assert.equal(+await run('document.querySelector("[aria-checked=true]").dataset.option'),idx);""",
     """assert.equal(await run("document.querySelector('#pv-answer').value"),idx);
  assert(['abandon','benefit'].includes(idx));""")
if sys.argv[2]=="forgot":
    start=raw.index("  await select(false);\n  if (!input.online)")
    end=raw.index("  await refresh('correction');",start)
    raw=raw[:start]+"""  await click('[data-action=forgot]');
  await state('correction');
  mark('forgot-needs-correction');
"""+raw[end:]
else:
    assert sys.argv[2]=="wrong"
    once("  await go('correction');\n  await refresh('correction');\n  await select(true,true);\n","")
    once(",'corrections'])","])")
    once("  await go('retry_intro');","  await go('retry_intro');\n  assert(!writes.includes('corrections'));\n  mark('spelling-direct-retry');")
    import audit
    from types import ModuleType
    # Original runner expects an extra meaning-choice correction. Here the
    # normal spelling mistake must have none. Keep all other SQL checks intact.
    audit_copy=ModuleType("spelling_audit")
    code=(folder/'audit.py').read_text()
    assert code.count(") == (2, 1, 1, 1)")==1
    code=code.replace(") == (2, 1, 1, 1)",") == (2, 1, 0, 1)").replace("sum(correction_is_correct)","coalesce(sum(correction_is_correct),0)").replace("corrections=1,","corrections=0,",1)
    exec(compile(code,"temporary-spelling-audit.py","exec"),audit_copy.__dict__)
    audit.audit=audit_copy.audit
addon.write_text(raw)
import candidate
assert candidate.HERE==folder
fixture=(folder/'due.py').read_text()
anchor='        task.dictation_word_end = 2'
assert fixture.count(anchor)==1
(m.LAB/'due.py').write_text(fixture.replace(anchor,anchor+"\n        task.vocabulary_goal='writing'\n        task.dictation_mode='zh_to_en'"))
(m.LAB/'inherited.json').write_bytes((folder/'inherited.json').read_bytes())
candidate.HERE=m.LAB
sys.argv[1:]=['--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D15_CLEAN_EXIT

ONLINE
```

</details>

<details><summary>复习和作业结算成功后丢失回执</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-5/docs/reviews/student-practice-w6-20261218/d1-5
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd15.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
  GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
  "$python" -I -B - "$here" "" <<'PY'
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
temp.write_text(raw)
addon=m.LAB/'words.cjs'
raw=(folder/'words.cjs').read_text()
anchor="  const glossary ="
once(anchor, """  const lose=async kind=>{
    await run('('+ (function(op){
      const send=window.fetch.bind(window);
      window.lostSuccesses=0;
      window.fetch=async function(url,opt) {
        const reply=await send(url,opt);
        if (opt?.method==='POST' && url===location.pathname+'/'+op && reply.ok) {
          await reply.arrayBuffer();
          window.lostSuccesses++;
          throw new TypeError('synthetic response loss');
        }
        return reply;
      };
    }).toString()+')('+JSON.stringify(kind)+')');
  };
  const lost=async kind=>{
    await go('settle_failed');
    assert.equal(await run('window.lostSuccesses'),2);
    assert.equal(writes.filter(x=>x===kind).length,2);
    mark('two-successful-responses-lost-'+kind.replace('/','-'));
  };
"""+anchor)
once("  await go(input.online ? 'familiarity' : 'review_done');","""  await lose('review/settle');
  await lost('review/settle');
  await refresh('pending_write');
  await go('familiarity');
  assert.equal(writes.filter(x=>x==='review/settle').length,3);
  mark('idempotent-review-recovery');""")
once("  await click(primary);\n  await score();","""  await lose('settle');
  await lost('settle');
  await refresh('result');
  assert.equal(writes.filter(x=>x==='settle').length,2);
  mark('receipt-read-no-resend');
  await score();""")
once("['settle','review/settle','review/answers'", "['review/answers'")
addon.write_text(raw)
sys.argv[1:]=['--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D15_CLEAN_EXIT

ONLINE
```

</details>
