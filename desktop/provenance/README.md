# D5.17 · Electron macOS arm64 原件的构建来源

**留存主 ZIP 的 Sigstore 构建声明验签通过。Mac 应用仍禁止分发。** 2026-12-28 在本机重读 D5.12 保存的 `electron-v45.8.2-darwin-arm64.zip`，121,176,633 字节，SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。没有重新下载 ZIP。仅这一件做了实物核验。

## 证据能说明什么

| 核对对象 | 已核结果 |
|---|---|
| [声明 83247560](https://github.com/electron/electron/attestations/83247560) | 本机既有 GitHub CLI 2.87.3 在禁网、空配置环境验证本地 bundle 和原件，退出 0，仅一条 `verificationResult`。证书记录的 OIDC 令牌签发者为 `https://token.actions.githubusercontent.com`。已验证的 Rekor 时间为 `2026-12-18T03:21:24Z`，日志为 `https://rekor.sigstore.dev`。 |
| 来源和身份 | 签发时为公开仓库 `electron/electron`，仓库 ID `9384267`，所有者 ID `13409222`，`github-hosted`，`workflow_dispatch`。[任务 50204567296，第 1 次](https://github.com/electron/electron/actions/runs/50204567296/attempts/1)及 `refs/tags/v45.8.2` 一致。来源、配置和签发工作流均指向 `829b69e8cb3579771a0412e5ba35f46aabc55de8`。 |
| 两份工作流 | 入口为 [macos-publish.yml](https://github.com/electron/electron/blob/829b69e8cb3579771a0412e5ba35f46aabc55de8/.github/workflows/macos-publish.yml)。证书 SAN 和 buildSignerURI 精确指向 [pipeline-segment-electron-publish.yml](https://github.com/electron/electron/blob/829b69e8cb3579771a0412e5ba35f46aabc55de8/.github/workflows/pipeline-segment-electron-publish.yml) 及同一标签。 |
| 已验声明 | in-toto Statement v1，`https://slsa.dev/provenance/v1`。8 个 subject 名称和 SHA-256 与 D5.16 留存的[发布清单](https://github.com/electron/electron/releases/expanded_assets/v45.8.2)逐项相符。另 7 项只比对清单，含独立 FFmpeg ZIP。resolvedDependencies 仅列上述 Electron 提交。 |

[GitHub CLI 的验证说明](https://cli.github.com/manual/gh_attestation_verify)区分证书、时间戳和工作流填写的声明。签名约束了声明的字节，不能证明声明列全实际输入，也不能确认当前仓库归属、运行时行为或构建环境的安全性。源码、补丁应用、组件纳入、可转交对象及重链接能力仍待[向构建方核实](inquiry.md)。沿用[原盘点](../sourcing/inventory.json)的 12 项阻断，包括上游材料未齐。构建方 0/5，接收者 0/8。Apple 代码签名、Developer ID、公证、库验证、独立重建、许可及专利须分开审。未运行应用或改变任何保护。

## 公开材料与本机信任依据

- 匿名 REST 请求遇到 403，返回的 core 余量为 0。依据 GitHub 声明页的[公开下载入口](https://github.com/electron/electron/attestations/83247560/download)独立取得单个 bundle，仅用 HTTPS，最多两次 HTTPS 跳转。未保存临时地址。响应摘要 `0a2e56bb2fcf99decc74826d6ec04dcef6acb47b34814b05547543507b1fbd4c`。用 `json.dumps(bundle, sort_keys=True, separators=(",", ":"))` 紧凑序列化再加一个 LF，保留原签名和载荷。DSSE 载荷摘要 `f3295f62db36bfdfa787dc715dda0935c556d5f760b65af505a369ad07107e6a` 与上轮一致。
- 以本机既有 gh 和内置信任起点为前提。在独立空 HOME 用[默认命令](https://cli.github.com/manual/gh_attestation_trusted-root) `gh attestation trusted-root` 取得两行，SHA-256 为 `b751601b8a079b8cbacff365715fa4f4dd769f90aed105cf517debc3903fcd91`。仅取与 `tuf-repo-cdn.sigstore.dev` 的公开 Sigstore 目标逐字段相同的一行。该 TUF 缓存的 root、timestamp、snapshot、targets 版本依次为 16、873、166、14。目标 `trusted_root.json` 长 6,787 字节，SHA-256 为 `6494e21ea73fa7ee769f85f57d5a3e6a08725eae1e38c755fc3517c9e6bc0b66`，与 targets 记录一致。未从待验声明生成信任根，未更改系统信任。
- 固定摘要只供复核这次快照。未另行审计 gh 的构建来源。离线复跑不会刷新 TUF 或核后续撤销。Public Good 的 timestamp 到期时间为 `2027-01-03T13:19:49Z`。新的决策应另取当时有效的官方材料并重新审查，保留本次快照。D5.16 缺信任材料导致未验签，原记录保持不变。

| 本次核验使用的文件 | SHA-256 |
|---|---|
| 本机 gh 2.87.3 | `67b51ba8ca861e0fcd4749d47eba740e8db8c799a8b18645833e904e09f7fb70` |
| `official.jsonl` | `6b00c4d4fd802de00aa56252fec0a2064d907d068c66354248136782a49a78eb` |
| `public-good.jsonl`（含 LF） | `3c2cc7f357dc064ec527fdcd78da6e9245c21a381e1abaa0f2b62b186bcac1a1` |
| D5.16 `release.json` | `eb1e6153acd0918a18e4ec7e68d38ba250b7ae88110cfe760656181968f989d7` |
| D5.16 `inventory.json` | `6ffac1f8eb6ef5c40a57d7a374c545f31b6929751e4ba542238c9c1956ee2a5c` |

## 离线复跑

[核验器](verify.py)只使用 Python 标准库、macOS sandbox-exec 和固定路径的 gh。传入四个本机绝对路径，依次为原件、声明、信任根、发布清单。设置 `TMPDIR` 为隔离、可写的绝对目录。固定盘点相对脚本读取。外部清单负责保护脚本和说明本身。

```zsh
B=/Users/REVIEW_USER/.local/share/studytracker/sage-provenance-20261228
source "$B/qa/env17.sh"
cd "$V"
export TMPDIR="$B/work/tmp"
shasum -a 256 -c "$B/work/final.sha"
args=("$ZIP17" "$B/work/official.jsonl" "$B/work/public-good.jsonl" "$A/qa/release.json")
"$P" -IB desktop/provenance/test_verify.py "${args[@]}"
"$P" -IB desktop/provenance/verify.py "${args[@]}"
```

- 最后一条应退出 **2**，表示 `zipProvenanceVerified=true`、`status=blocked`、`deliverable=false`。任何缺件、摘要错误、额外参数、验证异常或声明不符均退出 **1**，没有放行出口。
- gh 子进程使用临时 HOME、干净环境、本地 bundle 和指定根，禁止联网和文件写入（仅允许 /dev/null）。2.87.3 的 `--cert-identity` 与 `--signer-workflow` 互斥，采用前者精确匹配完整 URI。核对实际证书 22 项和日志时间戳，不把 verifiedIdentity 匹配规则当成证书值。核对已验 statement 与历史载荷、清单和原件，不能传入旧的成功输出替代验签。
- [9 组测试](test_verify.py)包含真实成功与 5 个错误策略、缺件和错件、非零退出附成功输出、零退出缺少可信结果、证书及时间戳变动、声明和清单差异、回执误填等。测试只变更临时或内存副本。
