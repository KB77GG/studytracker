# 2026-12-07 表格复习与连续补做发布验证

业务提交 `c63e74e0e01e04ec4c2d95c93a9be08697da3f7e`，实施树 `/private/tmp/studytracker-followup-retrain-20261207`、分支 `codex/followup-retrain-20261207`，基线 `aa011f69`。用户已明确授权发布所有已修复内容。

## 范围与边界

复习/补做资格由服务端返回；补做明确确认历史复习；快速连续点击不再丢确认；同批重复明确提示；已完成补做的可靠祖先和旧词汇规范化补做范围不再误拦。首轮完成→昨天复习完全没做→连续三天补做的真实服务回归通过，无次数上限。未放宽独立未完成/待批改/待发冲突；截图中的多个独立旧历史不能冒称全部放行。无 schema 迁移、小程序改动、生产学生任务或答案写入。

## 验证

- 本地完整 CI task-planner：Python **320/320**、Node **113/113**。
- 完整应用隔离数据库路由与学生答题验收：**14/14**；原任务、答案与成绩快照保持，幂等重试不重复（本轮业务基线的回归，无真实学生数据）。
- 独立发布前 review：新增冲突/历史 Python **15** + 完整路由 **1** + DOM **24**，均通过（与上面有重叠）。
- 目标 Ruff/Black、JS 语法和 diff 检查通过。精确完整测试命令见 `../../CODEX_HANDOFF.md` 的本轮条目与 `.github/workflows/ci.yml` 的 task-planner/account-provisioning jobs。
- 日志仅本机：`/tmp/followup-retrain-20261207-release-python.log`、`-release-node.log`、`-e2e.log`、`-unstarted-review.log`。生产核验只读，不创建测试账号或发布真实任务。

## 错词复习只读核实

见 `wrong-word-policy.json`：线上全局开关开启，4个已生效且活跃的入组学生使用新策略，正式首次答错的词北京时间下一自然日到期；有配额与过载处理，不能保证所有错词次日全部出现。其他词汇v2学生保留错误时间加24小时的旧规则。自动布置退役和本次补做修复没有关闭或改动错词复习。

配置只读取 `VOCABULARY_ERROR_REVIEW_` 下的8个白名单键，不保存 .env、进程完整环境或学生身份。SQLite使用 `file:///root/apps/studytracker/app.db?mode=ro`、`PRAGMA query_only=ON`，查询 enrollment 总数、生效总数、关联活跃student数，均为4。4个核心服务文件线上与本机SHA一致，随发布核验再次检查。

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_error_due_next_natural_date_and_forgot_is_error tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_two_separated_review_successes_close_without_touching_mastery tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_three_failed_review_dates_pause_and_resume_after_seven_days tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_checkpoint_once_per_cohort_four_slots_and_error_capacity_reuse tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_today_first_and_overloaded_old_errors_transfer_without_deletion tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_old_errors_stay_mandatory_when_not_overloaded tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_cross_day_frozen_slot_cannot_count_for_new_day tests.test_vocabulary_error_queue.VocabularyErrorPolicyCoreTest.test_no_legacy_import_and_before_start_or_correction_ignored -q
```

结果 **8/8**，仅合成数据，不累计入本轮修复320项。

## 部署核验命令

```sh
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server '/root/apps/studytracker/.venv/bin/python - c63e74e0e01e04ec4c2d95c93a9be08697da3f7e' < docs/reviews/followup-retrain-20261207/verify_deployment.py
ssh -o BatchMode=yes -o ConnectTimeout=15 aliyun-server 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest tests.test_task_daily_conflicts tests.test_task_daily_history -q'
```

第一条检查服务器 HEAD、tracked clean、10文件hash、网页脚本、18个公网/回环HTTP状态、service active/running、5002/单worker/gthread6、退役runner与disabled timer。第二条只创建系统临时目录中的合成SQLite与题库，不导入生产app/config，不读写生产数据库。

## 最终结果

- [部署47756325540](https://github.com/KB77GG/studytracker/actions/runs/47756325540) **success**，服务器业务 HEAD `c63e74e0`，tracked clean。
- `deployment.json`：10文件SHA与本机一致，18个回环/公网HTTP检查通过；service active/running、NRestarts=0；5002、1 worker、gthread/6 threads；退役runner返回0发布，timer disabled/inactive。
- 服务器生产Python解释器执行临时合成库冲突/历史回归 **15/15**，32.814s，未访问生产数据库。
- 核验脚本首轮沿用了旧版GET分页字符串检查而退出；已改为当前POST分页参数 `offset: offset` 后重新完整通过。无需产品修正或再次部署。
- [分支CI47756124790](https://github.com/KB77GG/studytracker/actions/runs/47756124790)与[main CI47756325746](https://github.com/KB77GG/studytracker/actions/runs/47756325746)三个业务job全success，整体success，见`ci.json`；旧advisory lint在根目录历史迁移脚本报错，本次改动Python文件没有命中，目标Ruff/Black通过。
- `source-worktree.json`：原资料树仍为旧main@6ded77d，8M/27顶层U，六个非交接改动SHA保持；本轮仅镜像两交接，未覆盖原用户文件。业务代码在实施树及已推远端main/任务分支中。

