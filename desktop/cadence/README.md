# D5.23 学习桌长录音跳转和选段循环

在已授权的剑雅桌面练习页拖动播放条即可使用。交卷后可进入手动选段精听，设置 A、B 后开启循环。超过 30 秒、通过完整性与格式检查的可变码率 MP3 使用两组错开的解码起点。若切换时等待超过 8 秒，播放器会停下并解除旧音源。精听中可以先保留或核对自己的听写，关闭弹窗后在主播放器点重试。重试会重新鉴权，改用从头预解码的原精确地址，停在练习页原位置，仍需主动点击播放。关窗会清空本次听写。

## 同机实测

Chromium 149.0.7827.55，临时 SQLite 合成账号、真实桌面练习模板与精听控件、静音空输出设备。三个跳转和四次 0.4 秒循环分别取中位数，单位毫秒。两版使用同一组合成音轨，均检出预期的 1723 Hz 标记（实测频率格点 1722.66 Hz）。

|录音与目标|版本|拖动到播放成功|循环暂停到再次播放|输出采样间隙|
|---|---|---:|---:|---:|
|603 秒，600.1 秒|D5.22|225.0|241.8|242.67|
|同上|D5.23|11.3|13.1|13.33|
|约 2381 秒，2378.5 秒|D5.22|949.2|870.65|874.67|
|同上|D5.23|15.4|13.65|16.0|

- [测量脚本](bench.py)在两个独立进程中分别读取旧、新树，长样本为 99,226 帧无 Xing 的合成 MP3。浏览器通过内存拦截回放 Flask 206 的字节，使用同一桌面请求策略。回执由合成数据注入。跳转从真实滑条 input 到定位完成并成功调用原生 play，循环由精听按钮启动。间隙取静音输出前采样绝对值低于 0.002 且持续大于 1 毫秒的区段。结果包含播放器和回放器开销，不含真实网络或扬声器延迟。
- 并非所有跳转都只需十几毫秒。跨解码起点保护区可能重新取媒体。主动交替定位到 15、30、45.1、60 秒，603 秒样本定位耗时 30–35 毫秒，长样本 77–116 毫秒，均未计入上表普通跳点。合成器、机器负载和浏览器缓冲会影响结果。
- 服务端另用同一份 38,897,280 字节、99,792 帧的双声道文件。各启一个新 Python 进程，临时库建好后记初始峰值，依次复制样本、取页面、HEAD、5 次末尾 4096 字节和 2 次完整流读。macOS 的 ru_maxrss 从旧版 112.41 → 194.11 MiB 变为新版 112.55 → 116.59 MiB，峰值增量约 81.70 → 4.04 MiB。末尾范围中位数 96.29 → 15.15 毫秒。完整响应及末尾片段 SHA-256 两版一致。这是服务端测量，未测浏览器或整机峰值。
- **冷开卷有代价。** 同次测试，复制合成源并首次取页面耗时 46.81 → 126.77 毫秒，随后第一条 HEAD 从 102.95 → 15.62 毫秒。新路径在渲染前核验、建索引，未承诺开卷更快。

## 定位精度和现有限制

[原 44 点套件](../vbr/README.md)和误差门槛未改。直接请求原版本仍用 D5.22 精确索引。另用每段 52 秒的非周期信号在实际桌面播放器上各测 60 次，覆盖 16、22.05、24、32、44.1、48 kHz，含保护区前后、切换、反向跳和末尾。新旧最大起音误差均约 0.0454 毫秒。新版非结束点最大时钟偏差 5.812 毫秒，所有末段最后 25 毫秒有效信号与顺序解码相关系数大于 0.99999。

**新增 22.05 kHz 样本仍未达到原尾部 RMS 小于 0.015 的门槛。** 两版均在有效末尾后测得 66 个样点，约 2.99 毫秒。D5.22 为 0.017710，D5.23 为 0.017707。保留原测法和超限提示，未删除音频末帧。新增测试另核对相同长度的完整后续一帧，RMS 分别为 0.005995 和 0.005994。32 kHz 的最后一个超过活动门限的样点数有波动（341、327），两版峰值均为 0.04007，整帧 RMS 约 0.003364 和 0.003365。新增对照要求有效末尾全部匹配、活动残余至多一帧、两版本残余长度差不超过 1 毫秒、整帧 RMS 和峰值差均小于 0.0001。对照一致不代表消除了填充，也不替代原套件。

## 实现边界

- [桌面接口](../../api/desktop_listening.py)每次按原材料版本核对任务、账号、节号、回执与模拟考试状态。授权路径仍为同一分节的 `/audio/<64位摘要>`，原版本或其两个确定性派生版本。派生值只选择索引，不能代替回执版本。只有原版地址适合不经播放器的任意直接定位。未改策略、源文件、时间轴、原答和评分。未对普通网页、正式考试、小程序或预览启用。
- [索引器](../../services/desktop_mp3.py)按采样率计算每个入口，计入原编码延迟，再向下落到帧。两组入口分别从 15 和 30 秒起，每隔 30 秒一个。[播放器](../../static/js/desktop_listening_cadence.js)只接管本节单个媒体元素的 currentTime 写入，保留原生时钟和事件。若目标在当前入口前 0.25 秒至后 3 秒内，先切到另一组。即使按 MPEG-2 双声道最小每帧 3 个有效字节，255 字节储存区最多需要 85 帧约 2.04 秒。MPEG-1 最多 511 字节，每帧至少 60 字节。预留余量供重叠变换及合成滤波器恢复。入口用于预解码，不能直接作为可听起点。没有第二个播放器或延迟自动播放回调。
- [响应模块](../../services/desktop_listening_audio.py)每次安全打开源，重新分块计算完整摘要，发送时继续核对路径和文件身份。只缓存至多 4 份索引，每份最多 3 个约 404 KB 以内的容器前缀及摘要。建表最多 100000 帧，按 64 KiB 取帧头，校验和响应按 128 KiB 分块。内存还包括建表临时副本以及各活动请求的流、前缀和框架开销。索引不留音频字节、文件句柄、授权结果或用户资料。标准强 ETag 保持原算法，派生 ETag 绑定相同音频的标准响应摘要与各自索引前缀。HEAD、Range、If-Match、If-Range 和私有不存储规则保留。
- 固定码率、其他格式及原有索引限制沿用 D5.22。超过 48 MiB 或 100000 帧不建索引，超过 256 MiB 拒绝。非支持格式不承诺跳转精度。无运行时 FFmpeg、重编码、落盘缓存或整轨 PCM 解码。测试仅用合成材料，未运行 Electron、真实设备、生产环境或正式考试。

## 本机复验

在本机 zsh 运行。保留 E、J 的未跟踪文件及既有依赖。每次生成一份新的私有测试目录，勿复用冻结记录。测试专用 FFmpeg 仅处理生成的合成材料。[浏览器驱动](driver.cjs)使用固定摘要的静音沙箱 Chromium，拦截所有请求，不监听端口。显式故障用例会打印预期的 ERR_FAILED。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-cadence-20261228/qa/env23.sh
cd "$J" && umask 077
export W="$O/work" U="$O" TREE="$J" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W" HOME="$W/home" CFFIXED_USER_HOME="$W/home"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export GALLERY_CHROMIUM="$CHROME" GALLERY_PYTHON="$P" CADENCE_RUN="run-$(date +%s)"
mkdir -p "$HOME"
"$P" -IB desktop/cadence/bench.py prepare
for tree in "$E" "$J"; do
  for mode in memory short long wave; do
    TREE="$tree" "$P" -IB desktop/cadence/bench.py "$mode" || break 2
  done
done
for mode in faults hang study study9 studyError studyError9; do
  "$P" -IB desktop/cadence/bench.py "$mode" || break
done
"$P" -IB desktop/cadence/test_stream.py
"$P" -IB desktop/vbr/test_audio.py
"$P" -IB desktop/vbr/measure.py
"$P" -IB tests/test_desktop_listening_gallery.py
node --test --test-concurrency=1 tests/test_{desktop_listening_study,listening_clip_player,listening_intensive,listening_draft_restore,listening_player_redo,listening_practice_navigation,simulation_audio,desktop_exam_last_seconds,desktop_exam_stopped,exam_guard,practice_listening_v2}.js
node tests/helpers/listening_feedback.cjs
"$P" -IB -m ruff check --no-cache services/desktop_{mp3,listening_audio,listening_template}.py api/desktop_listening.py desktop/vbr desktop/cadence desktop/lab/runtime_inputs.py
"$P" -IB -m ruff format --check --no-cache services/desktop_{mp3,listening_audio,listening_template}.py api/desktop_listening.py desktop/vbr desktop/cadence desktop/lab/runtime_inputs.py
for f in static/js/{desktop_listening_cadence,desktop_listening_study,listening_v2}.js desktop/cadence/driver.cjs desktop/vbr/measure.cjs; do node --check "$f"; done
shasum -a 256 -c desktop/lab/export.sha256
git diff --check
```
