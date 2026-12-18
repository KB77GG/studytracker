# W6 D0.1 验收报告（Claude 执行，交 Codex 独立验收）

- **基线**：`claude/w6-d0-preparation@70ee921`（D0，已推送，Codex 已复验）。D0.1 的全部改动作为它之后的一个提交，经负责人授权推送到同一分支。
- **对照主线**：`675e942`。
- **本轮边界**：只改了测试、隔离环境、CI 和设计文档。**没有改产品业务逻辑**，没有启动 Electron 工程，没有接触生产环境、真实学生数据或线上密钥，没有合并 main，没有部署，没有上传小程序。C1 的业务修复只写了方案（`C1_FIX_PROPOSAL.md`），没有改业务代码。
- **一键复跑**（证据目录必须在仓库之外）：

  ```bash
  PRACTICE_PYTHON=<python3.13 解释器> bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh <仓库外的证据目录>
  ```

  最后一行为 `W6_D0_ALL_PASS`，退出码 0。

## 1. 结论

| 要求 | 结果 |
|---|---|
| 1 Mac 兼容、干净仓库无残留 | 已不再依赖 `/proc` 和 GNU 工具。所有测试步骤在导出的沙箱目录里运行；仓库运行前后做全量快照比对（包括空目录、被忽略的文件和文件哈希）。干净克隆运行后：**0 个新增空目录、0 个被忽略文件**，工作区状态只剩本轮改动的文件。**没有真机 Mac 运行**（见 §5） |
| 2 精确预期差异 | 73 条规则、293 个原子变化，逐条写明字段、状态码、取值和来源阶段。只有一个场景的**全部**变化都在规则里列出时，才算 EXPECTED；规则里写了但没出现的项会被报告。场景名不再决定任何结果 |
| 3 数据库差异判失败 | 157 个数据库键（任务状态、阅读和听力的实际分数、提交数量、逐题结果、尝试记录、每张表的行数）。规则表以外的任何差异都会让结果为 UNEXPECTED |
| 4 四个反例 | 四个反例全部返回 **1**，并且 C1 在同一次运行中仍然存在（每个反例都核对了 4 个 C1 用例）。见 §3 |
| 5 C1 旧版小程序兼容测试 | 6 个用例 × 2 项测试 + 判分基准核对 = 13 项，覆盖全空、混答、全对、全错、重做和听力混答。错题数、题号和明细一起比对。现在有 4 项标为“预期失败”（C1 未修）；把修复方案临时打进去之后，这 4 项变成“意外通过”，compat 退出码变为 0。业务修复单独提交，等待 Codex 验收 |
| 6 渠道隔离设计 | `CHANNEL_ISOLATION.md` 补充了登录前入口识别、登录后账号资格、扫码确认、暂停准入、过低版本和双名单行为。D1 测试改为按能力逐项启用：6 项能力，9 项测试（D0 跳过的 3 项 + 新增 6 项） |

## 2. 一键复跑结果（干净克隆，Linux，Python 3.13，Node 22）

做法：从本地仓库重新克隆，检出 `70ee921`，只覆盖本轮全部 20 个改动文件（含本报告）；运行前没有空目录，也没有被忽略的文件。前后共跑了 3 次干净克隆：第 1 次发现两处日志核对不够精确（已修：已知问题改为整行逐字比对，见 §2；C1 是否存在改为逐个用例核对，见 §3）；第 2、3 次全部通过。下面是第 3 次（最终文件集）的结果。

```
PASS portability_lint (rc=0)
PASS isolated_env_selfcheck_worktree (rc=0)
PASS isolated_env_selfcheck_main (rc=0)
PASS compat_main_vs_candidate (rc=2)
PASS compat_c1_is_the_only_known
PASS counterexample_web_submit_500 (rc=1)               + _caught
PASS counterexample_mp_today_drops_tasks (rc=1)         + _caught
PASS counterexample_teacher_total_plus_one (rc=1)       + _caught
PASS counterexample_reading_submission_plus_one (rc=1)  + _caught
PASS counterexample_<4 个反例>_with_c1_<blank|listening_mixed|mixed|redo>_present   (16 项)
PASS c1_fix_preview_compat (rc=0)
PASS d0_new_tests (rc=0)               Ran 37 tests  OK (skipped=9, expected failures=4)
PASS c1_contract_expected_failures
PASS c1_fix_preview_tests (rc=1)       FAILED (unexpected successes=4)
PASS c1_fix_preview_flips_exactly_the_c1_markers
PASS w0_w5_related_tests (rc=0)        Ran 119 tests OK
PASS client_js_tests (rc=0)
PASS mutation_naive_desktop_list (rc=1)
PASS mutation_spoofed_desktop_header (rc=1)
sandbox side effects (deleted with the sandbox, never in the checkout):
  added dir static/azure_tts_cache
  added dir static/tts_cache
PASS no_leftover_processes (rc=0)
PASS sandbox_removed
PASS checkout_unchanged (rc=0)   identical (every path, empty directories included)
W6_D0_ALL_PASS          41 PASS / 0 FAIL, real 4m21s, rc=0
```

运行后，在干净克隆中：`find . -type d -empty`（不含 `.git`）的输出为空；`git status --short --ignored` 与运行前逐行相同，只有覆盖进去的 20 个文件，没有任何 `!!` 行。

compat 主线与候选对比（本次运行）：

| 项 | 数值 |
|---|---|
| 场景 | 249 个：92 个完全相同；157 个有差异，全部被精确规则解释（717 个原子变化），0 个 UNEXPECTED |
| W5 开关打开后的对比 | 10 行，全部 EXPECTED |
| 语义值 | 11 项。1 项 KNOWN_ISSUE（C1，小程序教师端）；1 项 EXPECTED（网页教师端，W4 有意改动） |
| 数据库 | 157 个键；4 个差异全部对应精确规则（3 条 W4.3-6 机经逐次快照、1 条 `practice_submission_attempt` 行数 19→22） |
| 已知问题 | 恰好 5 项，全部属于 C1：`semantic teacher.mp.homework_result.attempt_history.first_attempt, c1 blank, c1 listening_mixed, c1 mixed, c1 redo`。`run_d0.sh` 按整行逐字比对，多一项或少一项都会失败 |
| 残留 | 主线和候选两次运行：子进程、端口、临时目录、仓库状态都干净；非本机网络连接 0 次；微信接口全部走模拟 |

刷新后的证据文件：`evidence/compat_diff.json`（第 2、3 次运行结果逐字节相同；已检查：不含令牌、签名链接、个人路径或线上域名）。

## 3. 反例验证结果

`mutations/compat_mutations.py` 只在 compat 子进程里给应用打补丁，仓库代码不变。

| 反例 | 退出码 | 抓到它的行（`run_d0.sh` 用正则核对） | 未解释变化 | C1 同时存在 |
|---|---|---|---|---|
| 网页交卷 200→500 | 1 | `UNEXPECTED response <渠道>.web.submit_reading_assignment_legacy_page: status 200 -> 500` | 546 条（交卷页、交卷后状态、小程序阅读任务，以及数据库里的尝试和阅读记录全部随之变化） | 4/4 |
| 小程序今日任务删掉 `tasks` | 1 | `UNEXPECTED response <渠道>.mp.tasks_today: json- $.tasks` | 423 条 | 4/4 |
| 教师端总题数 +1 | 1 | `UNEXPECTED (semantic\|c1) …: value~ …total_count: 13 -> 14` | 73 条（语义值和 6 个 C1 用例） | 4/4 |
| 阅读提交数量 +1 | 1 | `UNEXPECTED db count:reading_test_submission: db~ $: N -> N+1` | 138 条（阅读记录、任务和行数） | 4/4 |

“C1 同时存在”的判定是：C1 本身带来的每一个取值变化（主线 → `c1_transform(主线)`），在这次运行的候选结果里都还在。检查时逐个用例进行，并打印 `C1_PRESENT <用例>`。对于“教师端总题数 +1”，故障和 C1 落在同一批响应上，所以这些 C1 用例从 KNOWN_ISSUE 变成了 UNEXPECTED；`C1_PRESENT` 仍然证明了 C1 在。**任何一个反例都不会因为 C1 是已知问题而被放行**：退出码 2 只在“已知问题恰好是这 5 项 C1、并且没有任何 UNEXPECTED”时才会出现。

## 4. 逐项说明

### 4.1 Mac 兼容和仓库残留（要求 1）

- **残留的根因**：`api/tts.py:24` 和 `api/azure_tts.py:17` 在 import 时执行 `os.makedirs(...)`，位置在仓库的 `static/` 下。任何测试只要加载应用，就会建出这两个空目录。本轮不改产品代码，所以处理方式是：**每一个测试步骤都在 `git ls-files` 导出的沙箱目录中运行**。这两个目录只会出现在沙箱里，结束时随沙箱一起删除，并打印在 “sandbox side effects” 中。
- **没有靠“忽略”来过关**：`checkout_guard.py snapshot` 记录仓库里每一个路径（目录、文件、链接，只排除 `.git` 本身）的类型、权限、大小、修改时间和 SHA-256，再加上 git HEAD、`status --ignored`、stash 和 worktree 列表。运行前后逐项比对，多出一个空目录或一个被忽略的文件，`checkout_unchanged` 都会失败。
- **跨平台**：
  - 新增 `checkout_guard.py`，只用 Python 标准库。进程检查从读 `/proc` 改为 `ps -A -ww -o pid= -o command=`（macOS 和 Linux 都有）；导出用 `git ls-files` 加 Python 复制，不再依赖 GNU `cp --parents` 或 `tar` 的选项。
  - `isolated_env.py` 不再读取 `/proc`，并用 `PYTHONUTF8=1` 代替 `LANG=C.UTF-8`（并非每台 macOS 都有这个 locale）。
  - `run_d0.sh` 只用 bash 3.2 的语法：没有关联数组、`mapfile` 或 `${x,,}`，也不用 GNU 的 `timeout`、`sed -i`、`stat -c`、`readlink -f` 或 `sha256sum`。`portability_lint` 步骤把这些写法作为规则，扫描全部 D0 脚本。shellcheck 0.12（warning 级）0 条告警。
- 证据目录在仓库内时，脚本会直接拒绝运行（`guard outside`），避免证据本身成为残留。

### 4.2 精确的预期差异（要求 2）

- 比对单位是原子变化：状态码、跳转地址、`no-store`、标题、表单，以及 JSON 每个路径的增加、删除或改变（带具体取值）。HTML 只记录“结构变了”（见 §5 风险 4）。
- `compat_rules.py` 共有 73 条规则、293 个原子变化，每条都写明场景、原因和来源阶段（W0 有 17 条，W1 至 W5 各有若干），全部经过人工审计。规则按“通用场景名”匹配（plain/w5/desktop 三类学生共用一条规则），但必须逐项列出全部变化：
  - 场景里有一个变化不在规则中，就是 UNEXPECTED；
  - 规则里写了、实际没出现的项，会记入 `stale_rule_items`。修复 C1 时应同步删除这类过期项（见方案第 5 节）。
- 语义值和数据库按具体取值比对，例如 `value~ $.wrong_count: 13 -> 0`。

### 4.3 数据库差异判失败（要求 3）

`compat_probe.db_digest()` 用原生 SQL，只读主线也有的列，记录以下内容：
- 每个合成任务的状态、学生是否已提交、正确率、完成率、实际用时；
- 阅读和听力提交的试卷、各项计数、正确率、雅思分数、完成率、时长、尝试次数、答案、错题题号和逐题结果；
- 每一次尝试记录；
- 每张表的行数。

精确规则之外的任何数据库差异都会让退出码变为 1。新表（扫码登录、课堂授权、练习轮次）只允许在主线没有该表时出现。

### 4.4 C1 旧版小程序兼容测试（要求 5）

`tests/test_practice_c1_legacy_contract_app.py` 走已发布小程序的接口：学生用 Bearer 交卷，教师端读作业结果和作业列表，家长端读任务详情。断言的依据是已发布页面实际读取的字段（文件头注明了小程序源码行号）。

| 用例 | 主线家长端（尝试列表 wrong_count / 明细数） | 候选（未修） |
|---|---|---|
| 全空（阅读 13 题） | 13 / 13 | **0 / 0**，blank_count 13。家长页显示“全部答对” |
| 混答（5 对、4 错、1 空、3 未答） | 8 / 8 | **4 / 4**，blank_count 4 |
| 全对 | 0 / 0 | 0 / 0（只新增了字段） |
| 全错 | 13 / 13 | 13 / 13（只新增了字段） |
| 重做（第一次全空，第二次混答） | 13 / 13，8 / 8 | **0 / 0，4 / 4** |
| 听力混答（10 题） | 7 / 6 | **2 / 2**，blank_count 5 |

`summary.wrong_total` 在候选中仍然是主线的值，所以同一个家长页面上会出现前后矛盾。教师小程序页面只渲染 `practice_result`，这部分与主线相同；变化在 `attempt_history`、`attempt_overview`，以及家长端的 `attempts[].wrong_count / wrong_details`。

每个用例有两项测试：
- `test_<用例>_published_contract`：要求与主线完全一致。全空、混答、重做、听力混答这 4 项标为 `expectedFailure`。
- `test_<用例>_only_c1_differs`：实际结果只能等于主线，或者等于 C1 模型。`teacher_result.practice_result`、作业列表和家长汇总必须始终等于主线。

另有 `OracleTest`，把判分基准和主线实测的数字核对一遍。

修复方案 `C1_FIX_PROPOSAL.md`：
- `wrong_count` 和 `wrong_details` 恢复主线语义（含未答）；
- 新增 `answered_wrong_count`、`blank_count`、`blank_details`，明细增加 `order` 和 `is_blank`；
- 网页 `tasks.html` 改读新字段；
- 不改小程序、不改表结构、不改 `practice_result`，回退只需一次 revert。

预演（`mutations/c1_fix_preview.py`，只在测试进程里打补丁）的结果：4 项 expectedFailure 全部变成意外通过，其余测试照常通过；compat 加上方案列出的 2 条规则后退出码为 0。

### 4.5 渠道隔离设计修订（要求 6）

`CHANNEL_ISOLATION.md`：
- 第 2 节：判定顺序表（开关 → 版本 → 暂停 → 未登录 → 非学生 → 名单外 → 学习桌）。
- 第 3–8 节：登录前入口识别、登录后账号资格、暂停准入、过低版本、扫码确认、双名单。
- 第 10 节：逐项启用的顺序。

测试 `tests/test_practice_channel_isolation_app.py`：
- 去掉了原来“模块存在就整组启用”的跳过条件。`services/practice_channel.CAPABILITIES` 每声明一项能力，就只解除这一组测试的跳过：

  | D1 步骤 | 能力 | 测试数 |
  |---|---|---|
  | D1.1 | entry | 1 |
  | D1.2 | eligibility | 3 |
  | D1.3 | pause | 1 |
  | D1.4 | min_version | 1 |
  | D1.5 | qr | 2 |
  | D1.6 | dual_list | 1 |

- D0 跳过的 3 项分别归入 eligibility、pause、qr。
- 新增的 `DesktopCapabilityGateTest` 现在就运行：声明的能力必须是已知的，前置能力必须已经声明；`app.py`、`api/`、`services/` 中除 `practice_channel.py` 外，不允许读取 `PRACTICE_DESKTOP_*`。
- 测试本身的核验（只在开发机上做，不提交）：把 6 项能力全部临时声明后运行，9 项全部在断言处失败，原因是功能缺失（404、False 等），没有测试代码错误。扫码测试用到的请求辅助函数，已在现有网页扫码流程上跑通。

## 5. 剩余风险

1. **没有在真机 Mac 上跑过。** 可移植性只靠规则扫描和 shellcheck 保证，bash 3.2 和 BSD 工具没有实际执行过。需要 Codex 在 Mac 上执行第 1 节的一键复跑。若在 Codex 沙箱内运行：W5 M2 诊断已经说明，Chrome 的临时目录会被拦截。本脚本不启动浏览器，只用 node 跑客户端单测，理论上不受影响。
2. **import 时写仓库目录**：`api/tts.py:24`、`api/azure_tts.py:17` 的 `makedirs` 仍然存在于产品代码中。本轮用沙箱隔离，没有改产品代码。生产环境不受影响，但任何在仓库内直接 import 应用的人都会建出这两个目录。建议以后单独修复（改为首次使用时再创建）。
3. **公开仓库中的硬编码凭据**：`api/tts.py:18-20` 有讯飞的 APPID、API_KEY、API_SECRET；`config.py:100` 的 `WECHAT_SECRET` 有回退默认值。本轮没有使用，也没有复制这些值。**建议负责人尽快轮换并改为只读环境变量**；这不属于本轮范围。
4. **HTML 只比对到“结构变了”这一级。** 规则按场景记录“HTML 有变化”，没有逐个元素比对。网页上的文案或按钮变化，依靠 `title`、`forms`、`location` 等字段和已有的页面测试来发现。
5. **已发布小程序的版本没有核实。** C1 的判断基于仓库中的 `miniprogram/` 源码。线上版本是否与之一致，需要在微信后台确认。家长端“全部答对”的显示问题也还没有在真机上看过。
6. **C1 业务修复尚未进行。** 合并主线前必须修；修复需要单独授权，并经 Codex 验收。
7. **规则是根据一次实测生成、再经人工审计的。** 如果未来的合并引入了与某条规则恰好相同的变化，它会被当作 EXPECTED。每条规则都写明了来源阶段，评审时应逐条核对 `compat_rules.py` 的 reason。

## 6. 变更清单（一个提交）

| 文件 | 类型 | 说明 |
|---|---|---|
| `d0/checkout_guard.py` | 新增 | 跨平台快照、比对、导出、进程检查、可移植性扫描（只用标准库） |
| `d0/isolated_env.py` | 修改 | 不再读 `/proc`；接入 checkout_guard；合成 C1 学生、家长和任务；`--mutation` |
| `d0/compat_probe.py` | 修改 | C1 矩阵、数据库摘要（分数、计数、逐题）、教师列表参数 |
| `d0/compat_baseline.py` | 重写 | 原子变化、精确规则、数据库判失败、C1 判定、`C1_PRESENT`、退出码 0/1/2 |
| `d0/compat_rules.py` | 新增 | 经审计的精确规则（73 + 10 + 2 + 4 + C1 修复后的 2 条） |
| `d0/mutations/compat_mutations.py` | 新增 | 四个反例 + C1 修复预演入口 |
| `d0/mutations/c1_fix_preview.py`、`mut_c1_fix_preview.py` | 新增 | C1 修复预演（只在测试进程内生效） |
| `d0/run_d0.sh` | 重写 | 沙箱化、全量快照、反例、C1 预演、日志正则核对；兼容 bash 3.2 |
| `d0/C1_FIX_PROPOSAL.md` | 新增 | C1 修复方案（待验收后单独提交业务修复） |
| `d0/CHANNEL_ISOLATION.md` | 修订 | 第 2–10 节 |
| `d0/D1_PLAN.md`、`d0/D0_REPORT.md` | 小改 | 指向 C1 方案和逐项启用；标注 D0 报告的数字以本报告为准 |
| `d0/D0_1_REPORT.md` | 新增 | 本报告 |
| `d0/evidence/compat_diff.json` | 刷新 | 本次干净克隆运行的对比结果 |
| `tests/test_practice_c1_legacy_contract_app.py` | 新增 | C1 旧版家长端和教师端小程序契约测试 |
| `tests/test_practice_channel_isolation_app.py` | 修改 | 按能力逐项启用 + 能力门槛测试 + 新增 6 项 D1 测试 |
| `.github/workflows/ci.yml` | 修改 | 增加 C1 契约测试 |
| `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` | 追加 | 交接记录 |

## 7. 请 Codex 验收

1. 在 Mac 上执行第 1 节的一键复跑：最后一行应为 `W6_D0_ALL_PASS`，运行前后 `git status --short --ignored` 不变，`find . -type d -empty`（不含 `.git` 和 `.venv`）不变。
2. 抽查 `compat_rules.py` 的 reason 和来源阶段。
3. 审阅 `C1_FIX_PROPOSAL.md`，决定是否授权单独提交业务修复。
4. 审阅 `CHANNEL_ISOLATION.md` 第 2–8 节的行为定义，以及第 10 节的启用顺序。
