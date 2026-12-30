# D5.19 · 离线听力回归

**Electron 实窗暂停。** 主审在独立原件副本观察到 Helper 资源的沙箱拒绝。本执行侧只核对静态原件，从未启动 Electron。当前可复跑的是本机沙箱 Chromium 无头对照。长 VBR MP3 的两次非零跳转都取到了错误信号，整组保持失败。

## 本机复跑

在本机 zsh 执行下列一行即可。用本期环境提供的 Python 3.13、Node、Playwright、Chromium、ffmpeg 和 ffprobe。无需安装、联网或本地服务。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-playback-20261228/qa/env19.sh && cd "$K" && GALLERY_CHROMIUM="$CHROME" NODE_PATH="$NODE_PATH" "$P" -IB desktop/playback/run.py --chromium
```

默认在 `$Q/work` 自动建立并回收一次性目录。以下是独立复验用法，要保留输出请在自己的私有目录重定向 stdout。请先检查冻结清单。

```zsh
shasum -a 256 -c "$Q/work/final.sha"
D=$(mktemp -d "$Q/qa/tmp/probe.XXXXXXXX")
"$P" -IB desktop/playback/test_playback.py --scratch "$D"
GALLERY_CHROMIUM="$CHROME" NODE_PATH="$NODE_PATH" "$P" -IB desktop/playback/run.py --chromium --scratch "$D"
rmdir "$D"
```

- `--scratch` 限当前用户所有、0700、无链接、空的绝对路径，直接位于 `$Q/work` 或 `$Q/qa/tmp`。每次只清理工具自己创建的子目录。单测只跑静态与合成校验，包括用测试字串检查收到拒绝后的停机与脱敏。
- `run.py` 输出一份 JSON。退出 0 表示所选引擎全部用例通过，1 表示至少一项失败，2 表示入口暂停、环境、保护措施或工具检查未通过。始终 `deliverable=false`。不要把当前的 1 改写成通过。无选项不会启动浏览器。
- 安全拒绝应立即停止，不要重试、改权限或关闭保护。启动器从进程建立起监看 stderr，首个匹配的拒绝即终止，只报告分类与数量。有时限、退出清理和进程组回收。强杀父进程或断电后的清理没有保证。

## 怎样读结果

查看 `target`、`sources.electronStaticOnly` 与 `observation.runtime` 区分平台。对比 `fixtures.tracks` 的摘要、帧大小、`linearHz` 和 `observation.cases` 各点的目标时间、落点、实际时钟推进、信号峰值与 RMS。运行时刻会波动，不能要求整份报告逐字节相等。

本机 macOS 27.0.1 arm64，Playwright 1.62.1，Chromium 149.0.7827.55，ffmpeg / ffprobe 8.1。13 项中通过 12 项。完整执行记录在本期私有区 `$Q/work/observed.json`。

| 纯合成单声道 48 kHz 样本 | 三个起点（秒） | 目标峰值（Hz） | 实测峰值（Hz） | 结果 |
| --- | --- | --- | --- | --- |
| PCM WAV、AAC/M4A，各 9 秒 | 0 / 3 / 6 | 431 / 997 / 1723 | 433.594 / 996.094 / 1722.656 | 均通过 |
| VBR MP3，603 秒 | 0 / 300 / 600 | 431 / 997 / 1723 | 433.594 / 234.375 / 234.375 | 中、尾失败 |
| 同一 PCM 的 128 kbps CBR MP3，603 秒 | 0 / 300 / 600 | 431 / 997 / 1723 | 433.594 / 996.094 / 1722.656 | 通过 |

- Python 生成每秒有间隔的测试脉冲，长轨标记区各长 3 秒，其余为 233 Hz。ffprobe 核时长、声道、采样率、编码与帧长。两条 MP3 从头解码，在每个目标后 0.15 至 0.35 秒数正向过零，均约 430 / 995 / 1725 Hz。VBR 有六种帧长度，CBR 固定 384 字节。
- 实际播放用 HTMLAudioElement。Web Audio 从该元素取信号，输出端增益为零，音频上下文的静默接收器类型必须为 `none`。开始或跳转后约 250 ms 检查 4096 点频谱，误差须小于 20 Hz、RMS 大于 0.06。另核 `seeked`、时钟与墙钟推进、暂停和恢复。单点失败继续记录后续点。VBR 时间显示正确且仍在推进，两个峰值都与填充信号相符。未确定偏移量或根因。CBR 仅为本次合成对照。
- 残缺 MP3 预检和播放均须拒绝。真实 `listening_clip_player.js` 严格定位 3 至 4.65 秒，实测 1.5 倍速、边界误差小于 120 ms，错版须报 `audio_version_mismatch` 且播放次数为零。
- 真实 `simulation_audio.js` 预检两段 2 秒、3 秒的 WAV，同一元素顺播至结束，分别尝试大幅拖动、暂停、加速并检查恢复。模拟服务端经过 2.28 秒，元数据就绪时重算为 2.89 秒，应从第二段 0.89 秒处继续。若已过 5.02 秒，须报 `expired_audio_slot` 且零次播放。没有服务端、真实考试或学生资料。

## 隔离和证据边界

`sources.py` 固定两段业务脚本和 D5.14、D5.16 记录的摘要，复核 D5.17 主 ZIP 与只读宿主的 584 项、类型、模式、链接、文件字节，核 arm64 及 Electron、框架、libffmpeg 的摘要。Chromium 分支不复制或运行 Electron。它只用指定的 Chromium 原件和 Playwright 包，经管道控制，启用 Chromium 沙箱，禁音频输入输出。使用独立 HOME、TMPDIR 和用户数据目录。固定的 11 个 URL 由 Playwright 从内存响应，包含字节范围处理，其他请求拒绝。离线上下文先于页面建立，页面加载后另核离线状态。播放前后各取一次本进程族的文件与套接字快照，均未见 IPv4/IPv6 套接字。没有全程系统抓包。

`main.cjs` 和显式 Electron 选项只为另行授权后保留，本阶段禁止运行。设计为临时副本、禁止激活、隐藏静音、沙箱、禁权限及本地文件白名单，拟核对运行时版本和进程文件映射。尚未实测这些路径。不能由 Chromium 结果、原件摘要或库映射推断 Electron 播放表现、具体解码器归属、可替换性、许可或真实音质。D5.18 的构建 0/5、接收者 0/8 和原 12 项阻断不变。禁止分发。
