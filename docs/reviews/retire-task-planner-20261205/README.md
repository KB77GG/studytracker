# 自动布置已停用 — 2026-12-05 发布与清理记录

## 最终结果

业务 `367986daa30dfd505a50a5a2f24df592d7ecf00e` 已在 Claude 的 `487600d5` 之上提交，已推 `claude/laughing-hypatia-s9j3rj`、快进 main 并部署。自动开关、未取消学习线、待发安排均为0；`studytracker-task-planner.timer` disabled/inactive，无下一次触发。应用 active/running、NRestarts=0，5002/单worker/gthread6保持。

包含83条已发布安排、83条 Task、83条 PlanItem在内的共21组关联数据与备份逐字段摘要一致，包含2,710条词汇答题记录、2,508条词汇学习题目、7条听力提交、7条提交历史及846条成绩记录等。没有真实代答、通知或小程序改动/上传/提审/发布。真人登录界面未再验收；实际验收由本机合成HTTP、CI、生产代码/HTTP与数据库只读比对组成。

## 实际数量变化与清理过程

1. 第一轮02:42 UTC只读盘点8开关/3学习线/25blocked/83published。
2. 本轮部署后的第一次预检按原数量拒绝执行，没有备份或写库。只读审计确认：03:34:24–03:34:38 UTC（北京时间11:34），已有管理员取消25条安排及2条线。事件从2003增至2028，全为cancel；安排总数仍496（cancelled413、published83），线总数18（cancelled17、ready1）。这些是本轮部署前已有处理，不归为本轮执行。
3. 按用户授权的剩余范围明确预期 **8/1/0**，再次只读预检通过。
4. 部署后创建SQLite一致性备份、quick_check=ok，保存真实CLI默认报告，随后运行真实CLI `--apply`，再跑报告。关闭8个开关、取消1条线；复查8/1/0→0/0/0，新增8 disable+1 series_cancel审计，没有重复取消先前25条。
5. 全库保护表摘要初检退出3：期间4张词汇学习表发生变化。保留该原始失败结果，**没有重跑清理或整库回滚**。只读追查确认83条任务及21组关联数据全等；变化涉及另外的任务和一名正在作答的学生，dictation_record新增25条且旧行修改/删除0，关联旧83任务的变化0；熟悉度变化属于同一名近期作答学生。详见 `protected-reconciliation.json`。全库“零变化”不成立，旧任务保护验收成立。
6. 核验后执行 `systemctl disable --now studytracker-task-planner.timer`，确认disabled/inactive/dead，oneshot inactive/dead，应用稳定。最终汇总 `cleanup-resolution.json`。

## 备份与隐私

服务器私有目录 `/root/backups/studytracker/retire-task-planner-20261205-367986da/`（0700），`before.db` 356,425,728字节、0600，SHA256 `fd355af345fc0efa974373d32753d3449681559a6a2177357e089b69e9668ce7`，quick_check=ok。完整CLI before/apply/after报告、stdout/stderr、保护表摘要及summary均在该目录，文件0600，不入Git；仓库只有聚合结果。不要用整库恢复覆盖清理后的学生学习记录。

## 验证与发布证据

- 本机 `run_validation.py` 展开CI planner命令：277/277；历史任务与学生真实HTTP兼容11/11。专项9包含于277；两个循环变量收尾修正后定向27项通过，与277重叠。
- Node95/95。CLI合成库默认报告/执行/再次零增量/未知账号退出2通过；协调脚本8/3/25及8/1/0两套真实CLI流程、私有权限、误预期拒绝通过。
- 所有本轮改动Python及review脚本Ruff、diff检查通过；新增/关键文件Black通过。CI既有advisory lint failure保留，不声称全仓lint干净。
- [分支CI47474427397](https://github.com/KB77GG/studytracker/actions/runs/47474427397)、[主线CI47475017237](https://github.com/KB77GG/studytracker/actions/runs/47475017237) 三业务job全部success，overall success；[Deploy47475017245](https://github.com/KB77GG/studytracker/actions/runs/47475017245) success。
- 生产9文件SHA与本机一致、14项HTTP检查通过（回环/公网登录、旧入口/表格鉴权、catalog鉴权、表格JS摘要），runner返回retired=true/published=0。证据 `deployment-verification.json`。

## 精确命令

工作目录 `/private/tmp/studytracker-retire-planner-20261205`；本机解释器 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`。

```bash
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/retire-task-planner-20261205/run_validation.py
node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js tests/test_task_planner_recovery_client.js tests/test_task_daily_client.js tests/test_followup_client.js tests/test_followup_assign_client.js
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/retire-task-planner-20261205/smoke_cli.py
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/retire-task-planner-20261205/test_execute_retirement.py
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner_vocabulary tests.test_task_planner_weekly -q
```

生产验证实际调用（只读；数据状态为执行时快照）：

```bash
ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - 367986daa30dfd505a50a5a2f24df592d7ecf00e' < docs/reviews/retire-task-planner-20261205/verify_deployment.py
ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < docs/reviews/retire-task-planner-20261205/investigate_changed_counts.py
ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < docs/reviews/retire-task-planner-20261205/reconcile_protected_changes.py
```

**以下清理命令已执行完毕，勿重复执行。** 同参数不加`--apply`先做只读预检；协调器内部再备份并调用已部署CLI的report/apply/report。现有备份目录及清零数量也会阻止误复跑。

```bash
ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - --expected-head 367986daa30dfd505a50a5a2f24df592d7ecf00e --backup-dir /root/backups/studytracker/retire-task-planner-20261205-367986da --expected-enabled 8 --expected-series 1 --expected-entries 0 --apply' < docs/reviews/retire-task-planner-20261205/execute_retirement.py
ssh root@47.110.45.193 'systemctl disable --now studytracker-task-planner.timer'
```

数量预检与apply之间并非条件写入事务；本轮已部署的旧写API关闭、runner空跑，未并行执行planner维护。生产仍有正常学生学习，已按上文保留并核对其变化。

## 工作树与交接

实施树 `/private/tmp/studytracker-retire-planner-20261205`，detached，业务HEAD367986da；本报告与两交接以独立 `[skip ci]` 文档提交同步 main/Claude分支，不重复部署。最终文档HEAD以Git及主资料树顶部同步条为准。`manifest.json`是发布前候选快照，保留历史false状态，不能当作发布后状态；当前发布状态见本README、cleanup-resolution、main-ci-deploy与两交接。

原资料树 `/Users/zhouxin/Desktop/studytracker` / main@6ded77d24586327ad94e151e172ae4811b4a2eed，原8M/27顶层U保留；本轮只镜像两交接，六个非交接文件SHA保持。此旧树没有新产品代码和report目录，使用远端main或上述实施树继续。没有改动其他并行树。Claude Docs外部说明没有可访问链接，未更新；仓库FOLLOWUP_BOARD使用说明已更新。下一位核对远端和本地状态后，正常在每日跟进布置即可，不重新启用timer或跑清理脚本。
