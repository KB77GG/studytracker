# 充值恢复与剩余搭配复核（2026-12-03）

用户完成充值并要求继续。本轮生产实际调用Qwen成功，随后复核先前1,099条未补译内容，新增746条中文，累计13,339条生效；2,487条原中文说明保留，353条原文/语义仍需核查。只更新独立展示译文列，未改原英文、出题、判分或学生进度；未迁移schema、重启/部署服务或上传小程序。

## Git与环境

实施树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`，分支 `codex/vocabulary-collocation-zh-20261202`；开工04e53f8c clean。本轮fetch发现其他任务已推进main，先fast-forward到0259a37d1ebe34fb9f7f6acef1a77ed4ed7e95b8，未覆盖其任务管理改动。生产业务HEAD为a39e9c1b78f34f6b2e27677b566aab8570cf188d，属于此前其他任务部署，本轮59项只读运行/代码/公网资源/鉴权核验通过。

原资料树 `/Users/zhouxin/Desktop/studytracker` / main@6ded77d24586327ad94e151e172ae4811b4a2eed 保持8M/27顶层U/0 staged；只增量镜像两交接，保留并行助教跟进方案及其记录。其余6M与本任务基线SHA一致。新操作工具、证据、维护手册/入口与两交接为本轮文档变化，无产品变化；以skip-ci提交推任务分支及main，最终文档HEAD用git log核对，不触发新部署。

## 校对依据与结果

- 新鲜只读导出确认1,099条来源指纹与旧异常清单相同、译文列全为null；去重1,087组、109批。只传必要词汇字段，使用服务器原凭据就地HTTP调用，未复制密钥或读取学生表，无本地重模型。
- 前两次20词校准发现旧审核理由会诱发沿用误判，同时模型有将错误斜杠结构猜补为正确英文的问题。最终提示只提供候选中文，明确不能补写原英文，要求短理由；每词先复核，再用独立请求审查通过者。两次校准缓存保留，不计作最终通过证据。
- 0056批的第二轮响应两次未通过结构校验，保留失败记录后按单词拆为10个独立请求，全部取得两轮结果；合并checkpoint保留isolated_retry标记。未把失败、格式错误或未审输出批准。
- 模型共通过799个唯一候选，Codex逐条审读全部799条，另剔除63个原文/语义仍可疑的候选；95个短语修正规则实际修正91个词条。最后736个唯一来源映射为746个词条/146个词书。不是老师人工全量复核。
- 修正示例：solar system→太阳系、advance technology→推进技术、smoke heavily→大量吸烟、documentary evidence→书面证据、part-time student→非全日制学生。排除示例：punch a punch、main/exit entrance、误用telegraph为telegram等。完整决策见agent-decisions.json，353条待办见remaining-exceptions.json；不能据此断言353条全部有错误。
- 对不确定术语查证后再处理：[Cambridge tarantula](https://dictionary.cambridge.org/dictionary/english-chinese-simplified/tarantula)支持保留“狼蛛”；[Adobe色彩说明](https://www.adobe.com/jp/creativecloud/design/discover/secondary-colors.html)支持tertiary color为三次色，未保留“三原色”误译。coverage.model_usage仅为已记录的主批成功请求小计，不含校准、失败响应与拆批重试，不能当账单总用量或费用。

## 导入与可复现验证

746条before/after journal先冻结，SHA `ec6aff87a55593f7b4a9d3f87e2313bbd9e372a40acf1e896158980dbaafd1ed`。词汇专用合成库演练dry-run746/apply746/repeat0+unchanged746/rollback746通过，353个未选词条及已有译文哨兵不变。

生产按146书短事务导入746、0冲突/invalid；重复dry-run0变更/746 unchanged。本轮开始的旧字段SHA为 `b53581c00b9f324838317abb4329f1afbad110fd7c5cf4ecd2f61327becf313b`，本轮前后完全一致。它与上一轮的cf5494…不同，差异发生在两轮之间，未查原因或覆盖期间其他改动，不宣称自上一轮以来全库未变。

累计读回原12,593及新增746条，13,339条全部精确匹配journal、来源指纹和display_items，未出现清单外写入；187词书。生产59/59通过、active/running、NRestarts0，仍1worker/gthread6/5002。未登录真实学生作答或验收真实教师UI；本轮没有改变前端布局，原窄屏验收保留。

以下在实施树根执行：

```bash
TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_vocabulary_collocation_glosses -q
TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/test_recheck.py -q
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/rehearse.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/verify.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head a39e9c1b78f34f6b2e27677b566aab8570cf188d --samples
```

分别9、3测试通过，合成演练通过，13,339逐条检查与59运行检查通过。定向ruff/black和git diff --check通过。回归日志有既有sqlite ResourceWarning，不掩盖为无警告。未重跑产品未变的整套CI/浏览器，也不将旧版CI等同本轮新增验收。

生产实际使用同库的import_books.py，命令：

```bash
/root/apps/studytracker/.venv/bin/python3 /tmp/collocation-recovery-20261203/import_books.py --input /root/backups/collocation-zh-20261203/recovery-20261203/reviewed-import.json --database /root/apps/studytracker/app.db --output /root/backups/collocation-zh-20261203/recovery-20261203/import.json --apply
```

不带--apply的dry-run、repeat使用各自新输出路径。上述命令已执行，不重复覆盖输出或重建journal。

## 归档、回滚与下一步

本机忽略目录 `tmp/collocation-recovery-20261203/` 保存新鲜来源、固定jobs、109最终checkpoint、校准/失败/拆批记录、审读候选与journal；整个缓存压缩包及journal/manifest/待办已存服务器私有 `/root/backups/collocation-zh-20261203/recovery-20261203/`，目录0700、文件0600，归档SHA已核验。原始第一轮全库备份和journal仍完整保留。Git只存无凭据、无学生信息的词汇审核和验证证据，不存账户金额/支付资料。临时云请求进程已退出，本轮没有创建.venv链接或本地测试服务。

如获回滚授权，用生产 `scripts/backfill_vocabulary_collocation_glosses.py rollback` 指向本轮journal，先dry-run后--apply；只恢复匹配本批after与来源的746条新列值，原12,593条不动，不恢复整库覆盖新记录。下一位不必再充值排障或重复全量生成；教师按353条待办核对英文/语义，若改原文需另审题目与任务影响。正常自动候选生成已恢复，仍须教师确认才对学生展示。
