> **D1.3 历史记录** · 对应交接提交 24cb33f297ce。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.3 · Mac 单篇剑雅阅读与精读

2026-12-21 在本机 arm64 Mac 完成自验。独立树 `/ORIGINAL_TREE/d1-3`，分支 `codex/sage-d13-reading-20261221`，基线 `a7c7c85cb1694abe76dfc997925aad37da07b1cd`，无上游。仅本地文件，未提交、推送、合并、打包、部署或发布。执行阶段对日用、D1.2 和 PWA 三树只读。主审已独立复核并在日用交接补充索引。

## 学生实际走通的流程

1. 用桌面专属登录进入本人的学习桌。合成账号只在桌面名单，另一个只在 PWA 名单的账号被拒绝。两份可做任务分配了同一篇阅读，整套任务无入口。
2. 在第二份任务填写第 3 题，刷新后原答仍在。回桌打开第一份，确认没有串入草稿。首页的“继续阅读”准确返回第二份。填写第 4 题，点击交卷，再确认已答 2/2。
3. 两轮正常交卷，另两轮在确认前停掉临时服务，待服务恢复，点击“核对回执”和“重试本次交卷”。四轮均显示答对 1/2、错题 1 和本轮回执。每轮独立临时库只有一份提交、一次尝试、一个本人轮次和一条成绩，正确率 50%，错题为第 4 题。数据库核对包括界面点开的任务、篇次、本人、所填答案、完成状态、分数、材料版本和界面回执号。
4. 筛选错题，核对本人答案和正确答案，点“精读”。在对应原句写下理解，切换第二条证据句，再切回确认理解仍在。点“核对理解”，核对译文、答案和解析。在 1024×700 内容区实际测量原句和译文边界，两者都在滚动区内。长内容仍可滚动。关闭后从桌面完成行“答对 1/2 · 精读复盘”重开同一回执，再次打开精读并返回。完成行不可修改、重交或重做。首页接着指向另一份未完任务。

[匿名结果](evidence.json) 分别保留两条流程的原始状态摘要，同一流程的第二轮逐项相同。题面和账号均为临时合成，驱动只操作真实界面及观察状态。作答使用 Electron 的 `insertText`，没有填充业务状态、伪造响应或模拟判分。精读理解随当次交互保留，未接入另一套 Reading Study 写入。刷新恢复依赖同一临时分区，退出整个测试进程后不保留资料。

## 接线和限制

- 沿用默认关闭的桌面入口、回环源与独立名单。`api/desktop_reading.py` 挂在 `practice_desktop` 蓝图。每次读题、查回执或交卷均核对桌面渠道、有效学生、归属、分配来源、日期、状态、科目、卷号及单篇范围。已完成任务仅回看仍可复盘的本人最近一次。首页只给出必要标识和成绩，`app.py` 相比 D1.2 只增加一个任务实参。首页、读题、回执查询均检查 SQL 零写入，未发放网页任务凭据。
- Electron 仅增加 `/practice/desktop/reading/<task_id>/<test_id>/<passage>` 的主页面 GET、其下 `/submission` 的 GET 和 `/submit` 的 POST。仅查询回执允许一个可选的 `round_id`。窗口保留原五项只读数据请求，目录与其他业务页面仍被阻断。服务端沿用 D1.2 只读投影，含原目录摘要接口，未将目录开放给窗口。拒绝外部导航、下载、弹窗和设备权限。脚本仅用同源、登录页固定摘要或单次阅读响应随机数，未放宽内联脚本。
- 任务页只下发指定篇的脱敏题面。交卷严格限定字段、题号和版本，服务器沿用现有阅读提交视图、轮次、判分、错题与成绩写入。服务端重新核验归属，不接受客户端成绩。回执按任务和轮次定位，同答重发复用原记录，异答冲突，不落入自由练习。材料变更时保留成绩，停止发放失配原文和解析。未改模型、判分规则或普通网页凭据约束。
- `services/desktop_reading_template.py` 在桌面渲染前适配原 Jinja 源，复用 2C 阅读与 2E 精读。普通模板与 D1.2 逐字节相同。适配处检查匹配次数，将来上游模板改动可能令桌面渲染中止，需复核各替换位置。桌面隐藏重做、收藏、生词、全屏和其他学习入口。精读滚动修正仅在 `data-desktop-reading` 生效。
- 修复过三个回归点。同篇第二份任务有有效草稿时优先继续它。去除旧模板函数内的桌面标记，恢复旧 Node 片段提取及默认关闭的四模板字节基线。最小窗核对理解时短句与译文一起可见。驱动会等错题筛选重绘再打开弹窗，避免点到上一帧的按钮。

## 本机复跑

在上述 D1.3 树执行。Python 3.13.3 只借日用树虚拟环境。Node v25.6.1，Electron 45.8.2，TypeScript 7.1.2。`desktop/node_modules` 为只读来源的独立副本，首次缺失时才复制。每次从当前 TS 源重新构建，忽略的 `desktop/dist` 不来自旧树。按下列顺序串行执行，不要直接导入业务应用。

```bash
set -euo pipefail
T=docs/reviews/student-practice-w6-20261218/d1-3
B=/ORIGINAL_TREE/daily/.venv/bin
OLD=/ORIGINAL_TREE/d1-2
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
"$B/python" -IB "$T/manifest.py"
cmp templates/reading/test_practice.html "$OLD/templates/reading/test_practice.html"
if [ ! -e desktop/node_modules ]; then
  cp -R "$OLD/desktop/node_modules" desktop/
fi
bash "$T/backend.sh"
bash "$T/node.sh"
(
  umask 077
  tmp=$(mktemp -d /private/tmp/spd13-npm.XXXXXXXX)
  trap 'rm -r -- "$tmp"' EXIT
  cd desktop
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$tmp" TMPDIR="$tmp" \
    npm_config_userconfig=/dev/null npm_config_cache="$tmp/npm" npm_config_update_notifier=false \
    npm_config_offline=true electron_config_cache="$tmp/electron" npm run test:mac
)
bash "$T/run.sh" --online
bash "$T/run.sh"
bash "$T/run.sh" --online
git diff --check
"$B/ruff" check --no-cache "$T" services/{practice_feedback,practice_rounds,desktop_reading_template}.py api/{desktop_reading,practice_desktop,study_desk}.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app}.py
"$B/ruff" format --no-cache --check "$T" api/{desktop_reading,practice_desktop}.py services/desktop_reading_template.py tests/{desktop_reading_fixture,test_practice_desktop_reading_app}.py
for f in "$T"/*.sh; do bash -n "$f"; done
node --check "$T/driver.cjs"
"$B/python" -IB "$T/manifest.py"
```

| 运行 | 结果 |
|---|---|
| `backend.sh` | 180 项，175 通过、5 项按计划跳过、0 失败。含新增 8 项桌面阅读测试、D1.2 只读、同篇双任务、撤权与转派、变更版本、网页同分对照、原 `test_default_off_four_templates_are_byte_identical_to_plan_baseline` |
| 2H 渠道对照，在 `backend.sh` 内运行 | 对照本地 `675e9426` 与当前工作区，13 个配置、4 类账号、网页与 PWA 检查及 208 次模拟小程序读取，外呼 0 |
| `node.sh` | 网页 189/189，含 redo、mock review、question type readonly，桌面 8/8，TS 编译通过 |
| `test:mac` 与 `run.sh` | 上述四轮均 `D13_PASS`、`D13_CLEAN_EXIT`。单实例、关窗重开、退出、冷启动断网、未授权拒绝、隐藏无焦点继续通过。未发现其他端口连接、非回环外呼、微信调用、二维码、模考、生词写入、下载或残留进程 |
| 静态检查 | 模板比对、Git 差异检查、Ruff、Bash 和 Node 语法检查通过 |

`--online` 仅表示交卷时本机服务继续运行。`candidate.py` 核对 PWA 树和运行器摘要，从当前 D1.3 工作区含未跟踪文件导出应用代码、模板和静态界面资源，加临时按摘要读取的 5 个 PWA 界面资源，共 446 个文件。工作区摘要见证据。隔离子进程使用随机 `127.0.0.1` 端口、独立临时 HOME、客户端资料和 SQLite，退出清理。`check.py` 用只读连接核验结果。`driver.cjs` 运行真实隐藏窗口，不访问个人浏览器。勿在同一时间运行两个隐窗验收。

## 交接与未验证范围

[预置基线](inherited.json) 保留 104 个继承文件和 5 个临时资源的摘要。[增量](delta.json) 对比预置文件及预置清单本身，排除两个生成索引，`before` 为空表示本轮新增。[全部路径](files.json) 收录工作区有变化的每个路径、用途、Git 状态和内容摘要，仅自身除外。`manifest.py` 默认只校验，同时复核 D1.2 的原始清单和所列文件。若主审补写报告，在人工核对新增路径后可用 `"$B/python" -IB "$T/manifest.py" --write` 刷新两份索引，再运行无参数校验。

本轮仅验证合成的第二篇文字填空及两句证据，未验证真实题库、所有题型、复杂媒体、多平台或发布环境。扫码、暂停、最低版本及名单扩展共五条旧规格继续关闭，具体用例见匿名结果。执行对话未运行大回归。主对话已独立通过 D0、2G 和实机复验，见[主审报告](MAIN_REVIEW.md)。无本轮实施阻塞。没有生产数据库操作，未部署后端、前端或外部服务，未上传、提审或发布小程序。
