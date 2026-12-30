# D5.13 · Mac 媒体许可与加载链静态复核

**0.5.11（511）仍禁止分发。** 本工具只检查本机留存件、既有 Electron 45.8.2 darwin-arm64 宿主及已获准取得的原始 ZIP。仅供维护人员使用。没有启动、下载、修复、签名或准入功能。未测试播放、设备、真实服务和其他电脑。本文列出随包条款的复核线索，许可及专利结论留给发行审核。

## 本机复跑

限 Apple 芯片 Mac 和已恢复完整本地增量的可信独立树。先核对继承清单和维护源码，保持输入静止。已有 131 项清单中的两份交接已续写，复查其余 129 项。不要按检测结果改权限、清理隔离或覆盖原件。

```zsh
umask 077
M="$HOME/.local/share/studytracker/sage-media-20261227"
source "$M/qa/env13.sh"
cd "$U"
export TMPDIR="$M/work"
grep -Ev '  docs/(CODEX_HANDOFF|WORKLOG)\.md$' "$M/source/base.sha" | shasum -a256 -c -
shasum -a256 -c "$M/work/final.sha"
"$P" -IB -m ruff check --no-cache desktop/media
"$P" -IB -m ruff format --no-cache --check desktop/media
"$P" -IB desktop/media/test_review.py "$F" --zip "$Z"
"$P" -IB desktop/media/review.py "$F" --zip "$Z"
```

按顺序逐项检查。14 项测试应全部通过，测试只在指定的私有临时目录创建小夹具，二进制变化仅在内存模拟。末条命令预期退出 **2**。stdout 为一行 UTF-8 JSON，不转发用户路径、签名工具原文、诊断、未匹配材料的摘要或异常文本。成功核对的固定材料用相对路径和 SHA-256 标识。

| 退出码 | status | 含义 |
| --- | --- | --- |
| 1 | invalid | 参数、物理路径或材料缺失、不符或发生变化。两个路径必须完整，原件必填。 |
| 3 | error | 环境、工具、读取或维护基线异常，或检查中断。 |
| 2 | blocked | 仅此时有 `step=complete`、`upstream.status=matched` 及本轮详细证据。仍禁止分发。 |

所有分支固定 `deliverable=false` 和 [D5.12](../trust/README.md) 继承的 12 项分发限制。未完成时列表只表达既有政策。核验没有通过码。没有 JSON 输入、可选信任根、路径搜索或外部开关。运行环境、维护源码和系统工具须可信，不能防同权限并发替换或已被篡改的检查器。

[入口](review.py) 进程内调用 `trust.evaluate`，强制原件和完整清单。重新核对 ZIP 的摘要、发布字段及 584 项，宿主与应用中 588 项的对应关系、ASAR、许可副本、原生图及系统严格验签。将此次完整清单按 D5.12 命令行序列化（含末尾 LF），核对[原件主审](../../docs/reviews/student-practice-w6-20261218/d5-12-origin/README.md)冻结值 `b586155bb5dd8edae829c4d82b5b03a986fb9417de64d58a14ae7cae44a4d012`。只在二者一致后对已固定摘要的字节做以下窄范围分析。最后重验两树、声明及 ZIP 文件身份。版本或输出格式变化需重审。

## FFmpeg 实物能证实什么

[原生核验](linkage.py) 与 [FFmpeg 元数据核验](ffmpeg.py) 只针对这份 arm64 映像，不执行任何导出函数。

- ZIP 中 `Electron.app/Contents/Frameworks/Electron Framework.framework/Versions/A/Libraries/libffmpeg.dylib`、宿主同路径、应用内去掉 `Electron.app/` 的文件字节一致，2,301,904 字节，SHA-256 `0459c34824d9b04804b1ca3917244eaf6f1892127b40942a8bf4836e68ac6180`。原件匹配不能倒推安装渠道或分发许可。
- 从外部定义符号定位短函数，核对版本返回常量、许可返回地址、终止指令和对应字节。`av_version_info` 指向 `git-2026-08-25-e5441fe421`。avcodec、avformat、avutil 依次为 63.8.101、63.6.100、61.6.100，三处许可常量均为 `LGPL version 2.1 or later`。三处 `*_configuration` 符号共用一个将 X0 置零后返回的函数体，静态结果为空指针。不能从中恢复构建参数，也不能判定所有可选项关闭。
- 核对该映像文本和常量段地址映射、固定指令位置的 ADRP / ADD 目标、64 位链式重定位指针形态、各表末尾空项及逐项唯一的同址外部数据符号。解码器查询与迭代函数引用同一张表。完整符号见 `linkage.ffmpeg.staticTables`。只识别该版本的静态表，未跟踪完整控制流或模拟 dyld。

| 表 | 观察到的描述符 |
| --- | --- |
| 解码器 15 | H.264、AAC、FLAC、MP3、Vorbis、libopus 及 PCM 的 alaw、f32le、mulaw、s16be、s16le、s24be、s24le、s32le、u8 |
| 解析器 7 | AAC、FLAC、H.264、MPEG 音频、Opus、Vorbis、VP9 |
| 解封装器 7 | AAC、FLAC、Matroska、MOV、MP3、Ogg、WAV |

VP9 在解析器表中，未见对应 FFmpeg 解码器表项。H.264 描述符不能认定为 OpenH264，AAC 也不能认定为 FDK AAC。表项、符号、框架依赖均不足以证明浏览器选用的实现、硬件路径、编码能力、格式组合或实际播放。缺少表项也不能排除框架或系统另有实现。[D5.12 主审](../../docs/reviews/student-practice-w6-20261218/d5-12/README.md)记录的 Chrome 媒体构建配置与 proprietary_codecs 是上游声明，本轮只读本地证据，未独立取得该成品的 GN 参数、FFmpeg 配置头、完整提交、补丁或实际链接清单。

## 随附声明与待核条件

Electron 的 LICENSE 与 Chromium 的 LICENSES.chromium.html都在 `Contents/Resources/Licenses/`。[声明核对](credits.py) 只读 HTML，不渲染。按 501 段原序抽取 25 段，对照标题及原始 pre 内容摘要，再解码实体、合并空白并检查正文。序号从 1 开始，重复正文保留。下表仅覆盖选定线索，未核完传递依赖。

| 序号与标题 | 随附文字所列条件或需查明的范围 |
| --- | --- |
| 108 ffmpeg | 基础说明为 LGPL 2.1+，附 2.1 正文及其他文件声明。提及 `--enable-gpl`、`--enable-version3`、`--enable-nonfree` 各 3、4、1 次。分别涉及 GPL 部件、版本升级、可能导致不可再分发的组合。核外部库和 IJG 文件署名、修改说明。出现次数只统计声明。 |
| 9 AOM、80 dav1d、220 libgav1 | 前两段有二进制版权、条件和免责保留文字。AOM 另列专利 1.0、必要权利要求提供、许可随附和诉讼条件。libgav1 附 Apache 2.0，核修改标注、NOTICE 适用性与专利条款。 |
| 233 libvpx、461 WebM | 二进制声明、免责与禁止背书。另列针对特定 WebM 实现的专利范围、进一步修改例外和诉讼条件。 |
| 299 OpenH264、301 opus | 前者有 Cisco 版权与二进制声明保留要求，本段不能证明其他二进制或专利授权。后者含禁止背书及三个 IPR 引用 1524、1914、1526，未核引用的外部条件。 |
| 398–409 Symphonia | 12 段含 FLAC、MP3、PCM、Vorbis、容器等。MPL 2.0 第 3.2 节涉及可执行形式对应受覆盖源码的取得与通知。需另证实际包含的文件。 |
| 113 flac、227 libsrtp、238 libyuv、463 WebRTC、424 G.722 | 前四段核二进制声明、免责和背书限制。G.722 有贡献者对本人贡献的公共领域说明和另列的 CMU 来源，不能扩大到全部代码。 |

对 108 另核 LGPL 正文第 4、6 节等适用范围、显著提示和许可副本、对应源码及修改、用户自行修改及调试条款、可重新链接材料或合适的共享库替换机制、书面提供或同等获取途径。仅存在动态库不能证明签名及完整性策略下仍能满足相关条件。应在保留系统保护的方案中验证，另审实际地区、用途和编码格式的专利及再分发条件。

## 原生加载与保护

1. 主程序的 `@executable_path/../Frameworks` 和四个 Helper 的 `@executable_path/../../..` 均落到主包 `Contents/Frameworks`。按已核对的内部链接，框架入口经 `Versions/Current` 到 A。框架通过第 63 个库加载命令（`LC_LOAD_DYLIB`）请求 `@rpath/libffmpeg.dylib`。框架自身搜索路径依次是 `@loader_path/Libraries`、`@loader_path/../../..`。D5.12 连同继承路径只解析到前述 Libraries 文件。库自身的安装名为 `@loader_path/libffmpeg.dylib`，与加载方请求的前缀不同。库无自身 RPATH，唯一直接动态依赖为 `/usr/lib/libSystem.B.dylib`，不能排除静态编入的代码。
2. 在两级命名空间下，按序号 63 从框架取未定义符号和链式修正导入项，两边同为 45 个名称，在该库均有外部文本符号定义，含查找解码器、打开输入、送包与取帧。框架另有 AVFoundation、CoreMedia、VideoToolbox、AudioToolbox、CoreAudio 等系统依赖。未遍历全部导出树、运行时绑定位置、动态加载、系统缓存、环境影响或实际调用。
3. 两树 14 件原生字节相同。对应用内 14 件各自 CodeDirectory 的 4 KiB 代码页重新计算 SHA-256，合计 55,752 页，含 FFmpeg 558 页。只见链接器 ad hoc，标志 `0x20002`，无团队、CMS、特殊槽或内嵌授权。执行段标志为主可执行文件 1、库 0。未见强化运行时，不能认定强制库验证生效。两边主包、4 个 Helper 和 4 个框架均因缺资源封印严格检查失败，另 5 个独立文件含 FFmpeg 仅通过单文件检查。分页完整性不能验证发布者身份或绑定资源。
4. 外部核验确认 app.asar 全件与 12 个成员、Info.plist 头摘要、清单和入口一致。主包 plist 未绑定。框架 v1 位串 `101100011` 中内嵌 ASAR 验证、仅归档加载均关闭。Node 兼容入口、环境选项、命令行调试和文件协议额外权限位仍开启。逐位值见 `controls.fuses`。入口的归档位置、同级替代项和逐文件校验发生在 JS 入口被选中之后，无法认证自身的首次加载。

## Helper 与历史资源警告

[四项逐件记录](controls.py)在 `controls.helpers`。下表的名称 N 对应 `Contents/Frameworks/N.app/Contents/`，其下有 Info.plist、MacOS/N 与空的 0700 Resources。产品标识公共前缀为 `local.studytracker.sagepath.preflight.d511`。宿主路径将 Sage Path 换为 Electron，四份宿主 plist 均为 `com.github.Electron.helper`，无独立执行文件字段、构建号和版本号，四处均无 Resources 目录。

| N（产品名称及执行文件名） | 标识后缀 | 保留的代码标识 |
| --- | --- | --- |
| Sage Path Helper | .helper | Electron Helper |
| Sage Path Helper (GPU) | .helper.gpu | Electron Helper (GPU) |
| Sage Path Helper (Plugin) | .helper.plugin | Electron Helper (Plugin) |
| Sage Path Helper (Renderer) | .helper.renderer | Electron Helper (Renderer) |

归档 main.cjs 的静态顺序可按 `controls.entry.sourceOrder` 逐行复核。153 行启用 Electron 沙箱，157 行调用隔离目录初始化，158 行等待就绪，162–166 行建立非持久分区和权限限制，168 行构造窗口，173–175 行包含沙箱、上下文隔离与禁用 Node、页面脚本和开发工具，193 行静音。此处核查固定源码的标记和顺序，未证明每一进程实际沙箱状态。Apple App Sandbox 授权与 Electron 进程沙箱分开判断。

[D5.11 观察副本](../../docs/reviews/student-practice-w6-20261218/d5-11/README.md)曾报 `sandbox_extension_issue_file … Operation not permitted`，补空目录后仍出现。另一观察的 249 字节仅有长度记录，不能合并归因。未重试、未读实际日志或缓存。未确定发起者、目标 Helper 角色、具体访问动作、根因或影响，也不能归因于目录缺失、代码标识、签名或某一系统版本。原样短时观察也不足以排除警告。

## 后续最小顺序（均未执行）

1. 先核上游同版构建输入与产物对应、源码和变更、实际组件及许可审批。同步只用获批的既存脱敏证据核对观察副本与留存件差异、请求进程及角色、相对目标、操作和沙箱时序，对照同版上游调用位置。缺证据则保持阻断。不得以补目录、扩大授权或屏蔽诊断结案。
2. 另获授权后才在新基线验证最小修复，保持沙箱和隔离，固定相同观察时段与对照条件。警告仍在即停。逐项审核原生入口及文件权限，启用原生 ASAR 完整性与仅归档加载，收紧不需要的 Node 和调试入口。确定受控加载路径、可验证的源码与重新链接方案以及每个角色最小能力。
3. 最终字节固定后另行授权由内向外签名，核团队身份、强化运行时、库验证、每份授权与封印，再做公证、系统准入及第二台 Mac 验收。单独验证缓存退出与异常回收、实际媒体路径。服务与考试须独立审批。保持禁止外发，登录、扫码、正式模考、换卷仍关闭。
