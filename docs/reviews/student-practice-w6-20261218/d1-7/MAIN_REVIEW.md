> **D1.7 历史记录** · 对应交接提交 5242fab679f5。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.7 雅思听读模考主审

2026-12-21，学生端 Mac Electron 本机隔离验收。结论适用于本文记录的候选文件与合成场次。执行对话交付了[实现与操作说明](README.md)、[匿名验收记录](evidence.json)和[改动清单](delta.json)。

## 学生看到的规则

- 入口是学习桌中本人已绑定的雅思听读场次。听力先试听、确认承诺、登记设备并校验材料，再由服务端开始计时。阅读在听力交卷后单独开始计时。写作和其他考试类型不在这次开放范围。
- 桌面端要求该场已经开启强制监考。关闭、仅记录或状态不可核实时不开放新的桌面考试，不修改后台配置。保留原有授权解锁、换机与本场豁免，未授予学生这些权限。没有检查或改变任何线上场次的设置。
- 记录考试窗口切出、隐藏、返回、心跳与拦截的操作类型，题面有本场水印。未豁免的学生禁止在考试窗口中复制、剪切、粘贴、拖放及跳往非考试功能。测试检查了记录中没有复制文本。不会查看其他应用、采集屏幕或读取剪贴板内容。报告所附截图由本机测试驱动在合成考试中单独生成。
- 同次切出产生的多个窗口信号合并。同一页面离开不足 2 秒不计次数。按原规则跨科累计，听力只警告，阅读在有效离开达到本场次数或总时长时锁定。原默认值是 3 次或 60 秒。隐窗合成场将次数设为 1 以便复现，主审另测了默认值。原规则解锁后再离开 1 次或新增累计 30 秒可再次锁定。记录用于核查，不能据此直接认定作弊。
- 以服务器时间和最后一次成功保存的答案为准。失焦、离线、锁定和重开不会增加剩余时间。离线时页面提示尚未保存或交卷待确认，重新连接后才能确认结算。到时由在线请求或后续重连触发收卷，没有新增离线后台计时任务。

## 主审发现和复测

| 场景 | 问题与复测结果 |
| --- | --- |
| 听力提前交科 | 初版在播放时轴结束前可提交。现由服务端核对分段时长与当前进度，页面同步隐藏交卷按钮。开考首秒提交被拒，旧草稿未改。第 3 段可分段读取，不能重放第 1 段。音频时段结束后允许交卷，检查时间不因刷新或完成请求延长。 |
| 成功交卷但客户端没收到回执 | 初版旧科的心跳和重新核验均返回 `wrong_section`。现在返回当前阶段，旧科不会再次判分。独立核对听力回到阅读、阅读回到成绩，以及重复提交只产生一份复盘。 |
| 刷新与离开 | 隐窗联调发现刷新时旧页的隐藏事件晚到，一度导致无法保存。已区分页内重载和离开。重开保留原时钟与服务器已存答案，锁定没有被刷新清除。 |
| 最小窗口 | 主审截图发现听力已答题数与选择题重叠。已收紧题区高度，改为题区内滚动。 |

## 主审独立核库

在隔离副本中创建自编试题、模拟账号、四段本机生成的测试音和独立 SQLite。题量为听力 4×10、阅读 13+13+14。听力 4×450 秒加 120 秒检查，阅读 3600 秒。测试移动临时库中的开始和截止时间来覆盖边界，未等待整场 92 分钟。

| 核查点 | 实测结果 |
| --- | --- |
| 正常交卷、超时收卷 | 两种流程均为听力 30/40、7.0，阅读 35/40、8.0，听读综合 7.5。超时请求附带的后来答案未计入。并发三次交卷只有一份复盘。 |
| 锁定与豁免 | 阅读三次有效离开或两次累计 61 秒可锁定。锁定期间保存和提交均被拒，原草稿不变。管理员解锁后可恢复，下一次离开会重锁，到时按 35/40 收卷。另验本场豁免。 |
| 计次与恢复 | 心跳和约 1 秒的短暂离开均未触发有效计次。重复送达同一次返回只记 1 次，离开 11 秒后新页面接续单计 1 次。另一设备被拒，获得授权并重新登记后恢复原有时间和草稿。 |
| 材料一致性 | 考中数据未见合成标准答案、解析、听力原文或设备摘要。临时更改试卷后旧卷拒绝继续保存或交卷，恢复原卷后仍可交卷。此项核对试卷数据版本，未验证同路径音频内容被替换。 |

## Mac 桌面验收

- Mac arm64，Electron 45.8.2。主审复跑执行对话的 8 轮，另有 2 轮故障模拟。每种流程只计最后一次复验，合计 10 轮，58 份独立隔离进程检查，均正常清理。每轮回环服务、临时资料、进程和端口均按驱动断言检查，未报告外连、跨端口串用、下载、扫码或源码改动。10 轮的产品摘要均为 `acf65cd5faaaa64af0131fc1f68180d582a3a279545e525dc4419d1cde87beaa`。执行对话另有 8 轮共 45 份检查，见 [evidence.json](evidence.json)，两者分别计数。
- 四轮桌面考试均为缩短音轨和少量自编试题。每轮只有一个模考会话，听力 3/7，阅读 1/6，不换算整卷分数。短暂失焦未计为有效离开，失焦、隐藏与最小化叠加只记一次。每轮拦截复制和剪切共 2 次，粘贴和拖入共 2 次，禁止考中跳到学习桌和打开新窗口。手动交卷两轮各有 2 次有效离开、1 次锁定和 1 次解锁。到时收卷两轮各有 3 次离开、2 次锁定和 1 次解锁。
- 专项一在同一场中分别丢弃听力和阅读的成功响应，观察自动进入阅读准备页及最终回执，无须补点第二次交卷。最初探针等候短暂提示，未稳定捕获，改用测试页独有的两个标记确认丢弃成功，再检查最终页面和数据库。没有为通过复查修改生产逻辑。
- 专项二在断网未保存时离开 2.55 秒并返回，重启临时服务，监考队列先恢复并再次锁定。未保存输入没有覆盖原草稿。对照轮另验证了重开客户端与到期恢复。
- 旧功能六轮包含两轮发音与听写、两轮文字词汇、一次阅读和一次听力。词汇初答分别为 2/3 和 1/2，复习均为 0/1 后纠正。阅读 1/2，听力 3/4，原轮次、作答、提交与成绩均各一份。
- 最小窗口 1024×700，内容区 1024×668。复查题区与底栏分离，最后一个听力选项能滚入可见区域，阅读计时和交卷可见。以下为本机测试驱动在独立静音隐窗中取得的合成示例，仅供核对布局。演示场设为离开 1 次可触发阅读锁定。首次截取阅读页时残留上一帧，增加隐窗等待后重新核对了五张截图。[考前检查](media/preflight.png) · [听力](media/listening.png) · [阅读](media/reading.png) · [锁定](media/lock.png) · [结果](media/result.png)

## 对照与回归范围

- 主审复跑桌面模考专项 10/10、既有监考和模考合成回归 173/173、桌面单词 19/19。D1.6 后端兼容组 346 项中 341 通过，原五项仍预留。主审另外运行原模考与监考组件 164 项和前端 82 项，另有 11 个独立用例核查上表中的场景。各组有重叠，不相加。
- D0 原固定规则在合成环境返回 1，报告 87 处差异。原检查按固定题库的标题、响应摘要和特定内容建立，本次新工作树稀疏检出时排除了题库、音频样例和业务数据。不能把原 D0 写为全绿。两版各自采用相同的试卷结构、合成内容、已有测试常量、空白勘误索引和相同的合成目录入口。D1.6 与 D1.7 都报告同样数量的差异。两版的默认、W5 开启及本机参考版本各核对 4 类结果的完整摘要，12/12 一致。候选在两种开关下分别覆盖 249 条响应、11 份业务结果、163 项数据库记录摘要和 6 组 C1 旧版判分合同。六组旧版判分表现一致。历史真题相关场景不能由此推断。
- D0 合成回归另测 28 项中 23 通过、原 5 项预留。C1 旧版判分和页面检查 49/49，W0–W5 选取 115/115。仅在独立临时测试进程模拟空写作目录，未测真实写作。2G 选取 Node 550/550、Python 430 通过和 5 预留，补充 11/11。2H 40 通过和 5 预留。13 种状态 × 4 类账号 × 4 次模拟小程序读取，208 次全部通过。另一些依赖真实材料的早期测试因文件缺失或真题字段不匹配失败。复跑时明确排除了 6 项真实模考材料检查，4 项教师预览和 2G 中依赖固定题库的测试组。没有使用真题来补足。
- 与 D1.6 对照了原应用入口、配置、模型、原监考规则服务和页面、模考运行时、原判分、听力播放、单词、听力与阅读业务。未改变原网站和小程序渠道的准入规则。桌面模拟考试入口、窗口和活动范围、媒体、测评流程与适配回归分别记录在[增量清单](delta.json)中。
- Node 合成题 12/12、既有前端 435/435、桌面策略 12/12。离线依赖检查通过，锁文件的 154 个条目均带完整性校验。独立 TypeScript 构建 7 个 JS 与本机产物逐字节一致。Ruff、Python 和脚本语法及 Git 差异检查通过。

## 交接审计

- 工作树 `/ORIGINAL_TREE/d1-7`，`codex/sage-d17-exam-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。预置 40 M、92 ??。执行交付 43 M、127 ??，主审增加本报告并更新该树两份交接、README 和生成清单，合计 43 M、128 ??。见 [预置输入](inherited.json)、[171 项工作区清单，清单自身只记路径](files.json)和[48 项相对增量，不含两份生成清单](delta.json)。其中代码、测试及依赖声明变化共 25 项。146 份产品、测试及渠道文件核对摘要为 `33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff`，与执行交付相符。
- 来源 `/ORIGINAL_TREE/d1-6`，`codex/sage-d16-pronunciation-20261221@a7c7c85c`，42 M、111 ??。[PWA 原树](../d1-12/README.md) 为 `codex/pwa2h-nav-20261221@a7c7c85c`，30 M、347 ??。来源均只读。日用 `/ORIGINAL_TREE/daily`，`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，落后本地 origin/main 265，8 M、2726 ??。本轮只在日用树两份原已修改的交接文件顶端增加索引，保留旧内容。两棵树的入口见[日用交接](../../../CODEX_HANDOFF.md)和[开发树交接](../../../CODEX_HANDOFF.md)。
- 仅同机同一用户可见。没有提交、推送、合并、打包、签名、部署、发布或微信上传、提审。未改线上前后端、PWA、小程序、数据库或外部服务，没有读取真实考试、学生数据或日用客户端资料。本轮未启用扫码。
- 窗口信号由测试驱动向 Electron 窗口合成发出，剪贴板操作用合成事件。未实测可见窗口下切应用、系统快捷键、真人听感、压缩音源、完整时长、Windows、iPad、正式分发或生产环境。应用无法保证考生没有使用第二台设备或其他外部资料。建议下一阶段 D1.8 在获得单独授权后用可见的独立 Mac 测试窗口，整场验证切出与返回、跨科时钟、断网与到时收卷。保持合成数据和本机回环，尚未开始该阶段。

## 独立复跑命令

分组使用 Bash，在本机依次执行，隐窗组禁止并发。复用现有依赖。两个额外场景只改临时驱动，默认不输出截图。重新留图时将第三组 Python 调用中紧跟 `"$here"` 的空字符串改为新建的空白私有目录绝对路径。第五组首行 `REPLAY` 分别取 `cases`、`exams`、`legacy`、`broad`、`baseline`，各执行一次。最后一组为 D1.6 合成对照，省略未调用的其他模式。D0 固定断言返回 1，外层仅核对差异与摘要，二者结果分开记录。

<details><summary>静态检查、后端与离线编译</summary>

```bash
cd /ORIGINAL_TREE/d1-7
set -euo pipefail
D=docs/reviews/student-practice-w6-20261218/d1-7
BIN=/ORIGINAL_TREE/daily/.venv/bin
"$BIN/python" -IB - <<'PY'
import ast,subprocess,pathlib,json,hashlib
from pathlib import Path
files=[r[3:] for r in subprocess.check_output(['git','status','--porcelain=v1','-zuall']).decode().split('\0') if r]
old=json.loads(Path('docs/reviews/student-practice-w6-20261218/d1-7/inherited.json').read_bytes())['sourceFiles']
changes=[n for n in files if not n.startswith("docs/") and hashlib.sha256(Path(n).read_bytes()).hexdigest()!=old.get(n)]
print("D17_DELTA",len(changes),changes)
for name in changes:
    if name.endswith(".py"):ast.parse(Path(name).read_text())
    if name.endswith((".js",".cjs")):subprocess.run(["node","--check",name],check=True)
assert not set(changes)&set(["models.py","app.py","config.py","api/exam_integrity.py","services/exam_integrity_rules.py","services/exam_integrity.py","services/mock_exam_runtime.py","templates/exam/_integrity_guard.html"])
PY
for f in "$D"/*.sh; do bash -n "$f"; done
for f in "$D"/*.cjs; do node --check "$f"; done
git diff --check
"$BIN/ruff" check --no-cache "$D" api/{desktop_exam,practice_desktop}.py services/desktop_exam*.py tests/{desktop_exam_fixture,test_practice_desktop_exam_app}.py
"$BIN/ruff" format --check --no-cache "$D" api/desktop_exam.py services/desktop_exam*.py tests/{desktop_exam_fixture,test_practice_desktop_exam_app}.py

set -euo pipefail
D=docs/reviews/student-practice-w6-20261218/d1-7
for k in --exam --original --words ''; do
  echo "Group $k"
  bash "$D/backend.sh" $k 2>&1 | grep -E '^(Ran |D17_[A-Z_]+$|DEFERRED |OK|ERROR|FAIL|PRIVATE_CONFIG_OK|AssertionError:|FileNotFoundError:)'
done
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-7
bash "$T/node.sh" 2>&1 | grep -E '^(ℹ (tests|pass|fail|skipped)|✖|Error:|.*[Ee]rror |v[0-9])'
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
with tempfile.TemporaryDirectory(prefix='d17-ts.',dir='/private/tmp') as folder:
    root=pathlib.Path(folder)
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=folder, TMPDIR=folder, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
    subprocess.run(['npm','ls','--offline','--depth=0'],env=env,check=True)
    subprocess.run(['node_modules/.bin/tsc','--project','tsconfig.json','--outDir',str(root/'compare')],env=env,check=True)
    js=sorted(p.relative_to(root/'compare') for p in (root/'compare').rglob('*.js'))
    assert js and js==sorted(p.relative_to('dist') for p in pathlib.Path('dist').rglob('*.js'))
    for path in js: assert filecmp.cmp(root/'compare'/path,pathlib.Path('dist')/path,shallow=False),path
    print('D17_MATCHED_JS',len(js))
PY
```

</details>

<details><summary>八轮标准隐窗</summary>

```bash
cd /ORIGINAL_TREE/d1-7
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-7
bash "$D/run.sh" --exam --online
bash "$D/run.sh" --exam
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-7
bash "$D/run.sh" --sound --online
bash "$D/run.sh" --sound
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-7
bash "$D/run.sh" --online
bash "$D/run.sh"
set -eu
D=docs/reviews/student-practice-w6-20261218/d1-7
bash "$D/run.sh" --reading
bash "$D/run.sh" --listening
```

</details>

<details><summary>两科丢失回执及最小窗口</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-7/docs/reviews/student-practice-w6-20261218/d1-7
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd17.XXXXXXXX)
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
addon=m.LAB/'exam.cjs'
raw=(folder/'exam.cjs').read_text()
prefix="""  const fs=require('node:fs'), path=require('node:path');
  win.setSize(1024,700);
  await sleep(200);
  async function inspect(name,action) {
    if (name==='reading' || name==='listening') await sleep(360);
    await sleep(name==='reading'?2200:655);
    assert(!win.isVisible() && !win.isFocused());
    const b=await run('(()=>{const a=document.querySelector('+JSON.stringify(action)+');const r=a.getBoundingClientRect();return [innerWidth,innerHeight,document.documentElement.scrollWidth,Math.ceil(r.bottom),Math.floor(r.top),a.clientWidth]})()');
    mark('ui-'+name+'-'+b.join('-'));
    assert(b[0]===1024 && b[1]>=600 && b[1]<=700 && b[2]<=1025 && b[5]>0);
    if (name==='reading' || name==='listening') {
      const check=await run("(()=>{const pane=document.querySelector('.unit:not([hidden]) article:last-child'),bar=document.querySelector('footer'),timer=document.querySelector('#clock');return [Math.ceil(pane.getBoundingClientRect().bottom),Math.floor(bar.getBoundingClientRect().top),pane.scrollHeight,pane.clientHeight,!!timer.textContent];})()");
      mark('bounds-'+name+'-'+check.join('-'));
      assert(check[0]<=check[1] && check[4]);
      if(name==='listening' && check[2]>check[3]){
        assert(await run("(()=>{const pane=document.querySelector('.unit:not([hidden]) article:last-child'),bar=document.querySelector('footer');pane.scrollTop=pane.scrollHeight;const tail=pane.querySelector('input[value=C]').getBoundingClientRect(); const ok=tail.bottom<=bar.getBoundingClientRect().top && tail.top>=pane.getBoundingClientRect().top;pane.scrollTop=0; return ok;})()"));
        mark('last-option-scrolls-clear');
      }
    }
    if (b[3]>b[1] || b[4]<0) {
      await run(node(action)+'.scrollIntoView({block:"nearest",behavior:"instant"})');
      await sleep(275);
      assert(await run(node(action)+'.getBoundingClientRect().bottom<=innerHeight+1'));
    }
    if (OUT) {
      if(name==='reading'){ wc.invalidate(); await sleep(550); }
      const shot=await wc.capturePage();
      assert(!shot.isEmpty());
      fs.writeFileSync(path.join(OUT,name+'.png'),shot.toPNG(),{flag:'wx'});
    }
  }
""".replace('OUT',json.dumps(sys.argv[2]))
once("  await click('#examSchedule a');\n  await start(true);",prefix+"  await click('#examSchedule a');\n  await start(true);")
once("    await click('#prepare');","    if(listening) await inspect('preflight','#prepare');\n    await click('#prepare');")
once("  await fill('q11','Monday');","  await fill('q11','Monday');\n  await inspect('listening','[data-answer=q11]');")
once("  await fill('q1','April');","  await fill('q1','April');\n  await inspect('reading','#manual');")
once("  mark('deduplicated-blur-hide-minimize-reading-lock-reload');","  await inspect('lock','#retry');\n  mark('deduplicated-blur-hide-minimize-reading-lock-reload');")
once("  } else await submit();","""  } else {
    await run("(()=>{const f=window.fetch;window.fetch=async(...a)=>{const r=await f(...a);if(String(a[0]).endsWith('/reading/submit')&&r.ok){sessionStorage.setItem('test-lost-read','yes');throw new TypeError('Test dropped successful receipt');}return r;}})()");
    await submit();
    await wait("sessionStorage.getItem('test-lost-read')==='yes'");
    mark('receipt-lost-after-success');
    await see('#receipt');
    mark('recovered-without-second-submit');
  }""")
once("  await see('#receipt');\n  assert(","  await see('#receipt');\n  await inspect('result','#receipt a');\n  assert(")
once("  await submit();\n  await start(false);","""  await run("(()=>{const f=window.fetch;window.fetch=async(...a)=>{const r=await f(...a);if(String(a[0]).endsWith('/listening/submit')&&r.ok){sessionStorage.setItem('test-lost-listen','yes');throw new TypeError('Test lost listening acknowledgement');}return r;}})()");
  await submit();
  await wait("sessionStorage.getItem('test-lost-listen')==='yes'");
  await start(false);
  mark('listening-lost-receipt-restored');""")
addon.write_text(raw)
sys.argv[1:]=['--exam','--online']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D17_CLEAN_EXIT

ONLINE
```

</details>

<details><summary>断网期间先切出再返回</summary>

```bash
bash <<'ONLINE'
#!/bin/bash
set -euo pipefail
umask 077
here=/ORIGINAL_TREE/d1-7/docs/reviews/student-practice-w6-20261218/d1-7
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd17.XXXXXXXX)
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
addon=m.LAB/'exam.cjs'
raw=(folder/'exam.cjs').read_text()
left=raw.index("    await request('offline');")
right=raw.index("    await request('expire');",left)
assert raw.count("    await request('offline');")==1
once(raw[left:right],"""    await request('offline');
    await run("document.querySelector('[data-answer=q2]').focus()");
    await wc.insertText('copper');
    await wait("document.querySelector('[data-answer=q2]').value==='copper'");
    await wait("document.querySelector('#notice').textContent.includes('重试')");
    mark('answer-unconfirmed-offline');
    win.emit('blur');
    await sleep(2550);
    focusEvent(win);
    await sleep(220);
    mark('offline-away-and-back');
    await request('restart');
    await see('#blocked');
    assert(await run("document.querySelector('#guard').textContent.includes('离开 3 次')"));
    assert(await run("document.querySelector('#reason').textContent.includes('锁定')"));
    mark('backlog-single-interval-before-resaving');
""")
addon.write_text(raw)
sys.argv[1:]=['--exam']
original=m.process
m.process=lambda entry:original(temp if entry==driver else entry)
m.main()
PY
cleanup
trap - EXIT
echo D17_CLEAN_EXIT

ONLINE
```

</details>

<details><summary>D1.7 独立用例及合成回归</summary>

```bash
export REPLAY=cases
cd /ORIGINAL_TREE/d1-7
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
import textwrap
mode=os.environ['REPLAY']
assert mode in ('baseline','broad','exams','cases','legacy')
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd17.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-7')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-7/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d17-exam-20261221'
    git('clone','--quiet','--shared','--no-checkout','--single-branch','--no-tags','--branch','codex/sage-d17-exam-20261221',str(source),str(work))
    # Exclude repository speech examples from both worktree and reference exports.
    info=work/'.git/info'
    info.mkdir(exist_ok=True)
    extensions=('mp3','wav','aac','flac','m4a','ogg','aiff','opus')
    tracked=git('ls-tree','-r','--name-only','-z','HEAD',root=work).split('\0')
    excluded=[n for n in tracked if n and (n.startswith(('tts_samples/','uploads/')) or n.lower().endswith(tuple('.'+e for e in extensions)))]
    assert sum(n.endswith('.mp3') for n in excluded)==16
    git('config','--local','core.sparseCheckout','true',root=work)
    git('config','--local','core.sparseCheckoutCone','false',root=work)
    (info/'sparse-checkout').write_text('/*\n!/tts_samples/\n!/uploads/\n!/data/\n!/static/listening*/\n!/static/reading*/\n!/static/writing*/\n!/static/toefl/\n!/docs/reviews/*\n/docs/reviews/student-practice-w6-20261218/\n/docs/reviews/student-practice-pwa1-20261219/\n/docs/reviews/*/*.py\n/docs/reviews/*/*.js\n/docs/reviews/*/*.cjs\n/docs/reviews/*/*.sh\n!*.log\n!*.xlsx\n!*.csv\n!*.ndjson\n'+''.join('!**/*.'+e+'\n' for e in extensions))
    (info/'attributes').write_text('tts_samples export-ignore\nuploads export-ignore\ndata export-ignore\nstatic/listening* export-ignore\nstatic/reading* export-ignore\nstatic/writing* export-ignore\nstatic/toefl export-ignore\n*.csv export-ignore\n*.xlsx export-ignore\n*.log export-ignore\n'+''.join('*.'+e+' export-ignore\n' for e in extensions))
    git('read-tree','-m','-u','HEAD',root=work)
    assert all(not (work/n).exists() for n in excluded)
    assert not (work/'data').exists() and not (work/'static/listening_tests').exists()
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
    print('D17 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==146
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff'
    correction=work/'data/cambridge_content_corrections/listening_answers.json'
    assert not correction.exists()
    correction.parent.mkdir(parents=True,exist_ok=True)
    counts={"ielts4_test1":["11"],"ielts6_test1":["7","19","32"]}
    correction.write_text(json.dumps({"tests":{k:{"questions":{i:{"answer":"unrelated"} for i in ids}} for k,ids in counts.items()}}))
    print('SYNTHETIC_CORRECTION_INDEX',flush=True)
    if mode in ('baseline','broad','legacy'):
        import runpy, ast
        script=work/'tests/test_practice_c1_legacy_contract_app.py'
        targets={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(script.read_text()).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('R_KEY','L_KEY')}
        r=targets['R_KEY']
        l={i:v for ids,v in targets['L_KEY'].items() for i in ids}
        specimens={}
        for kind,folder,key,bounds,base,answers,suffix in [('listening','sections','section',[0,10,20,30,40],1070,l,''),('reading','passages','passage',[0,13,26,40],1262,r,'_reading')]:
            doc=runpy.run_path(str(work/f'tests/desktop_{kind}_fixture.py'))['paper']()
            doc.update(id='ielts10_test1'+suffix,book=10,test=1)
            for i,u in enumerate(doc[folder],1):
                u[key]=i
                u.pop('audio',None)
                qs=[dict(id=str(base+n),number=n,title=f'Synthetic item {n}',question=f'Synthetic item {n}',answer=answers.get(n,'island')) for n in range(bounds[i-1]+1,bounds[i]+1)]
                u['groups']=[dict(type=1,title='One word',questions=qs)]
                if kind=='listening' and i==2:
                    first=dict(type=2,title="Choose TWO letters.",collect_option=dict(list=[dict(title=k,content="Choice "+k) for k in "ABCDE"]),questions=qs[:2])
                    for q in first['questions']:q['title']='Choose two'
                    u['groups']=[first,dict(type=1,title='One word',questions=qs[2:])]
            specimens[f'static/{kind}_tests/'+doc['id']+'.json']=doc
        ji='jijing_10_test_22_part_1_1663'
        part=dict(id=ji,collection='xiahuar',part=1,title='Fixture part 1',part_name='Part 1',test_name='Synthetic Test',question_count=1,book=10,test=22,groups=[dict(type=5,items=[dict(id="q1",number=1,question="Synthetic question",title="Synthetic question",answer="tree")])])
        specimens['static/listening_jijing/parts/'+ji+'.json']=part
        specimens['static/listening_jijing/catalog.json']=dict(collections=[dict(id='xiahuar',title='Synthetic',part_count=1)],books=[dict(in_book=1,book=10,title='Synthetic',book_name='Synthetic',name='Synthetic',collection='xiahuar',tests=[dict(test_name="Synthetic Test",test=22,name="Synthetic Test",title="Synthetic Test",parts=[part])])])
        specimens['static/listening_jijing/offline_tests.json']=dict(tests=[])
        for tag in (ji,'jijing_10_test_22_part_2_1664','xiahuar_009_p3'):
            info=dict(part,id=tag,part_title='Part 1',question_name='Synthetic item',
                audio={'local_path':'audio/'+tag+'.mp3'},content=[dict(en_text='Synthetic.',start_time=0,end_time=900)],
                groups=[dict(type=5,items=[dict(id=str(i),number=i,title='Synthetic item',answer='tree') for i in range(1,11)])],question_count=10)
            specimens['static/listening_jijing/parts/'+tag+'.json']=info
        specimens['static/listening_jijing/catalog.json']['books'][0]['tests'][0]['parts']=[v for k,v in specimens.items() if k.startswith('static/listening_jijing/parts/')]
        specimens['static/listening/ielts10_test1_s1.json']=dict(id='ielts10_test1_s1',title='Audio',audio="unit.mp3",parts=[dict(name="First",segments=[dict(id=1,start=0,end=2,text='Synthetic.')])])
        first=specimens['static/reading_tests/ielts10_test1_reading.json']['passages'][0]['groups'][0]
        first.update(group_id='synthetic_judgment',desc='TRUE FALSE NOT GIVEN',title='TRUE FALSE NOT GIVEN')
        for q in first['questions']:
            q.update(answer='TRUE',options=[{'key':k,'text':k} for k in ['TRUE','FALSE','NOT GIVEN']])
        specimens['static/listening_tests/ielts10_test1.json']['sections'][0]['audio']='synthetic-first.mp3'
        for kind in ('reading','listening'):specimens['data/cambridge_content_corrections/'+kind+'.json']={'tests':{}}
        if mode=='broad':
            for ident,book in (('ielts20_test1',20),('jfdr6_test1',6)):
                alt=dict(specimens['static/listening_tests/ielts10_test1.json'],id=ident,book=book,title='Synthetic listening')
                specimens['static/listening_tests/'+ident+'.json']=alt
                specimens['static/listening/'+ident+'_s1.json']=dict(id=ident+'_s1',title='Test',audio="unit.mp3",parts=[])
        for name,value in specimens.items():
            target=work/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with target.open('x') as f:json.dump(value,f)
        if mode=='baseline':
            # Reference git archive excludes the same content folders. Give it the identical synthetic files.
            guard=work/'docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py'
            src=guard.read_text()
            names=[*specimens,str(correction.relative_to(work))]
            extra='        for n in '+repr(names)+':\n            (dest/n).parent.mkdir(parents=True,exist_ok=True)\n            shutil.copyfile(source/n,dest/n)\n'
            assert src.count('        archive.unlink()')==1
            guard.write_text(src.replace('        archive.unlink()', '        archive.unlink()\n'+extra))
    if mode=='baseline':
        d0=work/'docs/reviews/student-practice-w6-20261218/d0'
        output=t/'probe'
        command=[sys.executable,'-B',d0/'compat_baseline.py','--worktree','--out',output]
        run=subprocess.run(command,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
        report=json.loads((output/'compat_diff.json').read_bytes())
        print('D0 stock-rule exit',run.returncode,'unexpected',len(report['unexpected']))
        hashes={}
        expected={"candidate.responses":"d2b0642b15b85005198ff661e4ea6713bade77cea3bc942fa6e8969ef92cd016","candidate.semantic":"5b73eeb648b04438a22bdd791356603af04c6c62d3ec5387f22b00d15367c635","candidate.db":"0ae74fb8a2d10ccec662f0747397605d03e01b67fe26eb56ad04e55f65e6da0d","candidate.c1":"f1b156d990919e8552a1b549b36daa7b78cec545de9d3b938fda072dd2d423cf","candidate_w5_on.responses":"1a1d9b54d2242c5cab77732380b1d615fd60ebec71b0e2a64e02c0000c7ab5a8","candidate_w5_on.semantic":"5b73eeb648b04438a22bdd791356603af04c6c62d3ec5387f22b00d15367c635","candidate_w5_on.db":"0ae74fb8a2d10ccec662f0747397605d03e01b67fe26eb56ad04e55f65e6da0d","candidate_w5_on.c1":"f1b156d990919e8552a1b549b36daa7b78cec545de9d3b938fda072dd2d423cf","main.responses":"19e8b8b9d159321bd1a61b92c888fa3b075ad713b77799456a7fa0817dc497d8","main.semantic":"5b73eeb648b04438a22bdd791356603af04c6c62d3ec5387f22b00d15367c635","main.db":"8cf0f037b46bbf0791e08c371d130d590272871f3d69ff8e5f0b5c907ee30815","main.c1":"735d1582abb6855ff9a676f7ff84eb091322ce2bd0cde1249088727505a8b01d"}
        for group in ['candidate','candidate_w5_on','main']:
            obj=json.loads((output/('compat_'+group+'.json')).read_bytes())
            for name in ['responses','semantic','db','c1']:
                hashes[group+'.'+name]=hashlib.sha256(json.dumps(obj[name],sort_keys=True).encode()).hexdigest()
                print('D0',group,name,len(obj[name]),hashes[group+'.'+name])
        assert hashes==expected, [n for n,h in hashes.items() if expected.get(n)!=h]
        print('D0_MATCHED_D16',len(hashes))
        print('C1_RESULTS',report['summary']['c1_cases'])
        print('RESIDUE_OK',all(x['ok'] for x in report['summary']['residue'].values()))
        from collections import Counter
        print(Counter(re.sub(r'\b(?:anon|teacher|plain|w5|student|parent|both|desktop)\b','role',str(x).split(':')[0])[:81] for x in report['unexpected']).most_common(10))
        assert len(report["unexpected"])==87
        assert not report['known']
        assert all(x['ok'] for x in report['summary']['residue'].values())
        rc=0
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
        # Exercise only groups independent of the excluded material library.
        file=work/units/'unit_checks.zsh'
        source_text=file.read_text()
        groups=[]
        for line in source_text.splitlines():
            if line.startswith('local_pwa2 node --test '):
                line=line.replace(',review_audio,cloze',',cloze').replace('pairs,pair_data,jijing','pairs,jijing').replace('listening_review_v2,listening_v2,reading_v2,library_v2,resume,redo,shell,renderers,table,scoring,','listening_review_v2,listening_v2,reading_v2,library_v2,resume,redo,shell,scoring,').replace(',cambridge_reading_figures,cambridge_reading_introduction','').replace(' tests/test_cambridge_{form_layout_css,stem_controls}.js','')
            if line.startswith('local_pwa2 env PRE2_TREE='):
                line=line.split(' tests.test_2g_render')[0]+' tests.test_review_jijing tests.test_task_date_gate_display_contract tests.test_vocabulary_review_web_e2e > "$T/extra.log" 2>&1 || rc=$?'
            if line.startswith('local_pwa2 "$P" -B "$R" '):
                remove={'mock_exam_review','listening_jijing_index_workspace','cambridge_listening_corrections'}
                line=' '.join(part for part in line.split() if part.replace('tests.test_','') not in remove)
            groups.append(line)
        file.write_text('\n'.join(groups)+'\n')
        codes.append(run(['/bin/zsh',units/'unit_checks.zsh',t/'units'],settings={**env,'HOME':'/ORIGINAL_MAC','U':str(work),'B':'/ORIGINAL_TREE/daily'}))
        for group in ['node','py','extra']:
            path=t/('units/'+group+'.log')
            if path.exists():
                for ln in path.read_text(errors='replace').splitlines():
                    if ln.startswith(('FAIL:','ERROR:','✖ ','FileNotFoundError:','ImportError:')): print(ln[:128],flush=True)
                print(group, [line[:126] for line in path.read_text(errors='replace').splitlines() if re.match(r'^(?:Ran |OK|FAIL|ERROR:|PRIVATE_CONFIG_OK|AssertionError:|TypeError:|ImportError:|✖|[ℹ#] (?:tests|pass|fail|skipped))',line)][:16],flush=True)
        print('GROUP RESULTS',codes)
        rc=any(codes)
    elif mode=='legacy':
        testtool=work/'docs/reviews/practice-web-batch1-20261126/run_tests.py'
        text=testtool.read_text()
        text=text.replace('        module = importlib.import_module("app")','''        module = importlib.import_module("app")
        stack.enter_context(patch("services.writing_assignments.load_catalog",return_value={"exercises":[]}))
        stack.enter_context(patch("services.writing_assignments.load_mother_topics",return_value={"topics":[]}))''')
        testtool.write_text(text)
        d0=work/'docs/reviews/student-practice-w6-20261218/d0'
        runner=(d0/'run_d0.sh').read_text().replace('\\\n',' ')
        chosen=[]
        for key in ('d0_new_tests','c1_contract_and_render_tests','w0_w5_related_tests'):
            line=next(l for l in runner.splitlines() if l.startswith('step '+key+' '))
            selected=re.findall(r'tests\.test_\w+',line)
            if 'tests.test_staff_task_preview_app' in selected:
                selected.remove('tests.test_staff_task_preview_app')
                cls=next(c for c in ast.parse((work/'tests/test_staff_task_preview_app.py').read_text()).body if isinstance(c,ast.ClassDef) and c.name=='StaffTaskPreviewTest')
                omit={'test_preview_shows_tables_shared_options_and_images_like_the_student_page','test_task_buttons_open_read_only_previews_without_side_effects','test_preview_covers_every_jijing_part_in_the_bank','test_preview_shows_the_students_submitted_answers'}
                selected+=['tests.test_staff_task_preview_app.StaffTaskPreviewTest.'+n.name for n in cls.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_') and n.name not in omit]
                print('PREVIEW_REAL_MATERIAL_CASES_NOT_RUN',len(omit))
            result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py',*selected],env={**env,'PRACTICE_REQUIRE_BROWSER':'1','PRACTICE_NODE':shutil.which('node')},cwd=work,capture_output=True,text=True,timeout=140)
            ls=result.stderr.splitlines()
            print(key,result.returncode)
            for ln in ls:
                if ln.startswith(('FAIL:', 'ERROR:', 'TypeError:', 'AttributeError:','FileNotFoundError:', 'IndexError:', 'KeyError:','Ran ', 'AssertionError:', 'FAILED', 'OK')): print(ln[:152])
            chosen.append(result.returncode)
        rc=any(chosen)
    elif mode in ('exams','cases'):
        modules=['tests.test_'+n for n in ('exam_integrity_service','exam_integrity_routes','exam_integrity_e2e','mock_exam_runtime','mock_exam_runtime_routes','mock_exam_review','mock_exam_review_workflow','mock_exam_student_review','mock_exam_template_isolation','ielts_exam_payload')]
        if mode=='exams':
            import ast
            drop=set(["test_cambridge_18_q33_q34_review_stems_identify_their_own_blank","test_real_cambridge_18_q1_keeps_its_list_shaped_evidence","test_real_reading_figures_reach_shared_review_at_source_positions_without_regrading","test_listening_payload_removes_answers_transcript_and_analysis","test_real_reading_answer_evidence_is_not_sent_during_simulation","test_all_144_cambridge_simulation_payloads_remove_solution_metadata"])
            chosen=[]
            for mod in modules:
                if mod.split('.')[-1] in ('test_mock_exam_review','test_ielts_exam_payload'):
                    code=ast.parse((work/(mod.replace('.','/')+'.py')).read_text())
                    for cls in code.body:
                        if not isinstance(cls,ast.ClassDef):continue
                        for fn in cls.body:
                            if isinstance(fn,ast.FunctionDef) and fn.name.startswith('test_'):
                                if fn.name in drop: drop.remove(fn.name)
                                else: chosen.append('.'.join([mod,cls.name,fn.name]))
                else: chosen.append(mod)
            assert not drop
            modules=chosen
            print("MATERIAL_TESTS_NOT_RUN 6")
        if mode=='cases':
            p=work/'tests/test_d17_main.py'
            assert not p.exists()
            p.write_text(r'''"""Only in the temp clone. No network. Independent official-length sections."""
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import json,wave,os,threading,concurrent.futures
from models import db,Task,MockExam,MockExamSession,MockExamReview,ExamIntegrityState,ExamIntegrityEvent,ExamIntegrityPolicy
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS,LAB,_DesktopCase
from services import exam_integrity as integrity
from services import desktop_exam as implementation

class Main(_DesktopCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(self.app.config,self.config("desktop_only")))
        self.device=uuid4().hex
        self.page=uuid4().hex
        self.client=self.signed_in('desktop')
        self.owner=self.read(self.client,'/api/practice/identity').json['owner_key']
        self.section='listening'
        self.ts=10000
        self.static=Path(self.app.static_folder)
        assert str(self.static.resolve()).startswith('/private/tmp/')
        self.materials={}
        self.pair()
        with self.app.app_context():
            assert 'practice-batch1-tests-' in db.engine.url.database
            profile=db.session.get(Task,self.tasks['desktop']).practice_student_id
            ex=MockExam(name='Synthetic 80',listening_minutes=30,reading_minutes=60,
                listening_test_id='ielts18_test3',reading_test_id='ielts10_test1_reading',pincode=uuid4().hex[:6])
            db.session.add(ex)
            db.session.flush()
            row=MockExamSession(exam_id=ex.id,student_profile_id=profile,student_name='Synthetic',access_token=uuid4().hex)
            db.session.add(row)
            db.session.flush()
            self.exam,self.sid=ex.id,row.id
            db.session.commit()
        self.addCleanup(self.clear_exam)
        self.path=f'/practice/desktop/exams/{self.sid}'
        self.policy()
    def pair(self):
        (self.static/'listening').mkdir(exist_ok=True)
        for subject,ref,key,cut in [('listening','ielts18_test3','sections',[0,10,20,30,40]),('reading','ielts10_test1_reading','passages',[0,13,26,40])]:
            l=subject=='listening'
            paper=dict(id=ref,source='idictation_xyy' if l else 'idictation_reading',title='Synthetic',book=18 if l else 10,test=3 if l else 1)
            units=paper[key]=[]
            for i,(a,b) in enumerate(zip(cut,cut[1:]),1):
                qs=[dict(id=str(n),number=n,question=f'One word {n}',title=f'Question {n}',answer='orchard',analysis='private-solution') for n in range(a+1,b+1)]
                u=dict(title=f'Unit {i}',groups=[dict(type=1,title='One word',questions=qs)])
                if l:
                    u.update(section=i,audio=f'tone-{i}.wav',transcript='private-dialogue')
                    with wave.open(str(self.static/'listening'/u['audio']),'wb') as wav:
                        wav.setparams((1,1,8000,0,'NONE',''))
                        wav.writeframes(bytes((124,132,126,130))*900000)
                else:
                    u.update(passage=i,content=dict(title=u['title'],paragraphs=[dict(label='A',text='A synthetic test passage.')]))
                units.append(u)
            p=self.static/(subject+'_tests')/(ref+'.json')
            self.materials[subject]=p
            p.write_text(json.dumps(paper))
    def clear_exam(self):
        with self.app.app_context():
            for model in (ExamIntegrityEvent,ExamIntegrityState,ExamIntegrityPolicy):
                model.query.filter_by(exam_ref=str(self.exam)).delete(synchronize_session=False)
            MockExamReview.query.filter_by(session_id=self.sid).delete()
            MockExamSession.query.filter_by(id=self.sid).delete()
            MockExam.query.filter_by(id=self.exam).delete()
            db.session.commit()
    def policy(self,mode='enforce',leaves=3,duration=60):
        with self.app.app_context():
            integrity.set_policy(self.exam,mode,max_leaves=leaves,max_hidden_seconds=duration)
    def admin(self,op,**kwargs):
        with self.app.app_context():
            return integrity.admin_action(self.exam,self.sid,op,**kwargs)
    def headers(self,device=None):
        return {**DESKTOP_MARKERS,'Origin':LAB,'X-Practice-Owner':self.owner,'X-Desktop-Device':device or self.device}
    def post(self,action,status=200,device=None,client=None,page=None,**fields):
        result=(client or self.client).post(self.path+'/'+self.section+'/'+action,base_url=LAB,headers=self.headers(device),json={'page':page or self.page,**fields})
        body=result.get_json(silent=True) or {}
        assert result.status_code in ((status,) if type(status)==int else status),(action,result.status_code,body.get('error'))
        assert 'no-store' in result.headers.get('Cache-Control','')
        return body
    def prepare(self,**kwargs):
        return self.post('prepare',pledge=True,sound=self.section=='listening',**kwargs)
    def start(self):
        ticket=self.prepare()
        assert 'units' not in ticket and not ticket.get('started')
        res=self.post('start',proof=ticket['proof'])
        self.assertEqual(len(res['units']),4 if self.section=='listening' else 3)
        for tag in ('orchard','private-solution','private-dialogue','access_token','device_hash'):
            self.assertNotIn(tag,json.dumps(res))
        self.assertEqual(sum(len(g['questions']) for u in res['units'] for g in u['groups']),40)
        now,end=(datetime.fromisoformat(res[k].rstrip('Z')) for k in ('started','deadline'))
        self.assertEqual((end-now).total_seconds(),1920 if self.section=='listening' else 3600)
        return res
    def snap(self):
        with self.app.app_context():
            row=db.session.get(MockExamSession,self.sid)
            return {c.name:getattr(row,c.name) for c in row.__table__.columns}
    def warp(self,elapsed):
        with self.app.app_context():
            row=db.session.get(MockExamSession,self.sid)
            start=self.section+'_started_at'
            end=self.section+'_deadline_at'
            diff=getattr(row,end)-getattr(row,start)
            timestamp=datetime.utcnow()-timedelta(seconds=elapsed)
            setattr(row,start,timestamp)
            setattr(row,end,timestamp+diff)
            db.session.commit()
    def event(self,name,delay=0,**fields):
        self.ts+=100
        return self.post('event',type=name,client_ts=self.ts,queued_ms=delay,**fields)['guard']
    def leave(self,delay):
        self.event('hidden',delay)
        return self.event('visible')
    def marked(self,n):
        return {str(i):'orchard' if i<=n else 'wrong' for i in range(1,41)}
    def next_section(self):
        self.section='reading'
        self.page=uuid4().hex
    def advance(self):
        self.start()
        self.post('save',answers=self.marked(30))
        self.warp(1803)
        self.assertEqual(self.post('submit',answers=self.marked(30))['next'],'reading')
        self.next_section()
        return self.start()
    def scores(self,auto):
        row=self.snap()
        self.assertEqual(row['status'],'submitted')
        self.assertEqual(row['current_section'],'finished')
        for k,n,band in [('listening',30,7.0),('reading',35,8.0)]:
            self.assertEqual([row[k+'_'+f] for f in ('correct','total','ielts_score')],[n,40,band])
            self.assertEqual(json.loads(row[k+'_answers_json']),self.marked(n))
            self.assertEqual(row[k+'_auto_submitted'],auto)
        with self.app.app_context():
            self.assertEqual(MockExamReview.query.filter_by(session_id=self.sid).count(),1)
            self.assertEqual(implementation.receipt(db.session.get(MockExamSession,self.sid))['overall'],7.5)
    def test_normal_and_elapsed(self):
        self.cycle(False)
    def test_elapsed(self):
        self.cycle(True)
    def cycle(self,expired):
        for section,n in [('listening',30),('reading',35)]:
            first=self.start()
            self.post('save',answers=self.marked(n))
            self.client=self.signed_in('desktop')
            self.page=uuid4().hex
            res=self.post('resume')
            self.assertEqual(res['deadline'],first['deadline'])
            self.assertEqual(res['answers'],self.marked(n))
            if section=='listening':
                self.assertEqual(res['durations'],[450]*4)
            self.warp((1921 if section=='listening' else 3601) if expired else (1810 if section=='listening' else 3520))
            moved=self.post('submit',answers=self.marked(40 if expired else n))
            self.assertEqual(moved['next'],'reading' if section=='listening' else 'finished')
            before=self.snap()
            self.post('submit',answers={})
            self.post('expire')
            self.assertEqual(before,self.snap())
            self.next_section()
        self.scores(expired)
        print('REVIEW_80','expiry' if expired else 'manual','30/40 35/40 7.5 single review')
    def test_strict(self):
        for mode in ('off','monitor'):
            self.policy(mode)
            self.assertEqual(self.prepare(status=409)['error'],mode)
            self.assertIsNone(self.snap()['listening_started_at'])
        self.policy()
        self.start()
        self.assertEqual(self.post('resume',status=409,device=uuid4().hex)['error'],'device_conflict')
        self.assertEqual(self.post('resume')['guard']['leave_count'],0)
        self.event('blur')
        self.event('heartbeat')
        self.assertEqual(self.leave(1000)['leave_count'],0)
        for i in range(3):
            g=self.leave(2400)
            self.assertEqual(g['leave_count'],i+1)
            self.assertFalse(g['is_locked'])
        self.post('save',answers=self.marked(30))
        print('REVIEW_STRICT blocked off/monitor, conflict, short leave ignored, 3 listening departures warn only')
    def test_lock(self):
        self.advance()
        self.post('save',answers=self.marked(35))
        saved=self.snap()
        for i in range(3):
            g=self.leave(2600)
            self.assertEqual((g['leave_count'],g['is_locked']),(i+1,i==2))
        self.page=uuid4().hex
        self.assertEqual(self.post('resume',status=409)['error'],'locked')
        for action in ('save','submit'):
            self.assertEqual(self.post(action,status=409,answers=self.marked(40))['error'],'locked')
        self.assertEqual(saved,self.snap())
        self.admin('unlock')
        self.assertEqual(self.post('resume')['answers'],self.marked(35))
        self.assertTrue(self.leave(2100)['is_locked'])
        self.warp(3601)
        self.assertEqual(self.post('expire')['next'],'finished')
        self.assertEqual(self.snap()['reading_correct'],35)
        self.assertTrue(self.snap()['reading_auto_submitted'])
        print('REVIEW_LOCK persisted after reopening, unlock, relock, deadline kept 35/40')
    def test_limit(self):
        self.advance()
        self.event('copy_blocked',signal='cut')
        self.event('paste_blocked',signal='drop')
        self.assertFalse(self.leave(28000)['is_locked'])
        self.assertTrue(self.leave(33000)['is_locked'])
        self.admin('exempt',exempt=True)
        self.post('save',answers=self.marked(35))
        self.assertFalse(self.leave(4500)['is_locked'])
        with self.app.app_context():
            state=ExamIntegrityState.query.filter_by(exam_ref=str(self.exam)).one()
            self.assertEqual((state.copy_blocked_count,state.paste_blocked_count),(1,1))
            logs=ExamIntegrityEvent.query.filter_by(state_id=state.id).all()
            for log in logs:
                self.assertFalse(any(text in str(log.detail_json) for text in ('orchard','private-solution',self.device)))
        print('REVIEW_DURATION lock after 61s, exemption, no text in events')
    def test_concurrent(self):
        self.advance()
        self.post('save',answers=self.marked(35))
        self.warp(3590)
        clients=[self.signed_in('desktop') for i in range(3)]
        both=threading.Barrier(len(clients))
        def submit(client):
            both.wait(timeout=20)
            return self.post('submit',answers=self.marked(35),client=client)['next']
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            res=list(pool.map(submit,clients))
        self.assertEqual(res,['finished']*3)
        self.scores(False)
        print('REVIEW_CONCURRENT 3 manual finishes one review')
    def test_timeline(self):
        self.start()
        self.post('save',answers=self.marked(30))
        old=self.snap()
        self.assertEqual(self.post('submit',status=409,answers=self.marked(40))['error'],'audio_in_progress')
        self.assertEqual(old,self.snap())
        def audio(i):
            return self.client.get(f'{self.path}/listening/audio/{i}',base_url=LAB,headers={**self.headers(),'Range':'bytes=0-11'})
        with audio(1) as got:
            self.assertEqual(got.status_code,206)
            self.assertEqual(got.data[:4],b'RIFF')
        with audio(2) as later:self.assertNotIn(later.status_code,(200,206))
        self.warp(905)
        with audio(1) as old_clip:self.assertNotIn(old_clip.status_code,(200,206))
        with audio(3) as now:self.assertEqual(now.status_code,206)
        self.warp(1802)
        deadline=self.snap()['listening_deadline_at']
        self.post('complete')
        self.assertLessEqual(self.snap()['listening_deadline_at'],deadline)
        self.assertEqual(self.post('submit',answers=self.marked(30))['next'],'reading')
        print('REVIEW_TIMELINE early hand-in blocked; 206 current part only; hand-in on completion')
    def test_refresh_after_loss(self):
        self.advance()
        self.post('save',answers=self.marked(35))
        self.event('hidden',5000)
        self.assertEqual(self.post('save',status=409,answers=self.marked(40))['error'],'away')
        event=dict(type='visible',client_ts=self.ts+1,queued_ms=200)
        self.ts+=1
        for _ in range(2):
            self.assertEqual(self.post('event',**event)['guard']['leave_count'],1)
        self.event('hidden',11300)
        self.page=uuid4().hex
        resumed=self.post('resume')
        self.assertEqual(resumed['guard']['leave_count'],2)
        self.assertEqual(resumed['answers'],self.marked(35))
        self.assertEqual(self.event('heartbeat')['leave_count'],2)
        print('REVIEW_RECOVERY response loss, one leave; second page 11s, count 2')
    def test_policy_recovery(self):
        self.advance()
        self.post('save',answers=self.marked(35))
        fixed=self.snap()['reading_deadline_at']
        with patch.dict(os.environ,{'EXAM_INTEGRITY_DISABLED':'1'}):
            self.assertEqual(self.post('save',status=409,answers=self.marked(40))['error'],'off')
        self.assertEqual(self.post('resume')['answers'],self.marked(35))
        self.admin('reset-device')
        self.device=uuid4().hex
        self.page=uuid4().hex
        self.assertEqual(self.post('resume',status=409)['error'],'prepare_required')
        self.prepare()
        self.assertEqual(self.post('resume')['answers'],self.marked(35))
        self.assertEqual(fixed,self.snap()['reading_deadline_at'])
        print('REVIEW_POLICY stopped writes, authorized device change kept original draft and clock')
    def test_edit_mid_exam(self):
        self.advance()
        self.post('save',answers=self.marked(35))
        old=self.snap()
        p=self.materials['reading']
        initial=p.read_text()
        paper=json.loads(initial)
        paper['passages'][1]['groups'][0]['questions'][2]['answer']='olive'
        p.write_text(json.dumps(paper))
        for what in ('save','submit'):
            self.assertEqual(self.post(what,status=409,answers=self.marked(40))['error'],'material_unavailable')
        self.assertEqual(old,self.snap())
        p.write_text(initial)
        self.post('submit',answers=self.marked(35))
        self.scores(False)
        print('REVIEW_VERSION changed paper rejected, original resumed once')
    def test_next_after_lost_submit_reply(self):
        self.start()
        self.post('save',answers=self.marked(30))
        self.warp(1810)
        self.post('submit',answers=self.marked(30))
        late=self.post('event',status=(200,409),type='heartbeat',client_ts=1000001,queued_ms=0)
        recovering=self.post('resume',status=(200,409))
        print('REVIEW_LOSS after listening',late.get('error') or late.get('next'),recovering.get('error') or recovering.get('next'))
        self.assertEqual((late.get('next'),recovering.get('next')),('reading','reading'))
        self.next_section()
        self.start()
        self.post('submit',answers=self.marked(35))
        for retry in (self.post('event',status=(200,409),type='heartbeat',client_ts=1000002,queued_ms=0),self.post('resume',status=(200,409))):
            self.assertEqual(retry.get('next'),'finished')
        self.scores(False)
        print('REVIEW_LOSS receipt restored on read, original grades retained')
''')
            modules=['tests.test_d17_main']
        result=subprocess.run([sys.executable,'-IB','docs/reviews/practice-web-batch1-20261126/run_tests.py',*modules],cwd=work,env=env,capture_output=True,text=True,timeout=190)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_', '  File ','FileNotFoundError','PermissionError','OSError','ValueError','sqlalchemy.exc.','IndexError','FAILED','KeyError','unittest.','RuntimeError','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','NameError','AttributeError','ModuleNotFoundError','ImportError')):print(line[:176],flush=True)
        assert "Ran 0 tests" not in result.stderr and 'network calls=0' in result.stdout
        rc=result.returncode
        if mode=='exams':
            args=['node','--test',*('tests/test_'+n+'.js' for n in ('exam_guard','exam_reading_restore','mock_exam_review_frames','mock_review_paper','simulation_audio'))]
            js=subprocess.run(args,cwd=work,env=env,text=True,capture_output=True,timeout=60)
            for line in (js.stdout+'\n'+js.stderr).splitlines():
                if re.match(r'^(✖|[ℹ#] (?:tests|pass|fail|skipped)|Error:)',line): print(line[:154])
            rc=rc or js.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
```

</details>

<details><summary>D1.6 合成对照</summary>

```bash
export REPLAY=baseline
cd /ORIGINAL_TREE/d1-6
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
import textwrap
mode=os.environ['REPLAY']
assert mode in ('baseline','broad','exams','cases','legacy')
source=Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd17.') as temp:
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
    (info/'sparse-checkout').write_text('/*\n!/tts_samples/\n!/uploads/\n!/data/\n!/static/listening*/\n!/static/reading*/\n!/static/writing*/\n!/static/toefl/\n!/docs/reviews/*\n/docs/reviews/student-practice-w6-20261218/\n/docs/reviews/student-practice-pwa1-20261219/\n/docs/reviews/*/*.py\n/docs/reviews/*/*.js\n/docs/reviews/*/*.cjs\n/docs/reviews/*/*.sh\n!*.log\n!*.xlsx\n!*.csv\n!*.ndjson\n'+''.join('!**/*.'+e+'\n' for e in extensions))
    (info/'attributes').write_text('tts_samples export-ignore\nuploads export-ignore\ndata export-ignore\nstatic/listening* export-ignore\nstatic/reading* export-ignore\nstatic/writing* export-ignore\nstatic/toefl export-ignore\n*.csv export-ignore\n*.xlsx export-ignore\n*.log export-ignore\n'+''.join('*.'+e+' export-ignore\n' for e in extensions))
    git('read-tree','-m','-u','HEAD',root=work)
    assert all(not (work/n).exists() for n in excluded)
    assert not (work/'data').exists() and not (work/'static/listening_tests').exists()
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
    correction=work/'data/cambridge_content_corrections/listening_answers.json'
    assert not correction.exists()
    correction.parent.mkdir(parents=True,exist_ok=True)
    counts={"ielts4_test1":["11"],"ielts6_test1":["7","19","32"]}
    correction.write_text(json.dumps({"tests":{k:{"questions":{i:{"answer":"unrelated"} for i in ids}} for k,ids in counts.items()}}))
    print('SYNTHETIC_CORRECTION_INDEX',flush=True)
    if mode in ('baseline','broad','legacy'):
        import runpy, ast
        script=work/'tests/test_practice_c1_legacy_contract_app.py'
        targets={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(script.read_text()).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('R_KEY','L_KEY')}
        r=targets['R_KEY']
        l={i:v for ids,v in targets['L_KEY'].items() for i in ids}
        specimens={}
        for kind,folder,key,bounds,base,answers,suffix in [('listening','sections','section',[0,10,20,30,40],1070,l,''),('reading','passages','passage',[0,13,26,40],1262,r,'_reading')]:
            doc=runpy.run_path(str(work/f'tests/desktop_{kind}_fixture.py'))['paper']()
            doc.update(id='ielts10_test1'+suffix,book=10,test=1)
            for i,u in enumerate(doc[folder],1):
                u[key]=i
                u.pop('audio',None)
                qs=[dict(id=str(base+n),number=n,title=f'Synthetic item {n}',question=f'Synthetic item {n}',answer=answers.get(n,'island')) for n in range(bounds[i-1]+1,bounds[i]+1)]
                u['groups']=[dict(type=1,title='One word',questions=qs)]
                if kind=='listening' and i==2:
                    first=dict(type=2,title="Choose TWO letters.",collect_option=dict(list=[dict(title=k,content="Choice "+k) for k in "ABCDE"]),questions=qs[:2])
                    for q in first['questions']:q['title']='Choose two'
                    u['groups']=[first,dict(type=1,title='One word',questions=qs[2:])]
            specimens[f'static/{kind}_tests/'+doc['id']+'.json']=doc
        ji='jijing_10_test_22_part_1_1663'
        part=dict(id=ji,collection='xiahuar',part=1,title='Fixture part 1',part_name='Part 1',test_name='Synthetic Test',question_count=1,book=10,test=22,groups=[dict(type=5,items=[dict(id="q1",number=1,question="Synthetic question",title="Synthetic question",answer="tree")])])
        specimens['static/listening_jijing/parts/'+ji+'.json']=part
        specimens['static/listening_jijing/catalog.json']=dict(collections=[dict(id='xiahuar',title='Synthetic',part_count=1)],books=[dict(in_book=1,book=10,title='Synthetic',book_name='Synthetic',name='Synthetic',collection='xiahuar',tests=[dict(test_name="Synthetic Test",test=22,name="Synthetic Test",title="Synthetic Test",parts=[part])])])
        specimens['static/listening_jijing/offline_tests.json']=dict(tests=[])
        for tag in (ji,'jijing_10_test_22_part_2_1664','xiahuar_009_p3'):
            info=dict(part,id=tag,part_title='Part 1',question_name='Synthetic item',
                audio={'local_path':'audio/'+tag+'.mp3'},content=[dict(en_text='Synthetic.',start_time=0,end_time=900)],
                groups=[dict(type=5,items=[dict(id=str(i),number=i,title='Synthetic item',answer='tree') for i in range(1,11)])],question_count=10)
            specimens['static/listening_jijing/parts/'+tag+'.json']=info
        specimens['static/listening_jijing/catalog.json']['books'][0]['tests'][0]['parts']=[v for k,v in specimens.items() if k.startswith('static/listening_jijing/parts/')]
        specimens['static/listening/ielts10_test1_s1.json']=dict(id='ielts10_test1_s1',title='Audio',audio="unit.mp3",parts=[dict(name="First",segments=[dict(id=1,start=0,end=2,text='Synthetic.')])])
        first=specimens['static/reading_tests/ielts10_test1_reading.json']['passages'][0]['groups'][0]
        first.update(group_id='synthetic_judgment',desc='TRUE FALSE NOT GIVEN',title='TRUE FALSE NOT GIVEN')
        for q in first['questions']:
            q.update(answer='TRUE',options=[{'key':k,'text':k} for k in ['TRUE','FALSE','NOT GIVEN']])
        specimens['static/listening_tests/ielts10_test1.json']['sections'][0]['audio']='synthetic-first.mp3'
        for kind in ('reading','listening'):specimens['data/cambridge_content_corrections/'+kind+'.json']={'tests':{}}
        for name,value in specimens.items():
            target=work/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with target.open('x') as f:json.dump(value,f)
        if mode=='baseline':
            # Reference git archive excludes the same content folders. Give it the identical synthetic files.
            guard=work/'docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py'
            src=guard.read_text()
            names=[*specimens,str(correction.relative_to(work))]
            extra='        for n in '+repr(names)+':\n            (dest/n).parent.mkdir(parents=True,exist_ok=True)\n            shutil.copyfile(source/n,dest/n)\n'
            assert src.count('        archive.unlink()')==1
            guard.write_text(src.replace('        archive.unlink()', '        archive.unlink()\n'+extra))
    if mode=='baseline':
        d0=work/'docs/reviews/student-practice-w6-20261218/d0'
        output=t/'probe'
        command=[sys.executable,'-B',d0/'compat_baseline.py','--worktree','--out',output]
        run=subprocess.run(command,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
        report=json.loads((output/'compat_diff.json').read_bytes())
        print('D0 stock-rule exit',run.returncode,'unexpected',len(report['unexpected']))
        for group in ['candidate','candidate_w5_on','main']:
            obj=json.loads((output/('compat_'+group+'.json')).read_bytes())
            for name in ['responses','semantic','db','c1']:
                print('D0',group,name,len(obj[name]),hashlib.sha256(json.dumps(obj[name],sort_keys=True).encode()).hexdigest())
        print('C1_RESULTS',report['summary']['c1_cases'])
        print('RESIDUE_OK',all(x['ok'] for x in report['summary']['residue'].values()))
        from collections import Counter
        print(Counter(re.sub(r'\b(?:anon|teacher|plain|w5|student|parent|both|desktop)\b','role',str(x).split(':')[0])[:81] for x in report['unexpected']).most_common(10))
        assert not report['known']
        assert all(x['ok'] for x in report['summary']['residue'].values())
        rc=0
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
```

</details>
