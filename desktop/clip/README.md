# D5.25 · 交卷后的答案句精听

这是学习桌的**隔离合成原型**。在听力第 2 节填入 `Tuesday` 和 `pier`，组合题选 A、B。交卷后选第 12 题，点击「答案句精听」。先听写，再点「逐词核对」。原句中的漏词标黄，听写中未匹配的词加下划线。交卷时的 `pier` 与正确答案 `harbour` 并排保留。可以定位到原文第 2 句，也可以重听、循环、变速。关窗清除本次听写并恢复原位置、音量和播放速度，保持暂停。第 13、14 题共同判分，保留手动 A/B。

测试使用合成音调或合成宽带信号，屏幕上的例句没有对应真人朗读。题句关系由测试台明确指定，用于验证交互与数据边界。真实题库的语义、音轨与覆盖量尚未核验。正式环境与未注入审核记录的环境均不产生定位。

## 本机复跑

在同一台 Mac 的 zsh 运行。依赖现有虚拟环境、Node、Playwright、静音无头 Chromium 和本机 FFmpeg。所有测试文件写入独立私有临时目录。无需启动网站、端口或 Electron。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-clip-20261228/qa/env25.sh
cd "$D25" || exit 1
zsh desktop/clip/verify.sh
```

[verify.sh](verify.sh) 校验代码、导出清单、固定摘要、回执 13 项、时间轴 25 项、桌面模板 3 项、Node 161 项、音频接口 9+6 项，最后逐个跑下表。D5.24 时间轴旧测试只读本机固定 Git 版本的源码。测试台在 [env.sh](env.sh) 指定的 `$T25/work/tmp` 下新建目录。短样例会输出 1280、768、390 像素宽度的核对截图路径。

| 单跑参数 | 验证内容 |
| --- | --- |
| short | 18 秒 WAV，第 11 题 0–2 秒，第 12 题 6–9 秒。模拟重切前原文时间比当前轴晚 50 秒 |
| manual | 未注入记录，原有手选、播放、显示本节原文、关闭可用 |
| lost | 首次 POST 已保存，丢弃返回，按同一轮次 GET 恢复，重开时按回执号获取 |
| resend | 首次 POST 未送达，查不到该轮，点击重试，重发同一份答案 |
| long | 48 秒 VBR MP3，第 11 题 15.1–15.9 秒、第 12 题 30.1–31.3 秒，切换两个预滚地址 |
| timeout | 挂起切源请求，沿用 8 秒超时。迟到响应不自播，关窗后显式重试原精确地址，恢复到 9.3 秒。全程仅一个播放器，使用三个受控地址 |

单跑时每次用新进程目录。下例从已执行上面前两行的 zsh 开始。

```zsh
(source desktop/clip/env.sh && node desktop/clip/driver.cjs lost)
(source desktop/clip/env.sh && "$P" -IB -m unittest discover -s desktop/clip -v)
```

### 独立检查入口

[clip_lab.py](clip_lab.py) 继承 `desktop/vbr/lab.py` 的内存 SQLite 与 Flask 测试客户端。真实桌面蓝图负责准入、提交体、回执和媒体。测试处理器取代业务应用中的写报告入口，调用原轮次装饰器、任务绑定、判分、不可变尝试、提交和反馈服务。没有导入业务应用、真实登录、计划同步、成绩上报或真实考试。身份读接口用测试会话派生。考试中拒绝用替身产生进行中状态。

```zsh
(
  source desktop/clip/env.sh
  "$P" -IB - <<'PY'
import sys
sys.path.insert(0, "desktop/clip")
from clip_lab import Bench, RECEIPT, RECORDS, lab
d = Bench(lab.WORK)  # 另可用 long=True、original=True 或 approved=False
r = d.post().json
print(r["answer_clips"])
assert d.get(RECEIPT + "?round_id=r1").json["submission"] == r["submission"]
d.app.extensions[RECORDS] = ()
manual = d.get(RECEIPT).json
assert manual["review"] == r["review"] and "answer_clips" not in manual
PY
)
```

[driver.cjs](driver.cjs) 以沙箱、静音、离线、禁服务工作线程、禁音频输入输出和调试管道运行。浏览器路由先经过桌面策略，静态界面来自本机，页面、身份、提交、再看及音频 Range 经 [bridge.py](bridge.py) 的标准输入输出交给同一内存客户端。测试在控件上操作。没有监听套接字。各场景均断言只有一条不可变尝试。

## 数据与限制

- [回执服务](../../services/practice_feedback.py) 保留派生前原卷引用。仅两个桌面听力回执在既有核权、版本校验和输出过滤后，且 Flask 处于测试模式、服务端有审核记录时调用[单句校验](../../services/desktop_listening_clips.py)。合成审核条目按版本复用。个人回执每次独立核对。学生端无法提交审核，题目、草稿、判分和持久化结果都不增加定位。
- 只有原卷与当前轴各自唯一、映射文本和证据一致、未与其他题共享的已审核独立错题有入口。先核实际原音频 SHA-256 与版本所用摘要，再核审核条目的录音摘要、时长边界、时间轴版本、基准、侧文件指纹、题内 ID、显示号、结果单元与行序。时长由对应音频摘要的审核记录给出，轴上有预期时长时要求一致。客户端额外检查实际可播边界。未做运行时语义识别。
- 新增内容仅在回执最外层，例如 `"answer_clips":{"q12":{"row_index":1,"start":6,"end":9}}`。秒为单位，行号从 0 开始。只读同一回执已授权的本节原文，复用现有媒体地址。受控页面、回执与媒体均私有且禁止缓存。未答、答对、组合题、缺审核或歧义保留手动选段。身份、范围、期限或材料失效时按原规则拒绝或只保留回执。包括音频同名、同长度且还原修改时间的替换。
- [专用脚本](../../static/js/desktop_listening_clips.js) 只在桌面模板加载，定位保存在当前回执内存中。复用 D5.23 的单播放器、切源超时与重试，离线预览保持自己的校验。未更改网页、阅读、考试和其他渠道。桌面导出 315 项，新增两个产品模块，测试台、临时文件与审核记录不在导出中。未打包或部署。
- 本次未重测长录音性能、真实设备或 22.05 kHz 尾部约 3 毫秒残余。继续保留 [D5.23](../../docs/reviews/student-practice-w6-20261218/d5-23/README.md) 和 [D5.24](../../docs/reviews/student-practice-w6-20261218/d5-24/README.md) 的限制。接入真实材料前仍需单独授权、逐句语义和音轨人工验证。
