# G2 / D1 / D2 修复与验证

实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。此子任务只修改 `static/js/practice_vocabulary_core.js`、`static/js/practice_vocabulary_render.js`，新增 `tests/test_practice_vocabulary_answer_contracts.js` 及本目录证据；没有修改 Python 产品、原 core 测试或两份交接。root 负责整合与交接。全部仅本机，未 commit/push/deploy，无生产、数据库或外部系统操作。

## 改动

- **G2**：已经揭示的订正允许全半角分号、分隔符旁空白、中文文字间空白等无害格式差异。只有能唯一匹配已揭示正确选项时才使用这种容错，存在规范化碰撞时不猜选项；不接受部分义项、否定词、任意包含字符串。原来精确标签转选项 ID 的兼容通道保留，其本身不依赖正确答案。
- **D1**：`intensive training/care/study` 的三条完整搭配都能转成已揭示正确选项 ID；仍接受目标词或原完整显示文本。按每个空格分隔 token 的 slash alternatives 做线性校验，支持多个 slash token、目标词前后和多词目标，不枚举组合。限制 512 字符/32 token，远高于现有生成器 frame 上限；错误词序、缺词、增词、不在显示范围的替换均拒绝。首答 `answerValue` 未修改。
- **D2**：语境选择始终显示“目标词：…”。有例句时标为“参考例句”，固定问“选择目标词的中文释义。”，不再声称目标词必定位在例句中。原形/词形不一致或材料错误不会让学生看不到所问词；不猜词形、不删除例句、不改冻结快照。无例句的搭配题保留原指令。

- **G1 文案配合**：英译汉首答明确提示“按词书填写一个完整中文释义；多义词可答其中一义。”，学习/每日复习均覆盖，只解释判分口径，不暴露答案。

## 验证

在实施树执行：

```bash
node --test tests/test_practice_vocabulary_answer_contracts.js
node --check static/js/practice_vocabulary_core.js
node --check static/js/practice_vocabulary_render.js
node --check tests/test_practice_vocabulary_answer_contracts.js
git diff --check -- static/js/practice_vocabulary_core.js static/js/practice_vocabulary_render.js
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/display/verify_contract.py
/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/display/verify_contract.py
```

- 新增 Node **12/12** 通过，日志 `node.log`：标点等价、词界保留、揭示门禁、规范化碰撞、单/多 slash、词序/错误词拒绝、多词目标、排印撇号、长度上限、首答不改、学习/复习显示目标、参考指令以及 HTML 作为纯文字。
- 真实生成器 → sanitizer → 实际 browser core → 原 domain grader，9 个正反例在 Python 3.13 和原生 3.10 都通过，输出文件 `contract-py313.json` / `contract-py310.json` 完全一致，无 UTC 别名。
- 三项 JS 语法与定向 diff 检查通过。
- 初次联合运行旧 core suite 时，另一并行任务尚未完成 `restoreCorrectionDraft` 接线，导致暂时失败；另旧测试 824 行要求每种模式原 instruction 均原样显示，与 D2 改用明确指令的行为冲突。已通知 root 调整该旧断言并在整合后完整重跑，未通过删测试或恢复误导指令制造绿灯。本子任务不声明旧 core 整套已经通过。
- 这些是实际模块、合成 DOM 和判分器验证，不是浏览器、输入法、缩放或真实题库验收。G1 的后端判分、F1/F2 的恢复及完整接口回归由对应任务/root 验证。
