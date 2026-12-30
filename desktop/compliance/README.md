# D5.14 · Mac 分发材料与运行时加固审阅稿

**仅供内部审阅。Sage Path 0.5.11（511）仍禁止分发。** 基线为 macOS arm64、Electron 45.8.2、客户端协议 0.1.0-d17.0。依据 [D5.13 主审](../../docs/reviews/student-practice-w6-20261218/d5-13/README.md)整理。未制作发行件，未运行、修改、签名或公证应用。这里没有授权文件、发行开关或法律结论。

## 审阅顺序

1. **对版本。** [机读清单](materials.json) 的 `observed` 记录已观察的应用树、宿主、库、ASAR、许可副本及保护状态。详见[宿主与应用差异](../trust/README.md)和[静态审查](../media/README.md)。`basis` 以 SHA-256 标识前阶段留证。仅针对这些字节及对应版本。
2. **向构建方取证。** `upstreamLeads` 给出依赖修订、9 项补丁文件名、12 个 Symphonia 包版本、锁文件行号和声明序号。这些是上游线索。按 `builderRequests` 索取实物构建凭据。按[对应源码和重链接方案](REBUILD.md)核实际输入、修改、链接、接收者能否独立复建。保留 Mac 库验证。
3. **审接收方材料。** 按 `recipientDraft` 和[中文提示草案](NOTICE.zh-CN.md)核原文、对应源码、可用的获取途径、许可与专利范围。所有【待…】都阻止发布。由专业审核人逐版本决定。
4. **审运行时。** 结合 `fuses` 与[加固方案](HARDENING.md)核 9 个功能位、14 件代码、入口、沙箱和缓存。先查脱敏警告证据。另行获准后才可验证新候选、身份与签名、公证、更新和第二台设备。正式服务及考试另审。
5. **逐项复核。** `blockers` 原序保留全部 12 项限制，每项有责任角色、缺口和验收证据。阶段表示下一项工作。builder 向构建方索取，authorized-test 待单独授权验证，professional 待专业审批。所有证据槽仍为空。候选值仅供评估。任何 `null` 均为待补或待决定，不能解释为未修改、无需审批或已经通过。

声明序号从 1 起计。第 108 项 `preHtmlSha256` 针对原始 pre 内 HTML，`creditsSha256` 针对上游正文，与随包文字解码实体后的对应关系见主审。版本标记、提交、上游默认值和实际构建参数各自记录。清单内网址仅供定位，本地检查不请求网络。

**失效条件。** 架构、版本、提交、依赖或补丁、构建配置、归档、原生文件、签名、权限、功能位、附件或获取渠道改变，或用途与地区变化，均须另立候选、保留旧件、重核关联证据和全部限制。不得给本清单填入批准值来解除阻断。

## 离线复核

使用已核可信的完整工作树和 Python 3.13 标准库。从树根运行，`P` 指向已有解释器。无需应用、原始 ZIP、用户目录或网络。跨工作树保留本目录和所引用的 D5.11–13 源码与报告。不要只取 Git HEAD。

```zsh
"$P" -IB desktop/compliance/test_check.py
"$P" -IB desktop/compliance/check.py
```

[一致性检查](check.py)只核对固定文件和前阶段关键基线的字节摘要，无输入选项。预期退出 **2**，`step=complete`、`status=blocked`。参数、缺件或差异退出 1（invalid），读取异常退出 3（error）。均输出一行 JSON、固定 `deliverable=false` 和原 12 项。没有放行码。检查范围不含实物、网址可用性、其他源文件或审批真实性。工具及其外部冻结清单须独立可信，无法防止维护工具本身被替换。

本机主审复跑可从私有根设置环境。先核外部冻结值，再执行[测试](test_check.py)。指定 D5.13 留证目录时增加原始报告、版本索引和配置依据对照。未提供时只做树内测试。Ruff 仅用于开发检查。

```zsh
umask 077
G="$HOME/.local/share/studytracker/sage-compliance-20261227"
source "$G/qa/env14.sh"
cd "$Y"
export TMPDIR="$(mktemp -d "$G/work/tmp.XXXXXXXX")"
grep -Ev '  docs/(CODEX_HANDOFF|WORKLOG)\.md$' "$G/source/base.sha" | shasum -a256 -c -
shasum -a256 -c "$G/work/final.sha"
"$P" -IB -m ruff check --no-cache desktop/compliance
"$P" -IB -m ruff format --no-cache --check desktop/compliance
"$P" -IB desktop/compliance/test_check.py "$M/qa"
"$P" -IB desktop/compliance/check.py
```

两份交接续写后从继承清单排除。若主审另有改动，以主审冻结清单为准。测试与检查不得替代人工核对或批准分发。
