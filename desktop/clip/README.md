# 桌面听力交卷与复盘隔离测试

这是学习桌的**隔离合成原型**。在听力第 2 节填入 `Tuesday` 和 `pier`，组合题选 A、B。交卷后选第 12 题，点击「答案句精听」。先听写，再点「逐词核对」。原句中的漏词标黄，听写中未匹配的词加下划线。交卷时的 `pier` 与正确答案 `harbour` 并排保留。可以定位到原文第 2 句，也可以重听、循环、变速。关窗清除本次听写并恢复原位置、音量和播放速度，保持暂停。第 13、14 题共同判分，可共用一句，也保留手动 A/B。

测试使用合成音调或合成宽带信号，屏幕上的例句没有对应真人朗读。正式接口根据网页时间轴与服务端媒体索引决定入口。详见[全题库回归说明](../../docs/reviews/desktop-listening-locate-20270101/README.md)。

## 本机复跑

在 Mac 仓库根目录设置 D25 为当前工作树，T25 为私有临时目录（含 work/tmp），P 为虚拟环境 Python 的绝对路径。浏览器用例另需 CHROME 指向测试台校验过的无头浏览器、Node 和 Playwright。录音均由本机 FFmpeg 合成。下方命令独立运行，无需历史实验导出清单。

| 单跑参数 | 验证内容 |
| --- | --- |
| short | 18 秒 WAV，第 11 题 0–2 秒，第 12 题 6–9 秒。模拟重切前原文时间比当前轴晚 50 秒 |
| manual | 无匹配索引，原有手选、播放、显示本节原文、关闭可用 |
| lost | 首次 POST 已保存，丢弃返回，按同一轮次 GET 恢复，重开时按回执号获取 |
| resend | 首次 POST 未送达，查不到该轮，点击重试，重发同一份答案 |
| long | 48 秒 VBR MP3，第 11 题 16.3–17.1 秒、第 12 题 31.3–32.5 秒，切换两个预滚地址 |
| timeout | 挂起切源请求，沿用 8 秒超时。迟到响应不自播，关窗后显式重试原精确地址，恢复到 9.3 秒。全程仅一个播放器，使用三个受控地址 |

单跑时每次用新进程目录。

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
from clip_lab import Bench, RECEIPT, lab
d = Bench(lab.WORK)  # 另可用 long=True、original=True 或 approved=False
r = d.post().json
print(r["answer_clips"])
assert d.get(RECEIPT + "?round_id=r1").json["submission"] == r["submission"]
d.index.unlink()
manual = d.get(RECEIPT).json
assert manual["review"] == r["review"] and "answer_clips" not in manual
PY
)
```

[driver.cjs](driver.cjs) 以沙箱、静音、离线、禁服务工作线程、禁音频输入输出和调试管道运行。浏览器路由先经过桌面策略，静态界面来自本机，页面、身份、提交、再看及音频 Range 经 [bridge.py](bridge.py) 的标准输入输出交给同一内存客户端。测试在控件上操作。没有监听套接字。各场景均断言只有一条不可变尝试。
