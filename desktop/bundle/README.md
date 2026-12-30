# Sage Path 学习桌 · D5.11 Mac 独立应用预检

**仅限本机私有目录，分发检查阻断。请勿安装、外发或转交学生。** 适用于 Apple 芯片、macOS 13 及以上的设计目标。目前仅在一台 macOS 27.0.1 的 arm64 Mac 上做过隐藏静音验收，未用访达双击、测试安装或获准接入服务。

应用版本 0.5.11，构建号 511，阶段 D5.11。预检沿用客户端协议版本 0.1.0-d17.0。内部标识 `local.studytracker.sagepath.preflight.d511` 与四个辅助进程的标识均独立，正式标识待核准。

## 预检能做什么

应用从自己的 `Contents/MacOS/Sage Path` 加载包内 `Contents/Resources/app.asar`。正常入口不需要参数、项目目录、终端、外部 Node、Python、服务或账号。原件的自动验收只使用下文的隐藏方式。正常可见窗口、应用菜单、⌘Q 和红点仍待人工验收。

- **SP-10** 表示系统、内嵌文件和必要客户端导入检查通过，学习服务尚未开放。请退出等待通知。“重新检查”只重做本机检查，无法开启服务。
- **SP-11** 请在“关于本机”核对芯片和 macOS。**SP-12** 需要配套应用。**SP-13** 文件不完整或有变化。**SP-14** 预检未完成。请退出并联系维护者，只提供阶段号和提示编号。不要发路径、整屏截图、账号或学习记录。
- 系统拦截、程序入口或归档本身损坏时，窗口可能无法出现。请停止，不更改权限、系统安全设置、证书或隔离标记。移动前先完全退出，整份移动应用，不逐件替换或覆盖旧版。丢弃只处理自己取得的整份副本。
- 可在本树阅读 [D5.10 离线设备指引](../delivery/guide.html)。旧页为上一阶段，D5.11 构建时复用其内联图形与版式，并更新阶段及提示。新图标由 [icon.py](icon.py) 用几何图形绘制，系统字体，不引入旧图库或额外字体。

## 离线复跑

在已恢复全部继承增量的 L 树执行。仅用本机现有解释器及依赖，目录须为物理绝对路径、当前用户所有、0700、无附加元数据。不要用同步或安装目录。请只在有权限的工作区内新建验收目录，以下命令不显示前台窗口。每个命令单独检查，遇到非预期结果或系统拦截即停。

```zsh
cd /Users/REVIEW_USER/Desktop/sage-path-bundle-20261227
P=/Users/REVIEW_USER/Desktop/studytracker/.venv/bin/python
W=/Users/REVIEW_USER/.local/share/studytracker/sage-bundle-20261227/work
B=desktop/bundle
umask 077
RUN=$(mktemp -d "$W/recheck.XXXXXXXX")
A="$RUN/Sage Path.app"
"$P" -IB -m ruff check --no-cache "$B"
"$P" -IB -m ruff format --no-cache --check "$B"
node --check "$B/main.cjs"
"$P" -IB "$B/bundle.py" build "$A"
"$P" -IB "$B/bundle.py" verify "$A"
rc=0
"$P" -IB "$B/bundle.py" gate "$A" || rc=$?
test "$rc" = 2
TMPDIR="$RUN" "$P" -IB "$B/smoke.py" "$A"
"$P" -IB "$B/bundle.py" verify "$A"
TMPDIR="$RUN" "$P" -IB "$B/test_bundle.py"
TMPDIR="$RUN" "$P" -IB desktop/delivery/test_stage.py
```

- `build` 独占构建到新目录，验证成功后才以 macOS 排他改名落盘。读取 [D5.10 构建器](../delivery/stage.py) 和 [既有依赖定位](../lab/runtime_inputs.py)。先验证 Electron，再以锁定的 TypeScript 7.1.2 编译，重新核对 D5.10 暂存摘要。仅使用八个指定编译模块和离线页。构建侧使用现有 Pillow 12.0.0 生成 ICNS。全程不调用 Forge、安装、签名、公证或上传工具。
- `verify` 在外部可信源码中固定整树摘要，返回 0 仅说明逐项复算与该基线相同。按相对路径记录目录、文件或链接，含空目录、权限、文件 SHA-256 或原始链接目标，按 [audit.py](audit.py) 和 `lab.blob` 的排序规则序列化。检查所有者、普通文件单链接、标记、附加属性及 ACL。目录、可执行文件及内部链接 0700，普通数据 0600。时间戳、inode 和最外层名字不入摘要。访达添加元数据也可能使严格核验失败。不要移除安全标记。发现变化请保留原件并在新目录重建。
- `gate` 对完整宿主及应用分别执行只读 `codesign --verify --deep --strict` 和 `codesign -dvvv`。完整但阻断时为 2，候选不完整或无法执行检查时为 1。始终 `deliverable=false`。即使签名标签看似有效也不能放行。未查询钥匙串、公证服务或系统安装准入。
- `smoke.py` 先校验再从临时空目录运行原件，使用独立 HOME 与 TMPDIR，仅带 `--no-startup-window --mute-audio`。程序只在两个开关同时出现时进入安静模式，其他额外参数被应用入口拒绝。仍创建相同窗口并等待加载和首次绘制，读取实际状态，输出 `{"code":"SP-10","isPackaged":true,"visible":false,"muted":true}`，关闭窗口正常退出。未使用远程调试、注入、指定地址或自定义用户目录参数。脚本对异常退出、诊断输出或状态不符保守报错，不转发原始路径。
- `test_bundle.py` 只操作新临时件，覆盖双构建、并发争用、中断回收、搬移及 ditto、内容及原生依赖、硬链接、权限、缺件、重写清单、元数据和分发阻断。测试不会运行损坏件。本次 12 项和 D5.10 的 16 项均通过。清理仅限自己创建、已确认退出且内容可核对的临时目录。

## 来源和包内边界

| 项目 | 本机实测 |
| --- | --- |
| Electron 45.8.2 | `desktop/package-lock.json` 与依赖目录锁文件一致。Electron 声明为 MIT。dist 树与 D5.9 固定摘要 `6032833e6214a82d63f5fba54bb267bceba9496309168bd8cd3d3fc1a6f2f781` 相同。 |
| 上游证据缺口 | 本机 electron/checksums.json 声明的 arm64 ZIP SHA-256 是 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。旧维护目录发现的同名 STORE 归档为 `694b7ca46228b09390f701ed0584fdb9ef4482ee0fcea98ebbbbd43817fdb629`。只读比对其 260 个普通文件与 dist 均一致。该归档未用于构建，也不能证明上游来源。npm 包的完整性字段与独立下载的运行时是两项证据。 |
| 可执行文件与框架 | 主入口、四个 Helper、框架和动态库等共 14 个 Mach-O，全部与宿主原件逐字节一致。均为 arm64，LC_BUILD_VERSION 标明 macOS 13.0。检查的依赖及搜索路径使用系统库或包内相对位置。保留 14 条原始框架内部链接，四个 Helper 各有独立的空资源目录。 |
| 许可 | 完整复制 dist 的 LICENSE 与 LICENSES.chromium.html 到 `Contents/Resources/Licenses/`。仅作为离线声明保存，应用不渲染或执行其中内容。仍需逐项确认 Node、Chromium、FFmpeg、Squirrel、Mantle、ReactiveObjC、其他嵌入组件和品牌的来源、声明及再分发要求。 |
| 应用 | 259 个普通文件共 270,561,783 字节，含根 315 个目录、14 条链接。树 SHA-256 `b136c2615bc1d005aa74d1cdff24635696a7292092e7284865e3d7e54e835595`。 |
| app.asar | 66,718 字节，SHA-256 `44a9158392556e4c1e73a655965b2da60a4917f00317a69ebe138b85acfcc286`。本机 @electron/asar 另读 12 项并核对长度及散列，头部摘要 `c4f38a56ab66a4b589e049c2226f5b0bd7de6c27e0aff624cd96591eb275e1b7` 与 Info.plist 一致。 |

[archive.py](archive.py) 仅支持已审的单块小文件。归档含 main.cjs、package.json、manifest.json、guide.html，以及 D5.10 同字节的 exam、exam-journal、offline、policy、preload、secure、session、window 八个客户端模块。没有 default_app.asar、原图标、开发 index、源码映射、服务、解释器、测试夹具、配置或批准文件。未修改防作弊逻辑。保留的 JS 可读，预检只加载必要导入关系、核对策略，不创建学习会话或执行预加载。

[入口](main.cjs) 启用沙箱和上下文隔离。禁页面脚本、Node、开发者工具、弹窗、下载、拖放导航、设备和媒体权限。默认会话拒绝请求，预检使用非持久分区，仅允许当前内嵌文档。移除原宿主任意网络许可及隐私权限用途声明。没有服务发现、外部打开、登录、更新或授权通道。未做系统级抓包。每次启动在临时目录新建独立 userData、sessionData 等隔离目录，Chromium 退出期间仍可能写缓存。维护侧等进程结束后才清理本次沙盒。普通启动或崩溃可能残留临时目录，未实现跨次扫删。

固定摘要依赖可信维护端，未签名的入口无法验证自身来源，也不能防同权限进程同时替换。保留原生字节意味着没有改动 Electron fuses，不能据应用层实参检查或 ASAR 头声明认定已禁用运行时全部调试及替代入口，也不能据此认定系统会强制验证 ASAR。

## 仍须阻断分发

两份实物都只读到原链接器的 adhoc 标记，严格验签都退出 1，缺少资源封印。此次没有进行任何签名。原样隐藏短时自检通过，无诊断输出。另用一次性观察副本检查宽窄界面、帮助、两次鼠标重查和按钮退出，均完成，但该副本对 Helper 的 Resources 报 `sandbox_extension_issue_file ... Operation not permitted`。补齐空资源目录后仍可复现。已停止该项并保留保护，将此警告单独列入阻断。未确认常规长时运行表现。观察逻辑不随产品。

以下均为后续设计，需要另行授权。

1. **重建可信基线。** 取得可独立验证的上游运行时、校验表和完整依赖清单。逐件复核来源及许可，复现并解决辅助进程警告，核准标识、缓存保留策略和卸载行为。独立评审 Electron 的 ASAR 强校验、限定归档加载、禁用 Node 兼容入口、环境注入和调试开关。变更运行时必须走新的基线与回归。
2. **服务另行接入。** 仅考虑经批准且与生产隔离的合成环境。将唯一 HTTPS 源、路径、环境和最低协议版本绑定到经审阅的发行配置。主进程用系统信任链及明确的服务身份校验短期批准，核对用途、时限、随机挑战及重放状态。凭据只驻内存。缺证据、过期、离线、重定向越界、身份或协议不符时停在预检。禁止用户输入地址、复用维护工单、跳过证书检查或开放局域网监听。通过后另开隔离学习会话，保留现有来源、路由、考试保护和单笔提交校验。退出撤销会话并核对清理，草稿恢复仅在同一获批身份内进行。
3. **签名与公证。** 另获授权后采用新的受控构建。固定最终内容后按从内到外顺序为嵌套组件和主应用做 Developer ID 签名，审阅强化运行时、最小权限及时间戳。验证每件身份、资源封印及整包。再对获批分发容器进行公证、装订、离线复核及系统准入，绑定最终摘要和审计记录。仅有一个成功退出码不能放行。参考[上一阶段的分发审查资料](../../docs/reviews/student-practice-w6-20261218/d5-10/README.md)。
4. **独立验收。** 在第二台 Apple 芯片 Mac 上使用普通账户并保留下载隔离，检查首次打开、访达启动、帮助、退出、卸载重装、旧版共存和缓存。服务获批后再核对三科、音频、草稿恢复、单笔提交、越权拒绝和模考保护。任何警告或缺证据继续阻断。
