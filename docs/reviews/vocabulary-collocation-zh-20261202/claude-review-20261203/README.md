# 353 条搭配补充：Claude 审阅材料

2026-12-03 整理完成；尚未由 Claude 审阅，未发送给外部服务。

## 交付内容

位于实施树 `outputs/01a2372f-57bb-7a72-9972-346d75d0f874/`：

- `搭配中文_353条_Claude审阅.xlsx`：两张可筛选表「待审清单」「来源上下文」。冻结前 5 行和前 2 列，审阅结论/置信度下拉框，浅黄色编辑栏。
- `搭配中文_353条_Claude审阅.csv`：UTF-8 BOM，完整上下文及空白审阅栏，推荐与说明一起提供给 Claude。
- `给Claude的审阅说明.md`：独立判断、四类审阅结论、原文保护、逐段中文、证据要求及返回 JSON 格式。

353 个词条 ID 无遗漏、无重复，涉及 104 本词书、351 组来源。上一轮状态 source_issue 290 / uncertain 63 仅供参考，并非已经确认的错误。26 条显示词条与原始字段不同，沿用现有应用规范化结果，同时保留原始值。原文未修订，审阅栏未填入任何预设结论。

来源为 `../release/recovery-20261203/remaining-exceptions.json`、本机 `tmp/collocation-recovery-20261203/source.json` 与两轮云复核最终候选/agent-decisions。353 条来源指纹和原英文完全匹配。来源文件 SHA 见 `source-validation.json`；交付 SHA/大小及精确结构检查见 `output-validation.json`。

## 复现与验证

在 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker` 执行：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/claude-review-20261203/prepare_data.py
/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node docs/reviews/vocabulary-collocation-zh-20261202/claude-review-20261203/build.mjs
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/claude-review-20261203/verify_output.py
git diff --check
```

构建使用本次 `load_workspace_dependencies` 返回的 Node 与 `@oai/artifact-tool`，`tmp/claude-review-353-20261203/node_modules` 是指向 `/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules` 的软链接。其他电脑须先重新定位 bundled runtime；没有上述本机来源缓存时，不能假设仅 clone 即可重建。

结果：导出 CSV 全字段与来源一致，Excel 两表逐条值一致，353 个 ID 唯一且审阅栏全空。导出的 OOXML 已确认两张筛选表、两组下拉、冻结 5 行/2 列、无公式。Artifact inspect 错误匹配 0 条；渲染检查两张表的开头、审阅栏及候选区，修正默认高饱和表格配色后可读、内容完整。预览保留本机 tmp；未在原生 Excel 打开验证，不冒称原生操作验收。

## 状态与下一步

- 分支 `codex/vocabulary-collocation-zh-20261202`，HEAD `560ac95fa10948416b2d3249d96c83d49186acb3`。开工 clean；本轮只新增本报告目录和本机输出，修改两交接文档，未 commit/push。
- 原资料树 `/Users/zhouxin/Desktop/studytracker`，main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，仅增量镜像两交接；8M/27 顶层 U/0 staged 保持，其余六个既有修改文件 SHA 与基线一致，其他任务新交接内容保留。
- 本轮未访问生产或云模型，未部署、重启、修改数据库或外部服务；前后端和小程序未改。上轮已记录的生产版本/13,339 条补译状态不作本轮重新验证的结论。
- 下一步将 CSV（或 Excel）与审阅说明交给 Claude，收到结果后按词条 ID、来源指纹、353 条完整性和英文/中文分段对应检查。需要改英文的条目另审出题影响，不能把审阅表直接视为生产导入授权。
