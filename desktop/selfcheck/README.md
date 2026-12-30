# D5.21 · 学习桌本机听力自检

仅用本机浏览器单独打开 `$S/work/Sage-Path-D5.21.html`。这是可独立移动的内部预览，禁止分发。无需服务或登录，无需选文件。没有接入学习桌应用、真实录音、网站或考试。

## 怎么用

1. 在支持 Web Audio 空输出的桌面浏览器里点击「开始静音检查」。约 5–10 秒，保持页面在前台。不会录音、访问设备清单、改变系统音量或保存结果。页面不联网。
2. 两种 MP3 分别测开头、第 5 和第 10 分钟。「查看测点」列出各点的目标和实测频率、信号强度、时间落点和推进。若进度已到目标但声音不符，练习时可先从前一段顺听，换个浏览器复查。结果仅限本次样本。不能据此推断所有音频、实际偏移秒数、设备音质或考试可用性。
3. 点「取消检查」或按 Esc 可停止，离开前台也会停止。重新检查会清除旧结果。「无法检测」时按提示检查文件或换用支持的浏览器。没有静音保障或校验能力时不会改走普通扬声器。
4. 从「关于学习桌 / 第三方许可与源码」查阅 Electron 45.8.2 MIT 和 501 条第三方声明。支持按名称、正文词句、编号或范围搜索，例如 FFmpeg、Mozilla Public License、#108、398–409。纯数字按编号查。用上下键、Home、End 选择声明，回车打开，Tab 进入原文，Esc 关闭。网址只显示为文字。
5. 许可阅读副本仅对应 Sage Path 0.5.11（511，macOS arm64）预检样本。正式对应源码和重链接材料未就绪。未补构建方与接收者证据，原 12 项阻断保留。无下载、取件、联系或放行入口。

## 复验

在已授权的本机开发环境用 zsh 执行。只需已有 Python、ffmpeg / ffprobe、Node、Playwright 和指定的无头 Chromium。首次生成用下方生成命令输出到私有空目录，成功后再放到成品路径。复验时保留成品，用临时文件比对。生成器不接受参数。不要将输出写进仓库。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-selfcheck-20261228/qa/env21.sh
cd "$G" || exit 1
umask 077
export TMPDIR="$S/work"
shasum -a 256 -c "$S/work/final.sha"
grep -Ev '  docs/(CODEX_HANDOFF|WORKLOG)\.md$' "$S/source/base.sha" | shasum -a 256 -c -
"$P" -IB -m ruff check --no-cache desktop/selfcheck
"$P" -IB -m ruff format --no-cache --check desktop/selfcheck
for f in desktop/selfcheck/*.{js,cjs}; do node --check "$f" || exit 1; done
"$P" -IB desktop/selfcheck/test_generate.py
D=$(mktemp -d "$S/work/verify.XXXXXXXX") || exit 1
"$P" -IB desktop/selfcheck/generate.py > "$D/check.html" && cmp "$D/check.html" "$S/work/Sage-Path-D5.21.html"
shasum -a 256 "$S/work/Sage-Path-D5.21.html"
node desktop/selfcheck/test_page.cjs
git diff --check
```

- [generate.py](generate.py) 只运行已核对固定摘要的 [D5.19 合成器](../playback/fixtures.py) 和 [D5.15 许可提取器](../notices/generate.py)。前者同源编码、核帧长、顺序解码，生成器再核两份 MP3 的摘要。后者校验清单、索引、原件和逐条内容，只取 MIT 和有序正文，转义为不可执行 JSON。HTML 的脚本与样式受 CSP 摘要约束。整页被替换时自带摘要也可能被改，需在外部留存和核对成品摘要。
- [measure.js](measure.js) 在真实点击后创建空输出上下文，核验 `sinkId.type === "none"`、零增益和分析器能力。双样本 SHA-256 全过后用内存 Blob，核两条 603 秒时长（误差小于 90 ms）。两个独立 HTMLAudioElement 各经媒体元素源和分析器连入零增益，再到空输出。每次跳转等 seeked。48 kHz，约 250 ms 后读 4096 点频谱和波形，目标 431 / 997 / 1723 Hz，频差小于 20 Hz 且 RMS 大于 0.06。另查落点误差小于 80 ms、取样位置在目标后 80–650 ms、正常倍速下约 380 ms 内播放推进超过 250 ms 且与计时差小于 130 ms。无有效信号时不给成功结论。
- [check.js](check.js) 隔离每轮进度和结果。单次等候上限 2.6 秒，整轮上限 16 秒。取消、切后台、退出或异常会暂停并移除媒体源、撤销 Blob、断开节点和关闭上下文。[reader.js](reader.js) 独立处理检索、焦点及文本阅读。
- [test_generate.py](test_generate.py) 用独立解析器对照原文、核两份样本、CSP、输入拒绝和重建。[test_page.cjs](test_page.cjs) 在私有临时目录复制并改名，用开启沙箱、禁音频输入输出、离线拦截、独立 HOME 和配置目录的无头 Chromium 验证。先观察真实播放，再模拟缺失能力、中断等异常，最后只改临时副本中一个 CBR 编码字节。另查全部正文、键盘、窄屏和 CSS 200% 缩放。运行结束删除该次临时目录。
- **预期回归结果**为此处 Chromium 149 上 VBR 第 300、600 秒均为 234.375 Hz，时钟正常，CBR 三点匹配。测试退出 0 说明复现了这个差异，VBR 仍然失败。浏览器变化需重新核对实测，产品代码不预置该结果。未测实际耳机、第二台电脑、真实考试和应用集成。Electron 因此前 Helper 资源拒绝继续停测，禁止启动。
