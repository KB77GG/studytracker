# 搭配中文释义发布记录（2026-12-03）

用户在本地实现交付后回复「好，那你做吧」，本轮继续批量补译、校对和发布。当前进度以本节和 CODEX_HANDOFF 最新记录为准；上一层 README 保留 12月2日尚未发布时的历史验收。

## 当前基线与真实联调

实施树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`，分支 `codex/vocabulary-collocation-zh-20261202`，原基线 `e9581971b92eeb66aa188d8a0bdc0c9ea1f1b4a0`。本轮进入时保留上一轮全部改动状态，精确开工清单见上层 worktree-status（15M，9个顶层U）；新增 config.py 修改和本 release 目录。原资料树 main@6ded77d2 的既有8M/27U不覆盖。

生产初检：业务 HEAD `dba2a988fb31290e682941c85c4e3f4178569d74`、tracked clean、active/running、NRestarts=0，12月2日21:06:47 CST启动。部署脚本 SHA `6a6de931b72080b64f2029004accf18f1f983bf1f47e4a8f5dcdab6a234927e8`，执行 git fetch/reset、既有迁移及 restart，不自动完成本次新列迁移。故必须先独立迁移后 push main。

本机无 key，但服务器现有环境有 Qwen。密钥仅留在服务器进程，不复制、打印或写产物。调用已配置的阿里云端点，服务器只运行轻量 HTTP 请求，没有加载 app/学生库/Whisper/Kokoro。

初次批次失败，真实单条探针查明原默认 `qwen3-max-2026-01-23` 返回404 model_not_found，且服务器没有显式模型覆盖。账号模型列表可用 `qwen3.6-plus`，单条实测200，nature reserve译为自然保护区。此次将 api/qwen.py 与 config.py 默认模型一并修正为已验证可用的 qwen3.6-plus，显式环境覆盖仍优先；没有改生产.env。证据 qwen-probe.json。

## 候选流水线

- 只读导出未删除词书中有搭配的必要词条字段：16,179条、188书、29,537个片段；严格来源指纹去重15,929组。没有导出学生、成绩或账号数据。
- 20来源一批；本机 `run_translation.py` 编排和原子 checkpoint，通过SSH将词汇传给隔离的 `/tmp/studytracker-collocation-20261203/translate_remote.py`。密钥由远端既有环境读取；单进程最多24个网络线程，不修改生产应用文件。
- 每批先生成，再独立发起语义校对请求，校对可修正中文或标记 source_issue/uncertain；英文/条数/顺序必须逐字匹配。模型二轮通过不等同于老师人工审核，发布前另做agent样本复核；疑义条目保留英文，禁止为覆盖率强行通过。
- 初批40来源：39通过、1原文疑义，agent逐条查看译文。因大批量耗时，首轮8并发在完成前停止本任务专属worker，保留checkpoint，再以24并发继续；生产服务未停止。
- 全部词汇原始数据、候选及before/after journal在本机忽略目录 `tmp/collocation-release-20261203/`，不含凭据；远端发布journal另存服务器私有目录。输入/输出摘要、覆盖及异常记录在本release目录。

精确命令：

```bash
.venv/bin/python -u docs/reviews/vocabulary-collocation-zh-20261202/release/run_translation.py --limit 2 --workers 2
.venv/bin/python -u docs/reviews/vocabulary-collocation-zh-20261202/release/run_translation.py --workers 24
```

## 验证

本轮重新运行上层README同一主回归命令：Python3.13 **214通过**（新增去重测试已纳入总数）；Node **92通过**；原生3.10 **28通过**。默认模型修正后再跑新模块 **9通过**。日志 python-tests.log / node-tests.log / python310-tests.log / qwen-regression.log；初次联调的404已定位并修正，不沿用mock成功当真实服务可用。

静态检查：定向Ruff、Black、git diff --check通过。网页产品布局未再变，保留上一轮13项真实浏览器及截图；本轮将核对部署静态SHA/接口门禁/DB样本，不代真实学生答题。

## 发布状态

准备中。尚未生产迁移/导入；批量译文进行中。完成后的提交、CI、部署、覆盖和回滚证据将在本节补齐，不把当前准备步骤当已上线。
