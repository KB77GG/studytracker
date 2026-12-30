# D5.18 · Mac 对应源码和重链接材料的离线回件核对

**只整理追问，Mac 仍停发。** 本阶段仅做合成演练，没有登记正式回件。程序不能批准任何事项。构建回执始终为 0/5，接收者证据为 0/8，保留 12 项阻断。

[核对器](check.py)离线比对[材料表](../compliance/materials.json)、[盘点](../sourcing/inventory.json)及 [D5.17 主审](../../docs/reviews/student-practice-w6-20261218/d5-17/README.md)三份固定摘要。历史验签只涉及下列主 ZIP。这里不读 ZIP、不重验签，也不把同一任务的独立 FFmpeg 包、对象校验表或符号当作重链接套件。程序仅依赖 Python 标准库，按本机 macOS、Python 3.13 验证。

## 先跑合成演练

在本机可信树执行。核对器只往标准输出写一份 UTF-8 JSON。演练没有指定保存位置时使用隔离的临时目录，结束自动清理。

```zsh
F=/Users/REVIEW_USER/.local/share/studytracker/sage-intake-20261228
source "$F/qa/env18.sh"
cd "$Y"
export TMPDIR="$F/work"
shasum -a 256 -c "$F/work/final.sha"
"$P" -IB desktop/intake/test_check.py
"$P" -IB desktop/intake/demo.py partial
```

[生成器](demo.py)与人工检查走同一核对逻辑。核对结果退出 **2** 表示能判读但继续阻断，退出 **1** 表示整批拒绝。只有测试命令成功退出 0。每次演练都标明 `mode=synthetic`。要检查样本结构，可给生成器增加一个尚不存在的目录参数。该目录会保留，不可覆盖旧目录。

```zsh
caseDir=$(mktemp -d "$F/work/inspect.XXXXXXXX")
"$P" -IB desktop/intake/demo.py full "$caseDir/full"
"$P" -IB desktop/intake/check.py --synthetic "$caseDir/full"
```

| 场景 | 预期判读 | 退出 |
| --- | --- | --- |
| `none` | 未登记答复。先问最终可编辑树与可转交的框架材料 | 2 |
| `partial` | 有部分源码，仍缺补丁和变更。配方只有承诺，组件映射未答，重链接材料未齐 | 2 |
| `full` | 五组用途均登记，仅进入人工复核。仍缺独立的实质验证 | 2 |
| `denied` | 源码称无法提供，套件不准转交。停止沿用原件，另评估受控重建 | 2 |
| `conflict` | 源码答复冲突，暂不采信，要求澄清 | 2 |
| `missing` | 组件映射第 1 件已登记却未到 | 1 |
| `mismatch` | 配方第 1 件长度相同但摘要不符 | 1 |
| `wrong` | 平台为 x64，与本次 arm64 原件不符 | 1 |

## 人工整理一批材料

1. 由维护者先在工具外核对答复人的职责、出处及所指构建。只有能对齐本次目标的材料才登记。保留原始依据和取得条件供另审。不要把邮件、身份信息、链接、原始路径、密码、密钥、业务数据或审批文字放入索引。
2. 在可信的本机隔离位置新建专用目录，只放一份 `index.json` 和已隔离的普通文件。原始字节不改，文件改用代号。禁止用硬链接、软链接或子目录。不要把核对输出写回输入目录。未取得的材料不虚构文件条目。
3. 下方是可直接使用的空白索引，五组均须保留。填写后冻结目录，用 `"$P" -IB desktop/intake/check.py "$batchDir"` 核对，其中 `batchDir` 是该目录的规范绝对路径。不要改标合成件。每轮补件另建批次，保留上次报告及原始索引备查。

```json
{
  "schema": "sage-intake/1",
  "mode": "manual",
  "target": {
    "electron": "45.8.2",
    "platform": "darwin-arm64",
    "zipName": "electron-v45.8.2-darwin-arm64.zip",
    "zipSha256": "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e",
    "commit": "829b69e8cb3579771a0412e5ba35f46aabc55de8",
    "runId": "50204567296",
    "attempt": "1",
    "attestationId": "83247560"
  },
  "builderRequests": {
    "buildReceipt": {"answer": "none", "transfer": "unknown", "files": []},
    "sources": {"answer": "none", "transfer": "unknown", "files": []},
    "recipe": {"answer": "none", "transfer": "unknown", "files": []},
    "componentMap": {"answer": "none", "transfer": "unknown", "files": []},
    "relinkKit": {"answer": "none", "transfer": "unknown", "files": []}
  }
}
```

### 如何登记自述与在手件

- `answer` 取 `none` 未答、`partial` 部分答复、`offered` 称可提供、`unavailable` 明确无法提供或 `conflict` 互相矛盾。仅给线索可以登记部分答复和空数组。没有回复不能填成无法提供。
- `transfer` 取 `unknown` 未说明、`allowed` 自述可转交、`conditional` 有附加条件、`reviewOnly` 仅供审核或 `denied` 禁止转交。按全组必要材料中最严格的限制填报，不清楚则保留未知，冲突另标。未答必须配未知和空数组，无法提供必须配未知或禁止且无文件。
- `files` 中每件恰有五个字段。`name` 为小写 `f` 加三位半角数字和 `.bin`。用正整数 `bytes` 记字节数，`sha256` 填 64 位小写十六进制。`basis` 为 `reported` 时按上游清单录入，`local` 时仅有本机登记值，另追问原始清单。`roles` 为下表同组用途的非空数组。可一组多件、一件多用途。每件只能登记一次，不得复制或换名重复计数。跨组共用的整包只登记在主组，其余组保留待核。
- 仅登记所声称的用途。索引缺少某一用途时会列出中文缺项。若已登记文件却在目录里找不到，整批拒绝，先核实是否漏放或误报。

| 组 | 可用的用途代号 | 另行核实 |
| --- | --- | --- |
| `buildReceipt` | `issuer`、`job`、`outputs` | 责任与时间、任务和提交、输入至框架和库的摘要对应 |
| `sources` | `tree`、`locks`、`patches`、`changes` | 最终树、依赖与锁、九项补丁结果、分支差异和修改日期 |
| `recipe` | `toolchain`、`configuration`、`commands`、`packaging` | SDK、实际配置、编译链接日志、响应文件和加载名改写 |
| `componentMap` | `linkMap`、`dependencies`、`notices` | 文件至目标映射、外部库及十二个 Rust 包、许可与排除依据 |
| `relinkKit` | `frameworkInputs`、`interfaces`、`scripts`、`instructions`、`terms` | 可构建框架源码或可重链接对象、接口、脚本、独立重建说明、交付条件 |

## 怎样读报告

- `internalRecord` 给出固定的原件身份。`indexSha256` 绑定此次索引原始字节。相同输入可逐字节复跑。它不能证明该索引由谁制作或上次以来没有被同时替换。
- `groups` 按组分列 `upstream` 自述、`byteChecks` 实物长度和摘要复算、`missingInIndex` 未登记用途、`action` 停点和 `followUp` 追问。`reportedMatched` 只表示字节和抄录的上游值一致，`localMatched` 只表示本机自校。`state` 取 `unanswered`、`partial`、`terms`、`conflict`、`stop` 或 `review`。先看 `nextStep` 和有转交限制的组。即使全部为 `review`，仍需逐件审核。
- `independentReview` 的身份、内容、转交权和重链接标志均为假。`builderRequests` 五组、`recipientDraft` 八项原样留空。产品侧另补加工和打包记录，仍须按[接收者八项条件](../sourcing/README.md)独立验收，并另审许可、专利、签名及系统保护。报告不改变历史记录或发布开关。
- `invalid` 只给固定错误类别 `failedAt`、处理建议以及可定位时的组和组内序号（从 1 开始），不采信部分结果。不会回显输入路径、文件名、正文、未知键或异常文本。

## 安全边界

索引限 64 KiB、严格 UTF-8、无 BOM。拒绝重复键、未知字段、浮点数、错误类型、不同目标、重复文件名或摘要、单件用途重复。最多 64 个非空件，单件 8 GiB、合计 16 GiB，限额用于控制本地核对开销。既有规则和工具自身须先按外部冻结清单复核。

[文件读取](isolation.py)逐层打开目录，禁止跟随链接，用目录描述符限定访问，检查普通文件及单链接、长度、摘要、前后元数据和全量目录成员。不要传末尾斜杠、相对路径、网络挂载或含链接的临时目录。维护者应先确保本机离线、目录静止并且无其他写入者。工具不会联网、获取 URL、解包、运行文件或识别全部挂载类型。

合成字节按组、代号和用途生成。人工模式拒绝本期标识、旧版纸签演练标识及部分已知错件摘要。即使任意改写后与新索引自洽，仍不能由此验证版本声明、压缩包内部、真实来源或交付资格。不要将未经核实的附件用于构建、转交或发布。
