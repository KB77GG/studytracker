# F1/F2 前端恢复独立复核

实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，基线 `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。复核对象为最终 `page`、`recovery`、`transport`、`render_details` 及新增原 core suite 回归；文件 SHA 见 `flow-reviewed-manifest.json`。本复核没有修改这些产品文件或原 core suite，由 flow 实施者修复下述问题；只新增独立探针和证据。完整义项提示另属 display 子任务，有单独记录。

## 结论

复核范围内没有剩余已确认阻断项。订正失败、历史订正重放和已耗尽订正都有明确反馈；旧结果不会被解释为当前输入判错。正确答案只来自已经回答的题快照，恢复 receipt 不保存下一道题或整份复习 items。需要继续时重新 sync/claim，再决定当前题，不用旧 receipt 自动提交。

读到的恢复路径中，首次加载先校验服务器 state；截止、未开放、已结算状态优先并清理缓存。反馈页不触发可见性刷新或自动结算。恢复每日复习先只留 session_id，继续时 claim 获取当前 token、队列和题目。保存的原始输入仅在同一题的订正位恢复，进入下一题不会带过去。学生和任务均位于 Storage key 前缀；身份/CSRF 拒绝时清除 receipt/retained draft。

## 独立发现并要求修复

1. **Storage 拒绝时丢失原始输入**：初始 Page.request 的 lastFailed 没有 context，原 Storage 又无内存回退，实际 submit 网络失败后 recover 会把 draft 清空。实施者补了 serialized memory cache、失败写入优先内存、失败 remove tombstone，保留真实 storage 正常读取供计时跨标签页同步；lastFailed 保存原 context。独立探针走真实 Page.submit、Client.send 及实际恢复方法，sessionStorage 的 get/set/remove 全部抛错，`penalty` 经 save_failed → feedback → correction 都保留，没有新订正自动提交。
2. **恢复清理误删新结算 journal**：已经保存的正确订正被 recover 后，sync 会自动启动 settle；原 recover 最后的无条件 remove 删掉新 settle 的 pending。`flow-before.json` 实际复现 `state=settling`、`busy=true`、`pendingKind=null`。这是 Storage 补丁已生效后的中间版本，不能当成全部修复前基线。实施者改为只删除 kind 和完整 payload 仍与原订正相同的 pending。扩展后的 `flow-after.json` 验证 group 和 review 两路，新 settle journal 都保留，正常完成后离开结算页；每日复习使用 claim 返回的新 session token，两路都恰好发一次结算。

## 复现命令和结果

在实施树执行：

```bash
node docs/reviews/web-vocabulary-feedback-20261128/complete-fix/independent/flow_probe.js
node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_timing.js tests/test_practice_vocabulary_answer_contracts.js
```

- 独立 actual Page/Transport/Recovery 探针 `flow-after.json`：全部通过。只 mock 网络返回、DOM View/Events 和计时依赖，不 mock Page.request 或 pending context，不接真实服务、不操作学生记录。
- Node **90/90** 通过（core 57、timing 21、answer_contracts 12），完整日志 `flow-node.log`。覆盖耗尽订正停留、重放旧结果提示、F5 receipt 保留、next-question 草稿隔离、身份隔离、Storage 拒绝、最新结算 pending、计时，以及已揭示答案规范化和有界 slash 搭配。
- `flow-reviewed-manifest.json` 固定复核时文件版本。后续文件修改需要结合其差异重新判断，不将一次绿灯当作所有未来版本结论。

这些是静态审查、合成 DOM 和实际 JS 模块验证，不是原生浏览器、系统输入法、缩放、真断网或真实材料验收。root / flow 负责对应浏览器补验及完整 Python 回归。没有生产数据库、后端部署、小程序或外部系统改动；本目录及产品修复仍仅本机未 commit/push/deploy。规范交接由 root 汇总到 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`。
