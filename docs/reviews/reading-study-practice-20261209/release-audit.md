# Reading Study 发布前独立安全审查 · 2026-12-09

审查工作树：`/Users/zhouxin/.codex/worktrees/reading-study-practice-20261209/studytracker`；分支 `codex/reading-study-practice-20261209`，审查时 HEAD `a0d6939bafb175c6fd3556a5a7008763a60a5081`，产品集成仍未提交，暂存区为空。用户已授权发布，实际备份、建表、提交、推送及部署由主 agent 执行。本审查没有访问生产、操作 Git 暂存/提交/推送或改业务文件，仅新增本文。发布后的实际状态以主 agent 的发布证据与最终交接为准。

## 结论

未发现本地候选代码中的发布阻塞问题。既有五篇 pre-A 导入失败仍必须如实保留，不能把 312 篇导入成功表述为 317 篇全部可用。生产 SQLite 版本、实际数据库路径/备份、现有表结构、目录覆盖、运行配置与部署后验证属于主 agent 的发布核验范围，本审查不声称已核实。

## 提交边界

只应显式暂存以下任务范围，**不得 `git add -A`，不得加入 `.tmp/`**。该目录在本工作树是未跟踪、并未被忽略，含测试 SQLite、patch 和本机验证日志。

- 配置/模型：`.github/workflows/ci.yml`、`api/__init__.py`、`models.py`。
- 接口/规则：`api/reading_study.py`、`api/reading_study_practice.py`、`api/reading_study_scoring.py`。
- 迁移：`scripts/create_reading_study_attempt_table.py`。
- 网页：`static/css/reading_study.css`、`static/js/reading_study.js`、`static/js/reading_study_marking.js`、`static/js/reading_study_review.js`、`templates/reading/study.html`、`templates/reading/study_review.html`、`templates/base.html`。
- 测试：`tests/test_reading_study.py`、`tests/test_reading_study_scoring.py`、`tests/test_reading_study_practice.py`、`tests/test_reading_study_app.py`、`tests/test_reading_study_client.js`、`tests/test_reading_study_marking.js`、`tests/test_reading_study_review.js`。
- 任务文档：`docs/reading_study_intensive_reading_plan.md`、本 review 目录、`docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`。

`git diff --name-only -- app.py api/miniprogram.py miniprogram data/reading_study` 为空；没有引入资料树其他任务改动，没有修改生产服务配置或小程序。新模型仅位于 Reading Study 分组。基线业务修复没有用旧资料树覆盖。

## 数据库与运行兼容

- 标准库建表脚本只含一条 `CREATE TABLE IF NOT EXISTS` 和四条 `CREATE INDEX IF NOT EXISTS`；没有 ALTER、DROP、DELETE 或历史数据 UPDATE。路径不存在会拒绝运行，dry-run 不连接数据库；connection 正确关闭。模型/DDL 一致性与重复执行已有通过证据。
- `IF NOT EXISTS` 不会修复已存在但结构不同的表。主 agent 应在迁移前后比对表字段、唯一键/FK、索引；不能仅凭脚本退出 0 判断结构正确。
- 提交唯一键为学生/篇章/句子。数据库原子 upsert 使用 `CASE` 与数据库侧计数增量，保存首次结果后不再覆盖；skip 只有在首次提交前设置标记，已提交后 skip 不擦除结果或增加提交次数。写事务内读取响应快照，后续提交不会把本请求的计数响应覆盖。
- 运行写入范围是该学生的精读记录或既有收藏表；不改原阅读成绩、任务、解析内容或学生基本资料。教师查看接口是只读；管理员与绑定教师/助教范围、软删除、匿名和停用账号边界均有覆盖。
- 原子 upsert 要求 SQLite **3.24 或以上**，未依赖 `RETURNING`。主 agent 应读取生产 `sqlite3.sqlite_version`。六个候选生产 Python 模块通过 `ast.parse(..., feature_version=(3, 10))`；没有 Python 3.11 专属运行导入。`models.py` 中 `datetime.UTC` 仅是解释兼容性的既有注释。
- 所有精读 practice 蓝图响应为 `private, no-store`，并 `Vary: Cookie`；外站 Origin 拒绝。非有限数值在 API 边界返回 400，不改变判分。
- 判分模块实际文件字节与 `origin/claude/beautiful-dijkstra-4yzawj:api/reading_study_scoring.py` 完全相同，未更改任何规则。既有 65 Python、3 真实应用、57 Node、203 浏览器断言结果在本轮未无意义重复运行。

## 归档与凭据检查

审查时本 review 有 39 个文件，其中 28 个 PNG（历史预览与真实集成各 14）。文本模式扫描未发现私钥头、GitHub/OpenAI 令牌、实际 Bearer 值或会话 Cookie 值；脚本中的测试 secret、占位 password_hash 明确用于隔离的合成账号。随机集成 secret 只在内存生成，不写报告。截图生成代码只使用临时合成账号与教材示例，报告中不含真实学生记录。

`serve_integration.py` 只绑定本地回环，拒绝复用已存在数据库，临时目录/数据库自动清理，attempt/review/expression 使用真实蓝图；唯一外部词典响应是本地 fixture。历史 `serve_preview.py` 等产物已明确标为合成契约预览，不能代替真实评分/权限/持久化验证。验收脚本没有被导入生产应用。

README、validation-summary、worktree-state 在本审查时仍保留“等待授权/未提交”等实施阶段状态；主 agent 应在发布完成后更新，避免将历史状态误当当前结论。本审查不擅自预写“已部署”。

## 发布辅助脚本补充审查（业务提交 2f49e21a 后）

主 agent 已报告业务提交 `2f49e21a` 推送任务分支；本补充审查仍仅在本机读代码/证据，未执行 SSH、生产 HTTP 或生产数据库操作。

- `verify_deployment.py`：远端只读指定产品 SHA、运行状态、配置字面量、进程子项，HTTP 仅匿名 GET 且禁重定向；SQLite 同时使用 `mode=ro` 与 `query_only=ON`，仅读结构和聚合计数。输出不含页面正文、Cookie、环境变量或异常负载。用本机合成临时 SQLite 实际执行 `database_checks()`，结果通过且数据库字节前后相同；脚本及 `deploy_schema.py` 均通过 Python 3.10 语法解析。
- `deploy_schema.py`：只复制已确认数据库的在线备份到服务器私有目录，备份先 `quick_check`，目录/文件限制 0700/0600；迁移脚本 SHA 校验后 dry-run/apply/repeat。新表若已存在则拒绝猜测；新表字段、索引、唯一键和 FK 与内存基准逐项比较，Phase1 仅计数读取，未执行任何原表写入。
- 已有 `production-schema.json` 报告 SQLite **3.37.2**、新表初始 0 行、模型结构一致、五个索引（含唯一索引）、`quick_check=ok`、Phase1 **317→317**，备份权限 0600。本审查确认报告与脚本设计一致，不将本机报告阅读等同独立线上重验。生产数据库绝对路径是主 agent 前置核实的输入，本审查没有重新读取服务器配置。

### 合成账号 HTTP smoke 与失败清理

`smoke_deployment.py` 初稿经本审查提出四项恢复/清理问题后已修正：种子事务中只在所有插入成功后一次性写完整 ownership journal；文件与目录都 fsync 后才提交数据库；finally 从已落盘 journal 读取恢复事实；缺少任一根身份时，只有全部根及关联行都已消失才允许幂等成功，否则拒绝清理；关联表同时检查 `created_by`，最外层异常只输出固定错误码或异常类型。

最终脚本边界审查通过：默认只读，`--apply` 要求单独的现存完整备份和新建私有目录；只连接显式回环 HTTP，禁代理/重定向。创建一个随机 nonce 的合成教师、两个合成学生及一条绑定；只对合成学生在现有阅读篇章的两个指定句子做实际提交/跳过/重做。没有任务、通知、词典、真实学生作答或解析数据写入。签名只使用内存 secret，与当前 app 默认 Flask session serializer/basic protection 一致；不输出或持久化 cookie/密钥。

清理使用 `BEGIN IMMEDIATE`，先核对精确 ID、nonce 名称、创建时间、角色/账号关系，再核对 attempt ID 下界、创建时间、学生/篇章/句子、绑定角色/创建人；发现额外收藏、绑定或任何 user/student FK 依赖则整批回滚。DELETE 仅作用于已校验的精确行 ID。私有 journal 先于提交落盘，支持 `--cleanup-only`，不靠恢复整库覆盖其他学生后来数据。错误和清理结果分别保存，不能把请求失败伪报成功。

独立复跑命令：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -W error::ResourceWarning docs/reviews/reading-study-practice-20261209/test_smoke_deployment.py -q
```

**7/7 通过（4.801s）**：真实本地 HTTP dry-run/apply/重复 cleanup，六张相关表逐行恢复原值；错误签名、种子中途失败、根身份改变、根缺失、额外 FK 依赖、非回环 URL 均验证失败边界，输出不含 secret 或合成身份。此执行仅使用自动销毁的本地 SQLite 和 loopback 临时服务器；本审查未执行 SSH 或生产 smoke。可由主 agent 按已授权发布范围执行，实际结果需另外记录。
