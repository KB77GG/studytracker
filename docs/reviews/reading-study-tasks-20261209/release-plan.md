# 独立精读任务发布准备审查

2026-12-09，本机审查路径 `/private/tmp/studytracker-reading-study-tasks-20261209`，分支 `codex/reading-study-tasks-20261209`，审查基线 `64548f84140ac033e3328ef628b42a929b5781c7`。本文件与发布工具是本机准备材料，**没有执行生产检查、建表或部署**。产品设计仍由主 agent 完成并验收，当前旧 `validation.json` 不覆盖之后的产品调整。

## 最小发布顺序

1. 完成网页精读设计与教师题库整合，跑对应验收；核查工作区与 `origin/main`，提交完整本轮产品/测试/迁移/发布工具到任务分支。先推任务分支，等业务 CI 全通过。
2. 只读确认生产当前 HEAD、tracked clean、真实 SQLite `/root/apps/studytracker/app.db`。下面的 `PRODUCTION_HEAD` 必须取当时完整值，不能照抄旧交接。
3. 执行新 `deploy_schema.py` 默认只读预检，再加 `--apply`。备份与新表完成后才推 main。`.github/workflows/deploy.yml` 对 main push 独立运行，只有旧拼写队列测试前置，**不会等待完整 CI**，也不会替你执行本次迁移。
4. main 部署 success 后用本轮提交 `RELEASE_HEAD` 执行只读核验。检查 5002、实际单 gunicorn worker、gthread/6 threads、文件 SHA、公开页面/静态资源、鉴权与新表。
5. 最后做实际网页匿名浏览器核验与必要的已授权合成身份验证。现有只读工具不会创建学生/任务、不会代真实学生提交，不能用其结果替代真实写回链路验收。
6. 小程序上传/提审/发布仍是独立链路；服务端文件 SHA 含小程序源码，不代表微信版本已经发布。最后由主 agent 同步两树交接与部署证据。

## 精确命令

在实施树执行；以下两个 HEAD 是操作前核实并填写的完整 SHA，不能保留占位符执行。

```bash
ssh root@47.110.45.193 'cd /root/apps/studytracker && git rev-parse HEAD && git --no-optional-locks status --short --untracked-files=no'

/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-tasks-20261209/deploy_schema.py --expected-head PRODUCTION_HEAD --database /root/apps/studytracker/app.db --output docs/reviews/reading-study-tasks-20261209/production-schema-preflight.json

/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-tasks-20261209/deploy_schema.py --expected-head PRODUCTION_HEAD --database /root/apps/studytracker/app.db --apply --output docs/reviews/reading-study-tasks-20261209/production-schema.json

/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-tasks-20261209/verify_deployment.py --head RELEASE_HEAD --database /root/apps/studytracker/app.db --output docs/reviews/reading-study-tasks-20261209/deployment.json
```

`deploy_schema.py` 通过 SSH stdin 发送本机标准库代码与已审查 DDL，不依赖未部署的新服务代码。默认模式不备份、不建表、不写库。`--apply` 要求正确绝对 DB 路径、生产 HEAD 未变、tracked clean、已有 task/plan/profile/自主精读表和 ready 内容；若新表已存在，只允许与当前完整 schema 完全一致的只读复验，不盲修未知表。

首次 apply 用 SQLite backup API 在 `/root/backups/reading-study-tasks-<UTC>-<随机值>/app.db` 保存在线一致备份，目录 0700、文件 0600；备份 `quick_check=ok` 后才开始 `BEGIN IMMEDIATE`。只执行已审查的 1 条 CREATE TABLE + 5 条 CREATE INDEX，核字段/FK/唯一键/所有索引，对比其他 schema 原样，事务内重复执行验证幂等，新表行数必须 0。失败不自动恢复整库，备份不下载。脚本输出仅路径、版本、计数和完整性结果；不会输出学生身份、答案、token、Cookie 或环境配置。

`verify_deployment.py` 复用上一轮 `reading-study-practice-20261209/verify_deployment.py` 的标准库 runtime/HTTP 检查，manifest 包含本轮全部当前产品变更及依赖页面/渲染器；按指定 commit 构建 hash，远端 tracked HEAD 必须完全匹配。新检查读取数据库时强制 `mode=ro` + `query_only`，完整比对新表 schema/FK，只返回总行数、新任务总数与数据库文件权限元数据。新增 GET 探针覆盖未登录布置目录/老师单任务复盘和非法任务 ID 的失败关闭；没有 POST。

## Schema、权限与准确性风险

- 本次只新增 `reading_study_task_attempt`，不 ALTER 原 Task/PlanItem/自主 attempt 表，也不重导入原解析。task_id、student_id 两个 FK；`(task_id, sentence_id)` 唯一；首次/最近结果可空。现有迁移与 ORM DDL 一致性测试通过。迁移入口 dry-run 本身只输出 DDL、不核数据库，发布包装器补足了真实路径/schema/备份检查。
- `api/__init__.py` 的 checkfirst 会在服务启动时补建表，不能把它当作发布迁移方案：它没有私有备份，也不能证明已有表/索引正确。数据库文件由现有应用继续使用；本机工具未读取生产文件权限，发布核验会输出实际 UID/GID/mode，不预先声称生产权限已通过。
- 完成判定必须来自本次任务冻结句子清单与 task-specific 提交记录：skip 不算；后续有效标注提交算；无分数门槛，首次无可评分项时 `Task.accuracy=NULL`，真实 0 分保留。自主或旧任务记录不得预先完成新任务。现有本机回归已覆盖这些语义；设计调整后应重跑对应真实 app 测试。
- capability token 同时核 Task 与 PlanItem，已知学生身份必须一致；老师/课堂模式不能代交。布置仍用既有 staff+CSRF 服务；无 TeacherStudentLink 的作者仅看自己的任务，不能因此读取自主历史/全局收藏。这是应用权限，不能只靠数据库 FK 替代。
- 若部署后已经产生独立精读任务，不可直接退回不认识该类型的旧业务版本。新增表和历史记录必须保留；数据库备份是故障恢复证据，不能整库覆盖后来正常学习记录。应先评估已有新类型任务再选择前进修复或兼容回退。
- 本次功能不自动启用旧自动布置 timer，也不提前给真实学生创建任务。凌晨一次性授权范围独立。

## 本机发布工具验证

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -W error::ResourceWarning docs/reviews/reading-study-tasks-20261209/test_release_tools.py -v
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_reading_study_tasks.TaskMigrationTest -q
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m ruff check docs/reviews/reading-study-tasks-20261209/deploy_schema.py docs/reviews/reading-study-tasks-20261209/verify_deployment.py docs/reviews/reading-study-tasks-20261209/test_release_tools.py
```

结果：安全 fixture 7/7，迁移模型一致性 1/1，Ruff 通过；默认预检不写库/不备份、备份先于 DDL/0700/0600、只允许新表/索引、未知库与不兼容表拒绝、重跑只读、读回只返回聚合、缺唯一约束拒绝均通过。另用 `TaskFixture` 的私有临时 SQLite + Flask 实际 GET 新工具的 4 条鉴权探针，状态/error/no-store 全部符合，生产访问 0。
