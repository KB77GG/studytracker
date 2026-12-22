> **D1.6 历史记录** · 对应交接提交 1ede912d4045。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.6 单词发音与听写主审

**2026-12-21，Mac 本机隔离验收通过。** 学生可在本人词汇作业、前置复习或学习桌的今日到期复习中播放和重听。听音选义、听音拼写与数字听写沿用网站判分和复习计划。听音题播放完成后开放提交，切换词条会停止上一段，缺音保留进度。

[单词发音](media/pronunciation.png) · [听音选义](media/choice.png) · [英文拼写](media/spelling.png) · [数字听写](media/numeric.png) · [成绩回执](media/result.png)

## 主审发现与复测

- **词库中途变更会导致听到的题目和判分依据不一致。** 独立合成数据中，同一词条已出题 `4.30`，改为 `£16.50` 并更换录音后，旧链接曾播放新录音但答 `4.3` 仍判对。修复后，播放与新作答会复核原题的词形或数字规则。复测旧题读音返回 404、提交返回 409，题目不变，恢复原词条后能继续。成功提交后即使音频已移除，重发同一尝试仍能核对原结果。
- **旧格式题型。** 播放、渲染与提交使用相同的题型识别函数。即使题型保留在旧字段或题目内部，也要听完才能提交。数字输入提示已改为“按提示输入答案”，保留单位及格式说明。
- **缺音恢复。** 听音题在页面层等待播放完成，服务器再次核验音源范围、可读性与题目匹配情况。播放失败时留在本题，可手动重试。文本练习不依赖可选音频。服务端没有记录或证明学生是否实际听见。
- **覆盖边界。** 仅使用允许目录中的绑定录音或已有语音缓存。没有发起在线合成或预热，没有新增通用朗读入口。无法判断词形不变但音频内容本身录错的情况。未验真实题库覆盖率、人的听感、可见窗口、Windows、iPad 或安装分发。完全退出清空临时客户端资料。
- **样例隔离。** 早期通用导出按 Git 清单带入了 `tts_samples/` 下 16 个仓库 MP3，未用作验收素材、播放或解析。临时副本已清理。最终复跑使用收窄的导出和临时稀疏检出，先排除音频再生成合成录音。Mac 隐窗自始只按源码清单取输入。

## 独立业务对照

每次测试单独生成账号、词书、题目和 SQLite 数据。用本机已安装的 Samantha 离线输出到临时文件，转换为无词形元数据的 MP3。以实际响应字节逐项比对整段、首部、分段与尾段，检查不缓存、无原文件名，媒体读取期间无业务写入。新数字题只使用当前口述规则对应的缓存。移除正确文件时，未回退到旧数字读法。美音和英音两个绑定字段均有覆盖，未验证口音差异。

| 同组题目分别走网页与桌面 | 等价输入 | 故意错误 | 错后再测 |
| --- | --- | --- | --- |
| 听力词汇 | 9/9 | 1/9 | 8 |
| 阅读词汇中的数字听写 | 8/8 | 1/8 | 7 |
| 写作词汇中的数字听写 | 8/8 | 1/8 | 7 |

对照包含编号、百分比、货币、歧义日期原文、明确日期、钟点、小数和普通英语单词。三组均保留首答与用时，首次结算 85 秒，重发 171 秒仍记 85 秒。独立错词复习与作业前置复习分别覆盖四道听音拼写和四道听音选义。每批首答 3/4、订正一次、只结算一次。缺音后原题恢复，切题、换账号、撤销资格或已结算时旧媒体链接失效。

## 兼容性与回归

- 后端专项 19/19。全组含专项，346 项中 341 通过，5 项渠道能力仍预留。Node 网页 393/393、桌面策略 11/11。独立离线编译 5 个 JS 文件逐字节匹配，核对锁文件 154 个包。桌面相关 Python、JS、Bash 及 Git 差异检查通过。`api/dictation.py` 的 Ruff 检查仍有 I001、B904、B007 三条既有提示，输出与 D1.5 一致。
- D0 63/63，四组有意制造的差异均被识别。2G Node 633/633、Python 470 通过及 5 预留、补充 22/22。2H 40 通过及 5 预留，13 种状态 × 4 种账号 × 4 次模拟小程序读取共 208 次通过。
- 原词汇回归 101 项和数字规则 43 项通过。单独跑了试卷、词汇、媒体共 14 项业务探针。覆盖原网页阅读和听力对照、词汇恢复、数字等价与拒绝、源文件匹配、换题失效、批次恢复和词条变更。测试组之间有重叠。
- 与 D1.5 逐字节对照了 `app.py`、配置、模型、数字规则、原判分和学习调度、试卷模板、原网页词汇与数字测试等。对旧听写蓝图的改动集中在提取共用读法和增加只读缓存查询参数，原路由保持原默认行为。

## Mac 隐窗操作与核库

Mac arm64、Electron 45.8.2，真实登录页和学习桌使用合成账号。只开 127.0.0.1 随机端口，隔离用户目录，隐藏、禁止激活和焦点、静音，未改系统音量。主审在实施对话释放隐窗后独立执行。参见[实施记录](README.md)与[匿名证据](evidence.json)。

| 路径 | 复跑结果 |
| --- | --- |
| 听力词汇作业，前置复习 | 到期词首答错，正确订正，复习 0/1。作业拼错一个词后直接再测，选义和金额正确，首答 2/3。 |
| 学习桌直达，缺音恢复 | 先移走到期录音，提交和“忘了”均不可用，输入后按 Enter 没有新增作答。恢复缓存后手动重试。作业选义错误，订正与再测成功，首答 2/3。 |
| 文字词汇原流程，两轮 | 复习 0/1，作业 1/2。覆盖前置复习和独立复习、断网重试、草稿与回执重开。 |
| 阅读和听力回归，各一轮 | 阅读 1/2，听力 3/4，断网恢复、精读、同义替换与重开通过。 |
| 最小窗口 | 外框 1024×700，内容区 1024×668。熟悉、拼写、数字和选义按钮底边在 532 至 567 像素之间。成绩页首次检查按钮底边为 676，超出首屏 8 像素。滚动后完整可见，返回、重开成功。上方截图均来自这一轮。 |
| 编号等价输入 | 用 `007` 替换合成金额，输入 `0 0 7`，刷新后保留草稿。未听完时按下并松开 Enter 没有提交，听完后同一答案判对。核对原始输入和首答分数。初次脚本只有按下没有松开，触发防连按，补全操作后复跑。 |
| 模拟丢失已写入的回执 | 在临时驱动中屏蔽文字作业和复习结算的首个成功响应与自动重试响应。作业刷新直接读回执，复习经确认后重试，每类只有一份结算。 |

两轮标准发音任务均实际播放到结束。合成到期词、作业词和金额时长分别为 1.385、1.594、3.213 秒，重播与刷新后仍对应原录音。切题立即停止上一段。每轮词汇均独立核对数据库，只有一份作业结算、一份复习结算。

主审共 9 轮取得 `D16_PASS` 和 `D16_CLEAN_EXIT`，47 份子进程报告齐全。6 轮标准流程除媒体耗时及分段请求次数等动态值外均与实施证据一致。另 3 轮覆盖最小窗口、回执丢失和前导零。临时目录已清理，端口已关闭，无进程残留、非回环请求、额外端口连接、微信调用、扫码记录或下载。

## 工作树与接续

- 实施树 `/ORIGINAL_TREE/d1-6`，`codex/sage-d16-pronunciation-20261221@a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。开工 39 M、90 ??，主审后 42 M、111 ??，暂存 0。[预置来源](inherited.json)、[全量 153 项](files.json)、[增量 36 项](delta.json)和[多树交接](../../../CODEX_HANDOFF.md)。
- 131 项源码、测试和渠道文件的汇总摘要为 `8d0300bab9bf5650353a1c482695843bd41f5b685bc2497cb3b29ea99eed37ac`。9 轮均用相同的 456 项服务文件，汇总摘要为 `b79eb47ada3bb885fdffc5097f70f9048134c7eed28631e8d9a3e1c44e7a34db`。正式组与补充组分别使用独立驱动。日用树只续写既有交接和工作日志，其他参考树未改动。
- 仅本机可见。未提交、推送、合并、打包、签名、部署或发布。线上前后端、数据库和外部服务无变更，小程序未上传、提审或发布，扫码仍关闭。无本阶段阻塞。接续时先按本机约定重新核对各树和 `manifest.py`。下一候选 D1.7 模考入口、服务端计时和断点续考，待用户启动。

## 复跑命令

从 D1.6 工作树根目录用 Bash 分段运行。使用本机已有依赖，语音用系统已有的 Samantha 和本地 ffmpeg 输出至临时文件。隐窗串行运行，勿启动业务入口或修改日用配置。

```bash
cd /ORIGINAL_TREE/d1-6
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-6
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/ruff" check --no-cache "$T" api/{practice_desktop,desktop_reading,desktop_listening,desktop_words,study_desk}.py services/{practice_feedback,practice_rounds,desktop_listening,desktop_listening_template,desktop_paper,desktop_reading_template,desktop_word_audio,desktop_word_media,desktop_words}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app,test_practice_desktop_words_app}.py
"$B/ruff" format --check --no-cache "$T" api/{desktop_reading,desktop_listening,desktop_words}.py services/{desktop_reading_template,desktop_listening,desktop_listening_template,desktop_paper,desktop_word_audio,desktop_word_media,desktop_words}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app,desktop_listening_fixture,test_practice_desktop_listening_app,test_practice_desktop_words_app}.py
"$B/python" -IB - <<'PY'
import subprocess, pathlib, ast
def lint(p):
    r=subprocess.run(['/ORIGINAL_TREE/daily/.venv/bin/ruff','check','--no-cache','--output-format','concise','api/dictation.py'],cwd=p,text=True,capture_output=True)
    return r.returncode,r.stdout
ast.parse(pathlib.Path('api/dictation.py').read_text())
old=lint('/ORIGINAL_TREE/d1-5')
assert lint('.')==old
print('DICTATION_LINT_MATCH_D15',old[1].splitlines()[-2])
PY
for f in "$T"/*.sh; do bash -n "$f"; done
for f in "$T"/*.cjs desktop/test/policy.test.cjs tests/test_practice_desktop_words.js static/js/desktop_words.js static/js/practice_vocabulary_*.js static/js/{desk,desk_v2,practice_account,practice_delivery,desktop_listening,listening_v2,paper,reading_v2,review_reading}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
git diff --check
bash "$T/backend.sh" --words
bash "$T/backend.sh"
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-6
bash "$T/node.sh" 2>&1 | grep -E '^(ℹ (tests|pass|fail|skipped)|✖|Error:|.*[Ee]rror |v[0-9])'
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-6
bash "$D/run.sh" --sound --online
bash "$D/run.sh" --sound
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-6
bash "$D/run.sh" --online
bash "$D/run.sh"
bash "$D/run.sh" --reading
bash "$D/run.sh" --listening
/ORIGINAL_TREE/daily/.venv/bin/python -IB "$D/manifest.py"
```

<details><summary>独立编译与锁文件检查</summary>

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
with tempfile.TemporaryDirectory(prefix='d16-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D16_MATCHED_JS',len(js))
PY
```

</details>

下段每次只跑一组，依次将 `REPLAY` 设为 `baseline`、`broad`、`word_tests`、`numeric_tests`、`listening`、`reading`、`word_reading`、`word_writing`、`resume`、`media_source`、`media_numbers`、`media_reading`、`media_writing`、`media_daily`、`media_changed`、`media_choice`。每次均核对工作树摘要和临时数据目录。

<details><summary>渠道、词汇、试卷与音频探针</summary>

```bash
export REPLAY=media_numbers
cd /ORIGINAL_TREE/d1-6
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
import textwrap
mode=os.environ['REPLAY']
assert mode in ["baseline","broad","word_tests","numeric_tests","listening","reading","word_reading","word_writing","resume","media_source","media_numbers","media_reading","media_writing","media_daily","media_changed","media_choice"]
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd16.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-6')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-6/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d16-pronunciation-20261221'
    git('clone','--quiet','--shared','--no-checkout','--single-branch','--no-tags','--branch','codex/sage-d16-pronunciation-20261221',str(source),str(work))
    # Exclude repository speech examples from both worktree and reference exports.
    info=work/'.git/info'
    info.mkdir(exist_ok=True)
    extensions=('mp3','wav','aac','flac','m4a','ogg','aiff','opus')
    tracked=git('ls-tree','-r','--name-only','-z','HEAD',root=work).split('\0')
    excluded=[n for n in tracked if n and (n.startswith(('tts_samples/','uploads/')) or n.lower().endswith(tuple('.'+e for e in extensions)))]
    assert sum(n.endswith('.mp3') for n in excluded)==16
    git('config','--local','core.sparseCheckout','true',root=work)
    git('config','--local','core.sparseCheckoutCone','false',root=work)
    (info/'sparse-checkout').write_text('/*\n!/tts_samples/\n!/uploads/\n'+''.join('!**/*.'+e+'\n' for e in extensions))
    (info/'attributes').write_text('tts_samples export-ignore\nuploads export-ignore\n'+''.join('*.'+e+' export-ignore\n' for e in extensions))
    git('read-tree','-m','-u','HEAD',root=work)
    assert all(not (work/n).exists() for n in excluded)
    assert not git('status','--porcelain',root=work)
    print('AUDIO_SAMPLES_EXCLUDED',len(excluded),flush=True)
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
    print('D16 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==131
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='8d0300bab9bf5650353a1c482695843bd41f5b685bc2497cb3b29ea99eed37ac'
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
        assert "Ran 0 tests" not in (result.stdout+result.stderr)
        rc=result.returncode
    elif mode=='numeric_tests':
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_dictation_numeric','tests.test_dictation_numeric_audio','tests.test_vocabulary_numeric_learning','tests.test_vocabulary_numeric_review'],cwd=work,env=env,capture_output=True,text=True,timeout=180)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        assert "Ran 0 tests" not in (result.stdout+result.stderr)
        rc=result.returncode
    else:
        match mode:
            case 'media_choice' | 'media_source' | 'media_changed' | 'media_daily' | 'media_numbers' | 'media_reading' | 'media_writing':
                body=r'''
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

# Seven numeric policies and one ordinary word from a completely synthetic book.
CASES = [
    ('007', 'digit_sequence', '0 0 7', '7'),
    ('40%', 'percentage', '40 percent', '40'),
    ('£16.50', 'currency', 'GBP 16.50', '$16.50'),
    ('03/04', 'literal', '03/04', '04/03'),
    ('27 June 2026', 'date', '2026-06-27', '27 June'),
    ('7:45pm', 'time', '19:45', '7:45'),
    ('4.30', 'number', '4.3', '4:30'),
    ('orbit', None, 'orbit', 'ordinary'),
]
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
            book=DictationBook(title='D16 Synthetic',word_count=len(CASES),created_by=self.ids['teacher'],is_active=True)
            db.session.add(book)
            db.session.flush()
            words=[]
            for i,(en,kind,_,_) in enumerate(CASES,1):
                cn='轨道' if not kind else None
                word=DictationWord(book_id=book.id,sequence=i,word=en,translation=cn,core_meaning_zh=cn)
                db.session.add(word)
                words.append(word)
            db.session.flush()
            self.wids=[w.id for w in words]
            for key in ['plain','w5','desktop','both']:
                task=db.session.get(Task,self.tasks[key])
                task.dictation_book_id=book.id
                task.dictation_word_start=1
                task.dictation_word_end=len(CASES)
                task.category='词汇'
                task.detail='独立合成练习'
                task.vocabulary_goal='listening'
                task.dictation_mode='audio_to_en'
                user=db.session.get(User,self.ids[key])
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

    def synth(self,root,idx,speech):
        import os,subprocess
        aiff=root/f"lab-{idx}.aiff"
        mp3=root/f"lab-{idx}.mp3"
        env=dict(HOME=os.environ['HOME'],TMPDIR=str(root),PATH='/opt/homebrew/bin:/usr/bin:/bin',LANG='en_US.UTF-8')
        subprocess.run(['/usr/bin/say','-v','Samantha','-o',str(aiff),speech],env=env,check=True,timeout=15)
        subprocess.run(['/opt/homebrew/bin/ffmpeg','-nostdin','-v','error','-i',str(aiff),
                        '-map_metadata','-1','-id3v2_version','0','-c:a','libmp3lame',str(mp3)],
                        env=env,check=True,timeout=12)
        data=mp3.read_bytes()
        self.assertGreater(len(data),1000)
        return data

    def seed_speech(self):
        from api import dictation
        from pathlib import Path
        from dictation_numeric import classify_numeric_dictation
        self.media={}
        self.bound=[]
        with self.app.app_context():
            root=Path(self.app.config['UPLOAD_FOLDER'])
            self.assertIn('practice-batch1-tests-',str(root))
            folder=root/'dictation'
            folder.mkdir(exist_ok=True)
            self.root=root
            for i,(raw,kind,_,_) in enumerate(CASES):
                word=db.session.get(DictationWord,self.wids[i])
                rule=classify_numeric_dictation(raw)
                if kind:self.assertEqual(rule['kind'],kind)
                spoken=rule['tts_text'] if kind else raw
                self.media[i]=self.synth(root,i,spoken)
                if kind:
                    key=dictation._dictation_tts_text(spoken)
                    path=dictation._dictation_tts_cache_path("dashscope",raw,key)
                    legacy=dictation._dictation_tts_cache_path("dashscope",raw)
                    self.assertNotEqual(path,legacy)
                    legacy.write_bytes(b'ID3'+b'x'*1999)
                    path.write_bytes(self.media[i])
                    self.bound.append(path)
                else:
                    path=folder/'orbit-uk.mp3'
                    path.write_bytes(self.media[i])
                    word.audio_uk=str(path)
                    self.bound.append(path)
            self.assertEqual(len(set(self.media.values())),len(CASES))
            db.session.commit()

    def play(self,url,idx,base=None):
        base=base or self.page
        self.assertRegex(url, '^'+re.escape(base)+r'/audio/[a-f0-9]{64}$')
        def clip():
            content=self.media[idx]
            for method,byte_spec,code,expected in [('HEAD',None,200,b''),('GET',None,200,content),
                ('GET','bytes=1-17',206,content[1:18]), ('GET','bytes=-11',206,content[-11:])]:
                headers=dict(self.markers)
                if byte_spec:headers.update(Range=byte_spec)
                resp=self.d.open(url,method=method,base_url=self.origin,headers=headers)
                self.assertEqual(resp.status_code,code,(idx,method,resp.status_code))
                self.assertTrue(resp.get_data()==expected)
                self.assertEqual(resp.mimetype,'audio/mpeg')
                self.assertIn("no-store",resp.headers.get("Cache-Control",""))
                self.assertNotIn('ETag',resp.headers)
                self.assertNotIn('filename',resp.headers.get("Content-Disposition",""))
                if code==206:self.assertIn('/'+str(len(content)),resp.headers['Content-Range'])
                resp.close()
        self.reads(clip)
    def lost(self,url,client=None):
        def denied():
            r=(client or self.d).get(url,base_url=self.origin,headers=self.markers)
            self.assertIn(r.status_code,[401,403,404,409])
            self.assertFalse(r.mimetype.startswith('audio/'))
            r.close()
        self.reads(denied)
    def listen(self,flow,idx):
        item=flow['current_question']
        url=item['question']['prompt']['audio_tts_url']
        self.play(url,idx)
        if not flow.get('retry'):
            data=self.bound[idx].read_bytes()
            self.bound[idx].unlink()
            self.lost(url)
            self.bound[idx].write_bytes(data)
            self.play(url,idx)
        return url
'''
                if mode=='media_source':
                    body+=r'''

    def test_source(self):
        from services import desktop_word_media as service
        from models import DictationWord
        self.seed_speech()
        with self.app.app_context():
            for i,(raw,kind,_,_) in enumerate(CASES):
                word=db.session.get(DictationWord,self.wids[i])
                before=service.recording(word,bool(kind))
                self.assertIsNotNone(before,kind)
                self.assertEqual(before[1],'audio/mpeg')
                self.assertTrue(before[0]==self.media[i])
                path=self.bound[i]
                path.unlink()
                self.assertIsNone(service.recording(word,bool(kind)))
                path.write_bytes(self.media[i])
            first=db.session.get(DictationWord,self.wids[0])
            folder=self.root/'dictation'
            us=folder/'lab.mp3'
            us.write_bytes(self.media[3])
            first.audio_us=str(us)
            self.assertTrue(service.recording(first,True)[0]==self.media[3])
        print("REVIEW_SOURCE seven numeric speech files, no fallback to mismatched reads, British and US binding, eight distinct MP3s")
'''
                elif mode=='media_changed':
                    body+=r'''

    def test_changed_material(self):
        self.seed_speech()
        self.choose('desktop')
        self.open_page()
        flow=self._view()
        for _ in range(15):
            item=flow["current_question"]
            if item['question']['mode']=='audio_to_en':break
            self._post('answers',self._question_payload(flow))
            flow=self._post('sync')['flow']
        url=item["question"]["prompt"]["audio_tts_url"]
        idx=self.wids.index(item["word_id"])
        self.play(url,idx)
        payload=self._question_payload(flow)
        other=2 if idx!=2 else 1
        with self.app.app_context():
            changed=db.session.get(DictationWord,item['word_id'])
            changed.word=CASES[other][0]
            changed.audio_us=str(self.bound[other])
            db.session.commit()
        r=self.d.get(url,headers=self.markers,base_url=self.origin)
        data=r.get_data()
        print("REVIEW_CHANGED",idx,r.status_code, "new_audio_for_old_question", data==self.media[other])
        result=self.d.post(self.page+'/answers',json=payload,base_url=self.origin,headers=self.url[False][1])
        print("REVIEW_CHANGED grade",result.status_code,(result.get_json(silent=True) or {}).get("feedback",{}).get("is_correct"))
        self.assertFalse(data==self.media[other])
        self.assertIn(r.status_code,(403,404,409))
        self.assertEqual(result.status_code,409)
        self.assertEqual(self.request('state')['flow']['current_question']['learning_question_id'],item['learning_question_id'])
        with self.app.app_context():
            changed=db.session.get(DictationWord,item['word_id'])
            changed.word=CASES[idx][0]
            changed.audio_us=None
            db.session.commit()
        self.play(url,idx)
        self.assertTrue(self._post('answers',payload)['feedback']['is_correct'])
        self.bound[idx].unlink()
        self.assertTrue(self._post('answers',payload)['feedback']['idempotent'])
        print("REVIEW_CHANGED restored, correct, repeat after clip loss idempotent")
'''
                elif mode in ('media_choice','media_daily'):
                    body+=r'''

    def cycle(self,key,daily):
        self.choose(key)
        self.open_page()
        self.open_page(True)
        where=self.review if daily else self.page
        with self.app.app_context():
            user=db.session.get(User,self.student_id)
            for idx in (0,1,6,7):
                word=db.session.get(DictationWord,self.wids[idx])
                rec=ensure_mastery(user,word,ensure_word_sense(word))
                rec.audio_form_recall_stage=0
                rec.audio_form_recall_last_answered_at=datetime.utcnow()-timedelta(days=3)
                rec.audio_form_recall_next_due_at=datetime.utcnow()-timedelta(days=1)
            db.session.commit()
        self.assertEqual(self.request('state')['stage'],'review_gate')
        self.assertEqual(self.request('state',review=True)['summary']['review_due_count'],4)
        def submit(op,body=None,code=200):
            return self.request(op,body,daily,'POST',code)
        active=submit('review/claim')['review']
        seen=[]
        for turn in range(4):
            session=self.request('state',review=daily)['review']
            self.assertEqual(active['session_id'],session['session_id'])
            self.assertEqual(len(session['items']),turn+1)
            current=session['items'][-1]
            idx=self.wids.index(current['word_id'])
            self.assertNotIn(idx,seen)
            seen.append(idx)
            self.assertEqual(current['mode'],'audio_to_en')
            url=current['question']['prompt']['audio_tts_url']
            self.play(url,idx,where)
            self.lost(url,self.signed_in('both' if daily else 'desktop',base=self.origin))
            with patch.dict(self.app.config,PRACTICE_DESKTOP_USER_IDS=''):
                self.lost(url)
            subset=dict(session,items=[current])
            answer=self._answer(subset,attempt='listen-'+str(turn))
            if turn==0:
                self.bound[idx].unlink()
                self.lost(url)
                self.assertEqual(submit('review/answers',answer,409)['error'],'audio_unavailable')
                self.assertEqual(self.request('state',review=daily)['review']['items'][-1]['answered'],False)
                self.bound[idx].write_bytes(self.media[idx])
                self.play(url,idx,where)
            wrong=idx==0
            answer['answer']=CASES[idx][3 if wrong else 2]
            result=submit('review/answers',answer)['feedback']
            self.assertEqual(result['is_correct'],not wrong)
            self.lost(url)
            self.play(result['answer_feedback']['audio_tts_url'],idx,where)
            if wrong:
                q=self.request('state',review=daily)['review']['items'][-1]
                self.assertTrue(q['correction_required'])
                self.play(q['question']['prompt']['audio_tts_url'],idx,where)
                fix=dict(answer,answer=CASES[idx][2],attempt_id='correct-synthetic')
                self.assertTrue(submit('review/corrections',fix)['feedback']['correction_is_correct'])
        self.assertEqual(sorted(seen),[0,1,6,7])
        body=review.VocabularyIndependentWebTest.settlement_payload(active)
        for _ in range(2):
            score=submit('review/settle',body)['settlement']
            self.assertEqual([score['correct_count'],score['total_count']],[3,4])
        self.lost(result['answer_feedback']['audio_tts_url'])
        with self.app.app_context():
            self.assertEqual(VocabularyReviewSettlement.query.filter_by(session_id=active['session_id']).count(),1)
            self.assertEqual(VocabularyReviewAttempt.query.filter_by(session_id=active['session_id']).count(),5)
        self.assertEqual(self.request('state')['stage'],'not_started')
        print("REVIEW_DAILY",daily,"audio spelling x4, clear and retry missing file, one correction, 3/4, no duplicate")
    def test_due(self):
        self.seed_speech()
        self.cycle('desktop',True)
        self.cycle('both',False)
'''
                else:
                    body+=r'''

    def cycle(self,key,bad):
        self.choose(key)
        self.open_page()
        self.reads(lambda:self.desk_status('before'))
        flow=self._view()
        self.reads(lambda:self.desk_status('partway'))
        seen=[]
        for turn in range(44):
            if flow['completed']:break
            if flow['phase']=='familiarity':
                flow=self._view()
                continue
            q=flow['current_question']
            idx=self.wids.index(q['word_id'])
            target,kind,valid,invalid=CASES[idx]
            mode=q['question']['mode']
            if q.get('correction_required'):
                self._post('corrections',{'queue_token':flow['queue_token'],'learning_question_id':q['learning_question_id'],'attempt_id':'review-correct-'+str(turn),'answer':q['revealed_answer']})
                flow=self._post("sync")["flow"]
                continue
            if mode=='audio_to_en':
                self.assertEqual(q['question'].get('numeric_kind'),kind)
                if kind:
                    self.assertTrue(q['question']['prompt']['input_hint'])
                    self.assertIsNone(q['question']['prompt'].get('phonetic'))
                self.assertNotIn('revealed_answer',q)
                self.assertNotIn('answer',q['question'])
                self.assertNotIn('canonical',q['question'])
                self.assertNotIn('tts_text',q['question'])
                if not flow.get('retry'):
                    self.assertNotIn(idx,seen)
                    seen.append(idx)
            else:
                self.assertEqual(mode,'audio_to_zh')
            payload=self._question_payload(flow)
            wrong=bad and mode=='audio_to_en' and not flow.get('retry')
            if mode=='audio_to_en':payload['answer']=invalid if wrong else valid
            def same_question():
                state=self.request('state')
                if not self.desktop:
                    self.assertEqual(state['stage'],'in_progress')
                    return
                s=state['flow']['current_question']
                self.assertEqual(s['learning_question_id'],q['learning_question_id'])
            self.reads(same_question)
            url=self.listen(flow,idx) if self.desktop and mode.startswith("audio") else None
            result=self._post('answers',payload)['feedback']
            if url:
                self.lost(url)
                link=result["answer_feedback"]["audio_tts_url"]
                self.play(link,idx)
            self.assertEqual(bool(result['is_correct']),not wrong,(mode,kind,bad))
            self.assertTrue(self._post('answers',payload)['feedback']['idempotent'])
            flow=self._post('sync')['flow']
        self.assertTrue(flow['completed'])
        self.assertEqual(sorted(seen),list(range(len(CASES))))
        sent={'queue_token':flow['queue_token'],'duration_seconds':85}
        score=self._post('settle',sent)['settlement']
        self.assertEqual(score['correct_count'],score['total_count']-(len(CASES) if bad else 0))
        self.assertEqual(self._post('settle',dict(sent,duration_seconds=171))['settlement']['accuracy'],score['accuracy'])
        self.reads(lambda:self.desk_status('finished'))
        with self.app.app_context():
            self.assertEqual(db.session.get(Task,self.task_id).actual_seconds,85)
            self.assertEqual(VocabularyTaskSettlement.query.filter_by(task_id=self.task_id).count(),1)
        report=tuple(score[k] for k in ('total_count','correct_count','accuracy','retry_count'))
        print('REVIEW_NUMBERS',key,'different' if bad else 'equivalent',report)
        return report

    def test_compare(self):
        self.seed_speech()
        equivalent=self.cycle('plain',False)
        different=self.cycle('w5',True)
        self.assertEqual(self.cycle('desktop',False),equivalent)
        self.assertEqual(self.cycle('both',True),different)
'''
                if mode=='media_reading':
                    body=body.replace("                task.vocabulary_goal='listening'","                task.vocabulary_goal='reading'")
                    body=body.replace("                task.dictation_mode='audio_to_en'","                task.dictation_mode='en_to_zh'")
                    body=body.replace("                self.assertEqual(mode,'audio_to_zh')","                self.assertEqual(mode,'en_to_zh')")
                    body=body.replace("        self.assertEqual(sorted(seen),list(range(len(CASES))))","        self.assertEqual(sorted(seen),list(range(len(CASES)-1)))")
                    body=body.replace("        self.assertEqual(score['correct_count'],score['total_count']-(len(CASES) if bad else 0))","        self.assertEqual(score['correct_count'],score['total_count']-(len(CASES)-1 if bad else 0))")
                if mode=='media_writing':
                    body=body.replace("                task.vocabulary_goal='listening'","                task.vocabulary_goal='writing'")
                    body=body.replace("                task.dictation_mode='audio_to_en'","                task.dictation_mode='zh_to_en'")
                    body=body.replace("                self.assertEqual(mode,'audio_to_zh')","                self.assertEqual(mode,'zh_to_en')")
                    body=body.replace("        self.assertEqual(sorted(seen),list(range(len(CASES))))","        self.assertEqual(sorted(seen),list(range(len(CASES)-1)))")
                    body=body.replace("        self.assertEqual(score['correct_count'],score['total_count']-(len(CASES) if bad else 0))","        self.assertEqual(score['correct_count'],score['total_count']-(len(CASES)-1 if bad else 0))")
                if mode=='media_choice':
                    body=body.replace("CASES = [\n    ('007', 'digit_sequence', '0 0 7', '7'),\n    ('40%', 'percentage', '40 percent', '40'),\n    ('£16.50', 'currency', 'GBP 16.50', '$16.50'),\n    ('03/04', 'literal', '03/04', '04/03'),\n    ('27 June 2026', 'date', '2026-06-27', '27 June'),\n    ('7:45pm', 'time', '19:45', '7:45'),\n    ('4.30', 'number', '4.3', '4:30'),\n    ('orbit', None, 'orbit', 'ordinary'),\n]\n","CASES = [(e,None,e,'wrong') for e in ['forest','vivid','tiger','orbit']]\n")
                    body=body.replace("            book=DictationBook(title='D16 Synthetic',word_count=len(CASES),created_by=self.ids['teacher'],is_active=True)","            book=DictationBook(title='D16 Synthetic',word_count=len(CASES),default_vocabulary_goal='listening',created_by=self.ids['teacher'],is_active=True)")
                    body=body.replace("                cn='轨道' if not kind else None","                cn=['森林','生动的','老虎','轨道'][i-1]")
                    body=body.replace("                    path=folder/'orbit-uk.mp3'","                    path=folder/f'clip-{i}.mp3'")
                    body=body.replace("            for idx in (0,1,6,7):","            for idx in (0,1,2,3):")
                    body=body.replace("                rec.audio_form_recall_stage=0","                rec.meaning_recall_stage=0")
                    body=body.replace("                rec.audio_form_recall_last_answered_at=datetime.utcnow()-timedelta(days=3)","                rec.meaning_recall_last_answered_at=datetime.utcnow()-timedelta(days=3)")
                    body=body.replace("                rec.audio_form_recall_next_due_at=datetime.utcnow()-timedelta(days=1)","                rec.meaning_recall_next_due_at=datetime.utcnow()-timedelta(days=1)")
                    body=body.replace("            self.assertEqual(current['mode'],'audio_to_en')","            self.assertEqual(current['mode'],'audio_to_zh')")
                    body=body.replace("            answer['answer']=CASES[idx][3 if wrong else 2]","            if wrong:answer['answer']='错误选项'")
                    body=body.replace("                fix=dict(answer,answer=CASES[idx][2],attempt_id='correct-synthetic')","                fix=self._answer(subset,attempt='correct-synthetic')")
                    body=body.replace("        self.assertEqual(sorted(seen),[0,1,6,7])","        self.assertEqual(sorted(seen),[0,1,2,3])")
                    body=body.replace("        print(\"REVIEW_DAILY\",daily,\"audio spelling x4, clear and retry missing file, one correction, 3/4, no duplicate\")","        print(\"REVIEW_DAILY\",daily,\"meaning selection x4, clear and retry missing file, one correction, 3/4, no duplicate\")")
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
                book=DictationBook(title='D16 Independent',word_count=4,created_by=self.ids['teacher'],is_active=True)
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
                book=DictationBook(title='D16 Independent',word_count=4,created_by=self.ids['teacher'],is_active=True)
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
        probe=work/'tests/test_d16_main_qa.py'
        assert not probe.exists()
        probe.write_text(body)
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_d16_main_qa'],cwd=work,env=env,capture_output=True,text=True,timeout=90)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_','  File ','subprocess.CalledProcessError','FileNotFoundError','PermissionError','OSError', 'ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        assert "Ran 0 tests" not in (result.stdout+result.stderr)
        rc=result.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
```

</details>

<details><summary>最小窗口五个界面检查，复跑默认不保存截图</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-6/docs/reviews/student-practice-w6-20261218/d1-6
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd16.XXXXXXXX)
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
addon=m.LAB/'sound.cjs'
raw=(folder/'sound.cjs').read_text()
anchor="  const primary ="
once(anchor,("""  const fs=require('node:fs'), path=require('node:path');
  const win=require('electron').BrowserWindow.fromWebContents(wc);
  win.setSize(1024,700);
  const pause=ms=>new Promise(ok=>setTimeout(ok,ms));
  await pause(160);
  const inspect=async name=>{
    await pause(465);
    assert(!win.isVisible() && !win.isFocused());
    const y=await run('document.querySelector("#pv-bar button:last-of-type")?.getBoundingClientRect().bottom||0');
    mark('last-control-'+name+'-'+Math.ceil(y));
    if (name==='result' && y>await run('innerHeight')){
      await run('document.querySelector("#pv-bar button:last-of-type").scrollIntoView({block:"nearest",behavior:"instant"})');
      await pause(200);
    }
    const geom=await run('({width:innerWidth,height:innerHeight,bodyWidth:document.documentElement.scrollWidth,action:document.querySelector("#pv-bar button:last-of-type")?.getBoundingClientRect().bottom || 0})');
    assert(geom.width===1024 && geom.height>=600 && geom.height<=700 && geom.bodyWidth<=geom.width+1 && geom.action<=geom.height+1);
    mark('main-'+name+'-'+geom.width+'x'+geom.height);
    if(OUT) {
      const shot=await wc.capturePage();
      assert(!shot.isEmpty());
      fs.writeFileSync(path.join(OUT,name+'.png'),shot.toPNG(),{flag:'wx'});
    }
  };
""").replace("OUT",json.dumps(sys.argv[2]))+anchor)
once("  const word = await hear('bound');","  const word = await hear('bound');\n  await inspect('pronunciation');")
once("    if (choice) {\n      const idx = await choose(input.online);","""    await inspect(numeric?'numeric':choice?'choice':'spelling');
    if (choice) {\n      const idx = await choose(input.online);""")
once("  await refresh('result');","  await refresh('result');\n  await inspect('result');")
addon.write_text(raw)
sys.argv[1:]=['--sound','--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D16_CLEAN_EXIT

ONLINE
```

</details>

<details><summary>前导零和等价输入，用合成编号替换金额</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-6/docs/reviews/student-practice-w6-20261218/d1-6
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd16.XXXXXXXX)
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
addon=m.LAB/'sound.cjs'
raw=(folder/'sound.cjs').read_text()
import candidate, audit
from types import ModuleType
assert candidate.HERE==folder
# Temporary copy of the test fixture only. Keep the original product and database checks.
seed=(folder/"sound.py").read_text()
assert seed.count("£12.50")==1
(m.LAB/"sound.py").write_text(seed.replace("£12.50","007"))
(m.LAB/'inherited.json').write_bytes((folder/'inherited.json').read_bytes())
candidate.HERE=m.LAB
assert raw.count("£12.50")==3
raw=raw.replace("£12.50","007").replace("currency","identifier")
once("numeric?'007'", "numeric?'0 0 7'")
anchor="    await hear('after-refresh');"
once(anchor,"""    if (numeric) {
      const n=writes.length;
      await run("document.querySelector('#pv-answer').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))");
      await run("document.querySelector('#pv-answer').dispatchEvent(new KeyboardEvent('keyup',{key:'Enter',bubbles:true}))");
      await settled();
      assert.equal(writes.length,n);
      assert(await run(locked));
      mark('leading-zero-before-sound-locked');
    }
"""+anchor)
code=(folder/'audit.py').read_text()
assert code.count('£12.50')==2
code=code.replace('£12.50','007').replace('("007",', '("0 0 7",').replace('correct currency','accepted equivalent leading-zero spelling')
assert code.count("0 0 7")==1
modified=ModuleType("identifier_audit")
exec(compile(code,"temporary-identifier-audit.py","exec"),modified.__dict__)
audit.audit=modified.audit
addon.write_text(raw)
sys.argv[1:]=['--sound','--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D16_CLEAN_EXIT

ONLINE
```

</details>

<details><summary>复习和文字作业结算成功后丢失回执</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-6/docs/reviews/student-practice-w6-20261218/d1-6
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd16.XXXXXXXX)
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
echo D16_CLEAN_EXIT

ONLINE
```

</details>
