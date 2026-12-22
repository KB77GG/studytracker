> **D1.4 历史记录** · 对应交接提交 99db040e1aa3。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.4 听力练习主审验收

**2026-12-21，Mac 本机隔离版通过。** 学生可以从学习桌打开本人已安排的单节剑雅听力，边听边答、续答、交卷，从服务器回执看错题，选出题干和原文里意思相近的表达。已完成作业重开时仍是原回执，只能复盘。

[播放与作答](media/practice.png) · [第 12 题错因](media/review.png) · [同义替换对照](media/pairs.png) · [实施记录](README.md) · [执行对话匿名证据](evidence.json)

## 本轮验收

在 `/ORIGINAL_TREE/d1-4` 的 `codex/sage-d14-listening-20261221@a7c7c85cb1694abe76dfc997925aad37da07b1cd`，按 [继承清单](inherited.json) 引入 D1.3 的 110 份源码、测试和说明。主审先查验 D1.3 的 125 项、PWA 的 377 项，独立复跑使用当前工作区，包括新增文件。合并计算 117 份代码、测试和渠道说明的摘要为 `0c2942a16c4168521a008166df1b4e17005811475d6fc540dd7523ea7fa664bb`。验收用服务端快照共 451 份文件，含临时引用的 5 份界面资源，摘要 `e5f900261fdce873603b97bca80965b36e95630db8a434d3abc11cff9a19b23b`。主审后 35 M、98 ??，暂存 0。[全路径](files.json) 计 133 项，含清单自身。[增量](delta.json) 计 41 项，排除两个生成清单。

主审使用 Electron 45.8.2、arm64、独立资料目录和隐藏窗口。仅本机随机回环端口，临时 SQLite、虚构任务与试题。所有运行都开启 `--mute-audio`，未改变系统音量。

| 主审复跑 | 得分 | 暂停 / 续播 / 切题 / 刷新后的媒体时间（毫秒） |
| --- | --- | --- |
| 听力正常提交 | 3/4 | 585 / 1076 / 1077 / 1391 |
| 听力断网重试 | 3/4 | 602 / 1082 / 1083 / 1397 |
| 阅读正常提交 | 1/2 | 精读原文和译文、只读回看 |
| 阅读断网重试 | 1/2 | 精读原文和译文、只读回看 |
| WAV 倍速与定位 | 3/4 | 571 / 1043 / 1049 / 1371 |
| MP3 倍速与定位 | 3/4 | 595 / 1060 / 1062 / 1389 |
| 从第 11 题切到错题 | 3/4 | 565 / 1040 / 1047 / 1370 |

- 七轮均得到 `D14_PASS` 和 `D14_CLEAN_EXIT`。五轮听力错的都是第 12 题，两轮阅读均错第 4 题。每轮临时库只有一次作答、一个轮次、一份提交和一条成绩。正常提交与断网重试的听力报告和执行对话对应报告仅有媒体时间采样差异。断网阅读报告逐项一致。30 份服务子进程报告齐全，非回环请求、微信调用、扫码行、额外端口连接、下载及残留进程均为 0。
- 暂停 400 毫秒内波动小于 60 毫秒，刷新后与保存时的位置相差不到 100 毫秒，保持暂停。额外三轮使用播放控件验证 1.25 倍速和静音刷新恢复，定位第 10 秒、回退到第 5 秒、解除播放器静音并继续播放。外框 1024×700，内容区 1024×668。界面取自隐藏窗口。最后一轮从答对的第 11 题切换到错题，在初次复盘与重开后均稳定显示第 12 题，错题 1/1。
- 题干选 `catch`，本节原文选 `Board` 后能看到解析和自主核对提示。未新增机器语义评分或人工审定关系。两种音频都是运行时生成的 18 秒测试音，不含人声。未验证听感、扬声器、真实试卷、精听时间轴或准确率。
- 临时服务在交卷前关闭时不提前出分。恢复后点击“核对回执”和“重试本次交卷”只记一轮。服务端另测已写入后同轮重发、不同作业、变更材料和撤权。独立三题合成例中，共享双选仅对一项，填空正确，网页与桌面同为 2/3（66.7%）。另测单节 MP3 的 HEAD、完整 GET、区间、后缀与越界读取，反复读取无写入，提交前无原文、解析或答案。
- 早期运行遇到隐窗锁占用和源文件在运行中变化，均未计入。待执行对话停用隐窗且源码稳定后，全部重新执行。

## 审阅与修正

1. 原播放器对缺少返回地址和重做按钮的处理会中断桌面初始化。已增加空值处理。断网时重复替换书签图标会请求静态文件，桌面改为复用原图标。
2. 共享多选最初直接读取桌面变量，2G 中两个旧网页用例报错。改由桌面调用者传入计数选项，原网页测试逐字节保留。题卡和学习桌均按题号计数，两份同节作业的答案和进度独立。
3. 本节依赖配图时暂不开放，其他节有图和本节仅存空地址占位符都不应误挡。移除临时音频曾让已完成任务返回 403。修正后仍有访问资格的本人可在有效期内看到原得分、回执号，不能取新版复盘和音频，未完成同节作业关闭入口。
4. 两科共用服务端任务、提交校验和回执，沿用原判分与轮次。普通阅读、听力模板和 `app.py` 与 D1.3 一致。桌面按唯一片段适配模板，源模板有变化时需重跑渲染与实机验收。未启用扫码。完全退出会清空未提交草稿。未进行可见窗口、Windows、iPad 或安装分发测试。

| 独立验证组 | 结果 |
| --- | --- |
| 后端、渠道 | 197 通过、5 项预留。模拟小程序 13×4×4 共 208 次通过。独立渠道组另有 40 通过、5 项预留 |
| Node | 网页 262/262，桌面策略 9/9 |
| 2G | Node 633/633，Python 470 通过、5 跳过，补充 22/22 |
| D0 | 63/63，`W6_D0_COMPAT_OK` 和 `W6_D0_ALL_PASS`，4 个反例识别成功 |
| 主审补充 | 听力和阅读各 2 项，4 项通过。离线重编译的 5 个文件与运行文件字节相同，核对锁文件中 154 个包。Ruff、Bash、JS 和 Git 差异检查通过 |

各组覆盖有重叠。仅本机可见。未提交、推送、合并、部署或发布，未接触生产，前后端线上服务、生产数据库、外部服务及小程序保持原状。无本阶段阻塞。下一候选为 D1.5 单词练习与错词复习，待用户单独启动。

## 复跑命令

从本树根目录用 Bash 执行，先按 [实施报告](README.md) 确认依赖已在本机。一次只运行一个隐窗验收。命令中的 `--online` 只表示交卷期间回环服务可用。

```bash
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-4
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/python" -IB "$T/manifest.py"
"$B/ruff" check --no-cache "$T" api/{practice_desktop,desktop_reading,desktop_listening,study_desk}.py services/{practice_feedback,practice_rounds,desktop_listening,desktop_listening_template,desktop_paper,desktop_reading_template}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app}.py
"$B/ruff" format --check --no-cache "$T" api/{desktop_reading,desktop_listening}.py services/{desktop_reading_template,desktop_listening,desktop_listening_template,desktop_paper}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app}.py
for f in "$T"/*.sh; do bash -n "$f"; done
for f in "$T"/*.cjs desktop/test/policy.test.cjs static/js/{desk,desk_v2,practice_account,practice_delivery,desktop_listening,listening_v2,paper,reading_v2,review_reading}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
git diff --check
bash "$T/backend.sh"
bash "$T/node.sh" 2>&1 | grep -E '^(ℹ (tests|pass|fail|skipped)|✖|Error:|.*[Ee]rror |v[0-9])'
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-4
bash "$D/run.sh" --online
bash "$D/run.sh"
bash "$D/run.sh" --online --reading
set -eu
bash "docs/reviews/student-practice-w6-20261218/d1-4/run.sh" --reading
```

<details>
<summary>离线核对锁文件及构建产物</summary>

两项独立执行。

```bash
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
(
set -eu
cd desktop
node --version
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import os, pathlib, tempfile, subprocess, filecmp
with tempfile.TemporaryDirectory(prefix='d14-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D14_MATCHED_JS',len(js))
PY
)
```

</details>

<details>
<summary>主审独立快照、D0、2G 和跨端计分复跑</summary>

每次在新 Bash 中从仓库根执行下列命令。首行分别设为 baseline、broad、reading、listening，覆盖四组。最后一组需要本机 ffmpeg 生成临时 MP3。

```bash
export REPLAY=baseline
cd /ORIGINAL_TREE/d1-4
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
mode=os.environ['REPLAY']
assert mode in ('baseline','broad','reading','listening')
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd14.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-4')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-4/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d14-listening-20261221'
    git('clone','--quiet','--shared','--single-branch','--no-tags','--branch','codex/sage-d14-listening-20261221',str(source),str(work))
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
    print('D14 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==117
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='0c2942a16c4168521a008166df1b4e17005811475d6fc540dd7523ea7fa664bb'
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
        probe=work/'tests/test_d14_main_listening.py'
        assert not probe.exists()
        import textwrap
        probe.write_text(textwrap.dedent(r'''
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
    ''' if mode=='listening' else r'''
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
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_d14_main_listening'],cwd=work,env=env,capture_output=True,text=True,timeout=90)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ','subprocess.CalledProcessError','FileNotFoundError','PermissionError','OSError', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        rc=result.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
```

</details>

<details>
<summary>三轮附加播放器验证</summary>

设置 MAIN_CASE 为 wav、mp3 或 filter，各运行一次。使用原运行器和临时驱动，不更改产品文件。默认不保留截图。主审留图时第二个参数使用独立的空临时目录，保留三张合成题画面。

```bash
export MAIN_CASE=wav
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-4/docs/reviews/student-practice-w6-20261218/d1-4
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd14.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i MAIN_CASE="$MAIN_CASE" PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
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
addon=m.LAB/'listening.cjs'
raw=(folder/'listening.cjs').read_text()
once("  await play(550);", """  const inspect=async name=>{
    await sleep(470);
    assert(!win.isVisible() && !win.isFocused());
    const geom=await run('({width:innerWidth,height:innerHeight,bodyWidth:document.documentElement.scrollWidth})');
    assert(geom.width<=1024 && geom.width>=980 && geom.bodyWidth<=geom.width+1);
    mark('main-'+name+'-'+geom.width+'x'+geom.height);
    if(OUT) {
      const shot=await wc.capturePage();
      assert(!shot.isEmpty());
      const imageFile=path.join(OUT,name+'.png');
      if (!fs.existsSync(imageFile)) fs.writeFileSync(imageFile,shot.toPNG(),{flag:'wx'});
    }
  };
  await click('#spMute');
  await run("(()=>{const el=document.querySelector('#spRate');el.value='1.25';el.dispatchEvent(new Event('change',{bubbles:true}));})()");
  const tuned="document.querySelector('audio').muted && document.querySelector('audio').playbackRate === 1.25 && document.querySelector('#spRate').value === '1.25'";
  assert(await run(tuned));
  await play(550);""".replace("OUT",json.dumps(sys.argv[2])))
once("  await play(restoredMs + 240);", """  assert(await run(tuned));
  mark('main-rate-mute-restored');
  await run("(()=>{const el=document.querySelector('#spSeek');el.value='10';el.dispatchEvent(new Event('input',{bubbles:true}));})()");
  await stable(10000);
  await click('#spRewind');
  await stable(5000);
  mark('main-seek-10-rewind-5');
  await click('#spMute');
  await play(5350);
  assert(await run("!document.querySelector('audio').muted"));
  await inspect('practice');""")
once("    await click('.sp-pairs-open');", "    await inspect('review');\n    await click('.sp-pairs-open');")
once("  await click('[data-pair=clear]');","  await inspect('pairs');\n  await click('[data-pair=clear]');")
import os
if os.environ.get("MAIN_CASE")=="filter":
    once("    await click('#spReview [data-mode=wrong]');","""    await click('#questionNav [data-id=q11]');
    await wait("document.querySelector('#spReview h2')?.textContent.includes('第 11 题')");
    await click('#spReview [data-mode=wrong]');""")
    once("    await inspect('review');","""    await sleep(850);
    assert(await run("!!document.querySelector('#spReview [data-mode=wrong].on') && document.querySelector('#spPosition').textContent.includes('错题 1 / 1') && document.querySelector('#nextQuestion').disabled"));
    mark('main-filter-from-11-stable');
    await wc.capturePage();
    await inspect('review');""")

if os.environ.get("MAIN_CASE")=="mp3":
    once("""  assert.equal(await run('document.querySelector("audio").duration'),18);""",
         """  assert(Math.abs(await run('document.querySelector("audio").duration')-18)<.2);
  mark('main-temporary-mp3');""")
    import runpy, subprocess
    original_fixture=runpy.run_path
    mp3=m.LAB/'d14_synthetic.mp3'
    subprocess.run(['/opt/homebrew/bin/ffmpeg','-loglevel','error','-nostdin','-f','lavfi','-i',
                    'sine=frequency=494:duration=18','-ar','24000','-ac','1','-c:a','libmp3lame','-b:a','48k',mp3],check=True)
    assert mp3.stat().st_size>80000
    seen=[]
    def mp3_fixture(filename,*a,**kw):
        obj=original_fixture(filename,*a,**kw)
        if Path(filename).resolve()==m.DESKTOP.parent/'tests/desktop_listening_fixture.py':
            seen.append(True)
            assert obj['AUDIO'].endswith('.wav')
            obj['paper'].__globals__['AUDIO']=mp3.name
            obj['AUDIO']=mp3.name
            obj['tone']=mp3.read_bytes
            assert obj['paper']()['sections'][1]['audio']==mp3.name
        return obj
    runpy.run_path=mp3_fixture
addon.write_text(raw)
sys.argv[1:]=['--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
if os.environ.get("MAIN_CASE")=="mp3":assert seen
PY
cleanup
trap - EXIT
echo D14_CLEAN_EXIT

ONLINE
```

</details>
