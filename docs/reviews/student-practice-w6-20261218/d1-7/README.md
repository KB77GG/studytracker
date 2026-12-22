> **D1.7 历史记录** · 对应交接提交 5242fab679f5。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.7 听读模考

2026-12-21 · Mac 隔离实施。工作树、继承来源、全量文件及增量分别见 [files.json](files.json)、[inherited.json](inherited.json) 和 [delta.json](delta.json)。仅本机，未提交、推送、合并、部署、签名、打包或发布。

## 考试与监考

- 学习桌显示已绑定本人的场次。只处理有效的雅思听读双科，同一 MockExamSession 继续计时，听力交卷后保留原分，阅读交卷才出整场回执。成绩及逐题核对来自原结果快照，短合成卷沿用原规则不折算 IELTS 分数。网页、PWA 和小程序不加载这套桌面流程。未新增名单、表或管理入口。
- 服务端事务先取得 SQLite 写锁，再核验本人、准入、当前科目、政策、设备和截止时间。桌面只在 enforce 下允许新作答，off、monitor、缺表和异常都有提示，桌面不代建表或更改策略。复用 exam_integrity 的状态、落库和 exam_integrity_rules 的原有转换，教师解锁、豁免、重置设备均由原管理流程控制。额外的 desktop_start 事件仅记录科目和试卷内容摘要，防止考中换题后误判。没有跨版本答案重算。
- 承诺、听力试听确认和音轨可用性检查后发出短期预检凭据，绑定本次设备登记、场次、科目、页面和材料。音频元数据在服务端校验。只下发当前科目的题面字段及自己的草稿，音频限时、分段、不可切题重播。听力早交拦截和两分钟检查期都依据服务器的已核时轴。断开后最迟在下一次该科有效请求收卷，始终只取截止前已保存答案。没有后台常驻定时任务。
- 匿名卷号水印，主窗口失焦、隐藏与最小化和页面可见性合并上报，短暂失焦不计离开，心跳间隔不触发锁定。听力离开警告，阅读按教师配置和原解锁后规则锁定。锁定或设备冲突不接受新答案，时间继续。只保留固定事件类型、顺序与待确认标记，无剪贴板正文或系统活动。重启使用同一隔离用户资料中的随机设备值，资料删除或换机需原管理流程。客户端没有系统监控、全局快捷键或远端听感证明，不能阻止另一台设备。
- 本阶段覆盖已有加载器支持的标准听读整卷结构，要求听力四段、阅读三篇、题号明确。结构、图像或本地录音缺失时阻止进入。WAV 使用本地 wave，压缩音频需要 ffprobe。实测为合成 WAV。未用真题、真实媒体、正式设备或真实账号，不推断所有版本、机经、组合卷、压缩音轨或所有题型均已在真机实测。未验证可见窗口切换、完整真实时长、Windows、iPad、分发、线上服务。

## 独立探针接口

合成夹具 [desktop_exam_fixture.py](../../../../tests/desktop_exam_fixture.py) 的 papers(static)、corrections(tree)、seed(profile_id) 只供私有副本使用。GET /practice/desktop/exams/&lt;session_id&gt; 只读。其下按 /listening 或 /reading 追加固定 POST 动作 prepare、start、resume、event、save、submit、expire，另有听力 complete 和 GET / HEAD 的 audio、image 编号资源。X-Desktop-Device 为主进程注入的 32 位小写十六进制随机值。POST 另带同源 Origin 和 X-Practice-Owner，JSON page 为 32 位小写十六进制随机值。prepare 要求 pledge=true 并传 sound 布尔值，听力为真。start 使用 proof，event 只接收固定事件。save、submit 带 answers。本人已交科的迟到 event、save、resume、submit、expire、complete 只返回当前 next，不重复判分。具体断言见 [后端专项](../../../../tests/test_practice_desktop_exam_app.py)。

## 隔离复跑

本树路径为 /ORIGINAL_TREE/d1-7。只在该 Mac 运行，沿用 D1.6 的私有导出工具、日用树虚拟环境的解释器、D1.6 离线依赖及已校验摘要的 PWA 验收工具。业务树的 app.py 不直接加载。已有验收程序仅在临时导出副本加载注入私有配置的应用，网络受限，SQLite 和 HOME 均为临时目录。5 项 UI 资源只进隐窗临时副本。不要并发跑隐窗。重复验证不改记录，更新匿名证据才加 --record。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-7
E=docs/reviews/student-practice-w6-20261218/d1-7
D16=/ORIGINAL_TREE/d1-6
BIN=/ORIGINAL_TREE/daily/.venv/bin
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
"$BIN/python" -IB "$E/manifest.py"
if [ ! -e desktop/node_modules ]; then cp -R "$D16/desktop/node_modules" desktop/; fi
bash "$E/backend.sh" --exam
bash "$E/backend.sh" --original
bash "$E/backend.sh" --words
bash "$E/backend.sh"
bash "$E/node.sh"
"$BIN/python" -IB "$E/verify.py"
"$BIN/ruff" check --no-cache "$E" services/desktop_exam*.py api/desktop_exam.py tests/{desktop_exam_fixture,test_practice_desktop_exam_app}.py
"$BIN/ruff" format --check --no-cache "$E" services/desktop_exam*.py api/desktop_exam.py tests/{desktop_exam_fixture,test_practice_desktop_exam_app}.py
for f in "$E"/*.sh; do bash -n "$f"; done
for f in "$E"/*.cjs desktop/test/policy.test.cjs static/js/{desktop_exam*,desk}.js tests/test_practice_desktop_exam.js; do node --check "$f"; done
git diff --check
git diff --cached --quiet
"$BIN/python" -IB "$E/manifest.py"
```

单跑用 `bash "$E/run.sh" --exam --online` 或 `bash "$E/run.sh" --exam`。online 表示全程保持本地回环连接。两轮都通过 Electron 登录合成学生，从学习桌开始，完成试听、承诺、登记、听力播放、填写和组合多选、刷新续播、交卷换科、阅读作答。用本窗口的 BrowserWindow.emit 合成失焦、隐藏、最小化和返回，真实主进程监听、隔离 preload、页面、HTTP 和三张诚信表都参与。DOM 复制、剪切、粘贴和拖放用可取消的合成事件，未触碰系统剪贴板。测试不会真的激活、显示、切换、最小化窗口，不使用全局按键。每轮停服后只读审计临时库。第二轮包含主动停服、待确认、重启、重锁和缩短临时库阅读截止时间，未等待整场真实时长。另六轮复用 D1.6 发音、单词、阅读和听力验收。

原测试中不运行读取真题的项目。Python 的 test_mock_exam_review 和 test_ielts_exam_payload 各三项，逐项见 legacy.py 的 omitted。Node 的 test_listening_review_audio 和 test_review_pair_data 会在加载模块时直接读真题，node.sh 在临时目录选出仅使用合成输入的 9 和 3 项，涉及原题、同义词证据或完整语料的其余断言未跑。原五项渠道预留继续跳过。D0、2G、2H、日用树交接与独立复跑见[主审报告](MAIN_REVIEW.md)。合成卷对比不能替代真题基线。

**正式八轮通过，实施隐窗已释放。** [匿名证据](evidence.json) 记录 D17_ALL_CLEAN 8 对应的八轮报告。146 个产品及回归输入的汇总摘要为 `33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff`。各轮临时导出 465 份，统一摘要 `acf65cd5faaaa64af0131fc1f68180d582a3a279545e525dc4419d1cde87beaa`。45 份子进程报告齐全，临时目录、进程和端口均清理，无非回环访问或微信调用。最小外框 1024 × 700 下检查按钮和题区边界断言通过。

两轮模考合成短卷均为听力 3/7、阅读 1/6，各只有一条整场复盘。手动轮共 3 段失焦，2 次有效离开，阅读锁定 1 次、解锁 1 次。断网轮共 4 段失焦，3 次有效离开，阅读锁定 2 次、解锁 1 次，最后锁定状态到时收卷。两轮均有复制类和粘贴类各 2 次拦截，2 次承诺和 2 次开科。未把短暂失焦重复计入离开次数。

## 实施自验与证据

| 检查 | 结果 |
| --- | --- |
| 桌面模考后端 | 10/10。读请求 SQL 监听，准入、归属、同源、设备、停用、写作排除、策略切换、存储异常、音轨和插图边界、试卷变更、解除绑定、豁免、警告、锁定、解锁、再锁、超时和迟到回执。四个独立客户端并发交卷实测只调用一次原判分。 |
| 原诚信及模考合成回归 | 173/173。包括原网页的诚信缺表和锁定流程。 |
| D1.6 后端 | 词汇专项 19/19，全组 346 项中 341 通过、5 项预留。各组有重叠，网络调用 0。 |
| Node 与桌面 | 两组 Node 分别 12/12、435/435。离线 TypeScript 编译及 Electron 策略 12/12。 |
| 静态检查 | 上列 Ruff、脚本语法、Git 检查通过。另用 cmp 对照 D1.6 的 app.py、config.py、models.py、services/{mock_exam_runtime,exam_integrity,exam_integrity_rules,ielts_exam_payload,ielts_practice_scoring}.py 和 templates/{listening,reading}/test_practice.html，均相同。 |

主审指出的听力过早交卷、错过回执、匿名水印与小窗滚动分别增加服务器校验、已交科阶段回读、场次水印和独立题区滚动。隐窗调试时还发现旧页面销毁时触发的隐藏信号会晚于刷新，现忽略内部 pagehide 的后续可见性变更，并在重连时复核未闭合区间。初始化和恢复不按网络中断直接判定离开。只保留服务端已保存草稿，未保存的输入可在同一页面恢复核验后重试，主动刷新可能丢失未保存输入。
