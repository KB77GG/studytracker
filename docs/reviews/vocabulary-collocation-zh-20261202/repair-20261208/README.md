# 353 条搭配审阅回修（2026-12-08）

本轮按用户“你自己回修处理”逐条复核 Claude 返回的 353 条审阅结果。保留原始来源与 Claude 原件，只生成本机审阅成果；未生成生产导入 journal，未读写生产数据库、提交、推送或部署。

## 结果

| 结论 | 条数 | 高 / 中 / 低 |
| --- | ---: | --- |
| 原文可用，仅补中文 | 142 | 82 / 60 / 0 |
| 需修正英文及中文 | 173 | 121 / 52 / 0 |
| 仍无法判断 | 34 | 0 / 0 / 34 |
| 建议移除补充 | 4 | 0 / 4 / 0 |
| 合计 | 353 | 203 / 116 / 34 |

相对 Claude 版有 115 条英文、中文或结论改变，其中 48 条改变结论。315 条有建议内容，共 630 段中文；38 条待确认（34 条来源不明、4 条移除建议）不填建议英中，不代表已经删除原记录。修正尽量保留原教学点，不因斜杠或缺少词头就另编例句。实际查询的 32 个公开参考 URL 已收入工作簿“审阅说明”，没有参考来源的记录不编造链接。

主要修复包含：恢复 infrastructure 等无依据替换的原意；对 inculcate 同时修正西里尔字符、与 impart 不同的介词搭配；统一 pop 建议和理由；核实 telegraph 名词 telegram 义项；补齐 stamp 冠词，校正 music genius、tangible evidence、fierce competitor 等中文；原意不明的 wool 等降为待核查。

## 文件

- 原 Claude XLSX（只收到这一份附件）：../claude-result-20261204/source/collocation_review_353.xlsx；SHA256 4b259d64ebc4e635d410c77966c12ae1cfff520a4e0b9710300726dbff1d77cc。
- final-review.json：完整 353 条，保存来源字段/原始指纹、Claude 原意见、本轮结论、建议英中、理由、置信度、参考来源及新建议指纹。
- display_only.json：142 条英文不变的补中文建议。
- english_revision.json：173 条英文最小修订建议；应用可能影响出题及来源指纹，须与仅展示组分开处理。
- pending_confirmation.json：38 条未落定记录；需查原始书页或明确移除依据。
- review-kept.json / review-edits-a.json / review-edits-b.json：三个逐条复核分组，分别 119 / 107 / 127 条；附生成脚本，便于复现。
- validation.json / output-validation.json：语义数据契约与三种输出逐值校验结果；后者记录产物 SHA。
- worktree-state.json：本轮收尾 Git 状态与原资料树六个非交接改动保护结果。
- 交付：实施树 outputs/01a2372f-57bb-7a72-9972-346d75d0f874/repair-20261208/ 下“搭配中文_353条_回修完成.xlsx”、同名 CSV 与 JSON。outputs 和渲染缓存被 Git 忽略，只有本机可取。

## 复现与验证

工作目录：/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/assemble.py
/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/build.mjs
/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/verify_output.py
git diff --check
```

三项生成/验证命令已通过。353 个 ID 唯一且顺序不变；315 条建议的 630 段通过项目 validate_items；353 个原始来源指纹匹配本机 12 月 3 日快照（不是最新生产核验）；重复来源 1595/7130、6472/11515 判断一致。Excel/CSV/JSON 的结果逐值相同；待审清单 A–E 与来源上下文全部原值不变；3 张工作表、2 个筛选表、2 列下拉、冻结 5 行/2 列保留；汇总与明细一致，无公式/宏。工作簿已重算并渲染，人工查看常规行、inculcate 邻近行、汇总与参考来源四幅图，文本可见。未做原生 Excel 打开测试，未重跑产品测试（没有产品代码变化）。

## 交接与后续

实施树分支 codex/vocabulary-collocation-zh-20261202，HEAD 560ac95fa10948416b2d3249d96c83d49186acb3。既有两交接修改和 claude-review-20261203、claude-result-20261204 未跟踪目录保留；本轮新增本目录并更新两交接。原资料树 /Users/zhouxin/Desktop/studytracker 的 main@6ded77d24586327ad94e151e172ae4811b4a2eed、8M/27 顶层 U/0 staged 保留，只增量同步交接，不具有本轮成果文件。

未访问 Qwen 或生产，前后端/数据库/外部服务无本轮操作，小程序未上传/提审/发布。原资料树另有 12 月 8 日网页错词复习部署记录，完整保留；本轮没有复验其线上状态，不将词汇工作树的旧基线当作生产版本。

下一步直接读取三个处理组；34 条待定需要原文出处，4 条移除建议未执行。真正导入前先核对最新数据库原文与指纹、评估 173 条英文变化对出题的影响，再在具备明确生产写入授权时制作可回滚 journal；不得把本审阅包直接当成数据库导入文件。
