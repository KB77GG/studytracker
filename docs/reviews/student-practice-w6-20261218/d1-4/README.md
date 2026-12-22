> **D1.4 历史记录** · 对应交接提交 99db040e1aa3。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.4 · Mac 单节剑雅听力

2026-12-21，执行树 `/ORIGINAL_TREE/d1-4`，分支 `codex/sage-d14-listening-20261221`，基线 `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。仅本机工作区，[主审独立验收通过](MAIN_REVIEW.md)。没有提交、推送、合并、签名、打包、部署或发布。

## 学生走通的路径

在 arm64 Mac 上运行 Electron 45.8.2，听力外框 1024×700。全程隐藏且无焦点，使用 `--mute-audio`，未改系统音量。[匿名结果](evidence.json) 保留每轮进程的检查点、播放时间、提交核对及清理结果。

1. 从桌面账号登录，打开两份同材料作业中的第二份。整套、其他学生的任务不提供入口。合成卷有四节，仅第 2 节开放，第一节有图不妨碍本节。运行时生成 18 秒非静音 WAV 测试音。首次停在起点，点击播放、暂停、续播、切题。核对暂停后 400 毫秒内变化小于 60 毫秒，切题时间不回零且继续推进。
2. 输入第 11 题，选择第 13–14 题共用选项。只选一个时题卡显示已答 2/4，选两个后显示 3/4。刷新恢复答案、同一音频地址和暂停的播放位置。再次播放，点返回立即暂停。学习桌显示 3/4，另一份任务的答案和播放进度为空，主按钮继续原任务。
3. 填错第 12 题，按 4/4 确认交卷。正常提交流程仅发一次。断网流程在确认前停止本地服务，界面没有成绩或复盘，恢复服务后点“核对回执”和“重试本次交卷”。每轮独立临时 SQLite 各有一个轮次、一次作答、一份提交和一条成绩。前端回执号、任务、学生、节次、答案、音频地址里的版本与数据库一致。服务端得分 3/4，75%，错题为第 12 题。
4. 从错题筛选打开“找同义替换”，在题干点选 catch，在本节原文点选 Board，点“对照解析”，核对自主判断提示和解析。未添加人工审定关系。重选、关闭、返回学习桌，从“已完成任务”再次打开同一回执，答案控件只读，没有重做、交卷、生词或收藏入口。
5. D1.3 阅读断网回归继续实测双任务、刷新、重试、1/2 成绩、两条证据的理解和译文、只读回看。保留单实例、关窗重开、冷启动断网、重登、非名单学生拒绝、退出清理和越界请求拦截。驱动通过实际页面控件、Electron 输入和刷新操作，未注入作答或成绩状态。

## 实施与边界

- `services/desktop_paper.py` 从单篇阅读抽出任务门禁、页面上下文、严格的提交字段和回执逻辑。两科继续走原判分视图与原子轮次服务。听力在取得写锁后复查任务，拒绝自报成绩、重做、错节、冒用归属与额外参数。首页和读题不补网页凭据，GET 由 SQL 监听断言零写入。
- 仅在桌面专属回环源允许 `/practice/desktop/listening/<任务>/<卷号>/<节>` GET、其下 `submit` POST、`submission` GET（可选唯一 round_id）及 `audio/<材料版本>` GET / HEAD。Electron 分别限制主页面、XHR 和媒体，保留逐页脚本随机数。每次重查活跃学生、准入、归属、布置来源、日期、状态、科目和原始章节整数。媒体支持单段 Range，文件名来自指定节并检查目录、类型和符号链接。只在计算原材料版本后改写输出 URL，未开放原静态目录。撤权后新请求被拒。
- 首次作答沿用脱敏题面与 2D，回执版本一致才开放同节原文与 2E.1 同义替换。变更或缺失材料时，仍有权限且在复盘期内的本人可查看原成绩和回执号，无新版复盘及音频。未完成任务缺音频或本节依赖图片时不开放。空的对象存储根地址占位符会清除。未加图片服务、精听时间轴或精听准确率。
- 仅在桌面渲染前适配经过唯一性检查的 Jinja 源片段。普通听力与阅读模板、`app.py` 和旧计数测试均与 D1.3 完全相同。上游改动片段须同步复核适配。已处理空返回参数、没有重做按钮、离线保存时重复请求书签图标等问题。桌面计数通过额外参数启用，保留旧网页行为。
- 运行器只从本树导出产品代码和界面资源，临时借用 5 个核对摘要的 PWA 界面文件。听力判分器启动时需要勘误索引，隐窗临时树仅为无关卷号生成满足格式的占位行，未覆盖合成卷，未改判分器。账号、题面、音频和数据库均为合成。使用临时 HOME、独立 Electron 资料和随机回环端口。未访问个人浏览器、局域网或生产服务。

## 本机复跑

在本树根目录用 Bash 执行。只借日用虚拟环境和只读依赖源。先离线编译再串行跑隐窗，运行期间保持源码不变。`--online` 仅表示交卷时本机服务保持运行。

```bash
set -euo pipefail
D=docs/reviews/student-practice-w6-20261218/d1-4
B=/ORIGINAL_TREE/d1-3
V=/ORIGINAL_TREE/daily/.venv/bin
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
"$V/python" -IB "$D/manifest.py"
if [ ! -e desktop/node_modules ]; then cp -R "$B/desktop/node_modules" desktop/; fi
bash "$D/backend.sh"
bash "$D/node.sh"
bash "$D/run.sh"
bash "$D/run.sh" --online
bash "$D/run.sh" --reading
bash "$D/run.sh"
"$V/ruff" check --no-cache "$D" api/{desktop_listening,practice_desktop,desktop_reading,study_desk}.py services/{desktop_paper,desktop_listening,desktop_listening_template,desktop_reading_template,practice_rounds,practice_feedback}.py tests/{test_practice_desktop_listening_app,desktop_listening_fixture}.py
"$V/ruff" format --check --no-cache "$D" api/{desktop_listening,practice_desktop,desktop_reading}.py services/{desktop_paper,desktop_listening,desktop_listening_template,desktop_reading_template}.py tests/{test_practice_desktop_listening_app,desktop_listening_fixture}.py
for f in "$D"/*.sh; do bash -n "$f"; done
for f in "$D"/*.cjs desktop/test/policy.test.cjs static/js/{desk,desk_v2,desktop_listening,practice_account,practice_delivery,paper,listening_v2}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
for f in templates/{listening,reading}/test_practice.html tests/{test_practice_listening_v2.js,test_practice_desktop_reading_app.py} app.py; do cmp "$f" "$B/$f"; done
git diff --check
"$V/python" -IB "$D/manifest.py"
```

| 组别 | 本树结果 |
| --- | --- |
| 后端专项 | 202 项，197 通过、5 预留。桌面听力 14 项含部分得分与网页对照、错配、转派、撤权、缺失或变更材料、错误范围、图题及重发。网络调用 0 |
| 渠道 | 网页、PWA 及模拟小程序 13 个状态 × 4 类账号 × 4 次读取，共 208 次，基准 675e9426 |
| Node | v25.6.1，网页 262/262，桌面 9/9，离线重编译通过 |
| Mac 隐窗 | 三轮听力、一轮阅读通过，均 D14_PASS 和 D14_CLEAN_EXIT。无其他端口连接、非回环尝试、微信调用、扫码行、下载和残留进程 |
| 静态检查 | Ruff、Bash、JS、模板及旧测试比对、Git 差异检查通过 |

[继承基线](inherited.json) 固定 D1.3 的 110 份输入和临时 UI 资源摘要。[增量](delta.json) 比对这些输入及继承清单，排除两份生成索引。[全部路径](files.json) 含用途、状态和摘要，仅自身除外。主审已加入 MAIN_REVIEW.md。更新记录时先核对路径，再执行 `"$V/python" -IB "$D/manifest.py" --write`，再无参数复验。

**限制与下一步**　运行期可恢复本地草稿，完全退出会清空临时资料。合成测试音只能验证播放器行为，未验真实内容、可见窗口、Windows、iPad 或发布环境。暂停、最低版本、扫码两项与双名单五项仍未启用。未更改模型、生产库、前后端部署或小程序上传、提审、发布状态。主审已独立通过 D0 和 2G 大回归、七轮 Mac 隐窗及四项额外对照，见[主审报告](MAIN_REVIEW.md)。
