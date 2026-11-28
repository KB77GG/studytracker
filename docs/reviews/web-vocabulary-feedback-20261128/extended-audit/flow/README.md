# 前端解答状态流扩展审计（2026-11-28）

审计树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。包含上一轮未提交的五个产品文件修复。本审计只读产品/既有测试，仅在本目录新增复现与报告；没有生产访问、浏览器操作、外部网络、commit/push/deploy 或生产数据库写入。两交接由 root 统一更新。

## 新确认：并行页面的旧订正结果会被说成本次答错（P2）

触发步骤：两页打开同一道题的第 1 次订正。A 先提交 `wrong`，B 未重新同步，输入正确目标词。`Core.attemptId` 按任务/题号/订正次数构造，同一订正槽位的 ID 相同。服务端按已有幂等规则返回 A 已保存的错误结果，**没有重新判错 B 的正确输入**，也没有篡改首答/额外扣分。

前端 `static/js/practice_vocabulary_page.js:339–365` 的 corrections 分支却直接清空 B 输入、同步第 2 次订正、显示“还不对，再试一次”，没有说明返回的是其他页保存的旧答案。与同文件 329–338 的 answers 分支不同，订正未设置 `local_answer_differs`、未给跨页重放说明。学生能再次感受到“正确单词第一次判错，第二次又对”。耗尽时的 feedback 分支也没有给对应的重放差异说明。

证据分两层：

- `http_contract.py` 通过**真实 Flask routes + 临时 SQLite + 真实 JS correctionValue**分别验证 group/review：A 保存 wrong，B 以相同 attempt ID 发送正确 option ID，实际收到 `idempotent=true`、`correction_is_correct=false`、保存值 wrong、`correction_count=1`。结果在 `http-result.json`。两个请求串行发出，代表同一槽位先后到达，不伪称真实双浏览器。
- `reproduce.js` 加载实际 Page/Core/Recovery 源码，对上述响应形状执行 `acceptWrite`，group/review 都进入 correction，错误提示为 true，输入被清空，跨页解释为空。结果在 `result.json` 的 `idempotentCorrectionMismatch`。

建议：订正返回幂等结果时比较真实已保存值（review 用 correction_answer，group 用 student_answer）与当前提交值；差异应显示“此订正已在另一窗口提交，以下为已保存结果”，保留本地文本或允许明确同步后继续，不将旧错误归于本次输入。不要为了改善反馈取消幂等保护或覆盖原记录。

## 已披露边界再次复现：耗尽订正丢回包后刷新仍跳过说明（P2）

这不是新发现；上一轮 handoff 已披露，本轮补了可执行前端复现。场景是**第 2 次订正仍错并已保存，但响应丢失，随后整页刷新**。`static/js/practice_vocabulary_recovery.js:29–57` 只对 answers/review-answers恢复反馈，corrections 落入 58–73；服务端位置已变，前端 apply 到下一题，只提示“已同步到最新进度，未重复提交旧答案”。正常成功回包路径上一轮已修，不能据此称跨刷新也已修好。

证据：`reproduce.js` 执行实际 Page/Recovery，以合成的当前服务状态模拟已保存但回包丢失，group/review 都直接进入下一题，feedback 从未显示。结果在 `result.json` 的 `lostExhaustedCorrection`。**本项只做 JS 状态机复现，未制造真实网络中断，也未运行实际浏览器；本目录没有新增端到端恢复测试。**

建议：恢复 pending corrections 时按确切题目/订正尝试恢复已保存反馈；若已耗尽，先显示原题完整答案与已保存错误输入，明确继续后再应用最新位置。不要把当前下一题答案混入旧题反馈。

## 此次没有确认的新缺陷

- 正常首答成功响应总是进入 feedback；没有自动 timer 推进。切焦/可见性同步显式跳过 feedback/review_feedback。
- 长按 Enter 的 repeat、跨状态必须松键、输入法组合过程与同轮 compositionend guard、原生按钮 repeat 在现有合成事件测试通过。这里不等于 Chrome/Safari 系统输入法或硬件键盘验收。
- 未发现该前端代码会覆盖已保存的首次答题成绩；本次新增问题主要是恢复/重放反馈解释。后端全题型判分由另一审计负责。

## 精确执行命令与结果

在上述实施树执行：

```sh
node docs/reviews/web-vocabulary-feedback-20261128/extended-audit/flow/reproduce.js > docs/reviews/web-vocabulary-feedback-20261128/extended-audit/flow/result.json
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/extended-audit/flow/http_contract.py > docs/reviews/web-vocabulary-feedback-20261128/extended-audit/flow/http-result.json
node --test --test-name-pattern='IME|keyboard|composition|native button|incorrect first|exhausted|recovery|six modes|in-flight' tests/test_practice_vocabulary_core.js > docs/reviews/web-vocabulary-feedback-20261128/extended-audit/flow/focused-node.log
```

三命令 exit 0；前端复现四场景成立，真实 HTTP 重放两场景成立，定向现有测试 **13/13 通过**。未改生产文件或执行真实学生作答。
