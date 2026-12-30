# D5.11 · Sage Path Mac 独立应用与可信分发准备

2026-12-27，Apple 芯片 Mac，macOS 27.0.1。**本机独立应用预检通过，跨机分发不通过。** 请勿将当前应用或 D5.9 维护目录发给学生。预检中显示 SP-10 就可以退出。学习服务、登录和扫码均未接通，正式模考和换卷仍关闭。

- [实现与使用边界](../../../../desktop/bundle/README.md)　·　[上阶段验收](../d5-10/README.md)
- 本机离线预览位于 `/Users/REVIEW_USER/.local/share/studytracker/sage-bundle-20261227/Sage-Path-D5.11.html`。可查看宽窄布局、帮助和异常提示，不需要打开应用。前三张图取自执行方一次性观察副本，异常图为模拟状态的模板渲染。主审保留这三张不含账号数据的图像，观察程序未进入成品。
- 本机私有根 R 为 `/Users/REVIEW_USER/.local/share/studytracker/sage-bundle-20261227`。执行件在 `R/work/retained/Sage Path.app`，主审件在 `R/qa/accepted/本机验收 ② (只读核对)/Sage Path.app`。两件连同最终代码复建件均逐项一致。不要双击或用访达改动验收件，额外元数据也会触发拒绝。
- 这是一个启动后做本机检查的 Apple 芯片应用。三科合成样题、临时服务和交卷流程仍属于 D5.9。本阶段没有向学生提供练习环境，也没有改变原站、小程序、历史预览包或考试保护逻辑。

## 审阅结论

| 检查 | 结果 |
| --- | --- |
| 封装和身份 | 版本 0.5.11，构建 511，协议 0.1.0-d17.0。主应用及 4 个 Helper 有单独的预检标识。256 像素图标实物见图册，ICNS 共 11 项、7 种像素尺寸。5 份 Info.plist 通过 plutil 和独立解析。 |
| 独立性 | 259 个普通文件共 270,561,783 字节，315 个目录含根，14 条内部链接。14 个 arm64 Mach-O 与既有宿主原件字节相同，最低系统声明 13.0。lipo、otool 和加载指令检查均未见 Homebrew 或开发目录动态依赖。 |
| 内嵌客户端 | 自有可执行文件加载 app.asar。独立 Python 解析器和 @electron/asar 读取的 12 个文件与头摘要吻合。入口、清单、说明、包声明和 8 个原 JS 模块均已核。模块与 D5.10 新编译稿及 D5.9 的同名件一致。无默认样例、额外加载目录、维护脚本、开发入口、业务服务、数据库、批准文件或题库素材。 |
| 真实短时启动 | 同一份搬移并改为中文文件名的副本启动两次，主审件启动一次，均使用全新 HOME、TMPDIR、工作目录和干净环境，只有隐藏静音两个参数。加载和绘制后均返回 `isPackaged=true`、`SP-10`、`visible=false`、`muted=true`，stderr 为空，进程退出 0。另按最终 smoke.py 复验通过，维护端回收临时目录。 |
| 运行边界 | 主进程 lsof 抽样看到了副本自身和框架，未见访问开发依赖或 IP 套接字。未完整抓包，也不据抽样推断所有子进程网络行为。主窗口沙箱和上下文隔离开启，关闭网页脚本、Node 和开发者工具。默认会话拒绝请求，预检只允许当前内嵌页面，未开监听。 |
| 重建及异常 | 双构建、并发写同一目标仅一份成功、改名搬移、ditto、内容清单比对均通过。主审另外验证 22 组文件、权限、链接及元数据拒绝和 5 组路径拒绝。缺件时 gate 返回 1。损坏副本均未启动。 |
| 交互 | 执行方观察副本实测展开帮助、重查两次和退出。主审将原显示和事件处理代码抽出，在独立隐藏 Electron 窗口依次提供 SP-10、11、12、13、14、10 测试输入，点击重查 5 次再退出，未观察到额外页面请求。5 个状态的离线渲染各测 1040、800、390、360 宽，另测 14 组判定输入及 8 组实参。合成输入只验证分支和交互，不能证明真机系统拦截或损坏时一定能看到提示。 |
| 可信分发 | 原宿主、成品的 `codesign --verify --deep --strict` 都退出 1，`codesign -dvvv` 均显示原生 adhoc、无资源封印。本轮未做任何签名。分发检查返回 2，`deliverable=false`，12 个阻断项与执行方一致，完整证据见 `R/qa/accepted/gate.json`。 |
| 沙箱与缓存 | 长时观察副本对 Helper 的 Resources 报 `sandbox_extension_issue_file … Operation not permitted`。补齐全部 4 个空资源目录后仍出现，已停此项且保留保护。主审独立显示测试进程也有 249 字节诊断输出，只记录长度，未归因。原样短时成功不能消除此项。自动测试由外层回收，普通启动或崩溃可能留下临时缓存。 |

**未验证** 访达双击、无参数前台、红点或菜单退出、长时使用无警告、安装卸载、冷启动系统准入、公证票据、另一台 Mac、其他系统版本、Windows、正式帐号与音频。当前所有者权限和严格元数据检查仅适合维护目录，不适合作为安装后校验策略。

## 基线和证据

| 项目 | 本机记录 |
| --- | --- |
| H 日用 | `/Users/REVIEW_USER/Desktop/studytracker`，main@6ded77d2，落后本机 origin/main 279。开始及结束 8 M、2726 ??，仅滚动更新两份原有交接。 |
| K 来源 | `/Users/REVIEW_USER/Desktop/sage-path-delivery-20261227`，codex/sage-delivery-20261227@c360474d，无上游，43 M、69 ??，112 件未变。 |
| L 本轮 | `/Users/REVIEW_USER/Desktop/sage-path-bundle-20261227`，codex/sage-bundle-20261227@c360474d，无上游。新建稀疏树继承 K 全部 112 件，起点 43 M、69 ??，执行后 43 M、77 ??，加此报告共 43 M、78 ??。仅两份交接续改。 |
| 清单 | R/source/base.sha 112 件。R/work/final.sha 8 件。R/qa/reviewed-source.sha 118 件，SHA-256 `3a92719a800342ce4438f112977d409dd4c002185a11c4bedffffa49364ad7d7`。再加 L 的两份交接及本报告，共 121 件。只拉 HEAD 会丢失本地成果。 |
| 整树 SHA-256 | `b136c2615bc1d005aa74d1cdff24635696a7292092e7284865e3d7e54e835595`。含目录、权限及链接，外层名称、时间、inode 不计。 |
| app.asar SHA-256 | `44a9158392556e4c1e73a655965b2da60a4917f00317a69ebe138b85acfcc286`，66,718 字节。头摘要 `c4f38a56ab66a4b589e049c2226f5b0bd7de6c27e0aff624cd96591eb275e1b7`。 |

新增 `desktop/bundle/` 的 bundle.py、archive.py、icon.py 用于组装、归档和图标，main.cjs 为预检入口，audit.py 校验和阻断分发，test_bundle.py、smoke.py 为回归及原样启动检查，README.md 为说明。另新增本报告。源码与本机产物均未提交、推送、合并或外发。未安装依赖、未制作分发包、未签名公证，未部署网站、前后端或外部服务，未触碰生产数据库、真实资料或更改系统设置，小程序未上传、提审或发布。

## 主审复查

在本机使用现成环境。下面只核对文件、签名信息和证据，不启动桌面应用。

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-bundle-20261227/qa
source env11.sh
"$P" -IB audit11.py full
"$P" -IB receipts.py
(cd "$L" && shasum -a256 -c "$R/work/final.sha" && shasum -a256 -c "$Q/reviewed-source.sha")
```

本轮还执行了以下独立测试。已用标签不能复用，结果保存在 R/qa。复建需要新标签，且只能在同等获准的私有环境进行。

- `"$P" -IB source.py` 和 `bash baseline.sh before`。K 旧验收通过。网页/PWA 24 组加登录和词汇 12 组未变，记录 8 组，Python 27 项、网页 JS 223 项、主进程 50 项，D5.10 专项 16 项，D5.9 构建专项 8 项通过。D5.10 隐藏静音实窗依次核对 5 个状态，未重做 D5.9 三科交卷。见 source.log、before.log。该历史脚本中的 D5.10 full 要求 H 和 K 首条交接相同。H 进入 D5.11 后请按上方复查当前清单，勿回退 H 来运行旧首条检查。
- `bash review.sh accepted`。对应用字节已固定的候选运行双构建、搬移、原样冷启动、独立显示测试、异常拒绝、界面和当时的 11 项专项。见 accepted.log。早期 otool 将以括号结尾的辅助进程名误当成归档成员，已改为在隔离临时目录对同摘要、无括号的副本只读分析。较早的应用树 fea05fe5 已作废。不要重启长时观察来绕过沙箱警告。
- `bash final11.sh frozen`。执行对话补强宿主元数据、诊断输出检查和加载指令测试后，按 R/work/final.sha 复建并比对应用、图标和分发报告，重复异常拒绝和短时原样验收。Ruff、格式、Node 语法和最终 12 项均通过。见 frozen.log。多余测试副本已核对后回收。
- `node logic.cjs`、`"$P" -IB album11.py`、`node album11.cjs`。离线图册 4 个视图在 1280、780、390、320 下可用，鼠标及键盘切换通过，无外部资源。`"$P" -IB audit11.py save` 在冻结后建立主审清单，`"$P" -IB audit11.py full` 比对两树交接及三树 Git 状态、清单和回归。复核器仅供本机，不能替代平台签名。

下一步建议先核准上游来源及许可，确定能保留系统保护的辅助进程方案与缓存生命周期。若要继续开发学习服务，先将下述独立合成环境做成离线可测的接入约定，另行授权网络和签名等动作。当前阶段到此为止。

## 可信分发准备

### 来源证据的边界

- 对照 [Electron 45.8.2 官方发布资产](https://github.com/electron/electron/releases/expanded_assets/v45.8.2)，Apple 芯片 macOS 版原始 ZIP 的 SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。本机 npm 包 checksums.json 声明相同。仅查阅公开元数据，没下载依赖。仓库锁文件与构建输入一致，校过 Electron、ASAR、TypeScript、arm64 编译器和 Node 类型包版本。
- 本机项目下 7 份解压后的 Electron 目录及 D5.9 副本，其文件摘要、可执行标志、内部链接和目录结构均一致。旧构建区里另有一份同名 ZIP，摘要为 `694b7ca46228b09390f701ed0584fdb9ef4482ee0fcea98ebbbbd43817fdb629`。D5.5 以前的 build.mjs 有从 dist 重建 ZIP 的步骤。旧 ZIP 中 260 个普通文件内容与本机 dist 一致，容器摘要与官方原始 ZIP 不同，未用作本轮构建输入或来源凭证。
- 仍缺经独立核准的原始下载件。得到授权后，用可信渠道核验原始归档、版本和来源，再比对解压树、锁文件与嵌套组件。复核 Electron、Chromium、各内嵌组件及品牌资产再分发条件。保留许可文本只能证明文件随附。
- 当前 Electron Framework 的 v1 功能位为 `101100011`，保持原生二进制未修改。原生 ASAR 完整性及仅从 ASAR 加载均未启用。维护端逐件校验、ASAR 文件哈希和 Info.plist 头摘要不能替代受信的原生加载和签名。正式版本应在签名前按 [Electron 功能位](https://www.electronjs.org/docs/latest/tutorial/fuses) 与 [ASAR 完整性说明](https://www.electronjs.org/docs/latest/tutorial/asar-integrity) 配置并独立验证归档约束，停用非必要的 Node 运行、环境和调试能力，按所选版本核验框架内的完整性信息。此轮未更改原生功能位。
- 建议保留自有站点单应用 DMG 路径。先冻结包标识、版本、内容、最小权限和更新策略。另获授权后再用 Developer ID 对嵌套组件、主应用和分发容器按由内向外的顺序签名，核验强化运行时、时间戳和权限，提交最终容器公证，检查日志并装订验证票据。参阅 [Apple 签名](https://developer.apple.com/documentation/xcode/creating-distribution-signed-code-for-the-mac)、[封装](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution)、[公证](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)及 [Electron 代码签名](https://www.electronjs.org/docs/latest/tutorial/code-signing)。本轮只读检查，不查证书库、不申请、不签名、不上传。
- 第二台 Apple 芯片 Mac 仍需单独授权。普通账户从获准渠道取得与验收记录相同的文件，保留系统保护和下载隔离。在不依赖开发工具的环境中，检查原生系统提示、首次启动与再开、目录搬移、旧版共存、退出清理、卸载和重装。系统拦截时停止。安装测试与接入测试分开记录。

### 学习服务接入方案（未实现）

D5.9 的 [入口](../../../../desktop/src/main/index.ts) 和 [会话层](../../../../desktop/src/main/session.ts) 明确隔离已封装程序与实验室临时信任。[地址策略](../../../../desktop/src/main/policy.ts) 和 [桌面通道](../../../../services/practice_channel.py) 严格限于本机回环。保留原逻辑。安装通过不能授权访问题库、作业或账号。

1. 若后续获准联网内测，先建独立合成环境，专用 HTTPS 源、独立数据库、合成账号、独立开关、限制有效期。客户端只接受发布配置中核准的来源，不信任环境变量、启动参数、任意 URL 或已有登录状态。正常验证系统信任链与主机名，不移植临时 CA，不改系统信任。
2. 新建与本机实验室隔离的接入路径。无身份预检先取版本和通道状态，拒绝异源、重定向、不兼容和非预期响应。兼容响应或客户端版本头不能作为身份凭据。服务端另行确认试点、用户角色、资料归属与权限，维护暂停和最低版本限制。
3. 使用独立非持久会话，保留原请求白名单、模考防作弊、回执校验和退出确认。学习桌、账号登录和扫码设计保留，真实扫码、正式考试及换卷继续关闭。音频、三科交卷、草稿恢复、只提交一次、退出后换人、凭证失效和离线失败需逐项实测。关停试点后保持可解释的本地停止页，不能降级接入日用站点或改为局域网监听。
