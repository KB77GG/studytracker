# D5.13 主审 · Mac 媒体组件许可与运行时安全

2026-12-27，Apple 芯片 Mac，Sage Path 0.5.11（511）。**本阶段静态审查通过。应用仍禁止分发，保留全部 12 项限制。**

[维护端交付说明](../../../../desktop/media/README.md)列出离线检查器、选查条款与复跑方法。主审另查了上游构建文件，用 Apple 工具和独立脚本核对官方原件、宿主及三份应用。没有发现需要回退本阶段检查器的问题。[D5.12 原件核验](../d5-12-origin/README.md)及[旧版应用](../d5-11/README.md)均保留。

## 分发决策

| 事项 | 已有证据 | 放行前仍缺的证据 |
| --- | --- | --- |
| 来源和再分发许可，2 项 | 原件与宿主 584 项一致，随包 FFmpeg 声明正文与上游一致，解码器表与配置吻合 | 具体成品的构建记录、修改和对应源码，重新链接或替换方案，传递依赖、素材、编解码专利和地区许可审核 |
| 签名与开发者身份，5 项 | 14 个原生文件的 55,752 个代码页均与记录一致 | 宿主和应用各 9 项严格验签失败，两者均无可验证的开发者团队身份。尚无经验证的发行版签名 |
| 加载保护与辅助进程，2 项 | 一条明确的 FFmpeg 静态引用链，入口先启用沙箱，4 个资源目录存在 | 缺强化运行时及原生归档强制校验，旧资源警告的请求方、原因和影响尚未证实 |
| 公证、服务与设备，3 项 | 本地预检应用未变 | 无公证证据、获准的正式学习服务或第二台 Mac 验收 |

**建议下一阶段先核准分发材料和加固方案。** 先把需随附的源码、修改、构建说明、用户提示以及重新链接材料列成可验收的清单，再核签名及库验证是否与所选许可路径兼容。当前没有依据关闭任何系统保护或先向学生发送副本。

## 从版本到实物

1. [Electron 的依赖清单](https://github.com/electron/electron/blob/v45.8.2/DEPS#L4-L7)指向 Chromium 156.0.8078.159。[Chromium 的版本固定值](https://github.com/chromium/chromium/blob/156.0.8078.159/DEPS#L508-L511)和[依赖位置](https://github.com/chromium/chromium/blob/156.0.8078.159/DEPS#L2149-L2152)指向 Chromium 维护的 FFmpeg 修订 `9db86ce5b5b454dfc96c435f9f0723012980c37f`。[对应版本头](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/chromium/config/Chrome/mac/arm64/libavutil/ffversion.h)声明 `git-2026-08-25-e5441fe421`，与库内版本相同。两个标识各有用途，不应按短字符串推断完整源码。
2. [Electron 该版默认参数](https://github.com/electron/electron/blob/v45.8.2/build/args/all.gn#L49-L52)选择 Chrome 配置，`proprietary_codecs=true`。[对应 Mac arm64 配置头](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/chromium/config/Chrome/mac/arm64/config.h)中 `CONFIG_GPL`、`CONFIG_NONFREE`、`CONFIG_VERSION3` 均为 0，`CONFIG_LIBOPUS` 为 1。[组件配置](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/chromium/config/Chrome/mac/arm64/config_components.h)中开启的 15 种解码器与实物表逐项一致。上游默认配置与此成品的实际构建记录分别留证。
3. [Electron 补丁目标](https://github.com/electron/electron/blob/v45.8.2/patches/config.json)和[同版 FFmpeg 清单](https://github.com/electron/electron/blob/v45.8.2/patches/ffmpeg/.patches)列出一项加载路径调整和八项移植补丁。版本号不足以重建这一组合。现有材料未含发行方最终 GN 参数、补丁应用记录、完整源码归档和可复现构建凭据。
4. 主审使用 `nm`、`otool`、`dyld_info` 读取符号、常量、重定位和表项，未加载库。库摘要为 `0459c34824d9b04804b1ca3917244eaf6f1892127b40942a8bf4836e68ac6180`。avcodec 63.8.101、avformat 63.6.100、avutil 61.6.100 的许可常量均指向 LGPL 2.1 或以后版本。三个配置查询入口静态指向同一个返回空指针的实现，不能从库还原完整参数。

| 表 | 本机实际静态条目 | 判断边界 |
| --- | --- | --- |
| 15 个解码器 | H.264、AAC、FLAC、MP3、Vorbis、libopus，另有 9 种 PCM | 不据此推定 H.264 使用 OpenH264、AAC 使用 FDK AAC，或某种专利已获许可 |
| 7 个解析器 | AAC、FLAC、H.264、MPEG 音频、Opus、Vorbis、VP9 | 此表出现 VP9，当前 FFmpeg 解码表没有 VP9。框架和系统仍可能有其他实现 |
| 7 个解封装器 | AAC、FLAC、Matroska、MOV、MP3、Ogg、WAV | 未测试文件组合、真机解码、硬件路径、音频输出和实际学习材料 |

## 条款与交付材料

以下是工程复核清单，实际分发条款和专利范围仍需授权审查。维护端从 501 条声明中选查 25 条。主审重验这 25 条，又核对 CrabbyAvif 与音频降噪两条的标题、正文摘要。不同组件共享正文时仍保留各自序号。未声称审完全部依赖。

| 范围 | 证据和下一步 |
| --- | --- |
| FFmpeg，第 108 条 | 随包正文解码 HTML 实体后，与上游 [CREDITS.chromium](https://chromium.googlesource.com/chromium/third_party/ffmpeg/+/9db86ce5b5b454dfc96c435f9f0723012980c37f/CREDITS.chromium) 的 UTF-8 字节摘要均为 `903a6faa336b60d419bc6eb2bcffe4ca8bd9446735e5de4fcc901c80e9f22327`。正文中出现条件选项并不能判定成品开启这些选项。按 [LGPL 2.1 第 4、6 节](https://opensource.org/license/lgpl-2-1)及 [FFmpeg 分发指南](https://ffmpeg.org/legal.html)核对对应源码、修改、构建说明、许可副本、显著提示、用户修改与调试条款，以及适用的重链接或共享库安排。 |
| Symphonia，第 398–409 条 | 与 [Chromium Cargo.lock](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/chromium_crates_io/Cargo.lock#L1973-L2102) 的 12 个包名逐个对应，锁定版本均为 0.6.1。[主包说明](https://github.com/chromium/chromium/blob/156.0.8078.159/third_party/rust/symphonia/v0_6/README.chromium)标为 MPL 2.0。仍需核实此发行物所含文件和修改，按 [MPL 2.0 第 3.2 节](https://www.mozilla.org/en-US/MPL/2.0/#distribution-of-executable-form)准备受覆盖源码及取得方式通知。 |
| AOM、dav1d、libgav1、libvpx、WebM、OpenH264、Opus 等 | 对照[随包声明索引与条件](../../../../desktop/media/README.md)检查版权、免责、背书限制和专利授予范围。单凭标题不能证明链接了哪种实现。先确认实际分发地区、用途、格式、来源及适用的授权主体。 |

### 签名与替换安排须一起验证

[Apple 说明](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.disable-library-validation)指出强化运行时默认启用库验证，通常要求 Apple 签名或与主程序同一团队签名。仅凭存在一个动态库无法证明接收方能使用接口兼容的修改版。先评估保留库验证、提供对应源码及能在独立开发环境重新链接的必要材料这一方案。由许可审核确认适用路径，再以隔离构建和复验记录证明可行性。不要向接收方提供发行密钥，也不应把关闭库验证或系统保护作为交付办法。

## 运行时与辅助进程

- 主程序和 4 个 Helper 均引用 Electron Framework。框架的 `@rpath/libffmpeg.dylib` 在自身 Libraries 目录唯一命中。库的安装名为 `@loader_path/libffmpeg.dylib`，直接依赖仅 `/usr/lib/libSystem.B.dylib`。差异与 [Electron 的链接补丁](https://github.com/electron/electron/blob/v45.8.2/patches/ffmpeg/link_with_loader_path.patch)和[打包调整](https://github.com/electron/electron/blob/v45.8.2/BUILD.gn#L1465-L1472)一致。按 [Apple 运行路径说明](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/DynamicLibraries/100-Articles/RunpathDependentLibraries.html)对照了实际加载指令及内嵌链接。框架的 45 个 FFmpeg 导入均能在 1,663 个唯一导出名中找到，未测运行时绑定。
- 复算 14 件 CodeDirectory 及其代码页，并与 `codesign` 的完整目录摘要核对。14 件均仅带链接器临时签名，未见 Team ID、CMS 或嵌入授权。9 项缺少资源封印，5 项仅单文件通过。代码页完整性不能证明发行者身份。未签名、公证或访问钥匙串。
- `app.asar` 的头摘要与 plist 一致。功能位 `101100011` 仍允许 RunAsNode、Node 环境选项及调试参数，原生 ASAR 校验及仅加载归档均关闭。后续按 [Electron 功能位](https://www.electronjs.org/docs/latest/tutorial/fuses)和[归档完整性要求](https://www.electronjs.org/docs/latest/tutorial/asar-integrity)设计签名前的最小配置，逐项回归。应用入口只能在选中后自查。
- 4 份 Helper 的资源目录均为 0700 且为空。归档入口先启用 [Electron 进程沙箱](https://www.electronjs.org/docs/latest/tutorial/sandbox)再建窗口，另有限制权限和会话隔离。与 Apple App Sandbox 授权分开判断。[同版 Chromium 代码](https://github.com/chromium/chromium/blob/156.0.8078.159/sandbox/mac/seatbelt_extension.cc#L74-L84)含资源扩展请求逻辑。14 件中仅框架直接导入 `sandbox_extension_issue_file`，四个 Helper 均导入初始化接口。多进程可共享框架，系统组件也可能间接调用，不能定位具体发起者。
- [D5.11 的观察副本](../d5-11/README.md)补目录后警告仍出现。另一次仅有诊断长度，未并作同一事件。本轮未触发警告、读取用户缓存或日志。先核准已有脱敏证据能否对应副本摘要、角色、目标相对路径、访问请求及启动时点。仍不足时，待单独授权后在全新隔离目录做一次同条件、静音隐藏的最小观察，首次拒绝即停，只留脱敏分类。不得扩大权限或屏蔽诊断。

## 复跑和证据

本机日用树 H `/Users/REVIEW_USER/Desktop/studytracker` 为 main@6ded77d2，落后本机 origin/main 279，8 M、2726 ??。本次仅续写 H 的两份规范交接。来源 O `/Users/REVIEW_USER/Desktop/sage-path-origin-20261227` 与独立树 U `/Users/REVIEW_USER/Desktop/sage-path-media-20261227` 分别为 codex/sage-origin-20261227、codex/sage-media-20261227，均在 c360474d888711db954886575cf3cb9e9f9e2d0d，无上游。O 的 43 M、88 ?? 全部继承，O 未改。U 续写两份交接，其他 129 件保持原样，新增 `desktop/media/` 下 7 件及本报告，结束 43 M、96 ??，无暂存。

私有根 M `/Users/REVIEW_USER/.local/share/studytracker/sage-media-20261227`。`M/source/base.sha` 为 131 件起点，`M/work/final.sha` 为执行方 7 件，`M/qa/reviewed-source.sha` 为 136 件，其余两份交接及主审报告计入 `M/qa/full-139.sha`。均以相应工作树为根。`M/qa/evidence.sha` 以 M/qa 为根。离线摘要 `M/Sage-Path-D5.13.html`。旧版审计依赖当时 H 的交接顶部，本阶段开始前已跑通。后续在本机按下列顺序检查，保持留存件静止。

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-media-20261227/qa
source ./env13.sh
shasum -a 256 -c evidence.sha
"$P" -IB audit13.py full
"$P" -IB check13.py
"$P" -IB codec13.py
"$P" -IB signatures13.py
bash run13.sh
"$P" -IB page13.py
node page13.cjs
cd "$U"
shasum -a 256 -c "$M/qa/full-139.sha"
D=$(mktemp -d "$M/qa/oldtest.XXXXXXXX")
TMPDIR="$D" "$P" -IB desktop/trust/test_trust.py "$F" --zip "$Z"
rmdir "$D"
"$P" -IB desktop/media/review.py "$F" --zip "$Z"
```

- 末条应退出 2，`step=complete`、`status=blocked`、`deliverable=false`。执行方两次及主审对 A、B、F 的输出逐字节相同，`M/qa/verified.json` 的 SHA-256 为 `10013734e27f7e08336fcb63d6cd4079a5ef8ea6948d9e02a9dbb3b5254c5e12`。D5.12 的完整输出保持相同。核验只适用该固定版本及可信维护环境，换版或更换目录约定须重审。
- 主审独立通过 14 项新测试、24 项 D5.12 回归，无跳过。沿用 O 的 `"$P" -IB "$V/qa/strict_test.py"` 复核 66 个异常 ZIP 夹具。`run13.sh` 在 U 检查两组 Python 共 13 个文件的 Ruff 与格式，实测 15 个无效输入退出 1、错误工作目录退出 3，均不披露私有路径，不返回部分放行结果。冻结前后两次记录位于 `M/qa/check.KFw1kZiH`、`M/qa/check.NKzBVGND`。离线页在 1200、720、390、320 宽度下验证 7 个折叠项、键盘操作和无外部请求。
- 主审只查阅公开上游文本，Gitiles 通过原始文本接口比对。`M/qa/public-references.json` 保留 10 份公开文件的地址、摘要和选取的配置事实。`M/qa/web-index.json` 保留独立查阅的补丁文件名、默认设置和 12 个 Rust 包版本。`references.py` 需联网，未纳入离线命令。未重新下载官方归档、依赖或成品。未建立完整源码包。
- 本轮未启动被检应用、变更依赖、重打包、签名、公证、修改系统保护、联系生产系统或外发。未验证第二台机器、Windows、实际安装、缓存退出、音频及正式连接。真实登录、扫码、正式模考、换卷仍关闭。仅本机，未提交、推送、合并或部署。后端、网站、生产数据库、外部服务和小程序未改，小程序未上传、提审或发布。
