> **D1.9 历史记录** · 对应交接提交 a2a491e97e72。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.9 · Mac 雅思听读模考恢复

[主审复验](MAIN_REVIEW.md) · [独立证据](MAIN_EVIDENCE.json) · [页面评估](UI_AUDIT.md) · [36 张合成场景截图对照](media/Sage-Path-D1.9.html)

本机隔离工作树 `/ORIGINAL_TREE/d1-9`，分支 `codex/sage-d19-recovery-20261221`，无上游，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`。本轮只涉及 Mac 学生端模考及其验收。未提交、推送、合并、打包、签名、部署或发布。只检出 HEAD 得不到这些文件。

## 复跑

本机已独立复制离线依赖并编译。只从本工作树根启动。各场串行运行。默认不会重写已有证据。不要在运行中改源码、重编译或重建清单。若已有另一场 Electron 正在运行，入口会因文件锁拒绝并发。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-9
R=docs/reviews/student-practice-w6-20261218/d1-9
B=/ORIGINAL_TREE/daily/.venv/bin
S=/ORIGINAL_TREE/d1-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
if [ ! -e desktop/node_modules ]; then cp -R "$S/desktop/node_modules" desktop/; fi
node desktop/node_modules/typescript/bin/tsc -p desktop/tsconfig.json
node --test desktop/test/*.test.cjs tests/test_practice_desktop_exam.js tests/test_practice_desktop_home.js tests/test_simulation_audio.js tests/test_exam_guard.js tests/test_exam_reading_restore.js tests/test_mock_exam_review_frames.js tests/test_mock_review_paper.js
"$B/ruff" check --no-cache "$R" api/desktop_exam.py services/desktop_exam{,_guard}.py tests/test_practice_desktop_exam_app.py
"$B/ruff" format --check --no-cache "$R" api/desktop_exam.py services/desktop_exam{,_guard}.py tests/test_practice_desktop_exam_app.py
bash -n "$R/run.sh"
for f in "$R"/*.cjs static/js/desktop_exam*.js static/js/desk.js; do node --check "$f"; done
git diff --check
git diff --cached --quiet
bash "$R/run.sh" --unit
bash "$R/run.sh" --online
bash "$R/run.sh" --crash
bash "$R/run.sh" --locked
bash "$R/run.sh" --deadline
bash "$R/run.sh" --long
"$B/python" -IB "$R/manifest.py"
```

- [run.sh](run.sh) 只接受上面的单场选项。Electron 可在选项后加 `--visual`，采集指定场景的合成界面，覆盖对应 [screens](screens) 文件。该参数对 online、crash、locked 分别检查常规流程、离线与锁定、锁定与到时。验收要求退出 0、`D19_PASS` 及 `D19_CLEAN_EXIT`，unit 则检查私有配置、unittest 状态和清理。脚本每场另建临时 HOME 和 profile，不会使用日常浏览器资料。
- 实施验收实际用 `"$B/python" -IBu "$R/record.py" online crash locked deadline long`。此命令依次调用上述五场并在前三场开启截图。每项可单独指定。只有通过报告、退出码、外层目录移除检查后，才覆盖对应 evidence 文件。屏幕尺寸按 Mac 窗口 1024×700、1280×840 验收，内容区实测 1024×668、1280×808。不会修改系统分辨率或系统音量。
- [manifest.py](manifest.py) 无参数只读验证，`"$B/python" -IB "$R/manifest.py" --write` 仅刷新两个生成索引。主审报告、视觉评估和证据已纳入清单。[完整清单](files.json) 只排除自身，[本轮增量](delta.json) 相对 147 项 D1.8 输入和 [inherited.json](inherited.json) 本身，排除两个生成索引。两份交接均在清单内。不要为主审文档变更刷新产品摘要。
- [pins.json](pins.json) 记录 17 个相对上阶段发生变化的代码和测试路径，以及编译结果和服务端私有导出的摘要。现版该文件 SHA-256 为 `9f5a74bd174e7ac8561f800e3227286c9315b65fc1d14d3b754a351726651e9a`。只有后续确需修改产品或测试时，先审阅范围、编译，再用 `"$B/python" -IB "$R/pin.py" --write` 更新并复验。验收约束见 [lab.py](lab.py)。本机需要继承清单中指明的 D1.8、D1.7 与 PWA 只读工具及依赖。不能用其他树的未提交结果替代当前树。

## 复现与处理

- 旧版只在页面会话中保存待送事件。进程消失后不会继承它们。服务端原来只在心跳时检查 60 秒缺口，恢复首包若先登记或处理其他操作，会把缺口抹掉。跨截止优先收卷会漏记此前实际发生的离开。原逻辑跑新增四项测试，缺口与跨截止两项错误，另两项旧接口拒绝新批量字段。扩大回归时临时副本最初缺 `scripts/create_exam_integrity_tables.py`，已只在隔离工具内补齐该测试依赖。
- [主进程](../../../../desktop/src/main/exam-journal.ts) 根据服务端确认的当前主文档、来源、用户、场次、科目确定私有记录。隔离 preload 仅在模考主文档响应固定信号，按白名单校验后原子替换。保留随机页面号、待送事件类型和时刻、未确认修改与交卷两个布尔标记。无答题内容、剪贴板正文、身份凭证或任意文件接口。每科上限 512 个事件及 64,000 字符，故障或超限阻止继续作答。进入阅读清上科，确认回执清本场，成功退登清专用记录，实验目录随整场清理。登录分区仍在内存，杀进程后必须重新认证。并未为一般页面启用本地持久登录。
- [监考逻辑](../../../../services/desktop_exam_guard.py) 复用原规则与教师操作。恢复先检查缺口，再处理离线队列。相同场次、科目、类型、客户端事件时刻去重。断网本身不计离开，满 2 秒的离开才计次。默认听读累计 3 次或 60 秒，听力只警告，阅读按原转换规则锁定，解锁后再次有效离开或再累计 30 秒重锁。补报时间按服务端开考和截止截断。若截止时仍处于隐藏，结束计量，不伪造返回。主审发现时钟跳动可导致开考前的时长被计入。测试中只开考 17 秒却上报 79 秒前隐藏、4 秒前返回，旧版会误锁。修复后约 13 秒。另验两端都落在开考前不计次，跨越整个 60 秒科目时精确锁定。原本在开考后立即构造数秒前离开的合成用例，改为先给本节留出对应时间。
- [桌面页](../../../../static/js/desktop_exam.js) 以服务器时间和截止点推算剩余时间，断线不加时。零秒立即冻结、关闭交卷弹窗，锁定页也转为联网待核对。锁定禁止保存和手动交卷，恢复后读取服务器草稿。未确认修改只在原页面内保留，重开不回写旧输入。待确认交卷只核对当前状态，不静默重发。收卷由截止后首次有效请求触发，写库时间可能晚于截止，答案仍限截止前服务器接收的草稿。听力从服务端时轴续播，过期音轨拒取，解码明显落后时停止并重新核验。
- [学习桌入口](../../../../static/js/desk.js) 只在桌面专属条件显示题名、当前阶段及操作。考前卡片按科目展示试音、承诺与规则。考中题区独立滚动，保留水印、禁用复制等保护，多选项分行并逐项读出题号、选项和文字。题组按钮提供按下状态，支持系统减少动态效果。回执先列两科概览，按科定位时同步移动焦点。

## 验收边界与界面

[控制器](check.py) 在本次私有目录内启动无焦点、静音的 Electron 45.8.2，保留隔离分区、沙箱和请求限制。[驱动](driver.cjs) 走学习桌真实入口、试听与登记、逐题输入、服务器确认、交卷与回执刷新。只使用 127.0.0.1 随机端口、临时 SQLite、自编 4×10 和 13+13+14 题及四段单声道 8 kHz 合成 WAV。服务进程只载入私有导出。拦截外呼，没有使用真实账号、登录材料、试卷或数据库。只对本控制器刚创建并确认独立进程组的 Electron 发送 SIGKILL，服务停启保留同一临时库和端口。自动清理检查覆盖子进程报告、端口、临时目录、外呼、额外窗口、下载目录和 profile 进程。

- `outages` 计自确认监听已关，至开始重启服务，单位为秒，实际不可用时间还包括重新就绪前的启动过程。`wallSeconds` 从首次拉起 Electron 前起算。`delay` 是写入提交时刻减服务器截止时刻，负值表示手动提前交卷。`network` 保留关键请求、计划断线期和失败请求的分类与毫秒时间，不包含路径、请求体、设备值、登录值。仅接受计划停服内发起并结束的指定同源 POST 拒绝连接或重置，以及已断言的锁定冲突。网络请求批量承载事件，按数据库事件核对计次。
- 听读各 60 秒，long 阅读 120 秒。crash 每段音频 10 秒，其余每段 4 秒。电子时钟、停服、杀进程和重开为实测，窗口离开及返回使用明确合成的 hide/minimize 和 restore/show 信号。没有切换用户应用或操作系统焦点。unit 另用隔离库时间模拟队列和阈值，含长离开、重复投递、计时边界、已提交重试与并发只判一次。
- [双尺寸检查](layout.cjs) 比较主要控件、题组和播放器的边界，考中外层无额外滚动。学习桌和整卷回执允许自然滚动。可直接查看[学习桌](screens/online/desk-1280.png)、[听力检查](screens/online/check-1024.png)、[阅读检查](screens/online/reading-check-1280.png)、[离线改答](screens/crash/offline-1024.png)、[重连锁定](screens/locked/locked-1280.png)、[锁定到时](screens/locked/expired-1024.png)及[成绩概览](screens/online/receipt-1024.png)。底栏实测下沿为 656 / 796 px，两种内容区都留出 12 px。回执两个按钮逐一核对焦点与滚动位置。
- 本轮不包含 92 分钟全时长复跑、原生应用切换、可见窗口、锁屏、系统休眠、硬断电、第二台设备、真实听感、压缩音源、真题题库、Windows 或生产验证。客户端只补已捕获的行为，无法由进程停机或心跳缺口推断本人离开。跨强退仅恢复服务器确认的答案，需要同一私有资料、原来源与账号重新认证。未做本机资料丢失、磁盘写满或离线队列超限的系统级破坏性测试。未复跑历史 D0 合成材料差异。
- 脚本和代码冻结后，Node 114 项全过，Python 私有回归 177 项中 172 通过、5 项按原声明缺失的桌面能力跳过。5 项涉及准入暂停、最低版本、分端列表、小程序能力和 QR。桌面模考 16 项包含在内。TypeScript 编译、Ruff、JS 和 shell 语法检查、Git 空白和暂存检查通过。

<details><summary>补充离线断言，检查学习桌分科状态、标题转义和无效场次</summary>

```bash
node - <<'JS'
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const desk = fs.readFileSync('static/js/desk.js','utf8');
const fn=desk.slice(desk.indexOf('      const schedules = mocks.filter'),desk.indexOf('      root.innerHTML = (schedules'));
const esc=desk.slice(desk.indexOf('  const html ='),desk.indexOf('  const icon ='));
const render=m=>vm.runInNewContext(esc+fn+'schedules',{mocks:[m], icon:()=>''});
for (const [desktop_exam,desktop_started,status,cta] of [
 ['listening',false,'听力 · 待检查','考前检查'],['listening',true,'听力 · 进行中','继续模考'],
 ['reading',false,'准备阅读','继续模考'],['reading',true,'阅读 · 进行中','继续模考'],['finished',true,'听读双科 · 已交卷','查看成绩']]){
 const s=render({id:4,exam_name:'Title <demo> "x"'.repeat(8),desktop_exam,desktop_started});
 assert(s.includes(status)&&s.includes(cta)&&s.includes('title="Title &lt;demo&gt; &quot;x&quot;'));
 assert(s.includes('href="/practice/desktop/exams/4"')&&!s.includes('<demo>'));
}
assert(!render({id:4}).includes('href='));
assert(!render({id:-1,desktop_exam:'finished'}));
console.log('D19_DESK_OK');
JS
```

</details>

## 最终实施证据

以下五场来自同一组 [编译与代码摘要](pins.json)，按顺序独立启动。每场都核对数据库中的 40 + 40 个答案、开科次数、原定时限、两科分数、收卷标志和整场唯一复盘。回执先核查两科再跳转到各科，刷新后再次核对 80 行。除 long 外均为听力 30 / 40、阅读 35 / 40。

| 模式与证据 | Electron 用时 | 监听关闭时长 | 核对结果 |
| --- | ---: | ---: | --- |
| [online](evidence-online.json) | 22.904 秒 | 无 | 全程回环在线。4 段媒体均成功 206，两科手动提交。 |
| [crash](evidence-crash.json) | 54.272 秒 | 5.923、3.832 秒 | 三次强杀，四次独立启动。听力从 Part 1 的 6.557 秒推进到 Part 2 的 0.904 秒，新进程只请求第 2、3、4 段。离线修改未覆盖原稿。离开 3 次、锁定 1 次。阅读重开两轮均拒绝保存，模拟授权解锁后保持原稿。 |
| [locked](evidence-locked.json) | 85.891 秒 | 3.049、44.563 秒 | 第三次离开在重连后触发锁定。解锁后无等待提示，第四次离开重锁，共拒写 2 次。锁定时断网至零秒，无无效按钮，阅读在截止后 6.295 秒确认收卷。 |
| [deadline](evidence-deadline.json) | 135.902 秒 | 47.122、62.526 秒 | 两科都在离线修改后跨截止，零秒答题区冻结并关闭交卷弹窗。补计各 1 次离开，仅收原稿，截止后 6.512、6.649 秒确认自动收卷。 |
| [long](evidence-long.json) | 88.565 秒 | 63.006 秒 | 阅读先保存 A，再断线改 B。原页重连在截止前收到 B 的保存确认，最终 34 / 40。心跳缺口 1，离开 0。 |

五场合计 24 份隔离子进程报告。无缺失、非回环尝试、微信调用、抢焦点或进程残留。所有 `D19_CLEAN_EXIT` 和最外层目录移除检查通过。实施记录与主审后续独立复跑分开保存。
