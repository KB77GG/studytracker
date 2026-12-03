# 背单词搭配区中文释义实施计划

日期：2026-12-02。本文保留当时的计划与授权记录；用户随后已授权实施，本机功能与验证已完成。当前已发布，状态、证据及待核查词条以 [最新发布及回填报告](../reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/README.md) 为准，下文「尚未实施」等均为计划时点。

用户希望截图圈出的英文搭配有中文帮助理解。首期覆盖截图对应的**网页背单词熟悉材料和答后解析**，包括复习及答后恢复；保留现有出题、判分和任务进度。小程序共用后端需保持兼容，中文界面另列后续，不把后端部署视为小程序已经生效。

本计划依据 fresh fetch 后固定版本 `e9581971b92eeb66aa188d8a0bdc0c9ea1f1b4a0`。当前资料树 `/Users/zhouxin/Desktop/studytracker` 是旧 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，有既有未提交改动；实施应从当时最新 main 建立独立 `codex/` 工作树。用户本轮授权做计划，没有授权本轮开发、生产回填或发布。

## 1. 学生看到什么

搭配按原顺序逐条展示，英文在前，中文在后；窄屏自然换行，不增加点击步骤：

| 英文搭配 | 中文释义 |
| --- | --- |
| reserve a table/seat | 预订餐桌／座位 |
| nature reserve | 自然保护区 |
| in reserve | 留作备用 |

- 中文翻译具体搭配，不直接复制单词核心义。保留英文拼写、大小写、斜杠变体和原顺序。
- 熟悉材料、普通答后、复习答后及允许展示的答后恢复使用同一展示组件。
- 正式答题、再测题干和选项不新增这组中英材料；现有题目已允许的目标词义提示保持原样。
- 没有已审核译文、来源不匹配、旧缓存或数据异常时，保持原英文展示；不显示空括号、错误译文或面向学生的生成状态。
- 熟悉阶段本来就允许学习材料。这里的保护目标是当前答题响应不额外下发答案材料，不承诺学生此前从未看过搭配。

## 2. 已核实的接线位置

以下路径均指上述固定版本，函数名比行号更适合后续定位。

| 位置 | 当前行为 | 计划改动 |
| --- | --- | --- |
| `models.py::DictationWord` | `usage_pattern` 保存搭配，无独立中文搭配字段 | 追加一个可空 JSON 文本字段 |
| `services/vocabulary_context.py::_first_collocation_frame / _collocation_fill / _collocation_choice` | 英文搭配用于生成填空和选择题 | 保留原字段及生成规则，新增译文不参与出题 |
| `services/task_planner_resources.py` 词汇材料 `content_hash` | 纳入原 `usage_pattern` 等内容 | 新译文不纳入任务身份哈希，不改变去重结果 |
| `services/vocabulary_group_learning.py::_familiarity_snapshot / _build_groups / _public_flow` | 材料在建流程时冻结进 `groups_json`，后续读快照 | 新旧熟悉快照统一在返回时按匹配来源补展示，无需冻结译文 |
| `services/practice_vocabulary_web.py::answer_feedback` | 正常答后及网页订正使用的材料 | 使用共享译文 helper |
| `services/vocabulary_group_learning.py::_saved_response` | 首答恢复另有独立材料字典 | 接入同一 helper，避免恢复时丢中文 |
| `services/vocabulary_autonomous_review.py::_answer_feedback` | 复习首答后、订正及恢复材料 | 接入同一 helper，保留首答前门禁 |
| `services/practice_vocabulary_recovery.py` | 分组/复习两种恢复分别调用上述服务 | 验证两条恢复路径，不改变答案或判定 |
| `static/js/practice_vocabulary_render_details.js::material / feedbackCard` | 两处直接打印 `usage_pattern` | 共用逐条中英渲染函数；使用 `textContent` |
| `api/dictation.py` 和 `templates/word_examples.html` | 词汇增强后台可编辑、批准、重生成和清空 | 加译文校对及来源状态；四种操作均处理失效与兼容 |
| `api/qwen.py`、`generate_word_enrichment.py` | 生成整套增强内容 | 新内容可生成译文候选；历史搭配走独立翻译流程 |

新增校验、指纹、解析、展示序列化集中放在拟新增的 `services/vocabulary_collocation_glosses.py`，路由只作接线。不往 `app.py`、`api/miniprogram.py` 或 hammer 页面增加业务逻辑。不要顺带大改整个词汇服务。

## 3. 数据约定与失效规则

建议新增 `DictationWord.usage_pattern_glosses_json`（nullable TEXT）。内部 JSON 保存 `version`、`source_sha256`、独立 `review_status`、有序 `items:[{en, zh}]`，以及必要的生成来源/时间/审核时间。字段名为本计划拟定，实施时统一使用。

对学生只下发 `usage_pattern_glosses: [{en, zh}, ...]`，不下发管理状态或模型信息。保留既有 `usage_pattern` 响应以兼容旧客户端。

来源指纹由共享函数对**展示词形、有效中文词义、原 usage_pattern**进行确定性 JSON 编码后计算 SHA-256。展示词形沿用现有 canonical_vocabulary_word；有效词义沿用 core_meaning_zh 或 translation。保留原搭配原字符串，不为翻译改写它。离线导出、导入、后台编辑和旧快照匹配使用同一规则。

逐条对应规则：

1. 按英文/中文分号和换行拆成有序片段，允许去掉片段两端空白；保留片段内部内容、重复项和顺序。斜杠、逗号不通用拆分；`reserve a table/seat` 保持一条。
2. 每条 `en` 必须与来源对应片段一致，数量和顺序一致；`zh` 为非空、合理长度的中文释义。不能接受模型新增、改写、重排英文。
3. 无法可靠拆分、已夹杂中文、疑似错误英文、多义不明等送待核查，不顺便修改源搭配；单词没有搭配时不编造补足。
4. 候选状态与已审核状态独立；整词原有 `vocab_ai_status=reviewed/edited` 不意味着新译文已经审核。只有通过校验、来源一致且明确审核通过的完整条目才用于学生展示；其余整条回退原英文。
5. 修改绑定词形、有效词义或英文搭配后旧译文自动失效；人工维护入口明确提示重新校对。清空原搭配同时清空译文。只改音标/例句等非绑定字段时可保留有效译文。
6. 旧后台请求没带新字段表示“未操作译文”，不清空也不批准译文。新增译文保存/批准必须携带正在审查的来源指纹和修订标识，服务端复核并条件更新，防止用旧弹窗覆盖新内容。`source_sha256`只标识来源，不代表译文版本；修订标识使用完整当前译文记录的预期SHA或明确revision，必须拦住同一来源下两次并发修改。

这里的审核保证是“有明确核对动作和记录”，不是把模型自报可信度当成审核。当前 Qwen 的 `needs_review` 虽有返回，但既有写入函数未保存/应用该值，不能直接复用为新译文的质量保证。

## 4. 进行中任务和恢复兼容

- **新旧熟悉快照统一处理**：新流程仍只冻结原学习材料，无需把中文存进 `groups_json`。只在允许显示熟悉材料的序列化阶段，先从响应副本丢弃可能已有的 `usage_pattern_glosses`，再按当前组 word_id 批量获取当前有效且已审核的译文。冻结的 `word/meaning/usage_pattern` 与来源一致才重新构造中文展示字段；否则只保留旧英文。这样同一来源下中文被修正或撤回时，刷新新旧流程都不会继续使用旧快照中文。不得写回或重建 `groups_json`、题目快照或队列，不修改学生数据。
- **普通答后/复习/订正恢复**：通过已有获准返回的 `answer_feedback` 加展示字段；材料来源绑定到当前实际展示的英文，保留原已保存答案和判定。
- **正式题与再测**：保持 `sanitize_flow / sanitize_question / sanitize_review` 门禁，不把新字段放进 prompt/options、答案载荷或错误响应中的未答当前题。不得通过公共翻译查询接口绕过身份与阶段门禁。
- **本机已缓存的旧反馈**：按已有恢复协议继续恢复；缺译文时显示旧英文。新的正常答后响应会携带中文。无需清空 localStorage、升级反馈版本或重置进度；已发往客户端的历史材料不会因服务端撤回而被远程抹除。
- **性能**：不逐词额外查库，不在学习请求中调用翻译模型；仅在允许的熟悉/反馈路径组装展示。已有出题候选缓存和任务身份不依赖新字段。

## 5. 历史回填与后续维护

目标是覆盖未删除词书中有英文搭配的词条，先验证代表性样本，再按词书补齐。当前未盘点生产词数、缺译数量或费用，不预估固定总量/耗时，也不把本机旧数据库当作线上词库。

拟新增 `scripts/backfill_vocabulary_collocation_glosses.py`，将过程明确分成导出、生成候选、检查/审核、导入和条件回滚；具体 CLI 在实施时确定。默认只读或 dry-run，只有显式写入参数才导入：

1. **盘点并导出**：只取必要的词书/词条标识、词形、有效词义、搭配及新字段旧值/指纹。统计有搭配、已有效翻译、缺译、源变更、格式待核查；不导出学生、成绩、账号数据。
2. **独立翻译**：利用现有 Qwen 接入新增“仅翻译既存搭配”功能，本机编排小批量、限重试、断点续跑。输入含原搭配和词义，输出只能为原片段补中文；不在生产运行模型推理，也不在页面打开时临时生成。
3. **验证和校对**：自动校验英文逐字一致、条目数/顺序、非空中文、来源指纹与重复ID；初批覆盖 reserve、slash、动词框架、名词短语、多义和空数据。初批逐条人工核对；后续按词书批量审核，歧义/异常保留待核查。自动结构通过不能替代语义审核。
4. **安全导入**：复核 `word_id + source_sha256 + 预期旧新字段值`，逐批事务、参数化写入、幂等；已被人工改过或源变更则冲突跳过并报告。只写新增展示字段（正常审计时间除外），不改原搭配、核心义、例句、原审核状态和学生记录。保留每批 before/after、摘要和计数，敏感数据库备份不入 Git。
5. **补齐与维护**：形成按词书的覆盖率及异常清单；漏译/失败重跑不重翻已审核项。后台复用现有增强编辑界面提供逐条校对，新增“仅补搭配中文”动作。后续新生成的增强内容产生独立待审译文，批准后展示。

**禁止用原 `--refresh-generated` 代替回填。** `generate_word_enrichment.py::_apply_result` 会覆盖英文搭配、核心义、例句及审核状态；`api/qwen.py::_build_user_prompt` 原先不带现有搭配。`scripts/import_vocab_fill.py` 也没有所需来源与旧值校验，不能直接拿来写新译文。

后台全量重生成仍按原功能处理英文增强，同时更新或清除新译文绑定；译文候选失败时允许保留新的英文增强并把中文留待补齐，不能误挂旧中文。后续新词批量生成和后台单条生成都必须接线，避免首次补完后又持续产生无中文的新数据。

## 6. 实施顺序与交付物

| 阶段 | 工作 | 完成条件 |
| --- | --- | --- |
| A：隔离与样本 | fresh main 新建 codex 工作树，核对约定；用合成数据复现截图及旧流程 | 基线/范围记录清楚，原树不被覆盖 |
| B：数据与维护 | 新字段、独立幂等迁移、共享校验/helper、翻译候选/回填工具、后台校对 | 迁移重复执行安全；冲突不会覆盖人工值；候选不误展示 |
| C：网页接入 | 熟悉/答后/复习/恢复接线、旧快照只读补充、两处统一渲染和样式 | 合成完整学习流程可见中文，原出题/判分结果一致 |
| D：候选数据 | 词汇字段盘点、样本翻译和校对，再按书完成候选集 | 已审译文可导入，缺口与异常明确，不声称全量已补 |
| E：发布与核验 | 按下述顺序迁移、发布、先样本后分书导入 | 线上来源/显示/出题/进度验证通过，发布证据及交接更新 |

本轮只交付本文。实施后的交付至少包含产品改动、迁移与导入/回滚工具、已审候选/异常清单、覆盖率、自动测试与真实网页验收证据、发布与回滚步骤。

## 7. 验收门槛

| 检查 | 必须证明 |
| --- | --- |
| 展示 | reserve 三条一一对应；长短搭配、重复片段、斜杠、中文分号/换行、无译文和坏JSON均正常；桌面与窄屏无溢出；HTML样本文本不被执行 |
| 教学内容 | 每条中文对应具体搭配；未审核/失效译文不显示；旧前端未提交新字段不误清空或批准 |
| 出题保持 | 同一词条、候选集、seed 下，补译文前后真实生成的题干、选项、答案、题型和 question_id 完全一致；词汇任务 content_hash 一致 |
| 阶段门禁 | 熟悉及已答反馈有新增材料；六种未答模式、再测、错误响应中的当前题均无新增答案材料；旧熟悉内容曾经展示不算泄漏回归 |
| 恢复 | 新/旧流程、刷新、首答幂等重放、订正恢复、复习反馈均正确；旧缓存安全回退；同来源中文修正后刷新熟悉页取得新译文，撤回/源改动后不显示旧快照中文 |
| 数据写入 | 导入只改变允许的新字段；重复导入无增量；并发人工编辑和源改动产生明确冲突；不改成绩、已答记录和任务进度 |
| 迁移/回滚 | 空新字段兼容；旧库先迁移再用新 ORM；重复迁移安全；回滚只撤本批仍未再被改动的译文 |
| 性能 | 无逐词额外查询、无答题请求模型调用；大组熟悉读取保持批量查询；旧候选/任务缓存不受译文变化影响 |

实施时新增有行为意义的 helper/迁移/导入/真实HTTP与渲染测试，并加入现有 CI 对应作业。以下是应复跑的**既有测试命令示例，尚未在本轮运行**；在实施树使用其正确环境，合成库隔离，不指向本机或生产学生库：

```bash
TZ=UTC .venv/bin/python -m unittest tests.test_vocabulary_context_availability tests.test_vocabulary_group_learning tests.test_vocabulary_group_learning_api tests.test_vocabulary_autonomous_review tests.test_vocabulary_answer_contracts tests.test_task_planner_resources -v
TZ=UTC .venv/bin/python -m unittest tests.test_practice_vocabulary_web tests.test_practice_vocabulary_routes tests.test_practice_vocabulary_feedback tests.test_practice_vocabulary_recovery tests.test_practice_vocabulary_adversarial -v
node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_answer_contracts.js tests/test_practice_vocabulary_timing.js
git diff --check
```

真实网页至少走“熟悉 → 答错/忘了 → 看中文解析 → 刷新恢复 → 订正 → 再测 → 完成”，再走一次复习流程。使用合成账号/词书覆盖 390px 与常用桌面宽度；不代真实学生答题。记录实际命令、版本、通过数及失败/未验证项，不拿本计划当测试通过证据。

## 8. 发布、回滚与权限边界

1. 获得相应实施/发布授权后，发布前核实生产部署脚本和数据库位置。仓库 Actions 只调用 `/usr/local/sbin/deploy-studytracker`，本轮没读取该服务器脚本，不能假设会自动跑新迁移。
2. 新迁移应独立于 `app` 导入，显式数据库路径、默认 dry-run、可重复执行；可参照既有独立 sqlite3 迁移，不直接照搬会导入 app 的旧增强加列脚本。确认实际数据库引擎后执行对应实现。
3. **先备份并完成可空列的增量迁移，再启动读取新字段的后端代码。** 迁移可在旧版本运行时先完成；push main 会触发部署，因此迁移准备不能拖到自动部署后才补。缺列校验失败则不启用新版本。
4. 发布接口和网页；空译文保持英文。先导入审核过的小样本并只读核验，再分词书导入。验收新网页响应/静态资源、已审样本、缺译回退以及原出题对象一致；首次发布后进行中且来源匹配的熟悉页刷新可补显示，历史本机反馈不强制清缓存。
5. 生产继续 `workers=1 + gthread + threads=6`、端口 `5002`，不因本功能改变服务配置。小程序本期保留旧界面；若后续同步中文，另改熟悉页、`vocabulary-feedback.js` 和共享反馈组件，经开发者工具/真机验收后由人上传、提审、发布。
6. 代码回滚可保留新增可空列；数据回滚依据批次 before/after 条件恢复，跳过后来人工修改，不能整库恢复而覆盖学生新增记录。学习/出题原字段从未被本功能回填改写。

commit、push、生产迁移/回填和发布按用户明确授权执行；当前仅计划，不承接其他任务的旧发布授权。下一步是依据本文在新工作树实施并做本地验收，不在旧资料树直接 pull 或开发。

## 9. 本轮核查与交接

- 已读取工程约定、两交接近期记录；执行 `git fetch origin main`、`git rev-parse HEAD origin/main`、`git status --short --branch`、`git log -5 --oneline`，以 `git show e9581971:<path>` / `git grep` 核对上述代码。
- 两个独立只读审查分别核对了反馈/快照路径与数据生成/后台/迁移路径，结论已纳入本文；没有子 agent 写入文件。
- 未连接生产、读取学生数据、调用翻译模型、修改产品代码、迁移或测试功能。词库总量、翻译覆盖率、语义质量、线上部署脚本仍是实施阶段待核事项。
- 新增本文，更新 `docs/CODEX_HANDOFF.md` 与 `docs/WORKLOG.md`；全部仅本机可见，未 commit/push/deploy，没有小程序上传/提审/发布。
