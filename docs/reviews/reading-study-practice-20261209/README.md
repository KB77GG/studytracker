# Reading Study 精读实施、发布与验收（2026-12-09）

**已提交、推送main并部署，生产数据库迁移、真实保存/教师权限与清理均通过。** 本轮用户让重新拉取后，已取得 `origin/claude/beautiful-dijkstra-4yzawj@de390cb0a2048bc911fcb896543c2f42091f4349`（其3个提交基于当前a0d6939b），原先缺分支阻塞已解除。判分文件与该分支逐字节一致，未改规则或参考数据。

## 当前工作树与成果

- 实施树 `/Users/zhouxin/.codex/worktrees/reading-study-practice-20261209/studytracker`，分支 `codex/reading-study-practice-20261209`，基线 `a0d6939bafb175c6fd3556a5a7008763a60a5081`；业务提交 `2f49e21aacbdf4613c916fd31d4d215beb46f65b`。上游增量用审阅后的patch接入，保留原前端改动。
- 原资料树 `/Users/zhouxin/Desktop/studytracker`，main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U保留，仅镜像两交接。新产品代码仅在实施树；原目录没有本轮新业务实现。详细开工/收尾状态见 `worktree-state.json`。
- 规范方案统一为 `docs/reading_study_intensive_reading_plan.md`；删除前轮自己创建的重复副本，原用户附件未动。
- 学生标注、嵌套下划线、草稿、真实判分对照、跳过/重做、查词/积累、总结及老师首次/最近记录页已完成；三JS各自负责页面、纯渲染和老师页，页面编排463行。
- 用户已明确选择“直接看解析也记录先看答案”：未提交句在展示解析前使用既有skip API记录，重复查看不增提交次数，已独立提交后看答案不改首次；失败保留答案未展示并可重试。修复迟到skip响应覆盖新submit的前端竞态。
- 后端原子SQLite upsert保证首次结果不可覆盖、并发次数不丢；学生GET/POST增加本人first_result，刷新后首次统计不伪用最新结果。权限按绑定和软删除过滤、private/no-store；非有限数值输入400，评分文件不改。老师/课堂模式不继承旧姓名session写学生记录，学生账号仍优先。
- 收藏GET保留saved并添加items，保存后读取本篇权威列表，处理切句、跨篇、全局去重与并发；老师时间按Asia/Shanghai显示。CI已加入新模块及真实应用回归。
- 没有改 `app.py`、`api/miniprogram.py`、小程序、源阅读题或解析JSON；模型只加Reading Study分组的新表，迁移只建该表/索引。

## 精确验证命令与结果

以下命令在实施树执行；`PY=/Users/zhouxin/Desktop/studytracker/.venv/bin/python`，Ruff/Black同目录。

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_reading_study tests.test_reading_study_scoring tests.test_reading_study_practice -q
node --test tests/test_reading_study_client.js tests/test_reading_study_marking.js tests/test_reading_study_review.js tests/test_reading_study_entry.js tests/test_practice_modes.js
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/practice-web-batch1-20261126/run_tests.py tests.test_reading_study_app
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-practice-20261209/check_corpus.py
```

- Python **65/65**（28既有/收藏/身份 + 16判分 + 21提交/权限/并发/迁移）；包含六线程并发新增/重做、skip竞争、首次null/0保留、21篇汇总3次SELECT。仅既有datetime.utcnow弃用告警。
- Node **57/57**；实际Python TOKEN_CASES已原样锁定，含22客户端、15渲染、9老师、7入口、4模式测试。
- 完整真实Flask应用 **3/3**；真实蓝图注册、学生页/评分写库、老师页鉴权、五角色菜单。已有私有runner注入临时SQLite、禁网络、避免`.env/app.db`，network calls=0。新测试直接发现时skip，必须使用上述runner执行，已接CI。
- 全量 **317篇/12,657句**：required参考与全部labelled参考两种均12,217句满分、440句null；空标同样12,217句零分/440null；3,686句主干不可核对；failures=[]。内容SHA/计数见 `corpus-verification.json`。此测试独立于源文完整性导入校验，不掩盖下面5篇缺前言。

改动Python的Ruff全部通过（包含models.py）：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check api/__init__.py api/reading_study.py api/reading_study_practice.py api/reading_study_scoring.py models.py tests/test_reading_study.py tests/test_reading_study_practice.py tests/test_reading_study_scoring.py tests/test_reading_study_app.py scripts/create_reading_study_attempt_table.py docs/reviews/reading-study-practice-20261209/check_corpus.py docs/reviews/reading-study-practice-20261209/serve_integration.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/black --check --line-length 100 api/__init__.py api/reading_study.py api/reading_study_practice.py api/reading_study_scoring.py tests/test_reading_study.py tests/test_reading_study_practice.py tests/test_reading_study_scoring.py tests/test_reading_study_app.py scripts/create_reading_study_attempt_table.py docs/reviews/reading-study-practice-20261209/check_corpus.py docs/reviews/reading-study-practice-20261209/serve_integration.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/black --check --line-length 100 --line-ranges 2964-3004 models.py
git diff --check
git diff --exit-code -- app.py api/miniprogram.py miniprogram data/reading_study
```

以上通过；models.py仅检查新增模型范围，保留巨型文件其他存量格式。全库 `ruff check .` 仍158项存量告警；全库 `black --check --line-length 100 .` 仍有262文件需格式化，未全库自动修复。完整本机日志 `.tmp/reading-study-practice/{python-final,node-final,full-app-tests,ruff-final,black-final}.txt`。`validation-summary.json`为汇总事实。

## 真实浏览器与迁移验收

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-practice-20261209/serve_integration.py --port 5018
node docs/reviews/reading-study-practice-20261209/browser_integration.cjs
```

实际两蓝图+SQLite+判分+权限：**203断言通过**，1440/390各7张截图，共14张 `integration-screenshots/`，结果 `browser-integration-results.json`。测试合成账号和3句教材示例，但不伪造attempt/review接口：满分100、仅主语核心词partial10、重做/刷新保留first100、null/unverified、skip/直接解析标记、积累真正写入与删除、老师/助教仅绑定、外人403、管理员全部、匿名saved:false且无DB行均真实执行。原直接解析五模块和术语弹窗保留。零pageerror/横向溢出；全部截图目检通过。**仅查词外部服务固定为本地响应**，验证成功/429和收藏交互，没有向外部词典发请求。

服务仅绑定127.0.0.1，临时目录自动清理。先仅建立身份/Phase1表，再子进程调用标准库脚本dry-run/apply/repeat：quick_check=ok，attempt索引5（含唯一索引），dry-run SQL SHA `3c3516ab4b4c4b543bce8979233e85ad392b179764261eee95e9dd58932152eb`。5018已停止。

前轮 `serve_preview.py`、`browser_preview.cjs`、`browser-preview-results.json`、`screenshots/`保留为**历史合成契约预览**；它们不是本轮真实验收证据，不用来证明评分/权限/持久化。

## 既有数据导入限制

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/import_reading_study.py --create-tables --database-uri sqlite:////Users/zhouxin/.codex/worktrees/reading-study-practice-20261209/studytracker/.tmp/reading-study-practice/preview.sqlite
/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/import_reading_study.py --database-uri sqlite:////Users/zhouxin/.codex/worktrees/reading-study-practice-20261209/studytracker/.tmp/reading-study-practice/preview.sqlite
/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/create_reading_study_attempt_table.py --database .tmp/reading-study-practice/preview.sqlite --dry-run
/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/create_reading_study_attempt_table.py --database .tmp/reading-study-practice/preview.sqlite
```

312created/5failed；再次312skipped/5failed，ready312；建表dry-run/apply/repeat通过。五篇 `ielts20_test4_p3`、`ielts4_test3_p2`、`ielts6_test2_p1`、`ielts6_test3_p2`、`ielts9_test1_p2` 的原解析均没有任何pre-A句，但源题各有1段前言（135/117/2882/1223/576字符），报 `paragraph pre-A does not reproduce source text`。这是基线数据不全，未绕过校验、未改参考内容；导入脚本仍exit0不能称317全成功。上线时若需导入，应报告这5篇限制，不默默补造解析。此测试库无真实学生数据，不应提交。

## 生产发布与线上验收（已完成）

用户明确回复“没问题”，授权备份→建表→发布→线上核验。业务提交 `2f49e21aacbdf4613c916fd31d4d215beb46f65b` 已推任务分支和main；[Deploy 48304051829](https://github.com/KB77GG/studytracker/actions/runs/48304051829) success，生产HEAD与13个产品文件SHA逐项一致。分支CI48303021213三个业务job全部success；main CI48304051785三个业务job也全部success，整体success。存量advisory lint保留。

### 数据库

实际库 `/root/apps/studytracker/app.db`（config明确路径），SQLite3.37.2。操作前已有317条ready解析、收藏0，新attempt表不存在；本轮**没有重新导入解析**。标准库在线备份留在服务器私有 `/root/backups/reading-study-20261209-123406/app.db`，目录0700/文件0600、369971200bytes、quick_check=ok，不下载/不进Git。

`deploy_schema.py --apply --output production-schema.json` 已执行：标准库建表脚本dry-run→apply→repeat；全部字段/FK/唯一键/5索引逐项与内存DDL比对，原317条解析保留，新记录0，生产quick_check=ok。原迁移脚本及schema-result.json留在私有备份目录，迁移SHA见production-schema.json。没有导入生产app/config、启动重模型或改真实学生答题。

### 页面、接口与服务

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/reading-study-practice-20261209/verify_deployment.py --head 2f49e21aacbdf4613c916fd31d4d215beb46f65b --database /root/apps/studytracker/app.db --output docs/reviews/reading-study-practice-20261209/deployment.json
node docs/reviews/reading-study-practice-20261209/browser_deployment.cjs
```

13产品SHA、22个loopback/公网GET、317ready与唯一键全部通过。服务active/running/NRestarts0，实际单worker、gthread/threads6/127.0.0.1:5002。线上JS响应no-cache；API private/no-store/VaryCookie。老师HTML受现有app全局处理变为no-cache/no-store/must-revalidate，仍禁止缓存；第一次核验脚本误要求HTML保留private导致误报，原样保存deployment-first.json，仅修核验脚本后通过，未修改业务或再次部署。

公网浏览器1440/390共22断言通过：真实标注/评分10、匿名saved:false与attempt:null、不落库、老师页匿名302到login、无pageerror/横向溢出。production-1440.png与production-390.png目检通过；截图先滚回顶部，避免Chrome全页截图把sticky header画在当前滚动位置。结果browser-deployment-results.json。实际浏览器使用全新匿名context，不读取真实用户会话。

### 合成身份真实保存与清理

独立安全审阅及7项本地隔离测试先通过：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -W error::ResourceWarning docs/reviews/reading-study-practice-20261209/test_smoke_deployment.py
```

`smoke_deployment.py` 经SSH stdin送入生产venv，仅导入Flask签名器/纯判分模块，不导入生产app/config/models；明确参数如下（先无--apply只读预检，再加--apply）：

```bash
ssh -o BatchMode=yes -o ConnectTimeout=10 aliyun-server '/root/apps/studytracker/.venv/bin/python - --app-dir /root/apps/studytracker --database /root/apps/studytracker/app.db --backup /root/backups/reading-study-20261209-123406/app.db --private-dir /root/backups/reading-study-20261209-123406/smoke --expected-head 2f49e21aacbdf4613c916fd31d4d215beb46f65b --apply' < docs/reviews/reading-study-practice-20261209/smoke_deployment.py
```

已完成，不要重复对现有private-dir执行apply。私有journal/result/cleanup留在该smoke目录（0700/0600），不含密钥或Cookie；中断恢复可用同脚本和参数将--apply换成--cleanup-only，按nonce/id/created_at/attempt基线、指定篇句核对后精确清理，禁止按名字前缀批量删或整库恢复。

真实线上 `saved:true`：首提20→重做100，first_score/first_result仍20；另一句skip→submit100，skipped_before_submit=true；刷新恢复2条；老师HTML200、绑定summary/detail正确、未绑定403。finally删除2attempt/1link/2profile/1user共6行，remaining0，未建任务/发送消息或改真实学生数据。独立只读复查五类合成残留均0、全表attempt0、ready317；服务仍active/running/0restart，自动布置timer仍inactive/disabled。证据production-smoke-preflight.json、production-smoke.json、post-smoke.json。

### 交接、可见性与范围

本review与两交接随本轮发布授权以独立`[skip ci]`文档提交同步任务分支/main，避免再次重启应用；业务生产HEAD保持2f49e21a。实施树产品代码已commit/push/deploy，另一电脑可从远端获取；仅`.tmp/reading-study-practice/`的测试库/日志/upstream.patch不提交。原资料树旧main6ded77d2的既有8M27U保留，仅增量镜像两交接，不是已更新业务代码的工作树；完整状态在worktree-state.json。

网页可从原阅读题页面进入精读；老师使用`/reading/study/review`。无需微信上传/提审/发布，本轮小程序无改动。5篇全新导入的pre-A严格校验限制仍见上节；线上已有317ready均保留，不能把本机312成功误写为本次线上目录只有312。词典外部供应商本轮未发真实查询；真实学生本人操作未代做。下一步正常使用；若继续开发，使用实施树或远端最新分支，不要pull覆盖原资料树。
