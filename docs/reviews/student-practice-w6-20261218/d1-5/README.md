> **D1.5 历史记录** · 对应交接提交 e20da3d19caf。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.5 单词练习与今日错词复习

2026-12-21，Mac 本机实施自验。工作树 `/ORIGINAL_TREE/d1-5`，分支 `codex/sage-d15-words-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。仅本机可见，[主审独立复验通过](MAIN_REVIEW.md)。未提交、推送、合并、打包、签名、部署或发布。

## 学生路径和证据

[匿名实测](evidence.json) 使用不同的临时 SQLite、合成账号和四个合成词条。任务布置前两个词。第四个词在测试开始前已有逾期记忆记录，独立于本次作业。老师布置的任务保留模型默认的 `listening_resource_type="intensive"`，没有听力关联。以下两轮都实际登录并从学习桌点击本人任务，未开页面前没有学习队列。

- **任务前置复习**　进入时显示“先完成今日复习”。刷新没有领题，点击开始复习才领取。再次刷新恢复同一题。错答后看反馈、订正，首次结果仍为 0/1。结算后回到任务熟悉材料。
- **学习桌直达复习，断网恢复**　从复习门槛返回学习桌，打开“今日错词复习”。查看与刷新仍未领题。明确领取后答错、订正，服务器结算 0/1，回桌打开原任务，显示“准备开始”。首次浏览单词和第二题提交时分别停止本机服务，恢复后刷新保留未确认操作，点击“核对并继续”才发请求。重进末题反馈仍能继续。
- **两轮作业**　都逐词确认熟悉材料，刷新恢复第二个词及答题选择。首答一对一错，刷新反馈和订正，完成一次订正和一次正确再测。回执显示 1/2、50%。刷新、返回学习桌、从已完成任务重开仍是原成绩。再点“今日错词复习”和刷新，都没有到期题或新领题请求。未改变复习间隔。
- **核库**　每轮各有一个学习流程、一份学习结算、一个复习批次、一题、两条复习作答和一份复习结算。核对当前账号、任务、批次来源、首答、订正、再测、非负计时、完成状态、服务端分数和结算关联。两种词汇目标的后端网页对照另验重复答题、订正、结算和重开，第二次送入不同用时仍保留原时长。结算已写入但响应未收到的恢复用 Node 模拟和后端回读分别验证，未在隐窗中丢弃已写入的 HTTP 响应。
- **阅读与听力**　复用 D1.4 的双任务、刷新、断网重试、回执及重开检查。阅读 1/2 并验证精读，听力 3/4 并验证暂停、续播、播放位置恢复、原文与同义替换。每轮仅一次作答、一个轮次、一份提交和一条成绩。

四轮均使用 Electron 45.8.2 arm64 隐窗，禁激活和焦点，`--mute-audio`，未改系统音量。沿用单实例、关窗重开、拒绝名单外账号、登出、离线冷启动、权限和导航检查。临时 HOME、资料目录、合成材料和数据库随运行清理。仅用 127.0.0.1 随机端口。外呼封锁，微信模拟调用、扫码行、下载文件、非回环访问和残留进程均为 0。没有使用个人浏览器。

## 受控入口

桌面总开关、专属来源、渠道标记、活跃学生及独立名单沿用 D1.4。另要求 `PRACTICE_VOCABULARY_WEB_ENABLED` 严格开启。原网页资格和 PWA 名单不授予桌面权限。扫码、暂停、最低版本、双名单的五项预留保持不变。

| 路径 | 方法和动作 |
| --- | --- |
| `/practice/desktop/words/tasks/<正整数>` | 页面 GET，子路径 state GET，sync、familiarity、answers、corrections、settle、recover、review/claim、review/answers、review/corrections、review/settle POST |
| `/practice/desktop/words/review` | 页面 GET，子路径 state GET，sync、recover、review/claim、review/answers、review/corrections、review/settle、review/continue POST |

- Electron 区分主文档和 XHR，拒绝查询参数、网页词汇地址、发音服务和自由选词书。服务端逐请求复核桌面准入，复用 `prepare_request` 的身份、同源、CSRF、JSON 限长保护。数据读写必须有原身份，写必须有精确 Origin 和对应动作字段。拒绝自报成绩、归属、跳题或可选巩固参数。
- 词汇作业沿用 `owned_task`、`practice_access.owns`、发布组、日期及状态判断。复核词书、目标、队列和当前批次。独立复习仍按本人当天的复习会话处理，保留原任务来源。重进已答完但待结算的批次会要求确认。门槛只在未开始作业上生效。过期会话返回学习桌，失效任务主页面可返回，数据请求仍拒绝。
- 复用 2F 模板、界面、键盘、计时、恢复日志和词汇服务。桌面初次加载、刷新、重新取得焦点只取状态，不自动创建、推进或结算。明确操作后才调用原作答与结算流程。已完成任务只读回执，允许同队列幂等重发结算。未改原词汇业务服务、网页路由、模型、配置或 app.py。
- 目前支持非听音的阅读、写作词汇。无可控发音资源，未完成的听力和综合词汇、含数字听写的任务不开入口。含必听题的复习批次整批保留，首次领取会回滚并提示使用可发音设备，原有进度不跳过。已支持的题目去掉发音地址，订正不重建播放按钮。未开放自由选书、额外词汇历史或维护批次。

## 复跑与交接

本机从工作树根目录用 Bash 执行。只借用日用树的虚拟环境、D1.4 依赖和 PWA 隔离工具。5 个 PWA 界面文件仅在临时目录按摘要借用。各脚本使用临时 HOME 和空白环境，串行运行隐窗，期间勿改动产品快照。先离线编译本树，再启动隐窗。`--online` 仅表示运行期间保持回环服务，不访问外网。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-5
E=docs/reviews/student-practice-w6-20261218/d1-5
L=/ORIGINAL_TREE/d1-4
V=/ORIGINAL_TREE/daily/.venv/bin
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
"$V/python" -IB "$E/manifest.py"
if [ ! -e desktop/node_modules ]; then cp -R "$L/desktop/node_modules" desktop/; fi
bash "$E/backend.sh" --words
bash "$E/backend.sh"
bash "$E/node.sh"
bash "$E/run.sh" --online
bash "$E/run.sh"
bash "$E/run.sh" --reading
bash "$E/run.sh" --listening
"$V/ruff" check --no-cache "$E" api/{desktop_words,practice_desktop,study_desk}.py services/desktop_words.py tests/test_practice_desktop_words_app.py
"$V/ruff" format --check --no-cache "$E" api/{desktop_words,practice_desktop}.py services/desktop_words.py tests/test_practice_desktop_words_app.py
for f in "$E"/*.sh; do bash -n "$f"; done
for f in "$E"/*.cjs desktop/test/policy.test.cjs static/js/{desk,desk_v2,desktop_words,practice_vocabulary_*}.js tests/test_practice_desktop_words.js; do node --check "$f"; done
for f in app.py config.py models.py api/practice_vocabulary{,_review}.py services/{practice_vocabulary*,vocabulary_group_learning,vocabulary_autonomous_review}.py templates/{reading,listening}/test_practice.html; do cmp "$f" "$L/$f"; done
git diff --check
git diff --cached --quiet
"$V/python" -IB "$E/manifest.py"
```

| 验证组 | 实施树结果 |
| --- | --- |
| 桌面词汇专项 | 10/10，含 SQL 写监听、前置复习、未结算重开、撤权、转派、日期、不同账号、字段及网页对照 |
| 后端全组 | 303 项含上述 10 项，298 通过，5 项按计划跳过。临时 SQLite，网络调用 0 |
| 渠道对照 | 网页、PWA、模拟小程序通过，基准 `675e9426`。小程序 13 种状态 × 4 类账号 × 4 次读取，共 208 次 |
| Node | v25.6.1，网页 390/390，桌面策略 10/10。离线 TypeScript 编译通过 |
| 隐窗 | 四轮均有 `D15_PASS` 与 `D15_CLEAN_EXIT`。22 个服务子进程报告齐全。听力采样依次为 570、1028、1030、1342 毫秒 |
| 静态 | Ruff 检查及格式、Bash 和 JS 语法、上列原文件比对、Git 差异与空暂存区检查通过 |

[预置输入](inherited.json) 固定 D1.4 的 117 份文件和 5 个临时资源摘要。[全路径清单](files.json) 含自身共 147 项，记录状态、来源、用途和摘要，自身仅记录路径。[增量清单](delta.json) 与预置输入及继承索引比较，排除两份生成清单，共 40 项。若后续更新报告，先检查路径变化，再用 `"$V/python" -IB "$E/manifest.py" --write` 更新两份索引，最后无参数复验。

本轮合计 128 份产品、测试和渠道说明文件，按相对路径到 SHA-256 的映射经 Python `json.dumps(files, sort_keys=True).encode()` 计算摘要 `aa661f028023af187716d869d5a933bc5decf9c0c6ec58b00b489f69ccfdfb4f`。隐窗实际服务快照 454 份，含临时 UI，四轮摘要均为 `50cfa21db5048c6fe73b5d17500dfc90443b6068b754e6d7c7e5f1e829d389d6`。

仅验证本机合成数据、Mac 隐窗和原规则下的必做复习。完全退出清空临时客户端资料。未验真实教材或听感、可见窗口、其他平台及分发。前后端、数据库和外部服务未部署或变更，未执行小程序操作。无实施阻塞。主审已复跑 D0、2G、2H 及八轮 Mac 隐窗，另验证拼写及丢失回执，见[主审报告](MAIN_REVIEW.md)。所有隐窗均已停止。
