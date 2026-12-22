> **D1.6 历史记录** · 对应交接提交 1ede912d4045。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.6 单词发音与听写

2026-12-21，Mac 本机实施自验及[主审复核](MAIN_REVIEW.md)通过。工作树 `/ORIGINAL_TREE/d1-6`，分支 `codex/sage-d16-pronunciation-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。仅本机可见。未提交、推送、合并、部署、打包、签名、上传、提审或发布。

## 学生实际路径

[匿名运行记录](evidence.json) 中每一轮从独立临时 SQLite 和空白客户端资料开始。Mac arm64 Electron 45.8.2 隐窗登录合成学生，从学习桌打开本人作业或今日复习。隐藏窗口、禁止激活和焦点、`--mute-audio`，无个人浏览器、系统音量操作或真实服务。启动只接受测试程序批准的 127.0.0.1 随机端口，扫码、外链和下载保持关闭。

| run.sh 参数 | 核验内容 |
| --- | --- |
| `--sound --online` | 先完成作业要求的到期听写。复习首答错，订正后 0/1。回到作业，熟悉词和金额，拼写错后按原规则直接再测。选义与金额正确，首答 2/3、66.7%。 |
| `--sound` | 从学习桌进入今日必做复习。预先移走到期词缓存，页面提示重试，提交和忘了不可用，输入后按 Enter 也未交卷。恢复缓存后点重试。复习错答后订正，0/1。作业选义错答，订正及再测正确，拼写和金额正确，仍为 2/3。 |
| `--online`、无参数 | 复跑 D1.5 阅读词汇和到期选义，两种入口均为复习 0/1、作业 1/2。无参数轮在确认熟悉及提交答案时停服，重启刷新后明确重试。 |
| `--reading` | 单篇阅读 1/2，恢复、交卷、精读、回执重开及双任务归属。 |
| `--listening` | 单节听力 3/4，媒体时间、续播、刷新、原文与同义替换、回执重开及双任务归属。 |

两轮发音均用 macOS 已安装的 Samantha 输出到临时 AIFF，ffmpeg 去标签转成三段不同的 MP3。作业英文使用绑定录音，金额使用原数字分类器的口述文本与对应缓存键，到期词使用原英文语音缓存键。没有调用业务 TTS、模型、下载或外部服务。测试读取真实 HTMLMediaElement 的播放时间和结束事件，用页面按钮、选项及 Electron 输入文本，核对重播、熟悉阶段切词停播、听完前锁定、刷新恢复选择及输入、答后和订正回放、再测、回执刷新和从历史重开。停止服务后只读核对首答与私有快照、订正、再测、计分、绑定和唯一记录。合成语音时长及 SHA-256 见证据，未保留音频、学生标识或登录资料。

## 服务端边界

- D1.5 的入口、准入和队列保留。新增 `/practice/desktop/words/tasks/<本人任务正整数>/audio/<64位小写十六进制摘要>` 和 `/practice/desktop/words/review/audio/<相同格式摘要>`。Electron 只允许 media 类型的 GET / HEAD。拒绝传入路径、文本、词号、查询参数和请求体。每次重新检查学生、名单、业务开关、任务和日期或本人当日有效批次。摘要关联当前会话、入口和队列位置。熟悉阶段只给当前和已看词，取题沿用服务端顺序，订正及最近答后反馈可听，结算后不再授权。无缓存响应支持单段 Range，无文件名、文件 ETag 或 Last-Modified。
- `api/dictation.py` 提取无副作用的词形及口述文本选择，在原缓存路径函数加入不建目录选项。原网页、公共接口和小程序仍走原流程。桌面读 `UPLOAD_FOLDER` 下 `dictation/`、`dictation_audio/`、`tts_cache/` 内的绑定美音或英音 MP3 / WAV，随后按网站规则查已有 MP3 缓存。每段最多 8 MiB，拒绝目录外及链接文件。新数字快照保留 `numeric=1` 的服务端含义，只查对应读法的缓存。未选用新读法的历史快照沿用旧缓存选择。桌面无生成、清理或预热入口。
- 读音前与新增必听作答前检查冻结词形，优先使用拼写答案及其备选、数字原值与类别，其他题用题面、熟悉材料或词义记录。词条 ID 没变但原数字 4.30 被改成 £16.50 时，旧题取音 404、新作答 409，原值恢复后可继续。已记账的相同作答重放不要求录音仍在。复习英文改词亦有用例。
- 页面等待本题真实播放结束才允许交答或忘了。刷新保留草稿，需要重新听。无音时可在原题重试，文字题与已有答案的订正可继续。服务端检查媒体可读和来源，播放完成由页面检查。没有远端收听证明、语音识别、音质核验或真人听感测试。相同词形下误绑一段内容错误的可解码录音，现有材料不足以自动识别。未验证真实录音目录覆盖率、其他设备、可见窗口或分发。本轮沿用 D1.5 的间隔、调度、判分、结算、题库、业务 app.py 与小程序。

## 可复跑验证

Mac 本机用 Bash，从本树运行。验收工具只借用日用树 Python 依赖、D1.5 离线依赖和已核摘要的 PWA 工具。5 项 UI 资源只进隐窗临时副本。不要并行启动两次隐窗。执行 `verify.py` 不带参数会复跑六轮且不改证据，实施自验使用 `--record`。单轮用 `bash "$E/run.sh" --sound` 等上表参数。`--online` 表示维持本机回环服务。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-6
E=docs/reviews/student-practice-w6-20261218/d1-6
D15=/ORIGINAL_TREE/d1-5
BIN=/ORIGINAL_TREE/daily/.venv/bin
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
"$BIN/python" -IB "$E/manifest.py"
if [ ! -e desktop/node_modules ]; then cp -R "$D15/desktop/node_modules" desktop/; fi
bash "$E/backend.sh" --words
bash "$E/backend.sh"
bash "$E/node.sh"
"$BIN/python" -IB "$E/verify.py"
"$BIN/ruff" check --no-cache "$E" api/desktop_words.py services/desktop_word*.py tests/test_practice_desktop_words_app.py
"$BIN/ruff" format --check --no-cache "$E" api/desktop_words.py services/desktop_word*.py tests/test_practice_desktop_words_app.py
for f in "$E"/*.sh; do bash -n "$f"; done
for f in "$E"/*.cjs desktop/test/policy.test.cjs static/js/{desktop_words,practice_vocabulary_*}.js tests/test_practice_desktop_words.js; do node --check "$f"; done
for f in app.py config.py models.py dictation_{answers,numeric}.py api/{practice_desktop,practice_vocabulary,practice_vocabulary_review}.py services/{practice_vocabulary*,vocabulary_group_learning,vocabulary_autonomous_review,vocabulary_mastery}.py templates/{reading,listening}/test_practice.html; do cmp "$f" "$D15/$f"; done
git diff --check
git diff --cached --quiet
"$BIN/python" -IB "$E/manifest.py"
```

后端和渠道程序在独立目录用私有配置、临时 SQLite 和网络阻断运行。第一次继承的整树导出将仓库 `tts_samples/` 下的 16 个样例 MP3 一并复制进临时副本，未解码或用作测试素材，临时副本已清理。现有 `backend.sh` 在复制前排除样例、上传和音频文件，两类测试均用收窄后的导出重跑。只在临时测试配置中补入 `config.py` 原默认的单次朗读值，以运行原缓存断言。正式隐窗始终使用按源码清单导出的独立副本。

## 结果及交接

| 检查 | 结果 |
| --- | --- |
| 桌面后端专项 | 19/19。含读请求 SQL 写监听，GET、HEAD、206、416，归属、会话、日期、撤权、错题批次和未来题限制，新旧数字缓存隔离，词形变更后拦截及恢复，四种目标与网页逐项对照。 |
| 后端全组 | 346 项，其中 341 通过，按计划保留暂停、最低版本、双名单和扫码相关 5 项。包含原数字、发音缓存、词汇、阅读、听力回归。临时 SQLite，网络调用 0。 |
| 渠道对照 | 对照本地 675e9426，网页、PWA 和模拟小程序通过。小程序 13 种状态 × 4 类账号 × 4 次读取共 208 次。 |
| Node 和 Electron | Node v25.6.1，393/393。TypeScript 本树离线编译，桌面策略 11/11。 |
| Mac 隐窗 | 六轮均有 D16_PASS 和 D16_CLEAN_EXIT，汇总 D16_ALL_CLEAN 6。两轮发音分别观察到 15、16 次 206 响应。32 份子进程报告齐全，无残留、非回环访问、扫码或下载。每轮实际导出 456 份服务文件，统一摘要 `b79eb47ada3bb885fdffc5097f70f9048134c7eed28631e8d9a3e1c44e7a34db`。 |
| 静态复核 | 上列 Ruff、Bash、JS、继承文件比对、Git 差异及空暂存区检查通过。单独检查 api/dictation.py 保留 HEAD 原有 I001、B904、B007 各一处，分别位于第 6、320、427 行。未顺带格式化整个文件。 |

[预置来源](inherited.json) 锁定 D1.5 的 128 份文件及 5 项临时 UI 资源，未改动。产品、回归测试和渠道说明的 131 个工作树文件，以相对路径到 SHA-256 的映射经 Python `json.dumps(files, sort_keys=True).encode()` 汇总，摘要 `8d0300bab9bf5650353a1c482695843bd41f5b685bc2497cb3b29ea99eed37ac`。详见 [verify.py](verify.py)。[全路径清单](files.json) 记录工作树绝对路径、分支、HEAD、状态、来源、用途及摘要，自身只记路径。[增量清单](delta.json) 对照继承输入，排除两份生成清单。只在需要更新交接后执行 `"$BIN/python" -IB "$E/manifest.py" --write` 并无参数复验。

主审已完成 D0、2G、2H、独立业务探针、9 轮 Mac 隐窗及日用树交接。复核后全量 153 项，增量 36 项。服务、数据库和小程序均无上线变更。
