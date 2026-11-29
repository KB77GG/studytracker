# 7天热榜听力逐句精听：修复、接入与验收（2026-11-29）

## 结论

- 热榜听力 80 篇（65 原生＋15 旧映射）全部生成了逐句精听数据并通过版本绑定、时间轴和音频时长校验：65 篇用官方 `articleJson.segments[].sentences[]`，15 篇旧映射题用其本地音轨自带的逐句时间（官方时间不适用于不同音轨，见下）。共 5,095 句，其中旧映射 951 句带原有中文；官方句子无中文，不编造。
- 页面：热榜列表新增独立“精听”入口与“可逐句精听”计数；精听标签按句播放并在句末暂停，支持上一句/下一句/重播/倍速，原文默认隐藏、听写后核对，按身份＋任务＋内容版本在本机保存并可刷新恢复。坏时间轴、错版音频、音频加载失败均明确报错，不回退整段播放。
- 周更：精听构建放在“全部题目准备完成之后、候选快照发布与 pending SHA 冻结之前”，覆盖复用与新导入两种题目；精听候选 SHA 与题目快照 SHA 一起冻结；题目发布成功后再单独上传精听文件、服务器校验并原子激活清单。精听失败不阻断普通刷题，失败项每日重试，发布失败 24 小时内最多重试 8 次。
- **云端完成的是代码、真实数据离线构建与浏览器验收；真实生产精听素材上传/激活与 Mac runtime 升级必须在本机执行（见“本机阶段”）。人耳抽听同样须在本机完成——本报告的播放与信号检查不是人工抽听。**

## 根因与修复

| 问题 | 修复 |
|---|---|
| `services/ninefen_content.py::_transcript()` 只保留外层 segment（最长 296.5 秒） | 不改已发布的不可变题目 JSON；新增独立精听文档，从同一来源版本的 `sentences[]` 提取逐句窗口 |
| `renderDictation()` 只 `seekTo(start)`，不在句末停 | 精听改由 `static/js/listening_intensive.js` 调用 `ListeningClipPlayer.playWindow({strict:true})`；clip player 增加按剩余时间/倍速计时的精确停止（timeupdate 仅作兜底） |
| `msToSeconds()` 用 `>1000` 猜单位 | 机经 JSON 全部为整数毫秒（仓库 345 个 part 均为 int ms，其中 17 个有 ≤1000ms 的起点会被旧逻辑误判）；改为显式 `/1000` |
| Storage 被禁时整页脚本中断（含题目练习） | 两处未保护的 `localStorage` 读取加保护；精听保存失败明确提示“本机保存不可用” |

## 数据规则（`services/exam_sprint_intensive.py`）

- 原生：来源考试 `content_digest` 必须等于练习文档的 `source_content_sha256`；`sentence_index` 连续、窗口在所属 segment 内、无大幅倒序；句子正文拼接与 segment 正文、与练习文档原文逐字一致（只忽略空白，例如来源 `"[laughs] ."`）。
- 旧映射：只有当官方音频字节与本地音轨 SHA 完全相同才用官方时间；本次 15 篇本地音轨与官方不同（官方时间轴末句超出本地音频长度等），故使用该 part 自带的毫秒逐句时间并换算为秒。
- 明确记录的最小修正（文档 `adjustments` 字段）：
  - `stretched_word` ×90（原生）：官方 ASR 把首/末词拉伸跨过长静音（如 “Now” 20.82–64.54s），按官方词级时间把窗口收紧到该词前后 1.2s；信号检查确认原生窗口无 >3s 前导静音。
  - `overruns_next_start` ×1（`xiahuar_019_p3` 第48行结束晚于下一行开始 6.7s）：截到下一行开始。
  - `after_audio_end` ×2（旧映射末行超出音频）：截到实测时长，不足 0.5s 的末行删除。非末行越界一律失败。
- 不按标点切句、不均分时间、不跑转写模型、不补中文。缺失或错位只报告失败码并每日重试。
- 绑定：文档内容寻址（文件名=SHA256），记录 `target_sha256`（题目 JSON 字节）、音频 SHA/字节数/帧遍历时长、`transcript_sha256`。页面每次请求都重新核对三者，任一不符即显示不可用。

## 验收结果（本目录证据）

| 项目 | 结果 | 证据 |
|---|---|---|
| 80 篇来源版本/原文/时间轴 | 80/80 digest 一致；65/65 原生原文一致；80/80 构建成功 | `coverage-80.md/json` |
| 音频时长 | 帧遍历 vs ffprobe 最大差 0.056s；vs Chromium 实际 `audio.duration` 最大差 0.056s | `browser-duration-survey.json` |
| 80 页真实浏览器加载 | 80/80 ready、0 页面错误、列表“精听”链接 80/80 直接进入精听标签 | 同上 |
| 真实音频按句播放（Part1–4，16篇，48次：每篇首/中/末句；含 5 篇外层段>120s 的原生、旧映射及 3 篇有修正的旧映射） | 48/48 在窗口内开始、停止误差 ≤0.059s、0 次串到下一句 | `browser-playback-sampling.json` |
| 交互 21 项 | 快速切句、1.25×、刷新恢复、Storage 失败、切标签停止、任务草稿隔离、越界时间轴、错版音频、音频 404、普通作答判分、返回导航、非热榜机经、手机 390px 无横向溢出 | `browser-interaction-acceptance.json`、`screenshots/` |
| 5,095 窗口信号检查（ffmpeg 解码能量） | 原生 4,142 窗口仅 2 个短促低音量回复被标记；旧映射 15 篇共 61 处标记（说明句含长停顿、整秒精度、少量疑似“You”转写残留） | `audio-alignment-check.json` |
| 周更演练（独立“Mac/服务器”两棵树，真实 80 篇） | 缺 2 个原始缓存→公共接口按 digest 补齐；同输入重跑 0 重建且候选 SHA 不变；新增 1 篇只建 1 篇；1 篇音频缺失只该篇失败、修复后补齐；中断后续跑复用 29 篇；上传失败服务器不变；服务器音轨不符只撤该篇、恢复后再发布回到 80；回滚到首个历史版本；题目与快照全程不变 | `weekly-drill.json` |

旧映射信号标记句清单在 `coverage-80.md` 的“信号标记句”列，需本机人工抽听确认；如确认错位，再按需对该篇做本机对齐（不默认全量跑 Whisper）。

## 发布与生产回查（2026-11-29）

- 业务提交 `7093254e722da4c086517ec17a6d403bd978a304` 已推送任务分支并快进 main。分支 [CI 46240262127](https://github.com/KB77GG/studytracker/actions/runs/46240262127)、main [CI 46240586453](https://github.com/KB77GG/studytracker/actions/runs/46240586453) 的 test/account-provisioning/task-planner 全部成功（含新精听步骤）；既有 advisory lint 仍 failure（app.py 原有 21 条，未新增）。[Deploy 46240586452](https://github.com/KB77GG/studytracker/actions/runs/46240586452) success。
- 生产只读回查（公网 GET，无登录/POST）：部署前 `production-before-deploy.json`；部署后 `production-after-deploy.json`：80 页全部使用新脚本、3 个新静态文件 SHA 与仓库一致、80 个音频 Range 可取；列表“80 / 80 篇可练习 · 0 篇可逐句精听”、80 个“精听准备中”。65 篇原生明确显示“本篇逐句精听数据暂未生成”，15 篇旧映射在激活前按其页面逐句时间可播放。`production-browser-smoke.json`：0 页面错误、0 非 GET 请求，非热榜机经播放一句后在句末前 0.014s 停止，手机宽度无横向溢出；截图 `screenshots/production-*.png`。
- 云端没有 SSH 凭据，未检查服务器 HEAD/systemd/worker 数；部署走既有 Actions 脚本，无数据库/schema/配置改动。**生产精听素材尚未上传和激活**——需要下面的本机阶段。

## 本机阶段（Claude 云端无法访问 Mac，必须由本机执行）

前置：后端已部署（服务器需要 `scripts/activate_exam_sprint_intensive.py`）。

```sh
cd <含本提交的工作树>
# 1) 升级稳定 runtime（复制新增 CODE_FILES，写 intensive_enabled，隔离 runtime 内先跑精听 dry-run）
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B scripts/install_exam_sprint_launchd.py \
  --install --legacy-assets-root /Users/zhouxin/Desktop/studytracker
# 2) 立即补齐当期 80 篇（也可等 launchd 下次 30 分钟检查自动执行）
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B scripts/run_exam_sprint_weekly.py \
  --runtime-dir "/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint"
# 3) 与云端构建逐篇比对（只读）
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-sprint-intensive-20261129/verify_mac_candidate.py \
  --state-dir "/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint/instance/exam_sprint"
# 4) 状态（零网络零写入）
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B scripts/run_exam_sprint_weekly.py \
  --runtime-dir "/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint" --check
# 5) 生产回查（只读 GET）
python3 docs/reviews/exam-sprint-intensive-20261129/verify_production_intensive.py --output prod-after-mac.json
```

预期：第3步 80/80 identical（构建确定性，云端已验证 55 篇原生题目 JSON 与 11/15 种子字节一致）；第5步 80 ready 且版本全部匹配。若不同，脚本会指出差在题目、音频还是原文。

人工抽听：Part1–4 各至少 2 篇（建议 `browser-playback-sampling.json` 中 16 篇）首/中/末句，以及 `coverage-80.md` 中旧映射的标记句。

## 回滚

- 服务器精听清单：`.venv/bin/python scripts/activate_exam_sprint_intensive.py --rollback-to <instance/exam_sprint/intensive/history 中文件名>`（全部条目重新校验，不通过则拒绝、保持当前）。
- 临时关闭精听：移走服务器 `instance/exam_sprint/intensive/current.json`，热榜显示“精听准备中”，题目练习不受影响。
- 停止本机自动精听：runtime `weekly-config.json` 的 `intensive_enabled` 改为 false（题目周更不受影响）。
- 代码：回退本次提交即可；精听文件、清单与历史全部是新增目录，不改题目、快照、模考试卷或数据库。

## 复现

```sh
# 真实数据采集（只读 GET：生产公开页面/媒体 + 九分公开考试接口），构建镜像 state
python3 docs/reviews/exam-sprint-intensive-20261129/tools/collect_real.py <realdata> <urls.txt>
.venv/bin/python docs/reviews/exam-sprint-intensive-20261129/tools/make_fixture.py <realdata> <state> tools/production-ranked-20261126.json
.venv/bin/python -B scripts/build_exam_sprint_intensive.py --state-dir <state>
# 本地服务器 + 浏览器
EXAM_SPRINT_STATE_DIR=<state> .venv/bin/python -c "from app import app; app.run(port=5117)"
node docs/reviews/exam-sprint-intensive-20261129/browser_duration_survey.js http://127.0.0.1:5117 out.json
node docs/reviews/exam-sprint-intensive-20261129/browser_playback_sampling.js http://127.0.0.1:5117 out.json <ids…>
node docs/reviews/exam-sprint-intensive-20261129/browser_interaction_acceptance.js http://127.0.0.1:5117 out.json screenshots
python3 docs/reviews/exam-sprint-intensive-20261129/audio_alignment_check.py <state> static/listening_jijing out.json
.venv/bin/python -B docs/reviews/exam-sprint-intensive-20261129/drill_weekly_intensive.py --fixture-state <state> --exam-source <realdata>/exams --work <empty> --output drill.json
```

## 未验证/限制

- 未在真实 Mac runtime 上运行；未上传/激活生产精听素材（云端无 SSH 凭据，亦不应代持）。
- 播放验收是无头 Chromium + 真实音频的时间测量，不是人耳抽听；Safari/微信内置浏览器/真机未测。
- 旧映射时间轴多为整秒精度，部分说明句包含长停顿；未做本机对齐。
- 既有失败（基线 060d4615 即失败、非本次引入、不在 CI 中）：`tests.test_listening_jijing_index_workspace`、`tests.test_web_teacher_jijing_assignment` 各 1 例。
- 截图中的“近7天上报 1 次”等热度文字是镜像夹具的占位值；题目、音频、原文与时间轴为真实数据。
