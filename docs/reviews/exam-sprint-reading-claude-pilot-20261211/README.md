# 7天热榜精读｜Claude 试做交接

本目录是 2026 年 12 月 7 日榜单的三篇试做材料。每组取榜首，合计 22 段、119 句。三份解析待 Claude 制作，随后由 Codex 验收。

1. 先读 [Claude 执行方案](CLAUDE_TASK.md)。
2. 从 [templates](templates/) 复制三份 JSON 到本目录的 `submission/`，按方案填写中文译文、句法结构、难点和可积累表达。
3. 在本目录运行 `python3 -B verify_submission.py submission`。交回三份 JSON 和自检摘要。

[原文](materials/reading_jijing/)取自对应版本的公开练习页。[来源清单](materials/manifest.json)锁定篇章、段落校验值、官方分句及试做合并记录。目录内的 `validate_reading_study.py` 与分支基线的项目 v1 校验脚本逐字节一致，便于单独下载本目录后运行自检。

## 扩到全榜

先用三篇定稿确认解析深度、句法标签及验收标准。后续按同一期榜单的剩余篇目建独立批次，每批记录榜单时间、篇章版本、原文段落校验值、来源分句及有依据的合并记录。沿用本目录的 `materials/`、`templates/` 和 `submission/` 布局。把新批次的来源清单和模板交给同一自检脚本，Codex 仍逐篇验收内容。更新榜单时遇到相同篇章版本可复用验收通过的分析，内容版本或句界变化则重新核对应覆盖的句子。
