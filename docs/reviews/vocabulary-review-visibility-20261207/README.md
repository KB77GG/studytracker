# 2026-12-07 网页错词复习入口与次日可见性

本任务在 `/private/tmp/studytracker-vocabulary-review-20261207`、分支 `codex/vocabulary-review-visibility-20261207` 实施，基线/当前 HEAD `55250d58d5836445a22fb141e38f543787cf0774`。当前为本机未提交修复，未 push、部署或修改生产数据。本记录不保存学生身份、作答明细、账号 ID、token 或生产快照。

## 12-08 发布进度

用户已明确授权提交、推送并部署。发布前 origin/main 仍基线55250d58；服务器只读确认仍c63e74e0、tracked clean、服务运行且自动布置timer禁用。下面“待授权/尚未发布”是12-07完成本机实现时的状态；最终以最新交接与deployment.json/ci.json为准。

## 已确认原因与修复

用户确认使用网页正常背词流程。原网页没有独立今日复习入口，主要依赖未开始且可写的新词汇任务触发；已经开始、已完成或过期任务容易漏掉复习。

此外，旧词汇 v2 错误按作答时间 +24 小时到期，历史积压也会将昨天的新错词排到首批 20 项之外。前期生产严格只读诊断确认错误/掌握度记录存在且 summary 非零；不能描述成记录丢失。晚间候选模拟只代表没有后续作答时的排序，不是未来实测。

修复包含：

- 练习中心、正常背词页和完成结果区增加“今日错词复习”；没有当前任务、原任务已完成或截止仍可独立复习。
- 独立页面 `/practice/vocabulary/review` 复用当前作答、反馈、订正、恢复、计时，不改原任务答案或成绩。来源任务链接严格验证归属。
- 新 API `/api/practice/vocabulary/review` 使用既有学生身份和网页 feature flag；共享 CSRF、Origin、身份与 JSON 大小限制。GET/state/sync 只读，明确点击才 claim/continue。答案脱敏、题目/session token、当日校验和结算幂等仍保留。
- 独立入口可以继续当天来源任务已关闭的复习批次；保留 origin_task_id，不清洗来源。`independent_review` 是可信服务器参数，客户端伪造字段不能解除旧任务限制。
- 旧 v2 真实错误（stage=0、有 last_answer、有原到期计划）从错误的北京时间下一自然日可领取；昨日真实错词优先，原错误能力先于关联能力。已有 +24h 记录用纯查询规则兼容，无数据库回填。正常巩固、未测能力不提前。
- 每批最多 20 项、同一词义当天冷却、已领取批次冻结、锁内重验保留。完成一批可明确选择继续；原关联练习在后续日期仍可复习。
- 现有自然日策略试点及 optional/maintenance 选择逻辑保持；不自动扩大学生入组。小程序源码未改，但共用旧 v2 后端的到期/排序规则也会生效。
- 摘要失败显示重试，不伪装成零项；丢响应重试原批次，不隐式开启下一批；跨日旧反馈和跨标签身份变化有专门防护。

## 自动验证

以下命令在本任务 worktree 执行，统一前缀：

```sh
export PYTHONWARNINGS=ignore TZ=UTC PYTHONDONTWRITEBYTECODE=1
PY=/Users/zhouxin/Desktop/studytracker/.venv/bin/python
```

调度/学习/分页/cache 共 159 项：

```sh
"$PY" -m unittest tests.test_vocabulary_context_availability tests.test_vocabulary_review_performance tests.test_vocabulary_autonomous_review tests.test_vocabulary_group_learning tests.test_vocabulary_group_learning_api tests.test_vocabulary_numeric_learning tests.test_vocabulary_numeric_review tests.test_vocabulary_flow_backlog_gate tests.test_vocabulary_due_cache tests.test_vocabulary_review_selection tests.test_vocabulary_stage2_adversarial tests.test_vocabulary_cache_lifecycle tests.test_vocabulary_error_calendar -q
```

网页与真实全应用链路（最终数量见 validations.json）：

```sh
"$PY" -m unittest tests.test_task_plan_item_sync tests.test_vocabulary_task_submission tests.test_practice_student_identity tests.test_practice_vocabulary_tasks tests.test_practice_vocabulary_web tests.test_practice_vocabulary_routes tests.test_practice_vocabulary_feedback tests.test_vocabulary_collocation_glosses tests.test_practice_vocabulary_recovery tests.test_vocabulary_answer_contracts tests.test_practice_vocabulary_task_list tests.test_practice_vocabulary_adversarial tests.test_miniprogram_grading tests.test_task_date_gate_display_contract tests.test_practice_vocabulary_review_routes tests.test_vocabulary_review_web_e2e -q
"$PY" -m pytest tests/test_task_date_gate.py -q
```

试点策略/隔离/性能共 152 项：

```sh
"$PY" -m unittest tests.test_vocabulary_error_queue tests.test_vocabulary_error_review_integration tests.test_vocabulary_error_reports tests.test_vocabulary_policy_management tests.test_vocabulary_graduation_checkpoints tests.test_vocabulary_checkpoint_migration tests.test_vocabulary_pilot_metrics tests.test_vocabulary_pilot_selection tests.test_vocabulary_policy_performance tests.test_vocabulary_pilot_activation -q
```

网页真实 DOM/事件/Transport 与既有导航：

```sh
node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_timing.js tests/test_practice_vocabulary_answer_contracts.js tests/test_practice_vocabulary_review_client.js tests/test_practice_task_lists.js tests/test_practice_shell.js tests/test_practice_center_identity.js
```

新增 calendar、独立 API、全应用 E2E、Node client 四个测试模块均已接 `.github/workflows/ci.yml`。目标 Ruff、Black、JS 语法、`git diff --check` 单独核验。网页回归日志的 SQLAlchemy OperationalError 是既有故障注入测试，结果按 suite 的 OK 判断。最初两处旧测试强制要求先练关联能力，与新“先练原错”规则冲突，已更新并加强后续关联练习、同日冷却和原答案不变的断言。

## 真实浏览器验收（仅本机合成数据）

```sh
"$PY" -m tests.vocabulary_review_web_e2e_support --serve
# loopback 127.0.0.1:5099/__e2e；临时 SQLite，合成账号；外网请求被拒绝
```

真实 Flask app/模板/API，前一天通过 HTTP 完成普通词汇任务并答错一次，再切换到次日早上，添加超过一批的旧积压。浏览器已完成：无当前任务的练习中心 → 今日复习摘要 → 首项为昨日原错误 → 错答反馈 → 正确订正 → 完整 20 项结算 → 显示剩余 5 项 → 返回列表 → 原完成任务仍保留 50% 首答成绩 → 完成页复习入口 → 返回原任务。浏览器 console error 为 0。自动 E2E 另对原 Task/学习题/任务答案/结算/听写记录/成绩逐字段快照比对。

真实浏览器没有读取或代答真实学生。先前生产只读诊断采用 SQLite mode=ro、query_only、authorizer 拒写，最小 Flask 仅加载 models/纯查询，不 import app/create_all/claim/settle；写入尝试与数据变更、ORM 待写均为 0。

## 发布边界与下一步

本任务尚未 commit/push/deploy；既有后端仍是上一任务业务 `c63e74e0e01e04ec4c2d95c93a9be08697da3f7e`，远端 main 文档基线 `55250d58`。无 schema、生产回填、学生策略变更、推送通知或小程序上传/提审/发布。自动布置仍停用；本轮没有重新读取或变更服务器服务/定时器。

获得本次明确发布授权后，在本任务分支提交推送、确认分支 CI，再合并 main 触发后端部署。核验服务器 HEAD、业务文件 SHA、5002/单 worker/gthread6、feature flag 和公开静态资源；用服务器临时 SQLite 运行新合成回归，不向真实学生推任务或代答。线上只读核验指定学生 summary/候选时不保存身份明细；已有 active 批次保持，完成后新批才应用新排序。部署后滚动更新两交接与验证结果。
