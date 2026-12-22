> **D1.8 历史记录** · 对应交接提交 76fef8695f91。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.8 · Mac 窗口状态与听读计时

工作树 `/ORIGINAL_TREE/d1-8`，分支 `codex/sage-d18-duration-20261221`，基线 `a7c7c85c`，无上游。仅本机。实施验收用合成材料和短场。主审首轮 92 分钟运行至回执后网络断言失败，保留失败结论。新增逐请求证据后第二场完整通过。主审另跑两场原生窗口和一场大音频短场。见[主审报告](MAIN_REVIEW.md)与[匿名证据](MAIN_EVIDENCE.json)。

## 复跑

本机已有独立离线依赖和编译产物。在本树根逐条运行，同一时间只开一场。入口互斥。编译或核对摘要时不要同时运行验收。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-8
E=docs/reviews/student-practice-w6-20261218/d1-8
B=/ORIGINAL_TREE/daily/.venv/bin
D17=/ORIGINAL_TREE/d1-7
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
if [ ! -e desktop/node_modules ]; then cp -R "$D17/desktop/node_modules" desktop/; fi
node desktop/node_modules/typescript/bin/tsc -p desktop/tsconfig.json
node --test desktop/test/*.test.cjs
node --test "$E/wire.test.cjs"
node --test tests/test_practice_desktop_exam.js tests/test_simulation_audio.js
"$B/ruff" check --no-cache "$E"
"$B/ruff" format --check --no-cache "$E"
bash -n "$E/run.sh"
for f in "$E"/*.cjs; do node --check "$f"; done
git diff --check
git diff --cached --quiet
"$B/python" -IB "$E/manifest.py"
```

| 单次入口 | 窗口与材料 | 时间和验证 |
| --- | --- | --- |
| `bash "$E/run.sh" --bulk` | 隐窗。四段各 10 秒，96 kHz 双声道 16 位合成 WAV，每段 3,840,044 字节 | 听读各 60 秒。只在本模式模拟接入后关闭，要求观察到受控 RESET。 |
| `bash "$E/run.sh" --short` | 隐窗。四段各 5 秒 | 听读各 60 秒。同逻辑预跑，提前设置场次时长。 |
| `bash "$E/run.sh" --native` | 单个真实窗口。四段各 5 秒 | 听读各 60 秒。隐藏、最小化、离线、次数锁、刷新、解锁与重锁。窗口仅操作期间短暂可见。 |
| `bash "$E/run.sh" --seconds` | 单个真实窗口。四段各 5 秒 | 听力 60 秒，阅读 120 秒。在线隐藏约 61 秒，要求首次锁定时只有两次有效离开且数据库原因是累计时长。 |
| `bash "$E/run.sh" --full` | 隐窗。四段各 450 秒 | 主审单独运行。听力 1800 秒加 120 秒检查，阅读 3600 秒。阅读作答后等 1780 秒再做断线与锁定。 |

全时长入口可直接复制，需让本机保持正常运行。工具不改变系统电源设置。服务寿命 6300 秒，驱动上限 6240 秒，外层执行器应留足启动和清理时间。没有手动交卷、改钟、加速播放或写库缩短截止的步骤。

```bash
cd /ORIGINAL_TREE/d1-8
bash docs/reviews/student-practice-w6-20261218/d1-8/run.sh --full
```

- 开始时只在本次运行输出 `D18_PRIVATE_DB` 对应的临时 SQLite 绝对路径，格式为 `/private/tmp/spd17.XXXXXXXX/temp/w6-d0-env-*/data/app.sqlite`。沿用 D1.7 路径格式是为了满足现有桌面入口审批校验。仅使用本轮打印的路径，结束即删除。下面的抽查需在另一个终端运行，DB 指向该行的完整路径。
- 正式场每约 120 秒输出 `D18_PROGRESS`。单调时间 elapsed 从启动 Electron 起算。各科 limit、elapsed、delay、lastSeenAgo 等为秒，数据库按 UTC 计算。媒体 first、midpoint、last 为播放位置毫秒，started、ended 为同一文档的单调毫秒，duration 为秒。检查期取服务器截止与音轨总时长之差。页面实际显示还受最后一段解码结束与取样时刻影响。
- 成功需进程退出 0，出现 `D18_PASS` 和 `D18_CLEAN_EXIT`。前者包含收卷延迟、成绩、事件、复盘、网络拦截和临时服务清理。后者在最外层临时 HOME 移除后输出。保存匿名结果仅提取 `D18_PASS` 的 JSON。不要归档临时目录、数据库、原始流量或登录字段。

```bash
sqlite3 -readonly "$DB" <<'SQL'
SELECT current_section,
       round((julianday(listening_deadline_at)-julianday(listening_started_at))*86400,3),
       round((julianday(reading_deadline_at)-julianday(reading_started_at))*86400,3),
       listening_auto_submitted, reading_auto_submitted FROM mock_exam_session;
SELECT leave_count, round(hidden_seconds,2), is_locked, unlock_count,
       round((julianday('now')-julianday(last_seen_at))*86400,2) FROM exam_integrity_state;
SELECT count(*) FROM mock_exam_review;
SQL
```

## 窗口信号的证据范围

D1.7 编译版在本机 Electron 45.8.2 连续两次复现。窗口 `showInactive()`、`hide()`、`showInactive()` 后，`isVisible()` 为真、假、真，隐藏约 2.45 秒。第二次还在返回后等了 500 毫秒。两次都没有原生 hide/show 事件，第二次显式检查也没有收到页面 visibilitychange 或 preload 消息，数据库离开次数为 0。另用原版真实最小化与恢复能收到事件并计次。

只调整了 [桌面主进程](../../../../desktop/src/main/exam.ts)。服务端标记该场进行中并且本窗口停留在对应考试页时，每 150 毫秒核对一次 isVisible 与 isMinimized。等到实际显示后才依据状态变化补发已有布尔 IPC。保留原生事件监听，真实失焦只由 focus 解除。加载主文档时跳过采样，加载完成复核，收卷、离开考试、窗口或页面销毁时停止。没有填造窗口事件。单靠采样的起止时间受采样间隔和调度延迟影响，接近 2 秒边界仍有误差。服务端 2 秒计次规则未改。

- [native.cjs](native.cjs) 在自己的非聚焦窗口设置鼠标穿透，使用 showInactive、hide、minimize、restore。待机时设为透明，透明度变化不作离开依据。nativeTrace 是主进程单调时间和三项状态。call-* 是调用位置，shown、away、returned 是实测状态。signals 仅列收到的窗口事件。renderer 是每次观察开始后记录的 preload 和页面可见性信号。
- 该 Mac 上真实隐藏走状态补报，真实最小化走原生 minimize/restore。未收到原生 blur/focus。测试禁止激活，未尝试强制让两扇窗口取得系统焦点。服务端的 blur 行来自页面对所有离开类型的统一处理。不能据此声称验证了真实应用切换、键盘切换或用户离开意图。
- [signals.cjs](signals.cjs) 仅供隐窗预跑和正式长跑，明确合成多重窗口事件，不能作为原生事件证据。桌面单测另覆盖失焦与隐藏并存、首次显示、重载、清理和多信号归并。

## 校验和隔离

[继承清单](inherited.json) 固定 146 份输入。运行前核验 D1.7 清单、PWA 工具、桌面补修、离线编译产物、私有导出的 465 份代码及界面资源。业务树应用入口不直接导入。沿用原有独立进程的外呼拦截、模拟服务和清理审计。只准随机 IPv4 回环服务，临时 SQLite、独立 HOME 和用户资料，禁止权限、下载和真实登录，禁用系统音频输出只作用于本次 Electron。服务使用静默请求处理器，Electron 输出管道持续由 communicate 读取。

[合成卷](pair.py) 使用自编 4×10、13+13+14 道单词填空和四段不同频率的 WAV（常规和全长为单声道 8 kHz）。未接触实际试卷、音频、数据库或账号。窗口逐题输入并确认已保存，服务端独立只读核对 80 个值、成绩与自动收卷。四段需分别收到 206、playing、时间更新和 ended，检查时轴及 1 倍速。默认 enforce、3 次或 60 秒。锁定前后刷新和重锁后分别尝试写入，均要求服务器返回 409 locked。断线测试只停启本场临时服务，仍用原库和端口。网页、后端、策略、判分与截止逻辑沿用 D1.7。

普通心跳更新 last_seen_at，事件表只记超过 60 秒的缺口。acceptedEvents 统计每科成功的 event 响应，heartbeatLowerBound 扣去每段离开的三种消息并为到时竞态再扣一次。读库检查心跳新鲜度与事件总量，收卷后刷新回执再核对整场仅一份复盘。没有对真实听感、用户主动切换其他应用、锁屏、休眠、生产服务或其他平台作验证。

### 全时长材料的独立预检

只生成材料，未启动 Electron 或考试服务。临时树的 static 目录在私有导出中由原有代码与界面资源提供，单跑时手动建立。已通过 D18_PAIR_OK。

```bash
env -i PATH=/usr/bin:/bin HOME=/var/empty TMPDIR=/private/tmp "$B/python" -IB - "$E" <<'PY'
import json,runpy,sys,tempfile,wave
from pathlib import Path
pair=runpy.run_path(sys.argv[1]+"/pair.py")
with tempfile.TemporaryDirectory(prefix="d18-material-") as tmp:
    tree=Path(tmp)
    (tree/"static").mkdir()
    pair["materials"](tree,450)
    for section,key,counts in (("listening","sections",[10]*4),("reading","passages",[13,13,14])):
        paper,=(tree/"static"/(section+"_tests")).glob("*.json")
        units=json.loads(paper.read_text())[key]
        qs=[unit["groups"][0]["questions"] for unit in units]
        assert [len(group) for group in qs]==counts
        assert [q["number"] for group in qs for q in group]==list(range(1,41))
    waves=set()
    for clip in (tree/"static/listening").glob("*.wav"):
        with wave.open(str(clip),"rb") as w:
            assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,1,8000,3600000)
            data=w.readframes(3600000)
            assert len(data)==3600000 and max(data)>128>min(data)
            waves.add(data[:8000])
    assert len(waves)==4
assert not tree.exists()
print("D18_PAIR_OK 40+40 4x450s 8kHz mono 8bit temporary tree removed")
PY
```

## 实施短场结果

[三次匿名报告](evidence.json) 都使用本次桌面补修并正常退出，窗口、进程、端口与临时目录已释放。每轮听力 30/40（7.0）、阅读 35/40（8.0），综合 7.5。每轮拒绝 3 次锁定中写入，解锁 1 次、锁定 2 次，最终在重锁中到时收卷，回执刷新后仍为 1 份复盘。所有轮次实际获得焦点次数为 0。三个场次合计 14 份服务子进程报告，缺失、非回环尝试、微信调用均为 0。

| 模式 | 首次锁定 | 有效离开总数 | 听力截止后延迟 | 阅读截止后延迟 | 客户端总用时 |
| --- | --- | --- | --- | --- | --- |
| native | 3 次，8.633 秒，次数锁 | 4 | 0.906 秒 | 1.925 秒 | 125.624 秒 |
| seconds | 2 次，63.373 秒，时长锁 | 3 | 2.649 秒 | 3.250 秒 | 189.230 秒 |
| short | 3 次，8.112 秒，次数锁 | 4 | 2.902 秒 | 2.195 秒 | 127.724 秒 |

native 的 5 段中有 1 段约 0.24 秒，未计入有效次数。对应窗口仅原生 minimize、restore 各 1 次，来自实际状态和事件的 preload 离开、返回各 5 次。离线时临时库仍为 2 次，恢复后仅加 1 次。seconds 的 4 段都用真实隐藏和返回，原生事件列表为空，preload 仍送达。short 使用合成多重信号。native 跑完后只加严编译产物摘要、音轨中点和心跳下界等验收记录与断言，该轮原始报告保留先前字段，未回填。seconds 和 short 已通过新增核验。实施对话未启动正式长跑。主审首轮结果见下。

[全部文件](files.json) 包含本机未提交与未跟踪路径和摘要，排除索引自身。[增量](delta.json) 相对继承清单，不含两个生成索引。补充记录后使用 `"$B/python" -IB "$E/manifest.py" --write` 刷新。未提交、推送、合并、部署、签名、打包、上传或发布。

## D1.8 首轮全长失败与隐窗诊断

主审报告的原版 `--full` 运行 5522.911 秒，四段播放、两科自动结算、锁定恢复、80 行回执与刷新完成。听力 30/40、阅读 35/40，分别晚于截止 2.155 和 0.609 秒。末尾收到 3 个 ERR_FAILED 和 1 个 ERR_CONNECTION_RESET，旧驱动网络断言失败。原运行没有各失败请求的类别和时间证据，不能回溯归因，也没有改判为通过。第二场实耗 5521.846 秒，详见[独立复验](MAIN_REVIEW.md)。本次只改验收和交接，没有调整桌面端、网页、后端、计时、监考或判分。

**复现与对照**。首轮诊断隐窗直接用 4×10 秒大 WAV。4 次 GET 在首个 206 开始后发生 ERR_FAILED，随后同段另一个 GET 收到 206。四段都正常结束，媒体错误为零。沿用旧的严格网络断言，这轮以 4 个 ERR_FAILED 失败。自然停服时只看到 3 次监考 POST 被拒绝连接。未复现自然 RESET。浏览器内部取消原因未知。首版诊断把成功回调附带的成功标识误列为未知，留存的初次摘录仅取原始错误回调和播放统计。新版分开处理成功与错误回调。

用 `bash "$E/run.sh" --bulk` 复验大 WAV。额外模拟一次服务重启期间接入后关闭。仅在本轮私有服务停止后，在它原有的随机回环端口接入一次并关闭连接，不读取数据。客户端真实得到一次阅读监考 POST 的 ERR_CONNECTION_RESET 和两次 ERR_CONNECTION_REFUSED。重连前后分别 2→3 次有效离开、3→4 段闭合、0→1 次锁定。首段到第四段的失败 GET 之后，间隔 9、3、2、2 毫秒各有同段新 GET，四次均成功完成 206。播放事件依次结束，媒体报错 0，回执刷新和单份复盘已核实。两科截止后延迟 2.648 与 2.295 秒，驱动总用时 128.090 秒。仅 bulk 增加一次受控关闭，普通预跑和正式长跑仍用真实的本地停止、恢复流程。

**判定边界**。见 [请求诊断](wire.cjs)、[反例单测](wire.test.cjs) 与 [匿名诊断](diagnostics.json)。

- 监考异常只接受本次回环来源的阅读 event、POST、xhr、无 HTTP 响应，发送及错误回调均处于计划断线期间，且错误为 RESET 或 REFUSED。必须看到页面断线提示并通过重连前后临时库计次和锁定核对、重锁及收卷检查。
- 媒体异常只接受同源同段开头的一次 GET media 的 ERR_FAILED，已开始 HTTP 206，随后 1 秒内同段新请求实际完成 206。首个失败也须在发出后 1 秒内且播放位置不足 1 秒。网络和页面独立取证。四段必须各有成功的 206，真实播放、进度中点、顺序、原速、时长和 ended 都通过，HTML 媒体错误为零。没有通用忽略 ERR_ABORTED、ERR_BLOCKED_BY_CLIENT 或 RESET 的规则。锁定动作的已知 409 单独核实。
- `D18_PROGRESS` 约每 120 秒记录正式场的进度、按科 event 响应量和异常摘要。听力与阅读存档、受控停服和重启、解锁、重锁时另输出详细记录，驱动或末尾断言失败时再输出当前临时库和客户端快照。最终 `D18_PASS` 保留 network 与 handovers。sent、response、at 是相对窗口创建的毫秒，plannedSend、planned 是请求发出和结束时的受控断线标志。playback 是异步采样，source 表示当前音源序号，part 是最近一次已开始播放的段号，切换瞬间可能不同，ms 和 position 是页面单调时间与播放位置毫秒。不会记录地址、请求 ID、请求体、头内容或身份信息。成功仍须退出码 0 和 D18_CLEAN_EXIT。

普通隐窗 `bash "$E/run.sh" --short` 已在补充进度与失败输出后复跑通过。四段直接成功，无媒体异常。计划断线期间 3 次监考 POST 被拒绝，重连后 2→3 次，复盘 1 份。实际用时 125.738 秒，听力、阅读延迟 0.152 和 2.699 秒。两轮通过的隐窗合计 10 份子进程报告齐全，非回环访问和微信调用 0。已释放窗口、进程、端口和临时目录。`node --test "$E/wire.test.cjs"` 共 5 项通过。本轮没有重跑可见窗口或 92 分钟正式场。
