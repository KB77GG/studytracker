# D5.12 补充主审 · Electron 官方原件

2026-12-27，Apple 芯片 Mac。**官方归档与现有宿主逐项一致。独立应用 0.5.11 仍禁止分发。** [前次主审](../d5-12/README.md) 记录了未获原件时的结果，本次补上原件核对，保留首次失败和所有旧版材料。

## 原件与结论

经用户同意，仅从 [Electron v45.8.2 官方发布页](https://github.com/electron/electron/releases/expanded_assets/v45.8.2) 对应的 [darwin-arm64 归档](https://github.com/electron/electron/releases/download/v45.8.2/electron-v45.8.2-darwin-arm64.zip) 下载一次。2026-12-27 21:35:19 +08:00，HTTPS 从 `github.com` 跳转到 `release-assets.githubusercontent.com`，121,176,633 字节。实测 SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`，与官方发布清单、既有 Electron 包摘要记录及维护端固定值一致。原件单独保管，目录 0700、文件 0600。未解压到磁盘，未安装、执行、覆盖或修改应用和依赖。

| 核验对象 | 独立主审结果 |
| --- | --- |
| 原件与现有 Electron dist 及原清单 | 584 / 584 条路径、类型、权限及内容一致，无额外或缺失项 |
| 普通文件 | 260 个，共 270,663,994 字节。246 个 0644，14 个 0755，逐文件比对 SHA-256 |
| 目录、链接 | 310 个目录、14 个链接，均为 0755。链接目标字节一致且在宿主内，计入目标共 270,664,264 字节 |
| ZIP 物理结构 | 330 项直接存储，254 项 DEFLATE，全部中央目录与局部头按条目对应 |
| 三份 Sage Path.app | 两份 D5.11 留存件和 D5.12 复建件的完整输出逐字节相同，且与执行方一致。宿主 584 项、应用 588 项、ASAR 12 项、声明 501 条不变 |
| 严格验签 | 宿主与应用各 14 个原生文件，9 个缺少资源封印，5 个仅单文件通过，均无可验证的开发者团队身份。宿主与应用整体仍失败 |

本次证据支持**现有宿主内容与该版官方原件相同**。不能据此反推历史安装渠道，也不能替代来源审批、再分发许可、Developer ID 签名或公证。`upstream-provenance-pending` 仍按 D5.11 策略保留。没有变更分发策略。

## 找到误报并修复

1. 原维护树收到正确摘要后以 `archive-mismatch` 拒绝，退出 1。留存 `V/with-origin.json` 和 `V/work/before.txt`。独立读 ZIP 的结果与宿主一致，定位到扩展字段。
2. [官方脚本的字段处理](https://github.com/electron/electron/blob/v45.8.2/script/release/uploaders/upload.py#L197-L237)在[上传前执行](https://github.com/electron/electron/blob/v45.8.2/script/release/uploaders/upload.py#L312-L315)，将时间及属主记录的标签改为 `0xffff`，数据改为 `0xff`，保留长度。实测每个中央目录附加区 24 字节，两个数据段分别长 5、11。局部头附加区 28 字节，分别长 9、11。原检查器仅识别普通 Info-ZIP 字段。
3. [维护端](../../../../desktop/trust/README.md) 在同一文件上两次验证固定摘要。公开入口强制全部条目的两处字段逐字节符合这份原件。未开放通用 `0xffff`，未增加可配置摘要。原有文件边界、路径、权限、CRC、压缩流及内容校验保留。
4. 主审独立运行全部 24 项，零跳过。另用内存构造归档测试两类正例及 66 种异常，逐字节翻转、错配、增减、调序与跨条目混用全部被拒绝。Ruff 检查及 7 个文件格式通过。四种宽度 1200、720、390、320 下离线页的 6 个折叠项可用，无横向溢出或额外请求。仅用既有无头、静音、沙箱浏览器检查本地 HTML。

| 输入 | 退出码 | 上游状态 | 分发结果 |
| --- | --- | --- | --- |
| 已核验原件及三份应用分别传入 | 2 | `matched`，摘要和树均匹配 | `blocked`，12 项保留 |
| 不传原件 | 2 | `not-provided` | 与原默认输出一致 |
| 同名历史重打包件 | 1 | `digest-mismatch` | 解析成员前拒绝，不生成清单 |

三种输入的 `deliverable` 均为 `false`。与前次无原件的完整清单相比，仅 `upstream` 和 `summary` 变化。新完整清单 `V/verified.json` 的 SHA-256 为 `b586155bb5dd8edae829c4d82b5b03a986fb9417de64d58a14ae7cae44a4d012`。

## 本机复核

日用树 H `/Users/REVIEW_USER/Desktop/studytracker` 为 main@6ded77d2，落后本机 origin/main 279，8 M、2726 ??，仅续写两份交接。来源 N `/Users/REVIEW_USER/Desktop/sage-path-trust-20261227` 和独立稀疏树 O `/Users/REVIEW_USER/Desktop/sage-path-origin-20261227` 分别为 codex/sage-trust-20261227 和 codex/sage-origin-20261227，均为 c360474d888711db954886575cf3cb9e9f9e2d0d，无上游。O 从 N 继承全部 43 M、87 ??，以 `V/source/base.sha` 核对 130 项与权限。N 未改。O 续改已有未跟踪的 `desktop/trust/{origin.py,test_trust.py,README.md}` 和两份交接，其他 125 件不变。新增本报告后 43 M、88 ??，完整路径见 `V/qa/final.status`。仅检出 HEAD 会漏掉成果。

从本机已有材料复核。以下步骤不联网，不需要重取归档。`env.sh` 设置 H、N、O、V、P、E、Q、Z、A、B、F、X 等绝对路径。保留 `V/download.json`、`V/comparison.json`、`V/headers.json`、`V/qa/main-test.log` 和 `V/work/verification.log`。离线摘要为 `V/Sage-Path-D5.12-原件核验.html`。

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-trust-20261227/official-20261227/qa
source ./env.sh
"$P" -IB audit.py full
"$P" -IB "$V/compare.py"
"$P" -IB headers.py
"$P" -IB strict_test.py
"$P" -IB review.py
node summary12.cjs
cd "$O"
shasum -a 256 -c "$V/qa/full-131.sha"
shasum -a 256 -c "$V/work/final.sha"
"$P" -IB -m ruff check --no-cache desktop/trust
"$P" -IB -m ruff format --no-cache --check desktop/trust
D=$(mktemp -d "$V/qa/test.XXXXXXXX")
TMPDIR="$D" "$P" -IB desktop/trust/test_trust.py "$F" --zip "$Z"
rmdir "$D"
"$P" -IB desktop/trust/trust.py "$F" --zip "$Z" --inventory
```

末条按设计返回 2。`review.py` 已对 A、B、F 执行该入口并比较输出，同时验证默认与历史反例。`audit.py full` 检查本次交接、范围、变动路径及证据。前版审计比较当时 H/N 的交接顶部，H 已更新，保留原脚本与旧记录。新的 128 项审阅清单 `V/qa/reviewed-source.sha` 排除本报告和两份交接，完整 131 项见 `V/qa/full-131.sha`。

## 仍需处理

优先静态核对 FFmpeg 等媒体组件的构建选项与许可、Helper 资源路径和原生加载保护。上次观察的沙箱警告未再次触发或排除。运行时加固、签名、公证、服务审批和第二台 Mac 验收仍未完成。未进行真实缓存清理、访达启动或外机安装。真实登录、扫码、正式模考和换卷保持关闭。

仅本机，未提交、推送、合并、签名、公证、打包发布、外发或部署。未改变系统保护、后端、站点、数据库、外部服务或小程序，未上传、提审或发布小程序。
