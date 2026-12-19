# PWA-1.1 · Claude 补修任务书

只处理本轮六项。先读[独立验收报告](ACCEPTANCE.md)，保留[原方案](../PWA_1_PLAN.md)和[原任务书](../CLAUDE_TASK.md)的隔离约束。下文取代原任务书的开工命令。不要切回原计划提交，也不要开始 PWA-2、UI 设计、Electron 或真实设备试点。

## 1. 从完整交接分支开工

在干净、保留完整历史的专用开发副本中执行。先读 `AGENTS.md`、`CLAUDE.md`、`docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`。旧交接里的 Claude 自测结论早于这份独立验收。已有同名修复分支时先查进度，保留原工作，不重置或强推。

```bash
git status --short --branch
git log -5 --oneline
test -z "$(git status --porcelain --untracked-files=all)" || exit 1
git fetch --no-tags origin refs/heads/codex/student-practice-pwa1-1-20261219:refs/remotes/origin/codex/student-practice-pwa1-1-20261219 || exit 1
HANDOFF=origin/codex/student-practice-pwa1-1-20261219
BASE=201afbddf70830db723d3e692eb73e0c5bab7ff7
test "$(git rev-parse "$HANDOFF^")" = "$BASE" || exit 1
git cat-file -e '675e9426c49f2f2b516bb318fe3e71e6387eb61a^{commit}' || exit 1
git cat-file -e '2f3b106eafc90452ce3c8c8827a75ff6a99d3e11^{commit}' || exit 1
git rev-parse "$HANDOFF"
git diff --name-status "$BASE" "$HANDOFF"
```

核对负责人转发的交接 SHA，差异仅限本目录 7 个文件。确认后首次执行 `git switch --no-track -c claude/pwa-1-1-fixes "$HANDOFF"`，复查上述四份项目说明和实际 Git 状态。交接分支保留作审阅依据。

## 2. 不影响现有用户

- 只用本轮临时服务、独立临时目录、空白浏览器配置、合成账号和材料、临时 SQLite、模拟微信。只准回环业务流量，阻断外部请求，先跑隔离自检。禁止从日用目录直接启动应用、读取生产数据或复制业务库。不改正式开关、名单、域名、证书信任、权限或系统设置。不操作用户的真实账号、浏览器和桌面。
- 第 1、3、4、5、6 项限于测试、运行器及文档。第 2 项允许仅为合格学生的 `/practice/app/` 首屏只读加载做最小修复。以服务器已渲染的 `body[data-app-window]` 和精确路径同时判断，不能凭 User-Agent 或仅靠显示模式。普通 `/practice` 也会加载共用脚本，必须保留原行为。
- 不改 `app.py`、`api/miniprogram.py`、`miniprogram/`、鉴权及任务归属、模型或迁移、生产依赖、评分或监考规则、部署工作流。禁止后台补交、离线队列、强制刷新试卷和注册 Service Worker。若修复会改变普通网页或小程序契约，保留失败测试并说明最小改动建议，继续其余独立项。
- 不合并主线、不部署、不发版。本次交接授权只覆盖 Codex 的资料分支。修复代码的提交、推送按负责人另行授权执行。

## 3. 六项交付标准

| 编号 | 必做修改 | 必须核实的行为 |
|---|---|---|
| 1 · 隔离与限时 | `pwa1_check.py` 自检失败、超时或无法确认隔离时中止依赖步骤，保留清理与非零结论。`pwa1_env.py` 启动等待必须可中断，核实 READY 时限。限制 `serve`、切换和子进程存活期。自检最终 JSON 包含证据检查 | 模拟自检失败时 D0 和后续服务均未启动。50 毫秒限时拒绝 500 毫秒的迟到 READY，另测静默无输出、正常就绪、中断和清理。不得杀占用端口的其他进程。终端与 JSON 项数相同 |
| 2 · 首屏挂起 | 仅对安装入口首屏的只读请求设置有限等待和可见的“重试”。保留原慢加载提示，避免多个并发重试、过期响应覆盖或换号后显示旧数据 | 首次任务请求一直挂起，触发 online 且清单 HEAD 200，仍应在观察期内提供主动恢复。按一次重试成功，连点不重复，旧响应最后到也不能覆盖。原 5.2 秒慢成功仍只请求一次。另验 503、换号、非试点网页、草稿、音频和模考。30 秒为复现窗口，记录实际恢复用时 |
| 3 · 两处误报 | 固定 Node 测试报告格式或兼容 Node 22/25，保留总数、错误与跳过断言。I3 按平台核对安装说明，Mac Safari 核对“文件 → 添加到程序坞”，保留无安装按钮、关闭及开作业检查 | Node 60 项全通过应认可，少跑、失败、跳过或缺日志必须报错。增加给错平台文案的反例。无 Mac 时可做模拟单测，单列缺少的 Mac WebKit 复验 |
| 4 · 兼容比较 | 保留空容器类型、缺失、空值、键、列表长度和顺序。URL 保留来源、片段和实际业务参数，只归一化已知测试来源与随机量。旧链接逐步核对实际 Location，拦截越界地址 | 缺空列表、列表变对象、删非空列表、丢 `#install`、相同路径换来源均应检出。增加同义对照并验证比较器定位到具体差异。新增结构检查不能靠排除整段字段通过 |
| 5 · 学习流程 | 将 CX1–3 纳入正式浏览器回归。L5/L6 核对听读链接登录、错账号拒绝、各角色材料权限。S1/S2 通过真实点击验证题段和返回页签，S7 找不到词汇先点“查看全部”。S8 实际答题、暂离恢复、计时、交卷、已知结果和监考记录。S9 按任务解析结构化结果 | 听力第 2 段核对含组合题的全部 10 题，空卷刷新仅一次，学生完成、教师 0/10、错题 11–20 顺序正确。另测非空作答。入口缺失、误回首页、分数 1 与 10 混淆均要报错。禁止用硬编码直达、仅 HTTP 200 或空卷接口代替真实学习流程 |
| 6 · HTTPS 预检 | 让 `--worktree` 和 `--ref` 的配置判定相同。配置仅供专用预检使用，不传入应用、证据或普通子进程 | 未提供配置均 pending，空对象等错误配置均 blocked，正确合成配置只表示预检就绪。禁用不安全回退，不连接真实站点。两种模式都核实拒绝原因及清理结果 |

## 4. 复现与验收

先在干净交接提交复现，保留每条退出码和实际命中项。`P` 为具有项目依赖的 Python 3.13 绝对路径，`PW` 为仓库外含 Playwright 的 node_modules，`PB` 为匹配的浏览器缓存目录。下列函数默认使用配套 Chromium。如用本机已安装的 Chrome，在 env 中为测试子进程指定 `PRACTICE_BROWSER_CHANNEL=chrome`。输出在仓库外，每次新建。依赖缺失标明环境阻塞。

```bash
N=docs/reviews/student-practice-pwa1-20261219
R="$PWD/$N/codex-review"
T=$(mktemp -d)
mkdir "$T/home" "$T/tmp"
pwa11_run() {
  env -i PATH="$PATH" HOME="$T/home" TMPDIR="$T/tmp" \
    PRACTICE_PYTHON="${P:?}" NODE_PATH="${PW:?}" PLAYWRIGHT_BROWSERS_PATH="${PB:?}" \
    PYTHONDONTWRITEBYTECODE=1 LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 "$@"
}
git status --short --ignored > "$T/before"
pwa11_run "$P" -B "$N/pwa1.py" selfcheck --out "$T/iso" || exit 1
```

以下命令逐条跑。首轮存在预期非零，必须核对具体原因。遇到真正的隔离或清理失败立即停止。

```bash
pwa11_run "$P" -B "$R/runner_checks.py"
pwa11_run "$P" -B "$R/verify.py" contract
pwa11_run "$P" -B "$R/config_modes.py"
pwa11_run "$P" -B "$R/verify.py" "$T/extra"
pwa11_run node --test --test-reporter=tap tests/test_practice_qr_login_client.js tests/test_practice_center_identity.js tests/test_jijing_page_drafts.js
git status --short --ignored | cmp - "$T/before"
```

- 前四条在原版均退出 1。第一条故意模拟失败并在 D0 入口截停。第二条有 4 个漏检和 1 个正确检出。第三条只在干净、已提交的副本运行，检查内部两个调试进程的步骤状态。它们会因跳步退出 2，错误配置均被拒绝时外层才应为 0。新增检查时同步维护调试范围，禁止将调试结果当完整验收。
- 第四条同时加载 [flows.cjs](flows.cjs)。核对 CX1–3 和 CX4 的读数与外层退出码，即使内层打印成功也要检查重试入口。正式用例使用独立编号，避免占用补测的 CX 前缀。保留原驱动插入点或提供等效适配。新增主动重试测试应在模拟超时之前点击按钮。禁止放宽原断言来消除失败。
- [webkit_hint.py](webkit_hint.py) 只供原版 Mac WebKit 定位 I3，在修改原正则前可执行 `pwa11_run "$P" -B "$R/webkit_hint.py" "$T/i3"`。修复后使用正式驱动。未实际跑过的系统和引擎一律待验。
- 至少重跑下列工作树命令。改动尚未提交时，`--ref` 仍执行旧代码。获得提交授权且工作树干净后，再用实际修复提交全号运行 `config_modes.py` 和第二种模式。完整验收不得跳步。云端缺 WebKit 时继续完成所有可执行项，记录阻塞，交给 Codex 在 Mac 补验。

```bash
pwa11_run "$P" -B "$N/pwa1.py" check --worktree --require-webkit --out "$T/check-worktree"
FIX=$(git rev-parse HEAD)
pwa11_run "$P" -B "$N/pwa1.py" check --ref "$FIX" --require-webkit --out "$T/check-ref"
```

## 5. 交付给 Codex

1. 每项列明失败证据、修复文件、命令、修后结果、未测项。保留原 53 个浏览器场景并列出新增场景。检查自检、后端 5 项、C1 的 11 种作答在开关两态下的结果、原 D0 与增量各 4 个反例及新增反例。不能以 CI 代替一键验收。
2. 保留 `675e9426 → 修复版` 的历史对照，`2f3b106e → 修复版` 的 F0/F5 增量对照，并对 `201afbdd → 修复版` 单列普通网页和小程序回归。普通入口、登录、提交、成绩、列表和角色可见性不得新增差异。只对安装入口明确记录必要的变化与证据，不能全局忽略 HTML、URL 或字段。
3. 交付脱敏修复报告、测试与文件清单，记录分支、完整 SHA 或未提交状态、运行环境、进程和端口清理、源树前后状态。真实 HTTPS、真实微信、系统安装和 iPad 单列待验。保留独立分支供复验，等待负责人决定下一步。
