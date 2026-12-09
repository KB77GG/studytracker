# Reading Study 精读模式 · 实施方案（交给 Codex 实施）

> 执行者（Codex / 人类）动手前先通读本文、`CLAUDE.md`、`docs/reading_study_phase1_implementation_plan.md`。
> 本文只写**已确认**的决策，不要重新发明方案；确需偏离时先问用户。
> 方案起草：2026-12-09（Claude 云端会话，分支 `claude/beautiful-dijkstra-4yzawj`）。

## 2026-12-09 实施补充（以下优先于草稿中的旧状态）

- 原稿已从 `origin/claude/beautiful-dijkstra-4yzawj@de390cb0a2048bc911fcb896543c2f42091f4349` 接入本机独立实施树；当前验收与发布状态见 `docs/reviews/reading-study-practice-20261209/README.md`，下方“已写/待做”的描述保留为方案原始基线。
- **用户补充确认**：切到“直接看解析”也应记录“先看答案”。未提交句子先调用既有 `action=skip` 成功后显示解析；记录失败则重试，不展示未记录的答案。首次已提交的句子不改变独立性和次数。
- 学生自己的 GET/POST attempts 增加 `first_result`，用于重做后刷新仍显示首次三类正确率；老师接口仍主要展示首次结果。不改变判分规则。
- 后端同句记录采用原子 upsert 保留首次结果与准确次数；学生身份保持账号优先，并与现有练习页一致屏蔽老师/课堂残留姓名session。此补充均不改变参考解析、词索引或分数规则。

## 0. 目标与现状

**目标**：把现有 Reading Study（逐句看解析）改造成学生精读页。

1. 学生先**自己分析句子结构**：找主干，标出从句和修饰成分。
2. 提交后**和参考结构逐项对照**，看清自己和答案的差距。
3. 遇到生词可以**查词并加入积累本**。
4. 一篇做完有**整篇总结**：哪类成分最弱、哪几句理解偏差最大。
5. 每句的标注和得分**存数据库，老师可以看**。

**现有 Reading Study（不要重做）**：Phase 1 已上线代码。蓝图 `api/reading_study.py`，页面
`templates/reading/study.html` + `static/js/reading_study.js` + `static/css/reading_study.css`，
数据 `data/reading_study/*.json`（剑雅 4–20 共 204 篇 + 机经 113 篇）导入后存在 `reading_passage_analysis` 表。

**本方案起草时已写好的部分（分支 `claude/beautiful-dijkstra-4yzawj`）**：

| 文件 | 状态 |
|---|---|
| `api/reading_study_scoring.py` | ✅ 判分模块完成。16 个单测通过，并用全部 317 篇、12,657 句验证：照参考答案标注一定得 100 分，不标一定得 0 分或「无可核对项」。**判分规则不要改**；要改先改测试并说明理由。 |
| `tests/test_reading_study_scoring.py` | ✅ 通过 |
| `models.py` → `ReadingStudySentenceAttempt` | ✅ 新模型（放在 Reading Study 分组里，没碰 Legacy 区块） |
| `scripts/create_reading_study_attempt_table.py` | ✅ 标准库建表脚本，测试会检查 DDL 与模型一致 |
| `api/reading_study_practice.py` + `api/__init__.py` 注册 | ✅ 学生提交 / 读取进度 API 与老师查看 API 起草完成。**Codex 先审阅一遍**（§5） |
| `api/reading_study.py` | ✅ 页面上下文新增 `marking`（标签配置） |
| `tests/test_reading_study_practice.py` | 12 个测试中 10 个通过。剩下 2 个是**故意留着等前端**的：学生页 HTML 要渲染出标签名（如「主语」），老师页模板 `reading/study_review.html` 还不存在 |

**留给 Codex 的主要工作**：学生页前端改造（§6）、老师查看页（§7）、一处后端小补丁（§5.3）、前端测试和浏览器验收（§8）、上线（§9，需用户授权）。

## 1. 已确认的产品决策（用户已拍板，勿改）

1. **结构分析的粒度是「找主干 + 标修饰」**。学生只用 5 个标签：主语、谓语、宾语/表语、从句、修饰成分。参考答案的 36 种语法概念在后端归并到这 5 类，不让学生面对细标签。
2. **学生不写翻译**。参考译文**直接显示**在原句下面，不锁，不做译文对比或自评。
3. **记录存数据库，老师能看**。一句一行，同时保留**第一次独立提交**（老师主要看这个）和最近一次重做的结果。
4. 默认进精读模式，**保留「直接看解析」模式**作为开关（老师讲课用）。这是 Claude 定的默认，用户没有反对。
5. 学生查到的生词存进现有的 Reading Study 积累本（`student_saved_expression` 表，和「重点表达」收藏共用）。**不同步**到小程序生词本（`student_saved_word`，那张表按登录账号记，而精读页的学生可能只做了姓名验证）。
6. 运行时**不调用任何 AI**，判分是确定性的规则。
7. **只做网页端**，不做小程序。

## 2. 硬约束（违反任何一条都算实现错误）

1. 不往 `app.py`、`api/miniprogram.py` 加代码。后端逻辑只在 `api/reading_study*.py` 里。
2. 路由函数 < 60 行，逻辑抽 helper。
3. 前端不要把 `static/js/reading_study.js` 堆成巨型文件。按 §6.1 拆成三个 JS 文件。
4. **分词规则前后端必须一致**。Python 是 `api/reading_study_scoring.py` 的 `TOKEN_RE = [^\W_]+(?:['’\-][^\W_]+)*`，JS 写成 `/[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu`。前后端之间只传**词序号**，不传字符偏移（JS 按 UTF-16 计数，Python 按码点计数，会错位）。要有一个 node 测试锁住这条（§8）。
5. 所有插入页面的文本都要经过 `escapeHtml`（现有函数）。
6. 不新增任何外部依赖或 CDN。
7. 生产约束不变：gunicorn `workers=1` + gthread `threads=6`，端口 5002。
8. 提交前跑 `ruff check .` 和 `black`（行宽 100），新测试用 unittest / `node --test`。

## 3. 学生端完整流程

### 3.1 单句流程（精读模式）

```
选中一句 ──▶ ① 未作答：显示原句（可点的词）+ 参考译文 + 标注工具 + 我的标注
             │      ├─ 选标签 → 点起始词 → 点结束词 = 一条标注（可嵌套，最多 40 条）
             │      ├─ 「查词」工具：点词 → 释义浮层 → 加入积累本
             │      ├─ [提交并对照]  → POST action=submit
             │      └─ [不标了，直接看解析] → POST action=skip
             ▼
           ② 已提交：对照卡片（得分 + 主干/从句/修饰三栏 + 逐项差异）
             + 「我的标注 / 参考答案」两行对照 + 原有三块解析（句子拆解、难点、重点表达）
             + [重新标注]（以最近一次的标注为底稿，再提交 attempt_count+1）
             + [下一句 →]
           ③ 已跳过：直接显示原有解析，顶部注明「本句跳过了标注」，也可以 [开始标注]
```

### 3.2 整篇

- 左栏原文：每句前面有状态标记：未做、草稿（小圆点）、已提交（分数徽标：≥80 绿，50–79 橙，<50 红，无分数灰）、已跳过（灰色）。
- 顶部工具栏：进度「已完成 12/36」和 [本篇总结] 按钮。
- 进入页面时调 `GET /api/reading-study/attempts?passage_id=…` 恢复进度。已提交的句子直接显示 ②。
- **整篇总结**（右栏）：
  - 首次提交平均分；主干、从句、修饰三类的首次正确率（按 §4 的 groups 汇总）。
  - 得分最低的 5 句，点击跳转。
  - 跳过了几句。
  - 本篇积累列表：表达和生词，带释义，可删除。

## 4. 判分规则（已实现，供理解和渲染用）

代码在 `api/reading_study_scoring.py`，后端算完把结果整包返回，前端只负责渲染，**前端不重复判分**。

- **标签映射**：主语←subject/formal_subject；谓语←verb_phrase/passive_predicate/linking_verb；宾语/表语←object/predicative/complement/object_complement；从句←relative/adverbial/noun_clause；修饰←介词短语、状语、分词/不定式/动名词短语、非谓语、同位语、插入语、独立主格、形容词短语、比较结构。
  - 名词性从句标成「从句」「主语」「宾语」都算对。
  - 不定式、动名词短语和非谓语标成「修饰」「主语」「宾语」都算对。
- **必做项**（计入分母）：第 1 层的主谓宾；前 2 层的从句和修饰成分。更深层的成分是选做：标对了算加分（`matched_optional`），不标也不算漏。
- **判定**按「词序号区间」的重合度：
  - IoU ≥ 0.6 且标签兼容，算 `matched`。
  - 标签兼容、有重合但边界不对（包含关系或 IoU ≥ 0.3），算 `partial`（范围不完整或过大），记半分。
  - 区间对了但标签不兼容，算 `mislabeled`。
  - 都没有，参考项算 `missed`，学生多出来的标注算 `extra`。
- **参考答案粒度问题**：约 29% 的句子（3,686 句）参考答案只给了整体主句（`main_clause` 等），没拆主谓宾。这类句子 `summary.trunk_verifiable = false`。学生的主谓宾标注如果落在参考主句范围内，记为 `unverified`（不加分也不扣分）。前端要明确提示「本句参考答案没有细分主干，请对照主句自查」。
- 有 440 句没有任何必做项，`score = null`，前端显示「本句没有可自动核对的项目」，照常展示参考解析。

## 5. 后端（已起草，Codex 审阅 + 一处补丁）

### 5.1 数据表 `reading_study_sentence_attempt`

每个学生每句一行，唯一键是 (student_id, passage_id, sentence_id)。student_id 指向 `student_profile.id`，和 `student_saved_expression` 一致。

- `status`：submitted / skipped。
- `skipped_before_submit`：先看了答案再标注。老师端要显示这个标记，因为这样的分数不代表独立理解。
- `first_score` / `first_result_json`：第一次提交，之后不再改。
- `score` / `result_json` / `attempt_count`：最近一次提交和累计提交次数。

### 5.2 API 契约（已实现）

**学生端**（身份复用 `api/reading_study._current_student`：已登录的学生账号，或练习页姓名验证写进 session 的名字）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/reading-study/attempts?passage_id=` | `{student: {id,name}\|null, attempts: [Attempt]}`；缺 passage_id 返回 400 |
| POST | `/api/reading-study/attempts` | JSON `{passage_id, sentence_id, action: "submit"\|"skip", marks: [{label,start,end}]}` → `{saved, result, attempt}`。未识别学生身份时照常判分，返回 `saved:false, attempt:null`。非 JSON 返回 415，外站 Origin 返回 403，action 非法返回 400，篇/句不存在返回 404 |

`Attempt = {sentence_id, sentence_index, status, score, first_score, attempt_count, skipped_before_submit, result, updated_at}`；老师接口额外带 `first_result`。

`result`（ScoreResult）结构：

```jsonc
{
  "version": 1, "token_count": 17,
  "reference": [{
    "index": 0, "text": "The cutting of huge figures …", "concept": "subject",
    "concept_zh": "主语", "level": 1, "start": 0, "end": 7,
    "label": "subject",            // 5 类之一；null = 不参与判分（主句外壳等）
    "required": true,
    "status": "matched",           // matched|matched_optional|partial|mislabeled|missed|optional|context
    "mark": 0,                     // 配对到的学生标注下标，没有为 null
    "student_label": "object"      // 仅 mislabeled 有
  }],
  "marks": [{"label": "subject", "start": 0, "end": 7, "text": "…",
             "status": "matched",  // matched|matched_optional|partial|mislabeled|unverified|extra
             "ref": 0}],
  "summary": {"required": 5, "matched": 3, "partial": 1, "mislabeled": 0, "missed": 1,
              "bonus": 0, "extra": 1, "unverified": 0, "score": 70,
              "trunk_verifiable": true,
              "groups": {"trunk": {"required": 2, "matched": 1, "partial": 1},
                         "clause": {…}, "modifier": {…}}}
}
```

页面上下文 `marking`（已注入模板）：`{labels: [{key, zh, short, group}], groups: {trunk:"主干", clause:"从句", modifier:"修饰"}}`。前端标签按钮的顺序和名字都从这里取，**不要在 JS 里硬编码**。

**老师端**（admin 看全部学生；teacher / assistant 只看 `TeacherStudentLink` 绑定的学生；其他人 401/403）：

| 方法 | 路径 | 返回 |
|---|---|---|
| GET | `/reading/study/review` | 页面，模板 `reading/study_review.html`（§7 新建），上下文 `marking` |
| GET | `/api/reading-study/review/students` | `{students: [{id, name, sentence_count, passage_count, last_activity}]}` |
| GET | `/api/reading-study/review/students/<id>` | `{student, passages: [{passage_id, test_id, title, sentence_count, submitted, skipped, first_average, groups: {trunk: {required, rate}…}, saved_count, last_activity}]}` |
| GET | `/api/reading-study/review/students/<id>/passages/<passage_id>` | `{student, passage, sentences: [{id, paragraph_label, sentence, translation, attempt}], saved: [{text, meaning_zh, sentence_id}]}` |

**Codex 审阅时重点看**：
- 权限范围是否和 `app.py:get_accessible_student_ids` 一致（这里没 import app.py，是照着写的）。
- 并发提交同一句会不会撞唯一键。需要的话仿照 `save_expression` 的 `IntegrityError` 处理。
- `_passage_summaries` 在学生做的篇数多时的查询量。

### 5.3 需要补的后端小改动

`GET /api/reading-study/expressions` 现在只返回 `saved: [normalized_text]`，整篇总结和老师页都需要释义。在**同一个接口**里增加 `items: [{text, normalized_text, meaning_zh, sentence_id}]`，保留 `saved` 字段向后兼容，并在 `tests/test_reading_study.py` 补一个测试。

## 6. 学生页前端（主要工作）

### 6.1 文件拆分

| 文件 | 职责 |
|---|---|
| `static/js/reading_study_marking.js`（新） | **纯函数 + 渲染器**，挂 `window.ReadingStudyMarking`，同时 `module.exports` 给 node 测试用。内容：`tokenize(sentence)`、`renderTokenLine(sentence, marks, opts)`（带叠加下划线的词行）、`renderComparison(result, sentence, labels)`（对照卡片）、标注列表渲染、状态文案表。学生页和老师页共用。 |
| `static/js/reading_study.js`（改） | 页面编排：模式切换、加载篇章和进度、标注交互、查词浮层、提交和跳过、整篇总结。原有「直接看解析」的渲染保留，作为模式之一。 |
| `static/js/reading_study_review.js`（新） | 老师页（§7）。 |
| `static/css/reading_study.css`（改） | 新增样式都加在这里，老师页也引用它。 |
| `templates/reading/study.html`（改） | 模式开关、身份提示条、标注工具栏容器；把 `marking` 写进 `READING_STUDY_CONFIG.marking`。 |

### 6.2 页面结构

- **顶栏**：在现有 `mode-switch` 里加分段开关「精读模式 | 直接看解析」，记在 `localStorage` 的 `rs-mode`，默认精读。
- **身份提示条**：`GET attempts` 返回 `student: null` 时，在工具栏下面显示「未识别学生身份：本次标注不会保存，老师也看不到。」以及 [去练习页验证] 按钮（复用 `data-practice-back`）。仍允许练习，只是不保存。
- **工具栏**：Passage 标签、进度「已完成 x/y」、[本篇总结]。
- **左栏**：原文按段落分组，句子按钮前加状态徽标（§3.2）。
- **右栏**：按 §3.1 的状态渲染。

### 6.3 标注交互（细节）

- **工具条**：5 个标签按钮（文字取 `marking.labels[].zh`，每个标签一个颜色）+ 一个「🔍 查词」工具。当前工具一直保持选中；默认选「主语」。
- **建标注**：选好标签 → 点第一个词（这个词高亮为「起点」）→ 点最后一个词，生成一条标注。两次点同一个词就是单词标注。点到起点前面的词时自动对调起止。按 Esc 或再点一次起点取消。不要求做拖选，有余力再做。
- **词行渲染**：每个词是一个 `<button class="tok" data-i>`，标点保持原样作为文本节点。一个词被多条标注覆盖时，用多层下划线叠加（外层范围大的在下、内层在上，最多画 4 层，`box-shadow: inset` 或伪元素都可以），颜色取各自标签的颜色。
- **「我的标注」列表**：按起始词顺序排列，每条显示 [标签色块] 片段原文 ✕。鼠标悬停时高亮对应的词。
- **草稿**：没提交的标注按 `rs-draft:{passage_id}:{sentence_id}` 存进 `localStorage`，切换句子不会丢；提交成功后清掉这条草稿。
- **提交**：至少要有 1 条标注，否则提示「先至少标出主语和谓语」。提交中按钮置灰。返回后用 `result` 渲染 ②，并更新左栏徽标。`saved:false` 时在对照卡片里注明「未保存」。
- **跳过**：弹确认框「跳过后会直接看到答案，这句就不算独立完成了」，确认后 POST skip，再渲染 ③。

建议的标签配色（和页面现有 sage 色系协调，可以微调）：主语 `#3b6fd8`、谓语 `#d0553f`、宾语/表语 `#8a5cc7`、从句 `#2f8e87`、修饰 `#b07a2a`。

### 6.4 对照卡片（`renderComparison`）

1. **头部**：「本句得分 70」（`score` 为 null 时显示「本句没有可自动核对的项目」），下面是主干、从句、修饰三条小进度条，显示 x/y（`groups[*]`，`required` 为 0 的那栏隐藏）。
2. **两行对照**：上行是「我的标注」（`result.marks`），下行是「参考答案」（`reference` 里 `label` 不为 null 的项），都用 `renderTokenLine` 画，学生上下一比就看出区别。
3. **逐项差异**（按 reference 顺序；学生多标的项排在最后）：

| 状态 | 图标 | 文案示例 |
|---|---|---|
| matched | ✓ | 主语 · 一致 |
| partial | ◐ | 主语 · 范围不完整：你标的是「The cutting」，参考是「The cutting of … earth」 |
| mislabeled | ⇄ | 你标成了「宾语/表语」，参考是「主语」 |
| missed | ✗ | 漏标 · 从句「which are important …」 |
| matched_optional | ★ | 加分 · 你还标对了「who came」 |
| optional | （默认折叠） | 参考答案还细分了 N 处（选做）▸ |
| extra（学生项） | ＋ | 多标 · 修饰成分「…」：参考答案没有这一项 |
| unverified（学生项） | ？ | 未核对 · 主语「Ants」：在参考主句范围内 |

4. `trunk_verifiable === false` 时，在卡片顶部提示：「本句参考答案只标了整个主句「…」（取 `status === "context"` 且 concept 是 main_clause 一类的项的原文），主谓宾请对照自查。」
5. 卡片下面接原有的三块解析：句子拆解（带语法术语弹窗）、难点说明、重点表达（可收藏）。参考译文已经在上方显示，这里不重复。

### 6.5 查词与积累

- 选中「查词」工具后，点一个词：调 `POST /api/practice/word-lookup {word}`，返回 `{ok, found, word, translation, phonetic?}`；字段以 `app.py:api_practice_word_lookup` 为准。在词下方弹出浮层，显示词、音标、释义和 [加入积累本]。429 提示「查询太频繁，稍后再试」，其他失败提示「暂时查不到」。
- 加入积累本：`POST /api/reading-study/expressions {text, meaning_zh, passage_id, sentence_id, source_kind}`。返回 401 或 `need_student` 时弹现有的身份框。已经在积累本里的词，按钮显示「✓ 已加入」（以 §5.3 的 `items` 判断）。
- 浮层的写法参考 `static/js/selection-translate.js`，但**不要直接引入那个脚本**（它是选中文字触发，和点词标注冲突）。

### 6.6 移动端与可访问性

- 宽度 ≤ 900px 时左右栏改成上下排列，右栏跟在所选句子后面或固定在下方，按现有 CSS 断点处理。
- 词按钮的点击区域不小于 32px 高；工具按钮要有 `aria-pressed`；对照卡片里的状态图标都要配文字，不能只靠颜色区分。

## 7. 老师查看页

- **模板** `templates/reading/study_review.html`：独立页面，样式沿用 `reading_study.css`，页面要出现「精读记录」字样（测试会查）。只用 `url_for('static', …)` 和本蓝图的端点，不要 include 依赖 app.py 端点的局部模板，否则最小测试 app 会报 BuildError。
- **布局**：
  - 左栏：学生列表，带搜索框，显示最近活动时间和做过的句数。
  - 右栏：选中学生后显示篇章卡片：标题、test_id、完成句数/总句数、首次平均分、主干/从句/修饰正确率、积累数、最近时间。
  - 点篇章卡片后显示逐句列表：原句、首次分数徽标、「先看答案」标记、提交次数。展开后用 `ReadingStudyMarking.renderComparison` 只读渲染**首次结果**；最近一次结果和首次不同时，加一个「看最近一次」切换。底部列出本篇积累。
- **入口**：在 `templates/base.html`「数据分析」分组里，「学习报表」下面加一条「阅读精读记录」，链接 `/reading/study/review`，仅 teacher / assistant / admin 可见。只改模板，不碰 app.py。

## 8. 测试

1. 现有和已写的：`.venv/bin/python -m unittest tests.test_reading_study tests.test_reading_study_scoring tests.test_reading_study_practice`。前端做完后**必须全部通过**（目前共 52 个，含现在留着的 2 个；§5.3 会再加 1 个）。
2. 新增 `tests/test_reading_study_marking.js`（`node --test`）：
   - 分词：直接复用 `tests/test_reading_study_scoring.py` 里 `TOKEN_CASES` 的两句，期望结果完全一样（前后端一致性的锁）。
   - `renderTokenLine`：嵌套标注时外层和内层的下划线层数和颜色都对；标点不变成按钮。
   - `renderComparison`：每种 status 都有对应文案；`score: null` 和 `trunk_verifiable: false` 时提示正确；所有输出都经过转义（用含 `<script>` 的句子测）。
3. 原有的 `node --test tests/test_reading_study_entry.js tests/test_practice_modes.js` 要继续通过。
4. **浏览器验收**（Playwright，本地起应用。先 `scripts/import_reading_study.py --create-tables` 导入数据，再跑 `scripts/create_reading_study_attempt_table.py --database <本地库>`）：
   - 桌面 1440 宽和手机 390 宽各截一套图：未作答、标了 3 条（含嵌套）、提交后对照、跳过、整篇总结、查词浮层、老师页。
   - 按参考答案完整标注一句应得 100；只标主语核心词应出现「范围不完整」。
   - 刷新后进度恢复；没做姓名验证时出现提示条且不保存；老师账号只能看到绑定的学生。
   - 切到「直接看解析」后，和改造前的行为完全一致。

## 9. 上线 runbook（必须先得到用户明确授权）

1. **先建表，再部署代码**。`CREATE … IF NOT EXISTS` 对旧代码没有影响。
   - 在服务器上确认生产 SQLite 路径（从 `config.py` 或环境变量的 `SQLALCHEMY_DATABASE_URI` 读，不要猜），**先备份**。
   - 跑 `python3 scripts/create_reading_study_attempt_table.py --database <路径> --dry-run` 看 SQL，再去掉 `--dry-run` 正式执行。脚本只用标准库，不加载应用。
2. 确认生产 `reading_passage_analysis` 已经有数据：用学生身份打开 `/api/reading-study/catalog` 看是否非空。如果是空的，按 Phase 1 的 runbook 先导入，否则入口一直是隐藏的。
3. 合并到 `main` 并 push，触发 GitHub Actions 部署。部署后检查：服务 active、workers=1、端口 5002、`/reading/study/<test_id>` 能打开、提交一句返回 `saved:true`、老师页 200。
4. 小程序**没有任何改动**，不需要上传。
5. 按 `CLAUDE.md` 更新 `docs/CODEX_HANDOFF.md` 和 `docs/WORKLOG.md`，写清建表时间、备份路径、部署 run 链接。

## 10. 明确不做（这一期）

学生写译文和译文对比、AI 点评、小程序端、同步到小程序生词本、老师给学生布置精读任务或批注、按学生推荐句子、SRS 复习积累本、改动参考数据或判分规则。

## 11. 验收标准

- [ ] 精读模式下，学生能标注、提交，并看到逐项对照，所有状态文案都正确。
- [ ] 参考译文直接可见；句子拆解、难点、重点表达在提交或跳过之后才出现。
- [ ] 查词浮层可用，能加入积累本；整篇总结能列出积累并删除。
- [ ] 进度存库，刷新后能恢复；保留首次结果，重做只更新最近一次。
- [ ] 老师页按权限显示学生、篇章汇总和逐句的首次对照。
- [ ] 「直接看解析」模式和原来完全一致；模考模式下入口仍然隐藏。
- [ ] unittest 全部通过（≥53 个）、node 测试全绿；ruff 和 black 通过；桌面和 390 宽截图都过一遍。
- [ ] 上线前得到用户授权；按 §9 的顺序执行；交接文档已更新。
