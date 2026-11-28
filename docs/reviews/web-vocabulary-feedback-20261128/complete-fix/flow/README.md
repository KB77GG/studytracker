# F1 / F2 前端恢复与订正反馈修复

实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。在已有未提交搭配修复上增量实现；未 commit / push / deploy，没有生产访问或学生记录修改。根 agent 负责汇总交接与整体验收。

## 修改

- `practice_vocabulary_page.js`：反馈展示前写本标签页的 sessionStorage receipt；刷新先读取服务端身份/任务日期状态，过期、未来、已结算优先清理旧 receipt。反馈的独立“继续”委托恢复模块；保存原始输入到写入 journal 的 context。
- `practice_vocabulary_recovery.js`：订正重放结果与本次提交值不同，停留在专门说明的 feedback，保留原始输入。继续后只同步；若仍为同一道订正题则恢复输入，绝不自动重提、不把旧输入放入新题。
- F2 使用根 agent 提供的只读 `POST /recover`：提交原 `kind`、attempt 和题目/会话标识，恢复服务端确切的已答题快照与保存结果。耗尽错误订正先显示答案，等待独立继续，不 apply 下一题、不结算。receipt 先保存再删除中断写入的 journal；没有找到对应保存结果时才走原位置核对，只能在完全相同槽位重试原请求。
- 已显示反馈的 receipt 只含已答题和其反馈，不包含服务端后续题目列表；普通首答反馈也可在 F5 后回看。复习继续重新 claim 并使用返回的实际 stage，允许已经切回任务学习，不强行维持 review 状态。
- `practice_vocabulary_render_details.js`：旧订正结果使用中性“此前的订正已保存”，明确“并非对你当前输入的判分”，字段叫“已保存的答案”；不再把重放结果提示为当前输入错误。
- `practice_vocabulary_transport.js`：恢复查询不会覆盖或清理原 pending correction。前端只读恢复不广播“进度已推进”。
- 独审补充修复：Storage 拒绝时使用每实例序列化内存缓存；失败写入/删除优先读取本机变更与删除标记，避免旧 receipt 复活；正常读仍以真实 storage 为准，确保计时看到其他标签页更新。`Page.lastFailed` 保留真实原始 context。新增实际 `Page.submit` → `Client.send` 失败 → recover → continue 回归，确认拒绝存储时正确输入不会被清空。
- 独审再补：恢复完成后的 journal 清理必须匹配原请求 kind + payload；若同步已启动新的任务/复习结算，保留新的 settle journal。独立实际 Page/Client probe 验证 group/review 两路 in-flight settlement 均保留，见 `../independent/flow-after.json`；原发现证据也保留。

## 验证

执行：

```sh
node --test tests/test_practice_vocabulary_core.js
node --check static/js/practice_vocabulary_page.js
node --check static/js/practice_vocabulary_recovery.js
node --check static/js/practice_vocabulary_render_details.js
node --check static/js/practice_vocabulary_transport.js
git diff --check
```

最终 Node core **57/57**，原 41 项加 16 项针对上述缺陷的真实前端代码回归。加计时 21 项合跑 **78/78**，命令 `node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_timing.js`。`node-core.log` / `node-core-timing-storage.log` 保存最终输出；`node-core-before-storage.log` 是独审补充前 52 项记录。覆盖普通学习/复习、错误和正确的旧订正重放、原始输入保留、耗尽丢回包恢复及再次 F5、普通反馈刷新、未来/只读/已结算优先、恢复未命中只能重试同槽位、恢复查询成功/失败均保留原 journal、恢复同步不能清除新结算 journal、sessionStorage 不可用时的真实失败链路/内存重试、学生隔离与不保存下一题、身份/会话失败清理、明确中性提示。

原“继续”测试适配为等候实际 review/claim 的最新状态，而不是同步读取旧本地列表；原 XSS 测试将同一恶意字面串也放入参考句，确保新增固定指令不削弱文本转义断言。新增中性样式测试最初忽略 DOM harness 的 TextNode 没有 className，失败日志保留为 `node-core-initial-fixture-failure.log`；仅修正测试对 TextNode 的空值判断，未弱化产品断言。

这些是实际 JS 模块/DOM 合成树测试，不是 Chrome/Safari、真实输入法或双浏览器验收。后端实际 Flask/SQLite `/recover` 身份与无写入测试由根 agent 提供，本子任务没有修改 Python。另补了真实 HTTP socket-drop 集成，详见 `../network/`，仍不是浏览器测试。

## 边界

正常同一标签页的 sessionStorage 可用时，反馈直到明确继续才清除。浏览器完全禁止本地存储时仍允许作答、原请求可在当前页面通过内存安全重试，但不能声称整页刷新后仍能保留本地 receipt；此实现没有增加服务端持久的“已阅读反馈”表或确认状态。任务已结算/跨日只读的服务端状态始终优先。旧 group correction 槽位若已被后续合法订正覆盖，服务端会返回未命中；前端不会捏造原结果或重复覆盖答案。

交接由 root 合并；本报告及产品变化目前仅本机可见。
