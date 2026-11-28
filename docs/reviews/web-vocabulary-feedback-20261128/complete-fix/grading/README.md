# G1 中文判分修复（2026-11-28）

本子任务仅改 `dictation_answers.py`、三个 vocabulary domain service 的中文判分调用及新增 `tests/test_vocabulary_answer_contracts.py`。基线和各文件 SHA、精确验证 argv 在 `validation.json`。实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`、分支 `codex/web-vocabulary-feedback-20261128`、HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`；包含此前局部修复，未切换分支，未改其他 agent 负责的网页文件/测试/交接。

## 行为

- 中文自由输入不再做任意包含匹配。NFKC、词性前缀、无害标点及空白规范化后，必须匹配完整已列义项。输入多个义项时，每个都必须在已列范围内；不能用“正确义项；错误义项”混过。
- 听音选义有冻结选项时，服务端解析实际 option ID 或旧客户端提交的完整 label，并与冻结正确答案比较。错误的包含型选项、未知 ID、只匹配正确标签一部分的输入都不通过。
- 没有冻结 options 的旧快照继续支持中文 label，使用上述完整义项规则，并仅对音频选择额外接受整个冻结答案按生成器空白折叠后的完整 label；不强行给旧快照创建新答案/重写题号。网页仍发送 label，因此服务端补出的临时展示选项 ID 不会成为新的兼容依赖。
- group 首答/再测、review 首答/订正、旧 vocabulary mastery 路径均使用统一中文规则；旧 dictation/review 调用同一函数，也同时获得否定误判修复。英语、教师批准英语变体及数字规则未改。
- 不重算历史记录。已有 attempt 的幂等返回仍忠实反映已保存的结果，包括模拟的旧规则错误判对记录，不以本次补丁静默改历史成绩。

有意收紧的行为：未被材料列出的解释性长句、任意前后缀、未收录近义表述不再仅因包含正确词就判对（例如参考仅“合理的”时，“合理”不再靠子串放行）。多个已列近义词、词性前缀、全半角分隔符、义项顺序仍兼容。本补丁不尝试用 LLM/黑名单猜测中文语义。

义项拆分尊重括号层级，不能把“光滑的（如丝绸、玻璃）”中的玻璃当作正确义项。仅对参考答案明确的“如/例如/比如/譬如/例:”括号举例额外接受完整主释义“光滑的”，保留原文全文也可输入；不自动去除学生任意添加的注释，也不删除“（不）”等语义内容。

## 验证

- 最终 Python 3.13 相关 9 模块 **189/189**，含新 **17** 项；日志 `py313-final.log`。
- 新 17 项在 **原生 Python 3.10，无兼容别名**通过；日志 `py310-native-final.log`。
- 旧 dictation review **27/27**，日志 `dictation-review-final.log`。
- 实际生成器 → JS answerValue → Flask 路由 → 临时 SQLite 覆盖：反义包含选项首答、正确 label/冻结 ID、正确/错误再测、复习首答/两次订正、中文填空、旧无选项学习/复习快照、小程序旧提交入口以及历史记录重放。既有完整业务回归由 root 统一跑。
- 5 文件原生 3.10 编译、定向 diff 检查通过。Ruff 新增/修改的答案模块与新测试通过；完整目标范围仍有两个 **基线已存在**的 I001（group_learning/mastery 导入顺序），`baseline-ruff.json` 用 HEAD 原文 stdin 复核了相同错误，未做无关导入重排。
- 初版新测试错误假定 listening 也立即进入 correction，实际既有规则只在综合训练/复习使用即时订正；修正测试为真实 listening retry 路径。没有改变产品策略迁就断言。
- 独立复审发现两项需追加处理的边界：options生成器折叠空白与private换行不一致（新旧快照皆涉及）、括号举例被拆为独立义项。最终新增12个真实HTTP子例覆盖group/review×新旧snapshot×LF/CRLF/tab；括号正反例覆盖主释义、原文、错误示例以及语义括号。独立 `complete-fix/independent/grading_probe.py` 的19案例全部通过。最初186/14日志与中间日志仍保留，不冒充最终结果。

均为合成用户、内存 SQLite 和真实代码测试，不是浏览器/手机实测。无生产访问或真实学生记录改写，无 commit/push/deploy；root 负责最终整合及规范交接。
