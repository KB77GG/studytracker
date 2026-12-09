# 阅读精读：固定小程序发布候选

完整微信上传根是 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`。本报告记录在固定源历史脏候选之上合入本次独立精读增量；不能用实施树或主线的小程序整包替换固定源。

## 范围与当前状态

- 固定树：`/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`。
- 开始时 76 modified / 38 untracked 入口，全部既有改动保留。`before-status.txt` 是完整、安全审阅过的 Git 状态；未跟踪目录展开数与入口数不同。
- 产品增量恰好 7 文件：家长 `task-detail/index.{js,wxml,wxss}`、学生 `home/index.{js,wxml}`、学生 `task/index.{js,wxml}`。另在两个既有交接文件顶部追加本次记录。
- 实施树：`/private/tmp/studytracker-reading-study-tasks-20261209`，分支 `codex/reading-study-tasks-20261209`。本轮后端/网页发布由主 agent 独立处理；此报告不将小程序准备视为后台或微信发布成功。
- 私有候选、原文件备份、完整 manifest 在 `/private/tmp/reading-study-fixed-client-20261209/`。其中 `before/` 备份 7 产品及 2 交接原文件；`candidate/` 保存保留所有现有小程序功能的完整候选。
- 北京时间 2026-12-10 凌晨，主 agent 已在固定源成功应用两个精确补丁；`after-apply-audit.json` 全通过，实际固定源 `fixed-validation.json` 的所有命令通过。结束仍 76 modified / 38 untracked 入口，分支/HEAD 不变。未 commit 固定源，未 push 固定源，未微信上传、提审或发布。

## 产品行为与保留项

精读任务在学生列表和详情提供“进入精读／查看精读”，使用既有 webview 打开服务端绑定任务链接；从网页返回详情时刷新任务状态。家长页面增加总句数、已提交、未提交、仅看解析计数和逐句记录，首次标注得分显示“分”。全篇每句标注并实际提交才计完成，不设分数门槛；直接看解析或跳过不计完成。

固定源新增的 `createLoadGuard`、加载/失败/重试门禁、卸载取消和响应版本保护全部保留。精读入口沿用这些门禁；原有网页任务清理旧计时、禁用普通计时/上传/提交仍生效。家长写作结果归一化、报告模板和“打字准确率”保持。独立只读审阅结论见 `independent-review.md`。

学生任务详情的精读分数单位也改为“分”，普通任务继续使用原单位。精读完成与身份最终仍由网页/后端约束；本轮不新增小程序提交接口。

## 验证与可复现命令

私有合并候选及应用后实际固定源均验证通过：24 Node 测试（既有 web_practice 11、student_home 3、精读入口 5、家长 3、发布兼容 2）、3 个 JS 语法、官方 32 WXML、整批 35 WXSS。WXSS 必须整批交给官方编译器解析 import。记录见 `candidate-validation.json` 与 `fixed-validation.json`，保存每条命令、退出码和输出。精读测试 harness 使用固定源实际 page-load 模块及异步刷新，定位实际逐句 heading，并保留原 writing_typing 标签和更强的 webPractice 模板门禁；新增发布兼容测试验证旧计时清理及失败刷新后禁止陈旧链接、成功重试恢复入口。

以下命令从实施树执行，审计只读固定源。测试文件复制到私有临时目录，`miniprogram` 链接到实际固定源；不会向固定源添加测试文件。使用官方 wcc/wcsc 二进制，不要求微信 CLI 服务端口或登录：

```sh
python3 docs/reviews/reading-study-tasks-20261209/client-release/audit_fixed_source.py before
python3 docs/reviews/reading-study-tasks-20261209/client-release/validate_client.py /Users/zhouxin/Desktop/studytracker-release --output docs/reviews/reading-study-tasks-20261209/client-release/fixed-validation.json
python3 docs/reviews/reading-study-tasks-20261209/client-release/audit_fixed_source.py after
```

`before` 只能在应用前执行。主 agent 应用前先核 baseline，再从固定源依次执行（第二条是实际写入）：

```sh
git apply --check --whitespace=error-all /private/tmp/studytracker-reading-study-tasks-20261209/docs/reviews/reading-study-tasks-20261209/client-release/client-increment.patch /private/tmp/studytracker-reading-study-tasks-20261209/docs/reviews/reading-study-tasks-20261209/client-release/handoff-increment.patch
git apply --whitespace=error-all /private/tmp/studytracker-reading-study-tasks-20261209/docs/reviews/reading-study-tasks-20261209/client-release/client-increment.patch /private/tmp/studytracker-reading-study-tasks-20261209/docs/reviews/reading-study-tasks-20261209/client-release/handoff-increment.patch
```

`audit_fixed_source.py after` 要求全部 2677 个文件集合、分支、HEAD 和 Git 状态不变，恰好这 9 个既有文件的字节改变且与候选一致，其他 2668 个文件字节保持；它生成实际源安全审计和目标前后 SHA。应用后不要重复 `git apply`，可用只读验证和 `after` 审计重查。候选测试均是合成数据，不访问生产或真实学生。

## 证据与可见范围

- `baseline.json`、`applied-source.json`：固定源、分支/HEAD，私有完整 manifest 路径/SHA 和计数。
- `target-sha256.json`：7 产品 + 2 交接原始、候选和实际应用后 SHA。
- `before-status.txt`、`after-status.txt`：完整 Git 状态；所有既有脏路径保留。
- `before-apply-audit.json`、`after-apply-audit.json`：实际全树不变校验结果。
- `client-increment.patch`、`handoff-increment.patch`：只含本次精确增量。
- `validate_client.py`、`audit_fixed_source.py`、`tests/`：复验工具与五组测试。
- `candidate-validation.json`、`fixed-validation.json`：候选与实际固定源逐命令验证输出。

2677 文件完整 before/after manifest 私有保存在 `/private/tmp/reading-study-fixed-client-20261209/evidence/`（目录 0700、manifest 0600），不入仓库，避免归档全树潜在敏感文件名。仅本机能完整重做这份基线比对；归档补丁/摘要不能代替固定源中尚未提交的历史候选。只读测试 runner 可在任意拥有完整候选的本机目录运行。

## 平台发布边界

官方模板/样式编译通过不等于微信开发者工具整包、真实设备或线上联调通过。主 agent 的 CLI `islogin` 返回 service port disabled；本轮未打开微信安全设置、未确认平台登录，也未进行上传、提审或发布。下一步仍从唯一固定上传根做 IDE 整包与真机验证，再按已有授权和实际登录状态推进平台发版。

固定源 `docs/CODEX_HANDOFF.md` 与 `docs/WORKLOG.md` 已同步本次事实，实际应用后由全树审计核实。后台与网页的已提交/推送/部署版本及数据库验收应查实施树最新 `docs/CODEX_HANDOFF.md`，不可根据本固定旧 HEAD 推断。

归档检查补充：原始 unified-diff 的空白上下文行保留合法前缀，仓库 `git diff --cached --check` 仅排除两份 `.patch` 文本；两补丁实际应用前已通过 `git apply --check --whitespace=error-all`，实际产品改动的空白检查通过。
