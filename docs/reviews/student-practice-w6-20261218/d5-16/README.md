# D5.16 主审 · Mac 媒体组件的源码与重链接材料

2026-12-27，Apple 芯片 Mac，Sage Path 0.5.11（511）本地预检件。**工程评估通过，原件继续停发。** 原件有可追踪的公开构建记录，尚无足以让独立接收者复建、改库、重新链接并验证实际加载的材料。完整构建回执 0/5，接收者证据 0/8，保留全部 12 项限制。无法从本次查阅判断维护者是否另有留存、能否转交或费用多少。

- [三条路线、五组询证和八项验收](../../../../desktop/sourcing/README.md)及[机器盘点](../../../../desktop/sourcing/inventory.json)由执行对话冻结。盘点只认既有回执。本报告另列主审查到的上游资料，不将公开线索填进实际构建的空栏。
- 本机决策页 `/Users/REVIEW_USER/.local/share/studytracker/sage-sources-20261227/Sage-Path-D5.16.html`，SHA-256 `893e1525d203c0858ed0033da66d93a24de92da76dbe364b5842ef5812551036`。可离线读，附仅含公开标识的英文询证草稿。未发送。主动点参考链接才离开本地页。

## 最值得先确认的两件事

1. 指定下表主 ZIP 和发布任务，询问**能否把产物追到实际使用的最终可编辑树**。请构建方分别说明可提供、可转交、仅供审核及缺失的材料。索取各依赖和工具链的确切修订、全部补丁应用情况、生成配置、真实编译和链接记录、文件到目标的映射。产品工程需另补从官方宿主到 Sage Path 的加工记录。
2. 确认**能否提供可独立重链接的框架侧材料**。需要接口、可构建源码或可重链接对象、生成与打包脚本、适用条件和交付路径。产品工程再补应用侧输入。独立接收者不能依赖发行私钥或内部服务。只取得动态库、符号文件、仓库地址或一份说明书都不能完成这项验证。

两项都有实物依据后再安排独立试验。沉默或部分回复保留为待核。若明确拿不到或不准转交，优先评估从源码另建受控版本并自存全部输入及对象。若维护投入无法持续，再评估移除随包 Electron 的 Swift / WKWebView / AVPlayer 方案。仅更换播放器仍留下原组件。任何候选都要重验来源、许可、系统保护、媒体路径、离线隔离及防作弊。

## 从公开清单能追到哪一步

| 对象 | 主审独立核对 | 不能据此作出的判断 |
| --- | --- | --- |
| [Electron 45.8.2 发布清单](https://github.com/electron/electron/releases/expanded_assets/v45.8.2) | 68 个有摘要的发布附件和 2 个标签源码归档入口。主包 `electron-v45.8.2-darwin-arm64.zip` 的 SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。重新读取 D5.12 已缓存原件，共 584 个 ZIP 条目。按入口改名关系重新计算 14 个原生文件的摘要，均与 D5.13 预检记录一致，库为 `0459c34824d9b04804b1ca3917244eaf6f1892127b40942a8bf4836e68ac6180`。 | 清单未标出完整对应树或独立重链接套件。没有下载其他附件或检查其内部。两个标签归档不能单凭名称证明带齐 [DEPS 外部依赖和构建步骤](https://www.electronjs.org/docs/latest/development/build-instructions-gn)。 |
| [GitHub 构建声明 83247560](https://github.com/electron/electron/attestations/83247560) | 分别用主包和单独 FFmpeg 包的 SHA-256 读取公开声明，两次载荷一致。8 个 darwin-arm64 输出名及摘要与发布清单相符。[任务 50204567296](https://github.com/electron/electron/actions/runs/50204567296) 第 1 次尝试，`refs/tags/v45.8.2`，SLSA v1 的 resolvedDependencies 只列 Electron 提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`。 | [声明验签](https://docs.github.com/en/actions/concepts/security/artifact-attestations)尚未完成。隔离 HOME、禁网的本机 gh 未初始化 Sigstore 验证器，退出 1。不能据此判定签名无效，也不能记为可信来源通过。即使后续验签成功，该字段也没有列出完整 Chromium / FFmpeg / Rust 输入。与 Apple 整包签名和公证分开审。 |
| [主程序构建](https://github.com/electron/electron/blob/v45.8.2/.github/workflows/macos-publish.yml#L122-L143) | darwin-arm64 使用 release、关测试工件、启用符号。[release.gn](https://github.com/electron/electron/blob/v45.8.2/build/args/release.gn) 导入 [all.gn](https://github.com/electron/electron/blob/v45.8.2/build/args/all.gn)，共享库，Chrome 和 proprietary_codecs 开启。实际样本 15 个静态解码表项与[对应参考头](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/chromium/config/Chrome/mac/arm64/config_components.h)顺序吻合。 | 工作流定义不能还原运行时所有参数。实际库的三个配置查询静态返回空指针。表项、45 个导入或 1,663 个导出名都不能单独证明功能可用、解码器被调用或格式权利已清。 |
| [单独的 FFmpeg 构建](https://github.com/electron/electron/blob/v45.8.2/.github/actions/build-electron/action.yml#L342-L348) | `ffmpeg-v45.8.2-darwin-arm64.zip` 清单 SHA-256 为 `82ad36e0e33d49ca1b8e24f018d0feb74f642c1f8c2f1d3d119a344d2fc1d40c`。[独立参数](https://github.com/electron/electron/blob/v45.8.2/build/args/ffmpeg.gn)改为 Chromium 并关闭 proprietary_codecs。[上传脚本](https://github.com/electron/electron/blob/v45.8.2/script/release/uploaders/upload.py#L122-L127)取独立输出。[该配置参考头](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/chromium/config/Chromium/mac/arm64/config_components.h) 13 项，少 H.264、AAC。 | 这是配置对照，未取独立 ZIP，未加载或替换库。不能当作内置库等价件、源码或重链接套件。整机可能走别的媒体路径，须实测。 |
| 编译中间件 | [发布动作](https://github.com/electron/electron/blob/v45.8.2/.github/actions/build-electron/action.yml#L394-L412)在上传前清理 Default/obj，声明关联上传路径。[PGO 说明](https://github.com/electron/electron/blob/v45.8.2/build/pgo_profiles/README.md)及版本状态文件可定位 macOS arm64 和 V8 的优化数据名与摘要，已记入 refs.json。 | 对象文件是否在其他地方保留、优化数据是否仍可取得和允许转交均未知。另询证对象留存、响应文件、链接图、SDK 与工具链获取方式，避免只问调试符号。 |

## 源码线索和实际适用范围

- [Electron DEPS](https://github.com/electron/electron/blob/v45.8.2/DEPS) → [Chromium 156.0.8078.159 DEPS](https://github.com/chromium/chromium/blob/156.0.8078.159/DEPS) → Chromium FFmpeg `9db86ce5b5b454dfc96c435f9f0723012980c37f`。按[索引](https://github.com/electron/electron/blob/v45.8.2/patches/ffmpeg/.patches)只读核对 9 份公开补丁，保存顺序、目标文件及公开文本摘要。首项调整构建加载路径，另外八项涉及容器或解码代码。与打包阶段的[加载名调整](https://github.com/electron/electron/blob/v45.8.2/BUILD.gn#L1563-L1568)分列。没有应用补丁、比对最终源码树或验证实际构建修改。两份参考配置的 GPL、NONFREE、VERSION3 均为 0，LIBOPUS 为 1，仅作复建核对线索。
- [Chromium Cargo.lock](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/chromium_crates_io/Cargo.lock#L1973-L2102) 中 12 个 Symphonia 0.6.1 条目均未提供包 checksum。逐包核对供应目录两份元数据，24 个 Git 对象标识复算一致。[版本记录示例](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/chromium_crates_io/vendor/symphonia-v0_6/.cargo_vcs_info.json)指向 `ee35874b571a35a9a6e15d3bc9a3aaf8f11fbeee`，12 份[校验记录](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/chromium_crates_io/vendor/symphonia-v0_6/.cargo-checksum.json)均为空文件映射。不能据此判源码损坏或不存在。要补最终目录逐文件摘要、实际特性、修改与目标纳入关系。
- 审核人需结合成品判断 [LGPL 2.1 第 4、6 节](https://spdx.org/licenses/LGPL-2.1-or-later.html)下的源码提供、修改和调试权、可重链接材料或合适共享库机制的条件。结合 [FFmpeg 项目建议](https://ffmpeg.org/legal.html)和 [MPL 2.0 第 3 节](https://www.mozilla.org/en-US/MPL/2.0/#distribution-of-executable-form)审对应源码、通知和取得办法。此处重链接试验是工程验收设计，未作法律裁定。25 条媒体选查及额外 26 条关键词线索不代表 501 条已完成审查。具体编解码授权、地区、用途及素材另核。
- [Apple 库验证说明](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.disable-library-validation)要求注意强化运行时下 Apple 或同团队签名的限制。保留库验证，按[既定方案](../../../../desktop/compliance/REBUILD.md)验证接收者能否独立重建完整测试应用并使用自己的合适身份。原件不动。合成样例必须证明改库生效，且不能回落到其他副本。练习回退变速与模考按服务端时间恢复分开验收，失焦、断线、离线及交卷约束不降级。

## 复跑记录

执行冻结四件，主审逐件读代码和说明，核对本地播放、考试时钟与前期回执。未发现需要退回的评估错误。`check.py` 只接受固定记录和类型，依赖外部摘要保护其自身与说明。正常状态仍退出 2。离线复跑如下。

```zsh
A=/Users/REVIEW_USER/.local/share/studytracker/sage-sources-20261227
cd "$A/qa"
source ./env16.sh
shasum -a 256 -c evidence.sha
"$P" -IB seal.py full
"$P" -IB audit16.py full
zsh run16.sh
(cd "$L" && shasum -a 256 -c "$A/qa/full.sha")
```

- `reviewed-source.sha` 固定 160 件，摘要 `914e4e5eb5236271367d1553fb25b58e46873aed849c7cf777ca44441f947a7b`。另加双交接及本报告共 163 件。`evidence.sha` 固定 35 件复核材料，摘要 `d3d537a68bf87adcfdc4cafb5ae96c3cc463444f1acedbf607545ed68130de3c`。
- `run16.sh` 含 Ruff 检查和格式检查、本期 7 组与 D5.14 的 8 项回归、两检查器的退出码及逐字节对照、ZIP 比对、37 个命令行异常用例与 349 处结构变更拒绝、两个对照样本均保持阻断。D5.16 输出 SHA-256 `74a88d4c5c043eb173a47be0b67b423e30fc3cda5147d5337ede6738ca3c0eae`。旧检查器仍为 `facf3a835719b1f98de8b33a6393824518304684b43f6adc15ac4b048651cf0a`。决策页重建一致，静音无头 Chromium、WebKit 各测 1200、390、320 像素宽，键盘展开收起、文本边界和无外部请求均通过。未点击外链。
- 可选联网复查仅限公开文本及元数据，未并入离线脚本。`"$P" -IB upstream.py public refs` 生成或比对 release.json 和 refs.json，共 28 份参考记录。发布 REST 接口 403 时改读 GitHub 展开清单，部分原始文本 503 时用同标签 GitHub 内容接口或对应提交复核。`vendor.json` 源自 GitHub 只读连接器，`"$P" -IB vendor.py` 再核 24 项。`"$P" -IB signed.py` 从公开接口取声明流入禁网子进程，未使用登录凭据，失败见 signed.log。无验签放行结论。
- 仅本机。未取新源码包、二进制、依赖或信任根，未安装、编译、实测重链接、运行产品、签名、公证、改系统设置或第二台 Mac 验收。无生产、真实账户、数据库、小程序或发布操作。询证尚待明确授权，未向维护者发送任何信息。
