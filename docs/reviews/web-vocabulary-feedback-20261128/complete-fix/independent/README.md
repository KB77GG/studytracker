# 后端判分与订正恢复独立复核

工作树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。本子任务只读产品及原测试，在本目录新增合成 probe / 证据；没有生产、外部网络、真实学生数据、commit/push/deploy。root 负责交接。

## 审查发现及关闭

1. 初版严格听音选义判分会拒绝带换行的正确源释义：生成器把 `可见\n看得见` 折叠显示成 `可见 看得见`，private answer 保留换行；新 matcher 把换行转义项分隔符，两个值不等。通知作者后，冻结 choices 路径采用生成器一致的空白折叠；旧无 options 的音频快照另以显式 `choice` 标志接受整条折叠标签，不扩大自由填写子串容错。LF / CRLF / tab / 空格 / 分号的新旧快照独立验证已通过。
2. 初版 `_chinese_meanings` 把括号内的顿号误拆为独立义项：`玻璃` 对 `光滑的（如丝绸、玻璃）` 会判对，`光滑的` 却不通过。通知作者后，拆义项保留括号层级，只对参考答案中明确例示注释提供主释义别名；学生任意追加注释不自动删除，`（不）` 等语义括号保留。独立正反例通过。
3. 新 recover 整数解析接受 float 截断并可能对 Infinity 抛 500，已提示 root；现在仅接受 int / str，拒绝 bool / float 并限制 SQLite 64 位范围，避免该错误。对应路由测试通过。

`grading-before.json` 是作者修到中途时的独立 probe 输出：新 choices / 括号问题当时已修，仅旧无 options 的 LF / CRLF 仍失败。不能将此文件描述成最初产品基线。最终 `grading-after-py313.json` 与 `grading-after-py310.json` 完全相同，19 个正反例全部符合预期。

## 恢复安全与状态检查

- group 恢复以学生、任务、题号及已保存订正 attempt 联合查询；无已保存首答/订正时不揭示题目。跨任务不返回反馈；跨学生即使用自己的合法任务入口也不能读取原学生结果。
- review 恢复以当前学生 + session token + item + correction attempt 查询；持另一学生 session token 在自有任务入口仍为 404。恢复只返回已答的确切题目，不携带下一题 flow。
- 同一学生的 daily review 是共享会话，因此允许从其另一自有任务入口读取同一已保存 review 反馈；这与既有 review 会话按学生归属的模型一致，不是跨学生越权。
- 实际 review 恢复 SQL 捕获无 INSERT / UPDATE / DELETE；group 的同类零写入检查由新增路由套件覆盖。恢复接口不调用 claim / advance / settle，过期只读恢复不推进学习。
- 学习组模型只保留最新订正值，恢复接口仅匹配仍保存的那个 attempt；不会用后来的订正伪造前一尝试结果。review 有 attempt 历史，按指定尝试计算其当时 count / verdict。跨设备已覆盖掉组内旧尝试的情形不能凭空恢复历史；上层应同步并说明，而非伪造判分。

## 精确验证

在上述 worktree 执行：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/independent/recovery_probe.py
/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/independent/recovery_probe.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/independent/grading_probe.py
/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/independent/grading_probe.py
/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python -m unittest tests.test_vocabulary_answer_contracts tests.test_practice_vocabulary_recovery
```

恢复 probe 双 Python 通过（两路径、7 个结果标记），判分 probe 双 Python 19/19 通过；新增两个 unittest 模块原生 Python 3.10 **23/23** 通过，没有 UTC 兼容别名。日志 `python310.log` 与四份 after / recovery JSON。现有合成 JWT 短 key 警告保留；无线上凭证。

复核范围内未发现尚未处理的阻断。中文填写仍是明确完整义项/已声明变体匹配，不是通用语义理解：例如“合理”不自动等于“合理的”，任意同义改写也不自动接受；这属于本次收紧的明确范围，报告应向使用方说明。真实题库分布、学生历史受影响人数、浏览器/网络/输入法不在本次独立复核范围；本轮没有审正在并行修改的前端恢复实现。
