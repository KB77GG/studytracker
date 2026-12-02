# 每日任务处理台实施与验收

工作树 `/Users/zhouxin/.codex/worktrees/task-daily-workbench-20261202/studytracker`，分支 `codex/task-daily-workbench-20261202`，基线 `4ad2e6875efec08a669f361bbc4c5f6960eacd1f`。用户授权实现并上线试用。

## 实现

- 在原 `/tasks` 集成学生任务卡、进度弹窗、机动选题、待确认清单；复用原抽屉和资源入口。
- 独立蓝图与资源/处理/历史/建议服务；不修改 app.py/miniprogram.py，不新增 schema。
- source-linked 完整补做及旧补做关系追溯；保持原任务、PlanItem、成绩/计时/答案不变，新任务全新状态和访问凭据。历史词汇任务不自动切换新词汇引擎。
- 每项 SQLite 写事务内再校验；fingerprint 防预览后变更，稳定草稿键/来源+日期防重，失败项隔离；取消先于依赖它的补做，取消失败则补做阻断。
- 自动接手是明确取消所选学习线全部待发项，逐项显示影响；不会更改所有学生的启用开关。自动安排冲突、在做内容及整套/分篇重叠仍阻断。
- 仅 staff API，原有 CSRF/Origin 防护，no-store；响应不包含答案或学生任务访问令牌，不发送通知。

## 可复现验证

在实施树，使用 `.venv/bin/python`（本轮临时 symlink 指向 `/Users/zhouxin/Desktop/studytracker/.venv`；收尾移除）。

复跑时在此实施树创建同一临时链接：`ln -s /Users/zhouxin/Desktop/studytracker/.venv .venv`；已有虚拟环境时不要覆盖。测试后可移除自己创建的链接。

```sh
TZ=UTC PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary tests.test_task_planner_weekly tests.test_task_planner_reading_test tests.test_task_planner_auto_skip tests.test_task_planner_bundles tests.test_task_planner_recovery tests.test_task_planner_recovery_cutoff tests.test_task_batch_import tests.test_task_daily_desk tests.test_task_daily_e2e -v
TZ=UTC PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest tests.test_task_daily_desk tests.test_task_daily_e2e -v
node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js tests/test_task_planner_recovery_client.js tests/test_task_batch_client.js tests/test_task_daily_client.js
.venv/bin/ruff check api/task_daily_desk.py services/task_daily*.py tests/test_task_daily*.py
.venv/bin/black --check api/task_daily_desk.py services/task_daily*.py tests/test_task_daily*.py
git diff --check
```

- 整套安排回归260项通过；随后补精听零基句号/写作兼容用例与修复，新增模块31项通过（含2项全应用E2E）。Node90项通过；定向ruff/black/diff通过。
- E2E走真实助教接口→创建补做→学生真实阅读提交判分→次日调度；验证原成绩保留、其他学习线继续、取消线不恢复、多次补做可追溯。全部为临时合成库，禁止外网/通知。
- 同一源任务双线程并发：恰好1项published+1项done，总任务数原1+新1；03:00前后门禁、内容/状态过期、CSRF/角色、丢回包、不同内容复用草稿键、批内冲突、失败隔离均有测试。
- 初版测试暴露不存在的 Task.updated_at、重复检查适配器参数问题，已修复。精听追加用例第一次使用错误的合成资源ID失败，改为既有注册规则 `ielts10_test1_s1` 后31项通过；产品同时修正选句使用0基下标。

## 浏览器验收（本机 CUA）

`TZ=UTC PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m tests.recovery_e2e_support --serve`，仅 `127.0.0.1:5098` 合成助教/学生。

已走通：加载任务台→展开学生→补做被自动线阻断→加入改为人工→预览明确两条取消影响→确认→新增一条任务/取消两条待发，清单清空；原抽屉机动口语选题→只入清单未发布→刷新草稿恢复；原位进度显示完成率/用时/反馈，页面console无error。默认705px宽度发现标题被按钮挤压，窄屏堆叠断点调整到900px；刷新后实测705px视口单列556px、无横向溢出、console仍0error。真实学生/微信客户端未操作。

## 发布与未验证

发布事实见 `production-acceptance.json` 和交接顶部。生产只做版本、文件SHA、匿名门禁、服务健康核对，不拿真实学生做写入测试。尚无助教真实小批量使用反馈、长期稳定性及生产规模耗时证据；本版完整补做，不自动拆剩余题目。

## 生产发布事实（2026-12-02）

- 业务提交 `dba2a988fb31290e682941c85c4e3f4178569d74` 已推送任务分支与 main；分支 CI `46887026421` 三个业务 job 成功，advisory lint 保留既存失败。Deploy `46887906042` 成功。
- `.venv/bin/python docs/reviews/task-daily-workbench-20261202/verify_release.py --head dba2a988fb31290e682941c85c4e3f4178569d74` →38/38通过。服务器 HEAD正确、tracked clean、active/running/NRestarts0；实际单gunicorn worker、gthread6/5002；10产品文件SHA一致，回环+公网登录200、tasks登录门禁、daily bootstrap匿名401/no-store、JS/CSS SHA一致。
- 服务启动 `2026-12-02 21:06:47 CST`。没有本轮新增schema、配置、真实学生任务写入或通知；标准部署脚本既有幂等迁移/静态同步/重启照常。微信小程序未修改、未上传/提审/发布。
- 合成5098服务已停止，临时.venv软链接收尾移除。生产登录后的真实规模/助教小批量使用仍待验；本机/CI合成真实学生提交通过不等同生产真实学生试用。
- 主分支CI46887906172三个业务job全部成功、overall success，既有advisory lint失败如实保留；最终结论见 `main-ci.json`；部署及生产证据分别为 `deploy.json`、`production-acceptance.json`，分支CI为 `branch-ci.json`。收尾文档以skip-ci提交同步两分支，不再次部署；服务器业务HEAD保持dba2a988。
