# PWA-1.2 · Claude 验收工具补修任务书

**PWA-1.1 暂缓签收。** 完成两处验收工具补修，把已独立验证的学生成绩与模考刷新场景纳入正式回归。先复现、再写失败测试、再修复。不要开始 PWA-2、界面设计、Electron、试点或上线。

## 1. 交接与边界

先读 [Codex 独立复验](RECHECK.md)、[脱敏结果](OBSERVATIONS.json) 和 [PWA-1.1 交付报告](../PWA_1_1_REPORT.md) 第 13 节。沿用[上轮任务书](../codex-review/CLAUDE_PWA_1_1_TASK.md)的隔离及兼容性标准。本轮的分支、命令与改动范围以本文件为准。历史交接中“待 Codex 验收”早于本次复验。

在有完整 Git 历史、无本机数据的专用副本中，先按项目要求读 `AGENTS.md`、`CLAUDE.md`、`docs/CODEX_HANDOFF.md` 和 `docs/WORKLOG.md`。用负责人转发的完整交接 SHA 设置 `EXPECTED_HEAD`。命令均从仓库根目录运行。

```bash
git status --short --branch
git log -5 --oneline
test -z "$(git status --porcelain --untracked-files=all)" || exit 1
BR=codex/pwa-1-2-handoff-20261219
git fetch --no-tags origin "refs/heads/$BR:refs/remotes/origin/$BR" || exit 1
H=$(git rev-parse "refs/remotes/origin/$BR") || exit 1
test "$H" = "${EXPECTED_HEAD:?use the full SHA sent by the owner}" || exit 1
BASE=eb746972b5ec7f23b44697f13b073f6e8e61b794
FIX11=17f419aff5fbd1484ead42f5dd9397d44a0e333c
test "$(git rev-parse "$H^")" = "$BASE" || exit 1
test "$(git rev-parse "$BASE^")" = "$FIX11" || exit 1
git diff --name-status "$BASE" "$H"
git diff --check "$BASE" "$H" || exit 1
```

确认只有本目录九个新增文件。首次开工执行 `git switch --no-track -c claude/pwa-1-2-fixes "$H"`，核对 HEAD 后重读项目指引。已有工作时先核对进度，保留改动，不重置、不强推。保持本交接分支和九份原件不变。

- 仅改 `docs/reviews/student-practice-pwa1-20261219/` 的验收工具、正式回归和脱敏报告，按项目要求更新本地交接与日志。本轮无产品代码改动授权。禁止改动网页、学习桌脚本、后端、小程序、数据模型、权限、评分、监考、依赖、CI 或部署配置。
- Git 取交接材料与测试分开。测试只用仓库外临时目录、独立浏览器、合成账号和材料、模拟微信、临时 SQLite、回环服务。禁止连接生产或真实站点、读取真实配置或业务库、操作日用浏览器和系统设置。不要安装或分发应用。只回收本轮创建的进程、目录和端口。
- 若发现必须改业务代码才能解决的问题，保留失败测试并报告。不能放宽原断言、跳掉失败用例、改预期数据、重试到偶然通过、隐瞒清理失败或把待验算作通过。

## 2. 在交接提交上先复现

`17f419af` 是原修复版，`eb746972` 只补文档，本交接又只加九份资料。无需退回旧分支。先在干净的交接 HEAD 运行。设置外部 Python 3.13 解释器绝对路径 `P`、仓库外含 Playwright 的 node_modules 路径 `PW` 及配套浏览器缓存目录 `PB`。配置临时 HOME 与 TMPDIR，勿继承个人配置。Mac 如需本机 Chrome，在下列 env 中增加 `PRACTICE_BROWSER_CHANNEL=chrome`。所有输出目录每次重新创建。

```bash
N=docs/reviews/student-practice-pwa1-20261219
D="$PWD/$N/codex-recheck-17f419af"
R="$PWD/$N/codex-review"
test "$(git rev-parse HEAD)" = "$H" || exit 1
umask 077
T=$(mktemp -d) || exit 1
mkdir "$T/home" "$T/tmp" || exit 1
pwa12_run() {
  env -i PATH="$PATH" HOME="$T/home" TMPDIR="$T/tmp" \
    PRACTICE_PYTHON="${P:?}" NODE_PATH="${PW:?}" PLAYWRIGHT_BROWSERS_PATH="${PB:?}" \
    PYTHONDONTWRITEBYTECODE=1 LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 "$@"
}
git status --short --ignored -uall > "$T/before"
pwa12_run "$P" -B "$N/pwa1.py" selfcheck --out "$T/iso" || exit 1
```

隔离自检在本机为 26/26。遇到真实外呼、进程残留、端口未关闭、误写仓库或无法确认隔离，立即暂停依赖步骤，保存脱敏证据并先处理隔离问题。下表按行串行执行。逐条记录返回码与关键观测，三条预期失败需核实具体原因。

| 原件及命令 | 复验基线 |
|---|---|
| [启动中断](interrupt_start.py) · `pwa12_run "$P" -B "$D/interrupt_start.py"` | 退出 1。已观测 starting，未 READY。进程 1、状态文件 0、缺报告 1。端口关闭，残留进程 0 |
| [等待时停止](stop_timing.py) · `pwa12_run "$P" -B "$D/stop_timing.py"` | 退出 1。对照正常，干预组确实进入等待后超时，子进程已回收 |
| [预检](check_preflight.py) · `pwa12_run "$P" -B "$D/check_preflight.py"` | 退出 1。配置为 JSON null 时两模式无摘要，内层非对象抛错，Python 依赖检查继承虚构路径 |
| [就绪后停止](repeat_stop.py) · `pwa12_run "$P" -B "$D/repeat_stop.py" "$T/drills" 6` | 退出 0，正常停止 6/6 |
| [成绩与刷新](browser_extra.py) · `pwa12_run "$P" -B "$D/browser_extra.py" "$T/more-chromium" chromium` | 退出 0，S3、S8、S9、S10、S11、S12 各通过。WebKit 可用时另以 `"$T/more-webkit" webkit` 重跑 |
| [模考后重试](retry_after_exam.py) · `pwa12_run "$P" -B "$D/retry_after_exam.py" "$T/after-exam"` | 退出 0，S8、X1、X2 通过。首次、挂起时、重试后复盘数均为 1，登出后未显示旧任务 |

结束时用 `git status --short --ignored -uall | cmp - "$T/before"` 验证未改源树。未复现时记录实际输出、平台和触发点，补可控实验。环境缺失单列，不能以导入错误或未命中触发点替代复现。

## 3. A 项 · 中断与清理一致

定位从 `pwa1_serve.py` 的启动、切换和 finally，`pwa1_env.py` 的 Server.start、_discard、stop、报告收集，以及 `pwa1_child.py` 的停止回调入手。区分启动未就绪就强制结束、等待时重复获取同一把锁、最终清理前写入退出码这三条路径。首次工作树失败没有栈，不能用受控实验倒推唯一根因，也不能预判为上一轮的非主线程问题。

| 阶段 | 正式回归必须证明 |
|---|---|
| 准备、starting 至 READY | 对已经进入 starting 且未 READY 的实例定点发 Ctrl-C。正常取消时子进程完成报告，进程与 status.json 均为 0，状态 stopped，缺报告数 0，清理 ok。另覆盖准备期取消与切换中止，未创建子进程时不虚构报告 |
| READY 后 | 原有 6 次正常退出继续通过。每次单独核对送达、退出、报告与残留。不能只看最后一次 |
| 信号恰逢等待 | 保留对照组和定点干预组，证明命中等待、信号已送达、按时退出且无锁等待。回调避免阻塞和重入。原 `stop_timing.py` 依赖 0.5 秒的 Condition.wait，若新实现没有命中，退出 0 也无效。补同等强度的确定性测试 |
| 真失联、超时、强制结束 | 温和停止有上限，必要时只回收本轮进程。确有缺报告、清理不可证时，最终状态与实际退出码一致并为非零，明确原因。保留原强杀演练预期缺报告的断言，不能删掉检测。已退出且无法写最终文件的监督进程由外层演练记录真实结果 |

使用单调时钟约束准备、启动、切换和停止。保留迟到 READY、静默子进程、端口占用、监督进程退出、自检失败阻止后续业务检查。每次验证端口、子进程、临时文件及浏览器目录、源树和外呼。不能将另一个测试的目录当作自己可清理的资源。

## 4. B 项 · 预检与子进程配置隔离

已复现的路径是 `pwa1_check.preflight_env()` 的 Python 依赖检查。普通 `step_env()` 已剔除配置变量。`pwa1_selfcheck.py` 的环境复制是另一个待核实入口。用虚构路径和模拟子进程检查实际传参，不使用真实配置。现有 `pwa1_https.preflight()` 已处理部分解析错误，下面区分回归保护和新故障。

- 在入口明确配置归属。只有专用预检可读取 `PRACTICE_PWA1_HTTPS_CONFIG`。核对 Git、依赖探针、Node、子步骤、自检直接启动的进程、临时应用和浏览器。普通进程不得收到配置变量或 `PRACTICE_PWA1_HTTPS_RESULT`。仅 `--ref` 的专用内层允许接收必要的脱敏判定，用后不向下传递。检查日志、摘要和错误中没有输入路径、配置内容或凭据。
- 配置读取、根对象和字段类型、专用内层结果分别测试。先做类型判断。无配置为 pending。配置已指定但路径不存在、读失败、解码失败、非法 JSON、`null`、数字、布尔、数组、字符串、空对象、缺字段或字段类型错误，均需明确 blocked。内层交接无效也要 blocked。读失败可用受控模拟，不能依赖权限位对所有环境都有效。保留正确合成配置、证书校验和错误站点拒绝的原用例。
- 两种模式判定一致。环境其余项合格时，错误配置有 `https_site=blocked`、可解析的 `summary.json`、清理记录及退出 2。按提交模式同时检查 `ref-run/summary.json` 和外层 `ref_summary.json`。保留真实测试失败及清理失败判定。正确配置只表示预检就绪，设备仍待验。
- `check_preflight.py` 的调试跳步本身可能使内层退出 2，必须读到对应步骤和清理证据。外层补测成功应退出 0。禁止拿这个返回码代替完整检查。

## 5. C 项 · 纳入正式浏览器回归

将 [browser_extra.py](browser_extra.py) 的断言落入正式驱动 `pwa1_browser.cjs`，让两种完整模式实际执行。保留既有 64 个场景及所有原断言。下列是测试补强，不改变学生、教师或小程序行为。

1. **S3、S9–S12 的学生成绩。** 在 crossCheck 独立读取学生返回的 `detail.body.task[kind + '_test_result']`，核对任务 ID、状态、`correct_count`、`total_count`、`attempt_count` 和有序 `wrong_numbers`，对照临时库、尝试明细和已知作答。保留教师接口的独立断言。阅读主动重做为两次。听力第 2 段空卷刷新后仍一次、0/10、错题 11–20，非空卷 3/10、错题 14–20。用仅改学生侧字段的反例证明教师正确时仍能检出学生成绩或错题顺序错误。
2. **S8 模考阅读中刷新。** 在填写第 6、7、9 题并模拟暂离恢复后、点击退出章节前真正执行页面 reload。等待输入框恢复，验证同一会话与路径、答案逐项保留、倒计时为正且不重置、记录数量不增加。随后继续原来的主动退出、返回、交卷、成绩和监考检查。听力 4/40、阅读 2/40、模拟暂离 1 次。反例至少能检出答案丢失或计时重置。不要把模拟暂离称为真机通过。
3. **保留重试补测。** 复跑 [retry_after_exam.py](retry_after_exam.py) 的 S8、X1、X2。合成已交卷场景需保持成绩与答案不变，复盘不重复创建。登出后重试不显示旧任务，记录实际返回登录耗时。只验证，勿新增产品修改。

原两份浏览器补测依赖字符串锚点，正式纳入后可能重复声明变量或找不到锚点。保留原件作修前证据，修后直接用正式断言和反例证明覆盖。必要时另提供等价适配并逐项说明，不能因脚本失配而省略测试。

## 6. 验收顺序与交付

**提交前。** 先保留修前失败证据。补单测，证明旧逻辑失败、新逻辑通过。重新隔离自检后按下列命令逐条执行，完整检查不跳步。工作树改变后重新保存运行前状态，输出用新目录。服务和浏览器串行运行。若云端缺 WebKit，保留 `--require-webkit` 的真实结果，完成能跑的部分，交 Codex 在 Mac 复验。

```bash
git status --short --ignored -uall > "$T/fixed-before"
pwa12_run "$P" -B "$N/pwa1.py" selfcheck --out "$T/fixed-iso" || exit 1
pwa12_run "$P" -B "$D/interrupt_start.py"
pwa12_run "$P" -B "$D/repeat_stop.py" "$T/fixed-drills" 6
pwa12_run "$P" -B "$D/stop_timing.py"
pwa12_run "$P" -B "$R/runner_checks.py"
pwa12_run "$P" -B "$R/verify.py" contract
pwa12_run "$P" -B "$R/verify.py" "$T/fixed-extra"
pwa12_run "$P" -B "$D/retry_after_exam.py" "$T/fixed-retry"
pwa12_run "$P" -B "$N/pwa1.py" check --worktree --require-webkit --out "$T/fixed-work"
pwa12_run "$P" -B "$N/pwa1_compare.py" --base 201afbddf70830db723d3e692eb73e0c5bab7ff7 --worktree --out "$T/vs201-work"
git status --short --ignored -uall | cmp - "$T/fixed-before"
git diff --check
```

另跑本轮新增的信号、预检、学生结果及刷新反例，列出实际命令。修前和修后都保留失败次数。原有 D0、C1、服务端、Node、比较器反例与弱网恢复不得回退。历史主线对照保留既有解释清单，`2f3b106e` 和 `201afbdd` 对照在 F0、F5 均应无新增差异。

**先交报告，等待授权。** 在 `$N/PWA_1_2_REPORT.md` 写明复现、根因、改动文件、测试编号、断言与反例、退出码、平台、耗时、清理证据、未测项和下一步。同步本地交接和工作日志。只把脱敏结果交负责人审阅，不附原始日志、数据库、配置或账号。未获负责人另行授权前，不执行 Git 提交或推送。

**获得提交授权后。** 两个预检脚本都要求干净工作树，`--ref` 使用已提交内容。提交前先用工作树等价测试证明修复，报告按提交复验待办。获准提交后，指定实际修复 SHA，在干净副本中保留交接提交号 H，重新设置上文临时目录及函数（勿对修复版重复执行交接 HEAD 校验），串行执行以下检查。之后的纯文档提交与修复 SHA 分列。推送仍须明确授权。

```bash
FIX=$(git rev-parse HEAD)
test -z "$(git status --porcelain --untracked-files=all)" || exit 1
git diff --name-status "$H" "$FIX"
git diff --check "$H" "$FIX" || exit 1
git status --short --ignored -uall > "$T/committed-before"
pwa12_run "$P" -B "$N/pwa1.py" selfcheck --out "$T/committed-iso" || exit 1
pwa12_run "$P" -B "$D/check_preflight.py"
pwa12_run "$P" -B "$R/config_modes.py"
pwa12_run "$P" -B "$N/pwa1.py" check --worktree --require-webkit --out "$T/committed-work"
pwa12_run "$P" -B "$N/pwa1.py" check --ref "$FIX" --require-webkit --out "$T/committed-ref"
pwa12_run "$P" -B "$N/pwa1_compare.py" --base 201afbddf70830db723d3e692eb73e0c5bab7ff7 --candidate "$FIX" --out "$T/vs201-ref"
git status --short --ignored -uall | cmp - "$T/committed-before"
```

没有实测的 HTTPS 站、微信、Mac 系统安装、Windows、iPad 仍列待验。提交或 CI 成功均不能替代 Codex 独立复验。完成后停在 PWA-1.2，不合并 main、不部署、不上传或发布小程序、不进入 PWA-2。
