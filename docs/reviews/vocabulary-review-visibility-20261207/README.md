# 2026-12-07 网页错词复习入口与次日可见性

本任务在 `/private/tmp/studytracker-vocabulary-review-20261207`、分支 `codex/vocabulary-review-visibility-20261207` 实施，基线/当前 HEAD `55250d58d5836445a22fb141e38f543787cf0774`。业务发布版本3a36427b已commit/push到任务分支和main并部署；无生产学生数据写入。本记录不保存学生身份、作答明细、账号 ID、token 或生产快照。

## 12-08 发布完成

用户明确授权后，c4a76407修复及3a36427b导入排序修正已提交/推任务分支和main；部署版本 `3a36427b0f43a3a09f707e3ec4c805e9a546231d`，[Deploy48040753853](https://github.com/KB77GG/studytracker/actions/runs/48040753853) 成功。下面12-07未发布/待授权文字为历史阶段，以本节、最新交接及deployment.json/ci.json为准。

部署后23文件SHA、26公网/回环HTTP均通过，实际feature flag开启；服务active/running/NRestarts0，1worker/5002/gthread6，planner timer禁用。生产Python执行17项新复习测试全部通过，强制memory-only SQLite、阻断网络/app/config/重模型，违规尝试0；没有打开生产数据库/创建学生账号/代答或通知，无schema、小程序发版。

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-review-visibility-20261207/verify_deployment.py --sha 3a36427b0f43a3a09f707e3ec4c805e9a546231d --server-tests --output docs/reviews/vocabulary-review-visibility-20261207/deployment.json
```

最终分支CI48039837605三个业务job全部通过，main CI48040754086三个业务job也全部通过，两次CI整体success。已有advisory lint仍报历史文件，本次改动文件无命中；首次CI暴露api/__init__.py既有导入顺序问题，已最小交换两行并真实app E2E2通过后发布。服务器原未跟踪备份/资源保持；源资料树原8M/27U及六非交接SHA保持。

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

本次业务已经commit/push/deploy为3a36427b；收尾交接证据单独`[skip ci]`提交同步任务分支/main，不触发重复部署，最终文档HEAD以Git实际为准。服务器最后核验23文件SHA/26HTTP和隔离17测试通过，service单worker运行、timer禁用。无生产数据库打开/学生数据写入/schema/策略入组变更/通知、小程序上传/提审/发布。

用户刷新网页即可使用练习中心、背词页或完成页的“今日错词复习”。已有active批次保持冻结，完成后再领取应用新排序；每批20，可显式继续。没有额外回填或清理步骤。若仍有某词不见，先只读区分冻结批次、同日冷却、任务结算与词义/能力，不改历史成绩。
