> **D1.10 历史记录** · 对应交接提交 b055c22c7198。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.10 · Mac 雅思听读模考与桌面视觉规范

[主审报告](MAIN_REVIEW.md) · [复测证据](MAIN_EVIDENCE.json) · [界面评估](UI_AUDIT.md) · [52 张新旧对照](media/Sage-Path-D1.10.html)

[桌面视觉规范 v1](VISUAL_SPEC.md) · [720 种返回顺序](FOREGROUND_CHECK.md) · [待授权物理复测](PHYSICAL_RETEST.md) · [文件清单](files.json) · [相对 D1.9 的增量](delta.json)

本机候选位于 `/ORIGINAL_TREE/d1-10`，分支 `codex/sage-d110-resume-20261221`，无上游，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`。仅检出该提交无法得到候选。未提交、推送、合并、部署、签名、打包或发布。

## 复跑

以下命令只从本树根执行。已离线复制依赖并独立编译，不使用 npm install。各场串行，检查 `lsof -F pc "$R/check.py"`，有锁时等待当前验收结束。运行中不要改源码、测试入口、编译产物或文件摘要。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-10
R=docs/reviews/student-practice-w6-20261218/d1-10
B=/ORIGINAL_TREE/daily/.venv/bin
S=/ORIGINAL_TREE/d1-9
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
if [ ! -e desktop/node_modules ]; then cp -R "$S/desktop/node_modules" desktop/; fi
node desktop/node_modules/typescript/bin/tsc -p desktop/tsconfig.json
node --test desktop/test/*.test.cjs "$R"/lifecycle.test.cjs tests/test_practice_desktop_*.js tests/test_simulation_audio.js tests/test_exam_guard.js tests/test_exam_reading_restore.js tests/test_mock_exam_review_frames.js tests/test_mock_review_paper.js tests/test_practice_{reading,listening,review}_v2.js tests/test_word_study_v2.js
node --test tests/test_practice_listening_review_v2.js tests/test_review_{pairs,words,listening,reading}.js
"$B/ruff" check --no-cache "$R" services/desktop_{reading,listening}_template.py
"$B/ruff" format --check --no-cache "$R" services/desktop_{reading,listening}_template.py
bash -n "$R/run.sh"
for f in "$R"/*.cjs static/js/{desktop_exam,desktop_exam_guard,paper,simulation_audio}.js tests/test_simulation_audio.js; do node --check "$f"; done
git diff --check
git diff --cached --quiet
bash "$R/run.sh" --unit
bash "$R/run.sh" --reading
bash "$R/run.sh" --listening
bash "$R/run.sh" --words
bash "$R/run.sh" --online
bash "$R/run.sh" --wake
bash "$R/run.sh" --cutoff
"$B/python" -IB "$R/manifest.py"
```

- 单测检查 PRIVATE_CONFIG_OK、OK 和退出 0。Electron 检查 D110_PASS、D110_CLEAN_EXIT 和退出 0。默认不覆盖证据。--reading、--listening 和 --words 默认检查双尺寸，--visual 另存截图。模考 --visual 才启用布局测量与截图。需要重建本轮证据时使用 `"$B/python" -IBu "$R/record.py" reading listening words cutoff` 和 `"$B/python" -IBu "$R/record.py" online wake`。这些命令会覆盖相应场次的合成图片与匿名证据。附加回归入口保留 --crash、--locked、--deadline、--long。
- [继承清单](inherited.json) SHA-256 为 `1acc4ea40c88a560b511cced4a0d165764d3aa5ec87c8e03b6051496a2b511d2`，源树 149 项逐份校验。初始编译和私有导出摘要均与 D1.9 相同。当前 [pins.json](pins.json) SHA-256 为 `1233558a74ffaf86a74408b48fb501adabbbcab96a7efa5dfd052e5bcf5736b6`，列明 14 项产品与测试变更、独立编译和 466 项私有导出。只有产品或测试实际变更后，经审阅、编译再用 `"$B/python" -IB "$R/pin.py" --write` 重建并重跑。新增主审文档和证据只需执行 `"$B/python" -IB "$R/manifest.py" --write` 再去掉 --write 校验。files.json 只排除自身，delta.json 排除两个生成索引。
- [lab.py](lab.py) 读取已校验的 D1.9、D1.8、D1.7 索引和 PWA 隔离工具及五项界面资源。检查候选及其摘要后仅导出白名单代码和界面文件。子进程加载临时副本，所有业务树 app.py 均不在原地导入。只使用 127.0.0.1 随机端口、临时 SQLite、合成学生和自编题目、合成 WAV。每场单独分配 HOME、浏览资料和运行目录。服务端拦截外呼。隐窗不显示、不接管用户焦点，沙箱开启，静音，无系统输入或用户桌面捕获。

## 改动和证据边界

- [主进程](../../../../desktop/src/main/exam.ts) 把失焦、隐藏、最小化、锁屏、休眠分别记录。返回顺序任意，仍未解除的信号继续有效。仅在考试中抽样可见性和可聚焦窗口的真实焦点。窗口或 WebContents 销毁后移除电源监听器。进程间只传固定状态与事件时刻。[preload](../../../../desktop/src/main/preload.ts) 只处理考试主文档，不暴露通用 IPC。
- [页面监考](../../../../static/js/desktop_exam_guard.js) 合并文档可见性，首次离开送 blur 和 hidden，最后一次返回只送一个 visible。进程迟滞超过 4 秒或墙钟与单调时钟相差超过 1.2 秒只触发核验。迟滞、心跳缺口、断网或单独收到唤醒本身不计离开。听力仅警告，阅读在结算满 2 秒的离开时按两科累计 3 次或 60 秒判断锁定，转科和心跳不会自行触发。使用既有服务端规则、设备绑定、拒写和收卷事务。
- [模考页面](../../../../static/js/desktop_exam.js) 普通切走时听力时轴继续。休眠、锁屏、时钟异常及返回核验会关闭交卷框，阻止输入、保存与手动提交，销毁旧播放。等待带服务器时间、开考、截止、锁定和草稿的恢复响应。期间再次离开或休眠会作废在途结果，已交卷回执仍以服务端为准。原页未确认输入在截止前核验成功且未锁时保留。锁定后恢复以服务器草稿为准。计时不加时，过期在首个有效请求上收卷。断线中本机无法得知服务器是否已收卷。
- [播放列表](../../../../static/js/simulation_audio.js) 销毁后忽略元数据、播放成功、失败及自动恢复的晚到回调。原版新增的 5 个竞态用例全失败，现均通过。普通网页调用方未传新钩子，沿用原偏移量和正常播放行为。桌面按服务器时轴算分段，在元数据就绪后重新检查段号和偏移，跨过时段则放弃旧内容。已结束不从头播放。
- [视觉规范](VISUAL_SPEC.md) 提供基础、语义和组件三层变量、配色对比度、文字和状态约定。共享 CSS 仅由专属页面载入。桌面复盘为筛选项补充按下状态和重绘后焦点，网站现有分支保留。练习显示本机保存，模考显示服务器确认。普通题页和词汇的判分、提交流程及网页渠道开关未改。
- [控制器](check.py) 与 [驱动](driver.cjs) 走真实编译的 Electron、学习桌、设备检查、按题输入、提交及回执刷新。使用 4×10 和 13+13+14 题。每场核对原定时限、服务端 40+40 个答案、开科次数、计次、锁定、提交方式、回执两次读取和数据库唯一复盘。复盘属性不以仅有 UI 文案判定。
- [场景输入](lifecycle.cjs) 由本测试 Electron 的 powerMonitor 和窗口发出受控事件。为避免触发 Electron 自身的应用前台广播，focus 只调用本次窗口新增的生产监听器和记录监听器，其余窗口与电源信号使用事件发射器。只对本次隐窗经 app.getAppMetrics 确认的沙箱渲染进程发送 SIGSTOP / SIGCONT。延迟一次真实 resume 的响应交付用于测试第二次休眠。网络故障只停止本次临时服务。证据中的 native=false 表示未触发物理切换。客户端播放位置是媒体时钟，不代表真人听感。
- 未操作实际锁屏、休眠、系统快捷键、电源、网络或音量。没有运行 92 分钟、真题、生产、其他设备、Windows、iPad、完整读屏或真实物理切换。系统未送达的事件不能由监考逻辑推断。进程停机或磁盘损坏时不保证补齐未捕获的事件，未确认草稿不会跨进程持久化。详见[待授权复测](PHYSICAL_RETEST.md)。

## 回归和排错记录

- Python 隔离回归 243 项中通过 238 项，跳过 5 项原有能力声明。跳过项涉及准入暂停、最低版本、分端列表、小程序能力和二维码。覆盖桌面听读、词汇、模考与普通网页、PWA、小程序渠道隔离。额外 [boundaries.py](boundaries.py) 核对 1.999 秒与 2 秒、听力三次与阅读转科、两次累计到 60 秒、重复补报、未返回或锁定拒写，以及普通网页模板无桌面主题。只在临时导出中运行。
- Node 两组分别通过 165 项、33 项。另用[顺序穷举](FOREGROUND_CHECK.md) 验证 720 种返回排列。离线编译、Ruff 检查及格式、脚本语法、空白与空暂存区均通过。
- 初测直接向窗口发出 focus 会触发 Electron 应用自身的窗口焦点广播，触及验收退出保护。随后限定在新注册监听器内模拟，未将窗口置前。延迟响应的初版测试返回不可结构化克隆的函数，改为只返回空值。学习桌初次把含滚动条的窗口宽度与文档滚动宽度比较，出现 -15 px，改为对照文档可用宽度。复盘焦点重绘后最初只有 DOM 焦点，隐窗未显示外框，随后为键盘重绘恢复增加可见标记，失焦即移除。
- 首次跨截止场两次长离开合计超过 60 秒。旧验收只预期两次离开，漏掉阅读截止时应产生的锁定，断言失败。现要求锁定恰好一次、时间等于阅读截止、先锁后交、逐科离开不超过对应时段、累计与两科之和误差小于 2 毫秒。对照主进程送出信号到服务端截止的间隔，每科误差限 750 毫秒，含请求传输与调度。服务端策略保持原样。
- 证据字段 wallSeconds 在模考场从首次拉起 Electron 开始，练习场仅统计登录后页面操作。outages 为确认关闭至开始重启的秒数，不含服务重新就绪过程。delay 为写入时刻减截止时刻，负值表示提前交卷。network 只保留类别、状态、计划内故障和相对时间。所有时间均为本机实测，复跑允许正常调度差异。

## 已核验证据

| 场景 | 核验结果 |
| --- | --- |
| [阅读练习](evidence-reading.json) | 输入、保存、交卷，1 / 2。切换全部与错题，恢复筛选焦点，进入精读。 |
| [听力练习](evidence-listening.json) | 播放、暂停、填空、多选、提交，3 / 4。切换筛选，打开自主对照。 |
| [单词](evidence-words.json) | 到期复习、选错、反馈、改正、新词、下一词。 |
| [双科离线跨截止](evidence-cutoff.json) | 132.469 秒。两次停服 44.973 / 60.896 秒。两科均在离线改答后打开交卷框并模拟锁屏与休眠，跨截止才恢复。计入 42.403 / 58.223 秒，累计 100.626 秒。对照各科信号至截止 42.493 / 58.346 秒。阅读在截止时锁定一次，未补造返回。手动请求 0，听读分别在截止后 4.726 / 4.871 秒按原草稿入库，成绩 30 / 40 与 35 / 40，复盘 1 份。 |
| [全程在线](evidence-online.json) | 25.370 秒。听力四段、两科手动交卷，未计离开。听读分别 30 / 40、35 / 40。回执 80 行，重载后仍为一份复盘。 |
| [重叠信号和唤醒](evidence-wake.json) | 42.446 秒。断线 8.510 秒，渲染进程暂停 7.1 秒。听力从第 1 段 0.743 秒推进到第 2 段 4.784 秒，剩余 60 → 49 秒。延迟的旧核验回复不能解除第二次休眠保护。五对隐藏和返回中，短切换不计，四次有效时长分别为 7.571、2.354、2.355、2.406 秒。听力 3 次只警告，阅读无信号暂停 4.5 秒不误锁，下一次有效离开才锁。锁定写入被拒，模拟监考解锁后按原稿完成。 |

## 一致性和清理

六份证据的 worktreeDigest 都是 `5f5fa913cb6a6e0d9d79c2ffa91b5b4626d544cdd95e4d86f31339f35523b1a0`，desktopPatch 与当前 pins.json 一致。合计 20 份服务侧子进程报告，无缺失、非回环尝试或微信调用。逐场检查临时服务端口、私有目录、应用进程、下载目录和外层删除。场景结束关闭本轮启动的服务，未操作其他验收进程。保留 [38 张合成截图](screens) 及六份匿名报告。模考和练习默认窗口 1024×700、1280×840，实测内容区高 668 和 808 px，作答时底栏下沿 656 和 796 px，均留 12 px。模考回执和学习桌允许自然滚动。练习与单词六组双尺寸主操作及三组细节画面均完成测量。

实施记录单独保留。D1.9 原有额外场次未计入本轮六场结论，主审独立复测说明与证据见本页顶部。下列命令核对实施记录和临时目录清理标记。

```bash
"$B/python" -IB - "$R" <<'PY'
import json, sys
from pathlib import Path
d=Path(sys.argv[1])
p=json.loads((d/"pins.json").read_bytes())
total=0
for mode in ("reading","listening","words","cutoff","online","wake"):
    e=json.loads((d/f"evidence-{mode}.json").read_bytes())
    assert e["worktreeDigest"]==p["export"] and e["desktopPatch"]==p["changes"]
    l=e["cleanup"]["lab"]
    assert l["temp_root_removed"] and l["ports_closed"] and not l["leftover_processes"]
    assert e["removed"] and l["ok"] and not any(l[k] for k in ("non_loopback_attempts","children_with_missing_report","wechat_mock_calls","wechat_token_requests"))
    total+=l["children"]
    if "clients" in e:
        assert e["reviews"]==1 and e["clients"][-1]["receipt"]["count"]==80
assert total==20
print("D110_SIX_OK",total)
PY
```
