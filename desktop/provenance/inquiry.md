# D5.17 · 公开材料询证候选稿

**内部待审，未发送。** [Electron 官网社区页](https://www.electronjs.org/community)将其他询问指向 `info@electronjs.org`。建议请该邮箱转给 [Releases 工作组](https://github.com/electron/governance/blob/main/wg-releases/README.md)中负责这次 macOS 构建的维护者。[官网职责说明](https://www.electronjs.org/governance)涵盖发行分支和发布工具。具体收件人、留存情况、提供权限和答复时间未知。

官网公开了地址。发邮件本身不会在公开仓库发帖，收件范围、归档和转发方式未确认，按可能公开处理。此事是材料询证，不走安全通报或缺陷报告。发送前请用户另行确认发件身份、收件地址、可见范围和最终英文。仅用公开版本信息，不附文件。若需转到公开论坛或索取非公开材料，另行确认。

## English draft

**Build records for Electron 45.8.2 on macOS arm64**

Hi Electron team,

Could you forward this to the maintainers who built `electron-v45.8.2-darwin-arm64.zip` in [run 50204567296, attempt 1](https://github.com/electron/electron/actions/runs/50204567296/attempts/1)? We’re asking about the FFmpeg library inside that archive.

1. Can you trace this build to the final source tree, including dependency revisions, applied patches, generated configuration, and compiler and linker logs?
2. Could you provide framework source or linkable objects, interfaces and scripts that we may redistribute? Recipients would need to relink against a modified FFmpeg library without Electron’s signing keys or internal services.

Public links would be welcome. Please note any sharing conditions, gaps or materials available only for review.

Thank you!

## 回件如何判读

- 先核答复人的维护职责、原始出处和对应版本。将主 ZIP 文件名、[声明 83247560](https://github.com/electron/electron/attestations/83247560)、任务尝试号及[原件 SHA-256](README.md)对齐。单独的 `ffmpeg-v45.8.2-darwin-arm64.zip` 是另一项输出。
- 第一问对应 [D5.16 构建方表](../sourcing/README.md)前四组。索引须能从输出追到最终可编辑树、Chromium、FFmpeg 及 Rust 供应目录的实际修订和变更、补丁结果、工具链、配置、命令和文件到目标的映射。只有标签、公开 DEPS 或签名声明仍缺实际输入。
- 第二问对应第五组。分别记录可取得、允许转交、仅供审核和缺失的材料，以及取得办法、期限和费用。原库、符号或仅限内部的脚本无法证明接收者能独立修改并重新链接。产品侧还要补加工和打包输入，独立重建、改库、核实际加载和系统保护须另行授权。
- 有可核实线索时按组补证，另审签发来源、实物、许可和专利。未回复或部分回复保留待核。若明确无法提供关键材料或不准转交，停止沿用原件路线并评估受控重建。任何回信都不自动填入 5+8 项或解除分发限制。
