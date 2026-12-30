# D5.14 主审 · Mac 分发材料与运行时加固方案

2026-12-27，Apple 芯片 Mac，预检样本 0.5.11（511）。**通过本阶段材料与方案审阅。保留 12 项分发限制，不可向学生发送。** 未改写应用、功能位、签名或系统设置。未签发许可意见。

## 先核对什么

| 审阅对象 | 本次交付 | 放行前缺口 |
| --- | --- | --- |
| 构建方 | [版本清单](../../../../desktop/compliance/materials.json)与[重建方案](../../../../desktop/compliance/REBUILD.md) | 取得能关联实际成品的构建记录、完整源码与修改、构建配方、组件纳入范围、独立重新链接材料。5 组回执均为空 |
| 接收者 | [中文第三方说明草案](../../../../desktop/compliance/NOTICE.zh-CN.md)与主审的本地声明索引 | 源码归档、摘要、获取位置、备用联系、可用期限、条款审批、取件及重链接实测共 8 项待补。不得公布草案或虚构链接 |
| 安全与发行 | [9 个功能位和 14 件原生代码方案](../../../../desktop/compliance/HARDENING.md) | 待定项、按角色最小权限、沙箱警告、真实签名、公证、准入、设备与退出回收均须独立验证 |
| 维护人员 | [复核入口及范围](../../../../desktop/compliance/README.md) | 只能确认冻结文本一致。外部清单必须独立可信，不能以编辑 JSON 或重新计算摘要代替审批 |

**先取证，再选发行路径。** 先确认构建方能交付哪些材料。若现有成品无法对应到可交付的源码与重链接材料，先比较可追溯的替代候选或重新构建方案。每种候选均用同一套许可、播放、签名和系统保护标准核验。保留旧版，不就地修复。

## 主审独立核对结果

1. **版本一致。** 将 [D5.13](../d5-13/README.md) 的原始记录同前版清单及本机三份留存件分别对照，官方 ZIP 584 项、应用树 588 项、归档内 12 件与历史报告一致。三份输出逐字节相同。旧同名重打包件仍在解析前被拒绝。主审另核当前图标、入口、许可副本和归档头。原件、宿主、预检版本与未来发行版需分别维护身份和摘要。
2. **声明入口仍缺。** 应用 Resources 内有 Electron 的 LICENSE、LICENSES.chromium.html、图标与 app.asar。原始声明两件与 ZIP、宿主及三份应用相同。归档内 guide.html 与 main.cjs 未发现第三方说明或源码获取提示，现有预检页只提供重新检查和退出。未来候选应在应用与获取页给出可发现的入口，在离线环境能读许可，取件路径明示对应版本、校验方法、期限及失败联系。当前无获批服务或源码地址，不应为展示链接而放开预检页外部访问。
3. **完整保留索引。** 501 项中有 490 个不同标题，10 个标题重复。按原始 pre 内字节摘要计 284 份不同正文。主审按序逐项对标题、原始字节数、摘要和文本线索。39 条命中源码获取相关英文短语，属于优先复核线索。所有行均为待审，编号从 1 开始，未合并同名条目。命中不代表实际采用或必然存在某种义务，未命中也不等于已获授权。CSV 为内部索引，不能替代许可原文或证明完整依赖范围。
4. **核对来源。** [Electron 版本表](https://github.com/electron/electron/blob/v45.8.2/DEPS#L4-L15)的 Chromium、Node 和三项原生框架修订与已核基线一致。[Chromium 指定 FFmpeg 修订](https://github.com/chromium/chromium/blob/156.0.8078.159/DEPS#L508-L511)、[Electron 参数](https://github.com/electron/electron/blob/v45.8.2/build/args/all.gn#L49-L52)、[补丁顺序](https://github.com/electron/electron/blob/v45.8.2/patches/ffmpeg/.patches)分别核对。第 108 条原始 HTML 和解码正文使用不同的摘要口径，均匹配。9 项补丁未取得成品构建方的应用记录和校验回执，不能直接认定全部已应用。
5. **Rust 依赖。** 第 398–409 条分别对应 [Cargo.lock](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/chromium_crates_io/Cargo.lock#L1973-L2102) 中 12 个 Symphonia 0.6.1 包。另核 12 份 Chromium README，均列修订 `ee35874b571a35a9a6e15d3bc9a3aaf8f11fbeee`、MPL-2.0 和 Shipped yes。定位示例见[主包](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/symphonia/v0_6/README.chromium)与[MP3 包](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/symphonia_bundle_mp3/v0_6/README.chromium)。每份来源与许可文件位置见 G/qa/upstream14.json。上游标记不证明本架构具体纳入的文件和修改。清单中的 lockLine 沿用前次文本索引，定位时按包名和版本再核。

## 如何兼顾源码交付和系统保护

- 按 [LGPL 2.1 第 4、6 节](https://opensource.org/license/lgpl-2-1)核对应源码、显著提示、许可副本、修改和调试条款，明确选择的提供方式。针对自有站点，优先评估把同版本源码、修改、构建说明以及能够重新链接所需的应用侧材料放在同一下载位置，保留历史版本并验证独立取得。若改采书面提供方式，另审期限、对象、费用及兑现能力。不能只贴上游首页。[FFmpeg 指南](https://ffmpeg.org/legal.html)用于核对工程做法，实际组合与专利条件须专业审核。
- 对 MPL 覆盖文件单独核验[第 3.1–3.3 节](https://www.mozilla.org/en-US/MPL/2.0/)的源代码、通知、接收者取得和许可条件。逐件复核其他组件、媒体内容、图标、字体和品牌来源。不能由某个媒体组件的许可直接推断整包授权范围。
- [Apple 库验证](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.disable-library-validation)通常要求 Apple 签名或与主程序同团队签名。不要假定动态库可直接替换。优先评估接收者能否用独立身份在隔离环境重建并链接整套测试应用。验收须证明实际载入修改版库、接口兼容、合成媒体可用、未误用旧副本且保护未降低。签名身份能否取得、费用和许可路径单独审核。发行密钥不作为交付材料。

## 功能位映射与验收边界

[同版底层定义](https://github.com/electron/electron/blob/v45.8.2/build/fuses/fuses.json5)与框架实物 9 位均对应 `101100011`。下表以零起点索引对照 [Electron 文档](https://github.com/electron/electron/blob/v45.8.2/docs/tutorial/fuses.md)与 [FuseV1Options 定义](https://github.com/electron/fuses/blob/main/src/config.ts)。**索引 8 对应方案表的第 9 位。历史报告的 EnableWasmTrapHandlers 是内部标签，官方 API 名为 WasmTrapHandlers。** 不直接按报告字段生成配置。现有项目锁文件未列 @electron/fuses，未安装或引入该工具。将来必须固定工具版本并复核名称和索引。

| 索引 | 官方 API 名 | 实测 | 本轮建议 | 验收重点 |
| --- | --- | --- | --- | --- |
| 0 | RunAsNode | 开 | 关 | 确认没有依赖此入口的子进程 |
| 1 | EnableCookieEncryption | 关 | 待定 | 维持非持久分区。另审钥匙串、迁移和回退，不能假定切回原值即可恢复数据 |
| 2 | EnableNodeOptionsEnvironmentVariable | 开 | 关 | 外部选项不能改变应用行为 |
| 3 | EnableNodeCliInspectArguments | 开 | 关 | 不开启额外调试入口 |
| 4 | EnableEmbeddedAsarIntegrityValidation | 关 | 开 | 归档头与块校验，异常即拒绝 |
| 5 | OnlyLoadAppFromAsar | 关 | 开 | 缺件时不能回落到替代入口 |
| 6 | LoadBrowserProcessSpecificV8Snapshot | 关 | 待定 | 先验专用快照和版本约束 |
| 7 | GrantFileProtocolExtraPrivileges | 开 | 关 | 预检的内嵌数据页仍能重新检查与退出 |
| 8 | WasmTrapHandlers | 开 | 待定 | 核实际用途、信号处理、稳定性及权限 |

- [ASAR 要求](https://github.com/electron/electron/blob/v45.8.2/docs/tutorial/asar-integrity.md)需结合签名前的不可变内容和签名后的独立读回。将声明页、图标和许可附件纳入固定材料后，重建头、块、清单并验证入口，再由内向外签名。旧预检入口对所有者和 0600 权限的检查不能直接视作安装后策略。
- 分开审 8 件可执行文件和 6 件库或框架。按 [Apple 签名指南](https://developer.apple.com/documentation/xcode/creating-distribution-signed-code-for-the-mac)逐进程核最小授权，库不照搬进程授权。[JIT](https://developer.apple.com/documentation/BundleResources/Entitlements/com.apple.security.cs.allow-jit)只作为需要具体运行证据的候选，不预发给全部 Helper。签名后再按[公证要求](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)验证时间戳、公证、票据和最终制品。
- 资源拒绝仍未归因。本轮未重新触发。先取得经批准的脱敏记录再定最小验证条件，首次拒绝即停。禁止靠扩大权限、屏蔽警告或解释成目录缺失结案。真实登录、扫码、换卷和正式模考保持关闭，独立保留防作弊审查。

## 主审复验

从本机留存的离线环境运行。G 为 `/Users/REVIEW_USER/.local/share/studytracker/sage-compliance-20261227`。以文件系统与 Git 为准。`G/qa/upstream14.json` 存公开资料的提取结果，离线命令对照此记录，不向网站请求新数据。

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-compliance-20261227/qa
source ./env14.sh
shasum -a 256 -c evidence.sha
"$P" -IB audit14.py full
"$P" -IB input14.py
"$P" -IB catalog14.py
"$P" -IB reconcile.py
bash run14.sh
"$P" -IB view14.py
node view14.cjs
cd "$Y"
shasum -a 256 -c "$G/qa/full-147.sha"
"$P" -IB desktop/compliance/check.py
```

- 末条预期返回 2、`blocked`、`deliverable=false`。主审与执行侧输出完全一致，SHA-256 为 `facf3a835719b1f98de8b33a6393824518304684b43f6adc15ac4b048651cf0a`。本版校验 17 个固定文件的摘要，不能审定材料真实性、检测任意新增文件或替代应用实物核验。仓库范围和主审证据另由 `audit14.py full` 核对。
- 8 项 D5.14 测试在带 D5.13 证据时全部通过。另将固定文本与两个脚本放入新建临时目录独立测试，7 项通过、1 项因未带上阶段证据按设计跳过。D5.13 原有 14 项回归通过。Ruff 检查、格式和差异检查通过。记录在 `G/qa/run.0KGYk2Gw`、`G/qa/standalone.log`。
- 主审在私有临时副本实测 96 项异常，17 个单字节改动、17 个缺件、14 次伪填放行、13 次伪填取证、9 次功能位变化、9 次补丁状态变化、12 次包版本变化、1 个同内容符号链接和 4 组额外参数均被拒绝。测试后完整副本仍返回 2。
- 离线审阅页 `G/Sage-Path-D5.14.html` 与 `G/Sage-Path-D5.14-声明索引.csv` 均由留证生成。四种宽度 1250、780、390、320 下用本机已有无头静音沙箱浏览器检查分类、键盘、展开、检索、交叉筛选、清空和无结果状态。无横向溢出、页面错误或外部请求。页面不读写业务状态。CSV 为 UTF-8，标题以特殊符号开头时在导出列前加单引号，完整标题保留于 JSON。内部审阅资料不得作为学生附件。

## 工作树与下一步

日用 H `/Users/REVIEW_USER/Desktop/studytracker` main@6ded77d2 比本机 origin/main 落后 279，8 M、2726 ??，只续写两份规范交接。来源 U `/Users/REVIEW_USER/Desktop/sage-path-media-20261227` codex/sage-media-20261227@c360474d 无上游，43 M、96 ??，139 项原样保留。独立稀疏树 Y `/Users/REVIEW_USER/Desktop/sage-path-compliance-20261227` codex/sage-compliance-20261227@c360474d 无上游。继承 U 全部增量后续写两份交接，其余 137 件未改，新增 desktop/compliance 下 7 件和本报告，主审结束 43 M、104 ??。G/source/base.sha、G/work/final.sha、G/qa/reviewed-source.sha 分别列 139、7、144 件。含两份交接和主审报告的完整清单见 G/qa/full-147.sha 与 G/qa/final.status。

**建议下一阶段做独立的许可说明入口原型和合成材料取件演练。** 先在离线页面验证入口可发现性、阅读、版本匹配、缺件拒绝、摘要不符与备用渠道提示。合成材料须与正式交付和可信基线分开，不能冲抵 12 项限制。实际成品构建记录仍需另行取证。

仅本机。没有联系外部构建方、提交审批、下载新依赖、安装、启动被检应用、制作发行件、签名、公证、改动系统保护或验收第二台机器。未操作生产、后端、网站、小程序、数据库及外部业务服务。未 commit、push、合并、部署或外发，小程序未上传、提审或发布。
