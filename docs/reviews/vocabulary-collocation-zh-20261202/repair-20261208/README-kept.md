# 119 条原「原文可用」组回修

2026-12-08，已逐项阅读英文、中文和上一轮理由，输出 `review-kept.json`，未修改收到的工作簿或原始 rows.json。

- 114 条英文不变，仅补译/校准中文；3 条最小英文修订：4029（out of their job）、4754（a role）、11460（an envelope / one's feet）。
- 2 条待原句：13215 current drift 的具体含义未明；15796 fights/supports 未给对象，撤回上一版自行补入病原体/身体康复的确定译文。两条原文保留在原始数据，建议字段为空，不是删除。
- 15 条中文作针对性调整：406、2316、3410、3959、5040、6497、6621、8756、12466、12469、13635、14081、15408、15616、15889。
- 公开来源补证已写入各条 references：kick out、mixer、fume、tangible、genius for、fierce competitor、naive专业语境、foss异体。常见用法依本轮语义检查，未伪造词典链接，也未对全部119条声称逐条查过词典。

工作树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`，分支 `codex/vocabulary-collocation-zh-20261202`，HEAD `560ac95fa10948416b2d3249d96c83d49186acb3`。原两交接和上轮目录改动保留，本子任务仅新增 `build_kept.py`、`review-kept.json` 和本说明；主任务其他文件由主 agent 管理。

验证：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/build_kept.py` 生成119条，ID集合与分派119条完全一致；使用 `services.vocabulary_collocation_glosses.validate_items` 对117条非待定结果逐条校验通过。`git diff --check` 通过。

没有生产、数据库、服务、前后端或小程序操作，无 commit/push/deploy。规范两交接由主 agent 汇总更新；本输出仅本机可见，供主任务合并与独立复核。
