# 题型展示与订正输入契约扩展审计（2026-11-28）

工作树：`/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`，基于已有未提交修复进行只读产品审计。没有修改产品、现有测试、交接文档或生产；只新增本目录证据，无 commit / push / deploy。

## 已确认

### D1 / P2：新修复提示允许完整搭配，但斜杠备选的单条完整搭配仍误判

- 实际生成器构造 `intensive` 的 `collocation_choice`，公开正确选项 `____ training/care/study`。
- 当前本地修复显示 `intensive training/care/study`，并提示可以输入“目标词，或上方完整正确搭配”。
- 真正 `C.correctionValue` 与原 domain grader：`intensive` 和连斜杠的整串均 true；`intensive training` / `intensive care` / `intensive study` 三个完整合法搭配都 false。
- `static/js/practice_vocabulary_core.js:96` 仅允许三条固定字符串，没有展开已提供的 slash 备选；`static/js/practice_vocabulary_render.js:168` 的提示给出了更宽承诺。
- **版本边界**：这是前一轮本地修复新增提示尚未兑现的边界；提示尚未部署。线上旧版有更大的“目标词本身也误判”问题，不能将这个新提示当作线上已存在行为。
- 建议：订正提示明确只要求目标词，并仍容忍完整显示文本；或只对已显示的 slash token 作有界、严格展开，不接受任意包含目标词的句子。

### D2 / P2：例句不含目标词时，仍生成词义选择且网页不单列所问词

- 强复现：真实生成器接受词 `bank`、例句 `She ran to the station yesterday.`，仍生成词义选择；句子没有 bank 或其形态，页面也没有独立 bank 标签，题意不完整。
- 另一个词形例：真实生成器接受词 `run`、例句 `She ran to the station yesterday.`，生成 `meaning_choice`，instruction 是“根据句意选择目标词在此处的正确词义”。
- 页面有 sentence 时只显示句子，并尝试用原形 target 做字面高亮；该例句没有 `run`，所以没有高亮，也没有独立目标词标签。group / review 两种页面均复现。
- 生成器 `services/vocabulary_context.py:269` 只检查例句长度和词义/词存在，不验证目标词与句子对应；renderer `static/js/practice_vocabulary_render.js:98` 有句子时不另外显示目标词。
- 这会造成题意不完整，学生不知道具体问哪个词；不是判分随机变化或显示缩放导致。
- 建议：语境选择固定明确展示“目标词 …”，即使高亮失败也能知道所问词；另行检查题库例句与目标词对应质量，不直接用单纯字符串检查删除正常词形变化的例句。
- **适用边界**：这是合成、真实生成器可达案例，尚未读取生产题库统计发生率，不能宣称真实学生已碰到这个具体案例。

## 覆盖与结果

执行：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/extended-audit/display/audit_render.py
node --check docs/reviews/web-vocabulary-feedback-20261128/extended-audit/display/audit_render.js
```

Python 真实 `_question_for` / `build_context_question` → `sanitize_question` → Node 实际 `core`、`render`、`render_details`（原测试 DOM tree harness）→ 原 `_grade_question`。

16 个合成样例，6 个渲染状态（question / review_question / feedback / review_feedback / correction / review_correction），共 96 个渲染组合。包括 6 个 mode、4 个 context kind、课堂同义双方向、数字/时间/日期/邮编，以及例句不含目标词、词形变化目标显示案例。

- 16 个样例的标准正确首答传输全部通过原 domain grader。
- 16 个样例的逐字复制完整显示答案订正全部通过原 domain grader。
- 所有反馈/订正组合显示正确答案；输入长度足以容纳这些合成答案。
- 针对传入 `reveal=False` 的清洗结果，明确断言没有 revealed_answer / answer_feedback / first_answer 三个字段。合成对象保留了 correction_required=True，但页面由显式 question/review_question state 渲染；这只是三个隐藏字段的清洗断言，不是完整协议/所有DOM秘密泄漏检测。复制显示答案通过也不代表未泄漏测试通过。
- D1 三条单项完整搭配判 false，D2 的两个样例分别在两种作答页面看不到原形目标词，证据在 `result.json`。
- `cases.json` 保存合成生成结果，`run.log` 与 `result.json` 保存完整结果；无真实学生/题库数据。

上述是合成渲染树与程序验证，不是浏览器、实际中文输入法、缩放或视觉截图验收；group/review 页面模板分支覆盖不等于两种后端完整会话都重新跑过。

中文词义选择订正的全/半角分号等价输入问题由并行 grading 审计给出独立证据，详 `../grading/result.json`；本报告不重复计数。
