# PWA-1.1 补修报告（Claude 执行，待 Codex 独立验收）

依据：[独立验收报告](codex-review/ACCEPTANCE.md)、[补修任务书](codex-review/CLAUDE_PWA_1_1_TASK.md)。本轮只处理任务书的六项，没有开始 PWA-2、UI 设计、Electron 或真实设备试点。

## 0. 结论

- **六项中本机可执行的部分都已修完，修复前后的对照证据见 §2、§3。写报告时全部改动尚未提交；经负责人授权后已提交为 `17f419af` 并推送，推送后的正式复跑见 §13。**
  - 分支 `claude/pwa-1-1-fixes`，HEAD 为 Codex 交接提交 `3a6ed9e5c494e1db351a7e9bf4f7eca65599d39a`，父提交 `201afbdd`。
  - 共改动 11 个文件：修改 10 个，新增 1 个（`pwa1_unit.py`）。另外新增本报告，并更新 `DEVICE_CHECK.md`、`docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`。
- **产品改动只有一处：第 2 项，`static/js/desk.js`，+35 −10。** 它同时满足以下三个条件时才生效：
  - 服务器渲染了 `body[data-app-window]`；
  - 路径恰好是 `/practice/app/`；
  - 当前不是题库页。

  普通 `/practice`、题库页和小程序都保持原行为。依据有三：I17 实测、三组对照（§6），以及 `201afbdd → 修复版` 单列的回归，结果是 0 差异。
- **一键验收（修后最终一轮）**：`check --worktree --require-webkit` 结果为 rc 2、`PWA1_ENV_BLOCKED browser_webkit`。
  - 唯一非通过项是 WebKit：本机没有 WebKit，又加了 `--require-webkit`，所以记为环境阻塞。
  - 其余能在本机执行的步骤全部通过：自检 26/26，单测 41/41，D0 63 PASS，服务端 5 项，Chromium 64/64，增量对照 0 差异，四个反例全部命中，CDN 与 HTTPS 契约通过。
  - 清理五项全部通过，前后 `git status --short --ignored` 相同。
  - `https_site`、`devices` 为待验，从未计为通过。
- **自查中发现并修复了一个测试工具回归。** 第一轮修后完整验收里有一个后端缺报告，详见 §3.1 末尾。修复后重跑通过。
- **以下各项仍是待验，没有用模拟结果代替（§9）**：
  - 真实 Mac Safari / WebKit（I3、I14）；
  - 真实 HTTPS 测试站；
  - 真实微信；
  - 系统安装与图标冷启动；
  - iPad；
  - 真实切换窗口时的监考记录；
  - 真实弱网；
  - 授权提交后对实际修复提交运行的 `check --ref` 和 `config_modes.py`。

  后两项已在仓库外临时克隆的一次性提交上演练通过（§3.6），但演练不能代替正式运行。
- 没有修改生产配置，没有访问生产数据，没有合并 main，没有部署，没有上传小程序。全程只使用临时 SQLite、合成账号、模拟微信，所有流量只走回环。

## 1. 基线与环境

| 项 | 值 |
|---|---|
| 交接提交 | `3a6ed9e5c494e1db351a7e9bf4f7eca65599d39a`（`origin/codex/student-practice-pwa1-1-20261219`），父提交 `201afbddf70830db723d3e692eb73e0c5bab7ff7`；与父提交相比，只多出 `codex-review/` 下的 7 个文件 |
| 执行分支 | `claude/pwa-1-1-fixes`，用 `git switch --no-track -c` 从交接提交新建。经授权提交为 `17f419af`（父提交 `3a6ed9e5`）并已推送 |
| 对照参照 | `675e9426c49f2f2b516bb318fe3e71e6387eb61a`（主线参照）、`2f3b106eafc90452ce3c8c8827a75ff6a99d3e11`（D1-0）、`201afbdd`（PWA-1 交付） |
| 运行环境 | Linux 容器；Python 3.13（仓库 `.venv`）；Node v22.23.5；Playwright 1.63.0（仓库外 `NODE_PATH`）；配套 Chromium 158（`PLAYWRIGHT_BROWSERS_PATH`）。**没有 WebKit，没有 Mac** |
| 运行方式 | 每条命令都在仓库外新建的 `T` 下，用任务书的 `pwa11_run` 执行：`env -i`，HOME/TMPDIR 指向 `T`，不设 `PRACTICE_BROWSER_CHANNEL`（即使用配套 Chromium） |
| 数据 | 临时 SQLite、注入配置、合成账号与材料、模拟微信（拒绝真实 code，不请求 access token），只连回环 |

## 2. 修复前复现（交接提交 `3a6ed9e5`，没有修改任何文件）

| 命令 | 退出码 | 实际命中 |
|---|---|---|
| `pwa1.py selfcheck` | 0 | 终端打印 `25/25 checks`，但 `selfcheck.json` 只有 24 项，缺证据检查 |
| `runner_checks.py` | 1 | `FAIL D0 was reached after a simulated isolation failure`；`FAIL 50 ms timeout accepted READY after 0.514 s` |
| `verify.py contract` | 1 | 漏检 `removed_empty_list`、`wrong_container`、`fragment`、`absolute_origin`；检出 `missing_nonempty_list` |
| `config_modes.py` | 1 | 错误配置下 worktree 为 `['blocked']`，ref 为 `['pending']`（两次内部调试运行都因跳步退出 2） |
| `verify.py "$T/extra"` | 1 | CX1–3 通过；CX4 在 30 秒时为 `{stalled: true, retry: false, visible: false}`，要注入网络超时才能恢复，共发 2 次请求 |
| `node --test --test-reporter=tap …` | 0 | `# tests 60 / # pass 60 / # fail 0 / # skipped 0` |
| 同一组测试改用 spec 报告（Node 23 起的默认格式） | 0 | 输出 `ℹ pass 60`；原 `pwa1_check` 只认 `# pass 60`，会判失败 |
| 运行前后 `git status --short --ignored` | — | 相同 |

## 3. 逐项修复

### 3.1 第 1 项：自检失败即停，启动等待真正限时，限制存活期

**失败证据**：见 §2。`runner_checks.py` 有两条失败；自检的终端项数与 JSON 项数不一致。

**修改文件**：`pwa1_check.py`、`pwa1_env.py`、`pwa1_child.py`、`pwa1_serve.py`、`pwa1_selfcheck.py`；新增 `pwa1_unit.py`。

- **失败即停**（`pwa1_check.run_worktree`）：
  - 自检之后的任何步骤，只要会通过运行器启动进程（应用、后端、浏览器或测试替身），都必须先确认本轮的 `pwa1_selfcheck` 为 pass。
  - 自检失败、超时或被跳过时，这些步骤一律记为 `blocked` 并标记 `not_run: true`，不启动任何东西。
  - 只有三个不启动进程的静态步骤照常记录：`https_contract`、`https_site`、`devices`。
  - 清理照常进行，结论保持非零。
- **自检计数一致**：
  - `step_selfcheck` 要求三处完全一致：终端的 `selfcheck: N/N checks`、逐行的 `PASS/FAIL 名称`，以及 `selfcheck.json`。
  - `pwa1_selfcheck.py` 先扫描证据，再把 `evidence_has_no_login_material` 写进最终 JSON。另外记录 `evidence_findings` 计数，但不记内容。
  - `SELFCHECK_MIN` 改为 26。
- **READY 限时**（`pwa1_env._ready_line`、`Server.start`）：
  - 由守护线程负责阻塞读行；主循环按截止时间、`cancel()` 和信号检查是否该停。
  - 收到 READY 后会再核一次截止时间，所以迟到的 READY 一律不算。
  - 等待以任何方式结束（超时、取消、子进程先退出、异常），都只回收本轮自己的子进程（`_discard`）。
  - 端口已被占用时直接报错，不停止任何进程。`stop()` 会关闭子进程的管道。
- **存活期**：
  - `pwa1_serve.py` 的 `--duration` 只接受 1 秒到 4 小时。后端存活期等于剩余时长加 60 秒宽限，作为后端自己的到期参数传入。启动和每次切换都可以被 Ctrl-C 或到期中断。
  - `switch` 带一次性 nonce，最多等 150 秒确认：成功返回 0，被拒返回 1，超时返回 2 并撤回请求。
  - `pwa1_child.py`：后端发现父进程已变（监督进程被 SIGKILL，任何 finally 都没执行），就自行停止。
  - 自检新增 `serve_supervisor_killed` 演练。

**修后命令与结果**：

| 命令 | 退出码 | 实际读数 |
|---|---|---|
| `runner_checks.py` | 0 | 模拟自检失败：外层 `Isolation failure exit 1`，D0 及之后各步均为 `BLOCKED not run`，哨兵未触发；50 毫秒限时下 `Late reply rejected in 0.052 s`；清理各项 PASS |
| `pwa1.py selfcheck`（最终一轮一键验收内） | 0 | `26/26 checks`，与 `selfcheck.json` 一致；`evidence_has_no_login_material` 已写入 JSON；`serve_supervisor_killed` 通过 |
| `pwa1_unit.py` | 0 | 41 项全部通过。与本项相关的有：`FailClosed` 4 项（自检失败、超时、跳过都会阻断后续，通过才放行）；`SelfcheckCounts` 2 项；`ReadyDeadline` 7 项（50 毫秒限时拒绝 500 毫秒的 READY、静默无输出、子进程先退出、正常就绪并干净停止、取消只停本轮子进程、中断时回收、端口被占用时不动）；`ServeLifetime` 4 项（时长上下限、切换确认、拒绝、无应答时撤回）；`BackendStops` 3 项（见下） |

**自查中发现并修复的回归：后端收不到 SIGTERM**

- **现象**：第一轮修后完整验收（run-swyT）rc 1，`PWA1_TEST_FAILED browser_chromium`。浏览器用例 64/64 全部通过，但残留检查报 `children_with_missing_report: 1`；其余步骤和清理全部通过。
- **定位**：
  - 用时异常的是 L2：36 秒，PWA-1 时是 7.6 秒，多出的时间约等于 `Server.stop` 的 30 秒等待。
  - 单跑 `F6,I,L1,L2` 两次，每次都复现一个后端缺报告。
  - 用 py-spy（只读，装在仓库外）抓栈：L2 发出 SIGTERM 30 秒后，被停后端的主线程仍停在 `stop.wait()`（无时限，`pwa1_child.py:220`），信号处理函数始终没有执行。
  - 期间管道一直为空，排除了管道写满。
- **原因**：Python 只在主线程执行信号处理函数。内核把 SIGTERM 交给了其他线程，而主线程阻塞在无时限的锁等待里，不会被唤醒。监督进程等满 30 秒后 SIGKILL，后端的报告随之丢失。
- **来源**：
  - 第 1 项新增的父进程监视线程让这种情况变得常见：PWA-1 约 20 次运行里 0 次，本轮 6 次里 3 次。
  - 用确定性注入复测 `201afbdd` 原版的 `serve`（子进程里由一个非主线程 `pthread_kill` 自己），它同样要等到 8 秒时外部再发一次信号才停。所以隐患原本就存在，只是很少触发。
- **修复**（`pwa1_child.py`，测试工具）：
  - 主线程改为在 `stop.wait(0.5)` 循环里每 0.5 秒醒来一次，自己检查父进程和到期时间；
  - 去掉单独的监视线程；
  - 模块导入时就读取父进程号（`PARENT`），这样应用加载期间监督进程死亡也能被发现。
- **新增单测 `BackendStops`（3 项）**：
  - SIGTERM 落在非主线程：0.6 秒停止。修复前同一脚本 8 秒都没停；
  - 到期退出：约 1 秒；
  - 监督进程在 READY 后不做任何清理就退出：后端自行停止。

  这组测试的第一版抓到了“启动期间父进程已死”的竞态，因此才改为在导入时读取父进程号。
- **修后验证**：
  - `F6,I,L1,L2` 连跑 3 次：残留 ok，28/28，L2 分别为 7.4、10.4、7.8 秒；
  - 最终一轮一键验收中，Chromium 64/64、残留 ok。

**未测**：没有在 Mac 上对整个 `check` 进程发 SIGKILL。监督进程被强杀的情况，只由自检对 `serve` 做了演练。

### 3.2 第 2 项：安装入口首屏挂起时提供主动恢复（唯一的产品改动）

**失败证据**（红测，`desk.js` 未修改）：

- I15、I16、I18、I19 失败：30 秒观察期内没有出现重试入口（`locator.waitFor` 分别在 25.6 秒和 30 秒超时）。
- I11（503 后重试）、I12（5.2 秒慢成功只请求一次）和 I17（非试点页面保持原行为）通过。这三项是要保留的原行为。
- Codex 的 CX4 在 30 秒时也是 `retry: false`。

**修改文件**：`static/js/desk.js`（+35 −10）。

- 新增 `firstLoadLimit = appWindow && location.pathname === '/practice/app/' && !subject ? 15000 : 0`。其中 `appWindow` 取自服务器渲染的 `body[data-app-window]`；不看 User-Agent，也不看显示模式。
- 只有 `firstLoadLimit > 0` 时才走新的 `load()`：
  - 首屏的只读请求（任务、最近记录、模考列表、历史）共用一个 `AbortController`；
  - 15 秒内没有结果就中止，显示原有的“未能加载练习记录 / 重试”；
  - 点“重试”在页内重新加载。按钮会先禁用，所以连点也只发一次。
  - 每次加载都带序号，旧序号的结果直接丢弃，迟到的旧响应不会覆盖新结果。
  - 重试时多读一次 `/api/practice/identity`。如果此时会话已属于另一个账号，就交给原有的 `PracticeAccount.leaveDesk()` 重新进入，不会在旧名字下显示新账号的任务。首次加载不读这个接口。
- 其他页面（`firstLoadLimit === 0`）保持原样：一直等待，失败后的重试仍是 `location.reload()`。
- 没有自动重发、离线队列、强制刷新试卷，也没有注册 Service Worker。交卷、草稿和音频代码都没有动。原有的“练习记录仍在加载”提示（`practice_install.js`，4 秒）不变。

**新增浏览器用例**：I15–I19，都在安装入口上运行，都在模拟超时之前就点击页面上的重试按钮。没有放宽任何原有断言。

| 用例 | 做法 | 修后读数（最终一轮） |
|---|---|---|
| I15 | 首个任务请求一直挂起；触发 `online`，确认清单 HEAD 200 | 第 15278 毫秒出现重试，第 15403 毫秒恢复；连点两次只多 1 次请求（任务请求共 2 次）；随后放出的迟到响应被忽略；没有刷新或跳转；没有写请求；安装提示恢复正常 |
| I16 | 用 fetch 包装让挂起的请求不被取消，重试成功后再把旧响应送达 | 送达后被忽略。变异测试：去掉 `id!==attempt` 后能被测出 |
| I17 | `/practice`（含 matchMedia 为 standalone 的情况）和 `/reading/tests` 挂起 18 秒 | 两处都超过 15 秒仍在等待，不出现重试，各只请求 1 次，放行后正常渲染；`/practice` 遇到 503 时点重试仍是整页刷新 |
| I18（F6） | 重试入口显示期间，B 在另一窗口登录 | 点重试后以 B 的身份重新进入，从未在 A 的名字下显示 B 的任务。变异测试：去掉身份核对后能被测出 |
| I19 | 首屏挂起，重试一次后检查 | 草稿 2 个答案保留；首页、`#tasks`、`#mock` 三个视图和 localStorage 与正常加载完全一致；听力音频能播放（1.4 秒） |

**修后命令与结果**：

- 单跑 `--only I10,I11,I12,I15,I16,I17,I18,I19,L1c,L2b,L3b`：11/11（run-DsV9）。
- 最终一轮一键验收：64/64。
- Codex `verify.py "$T/extra"`：外层 rc 0，CX1–4 全部通过，残留 ok，前后 `git status --short --ignored` 相同。
  - CX4 的 30 秒读数为 `{stalled: true, retry: true, visible: false}`，修复前是 `retry: false`。
  - `stalled` 表示 `#content` 仍带 `aria-busy="true"`。原有的失败状态也是这样，比如 I11 的 503 重试：`desk.js` 只在成功时清掉这个属性，`practice_install.js` 靠“忙碌 + 有按钮”判断加载失败并给出提示。

**为什么取 15 秒**：

- 任务书说明 30 秒是复现窗口，不是产品时限。
- 15 秒约为原有 5.2 秒慢成功（I12，只请求一次）的 3 倍，离 30 秒观察窗口也留有余量。
- 实测约 15.3 秒出现重试，约 15.4 秒恢复。

**已知限制**（未改，留给负责人判断）：

- 页内重试进行期间，安装提示仍显示“未能加载…点重试”，直到这次重试结束。
- 原因是这条提示由 `practice_install.js` 的 `desk-unavailable` / `desk-ready` 事件驱动。为了把共享脚本的改动降到最少，本轮没有改它。

**未测**：

- 真实弱网、真实系统安装后的窗口、iPad Safari。
- 15 秒在真机上是否合适，需在设备复验时记录（DEVICE_CHECK.md 已补充）。

### 3.3 第 3 项：Node 25 与 WebKit 两处误报

**失败证据**：

- 原解析器只认 `# pass 60`，Node 25 默认的 spec 报告输出 `ℹ pass 60`，会被判失败（§2）。
- I3 的通用正则不接受 Mac Safari 上正确的“文件 → 添加到程序坞”（Codex 在 Mac WebKit 上得到 52/53）。

**修改文件**：`pwa1_check.py`、`pwa1_browser.cjs`、`pwa1_unit.py`。

- **Node 摘要**（`node_test_problems()`）：
  - 同时接受 TAP（`#`）和 spec（`ℹ`）两种摘要行；
  - tests、pass、fail、cancelled、skipped、todo 六项必须各出现且只出现一次；
  - 必须是 60/60 通过，其余四项为 0；日志为空直接报错；
  - D0 的 JS 60 项也改用这个判定。
- **I3**：改为按平台核对。先根据页面判断平台，再对照该平台应有的说明。Mac Safari 对应“文件 → 添加到程序坞”。原有断言全部保留：没有安装按钮、能关闭说明、能打开真实作业。
- **新增 I14**：
  - 五个平台（Mac Safari、iPad、Android、Windows Edge、微信）各自得到自己的说明；
  - 每份真实说明拿去对照其他任一平台，都必须被拒绝；
  - 用路由把产品文案改成“给 Mac Safari 显示桌面版说明”，I3 使用的同一判定必须报错。

**修后结果**：

- `NodeSummary` 6 项单测通过：真实的 TAP 和 spec 日志都能通过；少跑、失败、跳过、todo、cancelled、缺少或重复摘要都会报错。
- 真实运行 `node --test --test-reporter=tap`：rc 0，60/60。
- I3、I9、I14 在 Chromium 上通过。I14 在 Chromium 中用 Mac Safari 的 UA 模拟。

**未测**：

- **真实 Mac WebKit 上的 I3 和 I14**：本机没有 WebKit，交 Codex 在 Mac 上补验。
- Node 25 只用格式样本做了单测，本机没有 Node 25 可执行文件。

### 3.4 第 4 项：兼容比较器漏检

**失败证据**：`verify.py contract` 漏检 4 项（§2）。

**修改文件**：`pwa1_compare.py`、`pwa1_probe.py`、`pwa1_unit.py`。

- **`pwa1_compare.py`**：
  - 容器本身也是比较节点：`<object>` 带键集合，`<array>` 带长度；
  - 缺失用 `ABSENT` 哨兵表示，与 `null`、空列表、空对象都不相同；
  - 差异定位到具体路径，并给出类型和值；
  - 没有排除任何整段字段。
- **`pwa1_probe.py`**：
  - `canon()` 保留来源和片段，只把已知的本次测试来源（`TEST_ORIGIN`）归一化，并给查询参数排序；
  - 旧链接改用 `follow()`，逐跳读取实际 Location，最多 5 跳；跳出本次来源时记为 `left_test_origin`，并且绝不请求那个地址。

**修后结果**：

- `verify.py contract`：rc 0，5 项全部 DETECTED（`removed_empty_list`、`wrong_container`、`missing_nonempty_list`、`fragment`、`absolute_origin`）。
- `Comparator` 4 项单测：结构变化能检出；缺失、空值、空容器互不相同；同义值相等；单处改动定位到具体路径。
- `Addresses` 5 项单测：只归一化查询参数顺序和测试来源；来源、片段、业务参数都保留；逐跳跟随，从不请求外部来源，能截停循环。
- 最终一轮一键验收中，`compare_clean` 0 差异，四个增量反例各自命中原定场景（§7）。

**未测**：无。比较对象都是内存对象和回环请求。

### 3.5 第 5 项：学习流程、模考与跨端成绩回读

**失败证据**：

- 原 L5a 主要覆盖阅读，S6 侧重播放。
- S1/S2 没有点击真实入口。
- S7 找不到入口时直接拼地址。
- S8 用接口提交空卷。
- S9 按字符串前缀匹配，1 会匹配到 10。
- Codex 的 CX1–3 只是补测，不在正式用例里。

**修改文件**：`pwa1_browser.cjs`、`pwa1_browser.py`、`pwa1_env.py`、`pwa1_check.py`。

- **正式编号**：新增用例编为 S10–S14，不占用 CX 前缀。CX1、CX2、CX3 的内容分别移植进 S10、S11、S13。
- **L6**：
  - 未绑定、停用、无档案、档案已删、名单外、教师、管理员、家长，逐一核对是否显示学习桌；
  - A 的阅读和听力作业链接：教师、管理员可以只读打开（200），其他角色都是 403；
  - 所有角色交卷都返回 ≥400，计数不变。
- **S1**：用真实点击遍历首页 → `#tasks`，以及侧栏的复盘、单词、模考、设置。逐一核对 hash、标题、`.on` 标记，共检查 78 个链接，最后用“返回首页”回到起点。
- **S2**：题库 → 指定题段 → 作答 → 交卷 → 复盘 → 返回，从安装入口和普通学习桌各走一遍。新增 `libraryReturn()`，要求：返回原路径；`?test` 相同；原页签已经是选中状态（不再点击）；该行显示“答对”。
- **S7**：首页找不到词汇任务时，先点“查看全部”；仍然找不到就判失败。删除了拼地址的回退。
- **S8**（重写为真实模考）：
  - 管理员把监考设为 monitor。学生在流程页确认承诺 → 确认前测 → 展开听力说明 → 确认听力 → 开始。
  - 听力作答第 1 题对、第 2 题错、11–12 选 A,C、第 21 题对，交卷后为 4/40，错题号逐一核对。
  - 扫码登录在另一个页面里被拒绝。
  - 阅读作答第 6、7 题对，第 9 题错；暂离 3 秒；通过页面自己的退出对话框离开再进入，答案保留，计时继续（3599 → 3597 → 3592）；交卷后为 2/40，错题号逐一核对。
  - 重放交卷返回 `already_submitted`；页面落到 `/result` 并显示分数；交卷后监考状态为 `off`。
  - 监考事件包含 `ack:process`、`hello:listening`、`hello:reading`、`hidden:reading`、`visible:reading`、`blur:reading`；`leave_count === 1`，未锁定。
  - 全程恰好出现 2 个原生对话框，都是交卷确认。
- **S9**：新增 `crossCheck()` 和 `labelNumbers()`，按任务 ID 逐项核对网页、小程序学生端、教师端三方的状态、答对/总题数、错题数、作答次数，以及错题号与库内 `wrong_numbers_json` 的顺序。B 的阅读为 0/13，错题 14–26，作答 2 次。
- **S10**（对应 CX1）：
  - 匿名打开旧听力链接 → 403 → 点“账号登录” → 回到同一链接；
  - 第 2 段 10 个题号全部显示，含组合题；
  - 空白交卷，刷新后仍只计 1 次；
  - B 打开、回读、交卷都被拒绝，没有任何写入；
  - 教师历史显示同一任务 ID、类型、第 2 段，作答 1 次。
- **S11**（对应 CX2）：小程序学生端和教师端读到：已完成，0/10，错题 11–20 且顺序正确，作答 1 次。
- **S12**：B 从学习桌打开听力作答，11–12 和 13 答对、14 答错，得 3/10，错题 14–20；刷新后不会重复交卷。
- **S13**（对应 CX3）：用学习桌自己的链接进入单词、模考、复盘；打开一条复盘，`practice_return` 指向学习桌 `#review`；点原有的返回按钮回到复盘页签，再回首页。
- **S14**（反例）：
  - 任务接口去掉词汇任务后，`taskRow` 必须报错；
  - 返回到学习桌首页或返回到错误页签时，`libraryReturn` 必须报错；
  - `labelNumbers` 不会把 1 读成 10。
- **证据脱敏**：
  - 探索时发现 `practice_return` 中带有百分号编码的模考会话令牌。
  - 两端的脱敏器都新增了 `%2Fsession%2F…` 替换。
  - `scan_evidence` 按形状匹配明文和编码两种写法，记为 `mock-session-token`，只记文件名，不记值。
  - 单测 `EvidenceAndCases` 覆盖了这部分。

**修后结果**：L6、S1–S14 在最终一轮一键验收中全部通过（读数见上）。

**未测**：

- 真实切换窗口时的监考记录。无头 Chromium 切换标签页时不会改变 `visibilityState`，所以 S8 用 `awayFor()` 改写可见状态，并派发 blur、visibilitychange、focus 来模拟。真实切换已写入设备复验单。
- 已发布小程序在真机上显示同一结果，未测。

### 3.6 第 6 项：两种运行模式的 HTTPS 预检

**失败证据**：只给空对象时，`--worktree` 正确返回 blocked，`--ref` 却返回 pending（§2）。原因是 `--ref` 启动内部检查前把配置移除了。

**修改文件**：`pwa1_check.py`、`pwa1_unit.py`。

- 判定只有一处：`https_site_outcome()`。
  - 没有配置：pending；
  - 任何拒绝（空对象也算）：blocked，设备流程不会启动；
  - READY：只表示启动前检查通过，不连接任何站点，也不改变设备行。
- `--worktree` 直接调用这个函数。`--ref` 在外层进程调用同一个函数，再把结果交给内部检查：
  - 结果写进工作目录下的 `https-preflight.json`，权限 0600，只含状态、原因和布尔检查项；
  - 通过 `PRACTICE_PWA1_HTTPS_RESULT` 把文件路径告诉内部检查；
  - 内部检查只读这个结果，读不懂时判 blocked。
- `step_env()` 会从所有子进程的环境中删除配置和结果这两个变量，所以应用、证据和普通子进程都拿不到它们。

**修后结果**：

- `HttpsModes` 3 项单测通过：
  - 两种模式对无配置、空对象、错误配置、正确的合成配置给出同样结论；
  - 结果文件读不懂时判 blocked；
  - 子进程环境里既没有配置也没有结果。
- 最终一轮一键验收：`https_contract` 1 份 READY、9 份 REFUSED；`https_site` pending。
- **演练（不是正式验收）**：
  - 在仓库外建了临时克隆：`git clone --no-hardlinks`，然后删除 remote。
  - 把当前工作区的 11 个文件做成一次性提交 `88d1f443`。它只存在于这个克隆，从未进入本仓库，也没有推送。
  - 在克隆根目录运行 Codex 的 `config_modes.py`：worktree 和 ref 两种模式都为 `invalid config: ['blocked']`（内部调试运行各自退出 2），外层 rc 0，克隆前后 `git status --short --ignored` 相同。修复前的结果是 worktree blocked、ref pending、rc 1。
  - 同一克隆里还运行了 `check --ref 88d1f443 --require-webkit`，外层 rc 2，`PWA1_ENV_BLOCKED browser_webkit`：
    - 内部检查结果：自检 26/26、单测 41/41、D0 63 PASS、服务端 5、Chromium 64/64（444.4 秒）、`compare_clean` 0 差异、四个反例全部命中，CDN 与 `https_contract` 通过；`https_site`、`devices` 待验；WebKit blocked；
    - `ref_summary.json` 中 `cleanup_problems` 为空，内部清理五项通过，克隆前后 `git status --short --ignored` 相同；
    - 内部的 `https_site` 与本仓库 `--worktree` 那轮措辞完全相同（“no independent HTTPS test site configured (PRACTICE_PWA1_HTTPS_CONFIG unset)”），只是 `judged_by` 分别为 `outer --ref process` 和 `this run`；
    - 交给内部检查的结果文件放在临时工作目录里，随临时目录一并删除。

**授权后的正式运行**：`--ref` 跑的是被测提交里自带的代码，所以只有对实际修复提交运行才算数。推送后已在干净工作树上对 `17f419af` 正式运行 `config_modes.py` 和 `check --ref`，结果见 §13。

## 4. 浏览器用例清单

- 原 53 个全部保留，并写死在 `pwa1_check.ORIGINAL_CASES` 里，少任何一个 `browser_chromium` 都会失败：
  - F0、F1 三例、F2–F6；
  - I1–I13；
  - L1a–L1e、L2、L2b、L2c、L3、L3b、L4a–L4h、L5a–L5c、L6；
  - S1–S9。
- 新增 11 个：I14–I19、S10–S14。现在共 64 个，其中 F 9、I 19、L 22、S 14。
- 加强了内容但编号不变的有 I3、L6、S1、S2、S7、S8、S9，原有断言都没有放宽。
- 单测 `EvidenceAndCases` 核对三点：声明的用例包含原 53 个；没有 CX 前缀；编号不重复。

## 5. 一键验收结果（修后最终一轮）

运行：`check --worktree --require-webkit --out <仓库外新目录>`，代码为当前工作区最终版本。开始于 2026-12-19T09:16:54Z，用时 1123.3 秒。

| 步骤 | 状态 | 秒 | 证据中的实际数值 |
|---|---|---|---|
| `pwa1_selfcheck` | 通过 | 53.7 | PWA1_SELFCHECK_OK, 26/26 checks true (terminal and selfcheck.json agree) |
| `pwa1_unit` | 通过 | 11.1 | 41 tests OK, none skipped |
| `d0_acceptance` | 通过 | 287.6 | 63 PASS, W6_D0_ALL_PASS, 24(9 skipped)/49/119/JS 60, compat rc 0, 4 D0 counterexamples rc 1 |
| `pwa1_server_tests` | 通过 | 6.5 | Ran 5 tests, OK, PRIVATE_CONFIG_OK |
| `browser_chromium` | 通过 | 444.9 | PWA1_BROWSER_OK, 64/64 declared cases passed, 436.8s |
| `browser_webkit` | 环境阻塞 | | 本机没有 WebKit（`webkit-2359/pw_run.sh` 不存在），且加了 `--require-webkit` |
| `compare_clean` | 通过 | 64.6 | 2f3b106e → 工作区：F0 vs F0、F5 vs F5 均 0 差异，覆盖 responses 249 / db 184 / c1_cases 6 / pwa1_values 89 |
| `counterexample_install_flag_leaks` | 通过 | 61.2 | 在 F5 命中 `pwa1_probe.c.practice.html_sha256` |
| `counterexample_old_link_wrong_passage` | 通过 | 61.8 | 在 F0 命中 `pwa1_probe.old_link.reading.after_login` |
| `counterexample_today_value_changed` | 通过 | 65.5 | 在 F0 命中 `pwa1_probe.a.mp.today` |
| `counterexample_c1_error_only_when_on` | 通过 | 60.3 | 在 F5 命中 `compat_probe.c1.blank` |
| `legacy_cdn_hosts` | 通过 | | 5 个主机在 2f3b106e 上就已被引用；本次运行拦截了 jsdelivr、cdnjs、unsplash 的请求 |
| `https_contract` | 通过 | | 正确配置 READY；9 份错误配置 REFUSED；设备行仍为待验 |
| `https_site` | 待验（未测） | | 未设置 PRACTICE_PWA1_HTTPS_CONFIG |
| `devices` | 待验（未测） | | Mac Chrome、Windows Chrome/Edge、iPad Safari、测试版微信 |

- 清理：临时根已删除、无残留进程、无残留浏览器目录、检出目录逐字节不变、证据干净，五项均为 True，`problems` 为空。
- 最后一行为 `PWA1_ENV_BLOCKED browser_webkit`，rc 2。运行前后 `git status --short --ignored` 相同。
- 第一轮修后完整验收（run-swyT）为 rc 1，原因见 §3.1 的回归。它的其余数值与本轮一致：D0、服务端、对照、四个反例全部通过，Chromium 64/64，清理五项通过。

## 6. 兼容性对照

| 对照 | 结果 | 说明 |
|---|---|---|
| `675e9426 → 修复版`（主线参照，D0 原样） | 249 个场景：92 个一致，157 个符合既有精确规则，0 个未解释；DB 157 键；C1 六种情形均为 `EXPECTED`（`C1_FIX_PRESENT` 6 个，`C1_PRESENT` 0 个）；W5 开关 10 行均无意外 | 来自最终一轮 `d0_acceptance` 的 `compat_diff.json`；compat rc 0 |
| `2f3b106e → 修复版`（F0/F5 增量） | F0 0 差异，F5 0 差异（249/184/6/89） | 最终一轮的 `compare_clean`，没有允许清单 |
| `201afbdd → 修复版`（普通网页与小程序回归，单独运行） | `PWA1_COMPARE_CLEAN`：F0 0 差异，F5 0 差异，覆盖 responses 249 / db 184 / c1_cases 6 / pwa1_values 89；残留 ok；前后 `git status` 相同 | `pwa1_compare.py --base 201afbdd… --worktree`，没有允许清单，没有忽略 HTML、URL 或字段 |

- 覆盖了普通入口、登录、交卷、成绩、列表和角色可见性，没有新增差异。
- 服务器端探针不抓取静态脚本，所以 `desk.js` 的前端行为改动不会出现在上面三组对照里。这部分由浏览器用例核实：
  - 安装入口：I15–I19；
  - 其他页面：I11、I12、I17，以及全部 F/L/S 用例。
- C1 的 11 种作答在 W5 开、关两种状态下的结果，包含在 D0 的 C1 49 项里，全部通过。

## 7. 反例

| 反例 | 结果 |
|---|---|
| 原 D0 四个（网页交卷 500、今日任务缺 tasks、教师总题数 +1、阅读入库 +1） | 各 rc 1，命中各自原因（最终一轮 `d0_acceptance`） |
| PWA-1 增量四个（安装开关泄露、旧链接错段、今日任务值改动、C1 只在开启时出错） | 各 rc 1，在预定预设里命中预定场景（§5） |
| 比较器五个（`verify.py contract`） | 5/5 DETECTED |
| I16：去掉 `id!==attempt` | 迟到响应替换了列表，被测出 |
| I18：去掉身份核对 | 被测出 |
| I14：给 Mac Safari 显示桌面版说明 | I3 的判定报错；每份真实说明对照其他平台都被拒绝 |
| S14：词汇入口缺失、返回学习桌首页、返回错误页签、1 被读作 10 | 均被测出 |
| `NodeSummary`：少跑、失败、跳过、todo、cancelled、缺少或重复摘要 | 均报错 |
| `FailClosed`：自检失败、超时、跳过 | 后续步骤都为 `blocked not run` |
| `BackendStops`：SIGTERM 落在非主线程 | 修复前 8 秒未停（`201afbdd` 原版同样），修复后 0.6 秒停止 |

## 8. 清理、源树和进程

- 每次运行都新建仓库外的 `T`，HOME 和 TMPDIR 也在 `T` 里。全部运行结束后，没有残留的服务、浏览器或测试进程。
- 一键验收的五项清理全部通过：临时根、残留进程、浏览器目录、检出目录逐字节不变、证据扫描（含模考会话令牌）。
- 源树前后状态：
  - 开工时（交接提交 `3a6ed9e5`）工作树干净；
  - 最终一轮一键验收运行前后，`git status --short --ignored` 的输出逐字节相同，内容只有 10 个改动的文件和新增的 `pwa1_unit.py`；
  - 本报告、DEVICE_CHECK.md 和两份交接文档是在那轮运行结束后才写的，写作期间仓库里没有正在运行的检查；
  - 没有新增被忽略的文件，没有 `__pycache__`（全程 `-B` 加 `PYTHONDONTWRITEBYTECODE=1`）。
- 演练用的临时克隆在仓库外，没有 remote。验收结束后可以整个删除，它不影响本仓库。
- 端口：所有服务只绑定 127.0.0.1 的临时端口，运行结束后都已关闭。没有停止任何非本轮启动的进程。

## 9. 待验（未测，不计通过）

| 项 | 状态 | 说明 |
|---|---|---|
| Playwright WebKit（含 I3、I14 的 Mac Safari 路径） | 环境阻塞 | 本机没有；交 Codex 在 Mac 上用 `--require-webkit` 补验 |
| 实际修复提交的 `check --ref … --require-webkit`、`config_modes.py` | 已运行 | 见 §13：`config_modes.py` rc 0；`check --ref` rc 2，只有 WebKit 阻塞 |
| 独立 HTTPS 测试站 | 待验（未测） | 没有获批的测试站；`https_site` 为 pending |
| 真实微信（测试版） | 待验（未测） | 需要另行批准、连接同一环境的构建 |
| 系统安装与图标冷启动（Mac、Windows） | 待验（未测） | 只能人工操作 |
| iPad Safari | 待验（未测） | 需要 HTTPS 测试站 |
| 真实切换窗口时的监考记录 | 待验（未测） | S8 是模拟；已写入 DEVICE_CHECK.md（M-4） |
| 真实弱网下首屏恢复，以及 15 秒是否合适 | 待验（未测） | 已写入 DEVICE_CHECK.md（M-2） |
| Mac Safari 真机的安装说明 | 待验（未测） | 已写入 DEVICE_CHECK.md（M-3） |
| Node 25 实机 | 待验（未测） | 只用格式样本做了单测 |

## 10. 观察与风险

1. 模考流程页的“开始听力”（`#btnStartListening`）变成可点之后，仍保留 `aria-disabled="true"`。这是原有标记，本轮没有改。S8 先确认 `data-disabled` 已移除、`pointer-events` 不为 none，再强制点击。这对读屏用户可能有影响，请负责人判断。
2. 页内重试期间安装提示的文字问题，见 §3.2。
3. 重试时会多发一次只读的 `/api/practice/identity`，只发生在安装入口首屏失败后的重试中。
4. `ruff format --check` 认为 13 个 PWA 工具文件需要格式化，但它们在 `201afbdd` 里就是这样。没有授权，本轮没有重新格式化。`ruff check` 全部通过。
5. **命令失误留下的文件**：我写错了一条 shell 命令（`&&` 和 `&` 的优先级），在容器根目录生成了 `/old.log`。它有 59 字节，内容是那条命令找不到函数的报错，在仓库之外，不含任何秘密。删除它的操作被拦截，所以它仍然存在。它不影响仓库或测试，容器回收后会消失，也可以手动删除。
6. 本容器里还有两个早前会话留下的仓库外 git worktree：`scratchpad/base`@`675e9426`、`scratchpad/w3`@`0e16007e`。它们是只读参照，本轮开工前就已存在，验收前后状态相同。
7. 公开仓库里的硬编码秘密风险仍然存在：`config.py` 的微信回退值、`api/tts.py` 的讯飞凭据。本轮没有读取或改动，只记录风险。

## 11. 文件清单（写报告时未提交，现已包含在 `17f419af` 中）

修改（产品，1 个）：

- `static/js/desk.js`（+35 −10，只作用于安装入口首屏）

修改（测试工具，`docs/reviews/student-practice-pwa1-20261219/`，9 个）：

- `pwa1_check.py`（第 1、3、6 项；原 53 例保护；单测步骤）
- `pwa1_env.py`（第 1 项；会话令牌扫描）
- `pwa1_child.py`（第 1 项；主线程限时等待）
- `pwa1_serve.py`、`pwa1_selfcheck.py`（第 1 项）
- `pwa1_compare.py`、`pwa1_probe.py`（第 4 项）
- `pwa1_browser.cjs`（第 2、3、5 项；新增 I14–I19、S10–S14）
- `pwa1_browser.py`（第 5 项：结构化查询、`paper_key`、编码令牌脱敏）

新增：

- `docs/reviews/student-practice-pwa1-20261219/pwa1_unit.py`（41 项单测，由 `check` 的 `pwa1_unit` 步骤运行）
- `docs/reviews/student-practice-pwa1-20261219/PWA_1_1_REPORT.md`（本文件）

修改（文档）：

- `docs/reviews/student-practice-pwa1-20261219/DEVICE_CHECK.md`（新增 PWA-1.1 补充三项，以及 M-2、M-3、M-4 三行）
- `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`（顶部各新增一条）

未修改：`app.py`、`api/`、`services/`、`templates/`、`miniprogram/`、`models.py`、迁移、依赖、部署工作流、配置，以及 Codex 的 `codex-review/` 全部文件。

## 12. 授权之后

1. 作为 `3a6ed9e5` 之后的一个提交，推送到 `claude/pwa-1-1-fixes`。
2. 在干净工作树上运行 `check --ref "$FIX" --require-webkit` 和 `config_modes.py`。
3. 交 Codex 独立验收，并在 Mac 上补验 WebKit。设备复验按 DEVICE_CHECK.md 进行。

## 13. 推送后的正式复跑（补记）

经负责人授权，本轮改动提交为 `17f419aff5fbd1484ead42f5dd9397d44a0e333c`（父提交 `3a6ed9e5`），推送到 `claude/pwa-1-1-fixes`。之后在干净工作树上运行任务书要求的两项正式检查：

- `config_modes.py`（仓库根目录，`pwa11_run "$P" -B "$R/config_modes.py"`）：
  - worktree 和 ref 两种模式都为 `invalid config: ['blocked']`（内部调试运行各自退出 2）；
  - 外层 rc 0；HEAD 为 `17f419af`；前后 `git status --short --ignored` 相同。
- `check --ref 17f419aff5fbd1484ead42f5dd9397d44a0e333c --require-webkit`：外层 rc 2，`PWA1_ENV_BLOCKED browser_webkit`。
  - 内部检查结果：自检 26/26、单测 41/41、D0 63 PASS、服务端 5、Chromium 64/64（467.5 秒）、`compare_clean` 0 差异（249/184/6/89）、四个反例全部命中，CDN 与 `https_contract` 通过；
  - `https_site`、`devices` 待验，措辞与 `--worktree` 相同；
  - WebKit blocked（本机没有）；
  - `ref_summary.json` 中 `cleanup_problems` 为空，内部清理五项通过，仓库前后 `git status --short --ignored` 相同。
- 本节和交接文档的对应更新是推送后补写的，写作时仓库里没有正在运行的检查。

仍待：Codex 独立验收，并在 Mac 上用 `--require-webkit` 补验 WebKit；设备复验按 DEVICE_CHECK.md 进行。
