# 给 Claude 的执行方案｜7天热榜阅读精读试做

请为 StudyTracker 的 7 天热榜阅读制作 3 篇逐句精读解析，按项目已有的 `reading_study_v1` 内容格式交付。每篇提交一个完整的 JSON，英文逐字沿用附件。由 Codex 复核内容和本地导入，试做通过后再决定是否扩到全榜。

## 固定篇目

取北京时间 2026 年 12 月 7 日 06:00 同步的榜单，每组取第 1 名。

| 热榜分组 | 篇名 | 段数 | 来源切分 | 交付句数 | `difficulty` |
| --- | --- | ---: | ---: | ---: | --- |
| Passage 1 | Katherine Mansfield | 7 | 46 | 43 | `simple` |
| Passage 2 | Facial Expression | 8 | 35 | 35 | `medium` |
| Passage 3 | Lawrence Johnston and Hidcote Garden V2 | 7 | 42 | 41 | `complex` |
| 合计 | | 22 | 123 | 119 | |

三个输出文件名与附件 `templates/` 中的文件名相同。

- `ninefen_2017137445843865602_65a0514e447d_p1.json`
- `ninefen_2063871798731182081_ed09ffeb10e5_p2.json`
- `ninefen_2071522493547462658_3de50774bf4b_p3.json`

## 如何使用附件

1. 解压任务包。先读本文和 `materials/reading_study_generation_standard.md`。有项目工作树时，可以再看 `data/reading_study/ielts16_test2_p1.json`、`ielts16_test2_p2.json`、`ielts16_test2_p3.json` 对应难度的解析写法。
2. 将 `templates/` 的三个 JSON 复制到 `submission/`。模板已锁定篇章 ID、段落标签、句序和英文原文。每句只填 `translation`、`structure`、`difficult_points`、`expressions`。用 `materials/reading_jijing/` 的全文核对承接和指代，用 `materials/manifest.json` 查看来源版本和每条句子的原始切分编号。
3. 模板已经合并三组来源误断。Katherine Mansfield 的 D 段第 4–5 条和 F 段第 2–4 条是人名缩写，Hidcote Garden 的 G 段第 1–2 条是引语加引述分句。每条来源文字均保留。按附件的 119 句写解析。若另发现疑点，用 `passage_id + 句子 id` 单独报出，保持附件句界、标点、拼写、原有 `(A)` 等段首标记及句序。

模板顶层的 `schema_version=1`、`generation_standard="reading_study_v1"` 固定。本批统一沿用 v1 允许的 `source_kind="reading_jijing"`，真实热榜来源及版本另记在清单。热榜 Passage 2、3 转成单篇网页后的显示序号是 1，模板的 `_p2`、`_p3` 仍对应来源篇章。

## 写作要求

- **翻译**。每句提供自然、准确的中文。保留否定、程度、比较、因果、时间、说话人和不确定性。遇到指代，结合全文判断。原文含糊的地方在难点里说清依据。
- **结构**。用 `{"text": "原句连续片段", "role": "subject", "level": 1}` 这类条目标明真正的句法关系。先标主干，再标从句、修饰和嵌套。主干为第 1 层，从句内部按实际嵌套递增。原文片段保留字面写法和实际顺序。同一句中有相同片段时，按原文出现顺序标出并注意词位定位。优先使用现有词表中的 `subject`、`verb_phrase`、`object`、`predicative`、`relative_clause`、`noun_clause`、`adverbial_clause`、`prepositional_phrase`、`participial_phrase`、`apposition` 等角色。词位与中文角色名由现有系统处理，原始条目只保留上述三个字段。
- **难点**。每句写 2–4 条，每条明确说明某个词、短语或分句跟谁发生关系、如何影响理解。长难句重点解释修饰对象、先行词、并列边界、非谓语逻辑主语、倒装、省略和引语。短句可说明谓语用法或上下文衔接，解释应贴合本句。
- **表达**。每句收 0–4 条值得积累的搭配或表达，使用 `{"text": "搭配或词条", "meaning_zh": "本句语境中的含义"}`。没有合适表达时用空数组。

示例使用自编原句，展示字段和解析粒度。

```json
{
  "id": "A-01",
  "paragraph_label": "A",
  "sentence_index": 1,
  "sentence": "Birds migrate in winter.",
  "translation": "鸟类在冬季迁徙。",
  "structure": [
    {"text": "Birds", "role": "subject", "level": 1},
    {"text": "migrate", "role": "verb_phrase", "level": 1},
    {"text": "in winter", "role": "prepositional_phrase", "level": 1}
  ],
  "difficult_points": [
    "migrate 用一般现在时描述规律，本句中的 migrate 是不及物动词。",
    "in winter 作时间状语，说明迁徙发生的时间。"
  ],
  "expressions": []
}
```

## 自检和回传

全部填完后在解压目录执行：

```sh
python3 verify_submission.py submission
```

自检调用包内的项目 v1 校验器，并比对模板，检查完整篇章、119 句原文、句序、段号及标注片段。通过后回传 `submission/` 的三个 UTF-8 JSON、终端的自检摘要，以及需要共同判定的句子清单（如有）。已发现的源误断不用再次汇报。

本次交付范围是精读内容文件。用户把三份原始 JSON 交给 Codex 后，Codex 会逐句核查主干、翻译及从句归属，核对角色能否被项目词表识别，再用当前判分器和临时数据库验收。验收结果逐篇列出通过或需回修的问题，定位到句子 ID。正式接入、教师结算或线上发布按后续授权处理。
