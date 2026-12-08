# 搭配中文释义：维护与发布

本功能给网页背词的熟悉材料、普通答后、订正和复习答后解析增加逐条中文。英文搭配 `usage_pattern` 继续用于出题；新字段 `usage_pattern_glosses_json` 只供展示，不参与题目生成、判分、任务身份或学习快照存储。小程序界面本期未改。

## 日常维护

在既有「词汇增强」页面找到词条，点击「搭配中文」。英文只读，逐行填写中文，点击「保存并审核」后学生可见。「生成待校对译文」只生成候选，需要逐条核对后保存；「撤回中文」恢复纯英文展示。原词条的整词批准按钮不会自动批准尚未检查的搭配中文。

每条译文绑定展示词形、有效中文词义与原英文搭配的指纹。原内容变化、未审核、无译文或格式异常时均回退英文。其他老师已更新时返回冲突，不覆盖后来的修改。旧前端请求不带新增字段，也不会清空或批准译文。

进行中的熟悉材料按原快照来源匹配最新译文：同来源修正后刷新即可看到新中文，撤回或原文变化后不再展示。不会修改既存 `groups_json`、问题 ID、任务 hash 或成绩。

## 发布顺序

2026-12-08经审阅回修后追加315条（142条仅补中文、173条修订英文及中文），累计13,654条中文生效；2,487条原中文说明保留，余34条待原文核查、4条移除建议未执行。修订英文用于新生成题目，已开始题目保留原快照；中文仍仅展示。详见 [最新回修发布记录](reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/README.md)。以下步骤供后续维护复用，新的生产写入仍须相应授权。

1. 核对当前生产版本、实际数据库路径和部署脚本；本轮只读确认 SQLite 位于 `/root/apps/studytracker/app.db`，当时没有新列。创建服务器私有数据库备份，不入 Git。
2. **先迁移再部署代码**。脚本独立使用 sqlite3，不导入 app、模型或重推理库；可在旧代码仍运行时加可空列。先单独传递迁移脚本，不能先 push main 触发新 ORM 上线。
3. 迁移成功后走仓库分支 CI / main 发布流程；确认新接口、网页资源、缺译回退正常。
4. 先导入小样本并只读核验，再按词书分批审核导入。保留每批输入 JSON（含 before/after）及结果报告。
5. 生产继续 1 worker + gthread + 6 threads，端口 5002。无小程序上传、提审或发布步骤。

在对应代码目录执行（`VOCAB_DB` 必须明确指定；生产命令需另行授权）：

```bash
VOCAB_DB=/absolute/path/to/app.db
.venv/bin/python scripts/migrate_vocabulary_collocation_glosses.py --database "$VOCAB_DB"
.venv/bin/python scripts/migrate_vocabulary_collocation_glosses.py --database "$VOCAB_DB" --apply
.venv/bin/python scripts/migrate_vocabulary_collocation_glosses.py --database "$VOCAB_DB"
```

最后一次预期 `needs_migration=False, applied=False`。空译文兼容英文展示，但**缺列不兼容新 ORM**。

## 历史词库补齐

仅导出词条与词书所需字段，无学生、成绩和账号数据。支持未迁移旧库导出、按书限定、跳过有效已审译文、同源去重、分批调用、断点续跑。只翻译现存英文，不使用整套增强重生成替代回填。

```bash
# export 只读；输出路径必须是新文件。生成使用本机已配置的 Qwen 凭据。
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py export --database "$VOCAB_DB" --book-id 5 --output /private/path/book5-source.json
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py generate --input /private/path/book5-source.json --output /private/path/book5-candidates.json --batch-size 10 --env-file /private/path/qwen.env
# 生成中断后重复上一条命令：同一来源从 checkpoint 接续，不重复生成已完成词条。

# 先打开候选逐条核对，必要时修改中文；仅列出已实际核对的 ID。
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py review --input /private/path/book5-candidates.json --ids 1388 --output /private/path/book5-reviewed.json
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py import --database "$VOCAB_DB" --input /private/path/book5-reviewed.json --output /private/path/book5-dry-run.json
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py import --database "$VOCAB_DB" --input /private/path/book5-reviewed.json --output /private/path/book5-import.json --apply
```

`--env-file` 可省略以使用已设置的环境变量，不会将其写进产物。无凭据、服务失败或结构不合格会记录 `error`，保留未完成项；自动结构校验不是语义审核。`review` 保留其他未审项，但 import 会将它们报告为 invalid 并跳过。所有非 generate 输出必须使用新路径，避免覆盖原始 journal。

导入逐条核对 ID、来源指纹、译文状态及预期旧值，只写新增列；重复导入为 unchanged，后来发生的修改为 conflicts。报告中的 changed 在 dry-run 下表示「将修改」。必须检查 invalid/conflicts，不能只看命令退出成功。已确认来源失效的词条重新 export，不强行覆盖。

## 回滚

回滚使用当时 **reviewed 输入文件**，而不是 import 计数报告。仍匹配本批 after 值与来源才恢复 before；后来编辑会冲突跳过，不能整库回滚覆盖新成绩。

```bash
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py rollback --database "$VOCAB_DB" --input /private/path/book5-reviewed.json --output /private/path/book5-rollback-dry-run.json
.venv/bin/python scripts/backfill_vocabulary_collocation_glosses.py rollback --database "$VOCAB_DB" --input /private/path/book5-reviewed.json --output /private/path/book5-rollback.json --apply
```

代码回滚保留新增可空列，无需删列。新列之外的原英文、原增强审核状态、成绩和学习进度不会由该工具修改。

## 本轮交付与缺口

2026-12-02 只读盘点：未删除词书共 30,282 个词条，16,179 个有英文搭配，生产新列不存在。`docs/reviews/vocabulary-collocation-zh-20261202/reserve-reviewed-sample.json` 含 4 个真实词条来源的 reserve 样本，由本轮 agent 核对释义并标记 reviewed，尚未经业务老师复核或导入生产。两个无搭配的 reserve 词条不在回填范围。

以上为12月2日样本准备时点。12月3日通过服务器既有凭据就地调用Qwen完成批量生成，密钥未离开服务器；当前已发布并回填，详见发布记录。首轮末段曾返回Arrearage；用户充值后已实测恢复，并完成746条增量回填。自动生成与教师手动编辑可用，新增候选仍需确认。
