# W4.2 七项修复交付报告（交 Codex 独立验收）

**2026-12-17 · `claude/w4-2-fixes` · 基于 `codex/w4-2-handoff-20261217@f6c8db51`（其基线是 W4.1 的 `be92800`）**

按 [CODEX_W4_1_REVIEW.md](./CODEX_W4_1_REVIEW.md) 执行：

1. 先用 [codex_w4_2_recheck.py](./codex_w4_2_recheck.py) 在 `be92800` 复现：退出 1，七项全部复现。
2. 每项先写正式回归测试，确认它在修复前失败，再修复，一项一个提交。
3. 没有改动两个复测脚本，没有放宽任何断言或权限，没有关闭正常功能。
4. 扫码登录和手机明确确认流程原样保留。

本轮全程使用合成账号、临时 SQLite、仅回环网络和假的微信传输。没有进入 W5，没有合并 main，没有部署，没有上传或发布小程序，没有连接生产库，没有处理线上密钥，也没有使用真实学生数据。

## 复测脚本前后对照

| 脚本 | `be92800`（修复前） | `HEAD`（修复后） |
|---|---|---|
| `codex_w4_2_recheck.py` | 退出 1 | 退出 0 |
| `codex_w4_recheck.py` | W4.1 时已在 `be92800` 退出 0 | 退出 0（DRAFT、SWITCH、TOGGLE、CANCEL_AFTER_CONSUME、DETAIL、CONTENT 全部保持） |

`codex_w4_2_recheck.py` 各标记：

| 项 | 标记 | 修复前 | 修复后 |
|---|---|---|---|
| 1 | FREE | `assigned_status done`、`assigned_rows 1` | `assigned_status pending`、`assigned_rows 0`，`teacher_retained True` |
| 2 | assigned / unassigned | `restored_new False`、`restored_old True`；作业页 `committed_to_teacher_task True` | `restored_new True`、`restored_old False`；`committed_to_teacher_task False` |
| 3 | PAPER ×4 | `credential True`（链接带学生 token） | `credential False`；本人 200 只读、`write False`、其他教师 403；`UNCHANGED True` |
| 4 | EXPIRY_ORDER | `error confirm retry_sent false end confirm` | `busy unknown retry_sent true end used` |
| 5 | LEGACY room / student | `preserved False` | `preserved True`、`controls True`、`isolated True`；学生 `own_restored True` |
| 6 | CLASSROOM | `notice False`、`false_success True` | `notice True`、`false_success False`、`stored False`、`restored False` |
| 7 | RESTART | `neutral False`、`blamed_phone True` | `neutral True`、`blamed_phone False`；`refused`、`refreshed`、`phone_cancel` 仍为 True |

## 七项修复

### 1. 自主机经练习误完成教师作业（`ab56fda`）

- **原因**：自主练习交卷时，`_upsert_listening_jijing_self_task` 按“学生 + 当天 + 篇目”取最新任务。同一天老师布置的同篇作业会被拿来，改成已完成，还会写入提交。
- **修复**：
  - 只复用明确标为 `homework_role="self"` 的自主练习任务，新建的任务也写入这个值。
  - 剑桥自主练习早就这样写，机经原先是唯一漏写的。
  - 教师作业只能通过作业链接提交，这条路径不变。
- **附带效果**：练习历史按 `homework_role == "self"` 区分来源。今后机经自主练习显示为“自主练习”，以前没写值时显示为“布置作业”。
- **新测试** `tests/test_jijing_self_practice_app.py`（3 项，已加入 CI）：
  - 同日同篇的教师作业（含关联计划项）和旧的未标来源作业，自主练习后都保持原状；
  - 已完成的作业再自主练一次，原记录不变；
  - 作业链接仍然正常完成作业（守护项，修复前也通过）。
  - 断言覆盖任务状态、正确率、完成率、用时、提交时间、学生已提交标记、学生备注、计划项状态和提交行。

### 2. 自主练习重练后刷新，旧答案覆盖新草稿（`c40826e`）

- **原因**：页面加载时先取上次提交记录并显示，覆盖了本轮已保存的新输入。
- **修复**：
  - `restoreJijingDraft()` 改为返回是否真的恢复。没有草稿键、没有存值都返回 false；坏 JSON 会删掉并返回 false。
  - 页面可写，且本轮草稿恢复成功时，直接续答，不再用历史提交覆盖。
  - 没有本轮草稿时，照旧只显示上次记录。
  - 只读作业页一律只显示记录，从不恢复草稿。
- **测试**（`tests/test_jijing_page_drafts.js`）：
  - 自主练习和作业两种情况下，交卷后开始新一轮，刷新后都恢复新输入；
  - 只读作业页只显示记录，不续草稿。

### 3. 剑桥听力和阅读教师入口携带学生作答凭据（`74661eb`）

- **原因**：教师工作台的“打开整套”“打开阅读”，以及 `/tasks/<id>/listening` 的剑桥跳转，都把学生作业 token 放在 URL 里。教师复制或转发链接，就把学生的作答凭据交了出去。
- **修复**：
  - 新增 `staff_task_preview.listening_paper_url()` 和 `reading_paper_url()`，链接里只有 `task_id`。工作台和明细跳转都改用它们。
  - 页面没有 token 时，只有当前教师会话对该任务有 `staff_can_review` 权限，才给出只读上下文：`read_only=True`、`can_write=False`、`staff_view=True`。
  - 作答记录接口同理：教师不带 token 也能读学生记录。
  - 写接口仍要求学生本人加 token。错误的 token 一律拒绝，学生侧的要求没有任何放宽。
  - 页面加载记录时，教师视图只发送任务号。
- **测试**（`tests/test_staff_task_preview_app.py`）：
  - 覆盖四类试卷：整套听力、分节听力、整套阅读、分篇阅读，各有带凭据和不带凭据两种。
  - 教师、助教、管理员：200、只读、任务号一致，题目范围取自任务记录。
  - 无关教师、学生、匿名：302 或 403。
  - 错误 token：403。
  - 教师能看到学生答案；教师交卷被 400 或 403 拒绝。
  - 任务和提交状态全程不变。
  - 原有的 `test_whole_test_detail_issues_no_credential` 收紧为：跳转目标只带 `?task_id=`，落地页为只读。
- **考试模板字节对照**：`test_exam_integrity_e2e` 固定了两份试卷模板的审定 SHA。
  - 本项只改了 `loadExistingSubmission` 里紧跟 `if (examContext) return;` 之后的几行，考试不会执行。
  - 测试保留审定 SHA 不变，只把这几行（连同其前面的考试提前返回）在源码和考试响应中映射回审定文本，各断言恰好出现一次；其余每个字节仍须与审定 SHA 和实际考试响应逐字一致。
  - 变异检查：模板其他位置多一个空格，SHA 断言失败；这几行再多改一处，“恰好一次”断言失败。
- **浏览器抽查**（一次性脚本，不入库）：合成教师从工作台打开两份试卷。
  - 页面只读，听力分节和阅读分篇正确，学生记录已加载。
  - 所有请求中没有学生 token，没有任何写请求，任务状态仍为 `pending`。
  - 控制台报错只有被拦截的外部 CDN 和本仓库没有的 MP3。

### 4. 手机扫码确认时倒计时结束后断网，重试失效（`8ddfa76`）

- **原因**：确认请求还没返回时倒计时先到 0，页面清掉扫码内容，进入“已过期”。之后断网，“重试取消”已经没有请求可发。
- **修复**（`miniprogram/pages/student/qr-login/index.js`）：
  - 确认请求在途时，倒计时到 0 只记下“确认中过期”，不清码，不换阶段。
  - 服务器有回答时，以回答为准：成功或失败都停表、清码。
  - 断网或无回答时：
    - 若确认中已过期，进入“暂时无法确认登录结果”，并提供“重试取消”。重试会真的发出取消请求，由服务器回答 `used` 等真实结果。
    - 否则留在确认页，可以再次确认。
  - 重新扫码会重置这些状态。
- **测试**（`tests/test_practice_qr_login_client.js`）：
  - 确认中过期后断网：结果未知，重试会发请求，结果为 `used`；
  - 确认中过期后收到回答：以回答为准。

### 5. 打开任意机经题页清除其他篇目和用户的旧草稿（`29a0010`）

- **原因**：W4.1 为防串号，加载机经页时会批量删除所有 `listening_jijing_answers_*` 旧格式草稿。这会误删同一浏览器里其他篇目、其他账号的数据。
- **修复**：
  - 删掉那段批量删除代码。旧格式草稿原地保留，不读取、不迁移、不恢复，所以不会跨账号恢复。
  - 新格式草稿仍按账号、作业或轮次、材料内容隔离。
  - 交卷成功只删除本轮这一个键。
  - 存储被浏览器禁用时，页面照常可用。
- **测试**：
  - `tests/test_jijing_page_drafts.js` 是新的 node:vm 套件，运行真实的页面内联脚本和真实的 `practice_shell.js`：
    - 课堂和学生两种页面里，旧草稿原样保留且不显示；
    - 草稿不跟随其他账号或其他篇目，作业链接只用自己的键；
    - 交卷只删本轮，其他条目不动；
    - 存储被禁用时页面仍可打开和作答。
  - `tests/test_jijing_draft_scope_app.py` 的静态检查改为：脚本里不得出现 `listening_jijing_answers_`、`localStorage.key(`、`localStorage.clear(`；“作业确认后才恢复”的顺序断言保留。

### 6. 课堂模式实际不保存答案，却显示已保存（`afc0ff3`）

- **原因**：页面按统一外壳显示“已同步 / 已保存”。课堂模式、教师查看、作业未确认、未登录这四种情况下，服务端不给草稿键，但状态照样显示已保存。
- **修复**：
  - `services/jijing_draft.page()` 在不给键时说明原因：
    - 课堂：“课堂模式不保存进度”
    - 教师查看：“教师查看，不保存作答进度”
    - 作业未确认：“作业未确认，不保存作答进度”
    - 未登录：“未登录，不保存作答进度”
  - `practice_shell.js` 新增 `noSaveNotice`。有提示时，状态始终显示该提示（灰色 `unsaved` 样式），不再进入保存或已同步状态。
  - 已作答而未提交时退出，弹窗说明“退出后本页答案不会保留”。
  - 正常学生页面的保存、失败、重试显示完全不变，有测试覆盖。
- **测试**：
  - `tests/test_practice_shell.js`：无保存页面在各状态下都显示提示，不冒充保存。
  - `tests/test_jijing_page_drafts.js`：
    - 课堂页面在作答前、作答后、刷新后都显示提示；
    - 学生页面的真实保存、失败和重试都正常。
  - `tests/test_jijing_draft_scope_app.py`：四种无键页面有提示，有键页面没有提示。

### 7. 服务重启撤销扫码请求，电脑误报手机主动取消（`fc5493b`）

- **原因**：重启、开关停用、身份变化等由服务器撤销的请求，和手机点取消一样记为 `cancelled`。电脑据此提示“手机已取消”。
- **修复**：
  - `PracticeQrLogin` 新增 `ended_by` 列，取值为 `phone`、`browser` 或 `server`。
  - 只有手机取消记为 `phone`。
  - 启动时撤销遗留请求，以及开关关闭、身份不符时撤销，记为 `server`。
  - 电脑刷新或离开记为 `browser`。
  - 状态接口在 `cancelled` 时返回 `ended_by`。
  - 电脑端只在 `phone` 时说手机取消；其他情况提示“二维码已失效，请刷新二维码重新扫码”。
  - 手机端拒绝信息同步改为中性措辞。
- **旧表升级**：`ensure_schema` 发现旧表缺这一列时，用 `ALTER TABLE` 补上。补列前的未结束请求按服务器撤销处理。已有测试覆盖。
- **测试**：
  - `tests/test_practice_qr_login_app.py`：重启后电脑得到中性提示、手机被拒、刷新可用、手机主动取消仍如实显示；从无此列的旧表启动可以自动升级。
  - `tests/test_practice_qr_login_client.js`：网页提示文字只有手机取消才归因于手机。

## 新测试在修复前确实失败

把 HEAD 的测试文件放到 `f6c8db5` 的代码上运行（只换测试，不换代码）：

| 测试 | 修复前 | 修复后 |
|---|---|---|
| `test_jijing_self_practice_app` | 2 失败 / 3 | 3 通过 |
| `test_jijing_draft_scope_app` | 1 失败 + 1 错误 / 5 | 5 通过 |
| `test_jijing_page_drafts.js` | 7 失败 / 10 | 10 通过 |
| `test_practice_shell.js` | 1 失败 / 33 | 33 通过 |
| `test_practice_qr_login_app` | 2 错误 / 22 | 22 通过 |
| `test_practice_qr_login_client.js` | 3 失败 / 16 | 16 通过 |
| `test_staff_task_preview_app` | 3 失败 / 11 | 11 通过 |

修复前就通过的几项都是守护项，用来保证正常功能不被修坏：作业链接仍能完成作业、学生页的真实保存提示、只读作业不续草稿、存储被禁用时页面可用、扫码原有的 13 项流程，以及外壳原有的 32 项。

## 其他验证

- 完整 CI 本地镜像（`ci.yml` 全部步骤，`TZ=UTC`）：29/29 通过，详见文末。
- `qr_e2e.py`（W4 浏览器验收）：15 项通过。
- `compare_task_links.py HEAD`：教师四个入口 200；学生旧链接 403 并给出登录和返回入口，当前链接 200。
- W3 `run.py`：`coverage`、`contracts`、`browser` 通过。用的是 scratchpad 里合成的静音 MP3，通过 `PRACTICE_AUDIO_DIR` 指定，不入库。
- W2 `run.py access`：通过（同样使用合成音频）。
- Ruff 全仓 166 条，与基线 `f6c8db5` 相同，无新增；改动的 Python 文件格式检查通过（`app.py`、`models.py` 是既有大文件，不整体格式化）。
- `git diff --check` 和 actionlint 通过。

## 未验证项目

- 真实微信扫码，以及真实手机、iPad、Mac 浏览器。小程序只在 Node 模拟里测过，没有上传。
- W3 `run.py devices`：需要 WebKit，本环境没有。
- W2 `run.py login`：需要本仓库从未入库的 `static/brand/atlas/schools.json`，无法在本环境运行。
- 生产数据库上 `practice_qr_login.ended_by` 的实际补列。代码在启动时自动补列，已用旧表结构测试，但没有连接生产库。
- 旧格式机经草稿在真实用户浏览器里的留存情况。旧值不再被删，也不会被读取；本轮不做清理迁移，留存体积未评估。

## 发现但未在本轮处理（交 Codex 判断）

- 剑桥听力和阅读的自主练习入口（`_upsert_listening_self_task` 和阅读同类函数）仍允许自由 URL 选中当天已有的作业。这是 `practice_rounds.bind_task` 文档里写明的现有设计，和第 1 项机经的情况不同，本轮未改。
- 家长报告页 `parent_report.html` 仍向家长展示带 token 的作业链接，不在本轮范围。
- 机经提交按任务只保留一行（覆盖写），没有逐次作答历史。这是既有行为。
- 交卷同步成功后不刷新页面、继续作答时，新输入仍写在旧轮次的键下，刷新后会丢。边缘情况，本轮未改。
- `tests.test_jijing_scoring.test_client_forged_score_is_ignored` 用普通 unittest 运行时返回 403（匿名交卷被题库门禁拦截）。基线就是这样，它不在 CI 中。

## 提交

```
74661eb fix: 剑桥听力和阅读教师入口只凭教师会话和任务号进入只读试卷，不再携带学生作答凭据（W4.2-3）
8ddfa76 fix: 小程序确认请求未返回时倒计时先结束，不再丢弃扫码内容，断网后可重试取消问清结果（W4.2-4）
fc5493b fix: 服务重启等服务器端撤销的扫码请求提示“二维码已失效”，不再误报手机取消（W4.2-7）
c40826e fix: 自主练习重练后刷新恢复本轮新输入，不再被上次提交覆盖（W4.2-2）
afc0ff3 fix: 课堂等不保存答案的机经页如实显示“不保存进度”，不再虚报已保存（W4.2-6）
29a0010 fix: 机经题页不再批量删除旧草稿，旧值原地保留且绝不恢复（W4.2-5）
ab56fda fix: 自主机经练习只写学生自己的练习记录，不再完成同日同篇的教师作业（W4.2-1）
```

## 完整 CI

本地按 `ci.yml` 全部步骤运行（`TZ=UTC`，临时数据库，无外网）：

- 首轮 28/29：`test_exam_integrity_e2e` 的考试模板字节对照失败。原因是第 3 项改了两份试卷模板；处理方式见第 3 项“考试模板字节对照”，已并入 `74661eb`。
- 修正后在最终代码上复跑：**29/29 通过**。
- 两个复测脚本在 `74661eb` 上复跑：均退出 0。
- GitHub CI：推送后由 Actions 运行，结果以远端为准。
