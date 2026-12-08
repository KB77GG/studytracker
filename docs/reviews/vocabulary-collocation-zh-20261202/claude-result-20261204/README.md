# 2026-12-04 Claude 返回审阅表核验

面向用户的完整结论见 [复核意见.md](复核意见.md)。本轮只收到 Excel，没有收到 Claude 环境中的 CSV/JSON。附件只作为静态数据读取，文件原样归档在 `source/collocation_review_353.xlsx`；未修改其内容或执行其中任何文本。

## 工作树与边界

- 实施树：`/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`，分支 `codex/vocabulary-collocation-zh-20261202`，HEAD `560ac95fa10948416b2d3249d96c83d49186acb3`。
- 开工已有：两交接 M、`../claude-review-20261203/` U；旧交付在忽略的 outputs 下。保留不覆盖。
- 本轮新增本目录（输入归档、静态解析脚本、应用校验脚本、结构/逐条 JSON、复核意见及本说明）；增量更新两交接，未 commit/push。
- 原资料树：`/Users/zhouxin/Desktop/studytracker` / main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，8M/27顶层U/0 staged，只增量更新两交接。其他六个已修改文件沿原基线 SHA 保留。
- 无产品代码修改，无生产或 Qwen 访问，无数据库写入、前后端部署、服务重启、配置/schema 修改或小程序上传/提审/发布。词典查询仅公开网页；未向外部上传该表。

## 可复现验证

在实施树执行：

```bash
/Users/zhouxin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 docs/reviews/vocabulary-collocation-zh-20261202/claude-result-20261204/audit.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/claude-result-20261204/verify_application.py
git diff --check
```

首个命令把 XLSX 当 ZIP/XML 解析，不加载宏、不访问外链；第二个只调用纯来源/逐段译文校验模块，不建立数据库连接。

结果：353 ID/顺序/来源原值全匹配，四类119/213/4/17与报告一致；332条建议共677段通过现有校验器。两对重复来源结果一致；119条原文可用的英文未改变，21条移除/待定的英文中文建议为空；两组下拉/冻结窗格存在，无公式/宏/外链部件。输出为 `structural-verification.json`、`rows.json`、`application-validation.json`。

首次读取原发出 XLSX 时发现其未写可选 dimension 元素，已修读取脚本兼容；首次按换行拆中文产生不匹配，按返回表「审阅说明」明确的中文分号分段约定调整后，全部332条通过。两处均为核验脚本适配，没有修改收到的表格。

输入 SHA256：`4b259d64ebc4e635d410c77966c12ae1cfff520a4e0b9710300726dbff1d77cc`。
发出原表 SHA256：`d8533de2ab4162a2558d4400a44bf4259ad9ff7981aff9c20e4ad6f0b88a0298`。

语义方面阅读119条保留英文建议、抽查英文修改组，发现8组需要回修/调整判断的条目，另列编辑性替换清单。已访问 Merriam-Webster 和 Cambridge 等公开来源补证。没有对213条英文修改逐条给最终通过结论；没有原生Excel操作或新增前端验证。本轮不以结构校验取代语义审阅，不生成导入 journal。

下一步可将「复核意见」交给审阅者回修，再按英文是否改变分组，核对新鲜生产来源后在明确授权范围内处理。生产最新状态本轮未重新验证，先前发布状态以既有交接为历史事实；本轮全部新材料仅本机可见。
