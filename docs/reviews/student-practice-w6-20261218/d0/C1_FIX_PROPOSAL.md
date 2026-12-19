# C1 修复方案（单独提交，等待 Codex 验收后再动业务代码）

> **状态（D1-0）**：已按本方案实施，并补上 Codex 复现的两个边界问题（纯空格、手打“未作答”）以及双选题部分得分。实施结果、修复前后对照和复跑证据见 [`../d1-0/D1_0_REPORT.md`](../d1-0/D1_0_REPORT.md)。第 4 节的预演已删除，因为修复已经落地。下文保留 D0.1 时的原文。

> D0.1 只交付回归测试和这份方案，**没有修改任何业务代码**。方案里的修复已经用进程内补丁 `mutations/c1_fix_preview.py` 预演过，证据见第 4 节。

## 1. 问题

W0–W3 的提交 `3ee26af` 在 `services/practice_attempt_reporting.py` 里把“未作答”从错题中拆了出来：

| 位置 | main `675e942` | 候选版本 |
|---|---|---|
| `_attempt_summary`（第 77 行） | `wrong_count = total − correct` | `wrong_count = total − correct − blank_count`，并新增 `blank_count` |
| `build_detailed_attempt_history`（第 205–211 行） | `wrong_details` = 所有非正确题，未作答题也在内，`student_answer = "未作答"` | 未作答题从 `wrong_details` 移到新增的 `blank_details`，并把它们的 `status` 改为 `blank` |

网页端（`templates/tasks.html:3262-3273`）在同一个提交里改为分开显示“错题”和“未答”，所以网页没有问题。**已发布的小程序没有更新**，仍然只读旧字段。

## 2. 影响（来自 C1 矩阵和合成数据测试，不是推测）

| 端 | 读取的字段（代码位置） | 受影响吗 |
|---|---|---|
| 老师小程序·作业列表 | `practice_result.wrong_numbers`、对错题数（`pages/teacher/homework/index.js:920-937`） | **不受影响**：`practice_result` 由 `_serialize_teacher_practice_result` 生成，与 main 逐值一致 |
| 老师小程序·错题明细 | `practice_result.wrong_count > 0` 才显示按钮，明细读 `practice_result.wrong_details`（`index.js:956-975`、`index.wxml:188-212`） | **不受影响**（同上） |
| 老师接口里的历次作答摘要 | `attempt_history.first_attempt / latest_attempt.wrong_count`，以及列表里的 `practice_result.attempt_overview` | 数值变了，但已发布的老师小程序**不渲染**这些字段（grep `miniprogram/pages/teacher` 结果为 0） |
| **家长小程序·任务详情** | `attempt_overview.attempts[].wrong_count` 显示为“错 N 题”，为 0 时显示“全部答对”；明细读 `attempts[].wrong_details`（`pages/parent/task-detail/index.js:40-80`、`index.wxml:84`） | **受影响** |

家长端在合成数据上的实际表现（main → 候选版本）：

| 场景 | main 显示 | 候选版本显示 |
|---|---|---|
| 全空交卷（阅读 13 题） | 错 13 题，13 条明细（未作答） | **全部答对**，0 条明细 |
| 混答（5 对、4 答错、4 未答） | 错 8 题，8 条明细 | 错 4 题，4 条明细 |
| 重做（第 1 次全空，第 2 次混答） | 第 1 次错 13，第 2 次错 8 | 第 1 次**全部答对**，第 2 次错 4 |
| 听力混答（3 对、2 答错、5 分未答，含一道 2 分双选） | 错 7 题，6 条明细 | 错 2 题，2 条明细 |
| 全对 / 全错 | 不变 | 不变（只多了 `blank_count: 0` 等附加字段） |

同一个页面上，`summary.wrong_total` 仍然是旧口径（错 8），而历次作答显示“错 4”，前后矛盾。

## 3. 修复方案（一个提交，只改服务端两个函数和网页模板，不改小程序，不改数据库）

原则：**旧字段恢复 main 的含义，新含义全部放进新增字段。**已发布的小程序只认旧字段，网页改读新字段。

1. `services/practice_attempt_reporting._attempt_summary`
   - `wrong_count = max(0, total − correct)`，与 main 一致；
   - 保留 `blank_count`（附加字段）；
   - 新增 `answered_wrong_count = max(0, wrong_count − blank_count)`。
2. `services/practice_attempt_reporting.build_detailed_attempt_history`
   - `wrong_details` 恢复为所有非正确题，包括未作答。`status` 和 `status_label` 保持 main 原值；
   - 每条明细新增附加字段 `order`（序号）和 `is_blank`（布尔）；
   - 新增 `blank_details`：未作答明细的副本，`status = "blank"`，`status_label = "未作答"`，供网页使用。
3. `templates/tasks.html`（网页老师端的历次作答）
   - “错 N 题”改读 `answered_wrong_count`；字段缺失时用 `wrong_count − blank_count`；
   - 明细只遍历 `wrong_details`，`is_blank` 为真的显示“未答 ·”前缀。**不能**再把 `blank_details` 拼接进来，否则未作答题会重复出现。
4. 不改动：`api/miniprogram.py`（`practice_result` 已经与 main 一致）、`miniprogram/`、数据库结构、历史数据。

### 回退

单个提交，直接 `git revert`。没有表结构变化，也没有数据迁移，回退后立即恢复到当前候选版本的行为。

## 4. 预演证据（D0.1 已经跑过，`run_d0.sh` 每次都会重跑）

`mutations/c1_fix_preview.py` 在进程内按上面第 1、2 条打补丁，没有修改任何文件：

| 检查 | 当前候选版本 | 加上修复预演 |
|---|---|---|
| `tests/test_practice_c1_legacy_contract_app.py` | `OK (expected failures=4)`：全空、混答、重做、听力混答 4 项按旧契约失败；其余 9 项通过 | `FAILED (unexpected successes=4)`：这 4 项改为通过，测试强制要求删除 `expectedFailure` 标记；其余 9 项仍然通过 |
| `compat_baseline.py` | 退出码 2（只有 C1 已知问题） | 退出码 0（`--mutation c1_fix_preview`，同时启用 `compat_rules.C1_FIX_RESPONSES` 里的 8 行附加字段规则） |

第 3 条（网页模板）只影响浏览器渲染，预演里没有覆盖。修复提交时需要补一个网页回归测试：断言同一题不会同时出现在“错题”和“未答”中，“错 N 题”等于答错的题数。

## 5. 修复提交里必须同步改动的测试和基线

- `tests/test_practice_c1_legacy_contract_app.py`：删除 `_add_tests()` 里的 `expectedFailure`，也就是从 `C1_CASES` 去掉这 4 个场景；
- `compat_rules.py`：把 `C1_FIX_RESPONSES` 并入 `RESPONSES`；删除 `SEMANTIC` 里两条 `wrong_count: 13 -> 0`；删除 `teacher.web.attempt_history` 规则里已经不再出现的两行 C1 变化（运行结果里的 `stale_rule_items` 会列出这两行）；
- `run_d0.sh`：`compat_main_vs_candidate` 的期望退出码从 2 改为 0；`must_log` 改为检查 `W6_D0_COMPAT_OK`；删除两个 `c1_fix_preview` 步骤，或者保留为回归检查；
- 新增第 3 条要求的网页回归测试。

## 6. 验收清单（交给 Codex）

1. `bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh` 输出 `W6_D0_ALL_PASS`，compat 退出码 0；
2. C1 矩阵 6 个场景在三个端点上都与 main 逐值一致（只允许附加字段）；
3. 网页老师端历次作答：全空交卷显示“未答 13 题”，不显示“全部答对”；混答显示“错 4 题、未答 4 题”，明细一共 8 条，没有重复；
4. 真机上用已发布的家长小程序打开合成数据：全空交卷显示“错 13 题”（与 main 一致）。这一步需要在 Codex 或人工环境里做，云端会话不接触真实小程序。
