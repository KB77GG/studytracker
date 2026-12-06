# 表格选题修复已部署 — 2026-12-05

业务提交 `98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a` 已推任务分支、快进 main 并部署。用户已明确授权发布及线上布置验收。本报告包含此前本机验收及本轮真实线上结果。

## 线上结果

| 内容 | 可选择数量 | 实际验收任务 | 结果 |
|---|---:|---:|---|
| 九分达人整套听力 | 12 | 40题 | 已布置、学生页面200 |
| 九分达人 Section | 48 | 10题 | 已布置、学生页面200 |
| 九分达人精听 | 48 | 75句 | 已布置、学生页面200 |
| 7天热榜阅读 | 60 | 13题 | 已布置、学生页面200 |
| 7天热榜听力 | 80 | 10题 | 已布置、学生页面200 |

`release/live-assignments.json`：在服务器通过公网 `https://studytracker.xin`，使用独立合成身份，真实执行目录GET→表格preview→commit→Task/PlanItem/范围/令牌绑定核对→学生任务列表→学生练习页面GET。五项全部成功，未提交答案或生成成绩，没有向真实学生布置。它是实际HTTP链路验收，不是浏览器点击/视觉验收；picker交互由101项Node回归中的DOM事件测试覆盖。

验收先创建SQLite一致性私有备份，随后创建1名临时助教和5名独立测试学生。最终按nonce和精确ID清理8表41行：Task/PlanItem/StudyPlan/StudentProfile/FollowupStudent/FollowupLog/AuditLogEntry各5、User6。清理检查使用物理及ORM外键、原有行保护及提交前残留核验；`cleanup.ok=true`。额外只读复核临时身份和任务剩余0，服务仍active/running/NRestarts0，公网login200，timer仍disabled/inactive。

备份仅在服务器 `/root/backups/studytracker/followup-catalog-20261205-98e94f7e/`（0700），`before.db` 358,313,984字节、0600、SHA256 `adbf3b0715404bd1efe405df6ba2370828ecf9fc8d69dbb20d96785f2b28c5f4`。私有journal/summary/cleanup留在该目录，不入Git；本仓库只有公共资源编号和聚合结果，不含账号、学生明细、Cookie或令牌值。没有用整库恢复覆盖正常并发学习。

## 发布和服务核验

- [任务分支CI47529276072](https://github.com/KB77GG/studytracker/actions/runs/47529276072) 与 [main CI47529886127](https://github.com/KB77GG/studytracker/actions/runs/47529886127) 的三个业务作业全部success，整体成功。既有advisory lint failure保留，无本次修改Python文件命中；目标Ruff通过。
- [Deploy47529886056](https://github.com/KB77GG/studytracker/actions/runs/47529886056) success，生产HEAD98e94f7e、tracked clean；9文件SHA与本机一致，回环/公网18项HTTP检查通过。
- 生产127.0.0.1:5002、单worker/gthread/threads6不变；自动布置runner仍空跑，timer disabled/inactive。此次未再次运行退役清理，无小程序改动/上传/提审/发布。
- 本机发布工具自测：真实loopback HTTP五场景、默认只读、清理后再次清理通过；独立清理安全回归3/3，覆盖旧profile引用碰撞、旧材料引用碰撞拒绝零删除，以及无物理FK旧schema的精确清理。文件见 `release/test_live_assignments.py`、`release/test_live_cleanup.py`、`release/synthetic-http-smoke.json`。
- 执行烟测脚本SHA `74e38b538262709078650256575baf930e2cc09dc9b640c487cf21bb8353a5ae`，经过独立复核后冻结执行。

## 本轮生产命令（已执行）

工作目录 `/private/tmp/studytracker-followup-catalog-20261205`。先默认只读，再显式apply；apply内部完成备份、验收、清理。服务器私有备份目录现已存在，保留用于复核。

```bash
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - 98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a' < docs/reviews/followup-catalog-20261205/release/verify_deployment.py
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - --expected-head 98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a --backup-dir /root/backups/studytracker/followup-catalog-20261205-98e94f7e' < docs/reviews/followup-catalog-20261205/release/verify_live_assignments.py
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - --expected-head 98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a --backup-dir /root/backups/studytracker/followup-catalog-20261205-98e94f7e --base-url https://studytracker.xin --apply' < docs/reviews/followup-catalog-20261205/release/verify_live_assignments.py
```

发布工具合成及安全回归命令：

```bash
PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/followup-catalog-20261205/release/test_live_assignments.py
PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/followup-catalog-20261205/release/test_live_cleanup.py
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < docs/reviews/followup-catalog-20261205/release/verify_post_smoke.py
```

五场景完整合成HTTP、3项安全回归及生产只读收尾均通过；release目录5个Python文件Ruff/Black通过。生产只读收尾最初以内联等价脚本执行，随后保存为verify_post_smoke.py供复核。

## 修复范围

补分页/中文别名/过期搜索响应保护；新增热榜阅读听力、写作、材料库、口语句序、虾滑、阅读/听力完整题组；保留目录建议分钟。版本化热榜阅读和掉榜听力均可布置/补做，机经提交前重验下线与内容。自动布置写接口仍410。

表格仍不提供普通阅读整套、精听片段/训练方式、词汇方式/顺序/目标、材料逐题配置，需要这些细项仍使用普通任务管理页。没有声称与 `/tasks` 的全部配置等价。

## 本机可复现验证


在实施树执行，统一使用原资料树虚拟环境。所有数据测试使用临时合成SQLite与资源，没有真实学生记录。

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -W ignore::ResourceWarning -W ignore::DeprecationWarning -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary tests.test_task_planner_weekly tests.test_task_planner_reading_test tests.test_task_planner_auto_skip tests.test_task_planner_bundles tests.test_task_planner_recovery tests.test_task_planner_recovery_cutoff tests.test_task_progress tests.test_task_daily_desk tests.test_task_daily_catalog tests.test_followup_catalog_extra tests.test_followup tests.test_followup_assign tests.test_task_planner_retire tests.test_task_planner_retired_routes tests.test_exam_sprint_student tests.test_exam_sprint_catalog -q
```

307项通过，52.341秒，exit0；`test-python.log`。其中故意注入的失败/回滚日志属于通过的测试情景。

```bash
node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js tests/test_task_planner_recovery_client.js tests/test_task_daily_client.js tests/test_followup_client.js tests/test_followup_assign_client.js
```

101项通过；`test-node.log`。新增真实picker事件处理器的DOM替身测试覆盖分页、搜索重置、响应乱序、选中热榜到提交预览、科目/题型参数、句序与建议分钟。不是实际浏览器验收。

```bash
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_exam_sprint_assignments tests.test_exam_sprint_catalog -q
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_daily_catalog tests.test_followup_catalog_extra tests.test_task_planner_retired_routes -q
```

分别11项/15项通过；`test-sprint-contract.log`、`test-independent-review.log`。上述模块与307项存在重叠，不应直接相加作为独立覆盖数。新增学生链路实际执行新目录GET→daily preview/commit→Task/PlanItem/token→撤回榜单→学生submit handler错token403/正确200/判分及Task完成；既有SQLAlchemy/UTC/资源释放警告保留。该学生测试文件原已在CI，两个新增catalog测试已加入CI。

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check services/exam_sprint_student.py services/task_daily_resources.py services/task_planner_resources.py services/task_daily_catalog.py services/task_followup_catalog_extra.py tests/test_task_daily_catalog.py tests/test_followup_catalog_extra.py tests/test_exam_sprint_assignments.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/black --check services/exam_sprint_student.py services/task_daily_resources.py services/task_daily_catalog.py services/task_followup_catalog_extra.py tests/test_task_daily_catalog.py tests/test_followup_catalog_extra.py tests/test_exam_sprint_assignments.py
node --check static/js/followup_assign.js
git diff --check
```

全部通过；`checks.json`记录命令和退出码。`task_planner_resources.py`在基线即有整文件Black差异，未作无关格式重写，Ruff仍检查该文件。

## 工作树和收尾同步

实施树 `/private/tmp/studytracker-followup-catalog-20261205`，分支 `codex/followup-catalog-20261205`，业务HEAD98e94f7e（基线e2610338）。业务12文件已commit/push/deploy；两交接及本证据目录使用独立 `[skip ci]` 文档提交同步任务分支/main，最终文档HEAD以Git实际状态为准，不重复部署业务代码。

原资料树 `/Users/zhouxin/Desktop/studytracker` 保持旧 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`；原8M/27顶层U保留，本轮只镜像两份交接，六个非交接修改SHA保持。`source-worktree.json` 和 `final-audit.json` 是发布前本机历史快照；当前状态以本README、release证据与交接顶部为准。新产品在实施树和远端main，不在这个旧main资料树。

下一步正常刷新「每日跟进→布置任务→＋选内容」使用；没有剩余发布/清理阻塞。用户也询问日后发助教表格由Codex布置的方式：可按表匹配/查重/布置并返回逐行结果，当前尚无新表格或每日定时任务授权。
