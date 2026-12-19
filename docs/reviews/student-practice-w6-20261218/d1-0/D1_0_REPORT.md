# W6 D1-0：C1 业务修复报告

> 分支 `claude/w6-d1-0-c1-fix`，从 `29674c2`（D0.1，Codex 已在 Mac 上验收 41/41）开出。
> 经负责人授权，本轮作为 `29674c2` 之后的一个提交推送到 `claude/w6-d1-0-c1-fix`（用 `git log -1 origin/claude/w6-d1-0-c1-fix` 核对），等待 Codex 验收。没有启动 Electron，没有做 PWA 上线，没有合并 main，没有部署，没有上传或发布小程序，没有接触生产库、线上密钥和真实学生数据。全程只用合成账号、临时 SQLite 和本机回环网络。

## 0. 结论

| 要求 | 结果 |
|---|---|
| 1. 旧版小程序的 `wrong_count`、`wrong_details` 恢复 main 的含义 | 11 个场景 × W5 开/关，老师结果页、老师列表、家长详情的全部旧字段与 main **逐值一致**，未答题照旧计入，题号和明细顺序不变（第 3.1 节） |
| 2. 网页分开显示答错和未答，明细不重复；不动小程序代码、表结构、历史数据 | 网页“错 N 题 / 未答 M 题”分开，每道题只出现一次（真实 Chromium 渲染验证）。`miniprogram/`、`models.py`、数据库均未改动 |
| 3. 未作答只根据原始答案判断 | 新增唯一判定 `is_blank_answer`。纯空格算未答；手打的“未作答”算已作答；双选部分得分算已作答。全部用测试固定 |
| 4. 教师网页真实渲染测试 | 新增浏览器测试，覆盖全空、混答、全对、全错、重做、听力多分题和 4 个边界场景；W5 开、关各跑一遍。旧版老师和家长接口在两种状态下也都测了 |
| 5. 删除 4 项预期失败标记，同步 `run_d0.sh` | 预期失败标记、C1 预演、`C1_PRESENT` 要求全部撤掉，换成更严格的检查。正常对照必须返回 0，四个反例必须分别返回 1，断言没有放宽，反而收紧（第 5 节） |
| 6. 完整复跑 | 干净克隆 `run_d0.sh`：`W6_D0_ALL_PASS`，63 项 PASS，0 项 FAIL。相关回归、本地 CI 等价步骤通过（第 6 节） |

## 1. 改了什么

| 文件 | 改动 |
|---|---|
| `services/ielts_practice_scoring.py` | 新增 `is_blank_answer(value)`：`None`、空串、只有空白算未答。两处 `blank_numbers` 改为调用它。对字符串输入，行为与原来相同 |
| `services/practice_attempt_reporting.py` | 新增 `is_blank_result(result)`：答对、或者得了分（`awarded > 0`）的行不算未答，其余看原始 `value`。`_attempt_summary` 中 `wrong_count = total − correct` 恢复 main 的含义，`blank_count` 改用同一判定，新增 `answered_wrong_count`。`build_detailed_attempt_history` 中 `wrong_details` 恢复 main 的行（含未答，`status` 和 `status_label` 不变），每行只加 `order`、`is_blank`；`blank_details` 改为未答行的附加副本 |
| `templates/tasks.html` | “错 N 题”读 `answered_wrong_count`（字段缺失时用 `wrong_count − blank_count`）。“未答 M 题”读 `blank_count`。明细只遍历 `wrong_details`，`is_blank` 为真的加“未答 ·”前缀，学生答案显示“未作答”。不再拼接 `blank_details` |
| `tests/test_practice_c1_legacy_contract_app.py` | 重写：11 个场景 × W5 开/关 × 两类断言，共 44 项，另有 2 项 oracle 自检。没有 `expectedFailure` |
| `tests/test_practice_c1_teacher_web_render_app.py`、`tests/practice_c1_teacher_render.cjs` | 新增：真实打开 `/tasks` 页，点击任务行 → 更多操作 → 查看学习轨迹，逐题读取弹窗内容并逐项比对 |
| `d0/compat_baseline.py`、`d0/compat_rules.py`、`d0/run_d0.sh`、`d0/mutations/compat_mutations.py` | 验收工具同步到“C1 已修复”的状态（第 5 节）。删除 `mutations/c1_fix_preview.py`、`mut_c1_fix_preview.py` |
| `.github/workflows/ci.yml` | 新增 `teacher-web-render` 任务。Playwright 1.63.0 装在 `RUNNER_TEMP`，不进入仓库 |

没有改 `app.py`、`api/miniprogram.py`、`miniprogram/`、`models.py`，也没有数据库迁移。`api/miniprogram._teacher_wrong_answer_details`（老师小程序 `practice_result`）本来就与 main 一致，这次没有动。

## 2. “未作答”的唯一判定

```
is_blank_answer(value)  = 原始答案去掉空白后为空（None / "" / 只有空格、制表符、换行）
is_blank_result(result) = 不是答对 且 awarded == 0 且 is_blank_answer(result["value"])
```

- 只看原始 `value`，从不比较 `student_answer == "未作答"` 这类展示文案；
- 双选题（听力 Q11–12，2 分）：判分时合并两个题号的原始答案。只要有一个非空就算已作答，答对一个得 1/2 分，算部分得分，不是未答；
- 历史行没有 `value` 字段的，算未答。main 的小程序对这种行本来就显示“未作答”，两边口径一致。现有写入方（`app.py:7781/8167/8344` 经评分模块的 `_public_result` / `_reading_result`）都会写入 `value`，所以只影响没有记录答案的旧行；
- 小程序 `student_answer` 的显示逻辑没有改（`value` 不是 `None` 和空串就原样显示）。所以纯空格的答案在已发布小程序里仍然显示原值，与 main 一致。只有网页按新判定显示“未作答”。

## 3. 修复前后对照

三棵树都跑同一份测试文件和同一组合成答卷：main `675e942`、修复前 `29674c2`、修复后（本轮工作区）。

### 3.1 家长小程序“历次作答”（最后一次）：`wrong_count` / `wrong_details` 条数

| 场景 | main | 修复前 | 修复后 | 修复后明细与 main（题号、顺序、学生答案） |
|---|---|---|---|---|
| 全空（阅读 13 题） | 13 / 13 | **0 / 0**（页面显示“全部答对”） | 13 / 13 | 一致 |
| 混答（5 对、4 错、4 空） | 8 / 8 | 4 / 4 | 8 / 8 | 一致 |
| 全对 | 0 / 0 | 0 / 0 | 0 / 0 | 一致 |
| 全错 | 13 / 13 | 13 / 13 | 13 / 13 | 一致 |
| 重做（全空 → 混答） | 8 / 8 | 4 / 4 | 8 / 8 | 一致（第 1 次也是 13 / 13） |
| 听力混答（含 2 分双选） | 7 / 6 | 2 / 2 | 7 / 6 | 一致 |
| 纯空格（Q19–21 为空白） | 8 / 8 | 1 / **4**（数与明细不一致） | 8 / 8 | 一致 |
| 手打“未作答”（Q15、Q16） | 12 / 12 | 2 / **1**（数与明细不一致） | 12 / 12 | 一致 |
| 双选部分得分（Q11–12 只答对 1 个，Q15 为空格） | 8 / 8 | 2 / **3** | 8 / 8 | 一致 |
| 双选部分得分 + 重做 | 7 / 7 | 1 / **0** | 7 / 7 | 一致 |
| 双选超选（选 3 个，0 分） | 9 / 8 | 2 / 1 | 9 / 8 | 一致 |

老师小程序的 `practice_result.wrong_count`、`wrong_details` 在三棵树里都相同，C1 没有影响它。受影响的是老师接口里的 `attempt_history.first/latest_attempt.wrong_count` 和老师列表 `attempt_overview`，修复前不含未答，修复后与 main 一致。这些字段已发布的老师小程序不渲染，但契约测试同样逐值固定了。

### 3.2 教师网页“学习轨迹”弹窗

| 场景 | 修复前（`29674c2`） | 修复后 |
|---|---|---|
| 全空 / 混答 / 重做 / 听力混答 / 全对 / 全错 | 显示正确（修复前网页的拆分本来就对） | 一样正确，并由浏览器测试固定 |
| 纯空格 | 显示“未答 7 题”，但只有 Q23–26 标了“未答”；Q19–21 作为答错卡片出现，学生答案为空白 | “错 1 题 · 未答 7 题”，Q19–21、Q23–26 共 7 张卡片标“未答 · ”，学生答案“未作答” |
| 手打“未作答” | 显示“未答 10 题”，但 Q15（学生手打“未作答”）被标成未答，共 11 张 | “错 2 题 · 未答 10 题”，Q15、Q16 是答错卡片，学生答案显示原文 |
| 双选部分得分 | 显示“未答 6 题”，但 Q15（空格）作为答错卡片出现，只有 5 张标未答 | Q11–12 显示“1 / 2 分”，学生答案“A”；Q15–20 共 6 张标未答 |
| 双选部分得分 + 重做 | 显示“未答 6 题”，但第 2 次的 Q14（手打“未作答”）被标成未答，共 7 张 | 6 张标未答，Q14 是答错卡片 |

截图（W5 关闭；左起：main、修复前、修复后）：`screenshots/all_blank.png`、`spaces_are_blank.png`、`typed_placeholder_is_answered.png`、`listening_partial.png`、`listening_partial_redo.png`。弹窗按 1280×900 截取，只截可见部分；完整内容由测试逐项比对。

### 3.3 同一份测试在三棵树上的结果

| 测试 | main | 修复前 | 修复后 |
|---|---|---|---|
| 旧版契约，22 项（11 场景 × W5 开/关） | **22 通过**（oracle 与 main 逐值一致） | 18 失败（凡含未答的场景）；全对、全错 4 项通过 | 22 通过 |
| 新字段，22 项 | 22 失败（main 没有这些字段） | 22 失败 | 22 通过 |
| 网页真实渲染，W5 关、开 | 两项都失败：每项 9 个含未答的场景对不上（main 网页把未答算进“错 N 题”，没有“未答”标记） | 两项都失败：每项 4 个边界场景对不上（见 3.2） | 两项都通过 |
| oracle 自检 + 页面期望值自检（3 项） | 通过 | 通过 | 通过 |

## 4. 新增测试覆盖了什么

- **旧版契约**（`test_*_published_contract`）：已发布小程序读取的全部旧字段，包括老师结果页的计数、题号、明细（题号、学生答案、正确答案、得分、满分）、作答次数，老师历次作答原始行，老师列表，老师和列表的首次/最近摘要，家长汇总，家长历次作答，家长首次/最近摘要。这些字段与一个独立 oracle 精确相等。oracle 按 main 的规则从原始答卷推算，不读被测代码。
- **新字段**（`test_*_new_fields`）：老师接口、老师列表、家长详情、员工网页接口 4 个视图都检查 `blank_count`、`answered_wrong_count` 与 oracle 相等。带明细的视图还逐条检查 `(题号, is_blank, order)`，并检查“未答分数之和 = blank_count”，以及 `blank_details` = `is_blank` 行的副本，只多 `status: blank` / `未作答`。
- **网页真实渲染**：Chromium 打开真实的 `/tasks` 模板，Flask 应用跑在 127.0.0.1 上，用合成老师会话登录。按老师的操作路径点击：任务行 → 更多操作 → 查看学习轨迹。逐条读取弹窗的标题、分数、“错 N 题”及其高亮、“未答 M 题”、空列表提示，以及每张卡片的题号、得分、学生答案、正确答案。全部与期望值精确相等，同时断言同一题号不会出现两次。页面不能有 JS 错误，回环接口不能返回 4xx/5xx。外部请求（CDN 图标、字体）一律拦截，Python 进程的联网计数为 0。
- **W5 开关**：两类测试都在 W5 关闭（生产默认）和 W5 开启（学习桌、安装、扫码、名单含该学生）下各跑一遍。

## 5. 验收工具同步（不放宽，有收紧）

| 项 | D0.1 | D1-0 |
|---|---|---|
| `compat_main_vs_candidate` | 退出码 2，日志必须列出 5 项 C1 已知问题 | 退出码 0，必须有 `W6_D0_COMPAT_OK`，不得出现 `KNOWN_`，规则不得有过期项（`stale_rule_items` 和 `stale_w5_rule_items` 都必须为空） |
| C1 矩阵判定 | 与“C1 缺陷模型”相等算已知问题；另有一个分支“只多了键就算 EXPECTED”，不检查值 | 只有与 `c1_fix_model(main)` **逐值相等**才算 EXPECTED。该模型用 probe 实际发送的原始答案推算，不看展示文案。删掉了“只多键”的宽松分支；C1 缺陷重现、多一个键、少一条副本、错一个序号都算 UNEXPECTED，退出码 1 |
| C1 证明 | 每个反例的日志里 4 个场景都要有 `C1_PRESENT` | 正常对照和每个反例都要有 6 个场景的 `C1_FIX_PRESENT`，并且不得出现 `C1_PRESENT` |
| 四个反例 | 各返回 1，并命中各自的正则 | 不变：各返回 1，正则一字未改 |
| C1 契约测试 | 必须 `OK (skipped=N, expected failures=4)` | 单独一步，必须 `Ran 49 tests` 且 `OK`（不能跳过、不能预期失败）。`PRACTICE_REQUIRE_BROWSER=1`：没有浏览器直接失败，不跳过 |
| 修复预演 | 两步：`c1_fix_preview` compat 返回 0，测试意外通过 4 项 | 修复已落地，预演连同两个文件删除 |
| `compat_rules.py` | `C1_FIX_RESPONSES` 单列；`SEMANTIC` 有两条 `13 -> 0` | 8 行附加字段规则并入 `RESPONSES`；两条过期的 `wrong_details` 规则删除；`SEMANTIC` 清空 |

模型严格性的证据：把修复后保存的结果复制一份，每次只改一个值，再用 `--reevaluate` 重判。`answered_wrong_count` 加 1、`is_blank` 取反、少一条 `blank_details`、`order` 错位、多一个键、重做时用错一轮的 `blank_count`，六种改法全部判为 `UNEXPECTED c1`。“多一个键”在 D0.1 的宽松分支下会被放过。新规则对修复前 `29674c2` 返回 1：`C1_PRESENT` 4 项，6 个 C1 场景和 2 条语义值都判为 UNEXPECTED，附加字段规则在旧代码上全部过期。

已知盲点：compat 探针把嵌套数组的元素概括为 `"…"`，所以 `wrong_details[]` 里新增的 `order`、`is_blank` 在响应形状比较中看不到。这两个字段由 C1 矩阵的逐值模型和契约测试覆盖。

## 6. 复跑结果

- **干净克隆 `run_d0.sh`**（克隆本分支，叠加本轮全部改动，包括本报告和截图）：`W6_D0_ALL_PASS`，63 项 PASS，0 项 FAIL，用时 4 分 55 秒。测试文件格式化之前还跑过一次，结果相同（63/63，4 分 51 秒）。
  - 主线对比：249 个场景，92 个相同，157 个经精确规则解释，0 个意外，检查原子变化 723 个；语义值 11 个，全部相同；数据库 157 个键，4 个差异全部有规则；W5 开关差异 10 行，0 个意外；规则过期项 0；
  - C1 矩阵：6/6 EXPECTED（精确模型），`C1_FIX_PRESENT` 6/6，`C1_PRESENT` 0；
  - 反例：网页交卷 500、今日任务删 `tasks`、老师总题数 +1、阅读提交数 +1，各返回 1，各自的正则都命中；每个反例日志都有 6 个 `C1_FIX_PRESENT`，没有 `C1_PRESENT`；
  - D0 新测试 24 项（9 项 D1 能力跳过）；C1 契约和渲染测试 49 项全部通过；W0–W5 相关回归 119 项；客户端 JS；两个渠道变异都被抓到；
  - 没有残留进程，沙箱已删除，仓库全量快照前后一致，外部连接 0，真实微信请求 0。
- **本地 CI 等价**：用一个新 venv，只装 CI 列出的依赖，按 `ci.yml` 顺序执行 `test`、`account-provisioning`、`teacher-web-render`、`task-planner` 四个任务的全部 31 个 `run` 步骤：29 个直接通过，另 2 个见下文。新任务 `teacher-web-render` 在这个 venv 里跑出 49 项 OK。“周考冲刺”“精听”两步第一次失败，原因是脚本拒绝临时目录下的解释器（`Temporary interpreter is not supported`），本地 venv 建在临时目录；换用不在临时目录下的解释器后两步都通过，与本轮改动无关。真实 GitHub CI 要等推送后才会运行。
- **lint**：本轮改动的 Python 文件 `ruff check` 全部通过。两个测试文件已经 `ruff format`。`compat_baseline.py`、`compat_mutations.py`、`practice_attempt_reporting.py` 在 `29674c2` 时就不符合 `ruff format`，这次没有整体重排，以免改动面变大。CI 的 lint 任务只做提示。

## 7. 剩余风险和未覆盖项

1. **真机小程序**：已发布的家长端和老师端没有在真机上打开过合成数据。需要 Codex 或人工按 `d0/C1_FIX_PROPOSAL.md` 第 6 节第 4 条核对：全空交卷显示“错 13 题”，与 main 一致。
2. **Mac 上的渲染测试需要 Playwright**：`run_d0.sh` 现在要求 node 能加载 `playwright`，并且能启动 Chromium，否则整轮失败，不会跳过。沙箱会换掉 HOME，所以在 Mac 上请设置 `PLAYWRIGHT_BROWSERS_PATH=<浏览器目录>`，或者 `PRACTICE_BROWSER_CHANNEL=chrome`（使用已安装的 Google Chrome），并用 `NODE_PATH` 指向仓库外的 `npm install --prefix <目录> playwright`。脚本开头的注释写了同样的说明。
3. **网页显示口径的有意变化**：员工网页上，纯空格答案现在显示为“未答”，手打“未作答”显示为答错。修复前这两种情况的计数和明细对不上，现在按原始答案统一。已发布小程序的显示与 main 一致，不受影响。
4. **历史行**：`results_json` 中没有 `value` 字段的旧行会被网页算作未答。main 的小程序对这种行本来就显示“未作答”。现有写入代码都会写 `value`。
5. 沿用 D0.1：`api/tts.py` 有硬编码的讯飞凭据，`config.py` 有微信密钥后备值，建议负责人轮换。本轮没有读取或使用它们。

## 8. 回退

单个提交，`git revert` 即可。没有表结构变化，没有数据迁移，没有小程序改动。回退后恢复到 `29674c2` 的行为（C1 重新出现，`run_d0.sh` 的 compat 会返回 1）。

## 9. 下一步

Codex 拉取 `claude/w6-d1-0-c1-fix` 验收，在 Mac 上复跑 `run_d0.sh`（需要 Playwright，见第 7 节第 2 条），并在真机上核对已发布小程序（第 7 节第 1 条）。之后按既定顺序推进：PWA 试点和防作弊专项验收，再做 Electron 正式客户端。
