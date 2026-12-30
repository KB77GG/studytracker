# D5.12 · Mac 可信运行时与分发安全基线

2026-12-27，Apple 芯片 Mac，macOS 27.0.1。**本机离线核验器通过主审。D5.11 应用仍禁止分发。** 本阶段保留应用 0.5.11、构建 511 和原有 12 项限制。核验程序只读已指定的本机材料，不提供放行、修复、安装或签名选项。未经允许未下载原始归档。

[操作和状态码](../../../../desktop/trust/README.md) · [冻结版测试](../../../../desktop/trust/test_trust.py) · [D5.11 启动和搬移验收](../d5-11/README.md)

本机离线审阅页为 `/Users/REVIEW_USER/.local/share/studytracker/sage-trust-20261227/Sage-Path-D5.12.html`。它展示本次核验的静态结果，不访问实时服务。仅供维护者查看。

## 审阅决定

| 待办 | 实际证据与判定 |
| --- | --- |
| 来源与许可，2 项 | 官方 ZIP 摘要声明与安装包自带的 checksums.json 相同。未取得官方 ZIP，真实归档与运行时文件树的比对仍待完成。现有同名重封装件被拒绝。随包声明已建索引，分发许可待审核。 |
| Developer ID 与签名，5 项 | 宿主和成品各有两项缺口，分别为严格验证失败及缺少 Developer ID。另缺经核验的最终发行版签名证据。本轮不签名、不查询钥匙串。 |
| 运行时保护与辅助进程，2 项 | 未形成经审阅的强化构建。原生强制 ASAR 校验和仅限 ASAR 加载均关闭。辅助进程资源权限警告尚无可证实的根因或修复。 |
| 公证、学习服务与另一台 Mac，3 项 | 无公证证据，服务没有接通，未在第二台设备安装验收。学生登录、真实扫码、正式模考与换卷均未开放。原考试保护、旧版及 D5.9 合成演示保持原样。 |

核验器对完整本机材料返回 `2 / blocked`，损坏、缺件或提供了不匹配的 ZIP 返回 `1 / invalid`，操作异常返回 `3 / error`。三个分支都返回 `deliverable=false`。只有 `step=complete` 表示此次检查已完成。其余报告的阻断列表是继承的分发条件，不能当成每个项目都已测过。

## 主审独立取证

### 归档与宿主

- [Electron 45.8.2 官方发布清单](https://github.com/electron/electron/releases/expanded_assets/v45.8.2) 中 `electron-v45.8.2-darwin-arm64.zip` 的 SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。[上游安装器](https://raw.githubusercontent.com/electron/electron/v45.8.2/npm/install.js) 分开处理运行时下载与 npm 包。锁文件、npm 完整性声明和运行时 ZIP 的校验对象不同。本次只读公开资料，未获取任何新依赖。
- 复查本机现有 Electron 缓存位置、项目工作树及项目私有目录中该文件名。唯一命中为旧维护目录中的重封装件，SHA-256 `694b7ca46228b09390f701ed0584fdb9ef4482ee0fcea98ebbbbd43817fdb629`。D5.11 记录其普通文件一致。此次使用冻结版检查器复测时在摘要阶段返回 `digest-mismatch`，没有继续解析重封装件。不能依据相同文件名、解压内容或本机多个副本证明下载来源。
- [上游打包脚本](https://raw.githubusercontent.com/electron/electron/v45.8.2/build/zip.py) 的 macOS 非扁平路径使用递归压缩并保留链接。主审用系统 zip 对 9 个纯合成条目生成临时测试输入，含空目录、空文件、相对链接、储存和压缩数据。内部比较器通过，公开入口按固定摘要拒绝它。14 组改动和异常均拒绝。首次测试用例尝试直接替换已压缩明文，未实际改变数据，后按实际数据偏移修改并复验。此测试没有制作应用分发包。
- 尚未验证与官方 ZIP 的真实匹配分支。收到明确下载授权或已有授权原件后，保留全部元数据，先核来源和固定摘要，再只读比对条目、类型、权限和链接。若官方归档模式、空目录、附加字段与已解包树存在差异，先依据真实上游行为审阅，不能自动放宽检查。
- 宿主 584 项，应用 588 项。主审从文件内容与权限独立重算 3 份应用整树摘要，均为 `b136c2615bc1d005aa74d1cdff24635696a7292092e7284865e3d7e54e835595`。宿主 260 个普通文件，应用 259 个，共有 252 个文件内容一致。另核实 5 份 plist 变化、加入图标及 app.asar，排除宿主默认样例、原图标和外置版本文件。保留全部 14 条内部链接。全部 ASAR 12 个文件经现成 @electron/asar 二次核对。

### 版本、随附声明与许可边界

- 原生框架内版本标记与 [Electron 45.8.2 发布说明](https://releases.electronjs.org/release/v45.8.2) 一致，Chromium 156.0.8078.159、Node.js 24.24.0、V8 15.6.75.113-electron.c7ba4130c1049e77。已核对 14 个 arm64 Mach-O、最低系统声明 13.0、13 条静态包内加载关系。未模拟全部 dyld 搜索和运行时动态加载。
- 用独立 HTML 解析器从 LICENSES.chromium.html 读取 501 个非空正文和 490 个不同标题。10 个标题重复，按原序逐条保留。核验器保留 HTML 原文摘要，主审另记录实体解码并去掉首尾空白后的摘要。两种口径逐项还原相符。两个标题包含转义的单引号。未执行声明页面。
- 对照 [Electron 45.8.2 依赖清单](https://raw.githubusercontent.com/electron/electron/v45.8.2/DEPS) 的固定版本，主审完成以下正文比对。网页逐行还原上游文本，随包正文做 HTML 实体解码，两边仅删除空白字符后比较，保留标点和大小写。结果只说明这四段文字吻合。详见 T/qa/notices-upstream.json。

| 上游正文 | 随包位置 | 去除空白后字符数 | 结果 |
| --- | --- | ---: | --- |
| [Electron 45.8.2](https://raw.githubusercontent.com/electron/electron/v45.8.2/LICENSE) | LICENSE | 922 | 一致 |
| [Mantle](https://raw.githubusercontent.com/Mantle/Mantle/2a8e2123a3931038179ee06105c9e6ec336b12ea/LICENSE.md) | 声明 257 | 2058 | 一致 |
| [ReactiveObjC](https://raw.githubusercontent.com/ReactiveCocoa/ReactiveObjC/74ab5baccc6f7202c8ac69a8d1e152c29dc1ea76/LICENSE.md) | 声明 338 | 918 | 一致 |
| [Squirrel.Mac](https://raw.githubusercontent.com/Squirrel/Squirrel.Mac/fffea30e4a339a7f7d69a3391314b72548d209bd/LICENSE) | 声明 389，包含多项第三方说明 | 4512 | 一致 |

[Electron 同版本构建参数](https://raw.githubusercontent.com/electron/electron/v45.8.2/build/args/all.gn) 声明 Chrome 媒体配置并启用 proprietary_codecs。实物中包含 libffmpeg.dylib 及 LGPL 字样，声明 108 涉及多种构建条件。需按 [FFmpeg 的分发说明](https://ffmpeg.org/legal.html) 另核实际编译参数、源码及修改、对应的可替换和重新链接安排与编解码器许可。未完成其余传递依赖、品牌素材或分发条款审批。

### 签名、功能位和沙箱

1. 主审对原生文件及对应应用、框架单独执行 codesign 只读检查。两边均有主应用、4 个辅助应用与 4 个框架缺少资源封印，严格验签均返回 1。另 5 个独立文件仅通过原有 ad hoc 文件检查。14 件均未见开发者团队身份或强化运行时。宿主 4 个辅助应用的 plist 共用同一标识且无单独的可执行文件和构建号字段，产品已分别声明。签名中的代码标识仍来自宿主。首次审阅错误地假定宿主和产品 plist 结构相同，已分开按各自结构复验。参见 [Apple 的代码签名说明](https://developer.apple.com/library/archive/technotes/tn2206/_index.html) 及 [发行签名](https://developer.apple.com/documentation/xcode/creating-distribution-signed-code-for-the-mac)。
2. 固定框架中 v1 功能位为 `101100011`。依照[该版功能位定义](https://raw.githubusercontent.com/electron/electron/v45.8.2/build/fuses/fuses.json5)和 [ASAR 完整性说明](https://www.electronjs.org/docs/latest/tutorial/asar-integrity)，原生完整性验证和仅加载归档均关闭。Node 运行入口、环境选项和检查参数仍启用。外部完整性校验和 plist 头摘要不能替代签名前的最小能力审查。本轮没有修改这些位。
3. 原先观察副本对 Helper 的 Resources 发出权限警告，新增 4 个空目录后仍曾出现。主审只核对已封装入口顺序和实际目录，确认先启用沙箱、隔离会话目录再建窗口。不能据此定位哪个进程发起请求，不能归因于签名标识、某一目录或特定系统版本。参见 [Electron 进程沙箱](https://www.electronjs.org/docs/latest/tutorial/sandbox) 和 [Apple App Sandbox](https://developer.apple.com/documentation/security/app-sandbox)。本次不启动应用、不重试既有拒绝、不申请额外权限。
4. 主审在私有夹具发现旧检查逻辑会接受 0600 普通文件作为缓存根。冻结版已拒绝，14 组缓存异常、1024 项边界以及 10 行合成诊断的分类与去敏复验通过。未读取真实用户配置或日志。正常启动与异常退出的清理仍未实测。[Electron 生命周期与目录说明](https://www.electronjs.org/docs/latest/api/app) 描述了会话数据目录以及不同退出行为。后续按每次会话独立记录目录身份，等待写入进程终止，重新校验权限与链接。身份不明时保留现场，禁止按前缀删除旧目录。

## 本机证据与复查

本机验收区 T 为 `/Users/REVIEW_USER/.local/share/studytracker/sage-trust-20261227`。T/work/retained/Sage Path.app 为执行复建件，T/qa 为主审区。D5.11 两份对照件绝对路径见 T/qa/env12.sh。三者均未作为程序启动。执行侧压缩格式 JSON 与主审缩进格式 JSON 解码后相同。主审另独立检查旧归档拒绝。T/work/old.json 并非旧归档拒绝凭据。

| 本机文件 | SHA-256 |
| --- | --- |
| T/work/final.sha，8 件执行稿 | `fd4c9a2ada39b286113046bf098f8d868fd51583ae0f8149fca5c9b4451b4e39` |
| T/work/inventory.json，机器清单 | `a5922cd7fd8e6db449f32dd57caeeb9de0d6d6178a9cc3485432341393954105` |
| T/qa/frozen/inventory.json，主审复跑 | `2e5b3070002dc0fa451980a85fea7e198c33d160594f498e8c5d15e55b7510eb` |
| T/qa/reviewed-source.sha，127 件，另加两份交接和本报告 | `ffa83037c9df4021359f7c8e5edd2dcd71da75bef1b02b73bcd209c52ea53f02` |

当前只读复查使用下列命令。不会启动应用。

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-trust-20261227/qa
source env12.sh
"$P" -IB audit12.py full
"$P" -IB receipts12.py
(cd "$N" && shasum -a256 -c "$T/work/final.sha" && shasum -a256 -c "$Q/final-121-plus.sha")
```

本轮还在同一主审区执行以下命令。复跑测试需要新私有目录，勿复用已有标签。

- `"$P" -IB native12.py`、`"$P" -IB credits12.py`，输出 native.json 与 credits.json。附加的四段上游文本比较使用上述固定来源和规则，未把上游许可全文复制进仓库。
- `bash regression.sh base`，网页/PWA 和登录词汇共 36 组内容未变、记录 8 组、Python 27 项、网页 JS 223 项、主进程 50 项、D5.10 16 项和 D5.11 12 项均通过。未重跑历史实窗。
- `bash run12.sh frozen`，8 件执行稿在复跑前后摘要一致。Ruff 检查与格式、21 项专项均通过。另执行 archive12.py、profile12.py、check12.py。13 组参数、8 组路径或归档输入和 11 组应用异常均拒绝。错误工作环境返回 3，旧同名件返回 1，3 份完整应用无 ZIP 时返回 2。搬移、额外环境变量和清单去敏复测通过。未运行异常副本。
- `"$P" -IB summary12.py frozen`、`node summary12.cjs`，离线审阅页面在 1200、720、390 和 320 宽度验证 6 个折叠区、键盘及鼠标切换和零外部请求。只用独立无头浏览器查看这份静态报告。
- `"$P" -IB audit12.py save` 生成主审清单，完成交接后改用上方 full 复核。

## 工作树与下一步

H `/Users/REVIEW_USER/Desktop/studytracker` 为 main@6ded77d2，落后本机 origin/main 279，8 M、2726 ??，仅更新两份已有交接。来源 L `/Users/REVIEW_USER/Desktop/sage-path-bundle-20261227` 为 codex/sage-bundle-20261227@c360474d，无上游，43 M、78 ??，121 项保持不变。新稀疏树 N `/Users/REVIEW_USER/Desktop/sage-path-trust-20261227` 为 codex/sage-trust-20261227@c360474d，无上游。继承 L 完整 121 件后新增 desktop/trust 下的 8 件与本报告，另续改两份交接，收尾 43 M、87 ??。下一树须按完整 130 件清单及权限继承，单拉 HEAD 会丢失本地成果。

下一步先取得只读核验官方原件的授权或获准提供的原始 ZIP。按上述步骤核对基线，再从 N 根按[原件复核流程](../../../../desktop/trust/README.md)使用 `--zip` 与 `--inventory`。遇到差异先保留保护及输入，定位差异再决定后续构建。还需单独审查许可、缓存与辅助进程现有证据。签名、公证、安装、另一台 Mac 和真实服务均需另获授权。

仅本机可见。没有提交、推送、合并、发布打包、安装、签名、公证或外发。未更改系统设置、部署站点或前后端、修改生产数据库与外部服务，小程序未上传、提审或发布。
