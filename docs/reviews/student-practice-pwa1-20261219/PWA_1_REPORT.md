# PWA-1 隔离试点报告（Claude 执行，待 Codex 独立验收）

## 0. 结论

- **本机：`PWA1_LOCAL_PASS`。** `pwa1.py check --worktree` 一条命令跑完下列全部步骤，退出码 0。没有残留，检出目录逐字节不变（运行前后都对所有路径做了哈希）。
  - 隔离自检；
  - 原 D0/D1-0 验收：63 PASS，`W6_D0_ALL_PASS`；
  - PWA-1 服务端测试 5 项；
  - Chromium 浏览器 53 个用例；
  - `2f3b106` → 候选的 F0/F5 增量对照：0 差异；
  - 四个新反例：各自 rc 1，命中预定场景；
  - 外部 CDN 白名单核对；
  - HTTPS 前置检查契约。
- **不是全面通过。** 以下各项都是“待验（未测）”，从未计为通过：
  - WebKit：本机没有安装；
  - 独立 HTTPS 测试站：没有；
  - Mac Chrome、Windows Chrome/Edge、iPad Safari、测试版微信：本轮没有真机，也没有测试版构建。
- **没有改任何产品代码。** 本轮没有复现出需要修复的 PWA 缺陷，所以以下全部未动：
  - `app.py`、`api/`、`services/`、`static/`、`templates/`、`miniprogram/`；
  - 模型、迁移、依赖、部署工作流和配置。
- 新增内容只有两类：本目录下的工具与文档，以及一个测试文件 `tests/test_practice_pwa1_app.py`。
- 经负责人授权，作为 `2ff0d313` 之后的一个提交推送到 `claude/pwa-1-isolated-pilot`；未合并 main，未部署。PWA-2、防作弊调整、开放试点和 Electron 都没有启动。

## 1. 基线与范围

| 项 | 值 |
|---|---|
| 计划提交 | `2ff0d313`（父提交 `2f3b106e`），`git fetch origin codex/student-practice-pwa1-plan-20261219` 后核对 |
| 执行分支 | `claude/pwa-1-isolated-pilot`，从 `2ff0d313` 新建；全部改动是 `2ff0d313` 之后的一个提交（用 `git log -1 origin/claude/pwa-1-isolated-pilot` 核对） |
| 对照参照 | `2f3b106eafc90452ce3c8c8827a75ff6a99d3e11`（D1-0） |
| 运行环境 | Linux 容器，Python 3.13（仓库 `.venv`），Node 22，Playwright 1.63.0（仓库外 `NODE_PATH`），Chromium（`PLAYWRIGHT_BROWSERS_PATH`），没有 WebKit |
| 数据 | 每次运行都用临时 SQLite、注入配置、合成账号、模拟微信（拒绝真实 code，不请求 access token），只连回环 |

**开工前在 `2ff0d313` 上复跑任务书给的原验收命令。** 当时还没有任何 PWA-1 文件。

- `isolated_env.py selfcheck --worktree` 输出 `W6_D0_SELFCHECK_OK`。
- `run_d0.sh` 结果：63 PASS，`W6_D0_ALL_PASS`；渠道等 24 项（跳过 9）、C1 49 项、相关 Python 119 项、JS 60 项都是 OK；兼容 rc 0；四个原反例各 rc 1。
- 运行前后 `checkout_before/after.json` 相同，`git status --short --ignored` 相同。

**允许的改动范围（任务书 A 节）。** 新增文件如下。

| 文件 | 行数 | 作用 |
|---|---|---|
| `pwa1.py` | 86 | 命令入口：`selfcheck`、`serve`、`switch`、`check`、`browser`（开发用） |
| `pwa1_env.py` | 444 | 预设 F0–F6、导出与临时根、后端进程、信号转中断、证据扫描、输入清单 |
| `pwa1_child.py` | 280 | 子进程：合成种子（学生 a/b/c、特殊账号、教职工、作业、材料）、模拟微信 |
| `pwa1_selfcheck.py` | 270 | 隔离自检与关闭演练（24 项） |
| `pwa1_serve.py` | 150 | 人工复验用的单后端，以及 `switch` 切换预设 |
| `pwa1_https.py` | 170 | HTTPS 渠道契约与启动前检查；设备状态只能由人工行改变 |
| `pwa1_qr.py` | 114 | 从页面绘制的二维码模块解码（模拟手机摄像头，不留服务端钩子） |
| `pwa1_browser.py` / `.cjs` | 337 / 1685 | 浏览器监督进程 / Playwright 驱动（F、I、L、S 共 53 例；`--list` 列出声明的用例） |
| `pwa1_probe.py` | 198 | 增量对照的取值探针（试点表面、学习桌接口、小程序、旧链接） |
| `pwa1_compare.py` | 208 | `2f3b106` → 候选，F0 对 F0、F5 对 F5，没有允许清单 |
| `pwa1_mutations.py` | 115 | 四个新反例（只在测试副本里打补丁） |
| `pwa1_check.py` | 803 | 一键本机验收、三类失败的区分、清理与证据检查 |
| `tests/test_practice_pwa1_app.py` | 246 | 5 项服务端测试：预设矩阵、撤销、清单状态表、非试点页面不变、小程序字段 |
| `DEVICE_CHECK.md`、本报告、`examples/` | — | 人工复验单、报告、脱敏示例 |

## 2. 复跑命令

变量 `P`、`PW`、`PB` 分别是 Python 3.13、仓库外 Playwright 的 `node_modules`、浏览器目录，都写绝对路径。系统临时目录必须在仓库外。

```bash
set -eu
O=docs/reviews/student-practice-w6-20261218/d0
N=docs/reviews/student-practice-pwa1-20261219
T=$(mktemp -d); mkdir -p "$T/home" "$T/tmp"
export PRACTICE_PYTHON="$P" NODE_PATH="$PW" PLAYWRIGHT_BROWSERS_PATH="$PB" PYTHONDONTWRITEBYTECODE=1
# 用已安装的 Google Chrome 时可设 PRACTICE_BROWSER_CHANNEL=chrome；用 Playwright 自带 Chromium 时不设

# 原基线（与任务书相同）
git status --short --ignored > "$T/before"
HOME="$T/home" TMPDIR="$T/tmp" "$P" -B "$O/isolated_env.py" selfcheck --worktree
HOME="$T/home" TMPDIR="$T/tmp" bash "$O/run_d0.sh" "$T/d0"
cmp "$T/d0/checkout_before.json" "$T/d0/checkout_after.json"
git status --short --ignored > "$T/after"; cmp "$T/before" "$T/after"

# PWA-1 一键复跑（check 内部会再跑一遍原基线，不依赖上面的结果）
git status --short --ignored > "$T/before-pwa1"
HOME="$T/home" TMPDIR="$T/tmp" "$P" -B "$N/pwa1.py" selfcheck --out "$T/isolation"
HOME="$T/home" TMPDIR="$T/tmp" "$P" -B "$N/pwa1.py" check --worktree --out "$T/pwa1"
git status --short --ignored > "$T/after-pwa1"; cmp "$T/before-pwa1" "$T/after-pwa1"
```

可选参数和输出：

- `check --ref <commit>`：在仓库外的共享克隆里，用该提交自带的工具跑 `check --worktree`，本仓库不检出任何东西。
- `--require-webkit`：WebKit 启动不了时算环境阻塞（rc 2），而不是“待验”。
- `PRACTICE_PWA1_HTTPS_CONFIG=<json>`：额外检查独立 HTTPS 测试站。
- 结果写在 `$T/pwa1/summary.md` 和 `summary.json`，每步的日志与证据放在同一目录。

**退出码。** 同时出现多种情况时，1 优先于 3，3 优先于 2。`check` 的任何一步都不会只凭退出码或关键词判通过，每步都要读自己的证据。

| rc | 最后一行 | 含义 |
|---|---|---|
| 0 | `PWA1_LOCAL_PASS` | 本机必需项全部通过、无残留；列出“待验”项 |
| 1 | `PWA1_TEST_FAILED <步骤>`（含 `PWA1_REQUIRED_MISSING`） | 测试、对照、反例失败，或缺必需文件 |
| 2 | `PWA1_ENV_BLOCKED <步骤>` / `PWA1_LOCAL_PARTIAL` | 前提缺失（Python 模块、git、bash、node、playwright、Chromium）、某步无法运行、被中断，或用 `--skip` 跳过了步骤 |
| 3 | `PWA1_CLEANUP_FAILED <项>` | 检出目录有变化、临时根/进程/浏览器目录残留，或证据里出现登录材料 |

## 3. 一键验收结果（最终一轮）

运行：`check --worktree --out <仓库外目录>`，代码为最终版本，候选为当前工作区。

| 步骤 | 内容 | 状态 | 秒 | 证据中的实际数值 |
|---|---|---|---|---|
| `pwa1_selfcheck` | 隔离自检 | 通过 | 37.1 | PWA1_SELFCHECK_OK, 24/24 checks true |
| `d0_acceptance` | 原 D0/D1-0 验收（run_d0.sh 原样） | 通过 | 304.8 | 63 PASS, W6_D0_ALL_PASS, 24(9 skipped)/49/119/JS 60, compat rc 0, 4 D0 counterexamples rc 1 |
| `pwa1_server_tests` | PWA-1 服务端测试 | 通过 | 6.5 | Ran 5 tests, OK, PRIVATE_CONFIG_OK |
| `browser_chromium` | 浏览器 Chromium | 通过 | 271.0 | PWA1_BROWSER_OK, 53/53 declared cases passed, 260.9s |
| `browser_webkit` | 浏览器 WebKit | 待验（未测） |  | 本机未安装 WebKit（Playwright 报可执行文件不存在），准备方法见 §7 |
| `compare_clean` | 增量对照 2f3b106 → 候选 | 通过 | 66.8 | PWA1_COMPARE_CLEAN: F0 vs F0 and F5 vs F5, 0 differences over {'responses': 249, 'db': 184, 'c1_cases': 6, 'pwa1_values': 89} |
| `counterexample_install_flag_leaks` | 新反例 install_flag_leaks | 通过 | 58.8 | PWA1_COUNTEREXAMPLE_CAUGHT install_flag_leaks in F5: pwa1_probe.c.practice.html_sha256 |
| `counterexample_old_link_wrong_passage` | 新反例 old_link_wrong_passage | 通过 | 58.5 | PWA1_COUNTEREXAMPLE_CAUGHT old_link_wrong_passage in F0: pwa1_probe.old_link.reading.after_login |
| `counterexample_today_value_changed` | 新反例 today_value_changed | 通过 | 62.1 | PWA1_COUNTEREXAMPLE_CAUGHT today_value_changed in F0: pwa1_probe.a.mp.today |
| `counterexample_c1_error_only_when_on` | 新反例 c1_error_only_when_on | 通过 | 69.1 | PWA1_COUNTEREXAMPLE_CAUGHT c1_error_only_when_on in F5: compat_probe.c1.blank |
| `legacy_cdn_hosts` | 外部 CDN 白名单核对 | 通过 |  | 5 hosts all referenced on 2f3b106e (templates/static); aborted in this run: ['cdn.jsdelivr.net', 'cdnjs.cloudflare.com', 'images.unsplash.com'] |
| `https_contract` | HTTPS 启动前检查契约 | 通过 |  | READY for a correct test config, REFUSED for 9 wrong configs, devices still 待验 |
| `https_site` | 独立 HTTPS 测试站 | 待验（未测） |  | 未设置 PRACTICE_PWA1_HTTPS_CONFIG，HTTPS 设备运行不启动 |
| `devices` | 设备 | 待验（未测） |  | Mac Chrome、Windows Chrome/Edge、iPad Safari、测试版微信 |

清理：临时根已删除 True；无残留进程 True；无残留浏览器目录 True；检出目录逐字节不变 True；证据干净 True。运行前后 `git status --short --ignored` 相同。总用时 943.5 秒（约 16 分钟），最后一行 `PWA1_LOCAL_PASS`，rc 0。

## 4. F、I、L、S 场景实测（全部为脚本，Chromium，合成账号）

每个用例都用独立的浏览器上下文（相当于独立配置），只有专门测同一配置多窗口的用例例外。请求只允许发往回环测试源。下面三类情况都判失败：

- 发起文档、fetch、XHR、事件流、WebSocket 或 manifest 请求；
- 应用入口页发出任何外连；
- 访问白名单以外的主机。

原网页本来就引用 5 个外部 CDN 主机，测试中全部被拦截（不会真的请求）。见 §6.3。

**F 预设（9 例）**

| 编号 | 预设 | 结果 | 断言要点 |
|---|---|---|---|
| F0 | 全关 | 通过 | 原网页、无安装、无扫码，课堂可进 |
| F1×3 | 学习桌关 / 名单空 / 名单格式错 | 通过 | 都等同全关，没有半开状态 |
| F2 | 仅学习桌 | 通过 | A 看到 W5 学习桌，经典入口可用，无安装与扫码 |
| F3 | 学习桌 + 安装 | 通过 | A 可打开安装说明；口令错误仍保留应用目标；无扫码 |
| F4 | 学习桌 + 扫码 | 通过 | 指定扫码入口可用，应用入口回落 |
| F5 | 全开 | 通过 | 只有 A 有安装与扫码；C 与教职工仍是原网页 |
| F6 | A+B → 撤 A → 撤名单 → 全关 → 恢复 | 通过 | 每一步的能力与落点 |

**I 安装体验与前端状态（13 例）**

| 编号 | 结果 | 断言要点 |
|---|---|---|
| I1 | 通过 | manifest（id = start_url = scope = `/practice/app/`）、192/512 图标与 180 Apple 图标；私有且 no-store；无 Service Worker 和缓存 |
| I2 | 通过 | 从 `/practice` 的可见链接打开；键盘可达，Esc 关闭后焦点回到链接 |
| I3 | 通过 | 没有安装事件时：手动说明、无安装按钮，学习不受影响 |
| I4 | 通过 | 可选脚本加载前就到达的安装事件被保留；每次点击只弹一次 |
| I5 | 通过 | 拒绝、接受但未安装、已安装三种事件 |
| I6 | 通过 | 已安装（独立窗口或相关应用）时不显示说明，任务可用 |
| I7 / I8 | 通过 | 安装脚本失败或延迟 3 秒：任务照常加载、可打开 |
| I9 | 通过 | 微信、iPhone、Android 浏览器显示对应的手动说明 |
| I10 | 通过 | 断网再恢复：只有提示，不重载、不跳转、不换身份 |
| I11 | 通过 | manifest 可达但任务列表失败：有重试按钮，不误报恢复 |
| I12 | 通过 | 任务列表超过 4 秒：先显示等待提示，再出任务；只发一次请求，不重载 |
| I13 | 通过（观察） | 无头 Chromium 不给原生安装提示，只有手动说明。真实浏览器是否给提示，见设备单 |

**L 登录、恢复与旧作业回跳（22 例）**

| 编号 | 结果 | 断言要点 |
|---|---|---|
| L1a–e | 通过 | 安装后首开：匿名 → 登录 → 应用学习桌。会话有效直接进入。会话中途失效 → 带应用目标登录 → 返回。应用内退出回应用登录页，后退看不到学习桌。普通网页 `/logout` 不变 |
| L2 | 通过 | 同一配置两个窗口：一处退出，另一处落到登录页（next=应用）。之后 B 登录，旧窗口不会显示 A 的内容。独立配置 C 仍是 A |
| L2b | 通过 | 别的账号登录后旧窗口回来：409 → 以新账号重新进入 |
| L2c | 通过 | 旧窗口正在播放听力：另一窗口退出后，旧窗口先暂停音频再离开试卷，落到原入口 `/practice`，不留 A 的任何内容。同一配置里 B 随后登录时，旧窗口跟随显示 B 自己的学习桌（登录共享，现有语义，见 §8） |
| L3 | 通过 | manifest GET/HEAD：本人 200、他人 409、未登录 401、无资格 404 |
| L3b | 通过 | 撤名单、撤安装、进入课堂：开着的应用窗口回到原网页；原网页和课堂照原路径可用 |
| L4a | 通过 | 扫码：页面与手机核对码一致、姓名打码；确认后进入应用 |
| L4b | 通过 | 扫码后手机取消 → 页面显示“已在手机上取消”；之后确认被拒 |
| L4c | 通过 | 确认后、浏览器消费前取消 → 不登录 |
| L4d | 通过 | 过期 → 页面显示已失效，手机被拒；刷新后可重扫 |
| L4e | 通过 | 刷新使旧码作废（手机端为中性提示），标签页被替换 |
| L4f | 通过 | 第二个手机账号不能接管或确认已扫的码 |
| L4g | 通过 | 服务重启结束未完成的请求；页面为中性提示，手机被拒 |
| L4h | 通过 | 回到口令登录即结束请求；手机端换号 |
| L5a | 通过 | 匿名点旧剑桥链接 → 403 → “账号登录” → 回到同一段落（题号与导出材料一致）；只交一次，刷新回读，教师可见 |
| L5b | 通过 | 其他学生打不开、回读不到、也交不了 A 的旧链接 |
| L5c | 通过 | 过期机经链接：已登录 → 恢复页 → 当前作业；匿名 → 登录 → 恢复页 |
| L6 | 通过 | 未绑定、停用、无档案、档案已删、名单外、教师、管理员、家长：分别测账号登录、手机确认资格、学习桌和材料权限。未绑定学生可正常登录应用，扫码确认 403；非学生不获学生资格 |

**S 学习流程与原系统保护（9 例）**

| 编号 | 结果 | 断言要点 |
|---|---|---|
| S1 | 通过 | 首页、作业、复盘、词汇、模考、设置、题库；78 个同源链接逐个打开；只出现本人任务 |
| S2 | 通过 | 题库 → 段落 → 作答 → 交卷 → 复盘 → 返回，从应用入口和普通学习桌各走一遍 |
| S3 | 通过 | 指定作业：刷新后草稿恢复，学习桌显示“进行中”，交卷后为 done；同材料自主练习单独计次；明确重做后轮次为 [1, 2] |
| S4 | 通过 | 两个窗口开同一作业：第二次交卷不覆盖，只有一次提交，第二个窗口提示“另一页已更新本次练习” |
| S5 | 通过 | 回执丢失：页面按轮次核对回执并恢复。请求未到达：一键“重试本次交卷”。都不重复计次 |
| S6 | 通过 | 听力作业：合成音频播放约 1.5 秒，只有第 2 节；试卷自带的返回按钮回到应用学习桌，作业行仍在 |
| S7 | 通过 | 词汇任务：本人打开后直接进入第一个词（“看过 · 下一词”，合成词本 4 个词）；看过一个词后进入第 2 个，刷新后停在第一个未看的词（第 2 个）。他人打不开页面，也读不到进度接口 |
| S8 | 通过 | 雅思模考：两步进入、会话、计时 3599 → 3597，刷新后仍是 3597（不重置）、不新增会话；监考状态正常应答、未锁定（合成模考的监考模式为 off）；F5 下扫码入口存在，但模考中扫码登录被拒（提示模考进行中）；提交阅读后会话为 submitted，第二次提交返回 already_submitted、不重复计；成绩页显示综合 Band；提交后监考状态为 off（现有规则）；全程没有安装控件 |
| S9 | 通过 | 已发布小程序（学生详情、教师结果）读到的是网页写入的同一批记录 |

## 5. 兼容性

### 5.1 原基线保留

`check` 的 `d0_acceptance` 步骤不经修改地运行 `run_d0.sh`。它读取 63 条 PASS、`W6_D0_ALL_PASS`，以及各步骤日志里的实际计数：

- 渠道等 24 项（跳过 9 项，都是 Electron 规格门槛）；
- C1 49 项：其中 11 种合成作答 × W5 开/关 × 发布契约与新字段 = 44 项；
- 相关 Python 119 项；
- JS 60 项；
- 兼容 rc 0；
- 四个原反例（交卷 500、今日任务缺失、教师总题数 +1、阅读入库 +1）各 rc 1，命中各自原因。

PWA-1 的新测试单独放在 `tests/test_practice_pwa1_app.py`，由 `pwa1_server_tests` 运行，所以原有各计数不变。

### 5.2 增量对照 `2f3b106` → 候选

- 参照与候选分别导出到临时目录。
- 用同一份种子和同一密钥：参照库种子化后存为 `seed.json`，候选复用同一身份映射。
- 每个探针都用逐字节相同的初始库副本，业务日期、配置和场景顺序都相同。
- 探针：
  - D0 的 `compat_probe.py`：249 个网页与小程序响应、184 项数据库摘要、6 个 C1 情形、11 项语义值；
  - `pwa1_probe.py`：89 项取值，覆盖试点表面、学习桌接口、小程序今日任务与任务详情、旧链接回跳。
- 只规范化非业务随机量：任务令牌、所有者键、CSRF 值。时间与过期顺序、任务关联、得分都保留。
- **没有允许清单。** 任何叶子差异都算未解释差异。结果：F0 对 F0 为 0，F5 对 F5 为 0，`PWA1_COMPARE_CLEAN`。

### 5.3 新反例（各自单独运行）

| 反例 | 注入（只在测试副本） | 结果 |
|---|---|---|
| `install_flag_leaks` | 安装开关误改名单外学生的 `/practice` | rc 1，F5 命中 `pwa1_probe.c.practice.html_sha256` |
| `old_link_wrong_passage` | 旧链接登录后回到错误段落 | rc 1，F0 命中 `pwa1_probe.old_link.reading.after_login` |
| `today_value_changed` | 今日任务字段仍在，但 `planned_minutes` +5 | rc 1，F0 命中 `pwa1_probe.a.mp.today` |
| `c1_error_only_when_on` | 学习桌开启时教师/家长路径的 `wrong_count` +1 | rc 1，F5 命中 `compat_probe.c1.blank` |

判定规则：

- 只有 rc 1、在预定预设里命中预定场景、残留检查通过、探针观测量不低于下限，才算拦截成功。
- 环境失败（`PWA1_COMPARE_BLOCKED`）记为环境阻塞，不算拦截。
- 有差异但没命中预定场景，记为 `WRONG_REASON`，算测试失败。

## 6. 关闭演练与清理

### 6.1 运行器级

- `pwa1_selfcheck` 的 24 项检查覆盖以下内容：
  - 正常停止、强杀子进程、启动到一半失败（退出码 70，不报就绪，端口关闭）、定时退出、SIGTERM、`serve` 的 Ctrl-C；
  - 每次运行身份都不同；
  - 就绪行不含凭据；
  - 三项 HTTPS 拒绝：缺配置、正式域名、非测试源；
  - 本地服务从不标记设备。
- 浏览器监督进程把 SIGTERM/SIGHUP 转成中断，按进程组结束驱动与浏览器，然后删除短路径浏览器目录，并核对没有残留进程。

### 6.2 `check` 级

- **意外演练（自检阶段 SIGTERM）。** 第一版判为 `PWA1_CLEANUP_FAILED`（rc 3）：子后端还在退出途中就被残留检查看到了。
  - 修复：停止时等整个进程组清空（45 秒后 SIGKILL），残留检查再给 20 秒收尾时间。
  - 同一轮里临时根已删除，检出目录不变，证据干净。
- **一轮完整运行的残留误报。** 我自己的监视命令（`tail …/<out>.out`）含有证据目录前缀，被当成残留。
  - 修复：进程标记改为 `<目录>/`。所有步骤的命令行都带 `<out>/<step>` 或 `<work>/`。
- **计划内中断演练（D0 阶段 SIGTERM）。** 进入 `run_d0.sh` 75 秒后对 `check` 发 SIGTERM，当时 D0 有 4 个相关进程在跑。结果：rc 2，`PWA1_ENV_BLOCKED interrupted`；临时根已删除；无残留进程（2 秒后复查为 0）；无浏览器目录残留；检出目录不变；证据干净。
- 每轮最后都检查四项：临时根已删除；无残留进程；无残留浏览器目录（`/tmp/pwa1c-*`、`pwa1w-*`）；检出目录逐字节不变。还会扫描证据中的二维码内容、Bearer 令牌和模考会话令牌。各步骤自己也用本次运行的秘密逐项扫描。

### 6.3 外连

- 原网页在 `2f3b106` 上就引用 5 个外部主机，`git grep` 在 templates/static 中确认过：
  - `base.html` 的 Bootstrap、jQuery、Popper 走 `cdn.jsdelivr.net`，Font Awesome 走 `cdnjs.cloudflare.com`；
  - `exam.css` 引用 `images.unsplash.com`；
  - 管理预览页引用 `unpkg.com` 和 `cdn.tailwindcss.com`。
- 测试中这些请求全部被拦截。本轮实际出现的是 jsdelivr 的 script 与样式表、cdnjs 的样式表、unsplash 的图片。
- 被测流程在没有这些资源时都能完成，但原网页的视觉效果不在本轮断言内。
- 应用入口 `/practice/app/` 与 W5 学习桌没有任何外连。

## 7. 设备与外部依赖

| 项 | 状态 | 说明 |
|---|---|---|
| Chromium（Playwright，无头） | 已测通过 | 53/53 |
| WebKit（Playwright） | 待验（未测） | 本机未安装。准备方法：在仓库外运行与已装 Playwright 同版本的 `npx playwright install webkit`（Linux 还需 `install-deps webkit`），然后设置 `PLAYWRIGHT_BROWSERS_PATH` 并重跑。WebKit 通过也不能代替 iPad Safari |
| HTTPS 启动前检查契约 | 已测通过 | 一次性测试 CA：正确配置 READY；9 种错误配置各自 REFUSED（不覆盖主机的证书、其他信任根、不匹配的私钥、正式域名、未列出的主机、http、未声明隔离、缺配置、所有人可读的私钥）；READY 后设备行仍为待验 |
| 独立 HTTPS 测试站 | 待验（未测） | 没有获批的测试站；`https_site` 不启动 |
| Mac Chrome | 待验（未测） | 无真机。可用本机 `serve` 在回环上做（见 DEVICE_CHECK.md） |
| Windows Chrome / Edge | 待验（未测） | 同上 |
| iPad Safari | 待验（未测） | 需要独立 HTTPS 测试站 |
| 测试版微信 | 待验（未测） | 需要另行批准的同环境测试构建 |
| 系统级安装、图标冷启动 | 待验（未测） | 只能人工操作 |

下一位执行者的步骤见 `DEVICE_CHECK.md`：开始前检查、`serve`/`switch` 启动与切换、关闭顺序、结果模板、各设备操作单、异常处理。

## 8. 观察（不是缺陷，留给负责人判断或 PWA-2）

1. 同一浏览器配置里各窗口共享登录状态。在一个窗口退出，其他窗口会在下次校验时落到登录页，且不会自动跟随之后登录的账号（L2）。这是现有语义，本轮保留，没有改动。
2. 撤销后，已经开着的应用窗口要等下一次复核才离开：聚焦、切回、pageshow，或应用范围内最多 60 秒（L3b）。空闲窗口最多停留约 60 秒。
3. 无头 Chromium 不给原生安装提示（I13）。真实 Chrome/Edge 是否给出，要在设备单上记录。
4. 模考进行中扫码登录会被拒绝，并提示模考进行中（S8）。这符合现有 `_busy` 语义。防作弊相关观察留给 PWA-2。
5. 同一配置的旧窗口在试卷页上退出后会落到 `/practice`。之后同一配置里另一个账号登录，它会跟随显示新账号自己的学习桌（L2c）。这同样是现有的登录共享语义：只显示新账号本人的内容，不残留上一账号。是否要求旧窗口停在登录页，由负责人决定。
6. 首页最多显示 3 个任务（草稿优先），其余任务在“查看全部”（`#tasks`）里。最初版本的 S6 依赖前面用例先完成的作业，单独运行时找不到听力作业行。已改为首页没有时进入 `#tasks`，用例不再依赖执行顺序。

## 9. 需负责人决定

1. `PWA1_LOCAL_PASS` 是否必须包含 WebKit。目前缺 WebKit 记为待验；加 `--require-webkit` 后记为环境阻塞。
2. 独立 HTTPS 测试站和测试版微信构建是否立项。没有它们，iPad 与微信两行无法验收。
3. 原网页的外部 CDN 依赖（§6.3）：开放试点前是否改为自托管。这属于产品改动，本轮未做。
4. 撤销的生效延迟（最多约 60 秒）是否可以接受；同一配置的旧窗口跟随新登录账号（§8 第 5 条）是否保留。
5. `tests/test_practice_pwa1_app.py` 是否加入 CI。目前它只由 `pwa1.py check` 运行，D0 的原计数不变。

## 10. 遗留问题与风险

- 上面四类设备、WebKit、HTTPS 测试站都是待验。本机通过不等于全面通过。
- 增量对照只覆盖 F0 与 F5 两个预设；F2、F3、F4、F6 由服务端测试和浏览器用例做定向断言。
- 公开仓库里有硬编码秘密的风险：`config.py` 的微信 secret 回退值、`api/tts.py` 的讯飞凭据。本轮没有改动或读取，按任务书只记录风险；是否轮换由负责人决定。
- 运行时长约 16 分钟（943.5 秒）（见 §3），大部分花在 D0 原基线和五次对照上。
- `--ref` 模式验证过两种情况：
  - 缺必需文件时明确失败：对 `2f3b106e` 返回 rc 1、`PWA1_REQUIRED_MISSING`；
  - 完整流程：在仓库外的临时克隆里，用当前工作区做了一个一次性提交（只存在于该克隆，从未进入本仓库，也没有推送），对它跑 `check --ref`。被测提交用自带工具完整跑完，结果与 §3 相同：Chromium 53/53，对照 0 差异，四个反例都命中，最后一行 `PWA1_LOCAL_PASS`，外层 rc 0，`ref_summary.json` 的 `cleanup_problems` 为空，临时克隆前后 `git status --short --ignored` 相同，没有残留的 `pwa1-ref-*` 目录。
  - 本报告随 PWA-1 文件一起提交推送后，Codex 可以直接对该提交运行 `check --ref <commit>` 验收。

## 11. 提交清单

均在分支 `claude/pwa-1-isolated-pilot` 上 `2ff0d313` 之后的一个提交里，经负责人授权推送。没有任何产品文件、配置、依赖、迁移或部署流程被修改。

新增：测试工具（`docs/reviews/student-practice-pwa1-20261219/`）

- `pwa1.py`（入口：selfcheck / serve / check）
- `pwa1_env.py`、`pwa1_selfcheck.py`、`pwa1_serve.py`、`pwa1_https.py`、`pwa1_qr.py`
- `pwa1_child.py`、`pwa1_probe.py`、`pwa1_compare.py`、`pwa1_mutations.py`
- `pwa1_browser.py`、`pwa1_browser.cjs`
- `pwa1_check.py`

新增：测试

- `tests/test_practice_pwa1_app.py`（只由 `pwa1.py check` 在导出副本中运行，不改 D0 原计数）

新增：文档与脱敏样例（`docs/reviews/student-practice-pwa1-20261219/`）

- `DEVICE_CHECK.md`
- `PWA_1_REPORT.md`（本文件）
- `examples/OPERATOR.example.md`
- `examples/browser_chromium_cases.example.json`
- `examples/check_summary.example.json`
- `examples/check_summary.example.md`
- `examples/compare_clean.example.md`
- `examples/counterexamples.example.md`
- `examples/device_and_https_status.example.json`
- `examples/serve_status.example.json`

修改：交接文档

- `docs/CODEX_HANDOFF.md`（顶部新增 PWA-1 当前事实）
- `docs/WORKLOG.md`（顶部新增一条记录）

不提交的内容：运行证据、临时根、浏览器目录都在仓库外（默认在系统临时目录下），每次运行后由 `check` 删除或留在 `--out` 指定的仓库外目录。
