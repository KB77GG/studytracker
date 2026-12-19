# PWA-1 独立验收 · PWA-1.1 修复前基线

2026-12-19 · [转到六项补修任务书](CLAUDE_PWA_1_1_TASK.md)

**结论为暂缓通过。** 保留 PWA-1，先补修再复验。未开放试点，未交接 PWA-2。最直接影响学生的是学习桌请求迟迟不返回时没有重试入口。原始命令报出的另外两项失败都已定位到测试工具。

| 对象 | 核验结果 |
|---|---|
| [候选提交](https://github.com/KB77GG/studytracker/commit/201afbddf70830db723d3e692eb73e0c5bab7ff7) | `claude/pwa-1-isolated-pilot`，`201afbddf70830db723d3e692eb73e0c5bab7ff7`，父提交 `2ff0d313947b1e5d42148fb9157dd0da439802bd` |
| 改动 | 对父提交 26 个文件，6,354 行新增。仅文档、工具和测试，未改产品代码、部署或小程序。`git diff --check` 通过 |
| [GitHub CI 50452973945](https://github.com/KB77GG/studytracker/actions/runs/50452973945) | 同一完整提交，整体 success。test、account-provisioning、task-planner、teacher-web-render 全通过，两个 Ruff 提示项失败。CI 未运行本次完整 PWA 验收 |
| 本机原命令 | macOS，Python 3.13.3，Node 25.6.1，Playwright 1.62.1，独立无头 Chrome、Playwright WebKit。干净副本 `check --worktree` 用时 576.4 秒，退出 1，`PWA1_TEST_FAILED d0_acceptance,browser_webkit`。无跳过参数 |
| 已隔离的范围 | 合成用户、临时 SQLite、回环服务、模拟微信。浏览器阻断了既有 CDN 请求。自检独立运行 25/25，后端 5/5。临时根目录、残留进程、浏览器目录、源树、证据检查全部通过 |
| 浏览器 | Chrome 53/53，WebKit 52/53，唯一失败为安装引导 I3。单独用更精确的 Safari 预期复跑 I3 通过。原提交的完整结果仍按失败记录 |
| 仍待验证 | 独立 HTTPS 站、Mac 和 Windows 系统安装及图标、iPad Safari、测试版微信实扫。HTTPS 配置契约接受 1 份正确样例，拒绝 9 份错误样例。没有改系统设置、使用真实学生或连接正式站 |

## 网页和小程序兼容性

- 主线参照 `675e9426c49f2f2b516bb318fe3e71e6387eb61a` 与本次候选对照 249 个场景，92 个一致，157 个符合既有预期，未解释差异 0。主线参照取自 Git，没有读取线上部署版本。不能据此认为把全部 W0–W5 直接上线会保持所有旧行为。
- 阶段参照 `2f3b106eafc90452ce3c8c8827a75ff6a99d3e11` 与候选按 F0 对 F0、F5 对 F5 比较，在现有检测范围内新增差异均为 0。原 D0 四个反例和新增的名单、回跳、今日任务、C1 四个反例全部抓到。
- D0 报告为 24 项中 15 通过、9 个预留项跳过，C1 49/49、W0–W5 回归 119/119、客户端 JS 60/60。独立重跑 Node 22.16.0 的 D0 返回 `W6_D0_ALL_PASS`，外层 `d0_problems` 返回空列表。没有把分项重跑计作整套通过。
- 补测实点匿名旧听力链接，403 页面点账号登录，回到原作业第 2 段。包括组合选项在内的 10 个题号完全匹配，空白交卷、刷新只计一次。学生接口显示完成，教师接口对应同一任务，得分 0/10，错题 10，顺序 11–20。实点词汇、模考、复盘，打开听力复盘并按原返回按钮回到复盘页再回首页。均通过。这些是模拟微信请求及本机浏览器检查。

## 建议按以下六项补修

### 1. 隔离自检失败立即停，启动等待真正限时

`pwa1_check.py:682–701` 记录自检失败后仍进入下一步。`runner_checks.py` 用假失败和哨兵在 D0 入口截停，没有执行后续业务测试。`pwa1_env.py:302–309` 在检查时限后阻塞读行，只设 50 毫秒仍接受约 530 毫秒才抵达的 READY。此项使用只打印一行的假子进程。

自检失败、超时或发现资源混用时，立即停止依赖它的步骤，清理后保留明确失败。启动读取可中断，收到 READY 再检查期限，超时只回收本轮子进程。`pwa1_serve.py:82,110` 也应覆盖启动、切换及父进程异常退出的生命周期。正常运行本次未发现残留。另将 `pwa1_selfcheck.py:259–268` 的证据检查写入最终 JSON，解决终端 25 项、文件仅 24 项的问题。

### 2. 给一直未返回的学习桌请求一个可用的恢复路径

`static/js/desk.js:23–27,237–262` 等待首屏读取完成，只有请求失败才呈现重试。`static/js/practice_install.js:68–84,186–191` 的提示可告知延迟，但不能结束挂起的请求。两次补测都让任务请求保持挂起，触发 online，确认清单 HEAD 200。约 30 秒后仍是忙碌、无任务、无重试。主动模拟网络超时后可点重试，任务出现，总共两次请求。

30 秒是观测窗口。任务书第 2 节要求能从超时恢复，并未指定 30 秒的产品时限。该行为存在于基线。只在安装入口的学习桌初次只读加载设置合理的等待上限，允许手动重试，确保迟到响应不能覆盖新结果。保留原网页行为，禁止自动重发交卷、刷新试卷或打断音频。不扩大共享代码改动。如需超出原任务授权，先交最小修改建议和红测。

### 3. 修正 Node 和 WebKit 两项误报

- `pwa1_check.py:244–253` 只认 `# pass 60`。Node 25 默认打印 `ℹ pass 60`，失败数仍为 0。Node 22 重跑通过，Node 25 在同一组测试显式指定 `--test-reporter=tap` 后也得到 60/0。建议在测试调用处固定报告格式，保留数量、跳过和错误检查，增加一项少跑或失败必报错的负例。
- `pwa1_browser.cjs:422` 的通用正则不接受 Mac Safari 正确的“文件 → 添加到程序坞”。临时副本只在 WebKit 上按平台核对文案，继续执行关闭说明、打开真实作业等原断言，I3 通过。正式测试根据平台验证对应路径，并验证给错平台说明会失败。无需改学生文案。

### 4. 增量比较器保留空结构、来源与页内目标

`pwa1_compare.py:52–77` 只展开叶子。删除空 tasks 列表、把空列表换成空对象均未检出。删除非空列表能检出。`pwa1_probe.py` 的 `canon` 只保留路径与查询，丢失 `#install` 或改到其他来源同一路径也判相同。反例均为内存对象和字符串，不发外部请求。

比较容器类型、键、列表长度与顺序，区分缺失和空值。仅归一化已知的本次回环地址，保留目标来源、片段和业务参数，并让四个新增反例分别触发预期差异。旧链接按实际 Location 逐步验证，先拒绝越出本次来源的跳转。当前发现属于检测缺口，没有证据表明正式小程序丢了任务。

### 5. 让正式用例验证学生实际操作和跨端结果

`pwa1_browser.cjs` 的 L5a 主要覆盖阅读，S6 侧重听力播放与返回。把上面的旧听力交卷、错账号、刷新、回读补进正式用例。L6 分角色核实材料、学习桌和扫码结果。S1/S2 用实际入口和返回操作验证题目与位置。S7 首页找不到词汇时先点“查看全部”，缺入口应报错，禁止直接构造目标地址代替点击。

S8 现有用例验证计时和去重，使用接口空卷提交。补充真实页面作答、暂离恢复、交卷和已知成绩，核对监考记录及无额外弹窗。S9 解析结构化字段，逐任务核实 ID、状态、成绩、题号与明细顺序，避免字符串前缀让 1 匹配 10。保留已有 C1 矩阵与网页、小程序基线。

### 6. 保持两种运行方式的 HTTPS 预检一致

`pwa1_check.py:545–553,776–779` 在启动 `--ref` 子进程前移除了预检配置。只传空对象的调试检查中，`--worktree` 正确返回 blocked，`--ref` 却显示 pending，像未提供配置。两轮因调试跳步均退出 2，比较的是步骤状态。可由外层专门处理配置验证，保持测试应用、日志和导出目录不接触真实凭据。无配置应待验，错误配置应阻止设备流程。

## 复现

在受信任、干净、只含已跟踪文件的候选副本根目录执行。补测目录可独立放在仓库外。依赖路径见候选的 `PWA_1_REPORT.md` 第 2 节。`R` 指本报告所在目录，`P`、`PW`、`PB` 为 Python、外部 node_modules 和浏览器缓存的绝对路径。以下命令逐条执行。不同浏览器环境按原说明选择 Chrome 或匹配的 Chromium。

```bash
S=201afbddf70830db723d3e692eb73e0c5bab7ff7
N=docs/reviews/student-practice-pwa1-20261219
O=docs/reviews/student-practice-w6-20261218/d0
T=$(mktemp -d)
mkdir "$T/home" "$T/tmp"
git rev-parse HEAD HEAD^
git status --short --ignored > "$T/before"
run_local() {
  env -i PATH="$PATH" HOME="$T/home" TMPDIR="$T/tmp" PRACTICE_PYTHON="$P" \
    NODE_PATH="$PW" PLAYWRIGHT_BROWSERS_PATH="$PB" PRACTICE_BROWSER_CHANNEL=chrome \
    PYTHONDONTWRITEBYTECODE=1 LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 "$@"
}
run_local "$P" -B "$N/pwa1.py" selfcheck --out "$T/iso"
# 先检查自检，失败时停止。以下原检查在候选上退出 1。
run_local "$P" -B -u "$N/pwa1.py" check --worktree --out "$T/full"
# 选用外部 Node 22 时，NODE22 填可执行文件绝对路径。
run_local env PRACTICE_NODE="$NODE22" bash "$O/run_d0.sh" "$T/d022"
run_local node --test --test-reporter=tap tests/test_practice_qr_login_client.js tests/test_practice_center_identity.js tests/test_jijing_page_drafts.js
run_local "$P" -B "$R/runner_checks.py"
run_local "$P" -B "$R/verify.py" contract
run_local "$P" -B "$R/config_modes.py"
run_local "$P" -B "$R/webkit_hint.py" "$T/i3"
run_local "$P" -B "$R/verify.py" "$T/extra"
git status --short --ignored | cmp - "$T/before"
```

- `runner_checks.py`、`verify.py contract`、`config_modes.py` 在本候选上均退出 1，依次对应第 1、4、6 项。`config_modes.py` 只运行调试预检，不能据此签收。`webkit_hint.py` 只用于本次原版 I3 的定位，退出 0，不替代正式复跑。
- `verify.py` 临时载入 `flows.cjs`。CX1–3 通过，CX4 采样和超时后手动恢复完成，外层因 30 秒读数仍无恢复操作退出 1。以外层退出和观测值为准。修复后应检查合理的恢复时限及不重复提交。
- 下一版先完成本机自检，再完整运行 `check --worktree --require-webkit` 及 `check --ref <新完整 SHA> --require-webkit`，使用不同输出目录。禁止用跳过参数、忽略证书或放松隔离得到通过。单列真实设备和微信待验。未授权合并、部署、改生产和上传小程序。
