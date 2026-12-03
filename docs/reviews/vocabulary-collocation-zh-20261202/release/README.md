# 搭配中文释义已上线（2026-12-03）

> 后续更新：用户充值后Qwen恢复，追加746条，累计13,339条，353条待核查。以 [充值恢复记录](recovery-20261203/README.md) 为当前状态；下文为首轮发布历史。

用户在本地实现交付后回复「好，那你做吧」，本轮完成补译、校对、迁移、代码发布与分书回填。生产业务 HEAD `3d00facb8b95c847c959016ad782cac94476e70b`；后续仅追加 skip-ci 证据文档，不重复部署。

## 已生效的范围

| 有补充内容的词条 | 处理结果 |
| --- | --- |
| 12,593 | 已补逐条中文，187个词书，生产逐条显示校验全部通过 |
| 2,487 | 搭配栏原已有中文说明，保持原样，避免重复堆叠 |
| 1,099 | 原文或语义仍需核查，保留原文；清单 translation-exceptions.json |
| 合计16,179 | 188个词书，全部有明确处理结果 |

原英文搭配、核心义、例句、词条原审核状态均未改，原dictation_word全部旧字段SHA自迁移前到回填后保持 `cf5494a7110f2c2a44b74fe07cc89cfcae143ca138079224d4da19bcfd2a4a0b`。只写新增译文列，不查询或代答学生记录，不改成绩或学习进度；小程序未改、未上传/提审/发布。

网页熟悉、普通/订正/复习答后和恢复共用中英展示；新译文不参与出题/判分/任务hash。进行中熟悉材料仅在来源匹配时补中文，失效/未审回退原文。学生刷新即可获取当前版本。

## 发布与生产验证

- 工作树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`，分支 `codex/vocabulary-collocation-zh-20261202`，原基线 e9581971；产品20文件随3d00facb已commit/push任务分支和main。
- 分支 CI [47006805519](https://github.com/KB77GG/studytracker/actions/runs/47006805519) 与 main CI [47007458898](https://github.com/KB77GG/studytracker/actions/runs/47007458898) 均 overall success，test/account-provisioning/task-planner三个业务job成功。advisory lint仍报告全库格式问题；首次包含本次fixture两条import排序，已在收尾修正，未为此改动遗留全库代码。
- [Deploy47007458906](https://github.com/KB77GG/studytracker/actions/runs/47007458906) success。生产 `/root/apps/studytracker` HEAD3d00facb、tracked clean，08:57:49 CST启动、active/running、NRestarts0，实际1 worker/gthread6/5002。
- 先服务器私有SQLite备份（344686592字节、quick_check=ok），再独立加nullable列、重复迁移无增量，最后push main启动新ORM。部署脚本不会自动加本列，故未依赖自动迁移。
- 首次代码/静态/鉴权检查55/55；4reserve样本导入后59/59；全量回填后59/59再次通过。生产实际函数单条调用Qwen成功（production-qwen-probe.json）；后续云服务账务状态另见下一节。
- 4reserve先导入；全量journal dry-run为12,589将变更、4 unchanged、0冲突/invalid；按187书短事务写入后数量一致。重复dry-run为0变更/12,593 unchanged。逐条检查实际新字段、来源指纹、display_items，12,593全部匹配，未出现清单外写入。证据 migration.json、sample-*.json、full-*-summary.json、full-import.json、production-final.json、production-data.json。

## 翻译与校对事实

只读导出必要词汇字段：16,179条、29,537片段，严格来源去重15,929组/797批。服务器只运行轻量HTTP云调用，不导入app或Whisper/Kokoro；密钥留在服务器进程，未复制、打印或修改生产.env。

旧默认 `qwen3-max-2026-01-23` 真实404 model_not_found；账号模型列表及单条探针确认 `qwen3.6-plus` 可用。api/qwen.py与config.py默认已随产品修正，显式环境覆盖仍优先。证据 qwen-probe.json。

每批先生成，再独立请求语义校对；逐词检查原英文、条数、非空中文与来源。首期严格整批模式会因某一条为空或模型误拆逗号而拒整批；随后本轮批量器改为逐项中文数组，原英文由固定来源配回，异常词隔离，断点续跑。797批全部有结果；纯英文的格式疑义又以5词小批单独复核，保留每次checkpoint与错误。

Codex实际查看353个词条（含直接处理和已有中文说明），覆盖188书；23类短语的32个词条经直接修正，见 inspected-sample-ids.json / agent-corrections.json。部分术语经词典复核，例如 [intensive care](https://dictionary.cambridge.org/us/dictionary/english-chinese-simplified/intensive-care)；[occupational therapy](https://dictionary.cambridge.org/us/dictionary/english-chinese-simplified/occupational-therapy) 原职业疗法译名可接受，未把地区译名差异当成错误。模型校对及Codex抽查不冒称老师人工全量审核。

**补译末段Qwen返回HTTP400 / Arrearage（账户账务欠费），当前云端自动生成不可用。** 没有改账务、付款或绕用其他密钥；完成的候选都已保存。最后8批40词由Codex逐条直接翻译/核对，记录独立origin，不伪称通过模型二轮，见 agent-direct-review.json / qwen-account-status.json。已保存的12,593条译文正常展示；教师仍可手动编辑，后续自动生成需先恢复阿里云账户账务状态。

## 验证与边界

- 本轮重跑上层README主命令：Python3.13 **214通过**、Node **92通过**、原生3.10 **28通过**；模型默认修正后新模块9通过（重叠不相加）。
- 批量响应隔离/顺序/降级契约3通过。完整16,179条词汇只读快照在临时合成库完成12,593条同款分书dry-run、apply、repeat，旧字段不变、其他3,586行未写；full-inventory-import-test.json。
- 上轮真实Chromium13项与截图保留。另用真实较长搭配和实际组件/CSS检查320/390/768/1280px均无横溢出，见long-layout-check.json与long-collocations-mobile.png（组件测试，不冒称完整生产后台）。
- 定向Ruff/Black、JS语法、diff检查通过。没有真实学生代答或生产登录UI验收；Safari/手机真机/真实音频、老师实际使用反馈仍未验。

精确重跑入口（在实施树使用项目Python；临时.venv链接已移除，可用原资料树环境的绝对路径）：

```bash
TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/test_translation.py -q
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head 3d00facb8b95c847c959016ad782cac94476e70b --samples
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_data.py
```

生产导入实际命令为 `import_books.py --input /root/backups/collocation-zh-20261203/reviewed-import.json --database /root/apps/studytracker/app.db --output /root/backups/collocation-zh-20261203/full-import.json --apply`；同输入不加--apply的dry-run与repeat分别保存在full-dry-run.json、full-repeat-dry-run.json。该脚本从本目录临时传入服务器；原始生产脚本与输入清单保留可审计，不把报告计数JSON当作回滚journal。

## 持久化、回滚与下一步

本机忽略目录 `tmp/collocation-release-20261203/` 保存源、候选、逐批校对和before/after journal；同macOS用户可继续读。全部词汇缓存压缩包、原始备份、reviewed-import.json及异常清单也已存服务器私有目录 `/root/backups/collocation-zh-20261203/`，权限限制为root；无凭据或学生导出文件入Git。摘要见data-manifest.json。journal SHA为 `71f557b90673773f17585805a6b122142587ccb9ec01f06c5e353f17ac2434c2`。

回滚使用生产已有 `scripts/backfill_vocabulary_collocation_glosses.py rollback --database /root/apps/studytracker/app.db --input /root/backups/collocation-zh-20261203/reviewed-import.json --output <新报告路径>`，先dry-run，获相应回滚授权再--apply。只恢复仍匹配本批after及来源的值，保留后续人工改动；不恢复整库旧备份覆盖新成绩。

后续：恢复阿里云账务后先单条探针；老师依据translation-exceptions.json复核1,099条，若要改原英文需单独考虑出题/任务影响，不能为了覆盖率强制批准。两个工作树的CODEX_HANDOFF/WORKLOG已同步。业务已commit/push/deploy；收尾文档以skip-ci推两分支，最终文档HEAD用git log核对。旧资料树main@6ded77d2仅镜像交接，保留原8M/27U，没有覆盖原业务。临时本机.venv链接移除、云调用进程已退出。
