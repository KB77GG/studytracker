# D5.22 学习桌听力的 VBR 跳转

只改已授权的桌面剑桥练习和精听共用的分节音频响应。浏览器仍以媒体请求访问原来的 `/practice/desktop/listening/<task>/<test>/<section>/audio/<version>`。无需设置选项。题目、原答、原录音、片段时间轴和评分版本保持不变。网页、小程序、考试和离线自检不使用这条处理逻辑。

## 处理范围

[路由](../../api/desktop_listening.py)保留桌面准入、任务所有权、节号、已交卷回执和材料版本检查。[响应模块](../../services/desktop_listening_audio.py)只打开指定静态目录中的常规文件。大小、路径、文件身份、修改时间和状态变更时间都要通过检查。每次重新计算内容摘要，核对本次版本计算用的原始摘要，包括同长度、恢复修改时间的替换。没有跨请求共享的音频副本。

`X-StudyTracker-Audio` 表明本次响应采取的方式。

| 值 | 行为 |
| --- | --- |
| `indexed-mp4` | MPEG-1/2 Layer III 可变码率。以 `audio/mp4` 返回同一组压缩音频帧，给每帧建立时间和大小索引。 |
| `original-cbr` | 实际音频帧码率一致。原样返回 MP3，允许 44.1 kHz 帧长度因补位差一个字节。 |
| `original` | WAV、M4A、Ogg 按原文件提供。 |
| `original-unindexed` | 保留原 MP3 兼容路径，未保证精确定位。包括超过索引预算、MPEG-2.5、VBRI、CRC 保护帧、无法识别的 Xing 扩展，或首帧依赖文件外数据的情形。 |

- [封装模块](../../services/desktop_mp3.py)支持单、双声道，采样率 16、22.05、24、32、44.1、48 kHz。按帧头、实际码率、补位及采样率扫描。去掉封装外的 ID3 和 Xing/Info 元数据帧。对于有完整索引的 LAME、Lavc、Lavf 标签，校验帧数、长度和标签 CRC，再按延迟和尾部填充确定可播放区间。529 样点用于把编码器的无缝字段换算到 Layer III 解码输出，头尾配对处理。无 Xing 的连续帧按顺序解码起点计时，不推测原始录制时间。完整填充帧的字节仍在 mdat 内，不纳入可播放区间。
- 逐帧索引用源采样率计时。MP3 帧可能依赖前文的比特储存区和合成滤波器状态。仅首帧标为可独立解码，Chromium 跳转时可从头预解码。代价是越往后跳，等待可能越长。只测过本机的合成样本，未对允许的最长材料做时延保证。运行时不调用 FFmpeg，无新解码器、外部进程或磁盘缓存。
- 单源上限 256 MiB。索引预算为源 MP3 最多 48 MiB、最多 100000 个音频帧。每个可索引请求在内存持有输入，封装时另需近似同等大小的输出及索引。大文件兼容通道分块核验后流式返回。路径别名、硬链接、空文件、超出源上限、已识别格式的截断或不一致、无安全目录相对打开能力等拒绝访问。只支持可用 `dir_fd`、`O_DIRECTORY`、`O_NOFOLLOW`、`O_NONBLOCK` 的环境。不会尝试修复坏文件。兼容通道也不保证每个文件能解码。
- 版本化 URL 固定。派生表示的强 ETag 同时绑定材料版本和实际输出。保留 HEAD、单范围 206、非法范围 416、If-Match 失败 412。If-Range 只允许逐字匹配的强标签，旧标签、弱标签、日期均回完整响应。桌面协议只接收静态资源的 304，媒体始终私有且禁止存储，忽略 If-None-Match 和 If-Modified-Since 的缓存复用。协议标记继续由原蓝图统一设置。

## 本机复验

只读本机已有的合成器、工具和 Chromium。用 zsh 执行，私有临时目录须为当前账号所有。禁止运行 Electron。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-vbr-20261228/qa/env22.sh
cd "$E" && umask 077
export W="$U/work" TMPDIR="$U/work" HOME="$U/work/home" CFFIXED_USER_HOME="$U/work/home"
mkdir -p "$HOME"
"$P" -IB -m ruff check --no-cache api/desktop_listening.py services/desktop_{listening_audio,mp3}.py desktop/vbr
"$P" -IB -m ruff format --no-cache --check api/desktop_listening.py services/desktop_{listening_audio,mp3}.py desktop/vbr
node --check desktop/vbr/measure.cjs
"$P" -IB tests/test_desktop_listening_gallery.py
node --test tests/test_desktop_listening_study.js
"$P" -IB desktop/vbr/test_audio.py
"$P" -IB desktop/vbr/measure.py
shasum -a 256 -c desktop/lab/export.sha256
shasum -a 256 -c "$W/final.sha"
git diff --check
```

[测试环境](lab.py)装载真实桌面蓝图、内存 SQLite、合成账号和题目，禁用业务 app 模块。由实际模板取回版本化地址。[接口测试](test_audio.py)检查账号隔离、拒绝路径、版本替换、范围与格式，并以本机 FFmpeg 从合成源顺序取包，对照 MP4 的 mdat。FFmpeg、NumPy 和 Playwright 只供本机测试使用。

[浏览器测量](measure.py)将 Flask 测试客户端的 206 和原始裸播对照交给[静音驱动](measure.cjs)。只拦截内存文档与固定媒体地址，无服务或监听端口。后续范围按同一响应切片，再逐个与 Flask 对照。浏览器使用沙箱、离线、禁输入输出、空音频设备和零增益。这里只测媒体元素，不替代真实应用或设备验收。

- D5.19 同源 603 秒 VBR 和 128 kbps CBR 都校验固定 SHA-256。0、300、600 秒应分别落在 431、997、1723 Hz 附近，另测 6 次非整数前后跳。保留裸 VBR 失败对照，300 和 600 秒仍读到 234.375 Hz。若对照条件变化，脚本会要求重新查验。
- 六种采样率各测 7 点，另测 66 毫秒短音频两点。将实际输出与同源顺解的非周期波形比较。要求起始误差小于 2 毫秒，正常播放的信号和时钟差小于 10 毫秒，相关系数大于 0.98，时长误差小于两个样点。
- 文件末端同时检查 ended、最终时钟、有效尾窗相关性和后续残余。残余最多一帧，峰值小于 0.1，均方根小于 0.015。实测最后有效信号与顺解一致，其后仍有约 7–25 毫秒低电平余量。不能据此声称完全无缝裁尾。

测试结果限本机合成输入与指定 Chromium。未验证真实学习录音、音频硬件、其他系统、Electron 或正式考试。D5.19 和 D5.21 的裸播判断保持原样。
