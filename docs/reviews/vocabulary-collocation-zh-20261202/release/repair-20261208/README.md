# 353 条审阅结果中的 315 条已上线（2026-12-08）

用户明确授权“处理完成即刻上线”。本轮按回修结果发布 142 条仅补中文、173 条英文及中文修订，覆盖 102 本词书、630 段中文。生产导入 changed=315、conflicts=0、invalid=0；重复只读预演 unchanged=315、would_change=0。原来 13,339 条中文保留，累计 13,654 条已生效。34 条原意待查、4 条移除建议仍保留原记录，未删除。

## 生产写入与保护

- 写入仅限 dictation_word.usage_pattern（173 条有变化）及 usage_pattern_glosses_json（315 条），不改词头、原释义、accepted_answers、sense、学生任务/答案/成绩/进度。
- 353 条来源字段、book_id 与来源指纹均与新鲜生产快照匹配，待填中文列全为 null。26 条展示词头与原字段不同的词条仍按 source_fields 原值保护，没有把展示文本写回词头。
- 固定 journal SHA256：681fc487902b6a7ea16446fea5f4dcebe17394f746c55e7852c7cb36ec1149d6。全部 315 条在一个短事务中先完整检查，再用六字段精确条件更新；遇任一来源/旧译文冲突整批拒写。再次执行识别目标值，条件回滚也拒绝覆盖第三方更新。
- 逐条读回315条内容与630段display_items均匹配；38条待确认全字段未变。全词库32,670条的其他列摘要、所有未选词条的英文/中文摘要前后完全一致；旧13,339条译文未变。
- 生产业务 HEAD 保持 3a36427b0f43a3a09f707e3ec4c805e9a546231d，tracked clean。上线前后各59项运行/文件/HTTP/鉴权检查通过；active/running、NRestarts0、1 worker、5002/gthread6，服务启动时间不变。没有代码部署、schema迁移或重启；数据已经即时生效。小程序没有改动、上传、提审、发布。

## 出题边界与验收

英文会参与新语境题和同书干扰选项，中文只展示。原已生成的学习/复习题面、答案和已答反馈保持原快照；173条修订英文对应的旧熟悉卡不会混入新版中文。下一次新建学习材料使用新内容，不改旧成绩或重新生成已开始题目。

315条真实候选目录检查涉及102书13,272词。142条仅补中文完成1,136次出题逐值比较；2,330份旧题、2,301份新题正确/错误评分检查通过；隔离内存SQLite真实HTTP4/4通过，禁止网络/生产app/重模型、违规0。17条因修正后不再逐字匹配旧词头而减少部分搭配框架，0条因超过100字符，0条失去全部已有语境题，默认四轮可用数仍1,220。词头清洗是另一个任务，不为维持错误搭配而回退英语。4条原英文不变的词（406/5199/6538/13582）的新题干扰项会受同书修订影响，旧题不变。详细ID和原因在 question-checks.json。

生产只读盘点：没有 draft/ready/blocked/failed 等待执行的备课安排，受影响 active=0；52条已取消历史记录命中修订范围，不重写已取消或已发布安排。资料指纹变化不会阻断当前待执行安排。该旧自动布置入口已退役，未启用服务或定时器。

## 验证命令与证据

工作目录：/Users/zhouxin/.codex/worktrees/vocabulary-collocation-repair-release-20261208/studytracker

```sh
TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_vocabulary_collocation_glosses tests.test_vocabulary_context_availability -q
TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python -W error::ResourceWarning docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/test_apply_review.py -q
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/rehearse.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/question_checks.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/verify.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head 3a36427b0f43a3a09f707e3ec4c805e9a546231d --samples
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m ruff check docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m black --check docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208
git diff --check
```

现有回归14项、安全导入13项、实际315条隔离导入/重复/回滚、专项HTTP4项及上述纯函数验收均通过。旧回归日志的SQLite ResourceWarning及SQLAlchemy弃用告警保留，不冒称无警告。未跑无产品改动的全量CI，未登录真实学生代答或新做浏览器视觉测试；布局未变，前轮表格排版验收保留。

prepare.py使用before.json与final-review.json生成journal，拒绝覆盖既有journal。snapshot.py --output接收新输出路径，以SSH只读读取指定353词条和保护摘要。verify.py需私有before/after/journal及runtime-after.json；这些在本机忽略tmp及服务器私有归档，跨电脑复跑先取私有备份，不能把上线后的词库当成旧快照。

preflight.json、backup.json、staging.json、dry-run.json、import.json、repeat.json、rehearsal.json、impact.json、question-checks.json、production-verification.json以及runtime-before/after.json为对应证据。回修详细来源和逐条决策保存在 ../../repair-20261208/，原Claude附件及初次审计、最初审阅材料已一并归档进本发布树。

## 备份与条件回滚

服务器私有目录 /root/backups/collocation-repair-20261208/，目录0700、文件0600；pre-import.db为366,858,240字节SQLite在线备份，quick_check=ok，SHA见backup.json。runner.tar.gz保存本次核验过的导入器及轻量依赖、固定journal；审阅与词汇前后快照另存审计归档。凭据未复制，生产库备份不下载、不进Git。

实际已执行的生产命令（不是待执行步骤）：

```sh
/root/apps/studytracker/.venv/bin/python3 /root/backups/collocation-repair-20261208/apply_review.py --input /root/backups/collocation-repair-20261208/reviewed-import.json --database /root/apps/studytracker/app.db --output /root/backups/collocation-repair-20261208/import.json --apply
```

如需回滚，先选全新报告路径，以相同导入器加 --rollback 预览；确认后添加 --apply --rollback。只恢复仍精确匹配本批after的两字段，不恢复整库覆盖后来学生数据。此前12月3日journal与备份保留，不覆盖。

## 工作树与发布记录

本轮新树 /Users/zhouxin/.codex/worktrees/vocabulary-collocation-repair-release-20261208/studytracker，分支 codex/vocabulary-collocation-repair-release-20261208，基线213609e2af5769e8b6eaac7da204ccb6cb44bee5，开工clean。只有审核数据、一次性发布工具/证据、维护手册及交接变更，以 [skip ci] 提交推任务分支和main，不触发代码重部署。发布记录提交 f91c6803bb0e0f0bd8dd20b90c49de67d57a230a 已推任务分支及main，远端引用一致；最终收尾文档提交以git log为准。

旧审阅树 /Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker 保持560ac95f及原两交接M、三审阅目录U；已复制审阅成果至新发布树，勿将旧基线整体合回main。原资料树 /Users/zhouxin/Desktop/studytracker 保持main@6ded77d2、8M/27顶层U/0staged；只增量镜像交接，六个非交接修改SHA保持。三树记录各自状态，新结果不能当作旧树代码已经更新。

315条发布和核验无剩余步骤。余下38条仍待原文/移除依据；17条词头与修订搭配不一致已明确记录，若后续清洗词头须另评估答案变体及历史兼容，不在本批改写。
