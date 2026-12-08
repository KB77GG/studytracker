# 工作日志（跨账号 / 跨任务 / 跨机器进度同步）

## 2026-12-08 — 315 条搭配回修已上线

用户授权立即上线后，新树vocabulary-collocation-repair-release-20261208@213609e2基线发布315条（142补中文、173改英文及中文），102书/630段，累计13,654译文；38待定/移除建议原样保留。新鲜来源、实际导入/幂等/回滚、13安全测试、14回归、4HTTP与真实题目评分通过；线上315逐条及全词库其他字段/未选词条摘要一致，服务59项前后通过。17条部分搭配框架减少但无词丢全部语境能力，旧题/答案快照不改；active待发布安排0。私有全库备份与条件journal归档，生产HEAD3a36427b无重启/代码部署，小程序未发版。审阅/发布记录及两交接已随f91c6803（skip-ci）提交推main和任务分支，两远端引用一致；三工作树分别记状态、旧树原改动保留；详见CODEX_HANDOFF顶部及release/repair-20261208/README.md。

## 2026-12-08 — 网页错词复习已部署并通过线上核验

用户授权后c4a76407修复及3a36427b排序修正已推任务分支/main，Deploy48040753853 success。生产HEAD/SHA23文件一致，26HTTP通过且真实网页flag已开；服务active/running/0重启、单worker/5002/gthread6，自动布置timer仍禁用。生产Python内存SQLite17/17通过，无网络/生产app/config/重模型或学生数据读写；无schema/小程序发版。最终分支和main CI三个业务job均success、整体success；已有advisory lint不涉及本次文件。本地474Python/161Node及browser完整复习验收已记录。两交接/证据skip-ci同步远端，原资料树8M27U及六非交接SHA保留；详情见CODEX_HANDOFF顶部。

## 2026-12-07 — 网页错词复习流程已在本机补齐

用户确认网页正常背词。独立树 vocabulary-review-visibility@55250d58 补练习中心/背词/完成页复习入口与独立安全 API，旧 v2 真实错误按北京次日可见、昨日原错误优先，兼容 +24h 旧行无需回填；冻结批次、20项/冷却、试点可选策略及原任务成绩保留。跨日旧反馈、切身份、断网幂等均补回归。最终474 Python/161 Node、目标lint和真实浏览器20项整批验收通过，4新测试模块接CI；精确命令/状态见本review。未commit/push/deploy/生产写入/小程序发布，待本次发布授权。原资料树8M27U及六非交接SHA保留，仅镜像交接；临时browser server停止。

## 2026-12-07 — 昨日错词不可见原因只读核实

新建独立诊断树vocabulary-review-visibility@55250d58。确认旧v2+24h到期且历史积压可将昨日错词排出首批20；后台summary仍非零，记录未丢，入口缺失需确认小程序/网页。发现小程序summary失败清零隐藏、网页无独立入口等现有边界，未冒认为本例根因。5项隔离回归和Node VM诊断完成；生产纯只读、无领取/写入/配置修改。只有交接与脱敏review新增，未commit/push/deploy，原资料树8M27U及六非交接SHA保留。

## 2026-12-07 — 复习/连续补做修复已上线，错词复习仍保留

用户授权后业务c63e74e0提交推任务分支和main，Deploy47756325540成功；生产HEAD及10文件SHA一致、18HTTP与临时库15测试通过，active/running/0重启、5002/单worker/gthread6，自动布置timer仍disabled。分支/main三个业务CI全部成功（既有advisory lint保留）。最终本地320Python/113Node、完整应用14通过。只读核实错词策略开关仍开：4名入组学生次日自然日到期，其他词汇v2仍错误后24小时；配额/积压规则不变，8精选回归通过。本次无生产学生数据写入、无schema/小程序发布；两交接和脱敏证据收尾skip-ci同步远端，原资料树8M27U及六非交接SHA保留。详见CODEX_HANDOFF顶部及review。

## 2026-12-07 — 澄清“复习没做”：连续补做没有次数上限

用户纠正为昨天复习完全没做，并非答题未通过。确认没有只能复训一次的限制；new复习会被昨天未完成任务挡住，可靠同内容历史应通过source补做连续续发。新增合成回归验证首轮结算→复习未做→连续三天补做、幂等和原记录不变，冲突模块11/11及Ruff/Black/diff全过。未扩大独立未完成历史放行规则；仅新增测试/说明/交接，业务修复仍仅本机、未commit/push/deploy。

## 2026-12-07 — 复习/补做按钮修复准备好，过期未完成规则待确认

在独立树 codex/followup-retrain-20261207@aa011f69 修复按钮快速点击丢确认、makeup缺少显式确认、同批补做+重复新选反馈、完成补做祖先与旧词汇范围断链；保留completed-only及待发等保护。Python319、Node113、完整应用流程14全过，收尾专项15重跑通过，旧任务/答案/成绩快照不变。只读查线上已是aa011f69（纠正旧交接未部署说法），截图词汇存在多日独立未完成史且目标日已有任务；是否允许过期未完成明确重布已问用户待答。业务与交接仅本机，未commit/push/deploy/生产写入；原资料树8M27U及六非交接SHA保留。精确命令、路径、改动和下一步见CODEX_HANDOFF顶部。

## 2026-12-06 — 表格布置支持“复习”（已推分支，未部署）

用户反馈复习已背过的单词时，以前完成过的任务在表格里布置不了。表格检查结果加「这是复习，重新布置」，带上今日处理已有的历史复训确认；只放行已完成的历史，未完成仍需补做，写复训审计。仅前端改动，后端规则不变。待授权部署。

## 2026-12-06 — 选内容标出学生做过的；下一份跳过模考（已部署）

表格「＋ 选内容」每行一个短标签：做过（已完成/已提交/模考交卷）、布置过未完成、做过部分；默认只隐藏已做完的。按用户澄清“做过=完成率达成、别太繁复”做了第二版。「下一份」（表格与今日处理同一引擎）跳过模考交过卷的套题。合入 main 的九分达人/热榜等新选题（98e94f7）后，标签覆盖全部可标类型（口语句序除外），新只读接口 `/api/followup/assign/catalog` 保留分页与题型筛选。用户授权后 main 快进到 `1b4bd7a`，Deploy 47606159274 成功，分支/main CI 业务作业全过，公网只读核验通过。

## 2026-12-05 — 表格选题修复已部署，公网布置五场景通过

用户授权后业务98e94f7e已提交/推任务分支和main并部署，分支/main CI三个业务job全success（旧advisory lint保留），Deploy47529886056成功。公网HTTPS实测九分达人整套/Section/精听、热榜阅读/听力均可选、可布置、学生页面200；5临时任务和6账号等8表41行清理成功，额外只读残留0。先私有备份，未给真实学生布置或代答；5002/单worker/gthread6正常，自动布置timer仍disabled。Python307/Node101与学生提交专项11通过，烟测合成五链路及3项安全清理回归通过。两交接和脱敏证据以独立skip-ci提交同步main/任务分支；原资料树8M27U及六个非交接SHA保留。完整命令、备份、边界见交接顶部及 `docs/reviews/followup-catalog-20261205/README.md`。

## 2026-12-05 — 表格布置晚上排明天补回下一份（已部署）

用户反馈布置模式“还是只显示”：最新任务仍在作答时间内时不给下一份，晚上排明天几乎无可勾选项。改为只有完全没做才不给；单条线/单个学生出错隔离；无建议时提示用选内容/自定义。Python 278 + Node 95 全过，沙箱浏览器通过。用户确认当天布置逻辑正确，仍授权部署以备提前布置：main 快进到 `e261033`，Deploy47507719776 成功，CI 业务作业全过；生产只读核验前端文件一致。

## 2026-12-05 — 助教使用说明同步自动布置停用

Claude Docs「每日跟进使用说明」的「布置任务」一节改为：自动布置已停用、遗留安排已取消，旧自动任务可在表格里补做、续排。仅文档，无代码、部署或生产写入。

## 2026-12-05 — 自动布置停用上线及生产清理完成

业务367986da已commit/push Claude分支及main并部署；分支/main CI三业务全过、Deploy47475017245成功。部署后发现管理员已先取消25待发/2线，故按剩余8开关/1线/0待发备份后执行，复查0/0/0，新增9审计。83已发布及21组关联任务/答案/成绩数据与备份全等；全库初检4词汇表差异是其他任务的并发学习，已只读核实，原失败报告保留，无重复apply/整库恢复。timer disabled/inactive，应用稳定；私有备份/完整报告服务器保留，脱敏证据与两交接skip-ci推两分支。原资料树8M27U/六业务SHA保持，仅交接镜像本机；无微信发布/消息，详见CODEX_HANDOFF顶部与report README。

## 2026-12-05 — 自动布置停用接手审查，补旧API写入口和学习线审计

Claude487600d5已推未部署；独立临时树补旧planner写API410与逐线取消审计，保留表格选题/补做/续排。生产只读查出8开关/3学习线/25blocked待发（83published保留），timer仍enabled，生产f2123c18；未写库/关timer/部署。专项9、Node95、真实CLI临时库预览/执行/幂等/非法账号通过，完整CI planner277+历史兼容11通过（专项9已包含），目标Ruff/diff通过；精确命令见CODEX_HANDOFF与实施树README。两树两交接增量更新，原树8M27U保留；补丁与证据仅本机，未commit/push，待明确发布和清理授权。

## 2026-12-05 — 自动布置停用（已推分支，未部署）

用户决定彻底不用自动布置。删除「任务安排」入口（`/task-planner` 转每日跟进），定时发布脚本改为空跑，新增 `scripts/retire_task_planner.py`（默认报告，`--apply` 一次事务关开关、取消学习线和待发安排并记事件）。代码和表未删（今日处理与表格仍用共享部分）。Python 271 + Node 95 全过。待授权部署；部署后需在服务器跑取消脚本并关 timer（见交接）。

## 2026-12-05 — 每日跟进布置简化：只看前一天（已部署）

按用户要求去掉“两周补做列表”和细化规则：布置模式下每名学生只显示前一天任务和进度，完全没做的（或老师退回）可勾选补做，做了一部分的照常排下一份；更早的切换日期或到任务管理查看。`plan` 返回改为 `previous`，前端、说明文字、测试与文档同步。Python 267 + Node 95 全过，沙箱浏览器端到端通过。用户告知自动布置已全部暂停、暂时不管：表格对暂停学生的待发安排标“已暂停，不会发”、不挡下一份（Python 268）。用户授权后 main 快进到 `f2123c1`，Deploy47466308248 成功，main/分支 CI 业务作业全过（lint 既有 advisory）；生产只读核验：页面 302 登录、新接口匿名 401、前端文件 SHA 一致。助教使用说明已加「布置任务」一节。

## 2026-12-04 — 今日处理并入每日跟进表格（已推分支，未部署）

按用户要求在每日跟进表里直接布置：「布置任务」后每个学生下列出补做（没开始做的，原任务仍记未完成）、下一份（做了一部分的不补做、照常续排）、选内容/自定义，底部一次「检查并布置」。提交复用今日处理同一套检查与幂等，记修改日志。Python 265 + Node 95 全过，合成沙箱浏览器端到端验收通过。今日处理页暂留（改为人工/取消待发）。阅读/剑桥听力/机经补做项标注“只在提交时记录”。12-04 曾加误点门槛，12-05 用户决定去掉：没做完的都列入补做并写明进度，补不补由助教决定，「勾选全部建议」只预选没开始做的。待授权部署。

## 2026-12-03 — 每日跟进已部署

用户授权后 main 快进到 `1b5c953`：Deploy47136367300 成功，main/分支 CI 业务作业全过（lint 既有 advisory）。生产公网只读：/followup 302 登录、接口匿名 401、新脚本/样式 SHA 一致、批量页仍 404。未登录做真实操作，无小程序改动。下一步杨思梦/王梓洁导入 5–8 名学生试用。

## 2026-12-03 — 每日跟进按 Codex 审查修复（已推分支，未部署）

Codex 本机审查复现 4 个问题并提 2 处逻辑建议，逐项用合成数据复现后修复：写入加 SQLite 写锁（同格并发一成功一 409）；导入预览哈希含当前值，预览后有人改即拦截并自动重新预览；保存失败保留编辑内容；明天排课读取失败单独提示；已提醒仍未完成保留在需要跟进并可「再提醒」；往日显示“当时（截至 hh:mm）/后来补完”。导入可只勾 5–8 名试用学生。Python 251 + Node 89 全过，沙箱浏览器逐项验收通过。旧批量布置 Claude Doc 已标停用。待授权部署后小范围试用。

## 2026-12-03 — 每日跟进第一阶段（已推分支，未部署）

按用户要求减轻助教每天手写在线跟进表：新增 `/followup` 共享跟进表，昨日/今日/本周完成、口语记录、排课、考试倒计时自动算；盯催/来机构/口语/特殊备注留名留时间，字段级冲突提示，30 秒同步；支持在线表 xlsx/粘贴预览导入。Python 245 + Node 88 全过，合成数据沙箱浏览器验收通过。用户导出的真实表格只在本地用于测试，未提交。待授权部署后由杨思梦、王梓洁试用，详见 `docs/FOLLOWUP_BOARD.md`。

## 2026-12-03 — 充值恢复后追加746条搭配中文

用户充值后继续：真实Qwen恢复，复核剩余1,099条，逐条审读799模型候选并修正/剔除后，746条按146书入生产，累计13,339条全部值/来源/展示核验通过，353条仍待核查，2,487原中文保留。9项回归、3项云响应契约、746条合成导入/幂等/回滚、生产59项通过；本轮旧字段SHA保持，重复导入0增量。fast-forward实施树至main0259保留并行上线内容，只加审核工具/证据与交接，skip-ci同步两分支；生产保持此前a39e9c1b，无代码部署/重启/小程序操作。私有增量journal及归档可回滚，未触碰学生成绩或复制凭据；原资料树只镜像交接，8M27U和并行方案保留。详见CODEX_HANDOFF顶部与recovery-20261203/README.md。

## 2026-12-03 — 表格批量布置已下线；今日处理修复已部署

按用户要求删除 /task-planner/batch 页面、接口、前端与文档，保留今日处理复用的学生名单/续排引擎/题库 id 查找并精简死代码；修复今日处理并发重复提交误报错误（原测试约半数失败→25/25），续排词汇上限放宽到1200。Python 234 + Node 83 全过。助教实测“推了没有新任务”后，修复今日处理默认拦截：顶部布置新任务恢复直接布置，只有今日处理打开的选题进清单（真实应用沙箱验证）。用户授权后合并 main 上的搭配中文为 `a39e9c1` 部署：Deploy47028632618成功、main/分支CI业务全过；生产批量页/接口/脚本404、今日处理脚本为修复版。

## 2026-12-03 — 搭配中文已发布并回填12,593词条

按用户继续指示，业务3d00facb已commit/push任务分支和main并部署。先私有备份与独立加列，再先4样本、后187书短事务回填：12,593条中文生效，2,487已有中文保留，1,099待核查仍显示原文；逐条核验全过，重复导入0增量，旧词汇字段SHA不变。分支/main CI三个业务job均成功（既有advisory lint仍披露），生产59/59通过，1worker/gthread6/5002稳定。Python214/Node92/原生3.10计28、批量契约3及全词汇合成库演练通过，长搭配320–1280px无溢出。旧Qwen默认404改可用qwen3.6-plus；补译末段出现Arrearage账务错误，自动生成待恢复，已有译文/教师手工编辑可用；最后40条为Codex直接核对，未冒称老师人工审核。发布报告、覆盖/异常/回滚journal位置见CODEX_HANDOFF顶部与release/README.md；收尾文档skip-ci同步两分支，不重部署，无小程序上传发布。原资料树仅镜像两交接、保留8M27U；临时链接/云任务已清理，原始词汇缓存存本机忽略目录及服务器私有备份。下一步恢复云账户、老师核查异常及少量实际使用反馈。

## 2026-12-02 — 搭配中文释义实现与本地验收完成

按用户授权在fresh e9581971独立codex/vocabulary-collocation-zh-20261202树实现：独立来源/审核译文、迁移/回填/回滚、教师维护、熟悉及三路答后/恢复共享展示，逐行中英/窄屏减嵌套，原出题和任务身份不变。Python主213＋补新模块9（重叠）、Node92、原生3.10计28、真实Chromium13/0error通过；4reserve来源样本临时库演练通过。只读生产词条盘点16,179有搭配且新列不存在；本机无Qwen key，未全量生成/生产迁移导入。报告与手册见CODEX_HANDOFF顶部；两树两交接已更新，旧资料main6ded原8M27U保留，产品只在实施树，未commit/push/deploy/微信发布。5122已停/.venv链接已删；下一步配置本机凭据、语义审核，授权后先迁移再部署及回填。


## 2026-12-02 — 每日任务处理台已上线试用

用户授权实现并上线后，在独立codex/task-daily-workbench-20261202树将补做、机动选题、进度核对与确认清单并入/tasks，支持明确取消自动线待发安排后人工接手。业务dba2a988已commit/push两分支；分支CI46887026421业务全过，Deploy46887906042成功，生产38/38只读核验通过，1worker/gthread6/5002不变。安排260、追加daily31、Node90与合成CUA通过；主CI46887906172也已业务全过/overall success，见报告main-ci.json，既有advisory lint仍披露。没有真实学生写入、配置/schema新增或微信发布。收尾证据/两交接skip-ci共享，原资料树仅镜像交接、既有8M27U保留；5098已停。待助教少量真实试用，完整补做边界见docs/TASK_DAILY_DESK.md。

## 2026-12-01 — 表格批量布置第二版已部署

按用户要求把粘贴式批量布置改为“按进度生成 + 可编辑表格”：拼音选学生/我负责的、内容搜索下拉标已布置、按每个学生最近布置位置续排（跳过已布置/待推送/表内已有），保留 Excel 粘贴。Python 230 + Node 85 全过，Chromium harness 全流程 0 错误；修复回车取旧候选、Esc 清空、标题截断三处界面缺陷；批量检查加请求内文件缓存（200行 5.1s→1.0s）。用户授权后快进 main 到 `99ee608`：分支CI46671244418与mainCI46676956922业务作业全成功，Deploy46676956855成功；生产公网新脚本可取、静态SHA一致、新接口匿名401。助教使用说明已同步改写。待助教小范围试用。

## 2026-12-01 — 表格批量布置已部署

针对助教自动推送多推/中断、每天手动推送约2小时的反馈：只读分析自动推送代码（未查生产数据），按用户选定的方案二新增 `/task-planner/batch` 粘贴表格批量布置，确认即写正式任务，保留原自动推送。新增22项Python+6项Node测试，task-planner 作业219+84全过，本机 Chromium harness 走通完整流程。用户授权后合并为 `2709962`，分支CI46658048645与mainCI46659189113业务作业全成功，Deploy46659189066成功；生产公网新页302到登录、匿名API 401、静态SHA一致。待助教真实小批量试用。详见交接与 `docs/TASK_BATCH_IMPORT.md`。

## 2026-11-29 — 热榜听力逐句精听接入（云端实现与真实数据验收）

修复外层段/不停句/单位猜测三处根因，新增内容寻址精听文档（官方 sentences[] 65 篇、旧映射自有时间 15 篇，5,095 句，题目/音频/原文 SHA 绑定）、精听页、热榜“精听”入口与分开计数、周更构建（prepare 后 publish 前，含复用题）+冻结+独立发布激活+回滚+重试。真实 80 篇离线镜像：浏览器 80 页、48 次首中末句播放（停止误差≤0.059s）、交互 21/21、信号检查与周更演练通过；本地 CI 25 步全过。业务 7093254e 已推分支与 main，分支/main CI 三业务成功，Deploy46240586452 成功；生产公网只读回查 80 页新代码、静态 SHA 一致、音频可取、列表 0 篇可逐句精听（待激活）、0 页面错误。生产精听素材激活、Mac runtime 升级与人耳抽听待本机执行（报告“本机阶段”）。详见 `docs/reviews/exam-sprint-intensive-20261129/README.md`。

## 2026-11-28 — 词汇反馈修复已部署

用户授权先发布、暂停新增中文容错；业务f2ed254d（产品9d1387d3+main b71c85b3）已push分支/main。整合双Python各652+20+69+27、Node243/退出9/12静态通过，分支CI46161434783三业务成功，Deploy46162013488成功；23:51:31 CST启动，生产48/48，13产品和公网6JS SHA一致，单worker/gthread6/5002、入口仍开启且身份门禁正常。mainCI46162013385同一SHA overall success、三个业务job均成功；advisory lint非阻断失败披露。保留首轮测试runner/UTC错误证据，产品与断言未改。无生产配置/手工历史成绩/微信操作，中文“合理/合理的”仍未放宽，真实浏览器清单未新增通过。收尾报告/交接skip-ci同步，生产业务f2ed不重复部署；本地仅留meaning-variants/material两项未跟踪研究。详见release/README.md及精确命令/CI/生产证据。

本树是实施树，业务HEAD f2ed254d，产品/测试已同步远端；收尾文档另以skip-ci提交推送，最终文档HEAD用git核对；暂停材料研究2文件为1顶层U。

## 2026-11-28 — 网页第二批导航已部署

用户追加部署授权后完成家长身份修复、浏览器44/44及22张宽窄截图、双Python各85/扩展66/Node207+退出9。首次CI被已删除精听任务区旧断言拦住，迁到练习中心保留状态语义，94+日期20+3.10契约5通过；产品代码未再改。分支CI46106789381三业务全成功，695f84d6已push main，Deploy46107250763成功。生产43/43、15产品/公网JS SHA一致、1worker/gthread6/5002与身份门禁正常，词汇继续开启，12:23:20 CST启动。mainCI46107250772同SHA也overall success、三业务作业成功；旧advisory lint仍披露。判分计时保存/第三批/生产开关/微信前端未改。报告practice-web-batch2-20261128/release有最终29项manifest/patch/命令/失败与成功证据，收尾文档skip-ci同步两远端分支，生产业务保持695f84d6。5116已停止，旧资料树8M27U业务保留仅镜像两交接；真机/Safari/原生缩放/真实音频热榜等边界保留。

## 2026-11-27 — 词汇默认关与刷题批1已部署

用户明确授权后，新联合树从fresh main f5b06cc3整合词汇0ab901e8和逐SHA核验批1，独审通过；只补两测试适配，产品efeac80c（完整SHA见交接）已push分支/main并部署。双Python各574+20+57、Node198/退出9/guard及71静态检查通过，3.10旧测试兼容限定保留；分支CI45859881600业务三作业成功，旧非阻断lint失败保留，Deploy45860718737成功。生产HEAD/28产品/11公网资源SHA匹配，单worker/gthread6/5002/无自动重启；词汇page/state公网与loopback均403 feature_disabled、开关默认关。刷题修复已生效，词汇尚未开放，余下真设备验收不标绿。无环境开关改动、schema/人工学生库写入或微信上传。报告practice-web-joint-release-20261127和四树交接已同步，发布证据另以skip-ci文档共享；main CI45860718805同SHA也已overall success、三个业务作业成功。

- **本树状态**：联合树本轮发布前15个产品/测试/CI变化（批1原14项加模考快照测试）、复制审查证据/新报告与两交接已随产品commit；收尾仅发布证据/交接待skip-ci文档同步，之后应clean。

## 2026-11-26 — 词汇真浏览器重试取得部分验收证据

原生Chrome/Safari已成功操作；订正刷新保留，CUA保持Enter1500ms未连跳（不等同物理重复事件验收）。Chrome真实socket丢回包后自动重试、同attempt1条；DevTools Offline实际sync失败→联网保留focus→首答200/1条。阅读离页603.267秒，总墙钟698.999秒，仅记95秒，结果刷新仍结算1/95秒。原生125/150已截图但精确1280/1440组合未完成；系统IME、完整物理长按、手机互切、教师家长UI仍待。报告browser-retry含审计/截图/只读核对脚本，verify_saved_evidence.py通过；64产品与批1 14SHA未变，不重跑已通过整套CI。5111/5114/5115收尾无监听，本轮测试窗口已关闭/网络恢复，无部署、生产写入、开启或微信发布。沿原审查分支授权只同步词汇证据/两交接，其他两树镜像仅本机。

本词汇树本轮新增browser-retry证据目录，提交前两交接为2M、目录为1顶层U；仅证据与交接同步原审查分支，产品/CI无变。

- **截图复核限制**：Safari两张held-enter截图为空白内容区，虽AX记录正确反馈/未连跳，但不能据此判视觉通过；原因未确认，随真实IME/物理长按一起复核。Safari订正刷新截图完整，Chrome网络/计时截图完整。

## 2026-11-26 — 最新 main 合入词汇审查分支

f6f0f104 clean词汇树合fresh main f5b06cc3，仅CI/两交接冲突并保双方。产品自动合并、独审AST/CI/条目顺序通过；双Python各574+20、Node111、40文件原生3.10编译通过。3.10两次环境失败保留，最终项目内测试venv成功；旧UTC兼容限定仍披露。报告main-integration含64SHA/精确命令/独审。合并96ce82de已推词汇分支，CI45842043031三业务job全过、既有advisory lint失败保留；收尾文档skip-ci同步、产品不变，浏览器原生连接与合成服务提权启动均无返回后由root中断，两次不是用户拒绝，任务页未进入/真设备未验，5111收尾无监听；计时缓存清理留非阻断后续。批1三文件文本预演无冲突但未实际整合，原14SHA/13M7U保留；旧资料8M27U保留。仅词汇分支授权，不推main/不开启/不部署，三树两交接收尾同步。


## 2026-11-26 — 网页词汇累计活跃时间替代墙钟时间

收尾读取共享远端跟踪引用时，`origin/main` 已由并行任务推进至 `3b26404ce21f7528e3c7e63703ca7f8268ad0465`（考前冲刺布置/组卷，追加4提交）；这是本轮观察值，非本轮推送。较开工79388e26又涉及 `app.py`、`api/miniprogram.py`、`services/web_practice_tasks.py`、CI及听力模板等共用路径。当前词汇候选和批1均未合入该版本，之前只针对79388e26的临时CI合并检查不能代表这次整合。联合发布前须重新fetch、实际整合并验证，不把本分支CI当成整合后验收。

产品`166d23b726dc18823217d20c8143b7ef7beb7919`已commit/push至原词汇审查分支；CI45836063646 overall success，三个业务job成功、既有advisory lint失败仍披露。收尾证据另以skip-ci文档提交推同分支；没有main/部署/开启。36项词汇与14项批1 SHA匹配；三树交接同步，旧资料/批1镜像仍仅本机。

用户选visible+近5分钟操作，词汇树从fc3b049a clean修5产品/2测试/1CI；新独立timing，跨tab时段并集、正常5s落盘、离页停计、刷新保留、冻结/恢复防重复；旧v1不伪换算，旧pending/历史结算保留。Node81+独审16、双Python原生各47、Jinja脚本接线/静态通过。浏览器启动权限未完成，本轮未实测，不冒称过真设备门槛。报告active-time含36SHA/精确命令/限制。沿原词汇审查分支授权已推送且CI成功，最终状态见CODEX_HANDOFF；联合部署暂缓，无main/生产/微信操作。批1仍独立本机，旧资料原8M27U保留，三树交接收尾同步。

## 2026-11-26 — Claude六项修复已推送，新CI通过

修复 `364336db` 已commit/push仅任务分支，CI45821205587整体success（三业务job成功、旧非阻断lint失败）。代理Origin/有界body、持久计时与generation、排序/批量标题/service化完成；双Python242+20、Node66、原生3.10编译、IAB订正reload通过，独审无剩余阻塞。报告review-fixes/新CI证据及两交接以文档skip-ci共享，代码可跨机复审。main仍f81a5e4未动、未部署不开启、无生产/微信发布；真设备门槛仍待。实施收尾clean，旧main6ded原8M/27U保留仅两交接更新。

## 2026-11-26 — 网页背词已推审查分支，CI成功

代码/补测 `2f83ebd1` 已commit/push仅 `codex/web-vocabulary-task-page-20261126`，CI45805497320整体success（三业务job成功、旧非阻断lint失败）。off11路由0SQL和A02真实f81a5e4完整payload对比补齐；本地双Python230+20、Node58，远端新步骤82+20全过。报告/截图可跨电脑获取，CI证据和两交接以文档skip-ci共享。main仍f81a5e4、未部署不开启、无生产或微信发布；真设备门槛待。实施树收尾clean，旧main6ded原8M/27U保持、仅两交接本机更新；详见CODEX_HANDOFF/branch-review。

## 2026-11-26 — 补全给Claude的网页背词验证正文

复核原日志与30文件manifest全部一致，无重跑或产品改动。新增完整claude-verification-paste.md、证据复核器/JSON，README更正为实现完成但A01–A14未全验收；列清原生缩放/真实长按IME/订正F5/音频超时/真离线/微信及老师家长UI等缺口，不将代理视口或503当真实环境验证。实施树f81a5e4原8M25U、资料main6ded原8M27U/并行记录保留；两树两交接已更新。仅本机未commit/push/deploy，未将第三方推送建议当用户授权。详见CODEX_HANDOFF顶部。

## 2026-11-26 — 网页背词本地实现完成，未发布

用户批准§9九项后，从fresh origin/main f81a5e4隔离实施于 `/private/tmp/studytracker-web-vocabulary-20261126` / `codex/web-vocabulary-task-page-20261126`，文档479cab8a只读提取未合并。现有任务列表接入新背词页，11端点/6题型/订正复习/共享结算完成，默认off。双Python各226回归+20日期、Node58、静态检查及本机合成浏览器完整学习/故障恢复通过；3.10旧测试UTC用标准别名入口，原生缩放/微信真机等未验收项明确保留。修复反馈ID、阶段标记、复习计时和跨题音频。实施树8M/25U、旧main6ded资料树原8M/27U，均0 staged；旧树仅两交接变化。全部本轮实现/报告仅本机、未commit/push/deploy/生产写入/小程序发布。精确命令、SHA、截图、验证边界及下一步见CODEX_HANDOFF和实施树报告README。

## 2026-11-26 — 热榜练习布置与固定模考组卷已上线

业务3b26404c已commit/push任务分支及main并部署；tasks热榜选题/精确重复布置、4Part/3Passage各40题模考/按热度选题、不可变快照、授权答案读取和学生成绩回写兼容完成。96 Python＋115完整性回归（有重叠）、30Node、140篇组成40卷1600判分/模板控件全过；分支CI45836190657/mainCI45836191351三个业务job成功（旧advisory lint失败）、Deploy45836191831成功。生产HEAD/clean/active/1worker/5002/0重启、60阅读80听力及新JS200/SHA回读通过；没有真实学生布置/消息、生产学生库写入或微信发版。周一06:00与每日会话维护不变。写作仅确认官方客户端专辑/草稿/复盘代码，具体题目/范文/批改未核实且未导入；浏览器和写作在线审批取消后未绕过，保留未验边界。实施树两交接/runbook/新报告以skip-ci文档同步；旧main6ded原8M27U和并行词汇/批1记录保留，仅两交接镜像本机更新。精确命令与多树状态见CODEX_HANDOFF及exam-sprint-distribution-20261126报告。

## 2026-11-26 — 考前冲刺补更上线及会话续期修复完成

用户“你处理”后确认旧session官方401，正常重登录恢复；11/26 20:27榜单140/140（60阅读80听力）已导入发布，125native+15legacy、414public文件，SHA eaea443d…b8e79。130回归/全量1600判分及生产140GET/94HEAD/两匿名判分通过。业务7bde8d67已commit/push分支与main，两CI45825718426/45828206265成功（旧advisory lint失败）、Deploy45828206189成功；生产worker1/5002/gthread6、最新页200无过期提示。Mac14代码升级、每日官方同owner续期/安全诊断开启，首次exit0；补更标2026-11-23成功保留attempt3，下次11/30 06:00。无人工学生库写入/微信发包；新周长期与移动视觉未冒称。两树交接/runbook/报告更新，随后skip-ci文档同步；旧main6ded原8M27U保留。

## 2026-11-22 — 后台侧栏 Logo 已部署

用户明确授权后产品b68d49d8从e9d1069a基线commit并原子push任务分支/main，Deploy44979890266成功。11:17:56CST只读回读HEAD/8SHA/5公网资源/1worker6threads5002/active/0自动重启与匿名入口通过；7Node、spell queue守卫及原20浏览器场景保持，独审无阻塞。报告和两交接skip-ci共享不重复部署，main/分支CI均success，业务全过、既有advisory lint失败保留；无本任务数据库/小程序变更。旧主main6ded77d2原7M/24U及并行D3记录保留，实施树及精确命令见CODEX_HANDOFF。

## 2026-11-17 — 四人错词试点开启，毕业D7与完整验收落地

用户委托自主选人/审核后，产品b66fa0be已commit/push分支/main并部署；双Python396+管理31、只读验收11/日志9/停启6及独审通过。主路径六并发<1秒，可选极端1.144秒限制由根明确接受小试点、不报全C3过。CI44076506774/44084710297业务全过（旧advisory lint失败），Deploy44084710211成功。OFF显式迁移空checkpoint来源表/索引，旧schema不变；21:13:36四人入组并开flag、无旧导入，21:16生产回读48SHA、单worker6threads5002、4ON/其他0、只读入口<49ms成功。同秒时间戳保守校验初次失败，额外重启后通过。D3 11/20、D14 12/1各20:00本对话heartbeat已启用；本机需唤醒/应用运行。新报告vocabulary-pilot-launch-20261117、两交接/计划收尾文档skip-ci共享；小程序未发新包，原主/固定源脏业务保留。

## 2026-11-17 — B3错词复习默认关闭版本部署并回读通过

产品188d29f6/发布79dd34f4已commit/push分支与main；双Python349、固定前端115及两页官方编译通过，分支CI44025269334/main CI44026399459业务全过，Deploy44026399460成功（旧advisory lint仍失败）。13:46重启/13:48只读版本23SHA/服务健康/单worker6threads5002/旧schema不变/5空表/off；历史入口约0.59–0.60秒。14:02只读预演20活跃/18可入组/2旧批未完，0导入0开启。固定源4页增量+1测试精确应用，447非目标保持，未微信上传发布。审计分支新增C2未确认、C3完整验收待补，均保留为启用前待办。生产证据和交接skip-ci共享，不二次部署；旧主资料及固定其他脏业务保留。详见handoff顶部与vocabulary-error-pilot-20261117报告。

## 2026-11-17 — 缓存补丁A上线，B1生产无身份汇总完成

A产品7742a802已commit/push任务分支与main，6文件含生命周期CI；双Python各259项通过、6写者12/12真实命中。分支CI44008547379/main CI44010311062业务全过、Deploy44010311144成功，11:27:51生产重启，12:11版本/SHA/单worker6threads5002健康、两例只读入口0.49/0.58秒、暖统计约1ms、0写。B1首查询超3s后按EXPLAIN改等价审计JOIN，预算不变，12:14八次查询1.429s成功；28天20活跃、错词/任务中位7/P75 12、复习学习日20题、raw_due约23%错误状态代理。间隔数据选择偏差明显，不能据此确定最优；B2参数/默认off实现/预演/试点待用户后续确认，未改教学规则或学生记录。新报告docs/reviews/vocabulary-cache-policy-20261117、计划状态及两交接skip-ci共享，旧main和固定前端脏业务保留；本轮无微信发包。

## 2026-11-17 — Claude 独立复核第二层，发现显示缓存并发失效

复核df4124d3：600组随机对照/37,395候选新旧选词与计数零差异，246测试通过，探针重测领取1.7→0.56秒、6人并发首次进入门禁13→7秒/领取27→4.6秒。发现任何学生答复习题都会清空所有学生的显示数量缓存（6人同时答题时命中0/12），仅影响性能不影响数据；补丁`independent-claude/proposed-fix-cache-per-student-invalidation.patch`命中回到12/12、251测试通过，未应用未部署待批。撤回11-16报告中"每任务净增35–39词"和"永远清不完"两处过头推断。仅在审计分支，未同步main。随后按用户要求写出给Codex的执行计划`docs/VOCABULARY_REVIEW_PLAN.md`（A缓存补丁部署，B复习规则先取数再定参数）。

## 2026-11-17 — 第二层后台已上线，教学规则完成客观审计

第二层df4124d3（8产品/测试/CI文件）已commit/push分支与main，分支CI43987181418/main CI43987703914业务全过，Deploy43987703920成功；08:27:36 CST生产重启，HEAD/4SHA/单worker/gthread6/5002健康，NRestarts0。3.10与3.13各246测试通过；生产只读preflight约0.71–0.78秒、暖summary约1–2ms，有限候选20词约223–340ms，0写入。精确数缓存30秒、fresh门禁/选词/继续、冷扫描移锁前、有限重验与SQLite首次rollback保护；冷精确计数仍线性，未宣称O(1)。教学审计纠正20为每批及净增推断，D1/D3错维巩固仅建议未实施；小程序未发。候选树产品已共享，报告/两交接skip-ci同步，不重复部署；主main6ded原7M23U与固定release d03a原76M37U保留。详见handoff和docs/reviews/vocabulary-entry-stage2-20261117。

## 2026-11-17 — 背词卡顿第一层补丁已部署

用户明确授权"先部署第一层补丁"。产品提交c7e85214（流程内门禁不再扫描到期积压，含新回归测试并入CI）经分支CI43980893811后快进main，main CI43981304232与Deploy43981304179均success，既有advisory lint仍失败。部署日志北京07:41重启并报Deployment successful；无schema/数据改动。云端会话无服务器权限且公网被网络策略拦截，**生产HEAD、服务状态、公网200和真实耗时均未独立核验**，待有权限者只读确认。第2/3层及锁核查两补丁未授权未应用；小程序新包仍待发布。回滚为revert该提交。详情见handoff顶部。

## 2026-11-16 — 背词进不去/卡顿复查（仅报告与待批补丁）

复查Codex后台修复c0b5274：只修了语境选择题7秒路径；任务进行中每步仍扫描该生全部到期词（取题两遍、其余一遍），生产验收两样本积压2406/1816词、单次0.9–1.7秒。合成测量积压2400词背10词80.4秒、6人并发取题28.6秒。待批补丁`proposed-fix-in-task-backlog-gate.patch`让流程内门禁不再扫描：80.4→1.31秒，216项词汇测试与全量回归通过、门禁判定不变。首次进入/首页/领取/结算仍随积压变慢，未动。未访问生产、未改产品代码、未部署；报告在`docs/reviews/vocabulary-flow-latency-20261116/`，详情见handoff顶部。

## 2026-11-16 — 今日/历史任务接口数据库锁专项核查（仅报告与待批补丁）

基线main@69a99a7，分支`claude/student-tasks-db-lock-audit-67jm7t`。未访问生产、未改产品代码、未部署。日志3次500中2次在从不写库的历史任务接口，令牌写入分支不是充分解释，根因未确认。合成环境复现：缺令牌并发令牌互相覆盖（403）、补写失败拖垮整个今日列表（500/265字节）、DELETE模式COMMIT失败后连接池空闲连接持锁致纯读连带500（WAL未复现）。生产日志模式与版本未知，待用户决定只读确认。两份待批补丁与回归标准、探针及结果在`docs/reviews/student-tasks-db-lock-20261116/`，详情见handoff顶部。报告与补丁文件以文档提交进入审计分支（以Git记录为准），补丁未应用、未合并、未部署。

**本轮收尾**：后台已部署/验收且报告195adbc7已共享。主审复查控制工具仍报锁屏，CLI登录结果未取得，前端整包/上传/提审/发布未完成；固定源码可供用户手动发包，无后台发包进程。新增frontend-release-blocker.json，最终状态独立skip-ci同步，不重复部署。

## 2026-11-16 — 加载修复后台已上线，真实数据只读验收通过

按明确部署授权发布959c2019（业务c0b52743）至分支/main，分支/main业务CI全通过、Deploy43817657937成功；首轮CI缺pyphen已补，旧advisory lint仍失败。生产14:34:57单worker/gthread6/5002健康，14:41两例preflight1.66/0.93秒、summary1.39/0.91秒，query_only无写入、代码SHA一致；公网200。后台已生效，既有105包受益。固定前端100测试/9文件仍本机待微信整包/发包，工具反复锁屏提示已请用户解锁；未上传提审发布。报告/交接按授权skip-ci共享，主main原7M/23U与固定76M/37U保留，具体状态见handoff。

## 2026-11-16 — 加载故障“为何昨天出现”追溯

旧慢路径8/27已存在，11/14同义过滤确实使同一1000词测试约6.49→6.97秒（+7.4%）。保留日志11/2已有词汇499，11/14为59/1243，11/15为174/905，均105包；请求计数不等于受影响人数或全部同因。近期增量可能加重临界超时，具体到期量/题型/并发触发仍未唯一确定。新增onset-history及匿名历史日志报告，主资料/后台两交接同步；业务候选未再改、仅本机未commit/push/deploy，仍待发布授权。

## 2026-11-16 — 小程序加载故障本机修复完成，待发布

时间对齐nginx499/后台随后200，词汇10秒超时、任务preflight空白和重试按钮膨胀复现。新backend树878209f4修复复习计数整本重复建题，212Python/48,768等价检查通过，1000词约7秒→0.17秒，hash保持。固定release目录精确9文件应用，100Node和两页官方编译通过，442非目标SHA保持。报告`docs/reviews/miniprogram-entry-20261116/`及三树交接更新；主main原7M/23U保留，固定源76M/37U。全部仅本机未commit/push/deploy，小程序未上传提审发布；生产仅读、无DB或服务变更。下一步待明确授权后台发布，前端用户从固定源发包。

## 2026-11-16 — 诚信一期已部署，默认关闭及生产只读验收通过

用户确认无考试并授权一期部署。从审查9275b7a合入fresh main3d8e7b57为32b46bd9，436Python＋131Node＋两Chrome及8验收器测试通过；发布 **878209f4d180ed1a9702b44257044ed394afd731** 已commit/push审查分支和main，推main前再次fetch无漂移。分支CI43726849639/main CI43730767904整体success、三测试job成功（既有advisory lint failure），Deploy43730767905于11-15 23:36 CST成功。11-16 08:50 CST只读验收exit0：HEAD及24文件/3公网SHA一致，active/实际单worker/gthread6/5002、NRestarts0；已有登录和章节200无guard、会话状态和时间不变。诚信三表现已由标准部署旧db.create_all()建出，策略0行/所有场次off；未打开监考面板/建试考/改策略/人工迁移。证据与精确命令在docs/reviews/exam-integrity-release-20261115；验收和两交接独立skip-ci文档同步main/审查分支，不再次部署，生产仍878209f4。旧桌面main6ded77d2原7M/23U保留，仅两交接增量。真机待用户验收，小程序未发；任务完成停止，第二期/SEB/托福不做。

## 2026-11-15 — Claude 五项修复与main整合后复验通过，未部署

基线14c64d2e→修复9ba38261→合并6066e8a7216a7cacb92c1c2ebcddac9822fd2ec8，仅在 `codex/exam-integrity-review` 合入origin/main cb261016，两个交接冲突保留双方。章节页/事件上限/500ms DB失败/60秒锁定保留+离线补发/急停保阈值与BFCache去重均修；181相关Python+50主线Python+130Node、Ruff/Black/15范围审计通过。两Chrome合成验收成功：三模式完整流程、锁定自动交卷、离线补发一次、缺表已锁63.443秒后临时放行并重试、draft/交卷成功、急停2.855秒。详细命令/证据/规则修订见CODEX_HANDOFF和新报告目录。修复/合并/报告已commit并仅push审查分支到 `d306ce5b764d58314388a6ef632bab9e054b210f`，[CI 43668175574](https://github.com/KB77GG/studytracker/actions/runs/43668175574) success，三测试job成功、现有非阻断lint failure，证据 `ci-review.json` 随本条仅文档补记；最终文档提交也等CI，HEAD由Git核对；禁止push/合并到main、部署和生产访问，小程序未发。真机/SEB/第二期/托福仍待；完成CI后停止等审查。

## 2026-11-15 — 授权同步第一期到专用审查分支，禁止部署

从 `codex/exam-integrity-20261114@ecc06f2393a5f3a0646f36f3a6dceda4902c1c08` 创建 `codex/exam-integrity-review`，同一隔离树 `/private/tmp/studytracker-exam-integrity-20261114`。用户仅授权该分支 commit/push 和等待 CI，禁止 main／部署／生产访问。27 产品文件与已验收 SHA 全同；158 Python＋86 Node 和两浏览器脚本实际命令／结果、Apple/WebKit/SEB 官方核对依据、10 项计划差异及未完成真机／SEB／第二期／托福已集中记录在 CODEX_HANDOFF 顶部，全部新增文件及证据共55文件列入 REVIEW_FILES.md，可从远端审查分支获取。完整实现已 commit/push `c653c3ab120cb76b69535e5f4090c3a23c9b654f`，CI [43657508962](https://github.com/KB77GG/studytracker/actions/runs/43657508962) 整体 success，三组测试通过，非阻断 lint failure 如实记录于 ci-review.json；本条与证据仅文档追加后也等待该提交 CI，最终 HEAD 由 Git 读取；旧主资料树7M/23U保留，只同步两交接。完成本分支 CI 后停止等待审查。

## 2026-11-15 — 雅思诚信模式第一期本机完成，未发布

隔离树 `/private/tmp/studytracker-exam-integrity-20261114`、`codex/exam-integrity-20261114@ecc06f23` 完成27产品/测试/CI文件：三档策略、保守离开计次、听力仅警告、阅读写作锁定、设备换机/豁免/紧急关闭、剪贴板规则、手机面板及指南手册。旧模型AST和10关键旧文件不变、只新增3表、默认off四模板字节一致。158Python+86Node、两Playwright合成验收成功；三模式完整交卷复盘、锁定自动交卷、2.829秒紧急撤罩、两设备换机、临时删表后保存交卷、原生高亮/导航/手机命中通过。真实visibility/系统剪贴板、iPad/Mac Safari仍待真机，模考无笔记控件记N/A。独立反例关闭误计/误高风险/错误解锁阈值等，报告在该树 `docs/reviews/exam-integrity-20261114/`。仅本机未commit/push/合main/deploy，生产无查询写入/重启，小程序未发；今天不因本任务部署。旧桌面main6ded77d2原7/23保留，仅两交接增量；共享origin/main已漂移cb261016，发布前须整合并确认无考试。SEB/第二期/托福另阶段。

## 2026-11-14 — 模考防作弊实施计划（仅计划）

用户确认设备为 iPad / MacBook Air、3 次或 60 秒锁定、分三期。新增 `docs/EXAM_INTEGRITY_PLAN.md` 供 Codex 实施；未改业务代码、未部署。用户 11-15 要用现有模考，授权前禁止 push main。文件在云端分支 `claude/dazzling-johnson-a16p7t` 工作区，是否已 push 以 git 为准。

## 2026-11-15 — 九分学长140篇考前冲刺上线，每周更新启用

用户明确授权发布并启用周更。发布树/private/tmp/studytracker-exam-sprint-20261115业务154a642f已commit/push分支与main，CI43710428721/43711098532 overall success（三required成功、旧advisory lint failure），Deploy43711098583成功。阅读60＋听力80完整上线，343公开文件及95媒体原子发布；生产140GET/95HEAD全过、匿名判分阅读13/13听力10/10且synced=false，公网入口/音频Range/图片通过。单worker/gthread6/5002保持。Mac稳定runtime和launchd已安装，首次exit0跳过本周已发布数据；下次2026-11-16 06:00上海时区，1800秒补查，session600/private700、无agent SSH成功。196Python/全量140POST与1600判分等本机证据保留；未来新周与锁屏后的移动端视觉未冒称验证。5096预览已停，无人工学生库写入/微信发包。两树交接与runbook/验收报告更新，另skip-ci文档提交同步；旧main6ded77d2及原7/23脏状态保留。当前无发布阻塞。

## 2026-11-14 — 课堂同义词组后台扩展上线，微信复习修复待发包

继前轮部署授权追加三列同义替换，发布树75ff855d→2e82331a，13产品文件已commit/push分支与main。按=识别完整词组、可混表，typed sense隔离英英答案，默认阅读完整英文回忆/首分保留/到期复习；无schema或真实学生写入。主审185Python+28Node及浏览器合成导入/保存/预选通过；两CI43608808499/43609063955总体success（旧advisory lint failure），Deploy43609064011成功。生产23:14:39 active、9SHA一致、5002/单worker/gthread6、warning0；23:22:59只读验收ok。另修复小程序自主复习attempt_id未定义1行，已推源码、未上传/提审/发布，需后续微信发包与真机回归。报告在发布树docs/reviews/classroom-synonyms-20261114/，详细精确验证/时区fixture和浏览器限制已记；报告与两交接独立skip-ci同步。旧主资料树main6ded77d2及原7/23保持，仅两交接追加；5旧业务SHA未变。

## 2026-11-14 — 课堂生词后台录入已上线

用户授权部署。业务ca54816c，保留并行小班63fa27f9与其文档7e203341，最终21fcd7d4已push分支/main并部署。发布前33Python+19Node、合并后99Python+39Node通过；最终main CI43587357663三测试job通过、Deploy43587357675成功，advisory lint存量failure。生产21fcd7d4/12SHA一致、18:53:33 CST active、单worker/gthread6/5002、warning0；匿名入口登录跳转与公网3资源哈希通过，未查写学生数据。新入口 `/materials/classroom-vocabulary`：粘贴或xlsx三列→预览保存→选学生布置，小程序沿用现有背词复习。完整清单/证据/限制在实现树 `docs/reviews/classroom-vocabulary-20261114/`；报告和两交接独立skip-ci同步，旧主树7/23保留仅交接增量。课堂功能无需小程序发包；真实教师生产提交/微信真机待使用，未作人工DB/外部配置/小程序发布操作。

## 2026-11-14 — 课堂生词后台三列录入（本机实现）

用户确认后台录入。新隔离树 `/private/tmp/studytracker-classroom-vocabulary-20261114`、`codex/classroom-vocabulary-20261114@44f3bccd` 实现粘贴/首表xlsx预览、三列校验/词性保留、阅读词书保存与布置面板预选，修词库发布死链；不自动建任务/发消息、无schema/模型调用。主审168Python+19Node、Ruff/Black/AST/JS/diff通过，浏览器合成录入→保存→预选通过，学生API学习→结算→复习通过；真实老师POST/微信真机未验。5099内存服务已停、页已关。原主资料树6ded77d2、7modified/23untracked保留，仅两交接增量。完整清单/命令/截图在实现树 `docs/reviews/classroom-vocabulary-20261114/`。两树交接更新，全部仅本机，未commit/push/deploy/生产访问/小程序发布；待明确发布授权。

## 2026-11-14 — 小班作业后端发布验收通过

用户授权部署后，发布树 `codex/small-class-homework-20261114` 从44f3bccd提交12文件为63fa27f9，已push分支/main；分支CI43586388378、main CI43586564442、Deploy43586564446 success（三测试job通过、旧advisory lint failure）。生产18:43:19 CST起active，HEAD63fa27f9、tracked clean、worker1/gthread6/5002、NRestarts0、warning0；9SHA一致、内外网6匿名GET符合预期。验收脚本及结果/README和两交接以[skip ci]同步，详见CODEX_HANDOFF顶部。旧主树6ded77d2原7/23保留，仅两交接更新。无人工学生库/名单/Task写入或真实通知；后端已部署，小程序源码已推但未上传/提审/发布，仍需补齐个案个人档案并保存名单，再以新微信包核验。修复已可远端获取，其他主树脏资料仍仅本机。

## 2026-11-14 — 小班逐人布置修复完成，待发布授权

新隔离树 `/private/tmp/studytracker-small-class-homework-20261114`、`codex/small-class-homework-20261114@44f3bccd` 完成可信课表成员预览/签名确认、缺人全阻止、全组全篇目原子分发、独立Task/token/状态、幂等回执与跨页重试、逐人提醒结果、成绩/历史错题/个人改删；旧单人入口拦截合并名单防误发首人。无schema新增，不自动建档案。主审100Python+22Node、Ruff/Black/3.10 AST/JS与微信WXML/WXSS编译/diff通过；合成库及mock外部服务，非真机。清单/命令/限制见实现树 `docs/reviews/small-class-homework-20261114/README.md`。主资料树6ded77d2原7/23保留，仅两交接；其他树不改。全部仅本机，未commit/push/deploy、未生产数据写入或发真实通知，小程序未上传/提审/发布。下一步需明确授权发布，个案还需核实补齐个人档案及保存三人名单。

## 2026-11-11 — 原题高亮与解析同页复盘已部署

- 按用户授权发布，并按补充要求取消额外原卷按钮：既有模考复盘直接显示原题高亮、保存作答/对错及题下解析；普通刷题复盘坐标修复，“只看错题”可逆，原session与只读隔离保留。
- 实施树 `/private/tmp/studytracker-review-highlights-20261111`，`codex/review-highlights-20261111`，业务 **fb5b2747f4428ee5383b763c3cceb0e9f72178a3** 已commit/push分支/main并部署；报告与两交接单独 `[skip ci]` 同步，文档HEAD以git log为准。旧桌面main6ded77d2原7modified/23untracked保留，仅更新两交接，旧业务仍仅本机。
- 83 Python+342 Node通过；最后题号展示增补再验30renderer+4全144套坐标。Chrome两种学生入口、默认原题/高亮/解析、筛选/切换/刷新/返回/history和1440/390px通过。完整命令、四张截图和证据见 `docs/reviews/review-highlights-20261111/README.md`；临时预览已停。
- 分支CI42957976383/main CI42958318865整体success且三测试job成功，存量advisory lint failure保留；Deploy42958318830成功。生产fb5b2747、12:18:40 CST起active、单worker/gthread6/5002、重启/告警0；15文件SHA及公网7静态SHA一致，匿名浏览器只读冒烟无异常/写请求。无生产学生访问、schema/人工DB写入/小程序发布。原浏览器刷新可见，14天本地标记策略不变，真机微信/真实学生完整旅程未验。

## 2026-11-07 — 电脑网页听力上下行错位追加修复

- 独立树be9b122f基线修复19题尾句错行、57静态行拆分、5前导重复及32表单错误分栏；980px半宽/双空对齐同步修正。线上验收另补C18T1反偷猎法规原源断词，仅精确静态组合合行。
- 038bd8e0及be45283f已commit/push分支/main；两个业务提交均已部署验收，生产be45283f；增补分支CI42376568920/main CI42376753001及Deploy42376752984均success，生产21:24:12 CST起运行、SHA一致。120Python+97Node通过；165组4宽度真实几何、144套普通/模拟及5702专项结构回归通过，增补4模式保存快照不变。未改题库/答案/评分/历史成绩或小程序。
- 新报告与完整命令在`docs/reviews/cambridge-layout-20261107/`，两交接随后文档提交同步。旧桌面main6ded77d2原7/23入口和IWA记录保留，仅镜像两交接，源码在独立发布树。生产最终状态见CODEX_HANDOFF顶部。

## 2026-11-07 — 剑桥解析、题干和双空修复已部署

- 用户授权部署并追加题干复核；独立树`/private/tmp/studytracker-cambridge-fix-20261107`、`codex/cambridge-explanations-fix-20261107`提交业务5099ac41和测试隔离0f51632c，已push分支/main、生产0f51632c。报告与两交接随后独立`[skip ci]`同步；不再仅本机。
- 修复C18T1共21题串解析/导航、29解析、7定位、5漏导语；阅读42错段+40空标题以200显式段码统一修正，12同题双空、15说明、4原图及模拟脱敏同步处理。四道听力双空完整答案规则单独审定；其余5756答案及全部ID/题号/选项/原正文不变，不重算历史成绩。
- 120 Python+82 Node、144套5760题真实渲染、独立范围及旧快照复审通过。首次CI暴露本机音频依赖，独立测试fixture及缺文件门禁回归解决；最终分支CI42366264621/main CI42367466332三测试job成功，advisory lint为存量failure，Deploy42367466296一次成功。
- 生产86SHA一致、tracked clean/113 untracked计数前后不变，19:16:57 CST起active/NRestarts0/单worker gthread6/5002，warning0；72听力2880依据/定位和72阅读2880题API哈希全过。公网JS+4图一致，浏览器双输入、例F后G/H/I及Table1加载正确，未提交学生作答。无新增迁移/人工DB写入/成绩重算/小程序上传提审发布。
- 全量结构扫描不等于逐题语义终审或全部实听，真微信/真实学生提交未验。旧桌面main6ded77d2原7/23入口与IWA记录保留，只镜像两交接；源码与报告在独立发布树。精确命令、发布证据和下一步见CODEX_HANDOFF及`docs/reviews/cambridge-release-20261107/README.md`。

## 2026-11-04 — 补做顺延独立验收及03:00修复已部署

- 用户明确“部署吧”后，在隔离树 `codex/recovery-cutoff-20261104` 将8个已审阅文件提交 **40cd8225**；分支CI41833707165通过后快进push main，main CI41838677809三测试job成功，Deploy41838677873一次成功。advisory lint仍为存量failure。两交接及完整报告随后以独立[skip ci]文档提交同步；业务与报告不再仅本机。
- 02:59提前恢复导致合法宽限提交后仍停排的缺陷已修复；只在原次日03:00截止后允许恢复，不改03:05规则。新增22+旧26=48 Python、旧前端16、Chrome真实师生补做→提交→受控次日续排→学生打开下一篇通过；完整分层证据及基线复现见 `docs/reviews/recovery-e2e-20261104/README.md`。
- 生产40cd8225、7SHA一致、tracked clean、递归未跟踪113前后相同；21:31:05 CST起active/NRestarts0/5002单worker gthread6，重启后warning0，匿名接口/测试端点保护正常，公网login200。Timer保持enabled/active/waiting，下次11月5日03:05；只读验收不查学生表，不执行排程，无手动DB/schema或真实学生动作，小程序未改未发布。
- 真微信设备、真实学生恢复和实际次日排程仍未验。桌面旧main6ded77d2原7/22改动保留，仅本报告镜像及两交接增量；发布树文档提交后应clean。精确命令、路径、发布及跨机状态见CODEX_HANDOFF。

## 2026-11-03 — 学生网页当前任务优先已部署

- 用户授权后，隔离实施树 `codex/active-student-tasks` 提交5文件cfae76f7，分支CI通过后推main；分支CI41655000878/main CI41655448224三测试job成功，Deploy41655448219成功，advisory lint为仓库存量failure。两网页当前任务优先、三类旧/未来记录默认折叠；19Node+32Python及390px合成验收、独立发布范围复审已通过。
- 生产cfae76f7/4SHA一致、tracked clean/原17未跟踪，22:37:37 CST起active/NRestarts0/5002单worker gthread6，重启以来warning0；两页200/新标题脚本与三折叠区存在、匿名API401、公共JS SHA正确。只读验收未查询学生表，无人工DB/schema写入或小程序变更/上传提审发布；真实微信学习流未现场验。精确命令及本机证据见CODEX_HANDOFF与桌面docs/design/active-task-list-20261103/。
- 业务已commit/push/deploy，两交接随独立[skip ci]文档提交同步；旧桌面main6ded77d2原7/22脏改动保留，只更新报告与交接镜像。实施树文档提交后clean，源码跨机可得，本机辅助报告仅本机。学生刷新或重开网页可用，无待部署业务。

## 2026-11-02 — 助教未完成收件箱、补做顺延已上线

- `task-planner-beta@a7387f5f`，保留当日诊断两份交接脏改动，新增 / 修改16个业务、测试、用法文件及两交接。实现按学习线原日期聚合未完成任务，助教预览确认“今天补做并整体顺延”或“忽略本次继续原计划”；不改旧 Task / 成绩 / 日期、其他线或自动开关。新 decision 表记录精确源关联和豁免，补做祖先链去重例外、有效提交门禁、冻结日期 / 阅读三篇 bundle、并发幂等与异常全回滚均覆盖。CI 收录新增测试，独立复审 GO。
- 覆盖335项：原 planner160 + 新 recovery26 + 旧回归71 + Node78。含25新项的完整 planner185项27.245s通过，最终 recovery26项5.808s通过，旧71项6.418s、Node78通过；JS三文件语法、词汇队列脚本、diff检查通过。独立合成探针验证逾期顺延、跨日 / 同 key 并发、再次补做门禁、资源变更旧预览失效、continue 整套阅读三任务失败全回滚。精确命令见 CODEX_HANDOFF 顶部。
- Chrome 合成甲补做今天并后续顺延1日、乙继续发布今天原计划、丙已有今日新任务拒绝补做；冻结版确认后读取页面结果通过，390×844无横溢、console errors=[]。截图 `/private/tmp/task-planner-recovery-{preview,mobile,confirmed}.png` 仅本机；视口恢复、测试页关闭、5097 server已停，未额外核对临时 fixture DB 磁盘清理。无真实学生写入。
- 业务16文件已提交 `d636398e54a59ecbe123ad20f39275e24c5c2fa0`，推任务分支 / main并部署；分支CI41411725919、main CI41412040645、Deploy41412040622均success，三组测试通过，advisory lint为仓库存量failure，本次8Python Ruff通过。备份 `/root/backups/studytracker/planner-recovery-20261102-161702/app.db` 239800320 bytes / quick_check=ok；事务预建独立decision表及索引后标准部署一次成功，旧schema不变。生产20运行SHA一致、tracked clean、7匿名API401、静态资源哈希一致；16:18:42 CST起active、NRestarts0、5002单worker/gthread6，timer下次11月3日03:05，重启以来warning以上日志0。只读目录74来源128整套及独立内存3Task/40题/1套算法通过，公网recovery.js哈希一致。交接两文件随后独立 `[skip ci]` 同步任务分支与main；源码已远端可得，临时证据仅本机。小程序未改、未上传 / 提审 / 发布，无付费API或微信消息；真实学生恢复与后续凌晨结果待试用。

## 2026-11-02 — 未完成后自动停排与补发诊断

- task-planner-beta@a7387f5f clean开工，仅本机两交接新增记录，未改业务或生产数据、未commit/push/deploy。wait=true按原学习线前一天全部Task判断，另建补做不接回原线；blocked无法直接重试/重确认，独立临时SQLite复现次日仍阻塞。wait=false不查前日，但仍受开关/日期/重复校验约束。
- 生产31d729fe/tracked clean，今日timer24次执行：4发布/3因上一学习日未完成blocked/0失败；明天有3个前置关系指向这些blocked。定时器正常且下次11月3日03:05；未查到今日planner手工publish事件，具体学生及操作未确认。只读聚合探针不输出姓名或改数据。
- 这是实现前的只读诊断；后续用户已确认由助教逐项选择补做顺延或忽略本次继续，入口已按上节实现，原“待用户选择 / 补齐入口”事项已结束。未因此替具体学生调整规则；保留生产聚合事实，精确路径 / 命令 / 限制见 CODEX_HANDOFF 对应诊断节。

## 2026-11-01 — 听阅周轮换、自动排除历史与严格整套阅读已上线

- `task-planner-beta@6dfa3762` 起步，保留原两份交接脏改动；19业务/测试/用法文件提交 `31d729fe67ae6e696c59643bb253df99555a4c02`，任务分支和main已push并部署。实现1/2周听阅混排、共同历史去重并补足、严格同Test阅读整套、3原生Task原子发布；此前“不能轮换/只会拦截重复”两条问答结论现已被实现替代。无新schema/收费API/小程序改动。
- 160 planner＋71旧回归＋62前端共293项通过；12Python Ruff/3.10 AST、JS/Jinja/diff通过，独立复审GO。Chrome合成两周8天12任务6跳过、同14天切换每周固定重复及30天不足边界、保存确认取消与390px详情/A/B规则通过，页/视口/server均已清理。真实学生新规则凌晨与学习端仍待试用。
- 备份 `planner-weekly-20261101-122835/app.db` 235966464字节、quick_check=ok；[分支CI41273256084](https://github.com/KB77GG/studytracker/actions/runs/41273256084)、[main CI41273366937](https://github.com/KB77GG/studytracker/actions/runs/41273366937)均success，test/account-provisioning/task-planner三个测试job通过；advisory lint为仓库存量failure，本轮12Python Ruff通过。[Deploy41273366947](https://github.com/KB77GG/studytracker/actions/runs/41273366947)一次成功。生产31d729fe/17SHA匹配、tracked clean、schema零差异，12:31:12 CST起active/NRestarts0/5002单worker gthread6，warning日志0；timer启用、下一次11月2日03:05。真实目录74来源/128完整阅读套题；内存算法40题/3任务/1套/零预览写入，公网weekly.js哈希一致。交接两文件后续单独同步，最终git状态：业务已commit/push任务分支及main/deploy；两交接随后独立 `[skip ci]` 同步，最终文档HEAD见git log，无业务脏文件；精确命令、发布范围与本机证据见 `CODEX_HANDOFF.md` 顶部。

## 2026-11-01 — 词汇多分册连续安排已部署

- task-planner-beta从1dee3d99 clean起步，11业务/测试/用法文件提交7e0b66be并推任务分支/main；词汇多选/搜索结果全选/数字顺序、起始册/词序、跨册按真实词数分配，旧单册/快照兼容，无新schema。113 planner+71旧回归+46前端测试通过、独立GO；Chrome合成7天210词/10任务及30天900词/42任务预览、保存确认取消、390px和搜索选中状态通过。
- 分支CI41266718073、main CI41266813671成功，三个测试job通过（advisory lint存量问题）；Deploy41266813371一次成功。生产7e0b66be/12SHA一致、10:51:18 CST起active/NRestarts0/5002单worker gthread6，warning日志0；schema与planner-vocabulary-20261101-104723备份零差异。原timer启用、下一次11月2日03:05。
- 只读真实词书验收：195分册、四级21册1099词，30天900词/47任务片段和跨册10+20准确；目录边界/匿名鉴权/公网JS SHA正常，无真实任务/词库/成绩写入，小程序未改未发布。代码已commit/push/deploy，规范交接随后独立[skip ci]同步；真实新安排凌晨与学生端仍待试用。详情/命令/本机截图见CODEX_HANDOFF顶部。

## 2026-10-31 — 整篇连续安排已部署

- task-planner-beta@891054ea clean起步，15业务/测试/用法文件提交3da2cad1并推任务分支/main：多教材按序听力整套/固定Part、阅读全部/固定Passage、精听模式与固定Part，沿用日期/星期配额；同日多项独立任务、上学习日全部有效提交门禁，无新schema。阅读/听力/精听别名重复与下线漏洞已补，旧快照哈希不改；98 planner+71旧回归+39前端及独立复审GO。
- Chrome合成学生完成Part1预览/保存/确认/详情/取消；整套/阅读/精听跨书预览、30天不足阻保存、390px布局通过；server已停，证据仅private/tmp。分支CI41177671648成功，Deploy41177784565一次成功；main CI41177784665成功，三个测试job通过（advisory lint延续存量问题）。生产3da2cad1/11SHA一致、14:44:24 CST起active/NRestarts0/单worker gthread6，warning日志0，schema与备份零差异。
- 备份planner-series-20261031-143841/app.db通过quick_check；原timer启用、下次11月1日03:05。匿名新API401、四类真实目录和公网JS SHA核对通过，无真实学生数据写入/新收费API/小程序改动。两份交接随后独立[skip ci]同步，代码已commit/push/deploy；真实凌晨与学生端待试用，详见CODEX_HANDOFF顶部。

## 2026-10-31 — 连续学习线与整套听力已部署

- 用户明确授权上线。task-planner-beta树从93681a57提交16文件业务4b992e79，分支CI41172481854成功后推main；main CI41172849083成功，三个测试job全过，advisory lint延续存量问题。两交接及用法发布记录随后独立[skip ci]同步，无待部署业务源码。
- Deploy41172849064首次CREATE新表遇数据库锁，原服务未重启；纯模型CLI `--init-schema` 成功，再重跑失败job成功。持锁来源未确定，未杀进程/改旧记录；备份planner-series-20261031-132940/app.db通过quick_check。只新增两表、旧表定义变化0、新表各0行，未创建真实学生任务/开关/消息。
- 生产4b992e79/10SHA一致、tracked clean、13:36:02 CST起active/NRestarts0/5002单worker gthread6，warning日志0；回环鉴权/静态资源和公网新JS校验通过；生产目录84整套听力/336Section。Timer仍启用、下次11月1日03:05，dry-run发布0。小程序未改/未发布；Mac锁屏下完整GUI与390px未验，需助教试用反馈。旧Desktop和其他树未改，详情见CODEX_HANDOFF及TASK_PLANNER_SERIES。

## 2026-10-31 — 连续学习线与整套听力本地增量

- 在task-planner-beta树93681a57上新增同学生多线、星期配额、7/30/自定义1–31天、题型/词汇自然顺序及整批预览保存确认取消；补全套听力/Section单日选择。仅新增两表，不改变旧Task/Entry结构，未完成前置只阻塞本线；不开学生开关、不发提醒、不接付费API。
- 72项planner Python+71项旧任务回归+31项Node通过，目标Ruff/Python3.10 AST/diff通过，独立审阅无P1/P2。合成预览首页可渲染；Mac锁屏/Chrome不可用、IAB点击无效果，新版GUI与移动布局待解锁后完成，不能沿用初版验收结论。
- 12 modified/5 untracked（含原两份未提交交接），全部仅本机，未commit/push/deploy。线上初版与timer本轮未操作，小程序未改/未发布；文件清单、精确命令和续接步骤见CODEX_HANDOFF顶部及TASK_PLANNER_SERIES.md。

## 2026-10-31 — 再次确认任务安排已部署

- 只读核对本树93681a57/开工clean、生产ae3f079d/tracked clean及服务active/running；定时器enabled/active/waiting，下一次11月1日03:05 CST，回环页面302/API401正常。既有业务已commit/push/deploy，本轮只更新两交接且仅本机未提交，无代码、生产数据或小程序改动；首轮真实凌晨执行仍待试用。

## 2026-10-31 — 网页重做已上线

- 用户授权后6功能/测试文件提交ae3f079d，接到并行f8319d9e主线，非强制推送任务分支与main；分支CI41168588721、main CI41168741418、Deploy41168741460成功。78前端、45重做再验、13内存历史回归与独立复审通过。
- 生产ae3f079d/4SHA一致、tracked clean/17原未跟踪，12:29:36 CST起active/NRestarts0；5002/单worker/gthread6保持，三页面回环200且有新代码，公网听力与JS200/哈希正确，warning日志无输出。无学生读写、schema新增或小程序变更，完整GUI/真机验收限制保留。
- 规范交接随后独立[skip ci]同步；旧桌面main6ded77d2原7/22脏内容仅更新两交接镜像，不作发布源。功能已commit/push/deploy，学生刷新网页可用，详见CODEX_HANDOFF本轮发布条目。

## 2026-10-31 — 任务安排试用版已上线

- 独立task-planner-beta树业务f8319d9e已commit/push main和任务分支，CI41168358998/41168421301及Deploy41168421279成功；46专项Python+71既有回归+17Node、Chrome合成全流程/390px、独立复审通过。新网页人工预选后定时布置，学生默认关闭、不发微信/新增付费API。
- 生产HEAD/7SHA匹配、12:24:45 CST active、5002/单worker/gthread6/NRestarts0；备份quick_check=ok，只增三表且0行，原表不变，公网鉴权正确。Timer enabled/active，下一次11月1日03:05；12:33手动空执行exit0，未创建真实任务。详见TASK_PLANNER_DEPLOYMENT.md/VALIDATION.md。
- 两交接与部署报告独立[skip ci]同步；并行重做上线后，文档接到1ddddbbb，最终生产ae3f079d/12:29:36 active、planner七SHA不变、API401/timer启用。旧Desktop脏树7/22及另一重做任务交接保留，小程序未改/未上传。下一步助教选少量学生配置试用、检查首次凌晨结果；全局暂停可停timer。

> 目的：更换 Codex 账号、任务或电脑后，AI agent / 人先读这里，30 秒接上进度。
> 约定：每个项目任务结束前先做交接审计；有实质进展或状态变化时**追加一条**（新条目放最上面），记“做了什么、现场状态、下一步、坑”，不记代码细节（看 git log/diff）。
> 注意：这里要记录 **git 之外的状态**（生产库操作、服务器上的手动步骤、外部服务状态），这些从 commit 历史里看不出来。

## 2026-10-27 — 自动学生/家长账号创建修复已上线

- 用户明确授权后，在 `codex/auto-student-parent-fix` 仅提交app/CI/新测试，rebase676569c6，业务2d0dbdb6先分支CI后main部署。新主线81项合成测试、Node/Ruff/语法/diff及独立复审通过；CI40503784820/40504015846与Deploy40504015784成功，新账号job成功，advisory存量Ruff保留。
- 生产HEAD/三SHA匹配、tracked clean，20:29:04 CST起active/NRestarts0，5002/单worker/gthread6，回环/公网login200、匿名家长401/创建GET405、warning日志0；只读核必要schema齐全。无真实账号测试/身份改绑、新迁移或小程序变更；原自动部署七迁移步骤保持。
- 验证和边界见 `docs/design/auto-student-parent-fix-20261027.md`；两交接及报告随后以[skip ci]同步，不重复部署。旧桌面main6ded77d2原7/22脏内容保留，只滚动交接；本业务已远端可得且上线，下一步正常观察。

## 2026-10-26 — 网页练习与家长结果后台已上线，小程序待重发

- 用户明确授权后，实施树仅8后台文件提交80f215b5，原子推送main/任务分支，CI40328912509/40328912836及Deploy40328912486成功；本次无新schema，原自动部署步骤保留。
- 本地172+31subtests/CI68、独立40+23、生产Python3.10内存20项全部通过；生产业务HEAD/5SHA一致，21:15:23 CST起active、NRestarts0、5002/单worker/gthread6、login200、warning journal0。真实库只读写作/专项各1条家长GET200、未绑定403、行SHA不变，无学生写入/通知。详见[部署报告](design/web-practice-parent-results-20261026/DEPLOYMENT.md)。
- 后台代码与本次交接/前端增量补丁已同步远端；固定小程序树d03a2749仍76 modified/35 untracked，本机11目标SHA不变、Node11/11，未commit源码或上传/提审/发布。用户仍需从固定miniprogram目录体验版/真机验证后发版；旧进行中未绑定打字页需刷新重开，旧精听验收限制不变。旧主树6ded77d2仍7/22，只更新两份交接。

## 2026-10-26 — 网页写作/题型任务提示与家长结果本机完成

- 只读核实生产aa394ef0已有写作/专项布置，未给学生发任务或通知。最新65f18596建立`web-practice-parent-results`干净实施树，补小程序网页指引契约、Task/PlanItem通用提交门禁、写作attempt归属及家长专属结果；历史缺绑定明确降级。
- 固定发布树只叠加10前端+1新测试，原101无关脏文件SHA不变（交接更新前）；实际Node185/185，末次标签修订11/11，官方WXML/WXSS通过。后台最终172 passed/31subtests，独立复审关闭备用PlanItem绕过。详见[验收记录](/Users/zhouxin/.codex/worktrees/web-practice-parent-results/studytracker/docs/design/web-practice-parent-results-20261026/README.md)。
- 三树交接已同步更新：实施树65f18596当前6 modified/6 untracked入口；固定d03a2749当前76/35，旧资料树6ded77d2仍7/22。全部仅本机，未commit/push/deploy或微信上传提审发布；无schema/生产库写入。下一步明确授权后先部署后台，再从固定小程序树完整编译/真机验收并由用户发版。

## 2026-10-25 — 模考成绩明细入口已上线

- 用户授权后，将独立 `codex/mock-exam-detail-entry` 的单模板修复提交为 `aa394ef09da2e1e84d71df71dc6b5439ee436857`，非强制原子推送 main/任务分支；原 Desktop 脏树不动。发布前 68 项轻量 unittest、拼写队列门禁及 diff check 通过，保留上轮模板 7 项/Node 3 项/桌面窄屏验收。
- 主线 CI40172013242、任务 CI40172013298、Deploy40172013321 均 success；advisory Ruff 仍报告仓库存量问题。生产 HEAD/模板 SHA 匹配，15:14:48 CST 起 active/running、5002/单worker/gthread/6线程、NRestarts0；公网/回环 login200，重启后 warning journal 空。
- 线上 50 行列表的“查看成绩明细”按钮已在首屏 525–565px，模考名称直链及后续逐题复盘点击通过；截图仅本机 `/tmp/studytracker-mock-detail.2vQipm/deployed-desktop.png`，不入 Git。两份交接以独立 `[skip ci]` 文档提交同步，无需再次部署；无小程序变更、无新增数据库迁移或手工学生数据操作。

## 2026-10-25 — 模考成绩入口被长列表推到底部，本地修复完成

- 从最新主线 `1de662f0` 建立独立 `mock-exam-detail-entry/studytracker`，分支 `codex/mock-exam-detail-entry`；旧 Desktop 脏树不动。线上 50 场列表使“成绩 / 复盘”按钮落到约 3570px，现有成绩与逐题解析正常可读。
- 只改模考列表模板：操作区取消自动顶部外边距，名称直接链接成绩列表，主按钮标为“查看成绩明细”。独立复审、Node 3 项、模板 Python 7 项、diff check 通过；Chrome 合成 50 场桌面按钮 525–565px 可见，窄屏名称直达与行切换导航通过。
- 用户浏览器已打开原先选中场次的逐题复盘。临时预览验证后停止，截图与脚本在 `/tmp/studytracker-mock-detail.2vQipm/`。未 commit/push/deploy；本次三个文件仅本机可见，小程序未改。下一步等待明确发布授权，发布前重新核对远端。

## 2026-10-24 — 数字听写后台已部署，真实音频验证完成，小程序待发布

- 用户确认后从干净发布树 `task-2/numeric-dictation-release@99dc19ad` 发布5后台运行文件+4测试文件，业务 `1cac6c0c` 原子推送main/任务分支；CI两项与Deploy40105560898成功。生产23:08:23 CST重启后active、NRestarts0、login200、warning/error0；备份/哈希见CODEX_HANDOFF和发布证据。
- 本地205+206subtests、生产3.10内存测试20项通过；生产2511条可建题，142旧过滤项全覆盖。真实7音频获取/解码/本机播放成功，离线转写吻合；6条新DashScope缓存+1条已有绑定录音，没有人工听感评价。无学生任务/作答写入；线上正常学生活动有3条其他词库新记录，冻结题目/答案未变。
- 小程序未发布，用户说代码在另一台电脑桌面，后天处理。自主复习attempt_id变量错误的根因/复现/一行修复、两页提示、便携patch和兼容回滚包已纳入 `docs/design/numeric-dictation-20261024/`；补丁不等于小程序已更新。下一步另一台电脑核脏状态、应用并测11项Node、手动微信发布/真机验收；别重推学生任务。交接以独立[skip ci]文档提交同步。

## 2026-10-23 — 词汇范围校验和老师端书末提醒已部署

- 用户授权上线后，从独立 `codex/vocabulary-load-error` rebase 最新主线，7 文件业务提交 `9ae4ed9a3a58838beded8850258b313f4be72e43` 已原子推送任务分支及 main；保留姓名筛选修复。老师布置到书末时提示换书/选复习范围，越界发布会显示实际最大词序号并阻止空任务生成。
- Python **118 passed / 10 subtests**、Node **16 passed**、CI 同款 unittest **68 passed**；spelling queue / 目标 Ruff / diff check 通过。主线 CI `39877445261`、任务 CI `39877445165`、Deploy `39877445234` 全 success；生产 08:20:12 CST 起 active/running、5002/单worker/gthread/6线程、NRestarts=0、error journal 空，六源码哈希与本机一致。
- 发布前私有 SQLite 备份 `/root/backups/studytracker/vocabulary-range-20261023-9ae4ed9a/app.db` 已验 quick_check。生产只读校验144–174拦截/121–143通过、真实任务页200并含书末提示，公网login200；原三任务/关联计划/已结算复习与备份逐字段一致，当前库quick_check=ok/FK0。未代答或改真实任务范围，无新增schema。
- 后端/网页已上线，交接以 `[skip ci]` 文档提交同步；正式小程序发布树本机仍缺失，3页文件和1客户端测试候选仅本机，未上传/提审/发布。原无效任务仍待教师指定有效范围；提醒发生在布置时，没有创建自动通知任务。详细命令、哈希、备份和验收边界见 CODEX_HANDOFF 顶部。

## 2026-10-23 — 词汇失效复核：连续三天沿用越界范围

- 生产只读确认：反馈对象 10 月 19 日完成词书末段 121–143，随后 20/21/22 日均布置 144–174、实际 0 词。重复的是无效范围；重复学习本身不会使编号累加。用户补图确认原书，但未指定有效范围，生产任务和复习记录未改。
- 生产已更新到别项修复 `fc07c1c`，词汇 end+1 与空队列逻辑仍旧，本任务修复仍仅在 `codex/vocabulary-load-error@e5f40bcc` 本地未提交；本轮只更新交接，无代码/测试变化，未 commit/push/deploy。正式小程序源码仍须另行找回后移植。

## 2026-10-22 — 词汇小组加载失败定位与本地修复

- 生产只读确认：词汇任务指定 144–174，而所选词书实际只有 1–143，导致队列连续 409；此前自主复习已结算，未丢失。老师端无界 end+1 建议与缺少范围校验共同允许了此类任务。未改生产任务、成绩、数据库或服务。
- 独立 `/Users/zhouxin/.codex/worktrees/vocabulary-load-error/studytracker`，`codex/vocabulary-load-error@e5f40bcc`：新增实际词库范围校验、书末续学提示；空队列返回可操作说明；主线客户端显示联系老师并修复按钮纵向拉长。旧脏主树保留。Python **90 passed / 10 subtests**、Node **11 passed**、学习页 JS/WXML/WXSS 编译与 diff check 通过；新代码 Ruff 通过，旧 group service 仅既有 I001。
- 全部仅本机未提交，未 push/deploy/上传。原任务正确书名/范围待用户回答；历史固定小程序发布树在本机缺失，不能从本主线候选直接全量上传，需要找到实际发布源码后移植并真机验证。精确变更清单、命令与边界见 `CODEX_HANDOFF.md` 顶部。

## 2026-10-22 — 任务姓名筛选跳屏修复已部署

- 独立工作树 `/Users/zhouxin/.codex/worktrees/task-name-filter/studytracker`、分支 `codex/task-name-filter`，基线 `e5f40bcc`。完成上轮中断的修复，移除输入停顿 350ms 自动整页跳转；姓名/搜索改为选候选、回车或查询按钮提交，保护中文组字；重置补清顶部搜索词，空状态提示检查日期和范围。
- 用户授权上线后，四文件业务提交 `fc07c1c7cd7844c9a245b8507812e7403276d97d` 已原子推送任务分支和 main。Node 13 项全通过，JS/Jinja 语法、部署 spelling queue 与 diff check 通过；CI `39760251182` / Deploy `39760251251` success。生产 18:04:29 CST 起 active/running、NRestarts=0，5002 / 单 worker / gthread / 6 threads，login 200、部署后 error journal 空；三源码生产哈希及公网 JS/CSS 均匹配。
- Chrome 输入停顿焦点和值保留、候选/查询返回 8 条、顶部搜索 Enter、重置全部条件均验证；原用户页已显示目标学生记录。真实 OS 中文候选窗及 Safari/移动端未测。没有业务数据/schema、小程序或旧主树脏内容变更；交接文档以独立 `[skip ci]` 提交同步，截图仅本机。后续正常使用观察，历史记录需按日期/周月年筛选。

## 2026-10-22 — ICP 备案页脚已提交推送并自动部署

- 已补全 `studytracker.xin` 的 **苏ICP备2025214908号-1** 与工信部链接，覆盖登录/课堂/学生入口及公共/后台基础模板。用户明确授权后，三模板提交 `5e7d3d675af318e18e5fd2b8e7d79a2d332adb13` 从独立 `codex/icp-footer` 非强制推送 main。
- CI `39750969543` / Deploy `39750969448` 均 success，生产 HEAD/三模板 SHA 与提交一致，tracked clean、17 个既有 untracked 保留；16:52:36 CST 起服务 active/running、NRestarts=0。三类本地渲染通过，部署后 5002 四入口和公开域名三入口全 200，备案号及链接正确，Chrome 实际跳转到工信部。
- 16:42 CST 先热更新的旧模板备份 `/root/backups/studytracker/icp-footer-20261022-164219/` 保留；正式部署后修复已纳入仓库。本交接及 CODEX_HANDOFF 以 `[skip ci]` 纯文档提交同步，无需再次部署。未改数据库/schema、小程序或旧主树脏内容；阿里云仍待到期自动复查，控制台期限 10 月 23 日 00:00，比短信 09:00 早。

## 2026-10-15 — 词汇“忘了”后端已部署；小程序待用户上传

- 已审业务 `3990007cd8ab36eb2eff918153c244487499b9d2` 从 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker` 非强制推送任务分支和 main，CI `38666056690`、Deploy `38666056649` success；生产 HEAD 相同、9 个源码 SHA 一致、tracked clean/原 17 untracked 保留，5002 单 worker/gthread/6 threads active，回环 302、未认证复习 GET 401、错误日志 0。
- 生产 `/root/apps/studytracker/app.db` 先在 7 秒维护窗备份至 `/root/backups/studytracker/vocabulary-forgot-20261015-14b665cd/app.db`（SHA `c8572b2f…d3e8997a`，私有权限/quick_check ok），再显式补四表五列。默认 `answer`、非空、NULL0，四迁移表原列、任务分数及学习/复习结算结果与备份逐行相等；无真实学生答题写入。备份仅在服务器，后续新写入后不可直接覆盖恢复。
- 后端专项 **173 passed / 2 subtests**，生产 Python3.10 合成兼容探针通过。完整证据、命令与回滚见 `docs/design/vocabulary-forgot-backend-deployment-20261015.md`。本树前端隔离审阅包及旧实施报告仍仅本机未跟踪；固定 `/Users/zhouxin/Desktop/studytracker-release/miniprogram` 的 11 路径补丁本机已合入，但本轮未上传/提审/发布。下一步由用户从固定目录手动上传并做真机/在线联调。

## 2026-10-14 — 词汇“忘了”11 路径前端补丁已本机合入固定发布树

- 固定 `/Users/zhouxin/Desktop/studytracker-release` 仍 `codex/miniprogram-release@d03a2749`、behind 49；合入前 75 modified/28 untracked 入口，合入后 75/30 入口（展开为 31 个未跟踪文件）。仅应用锁定 SHA 为 `b0e78d29…216d9b` 的 11 路径补丁并更新两份交接；快照 103 个既有脏文件中 93 个无关路径逐字保留，无额外脏路径，11 目标文件逐字等于隔离候选，反向补丁检查通过。来源 SHA 是合入前基线，不应重新生成补丁。
- 发布树 Node 组合 **49/49**，四个 JS `node --check`、两页官方 WXML、整包官方 WXSS 均通过。后端仍只在 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker` 的 `codex/vocabulary-forgot-button@14b665cd`，当前 13 modified/5 untracked 入口（展开为 51 文件），先前专项 173 passed/2 subtests；本次未重复后端回归。
- 两树仅本机可见，未 commit/push/deploy、未迁移或写生产库，小程序未上传/提审/发布；本轮未复核线上状态。下一步固定目录完整项目与真机联调；如要发布，先明确授权并备份/迁移/核验生产库、部署后端，再上传小程序。

## 2026-10-10 — 词汇“忘了”首版本机候选修复独立审阅问题

- 在 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker` 的本地 `codex/vocabulary-forgot-button@14b665cd` 完成两条后端链路的忘记作答、显式作答类型/兼容迁移、既有历史 API 与家长明细显示。首版不新建老师词汇逐题入口。固定 `/Users/zhouxin/Desktop/studytracker-release` 仍 `codex/miniprogram-release@d03a2749`、75 modified/28 untracked，未写入；脏旧主树未触碰。详见 `docs/design/vocabulary-forgot-button-implementation-review-20261010.md`。
- 独立首轮指出自主交错重放重复消耗预算、组末再次忘记插入同组相关题、迟到按钮/键盘事件及数量口径，均已修复；二轮又发现迟到输入/选项污染新题，四个定向用例修复前 0/4、修后 4/4。原协调对话再复现忘了保存成功与队列 GET 之间重复 POST、旧 GET 回退新题；原探针 exit 1，修后 exit 0，新增交错 5/5。隔离 SQLite Python **173 passed / 2 subtests passed**，自主交错探针 exit 0；前端学生新增 **35/35**、旧导航 **12/12**、两份旧脚本通过，组合 **49/49**。11 文件增量补丁 SHA-256 `b0e78d29593ab15c43bef76ab1a98609f6c1cf5d30d2e0c8219b9a7fdc216d9b`，对固定树只读 `git apply --check` 通过。完整项目/真机/在线联调未验。
- 本轮成果均未 commit/push/deploy，生产数据库/服务未写入或复核，小程序未上传/提审/发布。最新前端本机只读复审的旧队列探针、独立双 GET 乱序与失败重试均通过，无新本轮 P1/P2；完整微信项目、真机及在线联调仍待做。发布前必须备份真实生产库、显式迁移成功并核验四表五列；启动补列日志不能代替此检查。下一步由原对话最终核验，再决定按锁定 SHA 精确合入固定前端候选；发布与生产迁移需另有用户明确授权。

## 2026-09-17 — 题型专项跨日再次布置与历史记录已上线

- 业务提交 `675a34731d54410738a4499b0c55eaf349624d20` 已从 `/Users/zhouxin/.codex/worktrees/86d7/studytracker` 非强制原子推送任务分支与 main：旧未完成专项日期早于新目标日期时可直接再次布置，同日/倒序/无效日期仍阻断；新旧 Task/PlanItem/snapshot/attempt 独立，旧作答、成绩与计时不改。昨日卡恢复完整题组，自动选题只排除受保护历史，矩阵展示全部同组记录并信任服务端决策。
- 新增无 token 老师只读专项记录：未开始、只计时/进行中、已提交或已完成但缺逐题记录均可查看且不创建 attempt；普通任务行也有入口，已提交仍保留原逐题结果。状态综合 Task、提交时间和 PlanItem，客户端复训字段不能绕过服务端。
- 主任务回归 Python **129 passed / 7 subtests**、Node **46 passed**；最后一项 workflow 一致性调整后窄集 **23 passed**，目标 Ruff/compile/JS syntax/diff check 通过。独立首轮另有 Python **101+2**、旧链路 **31**、Node **59**；最终候选 Python **41 passed**、Node 矩阵 **4 passed**，Reading/Listening 独立路由和 5093 Chrome 的回填、历史、日期切换、新布置、草稿只读、截止显示、任务列表入口均通过，最终结论 **GO**。详细命令和六个运行时 SHA 见 `docs/QUESTION_TYPE_NEXT_DAY_REASSIGNMENT_EXECUTION.md`。
- 任务分支 CI `35234417214`、主线 CI `35234417432`、Deploy `35234417419` 均 success；test/拼写通过，lint 仍只报仓库既有 advisory。生产 main@675a3473、tracked 干净、既有 17 untracked 保留，14 个保护文件 SHA 一致；service 自 22:34:34 CST active、NRestarts0、5002/1 worker/gthread/6 threads，DB quick_check ok/FK0、warning journal 0。
- 独立生产只读验收 GO：Listening 12/12 解析依据片段、3/3 题组音频和 Reading 17/17 解析依据保持 200/read_only，GET 前后全部持久化字段不变；四类老师历史样本验证 staff 200/匿名拒绝/未提交无成绩、同日阻断/次日放行、完整矩阵/昨日 repeat/任务中心入口，Task/PlanItem/attempt 前后不变且未创建 attempt。没有用真实学生执行发布写入。小程序/微信/schema/题库/音频均未改；5092 继续运行，5093 已清理。最终交接由 `[skip ci]` 文档提交同步，不再部署。

## 2026-09-17 — 题型专项解析与听力片段已上线

- 业务提交 `f881ef436c04c88ac15e287296009f5db39cd4da` 已从独立任务树原子推送任务分支与 main。任务 CI `35202935845`、主线 CI `35202935884`、Deploy `35202935965` 均 success；test 与拼写队列门禁通过，advisory Ruff 仅列仓库既有旧脚本问题。
- 生产 `main@f881ef43`、tracked 干净、原 17 个未跟踪文件保留；服务自 17:03:02 CST 起 active、NRestarts=0、5002 / 1 worker / gthread / 6 threads，Python 3.10.12。DB 只读 quick-check ok / 外键 0，发布后应用错误 0；9 个运行时文件与候选 SHA 一致，C20 / C21 媒体未改且多版本契约选对。
- 独立旧任务只读验收确认 Listening 12 / 12 解析、依据、片段与 3 / 3 题组范围，Reading 17 / 17 解析 / 依据；两页 read-only 且 GET 前后冻结快照、hash、答案、成绩、提交时间、计时不变。公网目录 / Listening / Reading 和三份静态资源均正常；Chrome 控件、生产 C20 436.218776 秒媒体和 console 空通过。没有真实学生写入。
- 5092 用户预览已从旧 PID 42674 重启到最终模块 PID 45861，同一临时目录与三个稳定入口保留；C20 预览继续使用本机 `dialogue_current / 279.84` 正确契约。最终交接用 `[skip ci]` 纯文档提交同步，不重复部署。小程序 / 微信 WebView 不在范围且未改；Safari 未单独验证，主观听辨未做。

## 2026-09-17 — 题型专项用户预览运行中（仅浏览器刷题网页）

- 在不改动已独立终审 GO 的业务候选前提下，启动独立用户预览 `http://127.0.0.1:5092/preview`。三个无 token 稳定入口覆盖 Listening 训练、Listening 已提交复盘、Reading 已提交复盘；两个结果页均放入完全虚构的正确 / 错误 / 未作答混合示例。入口页 200，三个跳转均已跟随到最终 200；Chrome 再次确认 IELTS20 T1S1 Q2 显示 `roof` 完整原句 / 解析并可进入有界片段，真实媒体时长 279.84 秒。
- 预览目录为 `/var/folders/ly/2q45cg3x51zdj5g09p6p56gh0000gn/T/studytracker-user-preview-w25d9d1g`，含 `preview.py`、`preview.log`、`preview.pid`；原 PID 42674 已停止，发布后最终模块现为 PID 45861 / `127.0.0.1:5092`。它复用路由测试 fixture 与内存 SQLite，loopback Flask 只读发送 Desktop 音频；不碰生产 / 真实学生数据，执行树没有媒体软链接，临时 token 不写仓库。服务按用户要求继续运行；清理前须核对 PID 命令与绝对 `preview.py`、5092 监听一致，再只停止该进程和删除该精确临时目录，不能删除 Desktop 源媒体。
- 用户最终范围仅为浏览器刷题网页，并明确排除微信页面、小程序与微信内置 WebView；Safari 未单独验证。该预览创建时尚未 commit / push / deploy；现已完成网页部署，最终状态见本日志顶部，小程序始终未变化。

## 2026-09-17 — 发布前生产媒体差异闭环，独立复核通过

- 用户授权部署后，推送前只读发现生产 C20T1S1 为 436.218776 秒完整 Section，而本机 canonical 为 279.84 秒纯对话轨；直接沿单版本契约会在生产回退。生产 336 个 MP3 与本机全部可 probe；99 个整文件 hash 不同、39 个容器时长差超过 0.75 秒，但去容器比较 MP3 packet 后 99 / 99 内容一致。唯一实际音轨版本差异是 C20T1S1；生产完整轨与保留原轨 packet 相同。C21T3S1 只是 seek-index 重封装，音频 packet 与本机相同。
- 最小修复把覆盖清单升级为显式多版本契约：按实际 SHA + 大小选择 timeline basis / expected duration。C20 纯对话轨用 `sidecar_current`、生产完整轨用 `source_original`；C21 原容器 / 生产重封装都用 `sidecar_current`；未知版本继续回退。未改 MP3、题库、schema、配置或小程序。
- 新增生产实体只读 probe：C20 选中 `production_seek_indexed_original`，`roof` 两条依据为 107.285–121.925 秒；C21 选中 `production_seek_indexed`，`Northern Ferries` / `seven days a week` 不变。临时副本已删除。本任务 Python **55 passed / 2 subtests passed**、Node **46 passed**；独立五文件窄集 **56 passed / 2 subtests passed**，并在生产 Python 3.10 内存中以同 SHA 候选跑通 336 Section / 3,358 可用题 / 656 可用组、真实生产时长边界与 payload 不变。目标 Ruff / compile / syntax / JSON / diff check 通过，发布暂停当时已解除；随后完成的 commit / push / deploy 与在线验收见本日志顶部，5092 用户预览继续运行。

## 2026-09-17 — Web 题型专项解析与听力片段本机候选

- 在独立 worktree `/Users/zhouxin/.codex/worktrees/86d7/studytracker`、`codex/question-type-review-audio@df1463f9` 完成提交后授权复盘、Reading / Listening 解析与依据、Listening 训练题组范围、逐题有界播放、单音频互斥、当前媒体版本绑定和完整 Section 回退；旧 / 新任务均运行时派生，不改冻结 snapshot/hash/成绩，提交前与考试节奏不泄露复盘数据。
- 首轮独立审阅发现冻结题目与当前 sidecar 不同轴导致提示语错配，以及失效时间轴原文仍可 seek；已改为“冻结坐标选冻结证据行 → 文本语义对齐当前 sidecar”，并统一 transcript / 片段的媒体版本闸门。IELTS21 T3 Q1/Q2 已落到 `Northern Ferries` / `seven days a week`，IELTS20 T1S1 Q6 只落 `Baxter Bridge`；失效合约下原文不可点且只回退完整 Section。
- 第二轮独立复审确认上述两项、fallback 与 Reading 均通过，但抓到 IELTS20 T1S1 Q2 一条冻结长句被 sidecar 拆成两行后漏掉 `roof` 前半句。现一对多映射按词序列选择有新增覆盖的有序行，最终要求冻结整句 100% 覆盖；最终合成 probe 又封住长铺垫提前达标漏短答案，以及多条冻结 evidence 只映射部分的漏洞，缺任一词或整行都回退。Q2 当前 evidence 同时包含 `roof` 与 `need to book`，答案区间 66.84–81.48。
- 全库 84 文件 / 336 Section 时间轴全可用，3,358 / 3,360 题、656 / 658 题组可定位；逐题审计要求每条冻结重叠 evidence 在当前组合 evidence 中 100% 覆盖，未设样例白名单，两道真实历史异常题明确回退。浏览器验证 IELTS20 Q2 两条依据及真实重建轨 83.70 秒自动停；先前语义片段、失效回退、Davies 阅读依据和 console 均已独立复审通过。匿名证据在 `docs/evidence/question-type-review-audio-2026-09-17/`。
- 全仓 Python **756 passed / 72 subtests passed**，最终相关 Python **66 passed / 19 subtests passed**、Node **92 passed**，目标 Ruff / py_compile / JS syntax / diff check 全通过。详细根因、时间基准、命令、统计与未验证项见 `docs/QUESTION_TYPE_REVIEW_AUDIO_EXECUTION.md`。
- 独立终审另跑 Python **54 passed / 2 subtests passed**、Node **55 passed**，两个自建边界 probe、336 Section / 3,358 可用题的 100% 冻结词序覆盖、snapshot 不变、336 个真实 MP3 `ffprobe` 和逐题 / 题组实际时长边界全部通过。Chrome `roof` 64.160604→83.682981 秒自动停，duration 279.84，两条依据完整，console 空；结论 **GO**。
- 当前全部仅本机未提交 / 未跟踪，未 commit / push / deploy，未写生产或学生数据；受版本控制内容没有 MP3、题库、schema、生产配置或小程序改动。5091 合成服务与本轮四个临时媒体 symlink 已全部清理，桌面真实 `ielts20_test1_s1.mp3` 保持普通文件且哈希 `ec0bc0dc…dfa4`。Safari / 微信 WebView / 真机 / 主观听辨未验，下一步等待用户明确授权是否 commit / push / deploy。

## 2026-09-06 — Web 题型专项全库审计与三页收敛已上线

- 在干净独立 worktree `/Users/zhouxin/.codex/worktrees/87b6/studytracker`、`codex/question-type-web-refinement@dbf781e5` 完成可达 558 文件 / 11,969 题审计；新增单命令 scanner。修复结构 HTML 外露、完整 placeholder completion 被错分 matching、缺 marker 无控件三项共因；题库原文不改，审阅发现的无依据题文修改已精确恢复并重拍 Reading 截图。
- 目录首屏改为紧凑筛选 + 固定选择 CTA；Listening 改为紧凑头部 / 播放器和唯一底栏；Reading 改为可拖拽 / 键盘 38%–62% 双栏、独立滚动、全题号跨 Passage 精确聚焦。复盘只读、直达 Passage 编号、手动 focus 竞态均有回归。
- 最终 PracticeTable 独立脚本通过；独立终审 Node **46 / 46**、Python **58 passed / 169 warnings / 10 subtests passed**，CI 同款 unittest 68、spelling queue、目标 Ruff、scanner 和 diff check 通过，结论 GO。应用内浏览器在 1440×1000、1366×768、1024×768 覆盖目录、全控件类型、音频、语义 table、分栏、草稿恢复、提交 / 只读复盘；`design-qa.md` 为 passed，证据在 `docs/design/question-type-web-execution-20260905/`。
- 业务提交 `b3fceb11` 已原子推送任务分支与 main。任务 CI `34000980578`、主线 CI `34000980567`、Deploy `34000980581` 顶层均 success；CI test job 通过，advisory lint 仍仅报全仓存量问题，本任务目标 Ruff 通过。生产 HEAD b3fceb11、tracked 干净、原 17 个 untracked 保留；service 自 08:20:02 CST active，5002 / 1 worker / gthread / 6 threads / NRestarts=0，DB quick_check=ok / 外键 0、启动后日志无错误。本条最终状态使用 `[skip ci]` 纯文档提交同步，不重复部署。
- 公网目录、Reading 两路、Listening 两路均 200，三个变动静态文件与本机 / 服务器 SHA-256 一致且 no-cache。生产 Chrome 只读确认语义 table 五控件、Listening 十题唯一提交、目录固定 CTA、旧机经缺 marker fallback 十输入；未输入 / 提交 / 播放或写学生数据。后端已上线，小程序无改动且未上传 / 提审 / 发布；本地预览继续保留。下一步观察真实学生，Safari / 微信 WebView / 真机仍待实测。

## 2026-09-05 — 次日 03:00 截止后端已部署，小程序待用户上传

- 用户确认先后端后小程序。发布前核对服务器为 Python 3.10.12，修复候选 `datetime.UTC` 导入不兼容，恢复无日期旧词汇任务的完成只读检查；生产解释器内存验证四个边界断言通过，91 项后端聚焦与首页 Node 3 项通过，Ruff/diff check 通过。
- 业务 `ea56d107` 已推送任务分支及 main，CI `33933078048`/`33933078074`、Deploy `33933078068` 全部 success。生产 HEAD ea56d107、tracked 干净，service 自 08:28:51 CST active，5002 / 1 worker / 6 threads / NRestarts=0；已部署日期模块边界断言通过，HTTP 302/200/401 符合预期，DB quick_check=ok、外键错误0、warning journal 空。
- 用户明确次日03:00前均可新开始和提交，不要求午夜前开始；具体日期只是举例。固定 release 目录首页哈希与业务提交一致，其他本机候选保留，小程序本轮未上传/提审/发布。最终交接以 skip-ci 文档提交同步；下一步用户上传体验版后真机验收。

## 2026-09-05 — 次日 03:00 截止本地候选完成，等待发布授权

- 在干净分支 `/Users/zhouxin/.codex/worktrees/task-cutoff-3am/studytracker`（`codex/task-cutoff-3am@ac863d36`）把任务可操作窗改为归属日 00:00 至次日 03:00；跨午夜仍归原日期并保留真实提交时间，03:00 起只读。词汇自主复习与计时共用同一闸门，首答/后续作答审计、staff 例外、申诉/报错不变；三条任务通知同步改为次日 03:00。
- 固定上传候选 `/Users/zhouxin/Desktop/studytracker-release/miniprogram` 只叠加首页三文件和一份 Node 回归：首页常驻截止提示，00:00–03:00 可点击进入昨日未完成任务。候选 Node 58/58、no-undef、JS/JSON、官方 WXML/WXSS 均通过；开发者工具实际 projectpath 正确，普通编译 0 errors / 0 warnings，未点上传。
- 后端组合 228 passed，补通知后目标 109 passed；最终全仓为 720 passed、仅 2 个长期缺 MP3 404。当前所有内容仅本机可见，未 commit/push/deploy，未写生产数据，未上传/提审/发布。下一步必须先部署后端，再从固定 release 目录上传并做 00:00–03:00/03:00 边界真机验收。

## 2026-09-04 IELTS 同日错题重做回归热修已上线

- 日期闸门曾把自动判分后的 Cambridge Listening / Reading 任务直接锁成只读，误伤原有同日错题重做；既有数据库其实会保留不可变首答和后续每次答卷。现仅对“任务绑定了可留痕 Reading，或 Cambridge Listening，且仍是所属日”的完成任务开放重做；次日、普通任务、无日期任务和听力机经仍锁定，staff、历史申诉 / 内容报错及午夜截时规则不变。客户端遇到跨日 403 会结束 loading、转只读并恢复已保存结果。
- 规则 / 计时 / 申诉 / staff / 历史 / 尝试记录聚焦回归 **75 passed / 5 subtests**，新增客户端 **4 passed**；全仓 Python **714 passed / 3 个既有基线失败 / 72 subtests**，全仓 Node **99 passed / 2 个既有 fixture 基线失败**。新增测试 Ruff、Python / JS 语法与 diff check 通过；两个误生成的重复 Luna 侧边任务均已停止归档，最终差异由主任务复审。
- 业务提交 `67a0fded` 已推任务分支与 `main`；主线 CI `33888547000`、任务分支 CI `33888547208`、Deploy `33888547001` 均 success。生产 HEAD `67a0fded`、tracked 干净，service 自 23:17:13 CST active、`NRestarts=0`，5002 / 1 worker / gthread / 6 threads；DB `quick_check=ok`、外键 0，部署后应用错误 0。无 schema、生产业务或学生数据写入。
- 正确上传候选仍为 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`；本轮四个页面文件与提交版本哈希一致，release 全 JS 语法与客户端行为测试通过。开发者工具已打开该 projectpath 并普通编译，调试错误 / 问题均为 0；本轮未点击上传、提审或发布。下一步由用户从当前窗口上传后真机验收，再决定发布。

## 2026-09-04 “今日复习”跨日旧会话提交卡住热修已上线

- 生产只读定位到日切换状态错误：当天入口恢复了前一日未结算的 active 冻结队列，但答案写入又被任务日期闸门 403 拒绝，导致客户端持续等待；今天没有新答案落库，旧答题记录完整。只读扫描发现 6 个账号存在不同日期的 stale active 会话，生产服务本身 active、无重启或崩溃。
- 在 `/Users/zhouxin/.codex/worktrees/vocabulary-review-stale-session/studytracker`、`codex/fix-stale-vocabulary-review@9f5c0c22` 实现惰性跨日过期：保留旧 item / attempt / mastery，旧会话不结算、不补做、不滚到今天；只恢复当天 active，并为当天重新领取到期批次。所有答案 / 纠错 / 结算先校验 session 自身日期，无来源任务的旧 Home 会话也不能跨日写。Luna 初审发现并发 stale flush 可能把 SQLite 写锁泄漏成 500，现已转为可重试 409 并由路由回滚。
- 四文件聚焦回归 **76 passed**，自主复习文件 **28 passed**；真实 HTTP 回归覆盖新 session 当天 answer 200、旧 answer / correction / settle 403 和锁竞争 409；全仓 Python **702 passed / 3 个既有基线失败 / 72 subtests**，全仓 Node **95 passed / 2 个既有 fixture 基线失败**；Ruff、Python 编译、diff check 通过。Luna 复审 **GO、无剩余 P0/P1/P2**。
- 业务提交 `b58566f1` 已推任务分支与 `main`；主线 CI `33881848059`、任务分支 CI `33881848139`、Deploy `33881847763` 均 success。生产 HEAD `b58566f1`、tracked 干净，service 自 22:07:22 CST active、`NRestarts=0`，5002 / 1 worker / gthread / 6 threads；DB `quick_check=ok`、外键 0，部署后 warning 为空。只读聚合仍有 6 个 stale active，未批量改库或代学生领取；学生关闭旧页再进入时惰性修复。小程序未改、未上传 / 提审 / 发布。

## 2026-09-04 写作任务布置 + `/tasks` 性能优化已上线

- 写作 40 道真题 / 27 个母题已接入助教任务抽屉、重复 / 昨日复用 / 批量布置、学生网页直达与完成回写；任务列表改为 SQL 筛选 + 10 / 25 / 50 服务端分页，精听句段改为 staff-only 按需 API，听力目录做进程缓存，材料题数 N+1 合并为分组查询。
- 400 条任务 Chrome 隔离实测 470ms、10 行、2,408 nodes、563,352 HTML characters；相对生产诊断的 383 行 / 23,242 nodes / 约 4.34M characters，DOM / HTML 分别约减 90% / 87%。搜索与 URL 状态、分页、现有视觉、写作入口均通过。
- 定向 pytest 53 passed / 4 subtests，Node 6 passed，CI 同款 68 passed；排除 1 个既有时区边界测试和缺 MP3 文件后全仓 pytest 697 passed / 72 subtests。原始全仓 3 个失败、全 Node 2 个失败均在本轮未改链路；语法、Ruff、diff check 通过。
- 业务提交 `be84b20f` 已推任务分支与 `main`；CI `33861834422`、Deploy `33861834460` success。生产 HEAD 正确，service active、NRestarts=0、5002 / 1 worker / gthread / 6 threads，DB quick_check=ok / 外键 0，部署后 warning 为空。鉴权生产 `/tasks` 冷 / 热 TTFB 为 1.310s / 0.446s / 0.292s，压缩响应 842,241 → 124,677 bytes（-85.2%），默认 10 行；10 / 25 分页、40 + 27 写作目录与 29 句按需 API 均通过。锁屏阻止了生产 Chrome 点击验收，本地 Chrome 已通过；未写生产 / 学生数据，无 schema / 题库 / 小程序改动。

## 2026-09-04 生产后台任务页卡顿只读诊断

- 登录态实测 `/tasks` 刷新约 2499ms，而材料库 / 词汇审核约 586 / 652ms；问题集中在任务页。周视图虽只展示 10 行，实际把 383 条任务、约 4.34M characters HTML、23,242 个 DOM 节点一次性送到浏览器，Nginx 压缩后仍约 842KB。
- 任务页还会在每次 GET 同步解析 337 份听力 JSON，并内嵌 15,765 个句段；该 JSON 单项约 1.93M characters。服务器当前 active、无重启 / timeout / OOM，数据库 quick_check=ok；同步刷新 CPU 短时峰值约 39% 但未饱和，因此主因是“全量任务 DOM + 全量句段内嵌”，低内存无 Swap 只是额外抖动风险。
- 本轮仅只读诊断，未改代码 / 数据 / 服务，未 commit / push / deploy。建议下一步做服务端分页、资源 / 句段按需 API 加载、资源目录缓存与 N+1 清理，再以生产前后体积和耗时对照验收。

## 2026-09-04 写作练习接入统一任务布置（仅本机）

- 在 `/Users/zhouxin/Desktop/studytracker-writing-mother-topics`、`codex/writing-task-assignment@92bc4441` 把写作接入 `/tasks`：助教 / 教师可搜索并选择 40 道具体真题或 27 个大作文母题，自动带出标题、说明、默认用时，并沿用重复检查、昨日复用、批量发布和 PlanItem 绑定。新增 staff-only 写作目录 API，提交时由服务端校验资源并冻结快照。
- 学生网页今日任务与练习 feed 均获得直达链接；真题完成打字后自动回写任务，母题页可确认完成学习。完成接口校验登录学生、资源、日期和任务归属；无 schema / 题库 / 小程序改动。任务选择器按 Sage Path 既有视觉补充搜索、空态、选中反馈、44px 点击区、焦点和响应式布局。
- 定向 Python **51 passed / 4 subtests**，Node **6 passed**，Python / JS 语法、渲染后 `/tasks` 内联脚本和 diff check 通过；本地 Chrome 验证搜索、筛选、选择和临时内存库发布，临时服务已关闭。当前全部改动未 commit / push / deploy，生产仍为写作母题业务版本 `6eafb2ad`，未写生产或学生数据；小程序未改、未上传 / 提审 / 发布。下一步待用户授权后提交、推送、部署，并用真实助教 / 学生网页账号做端到端验收。

## 2026-09-04 IELTS 大作文母题库已上线

- 在 `/Users/zhouxin/Desktop/studytracker-writing-mother-topics`、`codex/writing-mother-topics` 完成 27 个 Task 2 母题目录与详情，覆盖 252 道用户提供题干；每题含代表题三档范文、4 条五步逻辑链、8 组表达、误区 / 审题 / 迁移训练。现有 30 道大作文与母题双向回链，10 道小作文和打字记录链路不变。
- 延续 Sage Path 现有工作区和品牌色完成目录 / 详情 / 响应式 UI；整合最新主线后本地写作 / 工作区回归 **14 passed / 8 subtests**，JSON、Python / JS 语法和 diff check 通过，桌面与窄屏预览已检查。
- 业务提交 `6eafb2ad` 已原子推送任务分支与 `main`；CI `33824034205`、部署 `33824034233` 均 success。生产 HEAD `6eafb2ad`、tracked 干净，服务 active、`NRestarts=0`、5002 / 1 worker / gthread / 6 threads，SQLite `quick_check=ok` / 外键 0，部署日志无应用错误。公网四个写作入口均 200，27 卡 / 三档范文 / 4 逻辑链 / 28 道 T01 题干 / NO.018 双向链接和打字入口均已核对，静态资产哈希一致。
- 无数据库 / schema / 小程序 / 生产业务数据改动；小程序未上传、提审或发布。本条以 `[skip ci]` 文档提交同步，生产无需二次部署。下一步由用户直接体验并指出需继续细化的母题内容。

## 2026-09-04 学生任务所属日期严格开放闸门（后端已上线，小程序待上传）

- 在独立工作树 `/Users/zhouxin/.codex/worktrees/task-date-gate/studytracker` 的 `codex/task-date-gate` 完成共享 Asia/Shanghai 日期闸门；业务提交 `5c0521ff` 已原子推送任务分支与 `main`。当天可写、未来“尚未开放”、真正未提交的历史任务“未完成·已截止”、已提交待批改任务保持“已提交，待批改”且历史只读、历史完成保留“已完成”但只读；统一 403 机器码/中文消息，教师侧不受影响。同日仍保留既有撤回/继续流程。任务首页、详情和复习中心均保留提交态标签；API 的 expired availability 字段仅表达“已截止”这一日期事实，所有用户可见展示改为优先 workflow status。历史人工答案申诉和题库内容报错不受日期闸门限制，原权限校验保留。
- 接入网页与小程序的任务列表/详情、普通网页听力/阅读旧链接、计时、答案、保存、提交、完成、上传、录音和专项服务入口；读接口不再为未来/过期任务创建新队列、token 或进度，普通网页旧链接也会得到服务端只读上下文并锁定重置/提交。历史完成任务从小程序首页进入通用详情查看成绩/反馈，未来和过期任务统一进入只读详情。新增状态来源与北京午夜边界回归；三条计时链路都允许仅对本人已打开的过期 session 收尾到所属日午夜，23:59:50→00:00:05 计 10 秒且重复 stop 幂等；未来/非本人仍拒绝。为保持测试语义，旧固定日期服务测试已改为日期感知，跨日继续写/结算断言改为 `task_expired`。
- 验证：全量 Python **687 passed / 2 failed / 72 subtests**，两项失败均为当前独立工作树缺少既有 `ielts10_test1_s1.mp3` 夹具（桌面主工作树的未跟踪音频未复制）；发布前最终聚焦集合（日期闸门/计时/展示契约/申诉回归及相关旧测试）**200 passed / 3 subtests**；rollout cutoff 未放宽，历史 strict task 403；Python 编译、JS 语法和 `git diff --check` 通过。
- GitHub CI `33817598499`、部署 `33817598491` 均 success。生产业务 HEAD `5c0521ff`、tracked 干净，service active/running、`NRestarts=0`，5002 / 1 worker / gthread / 6 threads 正常；回环根路由 302，SQLite `quick_check=ok`、外键 0，部署后应用错误计数 0。未写生产数据库或学生业务数据。
- 微信开发者工具已打开并普通编译正确目录 `/Users/zhouxin/.codex/worktrees/task-date-gate/studytracker/miniprogram`；未点击上传，故小程序未上传、提审或发布。工具自动改写的两个项目配置差异已撤回。下一步由用户在当前窗口手动上传/提审/发布，并在真机复核主要任务类型和跨日只读体验。

## 2026-09-02 网页听力表单题干重复审计与共享多空题干修复（已上线）

- 确认根因在共用 `PracticeRenderers.renderForm()`：完整 `question.title` 与纸面 `collect` 左列前缀同时输出，导致 IELTS 18 T1 S1 Q4/Q5 末尾重复，Q8 `Goes to the` 错放在 Q9 前。修复改为按共享 `visualCells` 的精确 cell index 处理 `staticFacts`、`beforeFacts` 和 `context`；仅 fallback context 与命中 index 相交时释放，正常 context 只移除命中的 cell，题库、答案、判分、数据库和提交链路未改。
- 38 个 Listening 多空题组的每个 `question.title` 还复制完整共享题干，旧单空模板逐题渲染后只保留第一个 blank。新增通用共享题干聚类与 target cell 分段：每组共享题干只输出一次，placeholder 顺序对应每题 control、anchor、review/answer extra，覆盖 same/distinct/mixed source cell；Reading form 不触发，未改题库 JSON。
- 回归覆盖 IELTS 13 T3 S4 Q38–40、IELTS 5 T1 S4 Q36–40、IELTS 8 T1 S4 Q38–40、IELTS 18 T1 S4 Q33–34；全量不变量为 Listening **38 / 31 / 100**（clusters / sections / questions），Reading **0**。
- 扩展到全部 Listening 题型的重复标题审计覆盖 84 份数据 / 336 Sections / 658 groups / 3,360 questions：43 组连续同标题中，38 组为已处理的多空共享题干；其余 4 组是不同 source row 的合法单空短模板、1 组是 type-3 表格中不同活动行的合法 `in the [blank]`。跨 group 重复为 0，Section 末尾 7 组连续同标题全部已纳入共享题干修复，本缺陷范围无未覆盖篇目。
- 追加修复同一 `contextIndex` 被多个字段重复输出的问题：最终独立 source-vs-rendered normalized audit 有 **30 个 excess 文本项 / 25 个表单组**，均为 source=1、rendered=2/3；现在按 source cell index 的 emitted/used 去重，保留同文案不同 index，完整 audit excess 为 **0**。新增 repeated-context synthetic 回归，并保留前两类重复与 shared stem 回归。
- 完整性审阅发现带尾随值的粗体 cell（如 `[[LABEL:Andrea]] Brown`、`[[LABEL:home]] 796431`）被误认作 preceding label；现仅纯 LABEL cell 可作 label 候选，三处真实 trailing-value 回归均保留值且无错误题目前缀。
- 纯 label 判定允许装饰性 bullet/dash：JFDR6 Test 2 S4 G1 的 `• [[LABEL:Methodology:]]` 恢复为 Q32 前的 Methodology section，Q31 的 The study heading 与 Q32/Q33 归属正确；IELTS10 T1/T4、IELTS16 T4、IELTS6 T3、IELTS7 T1、JFDR6 T2 六个 labelChanged group 的顺序/静态值已审计无丢失。
- 共享 cluster 的冒号结尾 direct/group label 现按精确 `labelIndex` 消费并跨相邻 cluster 去重；IELTS 6 Test 4 S1 G1 的 Q7–8、Q9–10 共用题干前保留一次 `Location:`，Q7→Q8→Q9→Q10 四个 control 各一次。全量 38 个 shared cluster source-label 扫描无源有页面为 0。
- 旧渲染器全量对 Cambridge Listening / Reading type-5 forms 的实际 standalone 重复为 **9**，新渲染为 **0**；IELTS 18 顺序与 Q8 完整题干、Maple syrup 两条合法 bullet、IELTS 5 T4 `Problems: been affected by` 均有回归断言。Jijing 独立模板链路 345 parts / 675 groups 审计，structured collect 与 item title overlap **0**。
- 验证：Node 全量 **97 passed**；使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python` 独立复跑相关 Python `unittest` **21 passed**；`git diff --check` 通过。独立旧版↔候选审计覆盖 195 个 form group / 1,476 个控件；70 个变化表单均归入共享题干、精确前缀去重、label 纠正、静态/context excess 去重或同源 label 单次输出，未解释变化 0，旧版可见非答题源文本丢失 0。旧 9 个 standalone 重复均消失；第三类 source-vs-rendered excess audit 为 0；两个 synthetic 反例、四个指定 shared stem 样例、repeated-context、三处 trailing-value 回归、JFDR6 decorated-label 回归、IELTS 6 `Location:` 相邻 shared cluster 回归、38 个 source-label 保留扫描、全库不变量和普通字段与 shared cluster 之间无数组分隔符回归也通过。初版及中间版的全组文本过滤、context 清空、尾随值丢失、decorated label 错归属与 shared label 缺失均被审阅拦截；当前实现按精确 cell-index 处理重复、共享题干和 direct/group label。
- 业务提交 `7ab2c510` 已原子推送任务分支与 `main`；CI `33646017816`、部署 `33646017805` 均 success。生产 HEAD `7ab2c510`、tracked 干净、服务 active/running、`NRestarts=0`，5002 / 1 worker / gthread / 6 threads 正常；SQLite `quick_check=ok`、外键 0，部署日志无应用错误。公网脚本与本机 / 服务器哈希一致；Chrome 已验证 IELTS 18 T1 S1 尾部重复为 0，以及四个指定 shared stem、10/10 输入框、题号 anchor 和完整性样例全部正确。本轮未写生产业务 / 学生数据，无 schema / 题库 JSON / 小程序改动；小程序未上传、提审或发布。下一步只需学生刷新旧标签页复核。

## 2026-09-02 网页听力复盘音频定位回归已上线

- 学生反馈不是时间戳数据缺失：剑 20 Test 4 Q1–Q10 均有有效 `start`，生产 `seekTo()`、原文/精听定位也仍在。问题由 `a31ac484` 复盘重构引入：练习态首次渲染时 `answerTools()` 因能力 guard 不生成旧“定位 mm:ss”入口，进入复盘后又不重渲；新错题卡和底部题号只展开/滚动，不调用 `seekTo()`，所以点击后音频仍在 `0:00`。
- 现已把所有题型的显式时间戳、错题摘要、底部题号、当前题解析、题面和复盘卡接入同一题目 ID/题号 → Section/start 定位链；首次复盘加载不自动播放，缺失 start 不误跳 0，文本选中和控件操作不误触。84 份 Listening JSON 的 3,360 题均有有效 start。
- Node **84 passed**；定向 Python **23 passed / 8 subtests**；全仓 Python **660 passed / 72 subtests / 2 个既有缺 MP3 夹具失败**；diff check 通过。本地真实浏览器验证 Q7 `≈240.8s`、Q3 `≈127.75s`、跨 Section Q17 `≈349.3s`、题面/复盘卡/显式按钮和 `390×844` 全通过，原文同步、40/40 定位入口与 console `[]` 均通过；临时数据库/音频链接/服务已清理。
- 业务提交 `09a26d60` 已原子推送任务分支与 `main`；CI `33613290896`、部署 `33613290696` 均 success。生产 HEAD `09a26d60`、tracked 干净、服务 active、`NRestarts=0`、5002 / 1 worker / gthread / 6 threads；SQLite `quick_check=ok`、外键 0，部署后无应用错误。公网剑 20 T4S1 已包含 10/10 正确时间入口与新点击链，console `[]`；未在生产提交答案或写业务/学生数据。无 schema/题库/小程序改动，小程序未发布；下一步请学生刷新旧标签后复核实际错题。

## 2026-09-02 网页刷题移动端高亮 / 复盘保留修复已上线

- 确认学生手机反馈对应真实生产风险：线上脚本只在 `touchend` 后单次读 Selection，无法可靠覆盖 iOS / WKWebView 晚到或短暂折叠的长按选区。候选改为监听 `selectionchange`、缓存有效范围、多时点重试，显式开放 iOS 文本选择，并提供不被系统菜单遮挡的底部高亮操作条；移动滚动、touchend 与合成 click 竞态也已处理。
- 同时修复复盘 UI 改变高亮文本指纹导致画面高亮被拆除；Reading / Listening 动态判分区域不再参与指纹。题型专项学生结果页恢复完整原题、只读答案与稳定无 token 高亮路径，提交统一跳到结果页；Reading 机经历史链接保持原路径，复盘 / 刷新可以继续使用既有浏览器高亮。
- JS syntax、diff check 通过；Node **79 passed**（含只读结果页 DOM VM **4/4**），高亮 / 专项 / 历史定向 Python **38 passed**。全仓 Python **611 tests / 2 failures**，仅仓库既有静态音频夹具缺失的 404。隔离 DOM 覆盖选区晚到 280ms、短暂折叠、touch 单次应用与刷新恢复；本地 390×844 Listening / Reading / 听力机经均能显示工具条，前两类点击高亮并刷新后仍在；两路独立审阅均为 GO。
- 业务提交 `6335485b` 已原子推送任务分支与 `main`；CI `33609634597`、部署 `33609634380` 均 success。生产 HEAD `6335485b`、tracked 干净、服务 active、`NRestarts=0`，5002 / 1 worker / gthread / 6 threads，部署后无应用错误；SQLite `quick_check=ok`、外键 0。公网高亮脚本哈希与本机 / 服务器一致，四类公开 IELTS 刷题样例均 200 且带高亮根与脚本。
- 准确覆盖为 Listening / Reading 整套、听力 / Reading 机经、复用模板的雅思模考 Listening / Reading，以及题型专项；TOEFL、精听播放器、写作、入学测试和合并模考总复盘从未接入该高亮器，不可宣称全站任意页均支持。生产浏览器交互因控制连接超时未完成，真 iPhone Safari / 微信原生长按仍须学生刷新后验证。本轮无 schema / 数据 / 小程序改动或生产业务数据写入；既有 `artifacts/` 仍未跟踪。

## 2026-09-02 `/tasks` 现场修复已上线

- 在唯一发布工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite` 合并完成昨日任务独立滚动、显式管理 / 删除、学生中文姓名 / 拼音筛选候选三项现场修复；桌面脏旧工作树未触碰，`artifacts/` 只作本机 QA 证据且不会提交。
- 删除链路已加固为 staff-only 的安全软取消：网页 / 小程序共用服务，仅允许取消无任何学习 / 计时 / 提交 / 批改 / 外键历史的 pending 误布置任务；共享 PlanItem、审计与 409 冲突均覆盖。独立 `cancelled_at` tombstone 防止迟到进度写把任务复活，启动时 additive 增列 / 建索引。
- 发布前验证：定向 Python **52 passed**，全仓（忽略既有缺失音频资产测试）**655 passed + 72 subtests**，Node **9 passed**，CI 同款 unittest **68 passed**，拼写队列、Python / JS syntax、diff check 通过；两路独立删除 / 安全审阅均为 GO，双连接迟到写竞态复现也通过。生产只读预检 `quick_check=ok`、外键 0、共享 PlanItem 11 组。
- 昨日任务 1280×868 视觉对照已通过；学生候选因浏览器控制超时缺少新的 390×844 截图，`design-qa.md` 仍如实为 blocked，用户明确接受该证据缺口后授权发布。
- 业务提交 `5f9fedc2` 已推任务分支与 `main`；CI `33592609749`、任务分支 CI `33592601082`、部署 `33592609800` 均 success。生产 HEAD `5f9fedc2`、tracked 干净、服务 active、5002 / 1 worker / gthread / 6 threads、`NRestarts=0`；部署后 journal 无应用错误。SQLite `quick_check=ok`、外键 0，`cancelled_at` 列与索引已生效、取消行 0；未写生产业务 / 学生数据。内外 `/tasks` 未登录 302，任务 CSS / JS 哈希一致。小程序客户端未上传 / 提审 / 发布。

## 2026-09-02 `/tasks` 学生姓名 / 拼音筛选候选（仅本机）

- 修复主任务筛选“输入姓氏后只过滤行、不出现学生下拉”的断点：复用已有学生姓名 / 拼音搜索数据，新增可访问 combobox/listbox、最多 12 个候选、无匹配空态、触摸与完整键盘操作；点选填写完整姓名并立即筛选。输入拼音也会同步过滤任务行，历史未建档任务保留中文包含匹配。
- 移动候选使用 `32dvh` 高度上限、独立滚动和 44px 触摸项，保持方向 2 既有 Sage / 象牙视觉。临时加入两名“辛”姓合成学生和两条任务完成登录态路由 / 拼音合同检查，固定 ID 数据已精确清理，SQLite `quick_check=ok`。
- Node **7 passed**、Python **12 passed**、JS syntax / diff check 通过。内置预览无可控会话，Chrome 可列出本地任务页但无法接管 / 截图，故根 `design-qa.md` 最新结果为 blocked，待 `390×844` 补拍“辛”与 `xin` 展开态后完成同图比较。5088 合成数据预览运行中；本轮及上一批昨日任务 / 删除改动均未 commit、push、deploy，生产和小程序未触碰。

## 2026-09-02 `/tasks` 昨日任务滚动与删除入口修复（仅本机）

- 在 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`、`codex/admin-option2-full-suite@852f4d82` 修复两个现场断点：昨日任务 panel 不再被 flex shrink + overflow hidden 裁切，列表成为独立可聚焦滚动区；每条昨日任务新增“管理 / 删除”，可准确过滤 / 翻页 / 选中主列表任务，右侧检查器在折叠区外显示危险态删除按钮。
- 删除仍复用既有权限 API 和不可恢复确认；新增请求失败恢复、中文无权限提示、成功后列表 / 昨日快照 / 计数 / 检查器同步，并从“更多操作”移除重复编辑 / 删除克隆。未改后端合同、题库、判分或生产数据。
- Chrome `1280×868` 合成数据验收：6 条昨日任务 list `278/476px`、`overflow-y:auto`，键盘滚动 `scrollTop 0→168`；drawer body `658/828px`，无横向溢出；6 个“管理 / 删除”均可见，首个入口准确聚焦右侧删除。对照图与截图在本机忽略目录 `artifacts/tasks-yesterday-delete-qa-20260902/`，`design-qa.md` 顶部为 passed。
- Node **6 passed**、Python **12 passed**、JS syntax 与 diff check 通过。4 条临时合成 QA 任务已精确清理、SQLite `quick_check=ok`；5088 合成数据预览已重新启动供用户检查。本轮未 commit / push / deploy，生产与小程序未触碰。下一步等待用户授权后提交、推送并部署。

## 2026-09-01 后台左上角 Logo 可见性修复已上线

- 用户提供的 `logo.PNG` 与仓库完整品牌图完全相同；实际缺陷不是文件丢失，而是共享后台 teal 图标 / teal 底色对比不足，以及入学测试页把带大白边的整图缩进 42px。两种壳层现统一使用透明品牌 mark，配米白底、描边和轻阴影；入学测试页同时修正为绝对静态路径。
- 业务提交 `f2a7c647` 已推送任务分支与 `main`；CI `33523054279`、部署 `33523054249` 均 success。生产 HEAD `f2a7c647`，服务 active，5002 / 1 worker / gthread / 6 threads，SQLite `quick_check=ok` / 外键 0，部署后无应用错误；未写生产业务数据，小程序未改 / 未发布。
- Node 结构测试 **5 passed**、diff check 通过；本机浏览器实测材料库和入学测试 Logo 均真实加载为 `238×210` 源图、`42×42` 显示并清晰可见。公网 CSS、HTML 和图标已核对。`artifacts/` 仍未跟踪、仅本机可见。

## 2026-09-01 方向 2 后台 12 个功能区已上线

- 独立工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`、分支 `codex/admin-option2-full-suite`；业务提交 `b05e15b4` 已推送任务分支与 `origin/main`。桌面旧 `main@6ded77d2` 脏工作树未触碰。统一深墨侧栏、暖象牙 / Sage 页头、搜索和列表 / 检查器框架已覆盖材料、词汇、任务、批改、计划、刷题、配卷、入学测试、报表、阶段报告、批量添加、用户管理，并保留原业务入口。
- 任务页增加 1680px 超宽屏上限并恢复日期 / 筛选 / 行 / 检查器自然比例；题型专项仍并入统一布置抽屉，历史重复、安全检查、确认复训与原因控件可见。浏览器逐页发现并修复用户页模板 500 与刷题页重复题库链接；12 / 12 页面最终 200。
- 1440×1024 全页和任务 2048×872 浏览器验收通过；截图在本机忽略目录 `artifacts/admin-suite-v2-qa-20260901/`，`design-qa.md` 顶部为 `passed`。Python 除缺失既有音频资产的两项静态 header 测试外 **642 passed / 72 subtests**；定向 34 passed，Node 5 passed，JS syntax 与 diff check 通过。
- GitHub CI `33520182316` 与部署 `33520182295` 均 success；生产业务 HEAD `b05e15b4`，tracked 工作树干净，服务 active，5002 / 1 worker / gthread / 6 threads，部署后日志无应用错误。SQLite 只读 `quick_check=ok`、外键 0；未写生产业务数据。新 CSS / JS 公网哈希与本地、服务器一致；`/practice` / 入学邀请 200，需登录后台入口 302 到登录。截图 `artifacts/` 与合成本地 `app.db` 仍未跟踪、仅本机可见；小程序未改、未上传 / 提审 / 发布。下一步由管理员登录正式站做真实数据逐页冒烟。

## 2026-09-01 /tasks 统一任务布置与防重复已上线

- 用户授权发布后，从原 worktree 新建 `codex/unified-task-assignment`；业务提交 `e971556f` 与任务内 import/lint 清理 `6e82b264` 已推送该分支及 `main`。合成 `app.db` 和 16 MiB `artifacts/` 未入 Git。
- GitHub 最终 CI `33512536726` 的 test job 通过，部署 `33512536754` success；全仓 Ruff 仍只报既有迁移脚本 advisory，本任务定向 Ruff 已全通过。Sol 重跑 Python `46/55 passed`、Node `23/23`、语法与 diff check 全通过。
- 生产 HEAD `6e82b264`，service active，5002 / 1 worker / gthread / 6 threads；SQLite `quick_check=ok`、外键 0，幂等列与唯一索引已生效，无生产业务/学生数据写入。公网静态资产与本地/服务器哈希一致，部署后日志无应用错误。小程序未上传/提审/发布；下一步只观察现场反馈。

## 2026-09-01 /tasks 方向 2 · Sol 最终 exact Chrome 验收通过

- Sol 读取最终 diff 后用 Chrome 精确 `1440×1024` / `390×844` 复核，并将方向 2 目标与最终桌面实现置于同一张 `artifacts/sol-visual-qa-20260901/target-vs-sol-1440x1024-approved.png`。桌面核心工作区结束约 y=733；移动卡状态/进度/截止日期可见；三段抽屉 body/footer overlap=0；移动检查器、筛选/日期、编辑/更多与五来源切换通过，console error/warning `[]`，无横向溢出。
- 最终回归由 Sol 重跑：Python `40/46/55 passed`，Node `23/23`，py_compile、JS syntax、diff check 全通过；防重复、409、幂等、复训审计、专项矩阵和旧任务链路无回归。`design-qa.md` 顶部覆盖结论更新为 `final result: passed`。
- 现场仍为原 detached HEAD `846900c6` 与原脏 worktree；合成 `app.db` 和 5079 预览保留给用户体验。未 commit/push/deploy、未写生产数据库，全部成果仅本机可见；下一步等待用户决定是否统一提交与部署。

## 2026-09-01 `/tasks` 方向 2 第四轮视觉残留修复（Luna，待 Sol exact 复验）

- 只修最后两个视觉布局问题：抽屉改成 header / 独立滚动 body / 静态发布 footer 三段，footer 不再覆盖五来源或题型专项字段；桌面 inspector 高度压到 460–500px，保留内部滚动与两项并排主操作。业务防重复、409、幂等、复训审计未改。
- IAB 真实 `1280×720` 核对：题型专项 body `y=113..623`、`scrollHeight=1034`，footer `y=623..720` 且 static、无重叠；普通/题型专项五来源可见；正常工作区 `scrollWidth=1265`、inspector `460px`、页面源 console error/warning `[]`。截图与非 exact 目标对照在 `artifacts/tasks-workspace-qa-20260901/`。
- Python `40/46/55 passed`（152/254/1189 warnings，2/2/3 subtests），Node **23/23**，py_compile、node check、diff check 全通过。`design-qa.md` 保持 `final result: blocked`，等待 Sol 第四次 exact Chrome 复验；临时 5087/数据库收尾清理，5079/app.db 体验环境保留。

## 2026-09-01 /tasks 方向 2 第三轮视觉残留修复（Luna，待 Sol exact 复验）

- 在原 worktree detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a` 仅修移动级联/抽屉 sticky CTA/桌面高度预算/检查器双主操作；新增最后加载 `static/tasks_workspace_final.css` 与结构断言，业务防重复链路未改。
- IAB 实测 1280×720：header 110.09、tabs 46、dates 44、filters 64、thead 32、首行 59、footer 40；状态/截止日期 visible、主操作同一行、scrollWidth 1265、页面源 console error/warning `[]`。证据 `artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-repair-final2.png`，目标同次组合图 `artifacts/tasks-workspace-qa-20260901/target-vs-current-repair-final2-1280qa.png`。
- Python `40/46/55 passed`（152/254/1189 warnings，2/2/3 subtests），Node `23/23`，py_compile、node check、diff check 通过。IAB 无 exact viewport，`design-qa.md` 保持 blocked，等待 Sol 用 Chrome 复验 1440/390；未 commit/push/deploy/生产写入。临时 5087/数据库已清理，用户 app.db/5079 保留未触碰。

## 2026-09-01 /tasks 方向 2 第二轮视觉返修（Luna，待 Sol exact viewport 复验）

- 在原 worktree detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a` 继续返修，未 commit/push/deploy/写生产库；压缩侧栏、页头、日期/筛选和任务行，隐藏任务列表标题工具条，检查器改为内部信息滚动并固定状态/计时/两项主操作，移动状态/截止日期用高优先级规则恢复，抽屉元区改为稳定单列/双列且发布区不覆盖来源。
- IAB 仅实测 1280×720：scrollWidth `1265`，页面源 error/warning `[]`；编辑弹窗、五来源抽屉和检查器主操作可用。截图/同次目标对照在 `artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-repair-final.png`、`target-vs-current-repair-final-1280qa.png`。无 viewport capability，未伪造 1440/390，`design-qa.md` 保持 `final result: blocked` 等 Sol exact Chrome 复验。
- 最终自动化：Python `40/46/55 passed`（分别 152/254/1189 warnings，2/2/3 subtests）；Node 指定 `19/19`，含矩阵/工作台 `23/23`；py_compile、node check、diff check 全部通过。独立临时 5087/数据库已清理；用户保留 app.db/5079 未触碰。

## 2026-09-01 /tasks 方向 2 首屏返修（Luna，本轮待 Sol exact viewport 复验）

- 在既有脏 worktree `/Users/zhouxin/.codex/worktrees/c56a/studytracker`、detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a` 继续工作，起始 `## HEAD (no branch)`，`HEAD...origin/main=0 0`；未 commit/push/deploy/写生产库。
- `/tasks` 首屏已改成日期标签/日期条/筛选/统一任务列表+右侧检查器，列表和检查器保留真实状态、计时、成绩、编辑、删除、批改、轨迹入口；正式 Sage mark/Font Awesome 导航、页头曲线、新 CSS/JS 工作区模块和结构测试已加入。原统一布置五来源、题型专项矩阵、防重复功能未改合同。
- 验证：指定五文件 Python **40 passed / 2 subtests**；六文件任务路由扩展 **46 passed / 2 subtests**；旧任务/学生端/听写回归 **55 passed / 3 subtests**；Node 指定三文件+matrix+workspace structure **23/23**；`py_compile`、`node --check`、`git diff --check` 通过，仅既有 SQLAlchemy 弃用警告。
- IAB 实际只能提供 `1280×720`：首屏顺序、抽屉、搜索、日期、分页、更多菜单可用，`document/body.scrollWidth=1265`，干净页 console error/warning `[]`；截图和目标并排图在 `artifacts/tasks-workspace-qa-20260901/`。IAB 无 viewport capability，故 `design-qa.md` 保持 `final result: blocked`，等待 Sol 用可控 Chrome 补 1440×1024 与 390×844。
- 独立临时 `/tmp/studytracker-qa.IUENjE`、端口 5087 和临时浏览器页已清理；用户保留的 `app.db` 与 5079 未触碰，仍仅本机可见。下一步只做 Sol exact viewport 视觉/overflow/console 复验，不要覆盖既有未提交成果。

## 2026-09-01 /tasks 方向 2 独立视觉复核未通过

- 使用 Luna 最终桌面截图与已确认目标图并排复核，确认用户判断成立：当前实现仍是旧任务页换肤/重排，未忠实还原目标的日期标签与逐日条、统一高密度任务列表、完整右侧检查器、图标化导航和页头品牌资产。
- 功能侧的统一任务入口、防重复矩阵、409 与幂等成果可保留；返修应集中于首屏信息架构和视觉 fidelity。覆盖性结论已写入 `design-qa.md`，对照图在 `artifacts/audit-tasks-design-20260901/01-target-vs-final-implementation.png`。
- 本轮未改业务代码、数据库或生产服务，未重新运行功能测试，未 commit/push/deploy；所有审计证据仍仅本机可见。

## 2026-09-01 /tasks 方向 2 统一任务入口与重复发布防护（仅本机）

### 本轮本地真实体验环境（仅本机，保留中）

- 为用户真实体验 `/tasks`，本工作树保留本地 `app.db` 合成数据：1 个体验管理员、3 个 Demo 学员、1 个 Demo 材料、6 条多来源/多状态任务。
- Flask 开发服务当前运行于 `http://127.0.0.1:5079`；Chrome 已登录本地体验管理员并停留在 `/tasks`，统一“布置新任务”抽屉已打开。
- 仅本机可见，可随时清理；未写生产数据库、未部署，未记录演示账号密码或任何令牌。

### P2 返修：409 内部码改为中文操作提示（仅本机）

- API 仍返回稳定 `duplicate_assignment_conflict`；前端映射为“检测到重复任务：请查看下方历史记录；如需复训，请二次确认并填写原因。”。题型专项与普通/材料/听力/阅读 409 都保留完整历史矩阵，不再把内部码展示给助教；未知错误仍保留通用发布失败文案。
- Chrome 真实 409 重做桌面/390px 证据：`artifacts/tasks-qtype-matrix-409-chrome-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-chrome-mobile-390x844.png`；桌面 `body/document=1425`，移动 `body/document=375`、抽屉 `358`，页面源 console error/warning `[]`，Chrome 扩展自身日志不计入；四格完整，命中格“完全重复”，中文提示已核对。
- 定向 renderer **2 passed**；用户指定 Python **40 passed / 2 subtests**；用户指定 Node **19/19**；task routes **6 passed**；node syntax、diff check 通过。无数据库/schema 改动；本地服务已停止、`app.db*` 已清理，未 commit/push/deploy/写生产库，不宣称 Sol 已验收。

### Sol 独立最终复验（不覆盖此前 Luna 结果）

- Sol 独立源码审阅确认 P1/P2 已关闭：普通来源幂等/409、服务端事务重检、`retraining_mode` 不可绕过、token-free staff API、服务端审计来源、完整学生×题组矩阵、原子格 exact 语义、中文 409 提示。
- 工作树 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`，detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`，`HEAD...origin/main=0 0`。Sol 自动化：指定五文件 Python **40 passed, 152 warnings, 2 subtests**；六文件扩展集合 **46 passed, 254 warnings, 2 subtests**；旧任务/学生端/听写回归 **55 passed, 1189 warnings, 3 subtests**；Node 三指定文件+matrix renderer **21/21**；`node --check`、`git diff --check` 通过，仅有既有 SQLAlchemy deprecation warnings。
- Sol 用独立新建/清理的本地合成数据完成 Chrome：1440×1024 列表+检查器首屏、scrollWidth `1425≤1440`、无孤立专项入口；专项两学生×两题组四格，真实 409 后仍完整，命中格“进行中/待批改 · 完全重复”、其余“未布置”；显式复训、普通单学生发布、旧入口重定向均通过。390×844 document/body `375`、drawer `358`，无溢出；中文 409 提示可见，页面源不含内部码，console error/warning `[]`（Chrome 扩展日志排除）。
- Sol 同一次视觉输入比较目标图与最终实现图，确认方向 2 的深墨侧栏、暖象牙工作区、Sage 主操作、列表+检查器、抽屉和移动响应式通过。临时 `app.db*` 已删除、5079 已停止；生产浏览器/生产数据/部署环境未验证。结论：**Sol 独立功能、自动化、浏览器、视觉验收通过**。截图：`artifacts/tasks-qtype-matrix-409-chrome-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-chrome-mobile-390x844.png`。
- 当前改动仍仅本机可见，未 commit、未 push、未 deploy、未写生产数据库；本条为 Sol 独立复验，不覆盖此前 Luna 结果。

### P1 返修：question_type 学生 × 题组矩阵（仅本机）

- 在原有脏 worktree `/Users/zhouxin/.codex/worktrees/c56a/studytracker` 继续修复：duplicate history 响应新增请求题组全集与完整 `matrix_rows`，前端改用独立 renderer，预览与 409 都按学生×题组逐格展示，不再仅遍历历史 matches。
- 自动化新增两名学生×两题组四格服务/路由断言和 JS renderer 断言；实际验证“一格历史 + 三格未布置”、并发 409 后仍四格、token-free。用户指定 Python **40 passed / 2 subtests**，扩展集合 **46 passed / 2 subtests**，相关旧回归 **55 passed / 3 subtests**，用户指定 Node **19/19**，新增 renderer **1 passed**。
- 真实 Chromium 使用本地合成账号在 1440×1024 / 390×844 复验，四格可见、抽屉和页面无横向溢出、console error/warning 为空。证据图在 `artifacts/tasks-qtype-matrix-*.png`；目标图与桌面实现图同一次组合比较已更新 `design-qa.md`。
- 未 commit、push、deploy、写生产数据库；本机临时 `app.db` 仅用于验收，最终已停止服务并清理数据库文件。

### P2 返修：原子题组格显示完全重复（仅本机）

- 保持任务级 G1+G2 部分重叠语义不变；只把 question_type 的命中 `student × group` 矩阵行设为 `exact`，renderer 优先使用行字段并兼容旧响应回退到 match 字段。
- 浏览器重新验证预览与真实 409：G1（以及 409 中的 G2）显示“未开始 · 完全重复”，另外三格逐格显示“未布置”；返回只含 staff-safe 原任务入口，无 token。桌面 `body.scrollWidth=1425`，390px 页面 `document/body=375`、抽屉 `scrollWidth=358`，console error/warning `[]`。
- 重做并覆盖四张矩阵截图：`artifacts/tasks-qtype-matrix-desktop-1440x1024-final.png`、`artifacts/tasks-qtype-matrix-mobile-390x844-final.png`、`artifacts/tasks-qtype-matrix-409-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-mobile-390x844.png`。目标图与最终 409 桌面实现图已在同一次视觉输入中组合复核。
- 最终命令：用户指定 Python **40 passed / 2 subtests**；扩展任务路由 **26 passed**；相关旧回归 **55 passed / 3 subtests**；用户指定 Node **19/19**；矩阵 renderer **1 passed**；py_compile、node syntax、diff check 全部通过。未 commit、push、deploy、写生产库；不要宣称 Sol 已验收。

- 工作树 `/Users/zhouxin/.codex/worktrees/c56a/studytracker` 为 detached HEAD `846900c6`；起始状态为 `## HEAD (no branch)`，远端 `origin/main`，`HEAD...origin/main=0 0`。本轮没有 commit、push、deploy 或生产数据库写入。
- `/tasks` 现为方向 2 工作台：日期窗口/筛选、任务列表和右侧检查器首屏可见；统计、Recent、Top、备忘录仍保留。布置抽屉合并普通、材料、Listening、Reading、题型专项，普通来源单学生，专项支持多学生；旧专项入口安全重定向。
- 新 service 负责稳定资源身份、批量历史查询、学生×单位/题组矩阵、完全/部分重复、409 冲突详情和审计。统一识别 snapshot group IDs、Listening Section/题号、Reading Passage/题号、材料题号/范围、听写/口语序号范围；普通文字无法可靠判断时不显示“未布置”。
- 所有 staff 发布响应 token-free；统一表单首提生成并复用幂等 key，旧客户端有确定性 fallback；后端事务复核、整批原子、SQLite writer lock 和唯一索引保护双击/重试/并发。完全重复默认阻止，完成/部分重复需要确认+原因；合法错题 repush 验证来源、拒绝空 wrong groups，并写 actor/reason/source 审计。
- 自动化：原任务书 Python 精确命令 `38 passed, 2 subtests passed`；含新增 `tests/test_task_assignment_routes.py` 的扩展集合 `44 passed, 2 subtests passed`；Node `19/19 passed`；py_compile、diff check 通过。具体命令和结果已写入 `docs/CODEX_HANDOFF.md`。
- 真实 Chromium `127.0.0.1:5079` 已验收 1440×1024 / 390×844、专项矩阵、Listening Section、Reading Passage、材料题号、听写交叉范围、409 回显、显式复训、更多菜单和旧入口；console error `[]`，两视口无横向溢出。目标图与最终实现图在同一次组合输入中复核；证据在未跟踪 `artifacts/tasks-*.png`，报告为根目录 `design-qa.md`，最终 `final result: passed`。
- 本机浏览器仅使用合成数据，本地服务器已停止，临时 `app.db` 已从工作树清理；这些内容只本机可见，不进入生产、fixture、日志或学生隐私。交接文件已同步更新，最终 Git 状态已复核。

## 2026-08-31 听力表格题题干缺失热修（网页已上线）

- 在独立干净工作树 `/Users/zhouxin/.codex/worktrees/listening-form-stem-hotfix`、分支
  `codex/listening-form-stem-hotfix` 完成业务提交 `4520fd68`：空 `question.title` 改从 collect 的题号 marker 恢复完整原句，兼容
  同行左右 cell 与行末空白；已推送任务分支和 main，桌面旧 `main@6ded77d2` 的脏候选及其他用户改动均未触碰。
- 全听力/阅读表格题库扫描为 195 组 / 1,476 控件 / 230 个空逐题标题，0 个缺 source target，控件全部恰好一次；相关 Node
  **22/22 passed**；5 个原卷合法纯空列表项已逐一核对并固定成回归清单。正式音频根下全仓 Python 单次
  **623 passed / 72 subtests passed**，题库 gate PASS（84 Listening、128 在线 Reading、1 隔离 Reading、8,480 在线题、336 音频、
  48 图片）；JS syntax 与 diff check 通过。
- GitHub Actions `33321922334` success（37 秒）；生产 HEAD `4520fd68`、tracked clean，service active，5002 / 1 worker / gthread /
  6 threads，数据库 quick-check/外键正常，部署后无应用错误。公网三个代表页 200，剑20 T4S1 截图中的五题、剑19左右列表格和剑21
  T4S4 Q32 均已真实浏览器确认恢复，控制台 0 error；本地/生产/公网脚本哈希一致。未填写或提交答案、未创建任务、未写生产业务数据，
  无后端/schema/小程序改动；小程序未上传/提审/发布。下一步仅观察现场反馈。

## 2026-08-30 登录入口视觉改造（网页已上线）

- 从最新 `origin/main@01690d92` 建立干净发布工作树，保留桌面旧 `main` 的全部脏内容；业务提交 `f3e363aa` 已推送任务分支和 main。
  `/login` 与未验证 `/practices` 共用真实 Logo、生成楼梯图和响应式 49/51 品牌壳层；登录安全 `next`、课堂入口、姓名验证、浏览器进度
  与验证后 Practices 新导航均保留。
- 定向 unittest **14 passed**，部署工作流 Node gate 与 diff check 通过；本地及生产 1440×1024 / 390×844 浏览器验收无横向溢出，
  密码切换和两类错误状态正常，控制台无错误。截图在 `/tmp/studytracker-auth-release-qa/`，不提交 Git。
- GitHub Actions `33284599698` success；生产业务 HEAD `f3e363aa`、tracked clean、service active，5002 / 1 worker / gthread / 6 threads，
  公网 `/login`、`/practices` 和楼梯素材均已核验。未写生产数据库，未操作小程序；下一步只需观察真实用户首次加载与入口反馈。

## 2026-08-30 Practices 三项成果整合、导航与 39 题 Test 下架（网页已上线）

- 已审计全部分支/worktree/未提交成果并生成 `PARALLEL_WORK_INTEGRATION_REVIEW.md`；题型专项和 IELTS on Computer 成果均在当前
  `codex/practices-interaction-refactor@f8152ff0` 脏工作树中，本轮没有重复合并或覆盖它们。
- 新增统一的学生/staff/课堂/访客身份导航和两层返回契约，覆盖 Practices 首页、各目录、Test/Section/Passage、题型专项、任务、
  模考、提交/复盘与 Reading Study；登录 `next` 和显式返回参数只接受同源本地目标。桌面/390px 浏览器入口矩阵、浏览器后退和
  console 均通过。
- 用户明确授权暂时下架缺 Q40 的 `reading_jijing_83_test_95`。原 JSON 和历史记录解析保留；统一隔离清单让网页目录、助教网页/小程序
  选题和题型专项都不再枚举该 Test，并用源文件 SHA-256、目录残留和题数三道发布门禁防止误恢复。
- 全仓 `618 passed, 72 subtests passed`，相关 Node `18/18`，目标导航集 `21 passed, 17 subtests passed`，Writing 隔离回归
  `7 passed, 4 subtests passed`，JS syntax 与 diff check 通过。统一业务提交 `a31ac484` 已推送任务分支和 main；没有拆分三项成果。
- 发布前 SQLite 备份为 `backups/app.db.predeploy-a31ac484-20260830-0751.sqlite3`，SHA-256 `c5552508…f6e5`、quick-check ok。
  唯一一次部署 run `33281910942` success；生产 HEAD `a31ac484`、service active、5002/1 worker/gthread/6 threads，数据库 quick-check/
  外键正常且 additive attempt 表为 0 行。生产 gate PASS：84 Listening、128 在线 Reading、1 隔离 Reading、8,480 在线题、336 音频、
  48 图片；公网主要目录和三个代表题面均 200，机经 56 张卡、下架 ID 0，日志无应用错误。未写生产测试数据；小程序未上传/提审/发布。

## 2026-08-29 Reading 匹配题题干被压成竖排（仅本机）

- 用户在本地 task 9 发现 Q6 英文逐字竖排。浏览器计算布局确认数据完整，但 Reading 半屏内又做一层“选项库 + 题目”横向分栏：
  workspace 约 428px、row 约 190px，答案列约 176px，题干实际为 0px。
- `practice_shell.css` 现让 Reading 匹配题的共享选项库位于题目行上方，题目行改为约 254px 题干 + 160px 答案；同一任务复测 Q6
  正常三行显示，选项库、答案控件、清除答案和双栏滚动均保留。证据为
  `docs/evidence/question-type-practice-2026-08-29/reading-matching-prompt-width-fixed.png`，目录现为 56 张 PNG（约 10 MiB）。
- 静态清单确认 Reading 全部 136 个共享选项匹配题组 / 113 个 Passage 均走同一 `renderMatching` 与全局 Reading 修正规则；
  classification、通用 matching、features、headings、information、sentence endings 六类代表 Passage 均已真实打开，最小题干宽度
  统一为 254px，0 个仍为 0px。
- 定向 unittest `18 passed`，全仓 pytest `611 passed, 63 subtests passed`，相关 Node `15/15 pass`。本地 DB 因用户验收现为 9 个
  专项任务 / 8 个 attempt，最新 task 9 仍在 progress。改动未 commit/push/deploy，未写生产库、未操作小程序；仓库级发布继续受
  既有 39 题包阻断。

## 2026-08-29 全剑雅册数 / Test / 单篇目录（仅本机）

- 删除会把“全部剑雅”截成最前 N 篇的候选数量输入，新增按剑4—剑21、Test、Section/Passage 三级组织的安全目录；全部范围实测为
  18 册 / 72 套，Listening 287 个可练 Section、Reading 216 个可练 Passage。可直接筛到任一册，例如剑雅10阅读为 4 套 /
  12 个 Passage。
- 每个 Section/Passage 现在都有“点击选择此篇”、圆形选择标记和独立 `aria-pressed` 状态；选中剑雅21 Listening Section 1 为
  2 个完整题组 / 10 题，剑雅10 Reading Passage 2 为 2 个完整题组 / 13 题，未选内容不进任务。新增证据
  `student-all-cambridge-volumes.png`、`student-cambridge-catalog-single-passage.png`，目录现为 55 张 PNG（约 9.8 MiB）。
- 定向 unittest `17 passed`，全仓 pytest `610 passed, 63 subtests passed`，相关 Node `15/15 pass`。本地 5078 预览已重启到
  最新代码；DB 仍为 8 个专项任务 / 7 个 attempt，本轮没有创建新任务。改动未 commit/push/deploy，未写生产库、未操作小程序；
  仓库级发布仍受既有 39 题包阻断。

## 2026-08-29 题型专项支持选择单篇 Section / Passage（仅本机）

- 候选 Section/Passage 卡片现可点选，默认不选且开始按钮禁用；可只选一篇，也可继续组合多篇。创建任务时只提交所选卡片中的完整
  Question Group，不拆共享题干、选项库、文章或音频；助教/API 原有 `count` 行为与显式 `group_ids` 优先级保持兼容。
- 真实浏览器实测 Listening Section 1 选中后为 2 个完整题组 / 10 题，Reading Passage 1 为 3 个完整题组 / 13 题；选中卡有青色描边
  和勾选标记，未选卡不会进入任务。截图为
  `docs/evidence/question-type-practice-2026-08-29/student-single-passage-selected.png`，证据目录现为 53 张 PNG（约 9.7 MiB）。
- 定向 unittest `15 passed`，全仓 pytest `608 passed, 63 subtests passed`，相关 Node `15/15 pass`。本机 DB 仍为 8 个专项任务 /
  7 个 attempt，本轮没有新建任务。改动仍未 commit/push/deploy，未写生产库、未操作小程序；仓库级发布继续受既有 39 题包阻断。

## 2026-08-29 题型专项收拢为六个学生大类（仅本机）

- 按用户参考图把听力收拢为“全部、填空、单选、多选、地图、匹配”，阅读收拢为“全部、填空、单选、多选、匹配、判断”。
  内部 canonical type 未丢失，广义筛选、混合细型冻结快照、错题重练和同类新题仍按服务端门禁校验，旧快照/API 兼容。
- 学生页科目/题型改为横向标签并自动加载来源卡：听力地图题实测出现 6 个 Section / 32 题，阅读判断题实测出现 6 个 Passage /
  32 题；同一 Section/Passage 的多个完整题组会合并展示。截图新增
  `docs/evidence/question-type-practice-2026-08-29/student-reading-broad-types.png`，证据目录现为 52 张 PNG。
- 定向 unittest `14 passed`，全仓 pytest `607 passed, 63 subtests passed`，相关 Node `15/15 pass`。本机 DB 因用户继续验收现为
  1 个 QA 助教、1 个 QA 学生、8 个专项任务 / 7 个 attempt；为其已打开但原先 404 的两条听力任务补上两个只读 MP3 链接并验证
  HTTP 200，本地链接总数为 5。仍未 commit/push/deploy，未写生产库、未操作小程序；仓库级发布仍受既有 39 题包阻断。

## 2026-08-29 题型专项中文名称（仅本机）

- 学生端与助教端的科目、题型下拉、预览卡片、新任务标题、题面 badge 和结果页改为中文显示；canonical code/英文标签继续保留，
  不改变筛选和判分。事实/观点判断与四类 Reading 匹配题使用带区别提示的中文名，旧快照也能按 canonical code 显示中文。
- 题型 inventory/audit 已重建且统计仍为 1,271 组 / 6,240 题、1,260 可发布、11 人工复核、0 blocked。浏览器验证阅读下拉全部
  中文，并成功预览 2 个事实判断完整题组 / 10 题；新增截图为
  `docs/evidence/question-type-practice-2026-08-29/student-question-type-labels-zh.png`。
- 中文显示层定向 unittest `12 passed`；全仓 pytest `605 passed, 63 subtests passed`；相关 Node `15/15 pass`。本地预览仍在
  `127.0.0.1:5078`，本机 DB 现有 1 个 QA 助教、1 个 QA 学生、5 个专项任务 / 4 个 attempt。改动仍未 commit/push/deploy，
  未写生产库、未操作小程序；仓库级发布仍受既有 39 题包阻断。

## 2026-08-29 Question Group 题型专项完整通路（仅本机）

- 在 `/Users/zhouxin/.codex/worktrees/practices-interaction-refactor` 完成真实架构审计，并新增完整 Question Group 题型生成器、
  安全门禁、冻结快照、现有 Task/PlanItem 接入、学生自建、助教多选批量发布、服务端草稿/恢复/截止/判分、逐题结果和两种再推送。
  专项继续使用现有 Listening/Reading 正式题面和共享 renderer；提交前 public DOM 无答案泄露。
- `QUESTION_TYPE_INVENTORY.json` / `QUESTION_TYPE_AUDIT.html` 为 1,271 组 / 6,240 题；1,260 组可发布，11 组人工复核默认排除，
  0 组 blocked。浏览器真实跑完 17 Listening + 21 Reading 代表页和两套固定回归，38/38 DOM 门禁通过；完整助教→学生→复盘→
  再推送链路通过，50 张截图和矩阵保存在 `docs/evidence/question-type-practice-2026-08-29/`。
- 全仓最终为 `604 passed, 63 subtests passed`；专项 `11 passed, 2 subtests passed`，相关 Node `13/13`，目标 lint/compile/diff
  check 通过。仓库级全题库 gate 仍因既有 `reading_jijing_83_test_95.json` 只有 Q1–39 而返回非零；不能编造 Q40，所以发布仍
  NO-GO，下一步从可信合卷源修复并补真机/完整时长。
- 本地开发预览运行在 `127.0.0.1:5078`，浏览器已保留 `/practice` 和一条未提交专项样例；忽略的本机 DB 保留明确命名的
  1 个 QA 助教、1 个 QA 学生、4 个专项任务 / 3 个 attempt 供用户查看。上一阶段 5077、2 个 mock session/exam 和四个
  ielts17 临时链接已清理；当前 3 个只读 MP3 链接用于 Range 测试和固定回归。全部改动仅本机，未 commit/push/deploy，未写生产库，
  未操作小程序。

## 2026-08-29 IELTS 候选本机测试页已开启

- 这是上一阶段记录：曾在隔离 worktree 启动 `127.0.0.1:5077`，创建两条仅本地 Listening/Reading 预览会话，并用四个
  指向桌面主工作树现有音频的临时只读链接支持 Listening。浏览器确认音频预检为 4 Part / 25:19，Reading 60 分钟双栏
  和 40 题均正常；普通 Listening/Reading Practice 与 Intensive Listening 路由也均为 HTTP 200。
- 这些资源现已全部停止/删除，当前预览状态以上一节为准；这不是部署，候选仍未 commit/push/deploy。

## 2026-08-29 IELTS on Computer 四模式与正式模考候选（仅本机，NO-GO）

- 在 `/Users/zhouxin/.codex/worktrees/practices-interaction-refactor`、`codex/practices-interaction-refactor@f8152ff0`
  继续未提交的 Practices 重构；桌面旧 `main@6ded77d2` 的脏改动未覆盖，只读复用其本机 MP3。
- 建立官方体验基准和 Simulation / Practice / Intensive Listening / Review 能力矩阵。Simulation 新增全媒体预检、单一锁定
  audio、服务端 deadline/刷新恢复/2 分钟检查、服务端草稿，以及答案/解析/Transcript 的 payload 与 DOM 双重隔离；
  Reading 改为考试态 50/50 双栏并修复 type 8 completion 误判为 matching。
- 全库 gate 扫描 84 套 Listening、129 套 Reading、8,519 题、336 个有效音频、48 张图片；唯一 P0 为
  `reading_jijing_83_test_95.json` 只有 Q1–39。缺失题不能编造，因此总判定 NO-GO；详见
  `docs/IELTS_EXPERIENCE_ACCEPTANCE.md`。
- 挂接桌面已有未版本化 MP3 夹具后，全仓 `593 passed, 61 subtests passed`；Node 新专项 `15/15`，目标 Ruff、JS syntax、
  diff check 通过。Chromium 六张证据图已纳入 `docs/evidence/ielts-experience-2026-08-28/`；华为真机及 Listening/Reading
  完整时长流程仍未验证。
- QA 的 4 条本地模考 session、开发服务器和 5 个临时音频符号链接已清理。候选仍未 commit/push/deploy，未写生产库，
  未操作小程序。下一步先从可信合卷来源修复 39 题包并让 gate=0，再补真机和全流程，之后另请用户授权发布。

## 2026-08-27 网页端助教布置虾滑听力 / ZYZ 阅读（网页已上线）

- 在独立工作树 `/Users/zhouxin/.codex/worktrees/teacher-practice-jijing-options/studytracker`、分支
  `codex/teacher-practice-jijing-options`，从 `origin/main@378d4e83` 完成老师端新增“虾滑听力·刷题”和
  “ZYZ 阅读”来源；桌面旧 `main@6ded77d2` 及既有脏改动未触碰。业务提交为 `c09f2ee1`，生产部署提交为
  `4269c338`。
- 网页 `/tasks` 现明确提供虾滑 113 项和 ZYZ 57 个 Test；助教可创建/回填，学生网页 URL 与 ZYZ 选择项正常。一次性
  内存 DB 的真实助教 GET/POST 已通过，未写本机正式库。
- 网页/机经专项 `38 passed, 8 subtests passed`，全部 Node `44/44`，排除仓库长期缺失静态 MP3 夹具后的全仓 Python
  `560 passed, 48 subtests passed`，目标 lint/compile/diff check 通过。
- 两次 main push 均未生成 Actions run，故按用户部署授权执行受限脚本
  `ssh aliyun-server 'sudo /usr/local/sbin/deploy-studytracker'`，脚本成功更新到 `4269c338` 并重启服务。生产 tracked 干净，
  原有 17 个未跟踪备份/快照/调度库保留；service active，5002 / 1 worker / gthread / 6 threads，SQLite quick-check/外键
  正常，部署后应用错误 0。
- 生产选择器只读统计为 113 个虾滑 Part、57 个 ZYZ Test / 171 个 Passage；回环及公网两个样例题目页均 200，页面标识和
  本地/生产文件哈希一致。未写测试任务或学生业务数据；小程序兼容源码虽已提交，但固定发布目录未触碰，未上传、提审或发布。

## 2026-08-24 网页精听遗漏句收口（已上线）

- 干净发布工作树 `/private/tmp/studytracker-listening-completion-20260824`、分支
  `codex/listening-web-completion-20260824` 只修改网页精听播放器与契约测试，未夹带固定小程序目录的脏候选。
- 网页现会打开第一条缺句，末句后也会返回缺句；全部句子保存齐时明确说明后端已自动提交整项任务。反馈任务的只读诊断为
  57/58、缺第二句，并非单句已提交导致不能整项提交。
- Node `43 passed`，精听专项 `13 passed, 3 subtests passed`，全仓 Python（排除长期缺 MP3 fixture）
  `532 passed, 48 subtests passed`，Jinja 与 diff check 通过。
- 业务提交 `b974b04a` 已推送分支和 main；CI `32743783522` / `32743786121`、部署 `32743784037` 均 success。
  生产 HEAD 正确、service active、5002 / 1 worker / gthread / 6 threads、SQLite 正常、部署后错误 0；公网 200 且模板哈希匹配。
- 未写生产库，未代学生补句；小程序 Android 播放定位修复仍仅在桌面固定目录，尚未 commit/push/upload/review/publish。

## 2026-08-24 网页听力提交后高亮保留（已上线）

- 从最新 `origin/main@1c945a50` 建立独立工作树
  `/Users/zhouxin/.codex/worktrees/listening-highlight-persistence/studytracker`、分支
  `codex/listening-highlight-persistence`，未触碰桌面旧主工作树的既有脏改动。
- 根因是听力判分向高亮根内的 `.option-feedback` 写文字，改变全文指纹后 MutationObserver 无法从旧 key
  恢复高亮；现将该动态反馈排除出指纹，并新增契约测试。阅读 Passage、高亮 localStorage 结构、判分和后端均未改。
- 网页专项为 `25 passed, 8 subtests passed`，全部 Node 为 `42 pass`，JS 语法及 diff check 通过；真实 Chromium
  自动执行“高亮 → 注入判分反馈 → 重绘”后仍保留 `.ex-hl`。
- 业务提交 `66c935f0` 已推送发布分支和 main；CI `32741622722`、部署 `32741622780` success。生产为该业务
  HEAD、tracked 干净、service active，5002 / 1 worker / gthread / 6 threads，SQLite quick-check/外键正常，
  部署后应用错误 0；公网听力目录和脚本均为 200，脚本 SHA-256 与本次发布文件一致并含修复规则。
- 没有后端接口、数据库 schema/data 或小程序改动，未上传/提审/发布小程序；桌面旧主工作树既有脏改动未触碰。

## 2026-08-14 写作顶部科目导航补齐与层级优化（已上线）

- 用户反馈生产听力目录顶部缺少“写作”。提交 `fce9468e` 已为听力/阅读的真题与机经共 4 个目录补入写作链接，
  复用现有科目导航、Sage Path 品牌色和移动端规则；当前科目激活态及学习报告登录态规则保持不变。
- 专项 `11 passed, 8 subtests passed`，`git diff --check` 通过。CI `31814058995` 与部署 `31814059057`
  整体 success；公网听力/阅读目录均返回 200 且各有唯一 `/writing/` 科目链接。后续并行发布的 `88480851`
  线性包含修复，生产 HEAD 已为 `8848085`、tracked 干净、service active，5002 / 1 worker / gthread / 6 threads，
  部署后应用错误 0。
- 本跟进没有数据库写入，没有修改/上传/提审/发布小程序；学生刷新网页后即可在顶部切换到写作。
- 用户继续要求科目更大更清楚且不需要学习报告。提交 `0e921208` 已把共享导航调为桌面 16px / 移动端 15px、
  全项加粗、扩大最小宽度和 3px 激活线，并从听力/阅读真题与机经 4 个目录删除学习报告；六个同款页面统一只显示三科。
  CI `31815149885`、部署 `31815149801` 整体 success；生产 HEAD `0e92120`、service active、5002 / 1 worker /
  gthread / 6 threads、错误 0。公网 HTML 为 1 个写作链接 / 0 个学习报告，Chrome 1170×770 与 390×844 均无溢出；
  专项 `11 passed, 8 subtests passed`。没有数据库或小程序变更。

## 2026-08-14 IELTS 写作范文与打字训练网页模块上线

- 独立发布工作树 `/private/tmp/studytracker-ielts-writing-web`、分支 `codex/ielts-writing-web` 完成 40 道试点题：
  30 道大作文、10 道含原图小作文，每题有 6.0 / 6.5 / 7.0+ 三档完整范文、立场/总览、论点/特征、四/五段结构、
  每段功能与可复用表达。页面复用听力/阅读工作台及 Sage Path 品牌绿，桌面和真实 390px 视口验收通过。
- 新增网页专属 `/writing/` 蓝图和 `writing_typing_attempt` 表。学生打字记录由服务端计时并重算字数、WPM、全文准确率；
  草稿存在浏览器，完成接口校验归属且幂等。课堂/老师模式只在本页统计、不写学生表；生产验收后表仍为 0 行。
  未改小程序，未上传/提审/发布新小程序包。
- 业务提交 `587ab585` 已推送分支和 main；CI `31813362019`、部署 `31813362004` success。生产 HEAD 为该提交，
  service active，5002 / 1 worker / gthread / 6 threads，部署后应用错误 0；SQLite quick-check/外键正常。
  公网写作目录 200 且 40 张题卡，`/practice` 入口和 Task 1 原图正常。
- 专项 `12 passed`；全仓 `520 passed, 44 subtests passed, 2 failed`，仅存量缺失 MP3 fixture 的两个 404；
  目标 lint/compile/JS syntax/JSON/diff check 全通过。桌面主工作树的既有脏改动未覆盖，仍落后远端 9 个提交。
## 2026-08-14 精听正式训练方式（后端/网页已上线，小程序待上传）

- 在 `/Users/zhouxin/.codex/worktrees/2b72/studytracker`、`codex/listening-dictation-release`
  完成助教布置五种训练方式、服务端正式首答锁定、长句自动降档、首答后复盘/升档，以及网页/小程序学生端一致体验。
  历史 NULL 任务保持学生自选；旧小程序缺少新字段时走合法三档兼容，新小程序助教选择器由后端 capability 控制。
- 听辨核对改为完整播放并揭示原文后的幂等完成制，不计 0% 正确率；已开始任务不能改正式方式，教师明细显示实际档位或
  “已核对”。生产已补两个 nullable 兼容列，未改已有任务、答案或进度。
- 业务提交 `88480851` 已推送发布分支与 main；CI `31814253746`、部署 `31814253358` success。生产为该提交、
  service active、5002、1 worker、gthread、6 threads，部署后错误 0；SQLite quick-check/外键正常，公网精听页 200。
- 整合后全仓排除长期缺失静态 fixture 为 `531 passed, 48 subtests passed`，全部 Node `42 pass`，目标编译/静态检查通过。
  微信开发者工具已打开正确 worktree 的 `miniprogram` 并重新编译为 `Errors: 0 / Problems: 0`；本轮未点击上传、提审或
  发布，现有审核中旧包不含本功能，下一步由用户从当前工具窗口上传新包并做五档与兼容真机回归。

## 2026-08-14 完整功能小程序已上传（审核中，尚未发布）

- 用户于 22:20 CST 更正：完整包只是从正确目录上传并等待审核，尚未发布；此前“已发布”的说法无效。上传包包含精听升级
  以及电话/邮编逐字符发音相关客户端修复，平台版本号、上传时间和审核进度尚未独立读取，审核通过后还要确认执行发布。
- 后端仍为已验证的业务提交 `6635b320`，本次状态更正不触发后端重部署。后端兼容及逐字符音频已上线，学生当前可完全退出
  线上旧包后重进先测数字音频；新包客户端改动待审核通过并发布后做完整真机联合回归。
- 正式发布工作树新增未跟踪 `.tmp/product-audit-listening-modes-20260814/`（2 张审计截图，约 184 KiB）；来源不属于本次
  更正，已保留且未纳入提交。

## 2026-08-14 电话/邮编逐字符发音与完整小程序发布包（后端已上线，小程序待发布）

- 在精听发布工作树 `/Users/zhouxin/.codex/worktrees/2b72/studytracker` 线性合入数字热修，再以
  `6635b320` 完成 19 个电话/邮编/编号的逐字符发音、审计映射、后端音频 URL 兼容与客户端根目录音频解析；
  提交已推送发布分支和 `main`。规则为 `0 → oh`、数字/字母逐个读、重复数字不读 double/triple；日期、年份、
  价格、数量和普通门牌保持自然读法。
- 写生产库前新建 `app.db.bak-20260814-book196-digitwise-before`（85,270,528 bytes，SHA-256 见交接）；
  19 份 DashScope MP3 全部生成成功并单事务换绑。Whisper small/base 与阿里云 ASR 交叉核验不再按千/百万位读；
  19/19 公网接口 200，样例 Range 206，数据库 quick-check/外键正常。学生答案、进度、任务状态未改，旧缓存和两份
  数据库备份保留；生产机没有运行本地重模型。
- 额外发现旧包会把 `uploads/...` 错拼为 `/api/uploads/...`。后端现把 151/151 条绑定音频输出为带版本指纹的
  `/dictation/words/{id}/tts?v=...`，新客户端也补根目录资产解析。后端已经生效，学生完全退出练习/小程序再进入即可，
  不必等新包；当前打开页面仍持有旧队列/缓存，不能只反复点播放。
- 项目级 Python 为 `512 passed, 44 subtests passed`（继续只忽略仓库长期缺失的静态 MP3 fixture）；全部 Node
  `40 pass`，目标 lint/compile/diff check 通过。微信开发者工具确认正确 worktree，普通编译 `Errors: 0 / Problems: 0`，
  唯一 debugger warning 为工具 SharedArrayBuffer 弃用提示；官方 `wcc/wcsc` 为 `32 WXML + 33 WXSS` 全通过，
  另有 49 JS / 36 JSON 全通过。
- CI `31806798880`、部署 `31806798923` success。生产为 `6635b320`、service active、5002、1 worker、gthread、
  6 threads，数据库正常且部署后错误 0。临时远端脚本已清理。开发者工具仍打开
  `/Users/zhouxin/.codex/worktrees/2b72/studytracker/miniprogram`，该目录同时含精听与数字修复；未上传、提审或发布，
  下一步由用户从该目录手动发完整包并做真机联合回归。

## 2026-08-14 数字听写发音恢复（第一阶段；已由上节接续）

- 确认不是小程序未重进：数字表达缺音频，word-id 路由会返回 400/502，Android 又把明确 HTTP 失败放大为
  重复播放请求。来源站没有可直接导出的逐题原录音，因此按用户授权使用项目现有阿里云 DashScope TTS。
- 生产写库前保留 `/root/apps/studytracker/app.db.bak-20260814-book196-dashscope-before`；数字书 151 条已
  150 条新生成、1 条复用并全部绑定 `audio_us`。部署前后两次全量验证均为 151/151 个接口 200，当前 Range
  为 206；无缺文件，SQLite quick_check 正常、外键错误 0，学生答案/进度未改。临时远端脚本已删除，备份保留。
- 提交 `1222b2f0` 已推送发布分支和 main；CI `31797920336`、部署 `31797920393` 均 success。生产为
  `1222b2f0`、service active、5002、1 worker、gthread、6 threads，部署后应用错误计数 0。后端新增数字原文
  DashScope 优先和可复用回填脚本；小程序明确 4xx/5xx 后不再交给播放器重试。
- 专项 `18 passed`，全仓排除长期缺失的静态 MP3 fixture 后 `508 passed, 44 subtests passed`，CI 门禁
  68 tests OK，16 个 Node 测试文件、目标静态/语法/compile/diff check 通过。后端与生产数据已上线；
  小程序保护代码已 commit/push，但尚未上传/提审/发布。若个别号码需特定逐位读法，按词书序号定点重生。

## 2026-08-14 精听智能听写稳定升级（后端/网页已上线，小程序待发布）

- 独立 worktree `/Users/zhouxin/.codex/worktrees/2b72/studytracker`、detached `HEAD@6ded77d2`
  已形成网页/小程序精听发布候选：三档确定性挖空、旧/新坐标恢复、输入草稿、长答案、首答/订正、失败保存和
  挑战多余词均统一；服务端新增 canonical 重算与首答幂等，客户端伪造正确率无法落库。
- 网页时间/进度/±5 秒限制在当前句，真实播放 promise 和句尾 rAF 监视接管按钮与停播；小程序改为
  `onSeeked + 400ms fallback + playback token + 50ms boundary monitor`，切句/暂停不会被旧 timer 拉起播放。
  小程序汇总从可见 progress 重算，跨模式/切句草稿不丢，加载/失败状态可见。
- 自动化：全部 Node `40 pass`；API 定向 `4 passed, 3 subtests passed`；全仓 Python
  `504 passed, 44 subtests passed, 2 failed`，仅存量缺失且被忽略的 `ielts10_test1_s1.mp3` 使两个静态 Range
  测试 404。正式剑20 T1S1 HTTP/Range 为 200/206；16/16 个正式 XDF MP3 的 ffprobe 时长与 JSON 末句 end
  全部相差 0.00s。语法、compile、diff check 通过。
- 真实浏览器：T1S1 音频 `readyState=4`，第一句在 4.526825s 自动暂停；句2显示 00:00–00:08、快进限制在
  13.21s。标准档草稿跨模式保留，4/4=100%；挑战多输 EXTRA 显示“多余”且 95.5%；刷新后 3/45、86.2%
  与逐句数据一致，`restaurants` 完整显示。证据在主工作区未跟踪
  `.tmp/listening-release-qa-20260814/`。
- 业务提交 `18484d1e` 已推送发布分支和 `main`；分支CI `31766305566`、主分支CI `31766349645`、部署
  `31766349635` 均 success。生产 HEAD 为 `18484d1e`，service active，5002、单worker、gthread、6线程；
  数据库 quick_check=ok、外键错误0，重启后应用错误0。公网精听页/新脚本200且脚本哈希匹配，音频Range 206。
  没有生产数据库写入、JSON/MP3改动或小程序上传/提审/发布；用户将自行上传发布小程序。
  微信开发者工具已经登录并打开正确 worktree；真实编译发现并补齐 app.json 所列 5 个页面缺失的 page JSON，
  新增四件套门禁。模拟器隔离任务已验收输入出现、草稿跨模式、一次首答、权威 33.3% 总分与 1 绿 2 红一致；
  真实剑20音频可从第二句非零时间戳播放、切句取消旧播放，并在第一句 00:04 精确停止，运行异常为 0。
  验收注入和临时自动化依赖已清理，干净重编译 `Errors: 0, Warnings: 0`；官方 `wcc/wcsc` 仍为
  `32 WXML + 33 WXSS` 全通过。全部 Node 更新为 `40 pass`，API 定向仍为 `4 passed, 3 subtests passed`。
  尚未做手机真机、上传、提审或发布；之后只有在用户明确授权时才能提交、推送、部署和发布。
  收尾已关闭 `5062` 开发服务器和浏览器页，并删除验收用的临时音频 symlink；主工作区真实 MP3 未改动。

## 2026-08-13 剑20 T1S1 覆盖为45句纯对话版（已上线）

- 用户确认试点更好后，沿用 canonical ID `ielts20_test1_s1` 覆盖线上原58句资源；公开 XDF 45句与本地
  742词完全一致，从现有原 MP3 裁出两段对话并
  删除46.710秒看题/说明，生成279.840秒纯对话 MP3和对应连续时间轴。生成器、JSON及5个门禁测试已新增；
  覆盖前生产任务数/句结果数均为0，不会造成旧进度错位；本机和生产均保留日期化旧JSON/MP3备份。
- 小程序精听停播从 `end-0.05s` 改为精确 `end`。Whisper base 全轨逐词匹配98.652%，41个可核验内部句界
  均未提前截断当前句尾，最小尾部余量约0.200秒；拼接点两侧对话完整。本地页面/API/Range请求为
  200/200/206，任务结束时已停止临时开发服务器。
- 目标 Ruff/Black/compile、JS语法、全部Node测试通过；新增/目录定向 `6 passed`，项目级为
  `496 passed, 7 subtests passed`。业务提交 `9aadc152` 已 push；CI `31711801740`、部署
  `31711801774` success。生产API为45句、页面/API 200、音频206且哈希匹配，服务active、5002、gthread、
  单worker子进程正常；公网音频为 `no-cache`。小程序代码已入库但包尚未上传/提审/发布，旧包仍提前50ms停止，
  会立即使用新45句数据和音频；后续按真实使用反馈定点修正。复现性修正 `8b1c69dc` 及其CI
  `31712275524` / 部署 `31712275451` 也 success：覆盖后仍可从日期化原轨备份生成相同哈希MP3；生产仍为
  45句/279.84秒、workers=1/gthread/threads=6，部署后无应用错误。

## 2026-08-13 剑雅精听句尾越句时间戳诊断（只读）

- 全量对账 iDictation 本地原始 API 响应与 288 个 Cambridge 精听 Section：13,104 句的数量、
  英文文本和源 MP3 URL 均无差异；12,949 句时间直接保留原站值，导入只把毫秒换为秒并四舍五入到
  0.01s（最大改变 0.005s）。另 155 句为剑21四套 Section 1，此前已因原站整段偏移在
  `78a7721a` 重对齐修正。
- 原始时间轴的 12,816 个相邻边界有 307 个重叠、4,027 个间隔≤50ms，并存在少数明显回跳；
  因此用户听到的“上句尾词落到下句”可以是原站边界数据本身，不是本项目导入换算制造。
  原站登录后同一练习的当前 UI 是否用余量遮蔽缺陷尚未精确对比。
- 小程序现在会在 `end-0.05s` 暂停，可能削掉极短尾音，但不足以单独解释几个词。
  本轮未改业务代码/JSON/MP3/数据库，未 commit、push、部署或发布。下一步先收集 2–3 个精确句号复现，
  再决定定点修数据或做全库可审计重对齐。工作树为 `main@a3a5fedf`，与 `origin/main` 同步；
  既有未跟踪用户/其他任务内容未动。
- 对照用户提供的新东方 IELTS Cat 剑20 Test 1 Section 1：两边规范化后均为完全相同的 742 词；
  新东方 45 句、本地/iDictation 58 句，44 个新东方内部句界有 42 个落在相同词位。校正开场固定偏移和
  中间约 46.755 秒剪辑后，共同句界误差绝对值中位数仅 0.015–0.030 秒、最大 0.140 秒。
  新东方更顺主要因为使用 279.014 秒纯对话剪辑（本地原轨 435.571 秒）并减少 13 个切点，不是共同句界
  被大幅重新精修；其播放器也未加显式句尾缓冲。若试做同款，必须同步剪辑/重映射时间轴，不能直接抄秒数。

## 2026-08-12 听力 / 精听任务小程序空白（后端已上线，小程序待用户发布）

- 生产后台只读确认隐藏“学习目标”控件仍启用且默认 `reading`；昨日 5 条听力记录中 4 条干净、1 条待完成记录
  已误写 `reading`。小程序又先按 goal 进入词汇门禁，导致被污染的听力任务显示空白通用页；两个故障任务的
  网页题目分别正常加载 58 句和 10 题，资源与链接无缺失。
- 加入三层隔离：非词书任务不写 goal、API 不向非词书返回 stray goal、小程序必须同时有词书 ID + goal
  才走词汇页；表单隐藏字段同步禁用/清空。后端/API/网页已部署，可兼容已有脏任务且无需先改生产库；小程序
  防线等待用户从 `/Users/zhouxin/Desktop/studytracker/miniprogram` 手动上传/提审/发布。
- 全仓 `.venv/bin/python -m pytest -q` 为 `492 passed, 7 subtests passed`，全部 Node 测试、目标 JS 语法、
  Python compile 与 diff check 通过。生产 SSH 当前在密钥交换阶段被远端关闭，未能直查当前两条任务行，故明确
  保留“相同创建路径下的高置信度推断”边界。
- 业务提交 `db49c13c` 已 push 到 `main`；CI `31611257505` 强制 test 通过且整体 success，部署
  `31611257508` success，23:15:45 CST 重启服务。生产页刷新后隐藏 goal 已为 disabled + 空值，公网听力目录 200。
  本机生产 SSH 仍在握手阶段被关闭，未独立复核生产 HEAD/数据库/进程参数；没有主动写业务数据。小程序尚未
  上传/提审/发布，旧工作区内容仍在安全 stash，既有未跟踪文件未动。

## 2026-08-12 取消严格键盘与输入授权（后端已上线，小程序待发布）

- 同一发布工作树在整合最新 `main@bec2dd27` 后完成：五条单词作答链统一系统原生键盘，移除严格键盘/模式切换组件、
  网页 `/tasks` 授权面板和教师小程序授权入口；首答判分、纠正性重试、错词队列与间隔复习不变。
- 后端默认 native，旧 `strict` / `compatible` 提交继续接受且不再要求授权；历史授权表、记录、关联字段和兼容 API 保留，
  无迁移、无授权记录删除、无生产数据写入。未授权 compatible、撤销后 compatible、新 native 与旧 strict 均有回归覆盖。
- 全部 Node/小程序语法与 JSON、目标 Ruff/compile/diff check 通过；整合后项目级为
  `482 passed, 7 subtests passed`（继续忽略长期缺失静态音频 fixture）。业务提交 `51623206` 已推送分支与 `main`；
  CI `31575728750` / `31575728809` 和部署 `31575728757` 均 success。
- 生产为 `51623206`，15:52:00 CST 重启后 active，5002 / 1 worker / gthread / 6 threads 正常；
  `quick_check=ok`、外键错误 0、部署后应用错误 0。开发者工具已重新打开正确目录
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker/miniprogram`；下一步由用户上传、提审、发布并真机验证。

## 2026-08-12 词汇任务中途被复习打断 / 确认键无响应（后端已上线，小程序待发布）

- 只读核验生产服务器代码、Nginx/Gunicorn 日志及 SQLite：蒋雅诺任务 `3364` 在 `saving` 到期约 3 秒后
  下一次 queue 被 409 门禁打断，陈相予任务 `3337` 同样进入以 `incline` 开头的自主复习；两人复习均为
  active / 0 答，服务端没有收到 answer POST，原教师任务 flow 和数据均完整。张辰宇完成时没有到期维度，
  因而没有触发异常。确证的是“每次换题重跑复习到期检查”会中途打断；确认键内部状态分叉的精确微信运行时
  原因无法由服务端证明，已明确保留不确定性。
- 在独立工作树 `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker`、分支
  `codex/vocabulary-review-hotfix`、基线 `origin/main@79698f2b` 修复：复习门禁只阻止尚未创建学习流的新任务，
  已开始任务可持续/恢复；首页复习欠账不变。严格键盘以实际显示值决定确认，v2 页显示提交中状态并把 answer
  超时收紧为 15 秒可重试；新增真实时序后端回归和组件行为 Node 测试。
- 定向 `51 passed`；项目级为 `482 passed, 7 subtests passed`（继续忽略仓库长期缺失的静态音频 fixture）；
  全部 Node 测试、三个 JS 语法检查、目标 Ruff、diff check 通过。目标 Python 文件在基线就不符合 Black，
  本轮未批量重排存量代码。生产再次只读确认两人的 task flow 都是 active，因此后端发布后无需数据修复即可恢复。
- 业务提交 `1df19dfb` 已原子推送热修分支与 `main`；CI `31573492201`、部署 `31573492198` 均 success。
  生产实际运行该 HEAD，15:20:11 CST 重启后 active，5002 / 1 worker / gthread / 6 threads 正常；数据库
  `quick_check=ok`、外键无错误，部署后 10 分钟应用错误为 0。两人的 task flow 均 active，新门禁结果为 0，
  无需修改生产数据即可恢复原任务。
- 微信开发者工具已通过 CLI 打开正确项目
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker/miniprogram`，等待用户手动上传/提审/发布；
  后端已经生效，小程序确认键和 15 秒重试仍要等新包发布。发布后应真机覆盖拼写题、非拼写题、断网/超时重试和
  已开始任务跨到期点，并核验 answer POST；未真机验证前客户端闭环仍未完成。

## 2026-08-11 教师任务页昨日任务与再次布置（已上线）

- 在独立工作树 `/Users/zhouxin/.codex/worktrees/tasks-yesterday-repeat/studytracker`、分支
  `codex/tasks-yesterday-repeat` 完成 `/tasks` 表单增强：选中学生后在材料选择上方显示
  昨日任务，词书显示真实书名和精确词序；未完成/未提交任务可用“再次布置”回填今日表单，但不直接写库，老资源失效时拒绝部分回填。
- 三个定向 pytest 文件共 `16 passed`；目标 Ruff、Black check、Python compile、Jinja 完整渲染后的
  `node --check`、`git diff --check` 均通过。Chrome 静态宽屏目视核对通过，图在
  `/Users/zhouxin/.codex/visualizations/2026/08/11/019ff13b-61b4-7be2-a0bf-7505ec06606b/qa-yesterday-task-tall.png`。
- 发布前项目级 Python 回归为 `481 passed, 7 subtests passed`，部署 Node 门禁通过。业务提交
  `ecda60e1` 已推送任务分支和 `main`；CI `31505122657` 整体 success（存量 Ruff advisory 仍红，本轮目标文件通过），
  部署 `31505122726` success。生产为 `ecda60e1`、service active，5002 / 1 worker / gthread / 6 threads 正常，部署后无应用错误。
- Chrome 真实登录验收：蒋雅诺的 4 条已完成昨日任务正确显示且无快捷按钮；测试账号的 `wl 3-1`
  正确显示进行中、第 1–50 词与“再次布置”，点击后回填 `dictation-7` 和 1–50。未点“添加”，没有任务/数据写入；验收页已留在新 Chrome 标签供用户查看。
- 无 schema/数据变更，未改或发布小程序。桌面主工作树
  `/Users/zhouxin/Desktop/studytracker` 仍明显落后 `origin/main` 且带有其他已修改/未跟踪内容的
  `main@fd711f1c`，本轮未触碰。功能已上线；后续只需收集真实日常使用中的特殊历史任务回填缺口。

## 2026-08-10 词汇答后辅助记忆卡与结果按钮比例（小程序已发布，后端待部署）

- 在正确发布 worktree `/Users/zhouxin/.codex/worktrees/9478/studytracker` 完成答后辅助记忆卡：小组学习复用现有提交响应；
  自主复习仅在答后和已答刷新恢复时返回 `answer_feedback`，未答题面及同批未答项不携带资料。卡片显示词、音节/音标、核心义、
  搭配、双语例句、可选用法提醒和重播发音，切题会清空旧卡；无数据库迁移。
- 结果页的浅绿色空块确认来自严格键盘残留外壳和 safe-area。两个页面现仅在作答时显示键盘，结果态改为独立 `520rpx` 品牌绿 CTA；
  iPhone 15 Pro Max 对照确认空壳消失、按钮约占页面 70%、滚动可达。`design-qa.md` 为 `passed`，对照图在
  `/Users/zhouxin/.codex/visualizations/2026/08/10/studytracker-vocabulary-feedback/`。
- 全仓回归（忽略长期缺失静态音频 fixture）为 `475 passed, 7 subtests passed`；全部 Node、JS syntax、目标 Ruff、diff check 通过；
  微信开发者工具最终为 0 errors。用户已确认从正确 worktree 上传并发布本轮小程序，但截至 21:13 CST 的生产日志仍只见 `/83/`，
  尚无新客户端拉包证据；语义版本号/平台发布时间也未由 agent 独立读取。后端仍为 `26764e17`，本轮代码和交接尚未 commit/push/deploy。
- 用户随后明确授权提交、推送并部署后端。本轮后端仅答后追加 `answer_feedback`、无迁移，旧客户端与新前端/旧后端双向安全降级；
  下一步按发布门禁更新 `main`，核验 CI/deploy、生产 HEAD、5002、单 worker/gthread/6 threads、错误日志和答后/恢复契约，再做真实登录
  iPhone 验收。

## 2026-08-10 词汇 v2 真机音频 / 输入 / 品牌色热修（已发布并通过真机音频验收）

- `16.0.74` 真机确认新词汇页无声/不可靠自动播、中文与英文输入键盘混用、正常 UI 误用橙色。已在正确
  `/Users/zhouxin/.codex/worktrees/9478/studytracker` 发布 worktree 修复：iOS 静音键兼容 + 下载缓存 + `canplay` 后播放，熟悉和 audio
  切题自动播；听音中文统一为稳定选项，英文仍用严格键盘；两个词汇页恢复 `#087f77` 品牌绿和纯 CSS 播放图标。
- 后端为新题生成中文选项并给历史自主复习响应动态补选项，仍按中文标签判分，旧 `16.0.74` 可继续手输中文，因而后端可安全先发；
  当前冻结任务 3331 由新客户端从组内资料补选项，无需重建 flow 或改生产数据。
- 验证：专项 Python `78 passed`，全部 Node 通过，JS 语法与 diff check 通过；全仓为 `474 passed, 7 subtests passed, 2 failed`，
  两个失败仅因 worktree 缺既有 IELTS 静态 mp3 fixture。微信开发者工具确认正确 worktree、本轮文件均触发热编译，0 errors / 0 warnings。
- 生产任务 3331 当前组 8 个音频均为有效 48 kHz MP3；其中 6 个与有道词典真人美音文件逐字节一致，`abstract` 与
  `advertisements` 触发既有低质量门禁后使用 Kokoro `en-us` 回退。规范词形/去词性与单次发音配置均核对通过。
- 热修业务提交 `26764e17` 已推送发布分支和 `main`；CI `31373716673`、部署 `31373716678` 均 success。生产已运行该 HEAD，
  服务 active，5002 / 1 worker / gthread / 6 threads 正确；数据库 quick-check、外键、200/206 音频和启动后错误日志均正常。
  没有 schema 迁移或主动数据写入。
- 用户确认已从正确 worktree 发布约定为 `16.0.75` 的热修包；生产从 18:12:47 CST 起看到真实 iPhone 资源由 `/82/` 切到 `/83/`，
  43 个新包请求全部 200。任务 3331 的 summary/preflight/queue/submit 和 8 个 TTS 请求均成功，近 30 分钟无应用错误。微信平台
  版本详情受浏览器安全策略限制，agent 未绕过读取；用户随后在真实 iPhone 确认发音正常，物理出声门禁通过。服务端只读审计未修改
  文件、数据库或服务。
- 截图又确认 v2 `错题再测` 答后反馈只显示答案，未显示辅助记忆卡；资料本身齐全，learning 提交响应已有音标/核心义/搭配/例句/译文/
  用法备注，旧听写页也已有可复用卡片。建议下一轮只在提交后显示，learning 仅改前端；autonomous review 需答后/已答恢复接口增量，
  禁止未答队列携带会泄题的 enrichment。本增强尚未实现；本条 docs-only 更新只推送发布分支。

## 2026-08-10 正确小程序 16.0.74 已发布并通过真机验收

- 任务 `3331` 的生产数据和新后端队列正确；线上 iOS 客户端却未调用 preflight，直接用旧听写页解析新 group queue，因只读取
  `res.words` 而显示 0 词。根因是 `16.0.73` 从桌面旧主工作树 `main@fd711f1c` 上传，该目录没有 v2 路由；正确前端位于
  `/Users/zhouxin/.codex/worktrees/9478/studytracker/miniprogram`。
- 正确目录定向 Python `20 passed`，旧错词 Node 门禁、关键 JS 语法和 diff check 通过；开发者工具已确认正确项目路径并手动重编译为
  `Errors: 0`、`Problems: 0`。用户于 16:27:56 正式发布 `16.0.74`；iPhone 客户端由 `/81/` 切换到 `/82/`，原任务
  3331 的 summary、preflight、vocabulary queue、familiarity 全部 200，并已进入 active recall。数据库 quick-check、服务和日志正常。
- 发布事故已关闭，可恢复创建新词汇任务；任务 3331 保留。后端保持 `main@21398163`，无需重新部署。D+30/D+60 提醒已同步改以
  16.0.74 的发布时间为起点。

## 2026-08-10 词汇 v2 小程序与后端正式上线

- 用户确认小程序线上版本 `16.0.73` 于 10:56:02 发布；随后暂停新词汇任务创建，备份生产库为
  `/root/apps/studytracker/app.db.bak-20260810-vocabulary-v2`（`quick_check=ok`，SHA-256 见交接文档），再将
  `21398163` 快进推送到 `main`。CI `31351428148` 与部署 `31351428153` 均为 success，旧版错词无限回插门禁在两条
  流水线都通过。
- 生产 HEAD `21398163`、服务 active；5002 / 1 worker / gthread / 6 threads 保持不变。迁移后数据库完整性和外键检查正常，
  3,190 个历史任务中 0 个被升级为 v2；188 本词书目标映射正确，10 张 v2 表已创建且无初始化业务行。新 summary 路由返回
  预期未授权 401；重启后真实 Android 微信学生继续提交旧任务成功，兼容链路正常。可解除新词汇任务创建暂停，首个真实 v2
  任务建议小词量观察。
- 已创建 active 提醒 `d-30`：2026-09-09 10:56 检查 D+30 旧 UI 入口退场门禁，2026-10-09 10:56 检查 D+60
  后端兼容退场门禁；不满足指标则延期，不自动删除历史数据。业务代码已 commit/push/deploy；本条 docs-only 交接提交只推送
  到 `codex/vocabulary-v2-release-20260809`，不再次更新 `main` 或重启生产。

## 2026-08-09 词汇 v2 正式发布分支（历史准备记录）

- 发布分支 `codex/vocabulary-v2-release-20260809` 已将实现重放到最新 `origin/main@67927544`，人工合并交接冲突并保留主线
  TOEFL 事实；工作树为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`。业务提交在本节前为 `ba8b214d`，精确 HEAD 看 Git。
- 重放后全部 Node 通过；零 deselect Python 为 `472 passed, 7 subtests passed`；微信开发者工具 0 errors / 0 code problems。
  模拟器登录态失效，真实接口/真机仍待发布阶段验收。
- 发布分支 `ba51085a` 已推送；CI `31318885765` 整体 success，强制 test 与旧错词门禁通过，lint 仍为存量 advisory。
  用户明确由本人完成小程序上传/提审/发布。确认线上可获取并告知实际版本/发布时间后，再暂停新词汇任务、备份生产库、更新
  main 触发后端部署和生产核验。D+30/D+60 提醒以实际小程序发布日期设置。

## 2026-08-09 旧强化拼写错词无限回插修复（发布门禁通过/待发布）

- 学生反馈已由代码与 50 词模拟确认：旧 `dictation/spell` 每次错答都按 gap=3 回插同一词且无上限；若 `n` 始终
  错、49 个新词均正确，`n` 在新词结束前出现 17 次，第 66 次作答后队列只剩 `n`，之后无限循环。不是固定 50 遍。
- 旧入口现已改为“主轮错词只追加一次纠错；纠错仍错放行并进入后续复习”，首答成绩不被覆盖；恢复历史错答也不会重复
  提交首答。新增 50 词 Node 门禁，持续答错词只出现 2 次、总计 51 次完成；门禁同时接入 CI 和生产 deploy 的 SSH 前置步骤。
- 定向测试 17 passed；全部 Node 测试通过；完整 Python 为 `458 passed, 7 subtests passed`；Ruff、语法、diff check 通过。
  微信开发者工具为 0 errors / 0 code problems；模拟器登录态已失效，真实接口/真机仍待发布阶段验收。
- 发布阻断已解除，下一步恢复“小程序先、后端后”流程。当前仍未 commit/push/写生产库/部署/上传/提审/发布。

## 2026-08-09 登录页返回按钮与标题比例修正（本地未提交）

- 第一版三列居中方案在整窗缩略图中误判，用户局部截图证明原生返回按钮仍过宽并遮挤“账号登录”；已撤回该方案。
  最终改为左右结构：原生 `mini` 返回按钮以 `132rpx` 的 width/min/max/flex-basis 强约束、高 `80rpx`，右侧标签不换行。
- 微信开发者工具在 iPhone 15 Pro Max 上重编译为 0 errors / 0 code problems；用户局部参考与修正版共同对照后，返回按钮
  已紧凑、“账号登录”完整可见；返回→欢迎页→再次登录交互通过。3 条提示均来自工具/基础库；真机 VoiceOver 尚未专项验证。
- 定向测试 `5 passed`；功能工作树零 deselect 回归为 `457 passed, 7 subtests passed`；目标 Ruff 和 diff check 通过。
  当前仍为 detached `e1f1b3fa`，33 个 tracked 改动条目、13 个 untracked 路径，全部仅本机可见；未 commit、push、
  写生产库、部署后端或上传/提审/发布小程序。

## 2026-08-09 context 填空中文辅助与题序核对（本地未提交）

- 补齐学习页和今日复习页的 context fill 中文辅助区：例句优先显示“句子翻译”；没有配套句译时诚实标为“目标词义”；
  搭配补词显示“目标词义”。连中文词义也缺失的资料失败关闭，不再生成无中文提示的填空题。
- 核对并保留分组/题序设计：reading/listening/writing/comprehensive 分别为 10/8/8/6 词一组；熟悉阶段按任务确定的
  词表顺序浏览，主动提取、语境辨析、语境产出分别稳定乱序并处理阶段边界重复，刷新可恢复但不沿用熟悉位置。
- 验证：定向 50 passed；功能工作树全量为 `456 passed, 7 subtests passed`，最新 `origin/main@67927544` 临时集成副本为
  `470 passed, 7 subtests passed`，均只 ignore 长期缺失静态音频 fixture 的测试；全部 Node 脚本、目标 Ruff 与 diff check 通过。
  微信开发者工具 Stable 2.01.2510290 重编译为 0 errors / 0 code problems，iPhone 5 模拟器中文辅助区布局可见。
- 临时 latest-main worktree 已清理；生产仍未部署，新接口 404 属预期。当前 detached `e1f1b3fa` 改动仅本机可见，未 commit、
  push、写生产库、部署、上传或提审；正式发布顺序仍为小程序先、后端后。

## 2026-08-09 词汇 v2 发布就绪复核（本地验证通过/等待发布授权）

- 修正两个测试自身缺陷后，当时功能工作树零 deselect 回归为 `454 passed, 7 subtests passed`，最新 `origin/main@67927544`
  临时集成副本为 `468 passed, 7 subtests passed`；后续翻译补丁后的最新数字见上方条目。仅 ignore 仓库长期缺失两个音频 fixture 的
  `test_static_audio_headers.py`。两个变更测试 Ruff 通过；既有 Node 11 项、编译、3.10 grammar、JS/JSON 与迁移幂等结果仍有效。
- 教师真实 `/tasks` POST 冒烟通过 ID188 默认 writing 与显式 reading override；临时文件 SQLite 双线程 CAS 连跑 10 轮，
  10 成功/10 预期冲突/0 重复推进。均未触及生产数据。
- 用户完成微信开发者工具登录后，功能 worktree 在 Stable 2.01.2510290 编译为 0 errors / 0 code problems；模拟器覆盖熟悉、
  主动提取、严格键盘、context 选择、自主复习、错答纠正，iPhone 5 320×568 无溢出。生产新接口尚未部署，UI 检查使用页面
  状态 mock；真实后端 E2E、真机、上传/提审仍待正式发布阶段。
- 兼容性核对确定只能“小程序先、后端后”：新版客户端可把旧后端 summary 404 安全降级并继续旧任务；旧客户端不能理解新后端
  为 v2 任务返回的 preflight/强制复习门禁。需先发布并确认新版可获取，在后端切换前暂停创建新词汇任务；再备份生产库、部署、
  核验 schema/映射计数/quick-check/5002/进程参数，最后做真实登录学生与真机冒烟。
- 当前仍是 detached `e1f1b3fa`，30 个 tracked 改动条目、13 个 untracked 路径；未 commit、push、写生产库、部署或发布。
  正式发布须经用户授权，在最新 main 上建 `codex/` 分支并人工合并两份交接文档冲突。详细事实与命令见
  `docs/CODEX_HANDOFF.md` 顶部。

## 2026-08-08 跨账号交接规则固化（本地未提交）

- 新增本机全局 `/Users/zhouxin/.codex/AGENTS.md` 规则：每个项目任务收尾必须检查交接，账号记忆不作为
  唯一事实源；要求记录 worktree/HEAD/脏状态、验证、部署、未完成项和可直接执行的下一步。
- 同步更新主工作树与 `9478/studytracker` 词汇功能工作树内的 `AGENTS.md`、`CLAUDE.md`、
  `docs/CODEX_HANDOFF.md` 和本日志。本轮没有改业务代码，两个工作树原有未提交内容均保留。
- 未 commit、push 或部署。同一 macOS 用户下的另一个 Codex 账号可立即读取这些本机文件；若换电脑，仍需在
  用户明确授权后提交并推送，不能把本地文档误报成远端已同步。

## 2026-08-08 词汇 v2 小组学习链（本地未提交/未发布）

- 在 `9478/studytracker` 保留上一阶段未提交改动，增量完成 opt-in 词汇任务的小组学习链服务、API、专页和测试；
  未 commit/push/deploy、未写生产数据库、未上传小程序。`vocabulary_goal=NULL` legacy 闭环未改路由语义。
- 服务端事实源固定分组、题目快照、阶段/题序、queue token、attempt id 和 CAS 版本；A–E 阶段可刷新恢复，熟悉不计
  mastery，context 同一 sense×dimension 只结算一次，产出缺失时显式降级或跳过并记录诊断，retry wrong 可完成但进入
  needs_review。前端新专页显示组号/阶段，旧 v2 入口和跨日/竞态错误按服务端状态跳转或刷新。
- 已验证：group+HTTP 20 项通过；词汇/听写/小程序相关 Python 128 项通过且 0 skipped；所有现有 Node 测试脚本通过；
  全仓 Python 427 项只有 2 个既有静态音频 fixture 404 失败。目标 Ruff、py_compile、Python 3.10 grammar、
  JSON/WXML 结构、Node `--check` 和 diff check 通过。
- 61MB 生产只读副本的再副本上，小组表迁移二次运行 hash 不变且 `quick_check=ok`；真实 ID188/922 词写作任务生成
  116 组（8 词/组、尾组 2 词）与 2,131 道冻结题，队列无答案字段，首次全书快照本机约 5.66 秒。生产库和原副本
  未写入，临时验收副本已移入系统废纸篓。
- 未验证/后续：没有独立 Python 3.10.12，未做真实 SQLite 文件双会话压力测试；未在微信开发者工具、真机窄屏、生产 API 或
  生产数据库上运行。当前工作树仍有大量既有用户未提交改动和新增未跟踪文件，不能据此声明已发布。

---

## 2026-08-08 TOEFL 2026 正式流程与倒计时对齐（已部署）

- 新模考顺序改为 Reading → Listening → Writing → Speaking，并为旧进行中 attempt 保留旧顺序兼容。
- 每阶段增加不计时说明页；服务端只在学生点击开始后启动权威倒计时，运行中不可暂停，到时封闭整个
  Module/任务。R 18/9（OG 20/9）、L 18/9、W 6/7/10、S 3/5。
- Listening 改为无原生控制条的单次自动连续播放、禁止返回，音频结束后才显示题目；Speaking 麦克风
  检查移到进入 Speaking 时执行。Writing 任务间不可返回。
- 浏览器已覆盖四科顺序、阶段说明、计时启动与跨阶段推进；定向 73 passed、Node 2 passed、Ruff、
  JS syntax、diff check 通过。全量 402 passed、2 个既有静态音频 fixture 404。
- 提交 `10c805f6`、`02cd395e` 已推送任务分支与 `main`；CI `31261278421`、任务分支 CI
  `31261069712`、部署 `31261278408` 成功。生产业务代码包含 `02cd395e`、服务 active、5002 仍为
  1 worker/gthread/6 threads，近五分钟无错误。
- 六套生产 definition 均为 R/L/W/S 和预期秒数；正式听力 OGG Range 206。生产浏览器确认音频自动播放、
  播放时隐藏题目、播完显示题目且状态保存无假警报。本次没有数据库迁移。

## 2026-08-08 TOEFL v2 教师批改、学生复盘与 2026 评分边界（已部署）

- 提交 `0dd91fd2`、`3c51e96d`、`e27092eb` 已推送任务分支与 `main`。教师批改、学生历史/复盘、私有录音鉴权播放、草稿/发布/重开和乐观锁闭环已上线。
- 已将四类口语/写作人工题收紧为服务端固定 0–5 整数，取消教师可编辑满分；新增四类 2026 rubric 的简洁中文锚点、关注项和 `rubric_code` / `rubric_version`，并补幂等 SQLite 迁移。未知 manual task 保持 pending，不写入未知 rubric。
- `/report` 保留旧 objective 字段，新增 `practice_breakdown.by_subject`：Reading/Listening 使用 definition/answer key 的实际 eligible_total，仅展示本站练习答对数、正确率和错题；OG 测 R=50/L=47，P1 测 R=40/L=34。Writing/20、Speaking/55 只在人工评分齐全后展示。
- 最终 TOEFL 测试 70 passed；变更文件 Ruff、JS syntax、Node 14 项、diff-check 通过。全量 pytest 398 passed、2 个既有音频 fixture 404。生产库先备份为 `app.db.bak-20260808-toefl-review-v1` 再迁移，迁移前后完整性均为 `ok`；生产没有历史 response 需要回填。
- CI `31252331389`、任务分支 CI `31252329005`、部署 `31252331391` 均成功。生产业务代码包含 `e27092eb`、服务 active、5002 保持 1 worker/gthread/6 threads；公网目录与 OG 开考页真实浏览器冒烟通过，9 套/965 题和设备门禁正常、控制台无错误。生产暂无已交卷新版 attempt，未生成测试学生数据。

## 2026-08-08 四维词汇掌握与 context_use v1（本地未提交/未发布）

- 在独立工作树 `9478/studytracker` 完成新任务 opt-in 的四维状态、长期复习队列、sense 归并、
  词书目标/课程体系回填、老师目标选择和小程序逐题模式；旧任务保持原链路。
- context_use v1 仅使用结构化资料生成例句挖空、搭配选择、句意词义选择、搭配补词；题面/答案分栏，
  服务端首答判分，选择题答后才返回纠错标签。听力题通过 word-id 音频/TTS，不在快照给目标词。
- 已用生产只读副本的再副本验证首迁/二迁：原库 194 本、18,410 词条、3,157 任务且
  `quick_check=ok`；goal/course 回填数量正确、历史任务不升级、二次 hash 不变，旧表索引和首答
  partial unique 已落库。生产库没有被修改。
- 全量映射资料审计为 188 本/16,181 词条，15,979 条可安全出 context 题；四题型生成数为
  13,470/13,879/15,975/12,280，choice 四项/唯一答案和 fill 零残留检查通过。ID188 仍有
  195/922 条需人工清洗，另有 7 条特殊表达失败关闭。
- 本轮补齐独立 Today review：四张 session/item/attempt/settlement 表、跨书最多 20 题、服务端
  题目快照与答案隔离、首答/领取/结算幂等、错误 +24h 与 1/3/7/14/30/60 天复习、首页入口、
  新版任务 mandatory preflight 和 daily clearance。active session 不能放行 queue，伪造
  `reviewDone=1` 也不能放行；settled 后当天第二个任务可进，剩余 due 保留。
- 主审进一步收紧：强制批次不能由客户端降到 1 题；首答立即更新状态并以答题时刻计算 +24h；
  错词和未启动 stage 0 分开排序；听力 meaning recall 保留音频提示；首答唯一索引、queue token、
  原子 settling 和跨午夜 clearance 已补齐。自主复习页改用严格键盘并支持数字/`é`，补 audio→中文、
  context 目标词、多标签返回与 queue 竞态跳转；全答未 settle 的会话不会从首页消失。
- 在生产只读副本的再副本上验证四张自主表和首答 partial unique：二次迁移 hash 不变、
  `quick_check=ok`、历史行数 0。四维/自主复习 Python 41 项，legacy/dictation/小程序结构 66 项，
  合计 107 项；3 个 Node 脚本、编译、3.10 grammar、Ruff、JSON 与 diff check 均通过。当前机器
  无独立 Python 3.10.12；未 commit、push、部署或上传小程序，未做教师网页完整 POST、微信真机、
  生产接口或并发压力验证；生产数据库没有修改。

## 2026-08-03 刷题页姓名绑定模考历史修复（已部署）

- 根因：刷题页姓名验证和今日任务使用 `practice_student_name`，新模考接口却只接受正式账号 profile 绑定或
  当前单场 token；接口 401 后前端会隐藏整块“我的模考”。生产库中的目标学生实际已有已交卷模考，数据未丢。
- 修复：匿名姓名绑定可读取唯一 active profile 的全部本人模考；已登录但尚未直绑 profile 的学生可显式切换姓名
  后按同一规则进入；正式账号直绑优先，教师/管理员不回退，同名 active profile 歧义拒绝。
- 模考相关 48 项测试、Ruff、diff-check 通过。提交 `9a503252` 已推送任务分支和 `main`；CI
  `30810970416`、部署 `30810970394` 均成功。
- 生产业务代码已包含 `9a503252`、服务 active、5002 与 1 worker/gthread/6 threads 未变；真实姓名绑定冒烟已从
  401 改为列表 200，返回本人已交卷记录，复盘详情 200。未记录学生内容、Cookie 或 token。

## 2026-08-03 网页模考教师批改与学生复盘闭环（已部署）

- 在 `codex/mock-exam-review-web` 上完成第一阶段网页闭环，并先 rebase 到
  `origin/main@f5a7b2c7`；保留主线学生逐题复盘组件、答题状态隔离和 TOEFL 发布内容。
- 教师端支持草稿、Task 1/2 四项评分、half-up 计算、修改稿、分题/三科点评、发布与重新开放；签名 capability
  与短期 scoped 编辑会话独立于学生 token。自动保存使用 revision + queued save/publish，发布失败可重试且不会卡死。
- 学生端 token 复盘与 `/practice` profile/当前模考浏览器授权入口复用同一 context；只有已发布教师反馈可见，原文只读。
  登录学生必须有绑定的 `StudentProfile.user_id`，匿名刚考完只由签名浏览器 session 锁定当前单场。
- 新增自包含、可提前运行的 SQLite 迁移：
  `.venv/bin/python scripts/migrate_mock_exam_review.py --database /path/to/app.db`。只按唯一 active profile 回填，
  deleted/歧义不猜，重复执行安全；生产操作仍需先备份数据库。匿名 session 额外绑定 access-token proof，
  `SECRET_KEY` 从环境读取，session cookie 为 HttpOnly/SameSite=Lax，Secure 由环境布尔值控制。
- 补齐后台 JSON POST、capability HTTPS scheme 和学生复盘隐私响应头。目标 review/migration/config 用例 45 项通过；
  Jinja、Ruff、Python 编译、diff-check 通过。官方全量 unittest 354 项中 2 个既有音频 fixture 404、1 个既有 TOEFL
  模块因环境没有 pytest 无法导入；CI `30757325387` 与部署 `30757325373` 均成功。
- 实现提交 `a41d79ee`、审查修复 `431a186a` / `f45f3520`、下拉契约修复 `4f4fefd3` 已推送任务分支和
  `main`。生产发布前备份 `app.db.bak-20260802-mock-review` 并通过完整性检查；迁移首次回填 8 场、第二次
  0 变更、无歧义或缺失。生产配置随机 `SECRET_KEY`、Secure cookie 与固定 HTTPS scheme；旧网页 session
  需重新登录一次。
- 生产 HEAD `4f4fefd3`，服务 active，5002 `/practice` 200，gunicorn 保持 1 worker/gthread/6 threads；
  学生 token 复盘与无登录教师批改页真实冒烟均通过，测试教师链接已撤销。家长端未接入；未记录任何
  token、Cookie、密钥或学生隐私。

## 2026-08-02 学生端模考逐题复盘入口（已部署）

- 新增 token 隔离的学生复盘路由 `/exam/<exam_id>/session/<token>/review`；只有整场状态为
  `submitted` 才加载题库和答案，未交卷会退回考试流程，错误 token 返回 404。
- 学生成绩页新增「查看逐题复盘」入口；学生复盘与教师后台复用同一套题干、答案、对应原文、全文、
  解析和写作图表组件，避免两端显示能力继续分叉。Task 1 图表也直接补到学生成绩页。
- 实现提交 `bdb76d57`、学生入口提交 `efc0896f` 已推送任务分支与 `main`；CI
  [30740988787](https://github.com/KB77GG/studytracker/actions/runs/30740988787) 与生产部署
  [30740988779](https://github.com/KB77GG/studytracker/actions/runs/30740988779) 成功。
- 验证：模考复盘相关定向 Python 34 passed，Ruff、全部 Node 与 `git diff --check` 通过；生产服务器
  HEAD `efc0896f`，`studytracker.service=active/running`，`127.0.0.1:5002/exam/8` 返回 200，学生成绩页
  已输出复盘入口与 Task 1 图表，错误 token 返回 404，图表静态文件返回 `200 image/png`；gunicorn 保持
  `workers=1 / gthread / threads=6`。

## 2026-08-01 模考复盘上下文、答题隔离与 NOT GIVEN 误判修复（本地已完成/未部署）

- 独立工作树 `/Users/zhouxin/.codex/worktrees/mock-exam-review-isolation/studytracker`，分支
  `codex/mock-exam-review-isolation`，基于 `origin/main@3d5a74fd`；主工作树及其未跟踪文件未改。
- 复盘页补完整题组题干、题目选项、题目解析、逐题定位原句；听力按题目时间戳定位 transcript，
  阅读读取 central sentence，并支持按 Section/Passage 展开完整听力原文或阅读文章；写作 Task 1
  同时显示题库图表，并可点击查看原图。
- 根因修复：模考听力草稿原按浏览器旧 `listening_student/guest` 键恢复，阅读还会读取普通刷题的
  最近提交；现改为严格按模考 `session_token` 隔离，模考模式跳过普通练习历史，阅读增加同会话草稿恢复，
  成功交卷后清理本会话草稿。
- 发现并修复独立判分缺陷：部分题库把 `NOT GIVEN` 拆成 `key=NOT/text=GIVEN`，旧判分器不认识
  `NOT`。新前后端统一映射；教师打开成绩列表/复盘时只对可明确识别的这类历史误判幂等重算。
  剑21 Test4 截图答案由旧 32/40 校正为 37/40，真实错题为 Q18/Q23/Q37。
- 验证：定向 Python 30 项、全部 Node 测试、Ruff、Black、模板双模式渲染和 diff check 通过；
  剑21 Test4 Task 1 图表静态请求返回 200 `image/png`；
  Chrome headless 1440px 实际渲染复盘页，题组、答案表、逐题原句/解析和阅读/听力两科布局正常；
  Python 全仓 327 项中 325 通过，2 个既有静态音频 Range 测试因独立工作树缺 mp3 fixture 返回 404。
- 本地任务分支已完成；未 push、未部署，生产会话尚未变更。上线后首次打开考试 8 成绩列表即可触发窄范围历史修正。

## 2026-07-29 三套 TOEFL 2026 正式刷题流程（已部署）

- 已将 `2026-01-27_A`、`2026-01-28_A`、`2026-01-28_B` 从线上 preview 升为正式题包；每套 120 题、0 blocked，目录显示 `published / 正式门禁：通过`。旧 `data/toefl_practice` JSON 和旧版路由未修改。
- Speaking 重建为 11 个原子题组：Q1–Q7 Listen and Repeat 为 0 秒准备 / 12 秒录音，Q8–Q11 Take an Interview 为 0 秒准备 / 45 秒录音；两阶段 180 + 300 = 480 秒。Q1/Q8 cue 包含任务说明与场景，其余 cue 只播放当前题。
- cue 由三条原始 MP3 的逐词时间戳生成，门禁要求范围在音频时长内且对齐置信度 ≥0.96；公开 definition 不再下发口语原文。页面单次点击后自动播放、录音、限时停止、上传并进入下一题；服务端拒绝跨题、超时和正式模式第二次录音。
- 用户明确免除额外四科来源终审，manifest 以 `owner_authorized` 记录这项发布授权，没有伪写四科 review 为 approved。三套严格 `--require-release-ready` 均为 120 questions / 0 errors / pass；七套结构与来源校验仍全部通过。
- 音频无需重复上传：线上 9 条 listening/speaking MP3 均返回 Range 206；三条 speaking MP3 的线上 SHA-256 与本地来源逐一一致。
- 验证：相关 Python 30 passed；全部 Node 14 passed；全仓 Python 329 passed，另有 2 个既有 `tests/test_static_audio_headers.py` 因本 worktree 缺少静态 fixture 返回 404；相关 Ruff、JS syntax、Python compile 和 diff check 通过。
- 发布提交 `a6d20e4a` 已推送任务分支与 `main`；并行的 `fd711f1c` 已保留。CI [30416264782](https://github.com/KB77GG/studytracker/actions/runs/30416264782) 与生产部署 [30416264768](https://github.com/KB77GG/studytracker/actions/runs/30416264768) 成功。服务器 HEAD 为 `a6d20e4a`，`studytracker.service=active`，监听 `127.0.0.1:5002`，gunicorn 保持 `workers=1 / gthread / threads=6`。
- 生产浏览器已验收三套目录、正式门禁、Speaking 单项入口和前端脚本，无 console error/warn；出于不采集环境音，未在自动化浏览器中授权真实麦克风。下一步应由登录学生在真实设备完成一遍 11 题录音，再验收教师人工批改闭环。

## 2026-07-27 模考后台「复制链接 + 逐题复盘」与综合分进位修复（已部署）

- 起因：配完卷只能进考试页手动抄网址；教师端看不到学生做题详情。
- 模考列表页新增「复制链接」「复制邀请语（含 pincode 与使用说明）」，剪贴板 API 失败时回退
  execCommand；列重排为 ID/名称/配卷/Pincode/状态/分发/操作，按钮竖排不再被挤出可视区。
- 新增 `api/mock_exam_admin.py`（`/admin/mock-exams/<id>/sessions` 成绩列表、`/sessions/<sid>`
  逐题复盘）+ `services/mock_exam_review.py` 纯逻辑。复盘直接读交卷时写入的 `*_results_json`，
  **不重新判分**，按 section/passage + 题组展示 学生答案/正确答案/判定，支持「只看错题」；
  写作显示原题 prompt + 原文 + 词数（仍人工评分）。时间统一按北京时间展示。
- 修复既有算分缺陷：综合分原用 `round()`（银行家舍入），平均 6.25 会显示 6.0。按雅思口径
  （.25 进半分、.75 进整分）改为 half-up，学生成绩页与复盘页共用 `mock_exam_review.overall_band`。
  这会**改变历史会话页面上显示的综合分**（库里不存综合分，每次渲染时算），只影响 .25 的情形。
- 验证：本地 seed 两条会话浏览器实测三页正常、复制按钮真实点击成功、只看错题隐藏 24/77 行、
  控制台 0 error；新增 13 项单测；全量测试见当次记录；ruff/black 通过；验证数据已清理。
- 后续可做：成绩导出 CSV。

## 2026-07-27 TOEFL 目录状态语义澄清（本地提交，未 push / 未部署）

- 在 `codex/toefl-student-workbench` 追加实现提交 `3b1d4fd0`：目录卡片把 manifest 的 `publish_status=ready` 显示为“题包审计：ready”，并单独显示“正式门禁：未通过/通过”（由 `release_ready` 决定）。没有修改数据、其他页面、生产或小程序。
- 页面测试新增断言：非 release-ready 套题出现“题包审计：ready · 正式门禁：未通过”，且不出现含混的“发布状态：ready”。
- 验证：`tests/test_toefl_mock_v2.py` + `tests/test_toefl_mock_frontend.py` 20 passed；Ruff 和 `git diff --check` 通过。当前分支仍未 push。

## 2026-07-27 TOEFL V2 终审四组问题修复（本地提交，未 push / 未部署）

- 在 `codex/toefl-student-workbench` 追加提交 `cb268bb9`，没有 push、merge、生产部署或小程序发布，也没有修改已发布 JSON。
- 修复 Listening `back_policy=disabled` 被服务端放行、Writing 子 phase 回退重置计时、audio state PUT 后 resume 丢失、Reading M2 修改 M1 答案四项缺口。
- 服务端现在保存 per-phase `phaseTimers`，只恢复已访问 phase 的 snapshot；audio state 仅允许 Listening phase 和 `ready/skipped/played` 布尔白名单，preview 外禁止 skipped；答题只接受当前 phase。
- 将快速输入 flush 抽成实际被前端使用的 `static/js/toefl_response_queue.js`，Node 行为测试验证 pending/in-flight 等待、失败传播和重试值保留。
- 终审复现结果：Listening forward 200 / forbidden back 409；audio PUT 200 / resume persisted True；Writing `100 → 420 → 100`，再次前进/返回不回满；past-module response 409。
- 验证：TOEFL v2 + 旧兼容相关 72 passed；Node queue 2 passed；全仓 323 passed，另有 2 个既有静态音频 fixture 缺失导致的 404 失败；Ruff、JS 语法、Python 编译和 diff check 通过。
- 下一步仍是 source review、音频发布、Speaking timing 证据和真实设备/账号 QA；正式 release gate 通过前不得部署。

## 2026-07-27 TOEFL V2 学生端工作台重建（本地提交，未 push / 未部署）

- 在 `codex/toefl-student-workbench` 上从 `5801849c` 继续，完成提交 `281ca626`；没有 push、merge、生产部署或小程序发布，旧 TOEFL 路由保持并行可用。
- 重建学生端流程：套题目录、考前门禁、科目选择、Speaking 麦克风测试、Reading / Listening / Speaking / Writing 工作台、resume、完成与 staging 报告。服务端收紧权限、状态迁移、倒计时、M1 route-m2、完成后只读、题型校验、录音上传隔离和 `returnTo` 安全路径。
- Reading/Listening 继续 definition-driven；Reading 18/9 分钟，Writing 7/7/10 分钟；Listening 对 `local_source` 音频明确显示缺口，不使用错误音频或静默完成；Speaking 无题级可验证 timing 时正式模式阻断。报告排除 blocked/manual 客观题分母，manual 为 `pending_teacher_review`。
- 新增前端/API 测试覆盖快速输入 flush、重复 token、单项模式、resume、计时防篡改、M2 route 绕过、录音题型和 public definition 脱敏。
- 验证：相关 16 项通过；TOEFL v2 + 旧兼容相关 69 项通过；全仓 320 项通过，另有 2 个既有静态音频 fixture 缺失导致的 404 失败。Ruff、JS 语法、Python 编译和 diff check 通过。
- 浏览器 fresh session 已验证目录、桌面/移动布局、Reading 快速输入保存与刷新恢复、Listening 音频缺口显式跳过、Writing 重复 token；控制台无 error/warn。真实麦克风权限和录音设备 QA 尚未完成。
- 下一步：真实学生/教师账号权限与人工批改闭环、发布音频、补齐 Speaking timing 证据、完成四科人工 review；真实 adaptive 分支仍无证据，不能实现。正式 release gate 通过前不得部署。

## 2026-07-27 TOEFL 七套 v2 整合、证据清理与新 spec 运行层（本地未提交、未部署）

- rescue worktree 已整合 7 套 / 840 个原子题，不改写旧的已发布 JSON。逐页复核原来的 18 个
  blocker 后，11 个题目由原题页、完整源文本或听力原文恢复；剩余 7 个无充分证据，继续 blocked。
- 当前逐套 blocked 为 4 / 1 / 1 / 0 / 1 / 0 / 0。七套来源哈希和结构校验全部通过；
  严格发布门禁七套仍全部阻塞。`2026-01-27_A`、`2026-01-28_A/B` 虽 0 blocked，
  仍因四科人工审阅 pending 不能发布。
- 1 月 28 日 A 卷 Reading M2 Q6 与 Listening M1 Q24 的答案 PDF 和其他来源冲突；
  修复分别采用能还原 `elaborate` 的完整源文本和明确要求 credited sources 的听力原文，
  并在私有答案证据中排除冲突的答案 PDF。
- 新增 `/toefl/mock` staging 目录、public definition、服务端 attempt/response 状态、增量保存、
  刷新续考、M2 路由、录音、完成与报告 API；流程按 Reading→Listening→Speaking→Writing。
- 当前来源只有一个可信 M2，路由明确返回 default，不编造 easy/hard；题数按每套 definition，
  不强行套用 spec 中的示例题数。
- 相关自动化 45 项通过，Ruff、JS 语法与 diff 检查通过；浏览器实测目录、开考、18 分钟
  Reading M1 计时、段落内联填词、快速连续两题保存/刷新恢复、M2 禁止跨模块回退、`returnTo`
  和 Q33=C，控制台 0 error。
- 当前未 commit/push、未部署；音频未进发布存储，七套仅为 staging 预览。下一步先完成全量
  回归与真实账号 QA，再逐套完成人工来源复核和剩余 7 个 blocked 项抢救。

## 2026-07-27 TOEFL Q33 双证据恢复与 v2 staging 门禁（任务分支同步）

- 在独立 `codex/toefl-rescue` worktree 从 `f2b54c00` 继续并随任务分支同步；未合并 `main`、未部署。
- `2026-01-21_A` Reading M1 Q33 已按题卷第 7 页恢复完整题干/四选项，按答案 PDF 第 1 页确认 C；
  两个来源 SHA-256 匹配既有来源档案。现有 `data/toefl_practice` 发布 JSON 零改动。
- 建立 `data/toefl_practice_v2/2026-01-21_A` staging：120 个原子题，103 auto、13 manual、
  4 blocked；公开内容与私有答案分离，Q33 记录题卷页和答案页双证据。
- 接入本地 v2 重建契约/schema/builder/validator，并补真正的 `--require-release-ready` 门禁；
  四科审阅状态直接复用 `data/toefl_quality/source_profiles.json`。
- 结构/来源校验 0 error，相关 38 项 unittest 通过；严格发布门禁按预期 exit 1，因为 Listening
  M1 Q15/Q18/Q21、M2 Q9 仍缺选项，且套卷/四科审阅状态尚未达到发布条件。
- 本地另一工作树已有 7 套 v2（840 题，合计 18 blocked；仅 `2026-01-28_B` 为 0 blocked 候选）。
  后续应把 rescue 来源审阅门禁作为所有 v2 包的统一上线前置，不能只看结构 validator。
- 下一步：独立复核 v2 候选恢复的 Listening M1 Q7、M2 Q3，再处理四道 source-blocked 听力题。

## 2026-07-26 TOEFL 题库抢救启动（任务分支同步，保留 50% 额度次日接力）

- 用户决定按“一套一套抢救、人工审阅后再上线”的方式完整重做 TOEFL 模考，目标流程见未跟踪的 `docs/TOEFL_MOCK_FLOW_SPEC.md`。
- 本次只完成题库质量门禁和 `2026-01-21_A` 来源结构档案，没有修改现有题库、刷题前后端、数据库或生产。
- 新增 `services/toefl_bank_quality.py`、`scripts/audit_toefl_practice_bank.py`、`tests/test_toefl_bank_quality.py`、`data/toefl_quality/` 和 `docs/toefl_quality_audit.md`；仅随 `codex/toefl-rescue` 任务分支同步，不触发生产部署。
- 全库审计：47 套/143 科/2,863 题目对象；32 套 published 但仍 partial；50 道非完整四选项、99 个自动题缺答案、13 套听力 M1/M2 共用同一整段音频；严格门禁下 0 科可直接发布。
- 第一套源 PDF 页级结构已核对：Reading 35+15、Listening 32+15、Writing 12、Speaking 11。它与 wofo spec 的 Listening 18+16 有冲突，后续引擎必须 definition-driven，不要强行裁剪来源题。
- 第一套当前阻塞：Reading 缺 Q33；Listening 缺 M1 Q7/15/18/21 与 M2 Q3/9；Writing 7 道组句词块无法构造答案；四科均待人工批准。
- 验证：相关 33 项 unittest 通过，ruff 通过，`git diff --check` 通过；`--require-release-ready 2026-01-21_A` 按预期退出 1 并报告 14 项 critical/high。
- 用户要求本次最多使用 50% 可用额度，剩余留到次日在另一台电脑继续；精确文件、命令和下一步见 `docs/CODEX_HANDOFF.md`。

## 2026-07-24 听写严格拼写首答恢复与结果态修复（后端已部署，待小程序发布）

- 根因：任务首答 attempt id 是稳定幂等键，服务端会正确保留旧首答成绩，但旧幂等响应没有返回历史答案；前端又把本次输入和历史判定拼接，导致“本次输入正确却显示错误”。
- 修复：服务端响应新增 `student_answer` 与首答快照字段，任务队列返回已完成词的首答答案/判定；前端恢复优先使用服务端队列，幂等/重试结果用同一条记录的答案与判定映射，丢本地进度后从首个未首答词继续。没有开放学生重开改分入口，正常首答仍不可改写。
- 结果态继续仅收起严格英文键盘的输入控件，播放按钮保持不压缩；compatible/native、中文模式、音频、自动复习、教师授权、申诉和 finalize/queue_incomplete 流程未改语义。
- 验证：定向服务端 + 小程序结构 38 项通过；全量 Python 295 项中本次相关用例通过，另有 3 项既有静态音频 fixture/Accept-Ranges 测试失败（测试音频未在该工作树提供，未改无关静态链路）；全部 Node 测试通过，`git diff --check` 和提交检查通过。
- 发布：实现提交 `d890cfa4` 已 commit/push；GitHub Actions [30082924695](https://github.com/KB77GG/studytracker/actions/runs/30082924695) 与后续状态提交的 [30083176762](https://github.com/KB77GG/studytracker/actions/runs/30083176762) 均成功。生产已部署包含 `d890cfa4` 的 main，`studytracker.service` active，`/listening/tests` 在 5002 返回 HTTP 200；gunicorn 已核验 `workers=1`、`gthread`、`threads=6`。后续仅文档提交不改变业务代码。
- 当前状态：小程序尚未上传、提审或发布。无关未跟踪的 `data/reading_study`、`prototypes/`、`docs/dictation_input_policy_proposal.md`、`docs/dictation_strict_result_layout_fix.md` 等继续保留且不进本次提交。

## 2026-07-24 模考分部导航修复（消除提交按钮误触）

- 问题：模考听力(4部分)/阅读(3篇)科目内，右下角常驻橙色"提交并结束"按钮，做完一部分想翻页却容易误触直接交卷；翻页只能靠顶部标签或底部题号。
- 修复（纯前端 `templates/listening/test_practice.html` + `reading/test_practice.html`）：右下角按钮改为分部感知——非最后一部分时为蓝色「下一部分 →」（点击只翻页、无弹窗、无判分），仅在最后一部分变橙色「提交并结束 X」（保留二次确认）。销毁性操作只在真正末部分出现，误触点消除；顶部标签/底部题号跳转也同步按钮状态；超时自动交卷、普通练习页零回归。
- 浏览器实测：听力4部分/阅读3篇逐部分推进、三条导航路径同步、末部分确认取消不提交、非模考页无影响，控制台零错误。

## 2026-07-24 剑21 听力刷题数据修复（题干缺失 + 点题跳转错乱）

- 根因均为 idictation 剑21 新书源数据录入差异：①多选组题干只存在 `collect_option.title`、组级 `title` 为空（波及全 4 套共 13 组，不止用户报的 3 个 part）；②题目级 `start_time/answer_sentences` 全空 → 点题跳 0:00（波及全部 160 题）。
- 修复在 `build_listening_test_practice.py` 数据层：组题干回退 `collect_option.title`；时间第四级回退解析 `ai_central_sentences.location_sentence` 句索引（160/160 可解析），合成剑20 形状的 `answer_sentences`。只重建剑21 四套 JSON，剑4-20 与精听文件零触碰，前端零改动。
- 验证：两项扫描清零；3 题 whisper 截段转写抽验定位正确；精听时间轴独立验证本来就准确（0.95-0.99 相似度），不在修复范围。

## 2026-07-23 单词任务键盘可用性修复（本地未发布）

- 强化拼写已按 Sage Path 参考图重做生产界面，保留品牌头、成长路径进度、中文释义、中央重听、方格答案区和清新背景；没有“严格拼写”、常驻教师授权提示或首字母预填。单字符方格的当前输入位只保留琥珀色描边，不显示容易错位的闪烁竖线。
- 强化拼写中央只有一个重听入口；强化记忆和词汇复习使用页面原有播放入口。共享键盘只负责字母、退格、确认、重试、跳过和下一题。
- 键盘字母改为小写并用独立文本层做光学垂直居中，确认键铺满宽度；背景资源压缩为约 104KB JPEG。强化记忆页继续使用“题目卡 + 底部键盘”稳定分区。
- 覆盖 320×568、390×844、768×1024 开发者工具模拟尺寸；390×844 初始方格全空，手动点击 `c`、`o` 后只显示真实输入，最终普通编译 0 error。
- Python 全量 294 项、最终相关 Python 21 项、仓库全部 Node 测试 12 项通过；阅读/听力页面的全仓范围检查无键盘引用；视觉 QA 见根目录 `design-qa.md`。
- 临时 QA 页面分支和开发者工具编译条件已移除；当前没有 commit / push / 小程序上传，后端与数据库无变更。下一步是真实学生账号真机回归后由用户手动上传。

## 2026-07-22 三科模考上线 + 教师材料布置启用

- **三科模考**（commit `a9799065`）：模考在听力/阅读之外新增写作科（60min、Task1/Task2、自动存稿、截止自动交卷、不自动判分留老师评）。写作题库剑4–21 共 72 套已构建入库（`static/writing_tests/`，Task1 图表图齐全）。旧两科模考零回归。
- **教师按材料布置剑雅阅读**：生产 MaterialBank 已导入剑4–21 全量 **216 篇 / 2880 题**（type=`ielts_reading_practice`）。入口在 web 后台 `/materials` 与 `/tasks`（小程序端无需发版，学生端消费已有任务流）。
- 生产已执行：`scripts/migrate_mock_exam_writing.py`（幂等补列）；库备份 `app.db.bak-20260722`。
- 修复昨日遗留：剑21 听力 Test2 题目配图漏提交（已补）；`test_practice_tables` 计数 193→196。
- **下一步/待办**：老师实际建一场剑21 三科模考做真人 QA；可选项——写作 AI 预评分接入（评分 skill 已有，未接）；模考结果页总分目前只平均听力+阅读。

## 2026-07-21 剑桥雅思21 听力阅读导入上线

- 剑21 听力 4 套（整卷刷题 + 精听 16 section + 16 mp3）与阅读 4 套（整卷刷题 + catalog 全量重建）导入并部署（commit `9607915a`）。数据来自 idictation.cn 既有流水线，跑法与坑位见 [docs/IMPORT_PIPELINES.md](IMPORT_PIPELINES.md)。
- 生产手动步骤（git 外）：16 个 mp3 scp 到服务器 `static/listening/`（mp3 在 .gitignore）；阅读 raw 数据在服务器 `/tmp/idict_reading_raw.json`。
- 生产库备份：`app.db.bak-20260721`。
