# StudyTracker — Codex 跨账号 / 跨电脑开发交接

## 2027-01-01 · 桌面应用正式环境验收准备

- 网页已部署到 `47fd513d`。本分支只调整 Mac 安装包。试用版和正式环境版均在打包后对辅助应用、框架和主应用做本机临时签名，并进行严格校验。Finder 拖动说明已在安装卷实窗核实。
- 两个平台的正式环境构建使用同一服务地址，解包后应用文件一致。Mac 本机安装打开，在服务尚未开放时显示中文提示。Windows 仍待实机验收。
- 本地临时签名不能代替 Developer ID 和公证。安装包只供本机验收。桌面服务未切换，配置、安装包及操作材料未纳入仓库。

## 2027-01-01 · 桌面试用上线前复核

- 开发分支 `codex/sage-mac-accounts-20270101` 的产品基线为 `115fbaf9`，上次 CI 的 7 项必过检查通过，静态检查仍有提示。主线与线上应用均为 `a02c31f4`，学生网页版已支持改密。桌面版尚未部署或开放。
- 桌面试用包沿用现有界面。此前在隔离环境核过改密、三科续答、交卷和各端成绩。Mac 安装包仅供本机验证，Windows 安装留待负责人安排实机验收。
- 主站已有成功续期记录。桌面域名独立提供 HTTPS，签发及续期演练通过。只读复核确认使用 webroot，续期后先校验 nginx 配置再重载。主站登录页返回 200，桌面根路径及 `/practice/desktop/` 均返回预期的 503。详见 [证书检查](cert_expiry_alert.md)。
- 本次先备份服务器环境文件，再更新课堂配置。未重启服务。用 `115fbaf9` 的 `scripts/check_practice_release.py` 对照线上版本重跑常规检查，课堂设置通过。仍有一项家长历史反馈可见性问题，没有标为“无法确认”的项目，另有一项配置提醒已单独报告。临时检查文件已清理。
- 下一步等负责人逐条确认历史关联，再按授权复核。切换前另查空闲窗口和实际首次登录。保持维护页，继续关闭桌面入口。未改生产库、家长绑定或小程序，未发布安装包。

## 2026-12-30 15:00 · 第三版第三天，本机验收及开发分支送检

- 工作树 `/Users/zhouxin/Desktop/sage-path-mac-trial-20261230`，`codex/sage-mac-trial-20261230` 从 197fee3c 接续，已有第二天 10 M、3 ??。本轮合计 70 M、3 ??，产品及测试已提交至 00e152a9，余两份交接随本条提交。日用树、旧审阅树和计划分支未动，日用树路径与 8 M、2727 ?? 见下一条，状态及摘要复核一致。独立树的稀疏检出已补入仓内配置模板、测试运行器、历史手册、小程序页面源码及邀请页，仅供本地检查。
- 试用版支持编辑菜单、断网后核对回执、页面异常时恢复已保存的草稿及 Windows 安装。专属地址默认关闭，单独配置一个学生账号，普通站点保持独立。修复损坏试卷阻断作业列表、精听首答、跨设备及关页重开时的草稿、专项判分顺序、家长反馈和检查遗漏。上线手册基线 2263d2c6，RELEASE 须使用审阅通过的最新远端完整提交号。
- `(cd desktop && ./node_modules/.bin/tsc -p tsconfig.json && node --test test/*.test.cjs)` 66 项，`node --test --test-concurrency=4 tests/test_*.js` 1263 项，`shasum -a 256 -c desktop/lab/export.sha256` 315 项通过。临时依赖链接已移除。以下 P、T 同下一条，`K=$T/verify`，`TMPDIR=$K/tmp`，`PRE=docs/reviews/practice-web-batch1-20261126/run_tests.py`。
- `$P -B -m unittest tests.test_ci_runs_every_test tests.test_desktop_{accounts,compat,gallery,listening_gallery,polish,reading_gallery,records,word_gallery}` 35 项，`$P -B -m unittest tests.test_release_steps tests.test_check_practice_release` 31 项，`$P -B -W ignore -m unittest tests.test_parent_ownership tests.test_question_type_drafts tests.test_mock_exam_arrivals` 53 项通过。第七轮预检、家长和截止时判分的独立反例 9 项及 `$P -B "$K/browser.py"` 的听读跨页、跨设备四种情况通过。
- `$P -IB "$PRE" tests.test_practice_channel_isolation_app tests.test_practice_cross_device_rounds_app tests.test_practice_cross_channel_app` 45 项，`$P -IB "$PRE" tests.test_practice_{pwa1,standalone_scope,toefl_return,desktop_listening,desktop_reading,desktop_readonly,desktop_words}_app tests.test_pwa2g_isolation_app` 相关 78 项通过。临时配置和 SQLite，无生产访问。
- 设置 `NODE_PATH=$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules PRACTICE_BROWSER_CHANNEL=chrome PRACTICE_REQUIRE_BROWSER=1`。`$P -IB "$PRE" tests.test_practice_c1_legacy_contract_app tests.test_practice_c1_teacher_web_render_app` 49 项通过。`$P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py browser --only "$ids" --out "$fresh"` 每组用新输出，F0,F1,F2,F3,F4,F5,F6,L1,L2,L3、I、L4,L5,L6、S 各 19、19、12、14 项通过，清理正常。首轮源码并发变化且 S3 选择题等待超时连带 S9 未通过，S3 单测与源码稳定后原四组全部通过，未改断言。
- `A=$K/staff.WPyxR2gW`，在开发树执行 `env -i PATH=/usr/bin:/bin HOME="$A" TMPDIR="$A" QA_CLICK=1 "$P" -IB "$A/launch.py"`。临时账号经桌面交卷、重发、查回执，学生和教师成绩与数据库一致，阅读与听力各只计一次。回环及模拟代理 4 项、教师网页离线点击 2 科通过。未用正式账号。
- 新包 `$HOME/Desktop/Sage-Path-Mac-Trial-arm64-20261230-v4.dmg` SHA-256 `ec140005411d109f5810a82db540b7e92c1287e097bdbad0d3b204730a9c5b6f`，本机临时签名，按下条 Mac 命令构建，挂载、布局、签名及解包比对通过。使用其中编译代码和本次服务导出集，按下条实窗命令改用 `A=$K/desktopqa`，传入开发树变量 D，参数 `run.py final reading drop` 和 `final listening lost`，模拟进程退出事件后真实重载恢复、断线、交卷及复盘通过。未强杀进程或操作系统剪贴板。
- 保留所有旧包及已安装应用。Windows 原包摘要未变，等负责人另行联系实机测试。两端安装包仅本机，Mac 仍指向原临时服务，未替换其后端。Intel Mac、非开发者七步、真实代理和服务器只读检查待验。未合并 main、部署前后端、修改生产库、开开关、上传小程序或外发安装包。下一步核对同名远端与本次 GitHub Actions，未通过前不冻结候选。
- 15:06 · 第二、三天已推至 841b9e3f，首次 [CI](https://github.com/KB77GG/studytracker/actions/runs/52699313662) 的桌面主进程、前端和作业页均通过。模考页面检查仍要求旧脚本地址，已在 f229bf90 单独更新 `tests/test_exam_integrity_e2e.py`，保持已审阅的页面摘要、逐字比较和防作弊规则。开发树仅余这两份交接，随修正一起推送。候选版本取 `git rev-parse HEAD`，须与 `git ls-remote origin refs/heads/codex/sage-mac-trial-20261230` 和本次推送的 CI 核对，上一轮运行不代表最新提交。
- `$P -B -W ignore -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes` 修正前 5 处断言失败，修正后 117 项通过。`node --test tests/test_practice_script_versions.js` 13 项通过。上述浏览器命令单独 `--only S3` 再跑三次均通过，未再出现选择框超时。

## 2026-12-30 14:33 · 第三版第二天，断网恢复与 Windows 试用包

- `/Users/zhouxin/Desktop/sage-path-mac-trial-20261230` 的 `codex/sage-mac-trial-20261230` 从 774fdc5b（已有 8 M、1 ??）提交并推送了上条登录样式与安装引导，`git ls-remote origin` 核实 HEAD 与远端均为 `197fee3c`。main 仍为 2263d2c6，计划分支只读 608f9146。[该次 CI](https://github.com/KB77GG/studytracker/actions/runs/52693385195) 的 pages-and-tasks 和 test 失败，原因待查。日用树 `/Users/zhouxin/Desktop/studytracker` 仍为 main@6ded77d2，落后 280，8 M、2727 ??，状态和 8 个文件摘要一致，未写入。
- 第二天从干净的 197fee3c 继续，仅本机 10 M、3 ??。修改 `desktop/src/main/{session,secure}.ts` 使作业请求断线或 5xx 时留在原页，先核对回执，再按需重试同次交卷。主页面无法加载仍有中文提示。修改同目录 `{exam,exam-journal,index}.ts` 兼容 Windows 文件检查及最后窗口退出，保留考试限制。另改 `desktop/test/{connect,exam-journal}.test.cjs`、`desktop/package-mac.mjs` 和两份交接。新增未跟踪 `desktop/{package-app.mjs,package-windows.mjs,install-windows.nsi}` 负责共用打包、Windows x64 打包和中文安装卸载。
- `(cd desktop && ./node_modules/.bin/tsc -p tsconfig.json && node --test test/*.test.cjs)` 60/60，`node --test tests/test_{practice_paper_delivery,practice_resume,desktop_accounts,practice_shell,desktop_polish,listening_draft_restore,exam_guard,simulation_audio}.js` 157/157，`git diff --check` 通过。依赖取自 `NM=$HOME/.codex/worktrees/sage-claude-review-20261222/studytracker/desktop/node_modules`，临时链接已移除。
- 私有验收记录 `T=$HOME/.local/share/studytracker/sage-mac-trial-20261230`，`A=$T/day2/macqa`，P 如下文。以 `cd "$A" && env -i HOME="$A/home" TMPDIR="$A/tmp" CFFIXED_USER_HOME="$A/home" PATH=/usr/bin:/bin A="$A" T="$T" EL="$NM/electron/dist/Electron.app/Contents/MacOS/Electron" "$P" -IB run.py verified reading drop` 为例。197fee3c 用 old reading badgateway 复现换页。最终编译代码在 Mac 隐藏静音 Electron 实窗（未打包、开启沙箱、HTTPS 回环）下 reading/listening 各跑 drop、badgateway、marked、timeoutpost、lost，10/10 保留答案，交卷回执和成绩一致，均只计一次并能看错题。每次均为独立合成库。
- Windows 首次打包后按单次授权另用同环境 `"$P" -IB original.py` 只读核对一节原配听力。播放、前后定位、十题保存、交卷与错题回看通过。用合成输入验证流程，非成绩评估。临时素材和试用库已清理，未入仓或打包，勿擅自重跑。
- 在 desktop 复用本机 Mac 构建参数及公开回环证书，两个 OUT 各用新目录。`node package-mac.mjs "$ZIPDIR" "$OUT" arm64 trial "$ORIGIN" "$CA"`，`NSISDIR="$NSISDIR" MAKENSIS="$MK" node package-windows.mjs "$DL" "$OUT" trial "$ORIGIN" "$CA"`。临时校验 Electron 45.8.2 x64、NSIS 3.13 和 7-Zip 26.06_1，来源文件摘要在 `$T/day2/downloads.sha256`，已移除临时下载、工具和展开副本，未系统安装。
- 桌面文件 `Sage-Path-Trial-Setup-x64-20261230.exe` SHA-256 `0b0b71d7c495846957ccddc0ade8056108db61038ed1f6543abffab4c0886430`。在 Windows 输出目录用 `"$SEVEN" x -y -oexpanded Sage-Path-Trial-Setup-x64.exe`、`"$NM/.bin/asar" extract expanded/resources/app.asar checked-asar`、`"$P" -IB "$T/day2/win/check.py"`，73 个应用文件均匹配，卸载清单及 11 项 ASAR 内容通过，未含账号或试题录音。仅验包，未签名、未实机安装。
- 桌面文件 `Sage-Path-Mac-Trial-arm64-20261230-v3.dmg` SHA-256 `5836515e2de2afdfe7b60142c50cc761f765e6aeb7412baeec1fc65c75752234`。本机临时签名，`hdiutil verify "$MAC"`、只读挂载与布局、复制后 `codesign --verify --deep --strict "$APP"` 通过。未替换已安装版本。两包仅连各自电脑的回环服务，Mac 原试用服务 12 月 30 日 17:41 到期，Windows 无配套服务时不能登录。
- 下一步在 Windows x64 实机验证安装、中文断连提示、退出、重装与卸载，再请非开发者在 Mac 走七步并核对教师端。对外发包另获批准。第二天改动未提交或推送。未合并 main，未部署前后端、改生产库、开开关、变更域名、上传小程序或外发。

## 2026-12-30 14:15 · Mac 登录页与安装引导

- `$HOME/Desktop/sage-path-mac-trial-20261230`，`codex/sage-mac-trial-20261230@774fdc5b` 跟踪同名远端。原有两份未提交交接，本轮均续写。日用树及下文旧树未改，日用状态和 8 份修改摘要复核一致。
- 未提交修改 `static/css/desktop_login.css` 及 `desktop/lab/{export.sha256,runtime_inputs.py}`，说明放大至 17–18px、增强对比度，更新导出校验。仅同步至本机临时试用服务的登录样式，未改答题或共享网页。本机原应用可重新进入登录页查看，原阅读仍为一份成绩。
- 未提交修改 `desktop/package-mac.mjs`、`desktop/src/main/window.ts`、`desktop/test/connect.test.cjs`，新增未跟踪 `desktop/mac-install.m`，构建时绘制分步说明与拖动箭头。仅从应用程序启动的安装副本显示 8 秒标题提示，不监控 Finder 拷贝。
- 在 desktop 下执行 `./node_modules/.bin/tsc -p tsconfig.json && node --test test/*.test.cjs` 54 项通过，临时依赖链接已移除。根目录 `shasum -a 256 -c desktop/lab/export.sha256` 315 项匹配，`$P -IB tests/test_desktop_gallery.py`、`$P -IB tests/test_desktop_polish.py`、`node --test tests/test_desktop_polish.js` 共 15 项通过，P 为日用树 .venv/bin/python。
- 按下文试用参数另打本机临时签名包 `$HOME/Desktop/Sage-Path-Mac-Trial-arm64-20261230-v2.dmg`，SHA-256 为 `f7eda50d7eb09b704855682abb43ea79016d8aa1927990661565155f5ef01cff`。hdiutil verify、只读挂载、复核 Finder 图标和背景别名、复制后 codesign --verify --deep --strict 通过。三档浏览器尺寸及同代码隐藏实窗登录无溢出。原包、原挂载卷与已安装版本保留。
- 后续用访达实看新版安装盘并确认从应用程序启动时的标题，未自动替换旧应用。验收图和布局复核脚本在 `$HOME/.local/share/studytracker/sage-mac-trial-20261230/ui-qa`。本次仅本机，未提交、推送、合并、上线、改生产库、调整开关、上传小程序或外发。

## 2026-12-30 14:03 · Mac 本机试用回执

- `$HOME/Desktop/sage-path-mac-trial-20261230` 位于 `codex/sage-mac-trial-20261230@774fdc5b`，本地跟踪引用一致。核对 `git status --short --branch -uall` 和 `git log -5 --oneline`，开始干净，本轮仅本机修改两份交接。下方所列日用树状态及 8 个修改文件摘要未变，未动其他树。
- 负责人反馈已做完。`codesign --verify --deep --strict "/Applications/Sage Path Trial.app"` 通过。仅查手动试用合成库，未用自动验收库。作业已完成，完成率 100%，交卷记录与阅读成绩各一条，均为 1/2，错题编号一致，未发现重复计分。
- 到期自动清理前可用 `sqlite3 -readonly "$HOME/.local/share/studytracker/sage-mac-trial-20261230/server/manual/w6-d0-env-lab/data/app.sqlite" "SELECT t.status,a.correct_count,a.total_count,r.correct_count,r.total_count,r.attempt_count,a.attempt_number,r.completion_rate,r.wrong_numbers_json=a.wrong_numbers_json FROM task t JOIN practice_submission_attempt a ON a.task_id=t.id JOIN reading_test_submission r ON r.task_id=t.id;"` 复核。实查用同等 SQL 和 Python SQLite mode=ro，结果 `done|1|2|1|2|1|1|100.0|1`。
- GitHub Actions `52688692377` 结束，`pages-and-tasks` 和 `test` 失败，另有提示性 lint。仅查运行及步骤结论，未定位本轮失败原因。未验证老师后台或本人重登续答及错题界面的实际体验。先收集卡点，按第三版后续顺序推进。此次未改产品、提交、推送、部署、改库、开关或上传小程序。

## 2026-12-30 · Mac 本机安装试用

- 只读计划 `origin/claude/sweet-galileo-0v54zd@608f9146` 第三版第四节 1、2。工作树 `$HOME/Desktop/sage-path-mac-trial-20261230`，新分支 `codex/sage-mac-trial-20261230`。从干净的 `8da902b2` 合入 `origin/main@2263d2c6` 得到 `bf3caf62`，合并前后文件树相同。未合并计划分支。
- 应用提交 `db583437` 含桌面入口、分区、Mac 打包与测试，共 9 个文件。提交后工作树干净，随后仅两份交接。用 `git status --short --branch -uall`、`git log -5 --oneline` 及 `git ls-remote origin refs/heads/codex/sage-mac-trial-20261230` 核对交接提交、上游与远端。
- 只读树均在 `$HOME/Desktop`。日用 `studytracker` 仍为 `main@6ded77d2`，落后 280，原有 8 修改、2727 未跟踪，状态清单与 8 个修改文件哈希未变。审阅 `sage-path-d546-review-20261230` 为 `codex/sage-d546-review@8da902b2`，干净。冻结 `sage-path-deskpriority-20261230` 为 `codex/sage-deskpriority-20261230@c360474d`，48 修改、441 未跟踪，未动。
- 保留原界面和实验入口。安装版在构建时固定目标。试用仅连本机 HTTPS，正式目标仅验了固定地址与系统信任的代码路径。冷启动清登录状态，保留分账号草稿。未改网站或小程序。登录页旧草稿说明待第 8 项处理。
- 在 `desktop/` 复用锁文件对应的本机依赖，执行 `./node_modules/.bin/tsc -p tsconfig.json && node --test test/*.test.cjs`，53/53 通过。临时依赖链接已移除。未改共享网页代码，未跑浏览器四组。
- 在 `desktop/` 用本机已核验的 Electron ZIP 和独立合成服务执行 `node package-mac.mjs "$ZIPDIR" "$OUT" arm64 trial "$ORIGIN" "$CA"`，参数依次为原始包目录、新目录、本机 HTTPS 来源及临时公开 CA 文件。仅对本机试用副本做 ad hoc 签名，保留原协议版本和随应用复制的许可文件。
- 本机 `DMG="$HOME/Desktop/Sage-Path-Mac-Trial-arm64-20261230.dmg"`。执行 `hdiutil verify "$DMG"`，只读挂载并用 ditto 复制后 `codesign --verify --deep --strict "$APP"` 通过。SHA-256 为 `1f86adff9f40164deeed7a1bacda78fb6457fbd5a992bdc10cc7590d29e35a1c`。服务、测试库与安装包均不入库。
- 本机独立隐藏静音验收副本与映像的 dist 逐文件一致。真实 Electron 沙箱下三次冷启动，甲保存、乙同篇空白、甲重登续答、交卷和错题均通过，页面与临时库同为 1/2、仅一份回执。额外空白用户目录启动通过。个人试用另用空白库，一名合成学生、一篇两题阅读。
- 仅推送独立开发分支。未合入 main、部署、改生产库、开正式开关、上传小程序、正式签名、公证或分发。未验访达手动安装、正式连接、教师后台、Intel 或 Windows。下一步先收集负责人双击安装、登录和交卷结果，卡住先修该处，通过后再按第三版推进断网保护及 Windows。历史审阅记录如下。

## 2026-12-30 · Sage Path 桌面全项目跨机审阅（截至 D5.46）

**请先读[全项目审阅说明](reviews/student-practice-w6-20261218/SAGE_PATH_REVIEW.md)**。仅供审阅，开发已停在 D5.46。下方历次任务书、分支和设备状态为历史记录。

- 仓库 `KB77GG/studytracker` 的独立分支 `codex/sage-d546-review`。本机路径均用 `$HOME` 代替账户目录。审阅树 `$HOME/Desktop/sage-path-d546-review-20261230` 从 `c360474d888711db954886575cf3cb9e9f9e2d0d` 创建，使用稀疏检出。完整 Git 树含 W0–W5 共享基础、W6 早期实现和后续改动。实现快照 `e41c131387dba8919d856c3af0e03c9b6c08d0a7`（46 修改、441 新增）提交后工作树干净。本交接提交仅增加说明与索引、更新两份交接。以 `git rev-parse HEAD` 和远端引用核实最终版本。
- 来源树 `$HOME/Desktop/sage-path-deskpriority-20261230` 在 `codex/sage-deskpriority-20261230@c360474d`，无上游，沿用冻结时 48 修改、441 未跟踪。487 件见[分支文件清单](reviews/student-practice-w6-20261218/SAGE_PATH_REVIEW.sha256)，另两件为来源树本机交接。日用树 `$HOME/Desktop/studytracker` 在 `main@6ded77d2`，落后当时本机 `origin/main@2263d2c6` 280 个提交，原有 8 修改、2727 未跟踪。本轮日用树只记本地交接，未纳入此分支。未改来源树或其他阶段工作树。
- 复核来源清单 489/489，核对提交的 487 项路径、内容和可执行位。可在完整检出根目录运行 `git diff --shortstat c360474d e41c1313`、`shasum -a 256 -c docs/reviews/student-practice-w6-20261218/SAGE_PATH_REVIEW.sha256`、`shasum -a 256 -c desktop/lab/export.sha256`。后者 315 项逐一匹配。执行 `git diff --check c360474d e41c1313` 仅报告两份字体 OFL 原文第 21 行已有的行尾空格，为保持原文件和校验值保留。未重跑产品测试。
- 发布状态以 `git ls-remote origin refs/heads/codex/sage-d546-review refs/heads/main` 为准。授权范围仅为独立审阅分支。没有合并、部署后端或网页、操作数据库、改动外部服务或上传、提审、发布小程序。历史网页精听修复另见 `2263d2c6`，未复验线上。未开放正式扫码、模考、换卷或学生使用。
- 下一步按全项目审阅说明分模块只读核对。请区分真实入口和合成宿主，优先核对退出、在考优先、成绩与重复结算、跨账号和跨端隔离。真实学生会话、教材授权、安装与分发条件仍待验证。

## 2026-12-26 — 第六轮复审补修完成，请 Codex 第七轮复审（Claude 云端会话，已推送开发分支）

- **从[第七轮审阅说明](reviews/web-practice-release-20261224/REVIEW_GUIDE.md)开始。** 依据是 `codex/sage-review-6-20261226@c1865c10`，那条分支只放材料，没有合并。
- **线上仍是 `main@f1160de9`。** Codex 在服务器上确认过：两张模考新表在，两份备份在，原来启用的考试已经恢复。
- **上线顺序**，两批都要负责人另行批准：
  1. `claude/web-save-fix-20261226@c49fb3a9`：W1、W2，加上负责人同意一起修的两处账号绑定核对。从线上版本分出，可以单独上线，步骤见[说明](reviews/web-save-fix-20261226/README.md)。上线当天要按第 7 步核对老师名单。
  2. 本分支，即第二批，基线已经换成 `c49fb3a9`，步骤见[手册](reviews/web-practice-release-20261224/README.md)。第六轮的结论是暂缓，复审通过以前不上线。
- **本分支这一轮** `2f389aa2..dbfb0974`，每项单独提交，和问题的对应见审阅说明：
  - 合入 W1、W2 和两处账号绑定核对，桌面模考用同一条保存规则；
  - 上线前检查看不出来的一律不放行，同名学生的作业要先确认归属；
  - 家长只看得到能确认是自己孩子的记录，周报一份作业只算一次；
  - 录音的最后一句要有自己的时间，作废重复场次把写忙期间的修改也算上，停用考试不再打断桌面端正在做的一科；
  - 改过的脚本和样式带版本号，退回手册补全。
- **录音清单规则改了。** 12-26 以前生成的 `data/listening_recordings.json` 考试不再采用，要在存有原件的电脑上重新生成，做法见[题库导入手册](IMPORT_PIPELINES.md)。
- **验证**（代码到 `dbfb0974`）：GitHub CI 运行 `51926555680`、第一条分支的 `51926418010`，除仅提示的 `lint` 外全部通过；第六轮的脚本全部符合预期；Python 3.10 上的 CI 步骤只有沙箱环境的报错；新旧对照 63 项、便携回归、Electron 20 个场景、Chromium 和 Chrome 84 都通过；第二批手册在模拟服务器上走完上线和退回。明细见审阅说明。
- **没有验证**：生产服务器和生产库，Mac 上的新代码，旧 iPad 真机，真实微信，真实录音。
- **开放桌面端以前还要改一处**：没有交、又不要求监考的网页模考，会把学生留在桌面端的考试页，见审阅说明。
- **等负责人决定**：学生用什么登录网页，定下来第二批才能上线。另外四件见审阅说明。还有范围以外的发现，已在会话里单独告诉负责人，没有写进公开文档。
- **下一步**：Codex 先审保存修复分支，再审本分支；在 Mac 上复跑 Electron，加上新场景 `stopped`，并点验原生全屏的红色按钮。
- 没有合并或推送 main，没有部署，没有动生产库，没有上传小程序，没有打开任何开关。

## 2026-12-26 — 第一批已上线，合回开发分支，重新请 Codex 审阅（Claude 云端会话，已推送开发分支）

- **审阅从[审阅说明](reviews/web-practice-release-20261224/REVIEW_GUIDE.md)开始。** 负责人要 Codex 审阅开发现状，下面 12-24 那条里“不再做第六轮复审”作废，“第一批等待上线”也已过时。
- **线上是 `main@f1160de9`**，北京时间 12-26 10:05 部署成功。内容是第一批网页模考修复（与 `45a0571d` 相同，上线时换了提交号），加上 `7fa61cbf` 微信接口的报错处理、`f1160de9` 升级时保护草稿和停考后不能开新的一科。
- **上线时没有记录的事，第六轮已经确认**：两张表在，两份备份在，考试已恢复启用。生产上没有完整试考过。
- **开发分支** `claude/laughing-pasteur-il1c9z`，代码到 `856b934e`：
  - `414951c7` 合入 `main@f1160de9`，main 可以快进到本分支；
  - `d6e7c794` 第二批[上线手册](reviews/web-practice-release-20261224/README.md)和检查脚本换到新基线，推送和退回前先核对提交；
  - `856b934e` 草稿差异提示写卷面题号，不写内部编号。
- **第二批（本分支整体）没有上线。** 上线前要先定学生用什么登录网页。学习桌、扫码登录、单人换卷、作废重复场次和桌面端仍关闭，小程序没有上传。
- **还没有审过的**：`5b7820ec..32498a63`、`ee431fa1..2806e223`，以及今天的三个提交。
- **验证**（`856b934e`）：GitHub CI 运行 `51892792691` 除仅提示的 `lint` 外全部通过；Python 3.10 上能在本机跑的 40 步 CI、新旧对照 63 项、便携回归、Electron 23 个场景、真实 Chromium 6 组、第五轮反例都通过；第二批手册在模拟服务器上走完上线和退回。明细见审阅说明。
- **没有验证**：生产服务器和生产库，Mac 上的桌面端，旧 iPad 真机，已发布的小程序版本。
- **不要为了改 main 上的旧交接向 main 推送。** 任何提交都会触发部署，也会让第二批的基线过期。`web-on-main.patch` 的内容已经随第一批上线，不要再套用。
- **下一步**：第六轮已经审完，见上一条。
- 只推送了本分支。没有动 main、生产服务器和生产库，没有上传小程序，没有打开任何开关。

## 2026-12-26 — 网页保存和账号绑定修复分支（从线上版本分出，未合并、未部署）

- **线上现状**：第一批网页模考修复已上线，`main@f1160de9`。负责人确认两张新表存在，两份备份都在，原来的考试已恢复启用。
- **分支**：`claude/web-save-fix-20261226`，基线 `f1160de9`，处理第六轮复审的 W1、W2。`eac55d77` 模考回执慢时到点前的修改不丢；`41a5db75` 题型专项的旧稿不再盖掉新稿；`ac3e64ba` 草稿提示不挡顶栏；`c19b4922` 脚本换版本号。
- **账号绑定**（负责人 12-26 同意加进来）：`dae1eedc` 老师只能用管理员建的账号和密码绑定；`8bc385a0` 家长日报按绑定关系取。小程序的操作不变，不用上传新版。上线当天要按手册第 7 步核对老师名单。
- **范围**：不改数据库表、截止时间、计分和收卷规则，没有小程序改动，没有新依赖。
- **说明、验证结果、上线和退回步骤**：[web-save-fix-20261226](reviews/web-save-fix-20261226/README.md)。
- **外部状态**：没有合并主线，没有部署，没有连过生产服务器和生产库。
- **下一步**：Codex 复审本分支。负责人批准后先上线本分支，第二批（`claude/laughing-pasteur-il1c9z`）再以新的主线为基线。

## 2026-12-24 — 准备分两批上线，不再做第六轮复审（Claude 云端会话，已推送开发分支）

- **负责人决定不再做第六轮复审，转入上线准备。** 下面各条里等第六轮复审的说法都作废。
- **第一批，网页模考修复**：`claude/web-mock-exam-release@45a0571d`，可以上线，[手册](reviews/web-mock-exam-release-20261223/README.md)也在本分支。等负责人做完手册第 1 至 3 步（检查、停考、备份并建表）并明确说可以，才向 main 推送。
- **第二批，网页刷题改版**：本分支整体，已经合入 `45a0571d`，可以直接跟在第一批后面。从[上线手册](reviews/web-practice-release-20261224/README.md)开始看。第一批运行正常以后再上。学习桌、扫码登录、换卷和桌面端仍关闭。
- **上第二批之前要先定**：学生用什么登录网页。上线后网页要登录才能做题，而小程序里绑定的账号没有网页密码。`scripts/check_practice_release.py` 会数出有多少人要处理。
- **这一轮改了** `ee431fa1..2806e223`，每项单独提交：
  - 旧浏览器（以 2020 年的 Chrome 84 为准）能登录、做题、交卷，文字不再贴在一起；
  - 没有登录的人看到的是登录提示，不再说链接失效；
  - 微信连不上时，布置作业照常成功，登录很快给出明确的失败结果；
  - 用户管理标出没有网页密码的学生；给同名学生布置剑桥卷时用中文说明原因；没有备注的作业不再显示 None；课堂入口写明 8 小时有效；考试登录页的关闭按钮不再挤进一行文字；
  - `scripts/audit_practice_task_visibility.py` 能在还没有新表的生产库上运行。
- **验证**（`2806e223`）：
  - GitHub CI 运行 `51562863218` 除仅提示的 `lint` 外全部通过，日志里没有意外跳过；
  - 本机把全部 CI 步骤在 Python 3.13 和生产同版本的 3.10.12（SQLite 3.37.2）上各跑一遍，网站代码没有问题。3.10 上有两个测试和两个离线生成脚本用了 3.11 才有的 `datetime.UTC`，网站运行时不用它们；
  - 新旧版本对照 63 项、便携回归 425 项、Electron 19 + 4 个场景、网页模考 5 段浏览器实测、第五轮反例都通过；
  - 真实 Chrome 84 里三种练习卷能做、能保存、能交；
  - 手册在模拟服务器上照着走完了上线和退回，用的是合成数据。
- **没有验证**：生产服务器上的检查（云端连不到服务器）；iPad 旧系统真机；已发布的小程序版本。
- **下一步**：负责人在服务器上运行第一批的检查脚本；第一批上线；定第二批的登录方式，再按手册上第二批。两批都要另行明确授权。
- 没有合并 main、部署、动生产库、上传小程序，没有打开任何开关。

## 2026-12-23 — 第五轮复审补修：开发分支 DEV-1 至 DEV-3 和其余 P2（Claude 云端会话，已推送开发分支）

- **从[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md)开始审阅。** 分支 `claude/laughing-pasteur-il1c9z`，基线 `5b7820ec`，产品代码到 `32498a63`，每项单独提交，用 `git log --stat 5b7820ec..32498a63` 看改动。
- **已修**：桌面考试遇到长写锁，准时的答案不丢；导入前就截断的热榜录音，不能换卷和开考；作废重复场次先等学生更早的保存写完，之后有变化就要重新核对；写作过时后不能作废；桌面端暂停或强制升级时，仍能看到别处已交的结果。
- **验证**：GitHub Actions 运行 `51354120877`（`32498a63`）除仅提示的 `lint` 外全部通过，日志里没有意外跳过。本机结果和没有验证的部分见复验报告。
- **新增一张表 `mock_exam_save_count`**，由 `scripts/create_mock_exam_replacement_table.py` 一起建。以前运行过这个脚本的也要再运行一次。没有这张表时不能作废重复场次，其余照常。
- **网页修复是另一条分支**：`claude/web-mock-exam-release@45a0571d`，已单独交付第六轮复审，见下一条。同样的修复已同步到本分支。
- **启用换卷或桌面模考前**：先生成录音清单，再用 `scripts/check_listening_recordings.py --state <热榜目录>/instance/exam_sprint` 查一遍热榜录音，见[题库导入手册](IMPORT_PIPELINES.md)。没有完整性依据的录音会被拦下。
- **等负责人决定**：小程序和网页的提交时间一个存北京时间、一个存 UTC，仍没有改。
- **下一步**：Codex 第六轮审阅两条分支；在 Mac 上点验原生全屏的红色按钮，并用新代码复跑换卷、暂停和跨端场景；建表、上线、启用都另行授权。
- 没有合并 main、部署、动生产库、上传小程序，没有打开任何开关。

## 2026-12-23 — 网页模考修复的上线分支（Claude 云端会话，已推送）

- **分支 `claude/web-mock-exam-release`**，基线 `main@675e9426`。`9c738263` 是第五轮审过的网页补丁，之后的提交处理第五轮的 W1–W5，改了网站代码，到 `45a0571d`。本分支的 [web-on-main.patch](reviews/student-practice-w6-20261218/d1-12/web-on-main.patch) 与它的代码相同。
- **从那条分支的 `docs/reviews/web-mock-exam-release-20261223/FIXES.md` 开始审阅**，同目录的 `README.md` 是上线手册：停考、建表、上线、退回。
- **下一步**：Codex 第六轮审阅；负责人确认后，由有服务器权限的人按步骤建表、上线。
- 没有合并 main，没有部署，没有建表，没有打开任何开关。

## 2026-12-23 — 网页补丁的旧浏览器问题（Claude 云端会话，已推送开发分支）

- **`5b7820ec` 及更早版本里的 `web-on-main.patch` 都不要上线。** 它们会显示 Saved 却丢答案，即第五轮的 W1。`113a97ae` 及更早的还会让旧浏览器的学生打不开阅读卷，或者存不上答案、交不了卷。原因和对照结果见[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md#旧浏览器)。
- **已修**：产品代码改了两行，提交 `83079643`，先补测试再修复。
- **退回旧版会改动一部分成绩**，以上线分支的手册为准，见[升级核对](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md#升级核对)。
- **发现但没有改**：听力整卷页在同类旧浏览器里打不开，线上现在就是这样；本分支的新版作业页和复盘页也有同类写法，例如 `paper.js` 的 `??=` 和 `reading_v2.js` 的 `.at()`，合并这部分之前要处理。
- 没有合并 main、部署、动生产库，没有打开任何开关。

## 2026-12-23 — 桌面渠道 D2 与跨端结算 D3（Claude 云端会话，已推送开发分支）

- **从 [D2/D3 复验说明](reviews/student-practice-w6-20261218/d2/README.md)开始审阅**，规则见[渠道隔离设计](reviews/student-practice-w6-20261218/d0/CHANNEL_ISOLATION.md)第 5 至 9 节。分支 `claude/laughing-pasteur-il1c9z`，在第四轮补修 `841c1c41` 之后，产品代码到 `eda1366b`，用 `git log --stat 841c1c41..eda1366b` 看改动。
- **第五轮复审分两段**：`134933a9..841c1c41` 是第四轮 6 类 P1 和 1 项 P2 的补修，见下一条；`841c1c41..eda1366b` 是本条。
- **新增能力，全部默认关闭**：桌面端的暂停、最低版本、新版提示、扫码登录、双名单。D1 预留的九项渠道规格测试全部运行，没有跳过。
- **跨端结算**：同一份作业在网页、新版小程序、桌面端之间切换，只结算一次。已发布的小程序不发送轮次信息，换设备后再交不同的答案，仍按原有规则记为再做一次。计分没有发现错误，修好了 5 处学生会卡住的页面处理。其中一处在服务端：手机重复结算单词作业时返回已保存的结果，原测试的 403 断言随之更新。
- **表结构**：`practice_qr_login` 增加 `channel` 列，由应用启动时的 `ensure_schema` 自动补上，默认值 `web`，旧代码可以照常写入。
- **小程序改了 5 个页面和 1 个新文件**：扫码确认页、阅读、听力、单词学习、单词复习，另有 `utils/practice-round.js`。要由负责人用微信开发者工具上传才生效，本轮没有上传。
- **CI**：运行 51228006506（`964f4e58`）通过，新增测试全部执行，没有跳过。第四轮补修 `841c1c41` 的运行是 51214663258，也已通过。`lint` 是原有的提示性任务，存量数量没有增加。
- **下一步**：Codex 第五轮审阅；在 Mac 上复跑一次；真实微信扫码需要隔离的微信环境和测试账号。D4（签名、Windows 安装包、下载站、自动更新）要等负责人决定证书和域名。
- 没有合并 main、部署、动生产库，没有打开任何开关。

## 2026-12-23 — 第四轮复审 6 类 P1、1 项 P2 补修，重复场次处理（Claude 云端会话，已推送开发分支）

- **从[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md)开始审阅。** 分支 `claude/laughing-pasteur-il1c9z`，基线 `134933a9`，产品代码到 `ff3cf7ed`，用 `git log --stat 134933a9..ff3cf7ed` 看改动。报告里有审阅方反例的前后对照。
- **已修**：准时的答案不再被超时收卷抢先；保存回执只确认对应的版本；交卷失败可以重试；试卷按学生页面的真实控件核对；作文按任务编号配题；题目标识对不上就不判分；录音按原件清单逐字节核对。阅读机经 92-58 第 30 题已校订为 NOT GIVEN，没有重判旧成绩。
- **新功能**：同一学生有多个有效场次时，老师可以[核对并作废重复场次](reviews/student-practice-w6-20261218/d1-12/STAGE3_REPLACEMENT.md#核对并作废重复场次)。新增表 `mock_exam_duplicate`，由 `scripts/create_mock_exam_replacement_table.py` 一起建。
- **自查另外修好**：倒计时按服务器时间；换电脑后旧草稿不再盖掉已保存的答案；交卷按钮不再盖住「下一题」；「今天」一律按北京时间。
- **CI**：84 个从未运行的 Python 测试模块和全部前端测试已接入，新增 `mock-exams`、`pages-and-tasks`、`desktop-main-process` 三个任务。新增测试文件必须写进 `ci.yml`，否则 `tests.test_ci_runs_every_test` 会失败。
- **网页补丁已重新生成**：[web-on-main.patch](reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)，基于 `main@675e9426`，单独套用并跑完 main 自己的 CI 步骤。main 有新提交时要重新核对。
- **启用换卷或桌面模考前必须先生成录音清单**：在有原始录音的电脑上运行 `scripts/check_listening_recordings.py --write` 并提交 `data/listening_recordings.json`，见[题库导入手册](IMPORT_PIPELINES.md)。没有清单时这两处会拒绝，网页普通模考不受影响。服务器不再需要 `ffprobe`。
- **等负责人决定**：小程序的提交时间存北京时间，网页存 UTC，待批列表里网页提交会显得早 8 小时；历史数据已混存，没有改。
- **请老师核对**：阅读机经 92-58 第 32 题，以及缺题目文字的 4 份听力机经，位置见复验报告。
- **下一步**：Codex 第五轮审阅；在 Mac 上点验原生全屏的红色按钮，并用新代码复跑一次换卷；网页修复上线、建表、启用换卷都另行授权。
- 没有合并 main、部署、动生产库，也没有开启正式模考或换卷。线上仍有 W1–W5 和本轮的 A、B，修复上线前，有人在网页模考时不要向主线推送试卷变更。

## 2026-12-23 — 第四轮复审交接，供 Claude 直接拉取

- **先看[第四轮复审入口](reviews/student-practice-w6-20261218/d1-12/codex-review-4/README.md)**。原交接包的 7 个文件均已原样放进本目录，含[报告](reviews/student-practice-w6-20261218/d1-12/codex-review-4/Sage-Path-98b67c8b-REVIEW.md)、Q30 校订补丁和 5 个复现脚本。报告末尾的未推送状态指复审时点。本次只交付材料和记录，未套用补丁。
- 分支 `claude/laughing-pasteur-il1c9z`，交接父提交 `98b67c8b`，对照 `main@675e9426`。在干净分离检出验证，未携带日用工作树文件。设 `PACK=docs/reviews/student-practice-w6-20261218/d1-12/codex-review-4`。执行 `git apply --check --whitespace=error "$PACK/Sage-Path-98b67c8b-Q30.patch"` 成功，`"$PY" -IB "$PACK/probes/run.py"` 完成 12 项 Python 和 1 项 Node 观察，临时 SQLite、网络外呼 0，复现报告中的异常。PY 指向本机项目虚拟环境。
- 优先处理准时草稿丢分和新编辑漏存，再核查试卷、作文题号、历史判分和录音，详见报告。Mac 原生全屏红钮等可见窗口步骤未完成。没有合并 main、部署、建生产表、改生产数据、发布小程序或启用正式桌面模考与换卷。

## 2026-12-22 — 第三轮复审 4 项 P1 与 4 点复核补修（Claude 云端会话，已推送开发分支）

- **从[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md)开始审阅。** 分支 `claude/laughing-pasteur-il1c9z`，基线 `60477021`，用 `git log --stat 60477021..HEAD` 看改动。
- **已修**：开考和换卷前逐题检查试卷；换卷前逐帧解码录音；同一档案有多个有效场次时拒绝换卷；桌面端每科首次开始前重查资源。复核的发布提示、等待写入耗时、跨科目版本、录音丢失恢复也都已改好。
- **网页补丁已重新生成**：[web-on-main.patch](reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)，基于 `main@675e9426`，单独套用通过。main 有新提交时要重新核对。
- **题库要先改正 1 套阅读**：`reading_jijing_92_test_58` 第 30 题的标准答案不在选项里，用到它的模考上线后会拒绝开考。另有 4 份听力练习缺题目文字，清单在复验报告里。本轮没有改题库。
- **下一步**：Codex 第四轮审阅；在 Mac 上点验原生全屏的红色按钮，并用新代码复跑一次换卷；决定要不要给老师加「作废多余场次」的功能；网页修复上线、建表、启用换卷都另行授权。
- 没有合并 main、部署、动生产库，也没有开启正式模考或换卷。没有新增表或迁移。线上仍有 W1–W5，修复上线前，有人在网页模考时不要向主线推送试卷变更。

## 2026-12-22 — 第二轮复审 7 项 P1 与体验问题补修（Claude 云端会话，已推送开发分支）

- **从[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md)开始审阅。** 分支 `claude/laughing-pasteur-il1c9z`，基线 `9eb46600`，用 `git log --stat 9eb46600..HEAD` 看改动。
- **已修**：网页模考 3 项（先验卷再计时、旧成绩只读、作文题目不可变）；单人换卷 4 项（先核对监考、取得写入权后重查时间、新卷先验完整和录音、按学生档案认场次）；体验与兼容 6 项。桌面换卷 13 项测试已进 CI。
- **网页补丁已重新生成**：[web-on-main.patch](reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)，基于 `main@675e9426`，单独套用通过。main 有新提交时要重新核对。
- **启用换卷多一个前提**：服务器能运行 `ffprobe`。没有它时换卷会拒绝并保留原场，普通考试不受影响。
- **下一步**：Codex 再次独立审阅；在 Mac 上点验原生全屏的红色按钮，并用新代码复跑一次换卷；网页修复上线、建表、启用换卷都另行授权。
- 没有合并 main、部署、动生产库，也没有开启正式模考或换卷。没有新增表或迁移。线上仍有 W1–W5，修复上线前，有人在网页模考时不要向主线推送试卷变更。

## 2026-12-22 — 审阅问题修复与单人换卷（Claude 云端会话，三个阶段均已完成）

- 分支 `claude/laughing-pasteur-il1c9z`，基线 `96cab0ee`。任务见[接手说明](reviews/student-practice-w6-20261218/d1-12/CLAUDE_NEXT.md)。
- **阶段一（网页判分与批改版本 W1–W5）已完成**：[交付说明](reviews/student-practice-w6-20261218/d1-12/STAGE1_WEB_PAPER.md)、[可直接对主线审阅的补丁](reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)。取代原 `ca0c6016` 的文件副本做法。
- **阶段二（监考说明 M1–M2、学习桌 D1–D4）已完成**：[交付说明](reviews/student-practice-w6-20261218/d1-12/STAGE2_GUARD_DESK.md)。没有表结构变化，没有改窗口、锁卷或 Electron 导航限制。Mac 全屏红色按钮仍待点验，正式桌面模考保持关闭。
- **阶段三（老师单人换卷并推送 S01–S11）已完成**：[交付说明](reviews/student-practice-w6-20261218/d1-12/STAGE3_REPLACEMENT.md)、[复验报告](reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md)。开关 `MOCK_EXAM_REPLACEMENT_ENABLED` 默认关闭。
- **上线前必须先建表**：`scripts/create_mock_exam_paper_tables.py`，未建时新场次按设计拒绝开考；`scripts/create_mock_exam_replacement_table.py`，未建时换卷不可用，其余照常。
- **回退注意**：换过卷后不要退回不认识 `status = "replaced"` 的旧代码。先关开关，再核对 `mock_exam_replacement` 里的场次。
- **下一步**：审阅本分支；在 Mac 上点验全屏红色按钮；决定网页修复何时上线（见 `web-on-main.patch`，基于 `main@675e9426`）；换卷的建表、启用另行授权。
- 没有合并 main、部署、动生产库或上传小程序。线上仍有 W1–W5，修复上线前，有人在网页模考时不要向主线推送试卷变更。

## 2026-12-22 — 独立审阅与下一轮交接

- **Claude 从[接手说明](reviews/student-practice-w6-20261218/d1-12/CLAUDE_NEXT.md)开始**，再读[分级结论、依据与复跑](reviews/student-practice-w6-20261218/d1-12/CODEX_REVIEW_RESULTS.md)和[单人换卷方案与 S01–S11](reviews/student-practice-w6-20261218/d1-12/EXAM_REPLACEMENT_PLAN.md)。用户希望老师直接选中学生、配好新卷并推送，旧场自动失效且不计成绩，其他学生不受影响。
- 独立交接分支 `codex/d112-review-exam-replace-20261222` 从 `claude/laughing-pasteur-il1c9z@32a0d2d52552e87325181032142457d3d1e36f07` 建立，原工作树和交接树初始干净。此提交仅新增上述三份文档并更新本目录两份交接及阶段 README。实际检出路径和 HEAD 用 `git rev-parse --show-toplevel`、`git rev-parse HEAD` 核对。原机工作树清单及远端回读结果保留在原机交接中。
- 原分支相对当时 main 多 94 个提交。暂缓整体合并及单独上线原网页补丁。先复核 W1–W5，再修监考和桌面回执，随后实现单人换卷。Mac 第 1、3、4 项通过，第 2 项全屏红钮待验。网页修复上线前有学生在考时不要向主线推送试卷变动，正式桌面模考保持关闭。
- 仅文档交接，无功能实现、合并、部署、生产数据变更、客户端发行或小程序上传、提审、发布。前次测试明细及限制见分级结论。下方是此前交接历史。

## 2026-12-22 — Sage Path D1.1–D1.11 复盘、D1.12 与监考修复（Claude 云端会话，已授权推送分支）

- **Codex 审阅从这里开始**：[审阅入口](reviews/student-practice-w6-20261218/d1-12/CODEX_REVIEW.md)，含拉取命令、逐提交说明、重点质疑项、复跑命令和未验证项。
- **其他资料**：[复盘报告](reviews/student-practice-w6-20261218/d1-12/REVIEW_BEFORE_D112.md) · [D1.12 验收](reviews/student-practice-w6-20261218/d1-12/REVIEW_AFTER_D112.md) · [监考修复与 Mac 复验步骤](reviews/student-practice-w6-20261218/d1-12/EXAM_FIX_D112.md) · [文件清单](reviews/student-practice-w6-20261218/d1-12/CHANGED_FILES_D112.md)。
- **Git**：经负责人授权，推送到 `claude/laughing-pasteur-il1c9z`，父提交为 `3d71d563`（`codex/sage-path-claude-review-20261222`）。原 Codex 分支未改。
- **D1.12**：学习桌任务搜索、六个筛选、续做与返回位置恢复、听读复盘按作答记录编号直达。
- **监考**：两个 P0（R1、R2）已修；桌面端超过 60 秒无联系，监考页提示人工核实（R7），不计离开、不锁卷。没有表结构变更。
- **网页端考试中改卷，已修，线上仍有此问题**：主线代码在交卷和到点收卷时读题库当前版本，考试中推送试卷修改会让原本对的题判错，删卷则交不了卷。现与桌面端共用 `services/mock_exam_paper_copy.py` 固定整套试卷。合并并部署前，有人在考试时不要推送 `static/listening_tests`、`static/reading_tests`、`static/reading_jijing` 的改动。单独移到主线时，`.github/workflows/ci.yml` 那一行需手动合并，其余可直接套用。
- **考试中改卷（R3），已修**：听力开考时把两份试卷存成只读副本（`instance/exam_sprint/started/`，不进 Git），本场之后都用副本，题库修改只影响之后开考的场次。没有表结构变更。中途纠正答案时，已开考学生仍按原答案判分。
- **验证**：便携回归 301 项（296 通过、5 跳过），模考与监考组 165 项、学习桌组 106 项（跳过 5）无失败，Node 224 项通过；T01–T11 与监考场景在 Linux 真实 Electron 窗口用合成数据执行。T09 全端对照与 T08 换号只有部分覆盖。
- **CI**：`419dc128` 上 `test`、`task-planner`、`teacher-web-render`、`account-provisioning` 通过，`lint` 失败为仅提示项。早前的记录（`ec0f0fed`，[运行 50967888514](https://github.com/KB77GG/studytracker/actions/runs/50967888514)）：`account-provisioning`（含监考全链路）、`task-planner`、`teacher-web-render` 通过；`lint` 失败为既有的仅提示项；`test` 有 1 项失败，见下一条，修复后的结果看该分支最新提交。
- **阶段遗留的 CI 失败，已修**：D1.2（`39b476ed`）在共用听力模板里引用了精听脚本，`tests.test_exam_sprint_intensive_pipeline` 因此失败；之前的阶段提交都带 `[skip ci]`，没有暴露。现把剑桥听力复盘的三行资源移到 `templates/practice/_cambridge_review.html`，练习页输出逐字节不变，隔离测试没有放宽，并在 `tests.test_exam_integrity_e2e` 增加四个模考页的输出检查。
- **网页端监考核对**：用真实页面和服务端核对了离开记录，没有发现需要修的问题，`static/js/exam_guard.js` 与规则代码未改，只补了一项回归测试。
- **未完成**：Mac 上的关窗与退出复验（步骤见修复说明），通过前不应开放正式模考。
- **部署状态**：没有合并 main、部署、打包、签名、上传小程序，没有接触生产、真实账号或真题。
- **注意**：仓库公开，监考问题的触发方法不写入文档，细节在负责人手上。

## 2026-12-22 — Sage Path 跨机交接，D1.11 供复盘，D1.12 待 Claude 实施

- [请从这里开始](reviews/student-practice-w6-20261218/d1-12/README.md) · [复盘计划、D1.12 开发范围及验收表](reviews/student-practice-w6-20261218/d1-12/CLAUDE_REVIEW_AND_D1_12.md) · [逐阶段清单](reviews/student-practice-w6-20261218/d1-12/stages.json)。使用 `codex/sage-path-claude-review-20261222` 的独立检出，根目录以 `git rev-parse --show-toplevel` 获取。继承已推送基线 a7c7c85c，11 个本机阶段快照的最后产品提交是 93d57d1cff00。后续交接提交只增补文档、历史证据和合成复测工具。无需其他工作树。以下原开发记录按各自日期阅读。
- 新交接树从干净基线创建。11 个源工作树均是 a7c7c85c 上的本机改动。按阶段合计 283 项变更，最终 159 份产品、测试与渠道说明逐文件 SHA-256 一致。阶段资料已去除原机路径，含 170 张合成截图和 3 个本地对照页面。原机 PWA-2H 旧树已缺失，其单独环境和五份界面素材未带入。旧版测试驱动与旧文件索引仅供追溯。
- 在干净检出执行 `R=docs/reviews/student-practice-w6-20261218/d1-12`、`python3 -IB "$R/verify.py" --history`、`bash "$R/portable/run.sh" units`、`for m in reading listening exam; do bash "$R/portable/smoke.sh" "$m"; done`、`bash "$R/portable/node.sh"`、`node --test "$R/../d1-11/states.test.cjs"`。参数与环境见[测试说明](reviews/student-practice-w6-20261218/d1-12/portable/USAGE.md)。交接验证得到 HISTORY_OK 11 283、D111_BASELINE_OK 159，Python 280 通过、5 跳过，另排除需真实写作库的 1 项。三场启动检查均 200，Node 210 项及状态 13 项通过，事件序列 3912 组。未运行依赖真题的配对数据测试。新验证不覆盖完整学生作答、实体前台、休眠、锁屏、Windows、iPad 或完整模考。
- 先独立审阅并留存 D1.11 修改前报告，再按 T01–T11 实现及验证 D1.12。没有交付 D1.12 功能。用户仅授权本次交接分支提交推送，不包括合并主线、部署、生产数据、外部系统变更、打包、签名或小程序上传、提审、发布。

## 2026-12-19 — PWA-1.2 验收工具补修（Claude 云端会话，已授权提交推送 `891526e8`，提交后正式复跑通过，待 Codex Mac 验收）

- **基线**：Codex 交接分支 `codex/pwa-1-2-handoff-20261219@00ab4dea`（完整 SHA 已核对；父 `eb746972`，其父 `17f419af`）。新建分支 `claude/pwa-1-2-fixes`，2026-12-20 经负责人授权提交：修复提交 `891526e81596c51ca96dbfffed89a1d3d8e272dc`（工具、正式回归与报告），其后一个纯文档提交（本文件与 WORKLOG），已推送到 `claude/pwa-1-2-fixes`。没有合并 main，没有部署。先读 [PWA-1.2 报告](reviews/student-practice-pwa1-20261219/PWA_1_2_REPORT.md)。
- **范围**：
  - 只改 `docs/reviews/student-practice-pwa1-20261219/` 的验收工具、正式回归和报告，以及本文件与 WORKLOG；
  - 改动的工具文件：`pwa1.py`、`pwa1_browser.cjs`、`pwa1_browser.py`、`pwa1_check.py`、`pwa1_child.py`、`pwa1_env.py`、`pwa1_https.py`、`pwa1_mutations.py`、`pwa1_selfcheck.py`、`pwa1_serve.py`、`pwa1_unit.py`；新增 `PWA_1_2_REPORT.md`；
  - 产品代码、网页、后端、小程序、模型、依赖、CI、部署都没有改；九份交接原件未动；
  - 没有接触生产、真实配置、真实微信或日用浏览器。
- **三项**：
  - **A**：信号回调只做赋值，启动、准备、切换都可取消且有单调时限。先发 SIGTERM，宽限期满才强杀本轮子进程。退出码在清理检查后只决定一次，status.json 写同一个值；强杀、缺报告、READY 前时限到都返回 1，原因逐条列出。
  - **B**：HTTPS 预检分段判定，任何错误配置都是 blocked 且有摘要；`pwa1.py` 各入口先取走配置，只有 check 拿到；`--ref` 只把判定结论交给内层 check。
  - **C**：`crossCheck` 独立核对学生端的分数、次数和有序错题；S8 在阅读中真正刷新；新增 4 个浏览器反例（`pwa1.py browser --mutation`），修后驱动全部命中，原驱动 3 个漏检。
- **另修**：S8 第二次开始阅读的偶发失败（交接版本 28 次中 3 次）。根因是返回概览页后，页面自己的滚动恢复与强制点击竞争。只在点击前加了“等页面稳定”，断言不变。修后单独循环 16 次 S8 全部通过（第 3 次退出 1，是我在运行中改了 `pwa1_unit.py`，被清理检查拦下）。
- **修后验收**（工作树，严格串行，每条新目录；详见报告 §7）：
  - 自检 31/31，单测 71/71（同一份单测在交接工具上原有 41 项全过、新增 30 项中 29 项失败）；
  - `interrupt_start.py` 2/2 rc 0（进程、状态、缺报告、残留全部一致为 0），`repeat_stop` 6/6，`runner_checks`、`verify.py contract/extra`、`retry_after_exam` 全部 rc 0；
  - 四个浏览器反例全部 CAUGHT（rc 1），干净运行 6/6；`201afbdd → 工作树` 对照 0 差异；
  - `check --worktree --require-webkit` **rc 1，`PWA1_TEST_FAILED d0_acceptance`**：D0 兼容比对 60/63，179 条意外差异。交接 HEAD 干净副本在同一时段**逐条相同**地失败，不是本轮引入。推测是日期窗口：容器为 UTC，16:00–24:00 UTC 北京已是次日，而被比对的主线部分接口用服务器本地日期取“今天”。**未证实**，需在 00:00–16:00 UTC 或北京时区的 Mac 上复跑。其余各行：Chromium 64/64、比较器 0 差异与四个反例、CDN、HTTPS 契约、清理五项全部 PASS；WebKit BLOCKED；`https_site`、`devices` 待验；
  - `git status` 前后逐字节相同，`git diff --check` 干净；`stop_timing.py` 修后 rc 0 但属空过（新循环不再进入它注入的等待），以单测 `StopSignalTiming` 为准。
- **自查修复**（都先写失败测试）：子进程装好停止回调前收到 SIGTERM 会以 −15 结束、缺报告（本轮引入的窗口，改为屏蔽启动、装好回调后解除，演练 47 次全部干净）；`switch.request` 原地写入可能被读到空内容（PWA-1 原有，改为原子改名，24/24 干净）。
- **提交后正式复跑**（2026-12-20 UTC 00:05–00:43，仓库外干净副本检出 `891526e8`，严格串行，详见报告 §12）：
  - selfcheck 31/31；`check_preflight.py`、`config_modes.py` 都 rc 0；
  - `check --worktree --require-webkit` 与 `check --ref 891526e8 --require-webkit` 都是 **rc 2、`PWA1_ENV_BLOCKED browser_webkit`**，唯一非通过项是本机没有 WebKit；**D0 63 项全过**，Chromium 64/64，比较器 0 差异、四个反例全部命中，清理五项通过；
  - `201afbdd → 891526e8` 对照 `PWA1_COMPARE_CLEAN`；`git status` 前后逐字节相同。
  - 这证实上面 D0 的失败来自 UTC 夜间时段的日期差，不是本轮改动。被比对的主线版本混用北京日期与服务器本地日期，是既有问题，未改，是否另开任务由负责人决定。
- **待验（不计通过）**：WebKit（本机没有，请 Codex 在 Mac 上用 `--require-webkit` 补验）、HTTPS 测试站、真实微信、Mac 系统安装、Windows、iPad、真实切窗与弱网。`check_preflight.py`、`config_modes.py` 只在仓库外临时克隆的一次性本地提交上演练过（均 rc 0），获准提交后须按任务书第 6 节正式重跑。
- **下一步**：交 Codex 在 Mac 上用 `--require-webkit` 补验 WebKit 并独立复验。停在 PWA-1.2：不合并 main，不部署，不发布小程序，不进入 PWA-2。

## 2026-12-19 — PWA-1.1 六项补修（Claude 云端会话，已授权提交推送 `17f419af`，待 Codex 验收）

- **基线**：Codex 交接分支 `codex/student-practice-pwa1-1-20261219@3a6ed9e5`（父提交 `201afbdd`）。新建分支 `claude/pwa-1-1-fixes`，经负责人授权作为 `3a6ed9e5` 之后的一个提交 `17f419af` 推送（用 `git log -1 origin/claude/pwa-1-1-fixes` 核对）。未合并 main，未部署。先读 [PWA-1.1 补修报告](reviews/student-practice-pwa1-20261219/PWA_1_1_REPORT.md)，再读 Codex 的 [验收报告](reviews/student-practice-pwa1-20261219/codex-review/ACCEPTANCE.md) 和 [任务书](reviews/student-practice-pwa1-20261219/codex-review/CLAUDE_PWA_1_1_TASK.md)。
- **范围**：
  - 产品只改了 `static/js/desk.js`（第 2 项），只在 `body[data-app-window]`、路径恰为 `/practice/app/`、且不是题库页时生效：首屏只读请求等 15 秒，没结果就显示“重试”，点重试就地重新加载；
  - 其余改动都在 `docs/reviews/student-practice-pwa1-20261219/` 的工具与测试里（含新增 `pwa1_unit.py`、`PWA_1_1_REPORT.md`）；
  - 没有改 `app.py`、`api/`、`miniprogram/`、模型、依赖、部署和配置；
  - 没有接触生产环境、真实数据、线上密钥、正式域名或真实微信。
- **六项结果**（修复前后的证据见报告 §2、§3）：
  - 1：自检失败即停，READY 真正限时，serve 和切换有存活期；
  - 2：安装入口首屏挂起时约 15.3 秒出现重试，约 15.4 秒恢复；
  - 3：Node 22 和 25 两种摘要都认，I3/I14 按平台核对；
  - 4：`verify.py contract` 5 项全部检出；
  - 5：新增 S10–S14，并加强 L6、S1、S2、S7、S8、S9；
  - 6：`--worktree` 和 `--ref` 共用同一处 HTTPS 判定。
  - 浏览器用例 53 → 64 个（新增 I14–I19、S10–S14），原 53 个写死在 `ORIGINAL_CASES` 里。
- **自查回归（已修）**：第一轮修后完整验收里有一个后端缺报告。原因是 SIGTERM 落到非主线程后，主线程在无时限等待中收不到；PWA-1 原版也有这个隐患，本轮加的监视线程让它常见了。`pwa1_child.serve` 改为主线程 0.5 秒轮询，新增单测 `BackendStops`。
- **一键验收（修后最终一轮）**：`check --worktree --require-webkit` 结果为 rc 2、`PWA1_ENV_BLOCKED browser_webkit`。
  - 唯一非通过项是本机没有 WebKit；
  - 其余全部通过：自检 26/26、单测 41/41、D0 63 PASS、服务端 5、Chromium 64/64、`2f3b106` 增量对照 0 差异、四个反例全部命中、CDN 与 HTTPS 契约；
  - `https_site`、`devices` 为待验；
  - 清理五项通过，`git status` 前后相同。
- **其他复跑**：
  - `runner_checks.py` rc 0；
  - `verify.py contract` rc 0；
  - `verify.py extra` rc 0，CX4 在 30 秒时 `retry: true`；
  - `node --test --test-reporter=tap` 60/60；
  - `201afbdd → 修复版` 对照：F0、F5 均 0 差异（249/184/6/89）；
  - `675e9426 → 修复版`：249 个场景，0 个未解释；
  - 仓库外临时克隆的一次性提交演练（不算正式验收）：`config_modes.py` 两种模式都为 blocked，rc 0；`check --ref` rc 2，唯一阻塞是 WebKit，Chromium 64/64，`cleanup_problems` 为空，`https_site` 措辞与 `--worktree` 相同；
  - 前后 `git status --short --ignored` 相同。
- **待验（未测，不计通过）**：
  - WebKit（本机没有；I3/I14 的 Mac Safari 路径交 Codex 在 Mac 上用 `--require-webkit` 补验）；
  - 独立 HTTPS 测试站、真实微信、系统安装与图标冷启动、iPad；
  - 真实切换窗口时的监考记录、真实弱网（已写入 DEVICE_CHECK.md 的 PWA-1.1 补充）。
- **本机遗留**：
  - 容器根目录有一个 59 字节的 `/old.log`，是我写错 shell 命令留下的，内容只是“找不到命令”，删除被拦截；
  - 仓库外还有两个早前会话留下的只读 worktree（`scratchpad/base`、`scratchpad/w3`）。
- **推送后正式复跑（干净工作树，`17f419af`）**：
  - `config_modes.py` rc 0，两种模式都为 blocked；
  - `check --ref 17f419af… --require-webkit` rc 2，`PWA1_ENV_BLOCKED browser_webkit`：自检 26/26、单测 41、D0 63 PASS、服务端 5、Chromium 64/64、对照 0 差异、四个反例命中，`cleanup_problems` 为空；
  - 详见报告 §13。
- **下一步**：交 Codex 独立验收，并在 Mac 上用 `--require-webkit` 补验 WebKit。PWA-2 没有启动。

## 2026-12-19 — PWA-1 隔离试点（Claude 云端会话，已授权提交推送，待 Codex 验收）

- **基线**：`codex/student-practice-pwa1-plan-20261219@2ff0d313`（父提交 `2f3b106e`）。新建 `claude/pwa-1-isolated-pilot`，经负责人授权作为 `2ff0d313` 之后的一个提交推送到该分支（用 `git log -1 origin/claude/pwa-1-isolated-pilot` 核对）。未合并 main，未部署。先读 [PWA-1 报告](reviews/student-practice-pwa1-20261219/PWA_1_REPORT.md) 和 [设备复验单](reviews/student-practice-pwa1-20261219/DEVICE_CHECK.md)。
- **范围**：
  - 只新增 `docs/reviews/student-practice-pwa1-20261219/` 下的工具与文档，以及 `tests/test_practice_pwa1_app.py`；
  - 产品代码、`miniprogram/`、模型与迁移、依赖、部署工作流、配置都没有改。本轮没有复现出需要修复的 PWA 缺陷；
  - 没有接触生产环境、真实数据、线上密钥、正式域名或真实微信。
- **一键本机验收**：`"$P" -B docs/reviews/student-practice-pwa1-20261219/pwa1.py check --worktree --out <仓库外新目录>`。
  - 需要 Python 3.13，以及 `NODE_PATH` 指向仓库外的 playwright、`PLAYWRIGHT_BROWSERS_PATH` 指向 Chromium；
  - 结果为 `PWA1_LOCAL_PASS`，rc 0，用时约 16 分钟；
  - 包含：隔离自检 24/24；原 `run_d0.sh` 63 PASS、`W6_D0_ALL_PASS`（24 项跳过 9 / C1 49 / 119 / JS 60 / compat 0 / 原四反例各 1）；新服务端测试 5 项；Chromium 浏览器 53/53（F 9、I 13、L 22、S 9）；`2f3b106` → 候选在 F0、F5 均 0 差异；四个新反例各 rc 1 并命中预定场景；外部 CDN 白名单核对；HTTPS 契约（1 个 READY、9 个 REFUSED）；
  - 清理：无残留，检出目录逐字节不变；
  - 退出码：1 测试失败，2 环境阻塞、被中断或 `--skip`，3 清理或证据失败。
- **`--ref` 演练**：推送前，在仓库外的临时克隆里，把同一份工作区做成一次性提交（未进入本仓库、未推送），跑 `check --ref`。结果为 `PWA1_LOCAL_PASS`，外层 rc 0，清理问题为空，克隆状态不变。
- **关闭演练**：
  - 自检阶段 SIGTERM 暴露了“子进程收尾未完成就判残留”的问题，已修复（等整个进程组退出，再留 20 秒收尾）；
  - D0 阶段 SIGTERM 得到 rc 2 `PWA1_ENV_BLOCKED interrupted`，清理全部通过。
- **待验（未测，不计通过）**：
  - WebKit：本机未安装，准备方法见报告 §7；
  - 独立 HTTPS 测试站；
  - Mac Chrome、Windows Chrome/Edge（两者都能用本机 `serve` 在回环上做）；
  - iPad Safari（需要 HTTPS 测试站）；
  - 测试版微信（需要另行批准的同环境构建）。
- **需负责人决定**：
  - 本机通过是否必须包含 WebKit（可加 `--require-webkit`）；
  - HTTPS 测试站和微信测试构建是否立项；
  - 原网页外部 CDN 是否改自托管；
  - 撤销后最多约 60 秒的生效延迟是否接受；
  - 新测试文件是否进 CI；
  - 硬编码秘密的轮换（`config.py` 微信回退值、`api/tts.py`）。
- **下一步**：Codex 拉取本分支，在 Mac 上运行 `pwa1.py check --worktree`，或直接 `check --ref <本提交>`，独立验收 → 按 DEVICE_CHECK.md 做设备复验。PWA-2、防作弊调整、开放试点和 Electron 都没有启动。

## 2026-12-19 — W6 D1-0 C1 业务修复（Claude 云端会话，已授权提交推送，待 Codex 验收）

- **基线**：D0.1 `29674c2` 已由 Codex 在 Mac 上验收（原版一键脚本 41/41）。本轮在 `claude/w6-d1-0-c1-fix`（从 `29674c2` 开出）上修改，经负责人授权作为 `29674c2` 之后的一个提交推送到该分支（用 `git log -1 origin/claude/w6-d1-0-c1-fix` 核对）。先读 [D1-0 报告](reviews/student-practice-w6-20261218/d1-0/D1_0_REPORT.md)。
- **修复**：
  - `services/practice_attempt_reporting.py`：旧字段 `wrong_count`、`wrong_details` 恢复 main 的含义（含未答，题号和顺序不变）；新增 `answered_wrong_count`、明细的 `order` / `is_blank`，`blank_details` 改为附加副本；
  - `services/ielts_practice_scoring.is_blank_answer` 是“未作答”的唯一判定，只看原始答案：纯空格算未答，手打“未作答”算已作答，双选题部分得分算已作答；
  - `templates/tasks.html` 分开显示“错 N 题 / 未答 M 题”，每题只出现一次。
  - 没有改 `miniprogram/`、`models.py`、数据库和历史数据。
- **测试**：
  - `tests/test_practice_c1_legacy_contract_app.py`：11 个场景 × W5 开/关，共 46 项，无预期失败；
  - 新增 `tests/test_practice_c1_teacher_web_render_app.py` 和 `tests/practice_c1_teacher_render.cjs`：Chromium 打开真实教师页，W5 开、关各一遍；
  - 同一份测试：main 上旧契约 22/22 通过；修复前 18 项失败，渲染失败；修复后全部通过。
- **验收工具**：
  - compat 期望退出码改为 0，C1 矩阵按精确的修复模型逐值比对；
  - 四个反例各返回 1，正则不变，每个反例日志都要有 6 个 `C1_FIX_PRESENT`，不得有 `C1_PRESENT`；
  - 删除 C1 预演；CI 新增 `teacher-web-render` 任务。
- **复跑**：干净克隆 `run_d0.sh` 输出 `W6_D0_ALL_PASS`，63 项 PASS、0 项 FAIL；本地 CI 等价步骤全部通过。真实 GitHub CI 要推送后才会跑。
- **Mac 复跑注意**：`run_d0.sh` 现在必须有 node + playwright + 可启动的 Chromium，否则失败。沙箱会换掉 HOME，所以设置 `PLAYWRIGHT_BROWSERS_PATH`，或者用 `PRACTICE_BROWSER_CHANNEL=chrome`，再用 `NODE_PATH` 指向仓库外安装的 playwright。
- **未核实**：已发布小程序真机打开合成数据（全空交卷应显示“错 13 题”）。
- **下一步**：Codex 拉取本分支，在 Mac 上复跑并验收 → PWA 试点和防作弊专项验收 → Electron 正式客户端。

## 2026-12-18 — W6 D0.1（Claude 云端会话，已推送为 `29674c2`，Codex 已验收）

- **基线**：`claude/w6-d0-preparation@70ee921`（D0 已推送，Codex 已复验）。D0.1 经负责人授权，作为 `70ee921` 之后的一个提交推送到同一分支（用 `git log -1 origin/claude/w6-d0-preparation` 核对）。先读 [D0.1 报告](reviews/student-practice-w6-20261218/d0/D0_1_REPORT.md)。
- **范围**：只改了测试、隔离环境、CI 和设计文档。没有改产品业务逻辑，没有启动 Electron 工程，没有合并 main，没有部署，没有上传小程序，没有接触生产环境、真实数据或密钥。
- **一键复跑**：`PRACTICE_PYTHON=<py3.13> bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh <仓库外目录>`，期望最后一行为 `W6_D0_ALL_PASS`。在干净克隆（`70ee921` 加上全部 20 个改动文件）中的结果：
  - 41 项 PASS、0 项 FAIL，用时 4 分 21 秒；
  - 运行前后：0 个新增空目录，0 个被忽略文件，仓库全量快照一致；
  - 主线对比：249 个场景，92 个相同，157 个经精确规则解释，0 个意外；数据库 157 个键；
  - 已知问题恰好是 5 项 C1，compat 退出码为 2。
- **反例**：网页交卷 500、小程序今日任务删除 `tasks`、教师总题数 +1、阅读提交数 +1，四项均返回 1；在同一次运行里，4 个 C1 用例都有 `C1_PRESENT`。
- **C1**：
  - 新增 `tests/test_practice_c1_legacy_contract_app.py`（13 项，4 项为 expectedFailure）；
  - 修复方案见 `d0/C1_FIX_PROPOSAL.md`；预演后 4 项变为意外通过，compat 退出码为 0；
  - 业务修复须**单独授权并经 Codex 验收**。
- **渠道隔离**：`CHANNEL_ISOLATION.md` 第 2–10 节已修订。D1 测试按 `services.practice_channel.CAPABILITIES` 逐项启用（entry → eligibility → pause → min_version → qr → dual_list），目前 9 项跳过。
- **剩余风险**：
  - 没有在真机 Mac 上运行过；
  - `api/tts.py`、`api/azure_tts.py` 在 import 时创建 `static/*tts_cache`；
  - `api/tts.py` 中有硬编码的讯飞凭据，`config.py` 中有微信密钥后备值，建议负责人轮换；
  - 已发布小程序版本和家长端真机表现未核实。
- **下一步**：Codex 拉取本分支，在 Mac 上复跑并验收 → 再决定 C1 业务修复和 D1。

## 2026-12-18 — W6 D0 准备（Claude 云端会话，待 Codex 独立验收）

- **分支**：`claude/w6-d0-preparation`，从 `codex/student-practice-w6-plan-20261218@99a999bc` 开出。已作为 `70ee921` 提交并推送（D0.1 见上一条）。先读 [D0 验收报告](reviews/student-practice-w6-20261218/d0/D0_REPORT.md)。
- **范围**：
  - 只做 D0，没有修改业务逻辑；
  - 只新增 3 个测试模块、给 CI 加 1 个步骤，以及 `docs/reviews/student-practice-w6-20261218/d0/` 下的脚本和文档：盘点、渠道隔离设计、D1 施工方案、隔离环境、主线对照、变异测试、证据。
  - 没有合并 main、没有部署、没有接触生产库、没有上传小程序、没有用真实账号或密钥。
- **复现**：`TMPDIR=<临时目录> bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh`，期望输出 `W6_D0_ALL_PASS`。本会话在 `99a999b` 加未提交文件上通过，结果如下：
  - 隔离环境自检：候选和主线 `675e942` 都通过；
  - 主线与候选：247 个场景，90 个相同，157 个为预期差异，0 个意外；数据库摘要相同；
  - 新测试 16 项通过（3 项 D1 规格跳过）；相关回归 119 项通过；JS 60/60；
  - 两个变异都被测试抓到；仓库状态前后一致；外部连接 0。
- **已知问题 C1（合并主线前必须修）**：`practice_attempt_reporting.wrong_count` 不再包含未答。已发布小程序的教师作业结果页和家长任务详情会把全空答卷显示为 0 错。compat 对此返回退出码 2，D1 第 0 项修复后改为 0。
- **其他未解决项**（详见报告 §4）：
  - 匿名打开剑桥令牌链接需要先登录；旧课堂 cookie 失效，部署前必须设置口令；
  - 写作库和精读、家长端小程序的对照不完整；签名媒体有效期 2 小时；改名单要重启；
  - `config.py` 中微信密钥有硬编码的后备值（主线自 `e203625` 起就有，建议负责人轮换）。
- **需要 Codex 在 Mac 上核实**（只读）：生产实际运行的提交、已发布小程序版本、生产 `PRACTICE_*` 开关和课堂口令是否已设置；然后执行 `run_d0.sh`。
- **D1 开工条件**：
  - Codex 验收 D0；
  - 负责人确认桌面工程位置和应用标识（[D1_PLAN.md](reviews/student-practice-w6-20261218/d0/D1_PLAN.md) §2）；
  - 同意先修 C1；
  - 授权提交并推送本分支。
- **修订估算**：D0 之后还需 30–47 人日（不含外部审核和试点日历）。

## 2026-12-18 — W5 M2 桌面启动复查

- 先读 [M2 验收报告与复跑步骤](reviews/student-practice-w5-20261218/CODEX_W5_M2_MAC.md)。本次只增补报告、测试和交接，沿用独立分支 `codex/student-practice-w43-w5-review-20261218`。待测产品版本固定为 `5359d306`，可在完整克隆中用 `git rev-parse HEAD` 确认资料提交。公开记录不包含个人路径、业务数据或日常浏览器信息。
- 在仓库根目录按报告设置依赖后，先跑 `"$P" -B "$J/w5_m2_shortcut.py"`。本机退出 1，学习桌和极简对照均报快捷方式写入失败、独立窗口关闭。极简应用的浏览器模式仍可用。两者共用图标、测试来源和写入限制。请分别评估 Chrome 启动方式、应用包生成和产品实现。未在系统图标上完成真实重开。
- 本次整理后另跑 `w5_m2_mac.py`、`w5_m2_restart.py`、`w5_m2_exam.py`、`w5_m2_words.sh`、`w5_cold_start.sh` 均通过，详见报告。仅合成身份、回环服务及临时归档。未发布、部署或接入真实微信，止于 W5。下一步先给出独立诊断和最小验证建议。

## 2026-12-18 — 学生客户端 W4.3 补修与 W5 独立审阅

- 分支 `codex/student-practice-w43-w5-review-20261218` 从 Claude 的 `c43d5daa` 开出。先读 [Claude 审阅说明](reviews/student-practice-w5-20261218/CLAUDE_REVIEW.md)和[单账号真机验收单](reviews/student-practice-w5-20261218/DEVICE_CHECK.md)。工作目录由 `git rev-parse --show-toplevel` 确定，交接提交用 `git rev-parse HEAD` 核对。独立克隆需保留历史。公开记录省略本机路径和私有环境明细。
- `4b572167` 为 W4.3 补修与回归，`34f95693` 为 W5 试点安装及测试。相对基线的 32 个非文档文件与本机验收清单完全一致。交接提交仅增加文档及复核脚本。无需合并主干即可复跑。在干净工作树按审阅说明设置 Python 和 Node 路径，禁止使用业务环境文件。
- W4.3 补修版原六项 Chrome 6/6。W5 的 `codex_w5_verify.py --mode compat --mode mock --mode chrome --mode webkit --mode window` 退出 0。原网页与小程序请求结构对照关停 34 组、开启 31 组，无新增差异。模考前后各 115/115，浏览器各 12/12。独立窗口试过作业、换号、模拟扫码和草稿恢复。执行命令见审阅说明，完整的 W4 旧库测试需要 `c070463f`。
- 安装能力默认关。基于临时配置的安装、浏览器模式重开、移除和单独的独立窗口检查已过。系统图标直接重开独立窗口未验通。移动真机、微信真机、生产代理未验。仅分支审阅，未合并、部署、操作生产库或密钥，未上传、提审、发布小程序。请先交叉审阅并给出结论，不做下一阶段。

## 2026-12-17 23:56 — W4.3 六项修复（Claude 云端会话，待 Codex 独立验收）

- **分支**：`claude/w4-3-fixes`，从 `codex/w4-3-handoff-20261217@57ef3c18` 开出，业务基线 `c070463`。推送后以远端分支为准。
- **没做的**：
  - 没有进入 W5，没有合并 main，没有部署；
  - 没有上传、提审或发布小程序；
  - 没有连接生产库或真实账号，没有处理线上密钥；
  - 没有改动三个 Codex 复测脚本；
  - 没有增加任何家长功能。
- **提交**（每项都先写回归测试、确认修复前失败，再修复）：
  - `0b3fd68` 第 1 项：网页学习周报只供阅读，家长版不含作答入口和学生凭据；教师版改为只读入口；
  - `2c8c782` 第 3 项：自主练习只认明确来源（`own_practice`），作业和自主的轮次、回读互不影响；
  - `b435904` 第 5 项：剑桥听读自主交卷不再完成同日作业，只有有效作业入口才计入作业；
  - `da48468` 第 6 项：每次真实机经交卷追加一条 `PracticeSubmissionAttempt`，重发回放原回执；历史可按次只读复盘；
  - `3457ad0` 第 2 项：交卷回包给出下一轮草稿键，原页可重练，刷新续答；
  - `34e4a56` 第 4 项：小程序确认收到 `used`、504、5xx 或不完整回答时如实提示，保留核实途径；
  - `d45622c` 第 1 项补充：周报测试固定报告日期，不再在北京时间 00:00–08:00（UTC 机器）失败；
  - 最后一个提交：报告与交接。
- **交付报告**：[CLAUDE_W4_3_REPORT.md](reviews/student-practice-w4-20261217/CLAUDE_W4_3_REPORT.md)，含六项前后对照、修复前失败证明、调整的旧测试、旧库与旧客户端兼容、未验证项、风险和回退方法。
- **验证**：
  - `codex_w4_3_recheck.py`：`c070463` 退出 1（0/6）；`34e4a56` 和 `d45622c` 都退出 0（`W43_COMPLETE 6/6`）。
  - `codex_w4_2_recheck.py HEAD`、`codex_w4_recheck.py HEAD`：都退出 0。
  - 新测试放到 `c070463` 代码上运行全部失败（两个守护项除外），修复后全部通过。新模块已纳入 CI：`test_parent_report_links_app`、`test_cambridge_self_practice_app`、`test_jijing_attempt_history_app`。
  - 本地完整 CI（`ci.yml` 全部步骤，`TZ=UTC`）在 `34e4a56` 上 29/29 通过。`d45622c` 只改测试，含它的 CI 步骤复跑通过。
  - `qr_e2e.py`、`compare_task_links.py HEAD`、W2 `access`、W3 `coverage`/`contracts`/`browser` 都通过。
  - 全部 222 个测试模块在 `c070463` 和 `HEAD` 上各跑一次，失败集合对比后没有新增失败。唯一差别是一个既有的时间相关测试（`test_cambridge_same_day_retry` 的历史重交一项），它在基线上同样失败，不在 CI 中。
  - 旧库验证：`c070463` 建库 → HEAD 启动两次 → 再用 `c070463` 启动，读写和计数都正确（报告“旧库、重复启动与回退”）。
  - Ruff 166 条，与基线相同；`git diff --check`、actionlint 通过。
- **数据库**：没有表结构变更。
- **上线前需要人工知道**：
  - 剑桥和机经的自主练习今后只复用学生自己的记录：`homework_role="self"` 的行，或没有标记、由学生本人账号建的旧行。老师建的旧行不再被自主交卷复用。
  - 机经今后每次交卷都多写一条 attempt 和一条轮次行，汇总行照旧。
  - 旧页面没有轮次时，同一天交同样答案只记一次。
  - 小程序第 4 项上传新版本后才生效，后端没有依赖。
  - 其余事项（部署顺序、开关与名单、`workers=1`、AppSecret 轮换）同 W4 一节。
- **范围外，交 Codex 判断**：周报的一周以服务器本地日期结束，任务按北京日期记；若生产是 UTC，北京时间 00:00–08:00 打开周报看不到当天任务（既有行为，未改）。
- **本节取代 W4.2 一节“范围外”的三条**：家长报告的 token 链接、剑桥自主入口选中作业、同步后不刷新继续作答，都已在本轮修复。
- **未验证**：
  - 微信真机扫码，以及手机、实体 iPad、Mac 浏览器；
  - WebKit（W4.3 `--browser webkit`、W3 `devices`）；
  - W2 `login`（需要从未入库的 `static/brand/atlas/schools.json`）；
  - 生产数据库，包括旧自主行 `created_by` 的实际分布。
- **下一步**：Codex 独立验收 `claude/w4-3-fixes`，之后再安排真机验证和试点决定。

## 2026-12-17 22:11 — W4.2 七项修复（Claude 云端会话，待 Codex 独立验收）

- **分支**：`claude/w4-2-fixes`，从 `codex/w4-2-handoff-20261217@f6c8db51` 开出（其基线是 W4.1 的 `be92800`），推送后以远端分支为准。
- **没做的**：
  - 没有进入 W5，没有合并 main，没有部署，没有上传、提审或发布小程序；
  - 没有连接生产库或真实账号，没有处理线上密钥，没有使用真实学生数据；
  - 没有改动 `codex_w4_2_recheck.py` 和 `codex_w4_recheck.py`。
- **提交**（每项都先写回归测试、确认修复前失败，再修复）：
  - `ab56fda` 第 1 项：自主机经练习只复用 `homework_role="self"` 的任务，不再完成同日同篇教师作业；
  - `29a0010` 第 5 项：机经页不再批量删除旧格式草稿，旧值原地保留、不读不恢复；
  - `afc0ff3` 第 6 项：课堂、教师查看、作业未确认、未登录四种不保存的页面如实显示“不保存进度”；
  - `c40826e` 第 2 项：重练后刷新恢复本轮新输入，不再被上次提交覆盖；
  - `fc5493b` 第 7 项：扫码请求记录由谁结束（`ended_by`），服务器撤销时电脑提示“二维码已失效”；
  - `8ddfa76` 第 4 项：小程序确认请求在途时倒计时到 0 不清码，断网后“重试取消”仍能问清结果；
  - `74661eb` 第 3 项：剑桥听力和阅读教师入口只带任务号，凭教师会话和任务权限进入只读试卷；
  - 最后一个提交：报告与交接。
- **交付报告**：[CLAUDE_W4_2_REPORT.md](reviews/student-practice-w4-20261217/CLAUDE_W4_2_REPORT.md)，含七项前后对照、修复前失败证明、行为变化、未验证项和范围外发现。
- **验证**：
  - `codex_w4_2_recheck.py`：`be92800` 退出 1（七项全部复现），`HEAD` 退出 0。
  - `codex_w4_recheck.py HEAD`：退出 0。
  - 新增和改动的测试在修复前的代码上运行均失败（守护项除外），修复后全部通过；新模块 `test_jijing_self_practice_app.py`、`test_jijing_page_drafts.js` 已加入 CI。
  - 本地按 `ci.yml` 跑完整 CI：29/29 通过。首轮因第 3 项改动两份试卷模板，考试模板字节对照失败；测试改为保留审定 SHA、只映射这几行，已并入 `74661eb`。
  - `qr_e2e.py` 15 项、`compare_task_links.py HEAD`、W2 `access`、W3 `coverage`/`contracts`/`browser` 通过。W2、W3 用 scratchpad 里合成的静音 MP3（`PRACTICE_AUDIO_DIR`），不入库。
  - Ruff 全仓 166 条，与基线相同；`git diff --check`、actionlint 通过。
- **本节取代 W4.1 一节中的两条**：
  - “旧格式机经草稿在首次打开时被删除”已改为：不删除、不读取、不恢复。
  - “整套 Test 的‘打开整套’按钮仍带学生凭据”已在第 3 项修复。
- **上线前需要人工知道**：
  - `practice_qr_login` 表新增 `ended_by` 列，应用启动时自动 `ALTER TABLE` 补上（已用旧表结构测试，未在生产库执行）。
  - 机经自主练习今后在历史里显示为“自主练习”。上线前已存在的自主练习行不改，上线当天同篇再练会新建一行。
  - 小程序第 4 项的改动只有上传新版本后才生效，后端无依赖。
  - 其余上线前事项（部署顺序、开关与名单、`workers=1`、AppSecret 轮换）同 W4 一节。
- **未验证**：
  - 微信真机扫码，以及手机、iPad、Mac 浏览器；
  - W3 `devices`（容器里没有 WebKit）；
  - W2 `login`（需要从未入库的 `static/brand/atlas/schools.json`）；
  - 生产库补列。
- **范围外，交 Codex 判断**：
  - 剑桥自主练习入口仍可由自由 URL 选中当天已有作业（`practice_rounds.bind_task` 的既有设计）；
  - 家长报告页仍展示带 token 的作业链接；
  - 交卷同步后不刷新、继续作答，会写在旧轮次的键下。
- **下一步**：Codex 独立验收 `claude/w4-2-fixes`，之后再安排真机验证。

## 2026-12-17 20:45 — W4.1 六项修复（Claude 云端会话，待 Codex 再次验收）

- **分支**：`claude/w4-1-fixes`，从 `codex/w4-1-handoff-20261217@3783323f` 开出（其基线是 `bcbe5e1`），已推送。
- **没做的**：
  - 没有合并 main，没有部署，没有上传或发布小程序；
  - 没有连接生产或真实账号，没有处理线上密钥；
  - 没有进入 W5。
- **提交**（每项都先补回归测试、确认修复前失败，再修复）：
  - `4c822d8` 换号后作废扫码请求；
  - `dc835d7` 启动时撤销未完成的扫码请求；
  - `8555880` 小程序取消按真实结果提示，防转发提醒移到确认按钮上方；
  - `f1ce580` 教师二级明细只读、权限统一；
  - `e0c0a23` 教师预览补全表格、共享选项和题图；
  - `44eb1f8` 机经草稿按账号、作业或轮次、材料版本隔离；
  - `8458ea5` 预览空格位题号两侧留空格（只影响显示）；
  - 最后一个提交：报告与交接。
- **交付报告**：[CLAUDE_W4_1_REPORT.md](reviews/student-practice-w4-20261217/CLAUDE_W4_1_REPORT.md)，含六项前后对照、新增测试、行为变化和未验证项。
- **验证**：
  - Codex 的 `codex_w4_recheck.py`：`bcbe5e1` 退出 1，`HEAD` 退出 0，六个标记都达到目标。
  - 新增回归测试 15 项：扫码登录 +2、小程序 +5、教师预览 +4、机经草稿 4（新模块，已加入 CI）。
  - 本地按 `ci.yml` 跑全部步骤：29/29 通过。首轮发现 `test_exam_sprint_store` 只执行路由函数本身，需要为新依赖补一个桩，已在 `44eb1f8` 补上，断言不变，复跑通过。
  - 任务书基线：`run_tests` 5 个模块共 21 项、wx-media 4/4、`git diff --check`、`w2 access` 通过；`w3 check` 的 coverage、contracts、browser 通过，devices 因容器里没有 WebKit 未跑，与上一轮相同。
  - W4 浏览器验收 `qr_e2e.py`：15 项仍全部通过。
- **上线前需要人工知道**：
  - 每次应用启动会作废未完成的扫码请求，最长影响 120 秒内正在进行的登录，学生刷新二维码即可。
  - 旧格式机经草稿在首次打开时被删除，不迁移；匿名自主练习和课堂模式不再在浏览器里保存草稿。
  - 其余上线前事项（部署顺序、开关与名单、`workers=1`、AppSecret 轮换）同上一节。
- **范围外、保持原样**：任务列表里整套 Test 的“打开整套”按钮仍链接到带学生凭据的作答页，请 Codex 判断是否一并改成只读。
- **未验证**：
  - 微信真机的扫码、确认和取消提示；
  - 微信内嵌页里 localStorage 的实际隔离；
  - iPad 与 Mac 浏览器；
  - `w3 devices`（容器里没有 WebKit）。
- **下一步**：Codex 独立验收 `claude/w4-1-fixes`，之后再安排真机验证。

## 2026-12-17 18:55 — W3.1 旧入口修复与 W4 小程序扫码登录（Claude 云端会话，待 Codex 验收）

- **分支**：`claude/w4-development`，从 `codex/w4-handoff-20261217@c1e7cd07` 开出（其基线是 `c62bf01`）。已推送到 GitHub。
- **没做的**：
  - 没有合并 main 或 codex 分支，没有部署；
  - 没有上传、提审或发布小程序；
  - 没有连接生产、真实账号或真实微信，没有处理线上密钥。
  - 云端容器会被回收，以本分支已推送的提交为准。
- **提交**：
  - `a5e39cf` 教师只读预览；
  - `6bfde31` 旧机经链接恢复页，确认作业后才能作答；
  - `efbc0d3` 共享的会话与学习桌名单函数（行为不变）；
  - `159f4c4` 小程序扫码登录网页（默认关闭）；
  - 最后一个提交：交付报告、浏览器验收脚本、截图与本交接。
- **交付报告**：[CLAUDE_W4_REPORT.md](reviews/student-practice-w4-20261217/CLAUDE_W4_REPORT.md)，内含权限边界、开关、接口、测试覆盖、复跑命令、五张脱敏截图和剩余风险。
- **验证**：
  - 任务书基线全部通过：`run_tests` 5 个模块、wx-media 4/4、`git diff --check`、`w2 access`、`w3 check` 的 coverage/contracts/browser。
  - `w3 devices` 没跑：容器里没有 WebKit，需要在 Mac 上复跑。
  - 新增测试：教师预览 5 项、任务链接 6 项、扫码登录 18 项、小程序与网页脚本 8 项、浏览器验收 15 项检查，二维码可以解码。
  - 本地按 `ci.yml` 跑全部步骤：29/29 通过。
  - GitHub CI（run `50036550478`，`daa77d2`）：test、account-provisioning（含扫码登录步骤）、task-planner 通过。lint 是 advisory，仍失败，属于既有问题：全库 ruff 报错基线和 HEAD 都是 166 条，本轮新增文件 check 与 format 都干净。
  - Codex 的 `compare_task_links.py HEAD`：STAFF 四项都是 200；学生旧链接显示恢复页，读回和交卷仍是 403。
- **开关**：
  - `PRACTICE_QR_LOGIN_ENABLED=1` 时开启，默认关闭。
  - 另外还需要 `PRACTICE_DESK_ENABLED=1`，并且账号 ID 在 `PRACTICE_DESK_USER_IDS` 名单里。
  - 停用：删掉这个变量后重启。未兑换的请求随即失效，已登录的会话不受影响。
- **上线前（Git 之外，需要人工）**：
  1. 部署后核对 `practice_qr_login` 表已经建好（启动时自动建表）。
  2. 试点时设置上面的开关，名单只放核实过的账号，保持 `workers=1`（限流计数在进程内存里）。
  3. 先部署后端，再用开发者工具上传小程序。旧后端会让新入口隐藏，所以顺序反了也不会出错。
  4. 微信 AppSecret 兜底值的轮换，仍按上一节执行。
- **真机未验证**：
  - `wx.scanCode` 的实际识别和确认页排版；
  - iPad 和 Mac 浏览器；
  - 微信内置浏览器打开登录页。
  - 截图 4 是模拟渲染，已标注。
- **待决定**：远程转发二维码的钓鱼风险，目前靠两端核对码、提示和 120 秒有效期来缓解。是否改成在手机上输入核对码，请负责人决定。
- **下一步**：Codex 独立验收本分支。真机试点和 W5 不在本轮。

## 2026-12-17 15:53 — W0–W3 远端审阅与修复（Claude 云端会话，未合并、未部署）

- **分支**：`claude/loving-gates-ie47p2`，从 `codex/student-practice-wechat-login-20261217@0e16007e` 开出，审阅基线 `675e9426`。用户授权提交并推送到这个分支，已推送到 GitHub。
- **没做的**：没有合并 main 或 codex 分支，没有部署，没有改动、上传或发布小程序，没有连接生产服务、使用真实账号或生产数据。云端容器会被回收，本次工作只以这个分支上已推送的提交为准。模考对照和归属查询压测用的临时脚本没有提交，结果已写进审阅文档，需要时可按文档描述重做。
- **审阅结论**：逐项说明在 [CLAUDE_REVIEW_20261217.md](reviews/student-practice-w3-20261216/CLAUDE_REVIEW_20261217.md)。原结论"不建议合入"的四个阻断点已修复：
  - 门禁顺序（`11ff74a`）
  - `wrong_numbers` 的含义（`6f90077`）
  - 旧课堂标记（`94ac49e`）
  - CI 一个失败就遮住后续步骤（`2858a6b`）
  REMOTE_REVIEW 要求保持原返回值的两条用例，不改期望即通过。
- **其余提交**：
  - `929fbb0` 考试模板哈希：有 Chromium 真实模考的基线对照证据。
  - `06f10a6` 任务归属查询：加部分索引 `ix_task_practice_student_id` 并改写查询。
  - `b2efc56` 修复 `11ff74a` 引起的抽取测试失败。
  - `ec58170`、`5a9ca06` 课堂口令：加尝试次数限制，删除默认值。
  - `b119891` 只读的任务可见性对比脚本。
  - `44d5059` 无权访问页登录后回到原链接。
  - `2105a3a` 学习桌"最近练习"不再逐条查询任务。
  - `ea0dd4b` lint 格式检查不再被跳过。
  - `0f4057b` 测试排版；最后一个提交是审阅文档与本交接。
- **验证**：
  - 本地按 `ci.yml` 跑 test、account-provisioning、task-planner 的全部步骤：`ea0dd4b` 上 28/28 步通过，`5a9ca06` 之后重跑了受影响的测试。
  - REMOTE_REVIEW 复测：`w2 access`、`test_practice_wx_media.js` 4/4、`w3` 的 coverage/contracts/browser（Chrome 158）、`regress.py` 132 项均通过（`5a9ca06`）。
  - `w3 devices` 没跑，环境里没有 WebKit。
  - GitHub CI：运行 50003658126（`5a9ca06`）test、account-provisioning、task-planner 全部通过；lint 是建议性检查，存量问题照旧失败。
- **上线前（Git 之外，需要人工）**：
  1. 服务器环境设置至少 8 位的随机 `CLASSROOM_PASSCODE`。代码里已经没有默认值，不设的话课堂模式关闭。
  2. nginx 的 7 个受保护目录必须经过 Flask 鉴权。
  3. 通知老师课堂用法的变化：开课堂会登出当前账号，旧的免输口令失效，课堂 8 小时过期。
  4. 部署后核对 `ix_task_practice_student_id` 索引已建立。
  5. 在 Mac 上对生产库副本跑 `scripts/audit_practice_task_visibility.py`。
- **安全（基线就有，与本分支无关）**：GitHub 仓库是公开的。
  - `config.py` 里的微信小程序 AppSecret 兜底值需要到微信公众平台重置，新值只放服务器环境变量，再删掉代码里的兜底值。
  - 确认生产设置了随机的 `SECRET_KEY`。
  - 任何文档都没有写出密钥的值。
- **待决定**：
  - 题型专项 token 链接和 7 天热榜阅读，是否恢复成凭链接打开；
  - 课堂开房用口令，还是只允许已登录老师开房；
  - 词汇模块是否保留姓名入口；
  - 教师页账号监视脚本的范围；
  - 删除查看时自动重新判分是否有意；
  - 登录页地图是否拆成单独的 PR。
- **下一步**：由用户或 Codex 决定是否把本分支并入 codex 分支（可整体合并或逐个 cherry-pick），再走正常的合入和部署流程。微信扫码登录还没开始。

## 2026-12-15 16:51 — 第四次复审，旧版复习入口与继续复习断言

- 实施树 `/Users/zhouxin/Desktop/studytracker/.tmp/vocabulary-no-zh-input-20261215`，`codex/vocabulary-no-zh-input-20261215` 以 `ee9786080abf1a532ecce43136b7bfe09c1a9c62` 为基线。原仅两份本地交接未暂存，无未跟踪，保留原内容。代码 `654c80fdefe9394b7550cb12f17024d7ed6375ff` 在 `api/vocab_review.py` 将 GET /due 接到与 /today 相同的版本兼容逻辑，在 `tests/test_vocabulary_autonomous_review.py` 扩展已有跨设备测试。另提交本节及日志、[复核说明和五轮累计差异](reviews/vocabulary-no-zh-input-20261215/README.md)、[微信一行断言](reviews/vocabulary-no-zh-input-20261215/wechat-due.patch)。只授权推送原审查分支。
- 执行 `../../.venv/bin/python -B /Users/zhouxin/.codex/skills/studytracker-release-check/scripts/snapshot.py --repo /Users/zhouxin/Desktop/studytracker/.tmp/vocabulary-no-zh-input-20261215 --ref origin/main --feature origin/codex/vocabulary-no-zh-input-20261215`，本地 origin/main 为 `5cfb0df536146297346e12a1411c9d53e56f026d`，审查分支为 ee978608，开始时与 GitHub 一致。部署工作流仅推送 main 时触发。此次未合主线、部署后端或网页、写生产库、修改线上服务。未查生产运行版。微信未上传、提审或发布。
- `../../.venv/bin/python -B -m unittest tests.test_vocabulary_autonomous_review.AutonomousVocabularyReviewTest.test_continue_previous_batch_hides_cross_device_forgot_only_from_old_wechat` 扩展后先复现 GET /due 不传标记和传字符串 true 均返回待订正，修复后与 /today 一致。核验旧端查看后新版 GET 带 1 仍能订正，并核对 POST /continue 布尔值分流、批次号、重试状态、已答及剩余数量。/legacy-due 只列到期状态，未改动。两棵小程序目录执行 `rg -n 'vocabulary-review/due|vocabulary/due' miniprogram` 均无匹配，已安装旧版是否曾调用未知。
- 实施树 `../../.venv/bin/python -B -m unittest discover -s tests -p 'test*vocabulary*.py'` 542 项、`../../.venv/bin/python -B -m unittest discover -s tests -p 'test_dictation_answers.py'` 13 项、`node --test tests/test*.js` 740 项、`../../.venv/bin/python -B ../../artifacts/vocabulary-no-zh-input-20261215/forgot/verify-wechat.py` 8 组均通过。存量资源及弃用警告仍在。`../../.venv/bin/ruff check api/vocab_review.py tests/test_vocabulary_autonomous_review.py --output-format concise` 仅 I001，与 `git show ee978608:api/vocab_review.py | ../../.venv/bin/ruff check --stdin-filename api/vocab_review.py --output-format concise -` 相同。未修改网页，未重跑浏览器。
- 微信树 `/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，比缓存 origin/main 落后 231。原/现 77 M、38 ??、无暂存。仅改原 ?? 的 `tests/test_vocabulary_forgot_client.js` 和原 M 两份交接，微信业务代码未改。执行 `node --test tests/test_vocabulary_forgot_client.js` 的 47 项含在 `node --test tests/test*vocab*.js` 的 91 项中，均通过。`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest discover -s tests -p 'test_miniprogram_vocabulary_learning.py'` 17 项、同命令 `-p 'test_miniprogram_input_visibility.py'` 3 项通过。复习页 WXML 和 ESLint 未定义变量检查同 16:19 命令通过。完整微信树仅本机，未提交或推送此树。
- 资料树 `/Users/zhouxin/Desktop/studytracker`，`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，比缓存 origin/main 落后 253。原/现 8 M、28 ??、无暂存。仅追加交接和原未跟踪的 `artifacts/vocabulary-no-zh-input-20261215/due/`，含 `wechat-due.patch` 一行测试增量、`wechat-choices.patch` 11 文件累计和 `wechat-choices.sha256` 校验，上级 `{desk-before,wechat-before}.txt` 分列两树状态。下次按 README 复核，真机与生产未验证。另获授权后先核验匹配后端，再编译和真机验收微信。

## 2026-12-15 16:19 — 第三次复审后核对微信五处批次入口（独立分支，未上线）

- 用户确认阅读、听力、写作目标的中文选择题选错和忘词均保留点选订正，点对一次可继续，原有两次尝试上限不变，短组也再测一次，首答计分。只授权推送原审查分支。实施树 `/Users/zhouxin/Desktop/studytracker/.tmp/vocabulary-no-zh-input-20261215` 的 `codex/vocabulary-no-zh-input-20261215` 基于 `3a28a6543cb1cc12837b514a03f803607d2e619b`，代码 `c6738cf871997abc06b0fca5f9894dfa173ba922` 改 `api/vocab_review.py` 和 `tests/test_vocabulary_autonomous_review.py`。原仅两份交接未暂存，无未跟踪，保留历次本地记录，仅提交本节和对应日志、[审查说明及 11 文件累计差异](reviews/vocabulary-no-zh-input-20261215/README.md)、[B 组新增两文件补丁](reviews/vocabulary-no-zh-input-20261215/wechat-continue.patch)。
- 微信固定树 `/Users/zhouxin/Desktop/studytracker-release` 的 `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，相对缓存 origin/main 落后 231，原/现 77 M、38 ??、无暂存，仅叠加原 M 的 `miniprogram/pages/student/vocabulary-review/index.js` 和两份交接、原 ?? 的 `tests/test_vocabulary_forgot_client.js`。运行 `grep -rn 'vocabulary-review/' miniprogram`，四处 GET 均带能力标志。POST /continue 也可能恢复另一台设备已开始的下一批。原页面未传标志，原接口会向旧端返回待订正。新后端对仅查看的旧端隐藏忘词订正且不取消新端状态，微信传布尔真并复用恢复逻辑定位待订正题。
- 资料树 `/Users/zhouxin/Desktop/studytracker` 的 `main@6ded77d24586327ad94e151e172ae4811b4a2eed` 相对缓存 origin/main 落后 253，原/现 8 M、28 ??、无暂存。本轮仅追加两份交接并在原未跟踪的 `artifacts/vocabulary-no-zh-input-20261215/continue/` 保存 `wechat-continue.patch` 两文件增量、`wechat-choices.patch` 四轮累计、`wechat-choices.sha256` 十一文件校验和 `compare-short-group.py` 合成对照脚本。上一级 `{desk-before,wechat-before}.txt` 分别记录资料树和微信树完整状态。微信树校验请改用本轮清单，勿重复套用补丁。
- 综合目标统计按版本对比。实施树 `../../.venv/bin/python -B - < ../../artifacts/vocabulary-no-zh-input-20261215/continue/compare-short-group.py` 固定同一词两题，替换 a069861c 和当前的 `_set_retry_questions`，第一题错后订正，其余答对。首答均为 1/2，主再测数 0→1，`deferred_review_count` 1→0，`weak_word_ids` 长度 1→0。订正过的题进入主再测时不再要求五题间隔，关联维度仍有间隔和次数限制。暂不调整薄弱标记。切换前后待复习和薄弱词的减少不能直接解释成首答提升。未改不同干扰项之间的相似性筛选。
- 实施树 `../../.venv/bin/python -B -m unittest tests.test_vocabulary_autonomous_review.AutonomousVocabularyReviewTest.test_continue_previous_batch_hides_cross_device_forgot_only_from_old_wechat` 修改前复现旧端返回待订正，改后通过。`../../.venv/bin/python -B -m unittest discover -s tests -p 'test*vocabulary*.py'` 542 项、`../../.venv/bin/python -B -m unittest discover -s tests -p 'test_dictation_answers.py'` 13 项、`node --test tests/test*.js` 740 项、`../../.venv/bin/python -B ../../artifacts/vocabulary-no-zh-input-20261215/forgot/verify-wechat.py` 8 组通过。原资源及弃用警告仍在。`../../.venv/bin/ruff check api/vocab_review.py tests/test_vocabulary_autonomous_review.py --output-format concise` 仅 I001，`git show 3a28a654:api/vocab_review.py | ../../.venv/bin/ruff check --stdin-filename api/vocab_review.py --output-format concise -` 同样存在。未改网页，本轮未重跑浏览器测试。
- 微信树实际运行 `node --test tests/test*vocab*.js` 91 项、`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest discover -s tests -p 'test_miniprogram_vocabulary_learning.py'` 17 项、同命令 `-p 'test_miniprogram_input_visibility.py'` 3 项通过。执行 `(cd miniprogram && /Applications/wechatwebdevtools.app/Contents/Resources/app.asar.unpacked/node_modules/wcc-exec/wcc -d pages/student/vocabulary-review/index.wxml > /dev/null)`、`"$HOME/.npm/_npx/6dd5ed8b79486459/node_modules/.bin/eslint" miniprogram/pages/student/vocabulary-review/index.js --no-eslintrc --env es2021 --env node --rule no-undef:error --global wx --global Page --global Component --global App --global getApp --global getCurrentPages` 通过。模拟 wx.request 验了四处 GET 和继续复习 POST。临时副本最初缺图标，补入原有图标后通过，固定树图标未改动。
- 未合并、部署后端或网页、写生产库或更改线上服务。微信固定树未 commit/push、上传、提审或发布。未真机或生产验证。下一步按 README 对照两组增量复核。取得另外的上线授权后先部署验证后端，再从微信固定目录重编译并真机核对旧版和新版跨设备继续复习。

## 2026-12-15 13:47 — 背词第二次复审修复（独立审查分支，未上线）

- 实施树 `/Users/zhouxin/Desktop/studytracker/.tmp/vocabulary-no-zh-input-20261215`，`codex/vocabulary-no-zh-input-20261215` 从 `a069861cf234a06ec009053bf50a2315fdbee368` 继续。上一轮验证的业务与测试文件已逐字节核对并提交为 `ce2801b9680516b167464e413f537f7422765d81`，执行 `git diff --name-only a069861c ce2801b9` 可见 18 个文件，包含新增的 `services/vocabulary_meaning_choices.py`。提交前 20 M、1 ??，含两份本地交接。保留以前未暂存的交接，仅同步本节、工作日志新条目及[审查说明](reviews/vocabulary-no-zh-input-20261215/README.md)和[微信本轮 4 文件补丁](reviews/vocabulary-no-zh-input-20261215/wechat-compat.patch)。
- 微信点“忘了”后是否订正取决于新能力标志，原有普通订正标志不会开启此流程。新版分组选错中文与忘词均需订正。修复过期词义编号、短组再测和首次订正留痕，语境选义也排除同词、重叠和包含义项。无字面重合的近义词仍可能产生歧义。成绩仍只看首答。
- 资料树 `/Users/zhouxin/Desktop/studytracker` 的 `main@6ded77d24586327ad94e151e172ae4811b4a2eed` 有 8 M、28 ??、无暂存，保留本机交接和 `artifacts/vocabulary-no-zh-input-20261215/compat/` 验收材料。微信固定树 `/Users/zhouxin/Desktop/studytracker-release` 的 `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90` 有 77 M、38 ??、无暂存。微信本轮改动两个学习和复习页面脚本、两项客户端测试和本地交接，完整候选仅在固定树。审查分支提供三个阶段累计 11 文件差异及本轮单独增量，勿重复应用。
- 本机实施树 `../../.venv/bin/python -B -m unittest discover -s tests -p 'test*vocabulary*.py'` 541 项、`../../.venv/bin/python -B -m unittest discover -s tests -p 'test_dictation_answers.py'` 13 项、`node --test tests/test*.js` 740 项通过，Chromium 和 WebKit 普通及减少动态效果均通过。微信树 `node --test tests/test*vocab*.js` 89 项、Python 20 项、WXML、未定义变量检查及跨端 8 组通过。实施树改动的 Python 文件有 4 项与 a069861c 相同的旧 Ruff 告警，无新增。
- 本轮仅授权推送独立审查分支。未合主线、部署后端或网页、改生产数据库或外部服务，微信未上传、提审、发布。下一步从上次审查点比对代码和微信增量。上线需另获授权，先验后端和网页，再在微信固定目录重编译并验新旧版本。未做真机和生产验证。

## 2026-12-15 12:03 — 背词忘词订正与审查修复（独立分支，未上线）

- 实施树 `/Users/zhouxin/Desktop/studytracker/.tmp/vocabulary-no-zh-input-20261215`，`codex/vocabulary-no-zh-input-20261215` 从 `78eb76d7f2974372f60a6a7dc2d9168685ce9f5f` 继续。代码提交 `d28992196b57b42657daae1dc20920660def445e` 包含 19 个文件，精确清单见 `git show --name-only --format= d2899219`。原有未暂存 `docs/{CODEX_HANDOFF,WORKLOG}.md` 两份，无未跟踪，保留前两段本机交接。新增本轮交接及 [微信开发者工具固定目录的 11 项累计差异](reviews/vocabulary-no-zh-input-20261215/README.md)。仅授权推送独立审查分支。
- 有订正能力的学习/复习客户端点“忘了”进入待订正，首答仍记未掌握。学习短组在组末再测一次，中文选项换位置，重复忘词不会无限再测。自主复习有提示时批末先回想再翻答案，不写第二份成绩。旧客户端和历史已推迟的记录照旧。按服务器编号判分和记录 `choice`，兼容长释义原文和旧题，排除同词异词性、共同义项，用基础词库补足新小词书的选项。旧题已冻结的选项不改写。无字面重合的近义项仍可能有歧义，文字提交无法辨别旧版点选和手输。未调整通过线、报表聚合或掌握度进阶规则。暂无线上切换时间。
- 微信树 `/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，相对缓存 origin/main 落后 231，原/现 77 M、38 ??、0 暂存。增量改动原 M 的 `miniprogram/pages/student/vocabulary-{learning,review}/index.{js,wxml}`、`miniprogram/utils/vocabulary-interaction.js`、两份交接及原 ?? 的 `miniprogram/utils/vocabulary-review-normalize.js` 和 `tests/test_vocabulary_forgot_client.js`。完整微信候选仅本机，未提交或推送此树。
- 资料树 `/Users/zhouxin/Desktop/studytracker`，`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，相对缓存 origin/main 落后 253，原/现 8 M、28 ??、0 暂存，只叠加两份交接及原未跟踪的 `artifacts/vocabulary-no-zh-input-20261215/forgot/`。该目录存储 `implementation-files.txt` 代码清单、`wechat-forgot.patch` 本轮微信增量、`wechat-choices.patch` 两轮微信累计增量、`wechat-choices.sha256` 结果校验、`verify-wechat.py` 合成跨端验证脚本、`{chromium,webkit}-word-forgot-recall.png` 合成界面。原两树完整状态清单在上一级 `{desk-before,wechat-before}.txt`，已与 `git -c core.quotepath=false status --short --branch` 比对。补丁仅供验收，勿重复套用。
- 实施树执行 `../../.venv/bin/python -B -m unittest discover -s tests -p 'test*vocabulary*.py'` 535 通过（存量资源和弃用警告），`node --test tests/test*.js` 740 通过，`git diff --name-only 78eb76d7 d2899219 -- '*.py' | xargs ../../.venv/bin/ruff check` 及 `git diff --check 78eb76d7` 通过。设 `export PYTHON=/Users/zhouxin/Desktop/studytracker/.venv/bin/python OUTPUT=/private/tmp/studytracker-forgot.eCQXx9/browser NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"`，执行 `BROWSER_PATH="$HOME/Library/Caches/ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-mac-arm64/chrome-headless-shell" node docs/reviews/student-motion-20261214/browser.cjs` 和 `WEBKIT=1 BROWSER_PATH="$HOME/Library/Caches/ms-playwright/webkit-2336/pw_run.sh" node docs/reviews/student-motion-20261214/browser.cjs` 均通过。执行 `"$PYTHON" -B ../../artifacts/vocabulary-no-zh-input-20261215/forgot/verify-wechat.py` 8 组合成新旧看词、听音 6/700 字首答与订正均通过。
- 微信树用相同 PYTHON，`node --test tests/test*vocab*.js` 87 通过，`"$PYTHON" -B -m unittest discover -s tests -p 'test_miniprogram_vocabulary_learning.py'` 17 通过，`"$PYTHON" -B -m unittest discover -s tests -p 'test_miniprogram_input_visibility.py'` 3 通过，`(cd miniprogram && /Applications/wechatwebdevtools.app/Contents/Resources/app.asar.unpacked/node_modules/wcc-exec/wcc -d pages/student/vocabulary-learning/index.wxml pages/student/vocabulary-review/index.wxml > /dev/null)` 和 `"$HOME/.npm/_npx/6dd5ed8b79486459/node_modules/.bin/eslint" miniprogram/pages/student/vocabulary-{learning,review}/index.js miniprogram/utils/vocabulary-{interaction,review-normalize}.js --no-eslintrc --env es2021 --env node --rule no-undef:error --global wx --global Page --global Component --global App --global getApp --global getCurrentPages` 通过。执行 `shasum -a 256 -c /Users/zhouxin/Desktop/studytracker/artifacts/vocabulary-no-zh-input-20261215/forgot/wechat-choices.sha256` 11 文件一致，提取 README 唯一 diff 在微信树 `git apply --reverse --check -` 通过。
- 未合 main、未建 PR、未部署后端/网页、未写生产库、未上传/提审/发布微信。未验真机或生产，未复现外部评审容器的非词汇测试环境。下一步请在审查分支复核代码和 B 组增量，获独立上线授权后先部署匹配的后端与网页并验新旧题，再从固定目录重新编译、真机核验“忘了”、订正、长释义、重进与结算，按授权上传，记录各端实际切换时间。

## 2026-12-14 23:37 — 学生端动效分支审查、两处修复、完成动画改为 SVG+CSS（未合并、未部署）

- **来源**：Codex 分支 `codex/student-motion-20261214@45b9512b`（基线 main `b7da7572`）：任务首页状态动效、背词答题卡改版、精听播放状态、阅读定位与选项反馈、Motion/Lottie 完成奖励。原提交未写交接，本条补记。
- **本轮修复**（云端 Claude 会话，分支 `claude/youthful-davinci-18464y`，叠在 45b9512b 之上）：① 阅读同日重做再提交会重复弹“阅读任务完成”（阅读提交从不返回 `already_saved`）：`api_reading_test_submit` 新增 `newly_completed`（提交前任务不是 done），前端只按它判断；自主练习复用当日任务，同样只在首次完成时弹。② Lottie 播放器由 `import()` 加载 UMD 改为插入 `<script>`，并发奖励共享一次请求，加载失败后下次奖励可重试。③ 用户无设计师出 AE 动画，并请 Claude 代为制作：完成奖励改为内联 SVG + CSS（圆章弹出、光环扩散、对勾描绘、琥珀/青色火花，约 0.86 秒），删除 `lottie_light.min.js`、`LOTTIE-LICENSE.md`、`static/brand/practice_complete.json`；静止态即完整对勾，减少动效时直接显示，无网络请求。Motion 精简版保留。若要恢复 Lottie，回退该提交即可。
- **验证**：Node 全部 71 个测试文件通过（新增“已完成任务重做不再弹奖励”，旧判断下该用例失败）；Python 相关 19 项通过（新增首提 `newly_completed=true`、再提 `false`；同日重提断言 `false`）。全量 Python 有 11 failures + 10 errors，main 上同样出现（云端环境缺数据/依赖），非本分支引入。`docs/reviews/student-motion-20261214/browser.cjs` 在 Chromium 正常与减少动效两轮通过，运行方式：`OUTPUT=<截图目录> PYTHON=<装有 jinja2 的 python> NODE_PATH=$(npm root -g) node docs/reviews/student-motion-20261214/browser.cjs`；SVG 改版后同一脚本两轮再通过，并断言减少动效下无动画、对勾已画完。WebKit 未跑。
- **发布状态**：未合并 main、未部署、无生产访问。合并 main 即触发后端部署，模板、静态文件和接口字段同一次上线，无先后依赖。小程序无改动。
- **后续**：审查列出、尚未做的可选优化：`practice_motion.css` 把页面布局拆回各页 CSS；品牌青色收成变量；阅读模板里包 JS 的 Jinja 条件改成事件钩子；奖励提示移动端 154px 定位；`locate()` 对 `.bottom-bar` 空判断、`openReviewCard` 传 `currentQuestionId`；精听“完成本句听辨”先判 `response.ok`；`:has()` 老浏览器抽查；`browser.cjs` 移入 tests 并纳入 CI。

## 2026-12-10 08:36 — 历史未完成补做修复已上线，3项补发与只读回验成功

- **授权/完成**：用户再次明确真正未完成的历史内容应补做，并随后明确批准本次commit/push/deploy及3项补发。业务提交 `bf2d926a28983be52a11211bf53f5b6b1d6abfa2` 已推任务分支与main，实际部署已核验。08:35:46经正式 `followup_assign.check/publish` 新发布3项补做，08:36:11独立只读回验3/3；稳定键、源范围、Task/PlanItem、两类审计和祖先均符合清单。`check=done`表示已有发布收据，不是学生已完成作答。凌晨成功44项未重发，累计本次日安排47项（37补做+10新内容、20人）；另1项已有完成历史的新内容候选与2名学生的人工条件待办不在本次补发范围。
- **修复边界**：`task_daily_conflicts.py` 仅识别同学生、规范资源覆盖确有重叠、源与旧项均真实超过03:00截止、旧日期不晚于源日、无活跃学习安排的未完项；`task_daily_desk.py` 正式makeup路径局部处理冲突，历史集合/状态纳入锁内fingerprint，独立审计 `expired_unfinished_overlap_task_ids` 不写入补做祖先。new、待批改、已完成复习确认、当前/未来及待发安排的原限制保留。旧整套与单篇只处理当次覆盖，不扩大任务、不假记整套已完成。无schema/前端改动。
- **代码验证与CI**：118项唯一相关测试通过；旧实现20项冲突测试中6项预期失败复现问题。Ruff/Black四文件及diff-check通过，独立审查无阻断；额外合成验证同批P1/P2与旧whole共存、正确祖先，发布脚本合成3类型/5重叠/学生后续成绩变化/稳定收据/旧Task与PlanItem不变且网络0。精确命令和SHA见本修复树 `docs/reviews/makeup-unfinished-history-20261210/validation.json`。分支CI [48439345768](https://github.com/KB77GG/studytracker/actions/runs/48439345768) success，3业务job均success；既有全库lint advisory failure仍在，不宣称全库lint已清零。main同业务HEAD的CI [48440590804](https://github.com/KB77GG/studytracker/actions/runs/48440590804) 亦success，三个业务job全部success（全库lint仍既有advisory）；对应摘要分别保存branch-ci.json/main-ci.json。
- **部署实况**：[Deploy48440590562](https://github.com/KB77GG/studytracker/actions/runs/48440590562) success；08:34:21生产 `/root/apps/studytracker@bf2d926a28983be52a11211bf53f5b6b1d6abfa2` tracked clean，2服务SHA匹配，active/running/NRestarts0，公网及127.0.0.1:5002登录HTTP200。实际读取gunicorn.conf.py确认workers1/gthread/threads6/bind5002，并检查运行master只带1worker；退役planner仍inactive/disabled。首次检查器误以为参数在ExecStart内联而报false，随后按实际 `-c gunicorn.conf.py` 配置与进程验证通过；不是生产配置曾变坏。本轮仅常规部署重启，没有重模型推理、小程序改动/上传/提审/发布。
- **生产数据与备份**：新在线SQLite备份 `/root/backups/followup-makeup-resolution-20261210-7jj4g688/app.db`，371318784字节、0700目录/0600文件、quick_check=ok。同目录保存冻结脚本/manifest/progress/result。只通过正式服务写入3项，固定源、稳定草稿ID、管理员身份、写锁与幂等全保留。26条源及所有重叠Task/关联PlanItem逐列hash前后相同（不等同于全部答题子表逐行比较）；此前44项的学生/日期/幂等键/Plan关联不变，允许学生正常更新进度。独立readback使用mode=ro/query_only/拒DML，3/3正式check返回同一发布收据，0写尝试/0changes。无站外消息/催办；一次性automation保持已删除。
- **私有证据/执行**：本机 `/private/tmp/studytracker-followup-inspect-20261209/makeup-resolution/` 的 `publication-result.json`、`readback.json`、`结果-补发后.json`/`.md` 为当前学生明细，原overnight44清单及收据原样保留；目录0700、文件0600，不入Git。执行为 `ssh -o BatchMode=yes -o ConnectTimeout=10 root@47.110.45.193 /root/apps/studytracker/.venv/bin/python -B /root/backups/followup-makeup-resolution-20261210-7jj4g688/publish_resolved.py --expected-head bf2d926a28983be52a11211bf53f5b6b1d6abfa2 --archive /root/backups/followup-makeup-resolution-20261210-7jj4g688 --publish`，exit0/stderr0；同参换 `--receipts-only` 独立执行亦exit0/stderr0。冻结脚本SHA256 `66366f3004612ddb859b9b105b298a6aca254f4c6e8074542efa9fd5aedcecfb`；严格限制3行、26原记录与44既有绑定。只读全验脚本也有12/10日期护栏，隔日查历史必须纯稳定键只读诊断，不能换日期复跑发布。匿名部署/写库审计在review目录。
- **工作树/可见性**：修复树 `/private/tmp/studytracker-makeup-unfinished-20261210` / `codex/makeup-unfinished-history-20261210`，基线16b84e773b3fe4ac76d99d242ce259892ea591cb，业务HEAD bf2d926a28983be52a11211bf53f5b6b1d6abfa2。2服务+2测试+需求/验证已commit/push；两交接与最终匿名review单独skip-ci归档，归档HEAD用 `git log -1` 核对，生产业务仍bf2d926a。原资料树 `/Users/zhouxin/Desktop/studytracker` / `main@6ded77d24586327ad94e151e172ae4811b4a2eed` 原8M/27顶层U/0staged保留，本轮只滚动两交接；旧精读实施树 `/private/tmp/studytracker-reading-study-tasks-20261209` / `codex/reading-study-tasks-20261209@16b84e773b3fe4ac76d99d242ce259892ea591cb` 既有3M保留，仅更新其中两交接。本轮代码不在这两旧树，不要误当已同步产品代码。固定微信源 `/Users/zhouxin/Desktop/studytracker-release` / `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90` 76M/38顶层U/0staged保持，本轮未修改。旧树本机改动/私有学生证据未push；修复代码及匿名归档可从远端取得。
- **后续**：3项补做已实际发布，无需再布置或恢复定时器。需要继续教学跟进时以私有补发后47项报告、真实收据和实时完成情况为准；剩余1项复习/新词选择及2项条件待办另行处理。不得重跑原44清单或扩大日期/学生范围，不取消旧任务、不改旧分数。

## 2026-12-10 03:15 — 一次性每日跟进已执行，44项发布并回验，调度已删除

- **实际结果/授权**：按用户既有一次性授权，在北京时间03:15触发；03:16重新读取固定23人的12月9日最终状态、12月10日既有安排/排课和最新规则，未依赖晚间进度快照。源日54项中17已完成、37未完；有任务全完成4人、无任务3人。通过当前正式 `followup_assign.check/publish`，03:30:47完成44项新发布（34原任务补做+10新内容），覆盖19人，既有复用0、实际执行失败0。4项被预检阻止而未执行（3项独立未完历史重叠、1项新词候选已有完成历史且未授权复习），另2人的学习条件/口语需求留人工。未扩大范围/日期/科目，未代学生作答、未额外发送微信/群催办。
- **规则/去重**：有欠项只补原未完内容，原任务、成绩与进度保留，新任务完整从零；4项仅撞已完成历史的补做依原授权加行级确认和真实原因重新预检，全部通过。独立未完冲突不豁免，不取消旧任务、不改source、不换new规避。同一本/相邻词书跨段仅技术拆行，词量和总分钟保持原配额。未把普通阅读配套精读拆成额外独立任务。所有身份、日期、正式fingerprint、稳定幂等键、Task/PlanItem与daily_desk/补做源审计均核验。
- **生产操作与验证**：生产保持 `/root/apps/studytracker@1694284e57ffeae00d6d68f2b766db414a7d902a`，tracked clean、active/running/NRestarts0，原5002/1worker/gthread6不变；退役planner timer仍inactive/disabled。本轮不改代码/schema、不重启、不跑重模型、不上传或发布小程序。执行者为现场核实的有效既有管理员；最小Flask+SQLAlchemy上下文复用正式服务，不import app.py/注册蓝图/建表。03:31:48独立SQLite只读连接再次check44行，全部done且实际Task ID完全一致，23人目标日任务总数44，0新写入；Task/PlanItem原记录逐列hash前后相同（不把此称为全部答题子表逐行比对）。
- **备份/私有证据**：执行前在线SQLite备份 `/root/backups/followup-overnight-20261210-htkdsock/app.db`，371261440字节、quick_check=ok，目录0700/文件0600。服务器同目录保留execution-manifest/progress/result、原记录hash、执行脚本及独立readback；备份未下载。完整23人结果和真实Task ID只在本机 `/private/tmp/studytracker-followup-inspect-20261209/overnight/结果.md`、结果.json及execution-result.json（0700目录/0600文件），不入Git。复跑依据为同目录approved-payload/blocked-rows/conflicts/final-readback，不能重新生成草稿ID。
- **精确执行命令**：本机以 `ssh -o BatchMode=yes -o ConnectTimeout=10 root@47.110.45.193 /root/apps/studytracker/.venv/bin/python -B - < /private/tmp/studytracker-followup-inspect-20261209/overnight/publish_once.py > /private/tmp/studytracker-followup-inspect-20261209/overnight/execution-result.json` 执行已审阅脚本，exit0、stderr0、44/44读回通过。独立只读复验用同一SSH/Python方式输入 `overnight/readback_once.py`、输出 `overnight/final-readback.json`，exit0、44/44 done。初始只读fresh脚本显式固定源日12/9与目标日12/10，不使用运行日当源日；本次只做数据操作验证，未无故重跑产品测试或部署。
- **一次性调度终态**：automation `42509c8a-24a0-4d7a-86ce-8bdfd1fe18a4` 已调用 `automation_update(mode=delete)`，工具确认deleteStatus=deleted。本次已结束，不会自动延展明天/每天；当前遗留4项及2项条件待办需助教核清/用户后续决定，不在凌晨额外联系学生。无凭据记录；不能把旧章节ACTIVE状态当当前状态。
- **工作树与交接**：原资料树 `/Users/zhouxin/Desktop/studytracker` / `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留，仅两交接及原有U执行说明增量。实施树 `/private/tmp/studytracker-reading-study-tasks-20261209` / `codex/reading-study-tasks-20261209@16b84e773b3fe4ac76d99d242ce259892ea591cb` 开工clean，本轮只更新 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`、`docs/requirements/followup-overnight-once-20261210.md` 共3M。固定小程序源本轮未操作，上一轮仅本机候选及未上传状态保持。两树本轮交接只在本机，未commit/push/deploy；真实44项任务已在生产库正式发布，不能混同为仅本机任务。
- **下一步**：查看私有23人明细处理4项冲突/复习确认及2项条件待办，结合当日课程复核高负荷学生；保留现有任务和历史。若获得后续处理授权，先读已发布收据和最新状态，不重发已成功44项，不恢复退役timer。原网页/后台版本已上线，微信新版仍需独立人工发布，与此次定时执行无关。


## 2026-12-10 — 独立精读任务、统一作答界面与阅读题库入口已上线

- **授权/代码**：用户明确要求完成两项界面修改后部署，已按此提交并推送业务 `1694284e57ffeae00d6d68f2b766db414a7d902a` 到任务分支和 main。实施树 `/private/tmp/studytracker-reading-study-tasks-20261209` / `codex/reading-study-tasks-20261209`，基线 `64548f84140ac033e3328ef628b42a929b5781c7`；进入时36M/19顶层U为此前同一功能，本轮一并提交。业务版本1694284e；测试修复后当前HEAD01d9d8656adf372bdeeb8d4173cba3f0cecf3701；本条与发布证据独立skip-ci归档（最终归档HEAD用git log -1核对），无未提交产品。代码与发布证据可从远端取得，不再仅本机。
- **功能与界面**：作答页采用网页版背单词的暖灰/纸白/深青色、字体、卡片、紧凑导航和进度条；助教 `/tasks` 与每日跟进均为“阅读题库 → 阅读做题 / 精读逐句”。全篇冻结句子均有效独立提交才完成，不设分数门槛；直接看解析/skip不算，之后真实提交可完成且保留先看解析标记。任务独立计数、补做复用原快照从零开始，旧任务/成绩保留；教师按本次任务查看首次/最近结果，无自动评分明确显示已保存标注。鉴权、同名学生、Task/PlanItem原子结算及旧提交入口保护均已接入。
- **本机验收**：最终314 Python（后端292+私有真实app22）、151 Node通过，精确命令与回归记录 `docs/reviews/reading-study-tasks-20261209/release-validation.json`；发布工具 `python -W error::ResourceWarning docs/reviews/reading-study-tasks-20261209/test_release_tools.py -v` 7/7。Python使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`。合成身份实际浏览器1280/390通过正式布置、逐句1/2、skip不完成、0分可完成、50句无评分结果、教师详情和两处题库入口；console error0。最后真实app旧“精读模式”文字断言改为“逐句标注”后22/22复验。临时5099服务、浏览器均已关闭、viewport复原，无真实学生代答/布置。
- **CI/部署**：任务分支CI [48342607685](https://github.com/KB77GG/studytracker/actions/runs/48342607685) success，3业务job全部成功；既有全库lint仍为advisory failure，不宣称全库lint已清理。[Deploy48344147263](https://github.com/KB77GG/studytracker/actions/runs/48344147263) success。main同业务CI48344147129在北京时间零点后发现旧测试test_csrf_and_plan_round_trip依赖真实时钟，错误假设昨日任务已过03:00截止，唯一业务失败为该断言；其余两业务job成功。生产行为正确，测试修复01d9d8656adf372bdeeb8d4173cba3f0cecf3701固定时钟并新增00:00/02:59:59/03:00真实API边界，test_followup_assign21/21及Ruff通过；任务分支CI48345575726已success，三业务job全部通过（lint仍既有advisory）。测试修复与文档用skip-ci归档一起推main，不触发重复部署，生产业务仍1694284e。生产 `/root/apps/studytracker` 已是1694284e，tracked clean；2026-12-10 00:04:14 CST启动，active/running/NRestarts0，5002、实际1worker/gthread6。
- **数据库**：生产真实 `/root/apps/studytracker/app.db` 已在线备份到 `/root/backups/reading-study-tasks-20261209-160237-ud_suji6/app.db`，371027968字节、目录0700/文件0600、quick_check=ok；只执行新 `reading_study_task_attempt` 的1表+5索引，既有schema不变，重复DDL幂等验证通过。生产库本身现有mode0644/uid0/gid0，仅记录未擅自更改。未创建真实学生任务，新任务与task attempt计数均0。精确命令：`.venv` Python执行review/deploy_schema.py `--expected-head 2f49e21aacbdf4613c916fd31d4d215beb46f65b --database /root/apps/studytracker/app.db --apply --output <review>/production-schema.json`；默认只读预检亦有独立receipt。
- **线上验收**：`.venv` Python执行 `docs/reviews/reading-study-tasks-20261209/verify_deployment.py --head 1694284e57ffeae00d6d68f2b766db414a7d902a --database /root/apps/studytracker/app.db --output docs/reviews/reading-study-tasks-20261209/deployment.json`：45文件SHA一致、36公网/5002 HTTP检查通过、完整新表/FK/quick_check通过、317ready。只读核验不导入app/config、不读学生行、不写任务。公网精读页实际浏览器1417/390目检新版，背景rgb(244,241,234)、逐句标注/提交控件正常、无横溢/console error；线上未重复合成写回测试，完整写回在隔离真实app与本机浏览器验证。
- **小程序独立状态**：固定发布源 `/Users/zhouxin/Desktop/studytracker-release` / `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90` 原76M/38顶层U保持；仅精确合入7产品文件（parent/task-detail三件、student/home两件、student/task两件）+两交接，2677文件审计其余2668字节不变。保留现有加载guard/重试、webPractice保护和写作结果；实际源Node24、3JS语法、官方32WXML/35WXSS通过，报告在review/client-release。固定源完整候选仍仅本机、未commit/push；增量patch与安全验收证据随本次归档。微信未上传/提审/发布，IDE整包/真机未验；CLI服务端口关闭，未更改安全设置。不能把后端源码部署称微信发版。
- **原资料树**：`/Users/zhouxin/Desktop/studytracker` / `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留，仅更新两交接与原有U `docs/requirements/followup-overnight-once-20261210.md`；没有pull/reset或覆盖旧业务。非交接M仍为AGENTS.md、design-qa.md、static/style.css、templates/listening/{index,test_practice}.html、templates/login.html，全部原U见review/worktree-state.json。固定源、原资料树的历史脏改动没有被混入业务commit。
- **凌晨/下一步**：一次性automation `42509c8a-24a0-4d7a-86ce-8bdfd1fe18a4` 仍ACTIVE，12/10 03:15 Asia/Shanghai、COUNT1；未提前发布真实任务。原03:15说明已更新线上独立精读能力，并镜像到实施树同路径随归档提交，不改变固定23人、12/9源日、12/10目标日、未完成优先和既定任务数量，不能把原“阅读+配套精读”自动增拆两项。退役planner timer仍disabled/inactive，不恢复。Mac只读核AC电源sleep0，屏幕无需常亮；保持开机联网、整机不睡眠、Codex运行。下一位定时执行者先读该说明并核生产实际版本，用正式check/publish与稳定幂等键；小程序下一步仅从固定源开发者工具完成整包/真机及人工上传提审发布。网页版/后台无待部署阻塞。

## 2026-12-09 — Reading Study 精读模式已发布并完成线上验证

- **授权/版本**：用户明确同意备份→建表→发布→线上核验。业务 `2f49e21aacbdf4613c916fd31d4d215beb46f65b` 已commit并push任务分支/main，[Deploy48304051829](https://github.com/KB77GG/studytracker/actions/runs/48304051829)成功，生产HEAD与13文件SHA一致。分支CI48303021213三个业务job全success；main CI48304051785三个业务job也全部success，整体success。存量advisory lint保留。前一阶段的未授权/缺分支阻塞已解除。
- **功能**：学生标注/判分/对照/积累/总结、老师首次/最近记录已接入；用户确认的“直接看解析也记录先看答案”已实现，未提交流程先成功skip再揭示，独立首提不被后看答案改标记；迟到skip不覆盖新submit。SQLite原子upsert保留首次与并发次数，first_result支持刷新、绑定/软删除权限和身份隔离、private/no-store及非有限词序号400均已覆盖。app.py/api/miniprogram.py/小程序/解析JSON未改；判分文件与上游de390cb0逐字节一致。
- **实施树/HEAD**：`/Users/zhouxin/.codex/worktrees/reading-study-practice-20261209/studytracker` / `codex/reading-study-practice-20261209`，开工基线a0d6939b、业务HEAD2f49e21a；随后HEAD为包含本节的`docs: 归档精读上线与生产验收 [skip ci]`归档提交（父提交2f49e21a，用`git rev-parse HEAD`取完整值）。归档前未提交是两交接与本review，随归档同步远端；最后仅`.tmp/reading-study-practice/`测试SQLite/日志/upstream.patch留本机未跟踪，不入Git。上一轮本任务前端8M/9U全部整合进业务提交；不是覆盖未知用户改动。
- **生产库/备份**：确认`/root/apps/studytracker/app.db`、SQLite3.37.2。私有在线备份`/root/backups/reading-study-20261209-123406/app.db`，0700目录/0600文件、369971200bytes/quick_check=ok，不下载。标准库`deploy_schema.py --apply --output production-schema.json`完成dry-run/apply/repeat，仅新attempt表/索引；字段、FK、唯一键、5索引匹配，生产quick_check=ok。原317ready解析完整保留，未重导入。没有生产app/config/重模型导入或真实学生成绩写入。
- **线上核验**：`.../.venv/bin/python docs/reviews/reading-study-practice-20261209/verify_deployment.py --head 2f49e21aacbdf4613c916fd31d4d215beb46f65b --database /root/apps/studytracker/app.db --output docs/reviews/reading-study-practice-20261209/deployment.json`通过13文件/22HTTP/schema/317ready；active/running/NRestarts0、实际1worker/gthread6/5002。老师HTML现有全局缓存头仍no-store，初次helper误要求private已修核验器（原失败deployment-first.json保留），不是业务缺陷/额外部署。`node docs/reviews/reading-study-practice-20261209/browser_deployment.cjs`公网1440/390共22断言、2截图目检通过，无JS错误/横溢，匿名saved:false不落库。
- **真实保存/清理**：已审阅`smoke_deployment.py`经SSH stdin在生产venv执行（精确命令在review README），合成1教师/2学生/1绑定；首提20→重做100但首次20保留；skip→提交100显示先看答案；老师HTML200/绑定明细正确/未绑定403。finally精确删2attempt+1link+2profile+1user，剩余0；独立只读post-smoke再次确认五类残留全0、全表attempt0、317ready，timer仍inactive/disabled。私有journal/result/cleanup保存在备份目录下smoke/，不入Git、不含密钥/Cookie。没有真实学生代答、布置任务或发送消息。
- **本地验证**：Python前缀`/Users/zhouxin/Desktop/studytracker/.venv/bin/python`；`-m unittest tests.test_reading_study tests.test_reading_study_scoring tests.test_reading_study_practice -q` **65通过**；`docs/reviews/practice-web-batch1-20261126/run_tests.py tests.test_reading_study_app` **3通过**且network calls0；`node --test tests/test_reading_study_client.js tests/test_reading_study_marking.js tests/test_reading_study_review.js tests/test_reading_study_entry.js tests/test_practice_modes.js` **57通过**。`check_corpus.py`317篇12657句、12217参考满分/440null、failures空；真实蓝图SQLite浏览器203断言/14截图；新增`-W error::ResourceWarning docs/reviews/reading-study-practice-20261209/test_smoke_deployment.py`7/7，作者与独立审查分别通过。目标Ruff/Black/diff通过，全库158Ruff/262Black既有项未广泛修改；5017/5018预览均停止。全部命令与证据见review README。
- **原资料树**：`/Users/zhouxin/Desktop/studytracker` / main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留，仅增量镜像两交接；未pull/reset或覆盖业务。非交接M是AGENTS.md、design-qa.md、static/style.css、templates/listening/{index,test_practice}.html、templates/login.html；完整27U清单仍在review/worktree-state.json。该树没有本轮业务代码，继续开发请用实施树/远端任务分支。
- **边界/下一步**：全新临时库严格导入仍312成功、5篇pre-A缺句失败（ielts20_test4_p3、ielts4_test3_p2、ielts6_test2_p1、ielts6_test3_p2、ielts9_test1_p2），未绕过或补造；生产既有317ready与此是不同事实。外部词典供应商未实际查询，未代真实学生操作。网页/后端/新表已上线；小程序无修改、无上传/提审/发布需求。两交接与review以独立skip-ci提交推送main/任务分支，生产保持业务2f49e21a；产品及归档可跨电脑取得，原资料树脏改动和.tmp仍仅本机。下一步正常使用阅读页的精读入口与老师`/reading/study/review`，无需继续等待发布授权。

## 2026-12-08 — 前期功能与累计补译已重新核实，315 是本轮增量

用户询问的是前期中文释义功能、排版和整批补译是否上线，并非要求继续处理38条。前期功能业务提交3d00facb于12月3日部署，仍是当前生产3a36427b的祖先；当前对应前后端文件、公开静态资源、schema和运行态59/59再次通过。对服务器三份固定journal作只读累计核对：初次12,593/12,593、充值后746/746、本轮315/315的值、来源指纹及display_items全部一致，合计13,654/13,654，missing=0、mismatch=0、unexpected=0。不能把“本轮315条”误解成“前面没上线”。

本轮生产仅只读核实，没有新数据写入、代码部署/重启或小程序操作；误解触发的38条研究已立即停止，未创建或修改文件。发布树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-repair-release-20261208/studytracker` / codex/vocabulary-collocation-repair-release-20261208 开工HEAD2d30050949f2ce5d6330b13cd4fe51d801816a68、clean；本轮仅新增本review累计/运行核验证据并更新两交接，按已有本任务发布授权用skip-ci同步记录。旧审阅树560ac95f及原资料树main6ded77d2原脏状态保留，仅增量镜像交接，不混同代码。原前期功能、13,654条数据和上轮发布记录早已commit/push/上线；本次不重新发版。

运行核验原命令：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head 3a36427b0f43a3a09f707e3ec4c805e9a546231d --samples`，59通过。累计核验以 `ssh -o BatchMode=yes -o ConnectTimeout=10 aliyun-server /root/apps/studytracker/.venv/bin/python3 -` 执行只读脚本，仅读三份私有journal与dictation_word，规则和分组结果见 `docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/clarification-data.json`；运行完整结果见clarification-runtime.json。本次未重做真实学生UI作答；旧题及成绩没有变化。下一步：回答累计状态，无额外上线步骤；38条仍保持前轮待确认状态。

## 2026-12-08 — 315 条搭配回修已上线，累计 13,654 条中文生效

- **授权/结果**：用户明确要求“处理完成即刻上线”。从353条回修结果中发布142条仅补中文、173条英文及中文修订，共102书/630段；34条待原文、4条移除建议未执行，原记录保留。线上apply315、0冲突/invalid，repeat只读0增量/315 unchanged；315逐条内容/新指纹/display_items均通过，旧13,339译文、38待定及全词库其他列/未选词条英文中文的摘要前后一致，累计13,654已生效。
- **最小数据范围/备份**：只改dictation_word的usage_pattern（173）及usage_pattern_glosses_json（315），不改词头、释义、accepted_answers/sense、学生任务/快照/成绩/进度。新鲜353来源逐值匹配后固定journal，六字段+id/book条件更新，单个短事务整批预检、冲突拒写；journal SHA `681fc487902b6a7ea16446fea5f4dcebe17394f746c55e7852c7cb36ec1149d6`。私有 `/root/backups/collocation-repair-20261208/` 保存SQLite在线备份（quick_check=ok）、journal、工具和词汇审计归档，0700/0600，SHA已验；生产库备份不下载、不进Git。回滚只用本批条件journal，不恢复整库覆盖后来数据。
- **出题影响**：中文仅展示；英文会影响新题及同书干扰项，已生成题面/答案/反馈保持快照。173条旧熟悉卡不混新版中文。17条因修正后的搭配不再逐字包含旧词头而减少部分搭配框架，0因100字符限制、0丢失全部既有语境题，默认四轮可用数1220不变；17 ID及原因、4个间接受新干扰项影响词条见question-checks.json。词头清洗不在本批，不为保留错误搭配题回退修正。未发布active安排只读盘点为0，无需刷新；52已取消历史记录和83已发布安排未重写。
- **验证命令/结果**：新发布树使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`：`-m unittest tests.test_vocabulary_collocation_glosses tests.test_vocabulary_context_availability -q` 14通过；`-W error::ResourceWarning docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/test_apply_review.py -q` 13安全测试通过；同目录rehearse.py对实际315隔离导入/幂等/回滚通过；question_checks.py真实HTTP4/4、2330旧题与2301新题评分、142组1136次逐值比较通过；verify.py线上315/630与全表保护摘要通过。release/verify_release.py `--head 3a36427b0f43a3a09f707e3ec4c805e9a546231d --samples` 前后各59项通过。定向Ruff/Black/diff通过；旧SQLite ResourceWarning与弃用告警保留。没有产品改动，未跑无关全量CI/浏览器，也未对真实学生代答。
- **线上/外部状态**：数据已即时生效，生产业务HEAD仍 `3a36427b0f43a3a09f707e3ec4c805e9a546231d`、tracked clean、active/running/NRestarts0，1worker/5002/gthread6，启动时间未变。没有代码重部署、schema迁移、重启、Qwen调用或通知；小程序没有改动、上传/提审/发布。此前网页错词复习发布保留，没有回退到旧词汇工作树基线。
- **新发布树/Git**：`/Users/zhouxin/.codex/worktrees/vocabulary-collocation-repair-release-20261208/studytracker`，分支 `codex/vocabulary-collocation-repair-release-20261208`，基线 `213609e2af5769e8b6eaac7da204ccb6cb44bee5`，开工clean。新增三轮审阅归档及 `docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/`（一次性发布工具、测试、读回/影响/备份证据和README），更新维护手册与两交接；本次审核/数据发布记录已提交为 `f91c6803bb0e0f0bd8dd20b90c49de67d57a230a` 并推送任务分支及main（`[skip ci]`），两远端引用已核对一致；不触发代码重部署。收尾交接再用独立文档提交同步，最终文档HEAD以git log为准，收尾后新树应clean。原始导出Excel/CSV仍在旧审阅树忽略outputs，JSON/来源/审阅与发布证据随本次提交同步；私有快照/journal在本机忽略tmp和服务器备份可取。
- **旧工作树保留**：旧审阅树 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker` / codex/vocabulary-collocation-zh-20261202@560ac95fa10948416b2d3249d96c83d49186acb3，既有两交接M及claude-review-20261203、claude-result-20261204、repair-20261208三目录U保留，仅镜像本节；这些成果已复制到新树，勿整体合并旧基线。原资料树 `/Users/zhouxin/Desktop/studytracker` / main@6ded77d24586327ad94e151e172ae4811b4a2eed，8M/27顶层U/0 staged保留；只镜像两交接，六个非交接SHA不变，其他任务记录保留。三树独立状态见source-worktrees.json；旧树交接镜像仍为本机未提交，不能当作代码同步。
- **下一步**：315条发布和校验已完成，可刷新网页使用；已开始流程按旧快照继续，新建材料使用修订内容。38条继续查原文/移除依据，17条词头清洗需另审答案与历史兼容；不再重复导入。阅读新发布树 `docs/reviews/vocabulary-collocation-zh-20261202/release/repair-20261208/README.md` 可复跑核验或查看条件回滚说明。

## 2026-12-08 — 网页错词复习已部署，线上核验通过

- **授权/提交/部署**：用户明确授权“处理好了就部署上线”。业务修复c4a76407及导入排序修正组成发布 `3a36427b0f43a3a09f707e3ec4c805e9a546231d`，已commit/push任务分支和main；[Deploy48040753853](https://github.com/KB77GG/studytracker/actions/runs/48040753853) success。下方12-07“仅本机/待授权”是实现阶段历史，现以本节为准。
- **线上结果**：`/root/apps/studytracker` HEAD3a36427b、tracked clean，23关键文件SHA与提交一致，公网/回环26项HTTP检查通过；新page/state/summary匿名401 identity_missing确认真实feature flag启用、API私有no-store。active/running/NRestarts0，实际1个gunicorn worker，5002/gthread6；自动布置timer inactive/disabled。没有打开生产数据库、创建测试账号、给真实学生代答或推任务；既有未跟踪备份/资源保持。
- **服务器验收**：使用生产Python独立子进程运行新calendar7+webHTTP10，**17/17通过（9.714s）**；强制只允许memory SQLite、拒绝网络/生产app/config/重模型导入，违规尝试0。覆盖自然日到期、昨日原错误优先、冻结/冷却/跨人隔离、独立订正结算和试点optional/mandatory切换。不是对真实学生代答的测试，无schema或历史回填。
- **CI/本地验证**：[最终分支CI48039837605](https://github.com/KB77GG/studytracker/actions/runs/48039837605)三个业务job全部success、整体success；[main CI48040754086](https://github.com/KB77GG/studytracker/actions/runs/48040754086)三个业务job全部success、整体success。两次lint为现有advisory告警，本次33个改动文件无命中（第一提交涉及的api/__init__既有排序告警已在3a36427b修正，并重跑真实app E2E2/2）。本地完整474 Python/161 Node及真实browser20题链路保留；发布独立复查Python19/Node13、Python3.10语法和核验脚本模拟检查通过（有重叠，不另累计）。
- **已上线行为**：网页练习中心、背词页、完成页提供“今日错词复习”；没有当前任务或原任务已完成/截止均可独立进入。旧v2真实错误北京时间次日可领取、昨日原错误优先，无需等24小时；每批20、可继续下一批，旧已领取批次保持冻结。原任务答案/成绩、正常巩固时间、试点入组及optional策略保持；网页跨日/身份切换/断网恢复边界已修复。没有小程序代码改动、上传/提审/发布，共享旧v2后端规则随本次部署生效。
- **证据/复跑命令**：`docs/reviews/vocabulary-review-visibility-20261207/README.md`、`validations.json`、`deployment.json`、`verify_deployment.py`、`ci.json`、`worktree-state.json`。精确发布核验：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-review-visibility-20261207/verify_deployment.py --sha 3a36427b0f43a3a09f707e3ec4c805e9a546231d --server-tests --output docs/reviews/vocabulary-review-visibility-20261207/deployment.json`；不会接触生产学生表。
- **工作树/交接同步**：实施树 `/private/tmp/studytracker-vocabulary-review-20261207`，branch `codex/vocabulary-review-visibility-20261207`，发布业务HEAD3a36427b，基线55250d58；33个业务/测试/开发记录文件已提交推送，收尾两交接及本review证据用独立`[skip ci]`提交推送main/任务分支，不重复部署。最终文档HEAD以Git为准，收尾后应clean。进入本轮的改动完整保存在worktree-state历史快照。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker`仍旧main@6ded77d24586327ad94e151e172ae4811b4a2eed，8M/27顶层U/0 staged；只增量镜像两交接，六非交接SHA全部与先前一致，未pull/reset或覆盖原用户代码。新产品可从远端main/任务分支或实施树获得，旧资料树没有新产品；旧树两交接镜像仍为本机未提交内容。
- **下一步**：无剩余发布/数据清理阻塞；收尾交接随本次文档提交同步远端。使用时刷新网页→“今日错词复习”，已存在active批次完成后再领取应用新排序；无额外数据清理或学生策略调整步骤。如仍反馈某词不见，先只读区分已领取冻结批次、当天已作答冷却、已完成任务结算及具体词义/能力，勿直接回填成绩。

## 2026-12-07 — 网页错词复习流程补齐（本机完成，待本次发布授权）

- **工作树/分支/HEAD**：`/private/tmp/studytracker-vocabulary-review-20261207`，`codex/vocabulary-review-visibility-20261207`，HEAD/基线 `55250d58d5836445a22fb141e38f543787cf0774`。基线 clean，进入本轮时仅两份交接 M 与本 review 目录 U；本轮代码/测试/CI/证据均未 commit、未 push、0 staged，完整路径见 `docs/reviews/vocabulary-review-visibility-20261207/worktree-state.json`。原发布树 `/private/tmp/studytracker-followup-retrain-20261207` 仍为上一任务，不混写本轮成果。
- **用户确认/原因**：实际是网页正常背词流程。原网页缺独立复习入口；旧 v2 +24h 到期及旧积压排序使昨日错词不在早晨/首批。前期生产只读确认记录存在、summary 非零；不在 Git 保存学生身份/明细/生产统计。无需再问使用哪个客户端。
- **修复**：练习中心、背词页、完成区都有“今日错词复习”；独立页面/API 复用学生身份/CSRF/Origin/脱敏/订正/幂等服务，GET/state/sync 零写，领取/下一批须显式点击。已完成/截止任务不再限制今日独立复习，保留来源 task 和原答案/成绩；`independent_review` 仅服务器可信参数。原 task API 的日期/完成限制不变。
- **到期与排序**：非试点旧 v2 的真实错误按北京时间下一自然日可领取，昨天错误/原错误能力优先；有效日期查询兼容既有 +24h 行，不改原时间戳、无回填/schema。正常巩固/未测/现有试点及 optional 逻辑保持；20 项批次/当日冷却/冻结旧批/锁内重验保留。无小程序源码变更，但共享旧 v2 后端到期/排序规则会同时生效。
- **边界**：摘要失败明确重试；断网恢复不隐式新开批次；跨日不恢复旧 session 反馈；GET 携带身份且服务端/客户端均拦身份变化，原任务草稿独立保存。已领取 active 批次不会被新排序替换，完成后再领取应用新顺序。
- **验证**：最终 **474 Python**（调度 159 + 网页/真实 app 143 + 试点 152 + 日期 gate pytest20）、**161 Node** 全通过；新增四测试模块已接 CI。目标 Ruff/Black/JS syntax/diff 通过。真实 browser 用临时 SQLite 合成任务完成“昨晚答错→次晨首项→错答订正→20 项结算→返回原完成任务”，console error0；之后跨日/切身份增量由 DOM/HTTP 回归覆盖。精确命令与聚合结果见本 review README/validations.json；已有故障注入 error 日志不等于 suite 失败。
- **部署/数据/外部状态**：本轮未提交/推送/部署、未写生产数据库或更改学生策略/推送任务/通知，无小程序上传/提审/发布。最后核实的生产业务仍是上一任务 `c63e74e0e01e04ec4c2d95c93a9be08697da3f7e`，远端 main 文档基线55250d58；本轮未重新检查服务器 HEAD/服务/定时器，不把旧状态冒称新验收。自动布置保持已退役设计。隔离 browser server 已停止，临时库清理。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker` 仍为旧 main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，behind231，原8M/27顶层U/0staged；只镜像本节与简短日志，六非交接 SHA 与既有证据完全一致。该树没有本轮业务代码。两树状态分别见 worktree-state.json；本轮全部仅本机可见，另一电脑尚无法获取。
- **下一步/阻塞**：实现与验证已完成，等待本次 commit/push/deploy 明确授权（上轮发布已完成）。授权后只从新任务树提交推分支，确认分支 CI 再合并 main/部署；核验生产 SHA/5002/单worker/gthread6/网页 flag，服务器临时 SQLite 合成回归及公开静态资源；必要时仅只读指定学生 summary/候选，不代答/重写历史。最后更新两交接与发布证据。没有其他实现阻塞。

## 2026-12-07 — 复习/连续补做修复已部署；错词复习规则已核实

- **授权/发布**：用户明确要求“把已经修复的都部署上线”。业务 `c63e74e0e01e04ec4c2d95c93a9be08697da3f7e` 已 commit、push 到 `codex/followup-retrain-20261207` 及 main；[Deploy47756325540](https://github.com/KB77GG/studytracker/actions/runs/47756325540) success。下面“仅本机/待授权”是开发阶段历史，现以本节为准。
- **线上核验**：`/root/apps/studytracker` HEAD c63e74e0、tracked clean；10个文件SHA与本机一致（含未改的4个错词服务），公网/回环18个HTTP检查通过，页面脚本含本次按钮/资格/防连点修复。service active/running/NRestarts0，5002、1 worker、gthread、6 threads；自动布置runner仍retired/0发布、timer disabled/inactive。生产Python下单独临时SQLite回归15/15通过（32.814s），没有读取或写入生产学生任务/答案，也没有新建测试账号、推任务或发通知。无schema、小程序上传/提审/发布。
- **CI/回归**：[分支CI47756124790](https://github.com/KB77GG/studytracker/actions/runs/47756124790) 三个业务job全success；[main CI47756325746](https://github.com/KB77GG/studytracker/actions/runs/47756325746)三个业务job同样全success，两次CI整体success。两次旧advisory lint仍报根目录历史迁移脚本问题，本次修改文件无命中，目标Ruff/Black/JS语法/diff通过。本地最终完整planner **320Python/113Node**，完整应用流程 **14/14**，另错词规则精选 **8/8**（不重复累计）。服务器运行同一新代码做15项合成测试通过；不是对真实学生布置的验收。
- **已上线效果**：服务端资格决定复习/补做按钮；补做撞更早已完成历史可明确确认；连续点击、断网重试和同批重复反馈修复；已完成补做的可靠祖先及旧词汇范围规范化链不再误拦。已验证首轮完成→昨天复习完全没做→连续三天补做，无次数上限，原记录保留。独立未完成/待批改/待发仍拦；截图中多个独立旧任务不能声称全部已放行，不做无审计的历史清洗。
- **错词复习回答**：没有关闭或修改该功能。只读核实线上全局开关true、4名已生效入组活跃学生使用新策略，正式首次错误按北京时间下一自然日到期；每日20题总额（最多4抽查），未做保留但受上限/过载策略约束。其他词汇v2学生仍为错误时间+24小时到期，不能说所有人第二天一早都有或所有错词次日全出。新策略答对后隔2自然日再测、两次独立成功退出；三次复习失败暂停7天，过载且逾期>7天可转可选巩固。未扩大试点或改配置，聚合与精确回归命令见review，不含身份/凭据。
- **证据与命令**：`docs/reviews/followup-retrain-20261207/README.md`、`deployment.json`、`wrong-word-policy.json`、`source-worktree.json`、`verify_deployment.py`；以及`ci.json`。完整本地命令仍见下方开发条目/CI yaml；生产核验命令可直接按review复跑。核验脚本首轮沿用旧GET分页字符串检查而退出，按现有POST参数更新后完整通过，未改产品或重部署。
- **实施树与同步**：`/private/tmp/studytracker-followup-retrain-20261207`，branch `codex/followup-retrain-20261207`，基线aa011f69，业务HEAD c63e74e0；开发时无既有改动，11个产品/测试/使用说明文件已提交推送部署。收尾两交接和review证据用独立`[skip ci]`提交推送main及任务分支，文档HEAD以Git为准，不重复部署；收尾提交后核对clean，无未提交/未跟踪业务改动。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker` 仍是旧 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留，本轮只增量镜像两交接；六个非交接文件SHA不变。完整脏路径与SHA见source-worktree.json。该旧main树没有本次业务代码；两交接镜像与原用户改动仅本机，已发布代码可从远端main/任务分支或实施树取得。
- **下一步**：刷新每日跟进页面使用。昨天的复习完全没做，勾昨天那份“补做”；若仍被提示独立旧历史冲突，按具体学生/范围只读核对，不能把次数限制当成原因。没有剩余生产清理步骤；错词复习继续按现有分组政策运行。

## 2026-12-07 — 表格复习/补做按钮修复（仅本机；已核实连续补做无次数限制）

- **当前实施树**：`/private/tmp/studytracker-followup-retrain-20261207`，branch `codex/followup-retrain-20261207`，HEAD/基线 `aa011f69aa54825a01c76ced64d31f3547567d91`（本轮 fetch 后的 origin/main）。新建时 clean，无既有用户修改。本轮尚未 commit/push/deploy，不能在另一台电脑取得这些修复。
- **问题与修复**：旧前端只凭“已经布置过”字样给 new 行按钮，makeup 行没有入口；快速点击两项时第二项可能标成复习却没发送确认。现在服务端计算 `code`/`can_repeat`，前端仅显示可用确认，补做撞到更早已完成历史时显示「确认补做这份内容」，原内容仍由服务端重建。复检期间禁用按钮，断网后能重试且不会误发未通过项。同批补做+新选同份内容无论顺序都提示移除重复项，字符串学生 ID 同样处理。已完成补做的可靠同内容祖先不再误挡复习。旧词汇无终点→明确词序的补做关系，仅凭真实 key、补做审计、发布收据、PlanItem 冻结快照恢复；不拿今天词书大小猜旧范围。补做/复习各自审计，提交仍锁内重验、校验指纹并幂等。
- **用户后续澄清**：首轮正常背完，昨天布置复习但“完全没做”，不是答题未通过。代码没有复训次数上限；昨天未做的复习应作为 source 走补做，有可靠同内容审计关系时可连续多天，不必再把它当 new 复习。新增 `test_unstarted_word_review_can_be_made_up_on_successive_days`：真实服务创建首轮结算→昨天复习未开始→连续三天 plan 提供补做并发布，每次重试幂等且原 Task 全列不变；直接 new 复习仍被未完成那份拦住。命令 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_daily_conflicts -v` **11/11** 通过（原10+新增1）；本文件 Ruff/Black 与 diff 检查通过，日志 `/tmp/followup-retrain-20261207-unstarted-review.log`。本轮仅追加测试、说明与交接，没有新增业务代码/生产访问，发布状态仍未 commit/push/deploy。
- **独立旧历史的边界（未扩大）**：仍只有 completed 历史能作为复习豁免；词汇需要有效结算，独立未完成/待批改/待发仍拦。已异步询问是否允许“已过期但未完成”的任务经明确确认后再次布置，尚无答复；不能把未答当作放宽授权。截图词汇实际还有连续多日独立未完成记录，目标日亦已有同范围任务，因此当前补丁不能声称已放行该例；目标日已有任务应继续使用。用户如允许过期未完成重布，后续须单独实现到期判断/同日与待发保护、结构化反馈、审计和测试。未实施图片中其他需求（整套阅读、提醒列、错词重推等）。
- **本轮文件**：修改 `.github/workflows/ci.yml`、`services/task_daily_desk.py`、`services/task_daily_history.py`、`static/js/followup_assign.js`、`tests/test_followup_assign_client.js`、`docs/FOLLOWUP_BOARD.md`、`docs/TASK_DAILY_DESK.md`、两份交接；新增 `services/task_daily_conflicts.py`、`tests/test_task_daily_conflicts.py`、`tests/test_task_daily_history.py`、`tests/test_followup_retrain_e2e.py`。无 staged 改动。新测试已加入对应 CI job。
- **验证**：下列完整 planner Python **319/319**、Node **113/113**、完整应用隔离数据库路由/学生答题流程 **14/14**；收尾微调后专项重跑 `tests.test_task_daily_conflicts tests.test_task_daily_history tests.test_followup_retrain_e2e` **15/15**（与前述有重叠，不另累计）。真实应用流程验证原任务未做→补做并实际答题→次日复习并重新答题，原任务、答案、成绩逐列快照不变，其他学生看不到任务，重试不重复。Node 包含实际 DOM handler 的复检/确认、连续点击、断网、同批冲突等；并非浏览器视觉验收。六个 Python 文件 Ruff/Black、JS 语法、`git diff --check` 全过。测试仅合成库，禁止外网，没有测试学生写入生产。日志保存在本机 `/tmp/followup-retrain-20261207-{python,node,e2e,final-focus}.log`。

```sh
cd /private/tmp/studytracker-followup-retrain-20261207
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary tests.test_task_planner_weekly tests.test_task_planner_reading_test tests.test_task_planner_auto_skip tests.test_task_planner_bundles tests.test_task_planner_recovery tests.test_task_planner_recovery_cutoff tests.test_task_progress tests.test_task_daily_desk tests.test_task_daily_conflicts tests.test_task_daily_history tests.test_task_daily_catalog tests.test_followup_catalog_extra tests.test_followup tests.test_followup_assign tests.test_followup_catalog tests.test_task_planner_retire tests.test_task_planner_retired_routes -v
node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js tests/test_task_planner_recovery_client.js tests/test_task_daily_client.js tests/test_followup_client.js tests/test_followup_assign_client.js
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner_recovery_e2e tests.test_task_planner_recovery_student_contract_e2e tests.test_task_daily_e2e tests.test_followup_retrain_e2e -v
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_daily_conflicts tests.test_task_daily_history tests.test_followup_retrain_e2e -v
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m ruff check services/task_daily_desk.py services/task_daily_conflicts.py services/task_daily_history.py tests/test_task_daily_conflicts.py tests/test_task_daily_history.py tests/test_followup_retrain_e2e.py
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m black --check services/task_daily_desk.py services/task_daily_conflicts.py services/task_daily_history.py tests/test_task_daily_conflicts.py tests/test_task_daily_history.py tests/test_followup_retrain_e2e.py
node --check static/js/followup_assign.js
git diff --check
```

- **线上事实纠正**：本轮 SSH 只读确认 `/root/apps/studytracker` HEAD 已是 `aa011f69`、tracked clean（保留服务器原 untracked 备份/资料），`studytracker` active，自动布置 timer disabled。下文 12-06“复习未部署”是旧记录，现已不准确；本次修复尚未部署。对用户截图对应记录仅用 SQLite `mode=ro` + `PRAGMA query_only=ON` + 只读事务核对，不输出姓名到交接，不保存学生明细；未改生产库、未重启服务、未发布任务或通知。小程序无修改/上传/提审/发布。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`（本轮 fetch 后 behind 229），原 8M/27 顶层 U/0 staged 保留，仅增量镜像本节到两份交接；六个非交接修改文件 SHA 与前轮记录一致。未跟踪仍是 `.tmp/`、`GEMINI.md`、`artifacts/`、`data/idictation_vocab_books/`、`data/idictation_zyz_vocab/`、`data/reading_study/{browse,preview}.html`、`data/toefl_practice/ets-practice-{2,3,4,5}/`、`docs/GEMINI_QUICKSTART.md`、`docs/VOCABULARY_REVIEW_PLAN.md`、`docs/design/`、`docs/dictation_input_policy_proposal.md`、`docs/dictation_strict_result_layout_fix.md`、`docs/requirements/`、`docs/reviews/`、`prototypes/`、`scripts/import_idictation_vocab_book.py`、`scripts/import_zyz_vocab.py`、`static/brand/auth-staircase-hero.png`、`templates/auth/`、`tests/test_auth_entry_pages.py`、`tests/test_import_idictation_vocab_book.py`、`tests/test_import_zyz_vocab.py`、`tests/test_listening_practice_context.py`，均未覆盖。旧资料树没有本轮业务修复代码，另一账号请从本节实施树继续。
- **下一步**：用户澄清的连续未做复习用补做即可，无需再为这一场景询问宽泛放行规则。仍不能将澄清理解成允许绕过任意独立未完成历史；实际老数据若补做仍被拦，应按具体冲突继续核对。当前补丁/新增回归可供审阅，等待本次 commit/push/deploy 明确授权；此前九分达人/热榜发布授权已经完成。发布前 fetch 核对 main 是否前进，再完成 CI/部署/线上核验及交接。

## 2026-12-06 — 表格布置支持“复习”：已完成的内容可再布置（已推分支，未部署）

- **问题**：用户反馈几个学生在复习已背过的单词，以前完成过的任务在表格里布置不了。原因：表格「检查并布置」走 `task_daily_desk.preview`，重复内容报“已经布置过”；今日处理/任务管理有“有意复训”确认（`confirm_repeat` + `force_reason`），表格没接。
- **改动**：只改前端 `static/js/followup_assign.js`（+ 一行 CSS）。检查结果里“已经布置过”的新任务显示「这是复习，重新布置」，点后该项标「（复习）」并带 `confirm_repeat`/`force_reason=复习已做完的内容（每日跟进表格）` 重新检查；选内容里对做完的项点「仍要加入」直接按复习加入。服务端不改：沿用 desk 规则，只放行 workflow=completed 的历史（词汇=已结算；旧词汇任务无 vocabulary_goal 时按任务状态），未完成/等批改/待发仍拦，并写 `assignment_repeat` 审计。
- **验证**：`tests/test_followup_assign.py` 新增复习用例（不确认被拦、未完成即使确认仍拦、已完成确认后发布且审计记录来源任务和原因）；Node 新增复习辅助函数用例。合成沙箱浏览器：做完的 Passage「仍要加入」→复习通过；已结算词 21–30 点按钮后通过；未结算词 1–20 点按钮后仍拦并提示先补做；确认布置 2 项、控制台无错误。CI 同款 task-planner 作业 Python 305、Node 105 全过。
- **发布状态**：仅推 `claude/laughing-hypatia-s9j3rj`，**未合 main、未部署**；需用户明确授权。只改网页静态文件（含 Node 测试），不涉及小程序和数据库。
- **下一步**：授权后快进 main 部署；助教复习词汇时选已背完的词序范围，检查时点「这是复习，重新布置」。

## 2026-12-06 — 表格「＋ 选内容」标出学生做过的内容；「下一份」跳过模考（已部署）

- **问题**：用户反馈表格里「＋ 选内容」能拉出全部篇章，但不显示这名学生做没做过，助教没法判断能不能直接布置。
- **改动**：新增只读 `services/followup_catalog.py` 和接口 `POST /api/followup/assign/catalog`（`api/followup.py`，staff_guard + CSRF；参数 student_id/kind/query/subject/standard_type/hide_done/limit/offset，过滤与分页同 `task_planner_resources.catalog`）。每行一个短标签：绿「做过 · MM-DD」（已完成/已提交，和表格“完成”同一规则；词汇=已结算；模考交卷写「模考」；多次写「等N次」）、橙「布置过 · MM-DD 未完成/进行中…」（应补做）、灰「做过部分 · Section N / 题型练习」。默认「隐藏这名学生已做完的」只隐藏绿色并提示数量，取消勾选按钮为「仍要加入」；词汇/口语不隐藏，词汇起始词序续接，口语句序不标。前端 `static/js/followup_assign.js` 改为 POST 新接口，保留 main 的分页、题型筛选与过期响应保护。
- **用户澄清（12-06）**：“做过”指完成率达成，不是布置过；担心页面繁复。已改为“做完才算做过、只隐藏做完的、每行一个短标签”。随后用户要求「下一份」也跳过模考并授权部署：`task_planner_history.submitted_mock_sections` + `HistoryIndex.add_mock_exams` 只加到 `_StudentState`（表格与今日处理的「下一份」），手动布置检查不变，可有意布置模考做过的。
- **合并**：main 已有用户 Codex 的 `98e94f7`（九分达人/热榜/写作/材料/口语/虾滑/题型专项选题 + 分页）和 `c6bc76e` 文档；已 merge 进本分支，冲突在 picker JS、Node 测试、CI 行与三份文档，均保留双方。标签扩到上述新类型（热榜阅读按 ninefen 阅读 ID；热榜/虾滑听力按资源类型+ID；写作、材料库、题组）。
- **边界**：只认系统里的任务和模考，学生在系统外做的看不到（页面上有一行说明）。纯只读，不写库，不改补做规则。
- **验证**：`tests/test_followup_catalog.py` 13 项（做完/未完成/已提交/取消/他人、只隐藏做完的、模考 UTC→北京、题型部分、听力 Section 与整套、词汇续接与结算、多次合并、热榜/虾滑、写作与材料库、题组、分页与共享目录一致、错误输入、路由 CSRF）；`tests/test_followup_assign.py` 新增模考跳过且仍可手动布置；Node 新增标签/隐藏选择/续词与 POST 参数（改写 main 的 harness 读 POST body）。合并后 CI 同款 task-planner 作业 Python 304、Node 104 全过；ruff 改动文件干净；合成沙箱浏览器：隐藏只去掉做完的、橙色未完成标签、词汇起始 21、模考做过的 Test 3 被跳过（下一份为 Test 4）、另一学生无标签、控制台无错误。
- **发布状态（已部署）**：用户 12-06 明确授权“模考的也一起改了，然后部署”。main 由 `c6bc76e` 快进到 `1b4bd7a`（含本分支 a605bcd/de77211/714c24c 与合并提交）；Deploy 47606159274 success；分支 CI 47605683778 与 main CI 47606159223 的 test / task-planner / account-provisioning 全 success，lint 仍为旧根目录脚本的既有失败（本次改动文件无告警）。公网只读：`/followup` 302、`/api/followup/board` 401、`POST /api/followup/assign/catalog` 匿名 401；`followup_assign.js`、`followup.css`、`followup.js` 线上 sha256 与 `1b4bd7a` 一致。未写生产库、未 SSH。
- **下一步**：请助教试用标签与「下一份」跳过模考；如需，把 Claude Docs 助教使用说明「布置任务」一节补上标签说明。本交接记录提交只推 Claude 分支，main 的交接文档随下次授权合并同步。

## 2026-12-05 — 表格选题修复已部署，线上布置验收完成

- **发布**：用户明确授权提交/推送/部署及线上验收。业务 `98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a` 已推 `codex/followup-catalog-20261205`、快进main并部署。分支CI47529276072、main CI47529886127三个业务job全success（整体success；旧advisory lint failure保留），Deploy47529886056 success。
- **线上选择/布置**：公网HTTPS真实HTTP目录→表格preview→commit→Task/PlanItem/范围/token绑定→学生列表/页面五场景全过：九分达人整套12可选/实测40题、Section48可选/10题、精听48可选/75句；热榜阅读60可选/13题、听力80可选/10题。每项学生页面200。不是浏览器视觉验收；前端picker DOM事件回归已通过。
- **测试数据与备份**：先私有一致性备份，再1临时助教+5独立测试学生真实建5任务；最终按精确身份/ID及新旧行保护清理8表41行（Task/PlanItem/StudyPlan/profile/roster/followup_log/audit各5，user6），cleanup成功，额外只读确认账号/档案/任务残留0。没有给真实学生布置或代答。服务器 `/root/backups/studytracker/followup-catalog-20261205-98e94f7e/before.db` 358313984字节、0600（目录0700）、SHA `adbf3b0715404bd1efe405df6ba2370828ecf9fc8d69dbb20d96785f2b28c5f4`；私有journal不入Git。
- **生产状态**：`/root/apps/studytracker` HEAD98e94f7e、tracked clean，9文件SHA/18HTTP检查通过；验收后active/running/NRestarts0，5002/1worker/gthread6，公网login200。自动布置runner仍空跑、timer disabled/inactive；未重跑退役清理。无小程序改动/上传/提审/发布。
- **修复/验证**：分页、九分达人中文别名、热榜与写作/材料/口语/机经/专项入口、建议分钟、口语句序；版本化阅读、掉榜听力补做与机经提交前下线重验。Python307、Node101、学生route专项11（有重叠），目标Ruff/Black/JS语法/diff通过。发布工具合成五场景真实loopback HTTP及重复清理通过，独立安全清理3/3通过。精确命令和聚合证据见 `docs/reviews/followup-catalog-20261205/README.md` 与 `release/`；不含凭据或真实学生明细。
- **实施树/同步**：`/private/tmp/studytracker-followup-catalog-20261205`，branch `codex/followup-catalog-20261205`，业务HEAD98e94f7e，基线e2610338。业务12文件已commit/push/deploy；收尾两交接及review证据用独立skip-ci文档提交同步main/任务分支，最终文档HEAD以Git实际为准，不重复部署。源码工作树在业务提交后仅两交接M及本review目录U，收尾提交后核clean；无其他用户改动。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker` 仍是旧 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留，本轮只增量镜像两交接。六个非交接修改（AGENTS.md、design-qa.md、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html）SHA保持；27U完整路径见source-worktree.json。新代码可在远端main或实施树取得，此旧main树没有新产品；两份镜像及原用户未提交文件仍仅本机。
- **下一步/边界**：无剩余发布或清理阻塞，刷新每日跟进→布置任务→＋选内容即可。普通阅读整套、精听片段/模式、词汇模式/顺序/目标、材料逐题配置仍用任务管理页，不声称全部配置等价。用户询问以后每天发助教表格由Codex后台布置，可按明确表格指令执行并返回逐行结果；尚无新表格、定时任务或微信提醒授权。

## 2026-12-05 — 表格布置：晚上排明天时补回「下一份」（已部署）

- **问题**：用户在线上点「布置任务」后反馈“还是只显示”。原因是规则：一条线最新任务还在作答时间内（截至次日 03:00）就不给下一份。晚上排明天时，今天的任务基本都还在作答时间内，所以几乎没有可勾选项；排今天时今天已布置过的线本来也不给。
- **修正**：`services/followup_assign.py` 只在最新任务“完全没做”（补做）时不给下一份；还在作答时间内的照常给（前一天那项仍不能补做）。每条线的续排单独容错（`_next_for`），单个学生出错只影响该行（返回“读取布置建议出错，请稍后重试”并记日志），不再让同一批 30 人都读不出来。前端：某学生没有可勾选项时显示一行提示，指向「＋ 选内容 / ＋ 自定义」。
- **验证**：CI 同款 task-planner 作业 Python 278 项、Node 95 项全过（`tests.test_followup_assign` 18 项：改写“作答时间内也给下一份”、新增错误隔离）；合成沙箱浏览器重走布置流程无报错，提示行正常显示。
- **用户确认**：用户核对线上后说明之前看错了，当天布置能看到昨天没做的补做项，逻辑正确；本次修正只影响提前一天布置（他们平时是当天 10 点布置），用户仍同意部署以备提前布置。
- **发布状态（已部署）**：用户授权后 main 由 `3cbaa9c` 快进到 `e261033`：Deploy47507719776 success；main CI 47507719816 的 test / task-planner / account-provisioning 全成功，lint 仍为既有 advisory 失败。生产公网只读：`/followup` 302 登录、`/api/followup/assign/plan` 匿名 401，`followup_assign.js`、`followup.css`、`followup.js` 与提交一致（含新提示文字）。未登录做真实布置；无生产库写入、无小程序改动。本条交接记录只推了任务分支，main 上的交接停在部署前版本，下次合并时同步。
- **下一步**：哪天提前一天布置时留意「下一份」是否出现。若仍有学生无建议，多半是其任务为自定义/无教材顺序，用「＋ 选内容 / ＋ 自定义」。

## 2026-12-05 — 自动布置已部署停用，遗留清理与定时器关闭完成

- **发布**：用户明确授权全部六步，业务 `367986daa30dfd505a50a5a2f24df592d7ecf00e` 在Claude487600d5之上，已commit/push Claude分支及main并部署。分支CI47474427397、main CI47475017237三个业务job全success（旧advisory lint failure仍保留），Deploy47475017245 success。入口隐藏、旧planner写API鉴权/CSRF后410、runner空跑；catalog/历史去重和daily/followup人工布置保留。
- **实际数据处理**：初始8开关/3线/25待发；部署后预检安全退出。聚合事件证实管理员已于11:34取消25安排和2线（本轮部署前），未归为本轮操作。随后明确按8/1/0剩余范围预检、私有备份、真实CLI报告→apply→报告，最终开关/未取消线/待发 **0/0/0**；本轮新增8disable+1series_cancel共9审计，保留此前25cancel。
- **旧任务保护**：包含83 published安排、83 Task、83 PlanItem在内的共21组关联数据与备份摘要全等，含2710答题、2508学习题目、846成绩等。首次34组全库摘要发现4词汇表有正常并发变化而退出3；保留原结果并只读复核，变化关联其他任务，旧83关联变化0，未重跑apply/整库还原。不能说全库没有变化。证据 `cleanup-result.json`、`protected-reconciliation.json`、`cleanup-resolution.json`。
- **生产/备份/定时器**：`/root/apps/studytracker` HEAD367986da、tracked clean，active/running/NRestarts0、5002/1worker/gthread6；9文件SHA/14HTTP通过。`studytracker-task-planner.timer` **disabled/inactive/dead，无下次触发**，oneshot inactive/dead。备份 `/root/backups/studytracker/retire-task-planner-20261205-367986da/before.db` 356425728字节、quick_check=ok、目录0700/文件0600，SHA `fd355af345fc0efa974373d32753d3449681559a6a2177357e089b69e9668ce7`。完整CLI报告仅服务器私有目录，不入Git。
- **实施树/提交范围**：`/private/tmp/studytracker-retire-planner-20261205`，detached，业务HEAD367986da；14修复/测试/CI/说明已提交推送，收尾两交接和 `docs/reviews/retire-task-planner-20261205/` 以独立skip-ci提交同步两分支，生产保持业务HEAD；最终文档提交以Git当前HEAD及同步条为准。report目录包含脱敏聚合、CLI/备份协调/验收脚本与合成日志，不含学生明细或凭据。
- **本机验证**：实施树 `TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/retire-task-planner-20261205/run_validation.py` 得277+11通过；Node95，CLI演练、8/3/25与8/1/0协调工具演练通过；27收尾与专项9均与277重叠。目标Ruff/Black/diff通过，完整展开命令及生产操作见report README/validation-commands.json。真实登录浏览器/助教实际交互未再验，不冒称真人验收。
- **原资料树保护**：`/Users/zhouxin/Desktop/studytracker` / main@6ded77d24586327ad94e151e172ae4811b4a2eed，原8M/27顶层U/0staged保持，仅增量镜像两交接，六个非交接修改SHA不变；未pull或覆盖旧业务。此旧树没有新代码/report目录，新的产品和报告可由远端main/Claude分支取得，原树镜像与其他未提交内容仍仅本机。其他并行树未改。
- **下一步/边界**：已完成本次停用，无清理/发布阻塞；正常使用每日跟进表格补做/续排，不重复清理或启timer。共享代码/表保留，纯自动逻辑删除另行评估。无消息、真实代答、小程序改动/上传/提审/发布；仓库说明已同步；Claude Docs「每日跟进使用说明」（https://claude.ai/artifact/Htzukff8wXWbV9t7UEGbNq）已由 Claude 会话在「布置任务」中改为“自动布置已于 2026-12-05 停用，遗留安排已取消，以前自动发出的任务可在表格里补做、续排”。

## 2026-12-05 — 自动布置停用接手核验与补漏（审查阶段历史，已发布见上）

- **事实与范围**：接手 Claude 已推 `claude/laughing-hypatia-s9j3rj@487600d5cb283a6bc3e07b45720d10604e4428bb`；fresh origin/main `fa498787c11104a5055f0b4cccf6294e297cf8d9`，该停用提交尚未合 main。表格简化版已在线，不能把此次停用候选误写为已部署。
- **两处补漏**：合成复现旧 API 在清理后仍能 enable/create/confirm/publish 新任务，现仅在 retired planner 蓝图鉴权/CSRF 后拦所有 POST/PATCH/DELETE，返回410；共享 catalog、history 和 daily/followup 蓝图不受影响。取消学习线现在逐项写 series_cancel 事件，含线ID/前后状态与版本，不含姓名。底层共享代码/表保留，未大删除。
- **线上只读盘点**：2026-12-05 10:42 CST，8个 enabled、3条 ready 学习线、25条 blocked 待发；83条 published保留；待取消项 published_task_id 均空。与“全部暂停”的转述不符，以此聚合结果为准，执行前须再预览。生产 `/root/apps/studytracker` HEAD `f2123c18189e8d6ff29b590690b98eea628f5aac`、tracked clean（旧未跟踪备份/资源保持）、active/running/0重启，5002/单worker/gthread6、login200；timer仍enabled/active/waiting，下一次12月6日03:05，service inactive/dead。
- **实施树**：`/private/tmp/studytracker-retire-planner-20261205`，detached HEAD487600d5，建树clean；现15M/2顶层U（无暂存）：本轮未提交产品API/retire service、CI、相关旧HTTP测试适配、FOLLOWUP_BOARD及两交接；新 `tests/test_task_planner_retired_routes.py` 验证所有写入口和共享布置；新 `docs/reviews/retire-task-planner-20261205/` 存脱敏报告、只读聚合脚本/结果、真实CLI合成烟测及日志。完整路径以该目录manifest和git status为准。未commit/push，不能在其他电脑获取本轮补丁。
- **原资料树**：`/Users/zhouxin/Desktop/studytracker` / main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27顶层U/0staged保留；仅增量镜像两交接，六个非交接修改文件SHA与source-worktree-before.json保持，不pull/覆盖旧业务，不代表此树已有新版产品。其他并行树未改。
- **验证**：专项9项、Node95项通过；真实CLI临时SQLite预览→执行→再次零增量→不存在账号退出2，runner隔离执行发布0；故障flush后整事务回滚、四种待发状态、已发布Task全字段保持与逐项审计覆盖。完整回归 `TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/retire-task-planner-20261205/run_validation.py` 为277+11通过；Node95、CLI演练、目标Ruff/diff检查通过（专项9包含于277，不重复计数）；精确展开命令及日志见实施树README/validation-commands.json。Claude原提交CI47467897837三业务job success、advisory lint failure；不冒称本轮补丁已过远端CI。
- **发布边界/下一步**：本轮仅本机代码/文档与只读生产统计，无新commit/push/merge/deploy、生产写入、停timer、学生代答/消息、小程序上传提审发布。按根AGENTS明确授权边界，待用户批准本轮修复提交/推送及合并部署、私有数据库备份、关timer和retire --apply后再执行。实施树README已有顺序：fresh refs→分支CI→服务器一致性备份+停timer→main部署→预览/apply/复查零待发与审计→交接。真实登录浏览器/助教操作、Claude Docs外部说明未验/未更新（无文档链接）。

## 2026-12-05 — 自动布置（任务安排）停用：入口移除、定时发布停止、遗留安排一次性取消脚本（已推分支，未部署）

- **需求**：用户告知自动推送已全部暂停、助教觉得不好用，决定“以后彻底不用这个自动布置的功能”。布置任务统一用「每日跟进」表格。
- **范围**：Claude 云端会话，分支 `claude/laughing-hypatia-s9j3rj`（基线 main `fa49878`）。
- **实现**：
  - 入口：侧栏「任务安排 试用」和任务管理页「提前安排任务」按钮已删；`/task-planner` 改为 302 到 `/followup`。
  - 定时发布：`scripts/run_task_planner.py` 改为只输出 `{"retired": true, "published": 0}`，不读写数据（服务器 timer 未关前空跑无害）；`deploy/task-planner/*` 单元文件加停用注释。
  - 遗留数据：新增 `services/task_planner_retire.py` + `scripts/retire_task_planner.py`，默认只出报告；`--apply` 在写锁下一次事务：关掉所有学生的自动布置开关、所有未取消学习线改 cancelled、所有 draft/ready/blocked/failed 安排改 cancelled，每项写 `task_planner_event`（detail “自动布置功能停用”）；已发布任务、答案、成绩不动；重复执行为空操作。取消后 `_line_for` 不再命中，旧自动任务在表格和今日处理里可正常补做、续排。
  - 文档：`TASK_PLANNER_*.md` 顶部标“已停用，仅作历史记录”；`TASK_DAILY_DESK.md`、`FOLLOWUP_BOARD.md` 同步。
- **刻意未做**：没删任务安排代码和表。目录/选题（`/api/task-planner/catalog`）、`task_planner_resources`、`HistoryIndex`、`planner._student` 等仍被今日处理和表格使用；纯自动布置部分（任务安排页 JS、学习线/周计划/收件箱/allocator 及其测试）等遗留数据取消并确认无人使用后再单独清理。启用自动布置的 API 仍在但已无入口，且定时脚本不发布。
- **服务器手动步骤（部署本次代码后执行；需有服务器权限的人并经用户授权，本会话无 SSH）**：
  1. 按惯例先备份数据库。
  2. `cd /root/apps/studytracker && .venv/bin/python scripts/retire_task_planner.py --actor <教师或助教账号用户名>`：只出报告（要关的学生、学习线、待发安排），保存输出备查。
  3. 核对无误后同一命令加 `--apply`；再跑一次报告应全为空。
  4. `systemctl disable --now studytracker-task-planner.timer`（脚本已不发布，此步只是停掉空跑）。
- **验证**：CI 同款轻依赖 task-planner 作业 Python 271 项（新增 `tests.test_task_planner_retire` 3 项，已加入 CI）、Node 95 项全过；改动 Python 文件 ruff/black 通过。脚本在临时 SQLite 上冒烟：报告 → `--apply` → 再次为空 → 不存在的账号退出码 2。
- **发布状态**：仅推任务分支，**未合并 main、未部署**；无生产库写入、无服务器操作、无小程序改动。
- **下一步**：用户授权部署 → 服务器执行上面 4 步 → 助教使用说明（Claude Docs）把“自动布置已暂停”改为“已停用、旧自动任务可正常补做” → 之后评估删除纯自动布置代码。

## 2026-12-04（12-05 简化并部署）— 「今日处理」并入每日跟进表格：前一天进度 + 没做的补做 + 下一份/选内容，底部一次布置（已部署）

- **需求**：用户反馈表格除登记外没有功能、今日处理“点了勾选加入补做没有清晰指引、用不起来”，要求把今日处理直接并入表格：每个学生下勾选昨天没做的和今天要做的，表格最下方一次「全部布置」；新任务可下拉选。规则由用户确定：一天多项只做了部分 → 没做的那几项可补做、那天记录照样显示没完成；单项做了一半（如听力做一半）→ 不补做，照常排下一份。
- **范围**：Claude 云端会话，分支 `claude/laughing-hypatia-s9j3rj`（基线 origin/main `7c8acf1`，分支另有 `2b23595` 文档行）。
- **实现**：
  - `services/followup_assign.py`：`plan` 每名学生列出 这天已有（含自动安排待发）/ 补做（过去两周、作答窗口已关、未补做过，且“没开始做”= `pending`、词汇未结算且无用时与完成率，或老师批改 partial/rejected）/ 做了一部分（`in_progress` 或有用时，只提示不补做）/ 仍在作答时间内 / 两周前未做数量 / 每条学习线的下一份（线的最新任务已完成或做了一部分才给；最新未开始→只给补做；今天或以后已有→不给；属于自动学习线或当天有同类自动待发→不给）。`check`/`publish` 仅接受 makeup/new、学生须在跟进名单、日期今天至 7 天内，直接调用 `task_daily_desk.preview/commit`（校验、幂等键、审计、不发通知均与今日处理相同），成功后写 `followup_log` field=`assign`。
  - `services/task_daily_suggestions.py`：把续排抽成 `line_of`/`next_form` 共用，`suggest()` 行为不变（今日处理 29 项测试不变通过）。
  - `api/followup.py`：`/api/followup/assign/{plan,preview,commit}` 三个薄接口；选内容复用 `/api/task-planner/catalog`。
  - 前端：新文件 `static/js/followup_assign.js`（UMD，纯函数可测），`followup.js` 只加挂接（渲染子行、暂停轮询、换日期前确认）；模板加「布置任务」按钮、规则说明、底部固定栏（已选 N 项（M 名学生）/勾选全部建议/清空/检查并布置）和检查弹窗；选内容抽屉支持阅读/听力/精听/词汇（词序范围）与自定义（类别+内容）。
  - 今日处理页面暂保留（自动安排「改为人工」、取消待发只在那里），`docs/TASK_DAILY_DESK.md` 顶部已注明。
- **验证**（最终简化后重跑）：CI 同款轻依赖 task-planner 作业 Python 267 项、Node 95 项全过；沙箱浏览器重走：学生A前一天 4 项分别显示没做（带补做勾选）/做了一部分 50%·10 分钟/已完成/词汇做了一部分，下一份 2 项；学生B做了一部分只显示进度、给下一份；勾选全部建议 4 项 + 选内容 + 自定义 → 检查 6 项全 ✓ → 布置 6 项，原任务显示“已补做”，控制台无错误。首轮记录：CI 同款轻依赖 task-planner 作业 Python 265 项、Node 95 项全过（新增 `tests.test_followup_assign` 14 项、`test_followup_assign_client.js` 6 项，已加入 CI）；改动文件 ruff/black 通过（仓库其余既有 ruff 报错未动）。真实应用沙箱（`tests.recovery_e2e_support` 加自写合成种子，时钟 11-05 10:00）+ Playwright：学生A昨天 4 项（未开始/做一半/完成/词汇做一部分）→ 补做 1 项、下一份 2 项（词汇 21–40、阅读下一篇）、2 条“做了一部分不补做”说明；学生B单项做一半 → 无补做、给下一份；勾选全部建议 4 项 + 选内容 1 项 + 自定义 1 项 → 检查 6 项全 ✓ → 确认布置 6 项；今日列出现新任务、昨日仍为“部分完成 1/4”、勾选清空、详情记录“布置 4 项：…”；控制台仅沙箱拦截外部 CDN。沙箱已停止。
- **评估后补充（同日，用户确认）**：核对学生端代码发现，阅读题与剑桥听力/机经从小程序直接打开网页、不计时，网页只在提交时写记录，“做一半没提交”与“没开始”无法区分。用户同意：这类补做项标注“只在提交时记录，请助教判断”，暂不改学生端答题入口；并加误点门槛：记录用时 <2 分钟且完成率 <10% 按没开始（可补做），用时取 Task 与 PlanItem 较大值。新增 2 项测试（共 16 项）。
- **再次调整（12-05，用户决定）**：去掉 2 分钟 / 10% 门槛，“是否补做由助教决定”。现在没做完且作答时间已过的任务都列入补做，标“没开始做”或“做了一部分（完成约 x%，用时 y 分钟）”；「勾选全部建议」只预选最近一次布置日没开始做的，做了一部分的默认不勾、下一份照常给；“只在提交时记录”提示只跟在“没开始做”项后。助教勾选做了一部分的补做也能正常布置（新增测试，共 17 项）。
- **最终简化（12-05，用户决定，当前生效）**：用户认为补做栏堆积太多、规则太细反而难操作。现在每名学生只显示**布置日前一天**的任务和进度（已完成 / 做了一部分（完成约 x%，用时 y 分钟）/ 没做 / 还能继续做 / 已补做 / 老师退回），更早的切换日期或到任务管理看。只有**完全没做**（或老师退回）且不属于自动安排的才有补做勾选框；做了一部分的不补做、下一份照常排。去掉了“两周内补做列表”“两周前未做数量”“只在提交时记录”提示和灰色说明列表。`plan` 返回改为 `previous: {date, tasks:[{task_id,date,title,status,label,minutes,can_makeup}]}`（删除 `makeup/open/older_unfinished/skipped`）；「勾选全部建议」= 所有 `can_makeup` + 全部下一份。服务端 `check/publish` 未变（仍走今日处理检查）。测试改写为 16 项（删掉“助教补做做了一部分的”一项）。
- **自动布置已全部暂停（12-05 用户告知）**：助教觉得不好用，用户决定“暂时不用管”。暂停只改 `task_planner_student.enabled`，学习线仍为 ready、待发安排仍在。表格据此调整：学生未启用自动布置时，当天待发安排标“自动安排已暂停，不会发”，且不再挡同类下一份（新增测试，共 17 项；CI 同款 Python 268 项）。已发出的旧自动任务补做仍要到今日处理“改为人工”（会取消该线待发安排，未做批量处理，未写生产库）；若决定彻底弃用自动布置，可再评估批量取消学习线。
- **发布状态（12-05 已部署）**：用户授权“可以了”。main 未变动（`7c8acf1`），快进到 `f2123c1` 推送：[Deploy47466308248](https://github.com/KB77GG/studytracker/actions/runs/47466308248) success；main CI 47466308362 与分支 CI 47466304905 的 test / task-planner / account-provisioning 全成功，lint 仍为既有 advisory 失败（旧脚本 import 排序等，未涉及本次文件）。生产公网只读：`/followup` 302→登录、`/api/followup/board` 与新接口 `/api/followup/assign/plan` 匿名 401；`followup_assign.js`、`followup.js`、`followup.css` 与提交 SHA 一致。未登录做真实布置，无生产库写入、无 schema 变更（`followup_log` 复用现有表）、无小程序改动。
- **助教说明**：Claude Docs「每日跟进使用说明」（https://claude.ai/artifact/Htzukff8wXWbV9t7UEGbNq）已在「每天怎么用」后新增「布置任务」一节（步骤、前一天状态对照表、自动布置已暂停说明）。
- **下一步**：助教试用表格版布置，观察是否还需要今日处理入口（自动安排「改为人工」、取消待发目前只在那里）；自动布置暂时不管，若决定彻底弃用再评估批量取消学习线（需用户授权，属生产库写入）。

## 2026-12-03 — 每日跟进（助教共享跟进表）已部署：含 Codex 审查的 4 个问题 + 2 处逻辑修复，待小范围试用

- **需求**：助教每天手写在线跟进表，所有助教交错接触学生，表用于内部交接、负责人查看。用户确认先给杨思梦、王梓洁试用；用户提供的在线表导出 xlsx（含学生姓名与备注）**只用于设计导入和本地测试，未提交、未进仓库**。
- **范围**：Claude 云端会话，分支 `claude/laughing-hypatia-s9j3rj`（基线 origin/main `560ac95`）。第一版 `7fa0dc1`（功能）+ `0c96337`（交接）已推分支，分支 CI 47124953027 三个业务作业成功。之后 Codex 在用户 Mac 本地审查（报告只在其本机 `review-followup-20261203` 工作树，未推送），本轮按审查修复。
- **功能概要**：`/followup` 共享表；昨日/今日/本周完成、口语练习记录、排课当天/明天有课、考试倒计时自动算；盯催/来机构/口语/当天特殊备注与长期安排在线编辑，每格留人和时间；30 秒轮询；在线表 xlsx/粘贴预览导入。
- **本轮修复（均先用合成数据复现，再修）**：
  1. 真并发同格保存：原先无锁“读-比对-写”，无记录时第二个请求 500（UNIQUE），有记录时后者静默覆盖。现所有写入先取 SQLite 写锁（复用 `begin_assignment_transaction`），一成功一 409。测试 `test_true_concurrent_same_cell_saves_one_wins` 强制两请求都过比对后再写。
  2. 旧导入预览覆盖新内容：预览哈希现包含将被覆盖字段、当天备注、常规事项的当前值；导入提交也在写锁内复核。前端遇 `preview_changed` 自动重新预览并保留勾选。
  3. 保存失败编辑框关闭、内容丢失：现失败不关闭，原文保留并就地提示；冲突时显示对方版本，确认后再点保存才覆盖。详情抽屉字段只在成功后更新基准。
  4. 今天排课成功、明天失败显示“明天无课”：现分别记录，明天读不到时 `classes_tomorrow=null`，页面提示“暂时读不到明天的排课，请到排课系统确认”。
  5. “已提醒”≠处理完：已提醒仍未完成的学生留在「只看需要跟进」，告警分“未完成且未提醒 / 已提醒仍未完成（谁几点）”，新增「再提醒」记录新的人与时间。
  6. 往日完成情况时间口径：`followup_day` 新增 `seen_*` 列，看板打开期间状态变化或每 10 分钟记一次当天状态（尽力而为，失败不影响看板）；往日与“昨日”列显示“当时 x/y（截至 hh:mm）”，之后变化标“现在 … · 后来补完/后来有变化”，当天无人查看则注明。Task 自身时间戳写法不一致（local/UTC 混用、多路径不写），故不从任务时间反推。
  - 另修：同一文件再次选择不触发预览（打开导入时重置文件框）；导入支持只勾部分学生（`only`，空列表=只导入事项/链接）。
- **验证**：CI 同款轻依赖（Python 3.13，TZ=UTC）task-planner 作业 Python 251 项、Node 89 项全过（新增 `tests.test_followup` 共 17 项、`test_followup_client.js` 5 项）；改动 Python 文件 ruff/ruff format/black 通过。真实应用沙箱 `python -m tests.recovery_e2e_support --serve`（合成数据，时钟 11-01→11-02）+ Playwright Chromium 逐项验收：部分勾选导入 1 人；A 预览后 B 改备注 → A 提交被拦、自动重新预览列出“有更新：备注”、B 内容保留；已提醒仍未完成仍在筛选内、再提醒成功；断网保存编辑框与长备注保留、恢复后重试成功；冲突显示对方版本且自己内容保留、再次保存成功；明天排课提示正确；次日“昨日”显示“当时 未完成 0/1（截至…）”；390px 无横溢出；控制台仅 CDN 断网、预期 409×2 与故意中断 1 次。沙箱已停止。
- **发布状态（最终）**：用户授权“可以合并部署”。main 未变动（`560ac95`），快进到 `1b5c953` 推送：[Deploy47136367300](https://github.com/KB77GG/studytracker/actions/runs/47136367300) success；[mainCI47136367344](https://github.com/KB77GG/studytracker/actions/runs/47136367344) 与分支CI47133341813 三个业务作业全成功，lint 仍为既有 advisory 失败。生产公网只读：`/followup` 302→`/login?next=/followup`；`/api/followup/board` 匿名 401（蓝图已注册、应用已以新代码启动）；`followup.js`、`followup.css`、`task_daily_desk.js` 与提交 SHA 一致；`/tasks` 302、`/login` 200、`/task-planner/batch` 仍 404。云端无 SSH，未查服务器 HEAD/systemd/表结构；未登录做真实操作。启动时 `ensure_schema` checkfirst 新建 5 张 followup_* 表（含 `seen_*` 列，表从未上线，无迁移）；无其他生产库写入；无小程序改动。生产 Python 3.10 兼容已注意（`timezone.utc` 带 noqa）。
- **试用安排（采纳 Codex 建议）**：不全员长期双填。先选 5–8 名覆盖固定/机动/常拖欠的学生，导入时只勾这些人；短期核对自动数据准确后，这批学生只在新页维护、旧表留档，其他学生照旧；观察记录耗时、重复催促、漏跟进是否下降。导入按姓名匹配学生档案，英文名/昵称需先核对或手动「＋ 加学生」。
- **文档**：使用说明 `docs/FOLLOWUP_BOARD.md`（与「今日处理」分开）；给助教转发的 Claude Docs「每日跟进使用说明」：https://claude.ai/artifact/Htzukff8wXWbV9t7UEGbNq（需用户在页面 Share 中共享后助教才能打开）。该链接记录仅在任务分支，main 未同步。旧 Claude Docs「表格批量布置使用说明」（claude.ai/artifact/Ty7zhUiLFkDbf9NBy4VgGp）已在顶部加“已停用（2026-12-03）”说明并指向今日处理，原文留档未删。
- **下一步**：杨思梦/王梓洁登录后打开「每日跟进」，按试用安排导入 5–8 人 → 核对自动数据 → 收集耗时、重复催促、漏跟进反馈。建议 Codex 用其本机复现步骤对 `1b5c953` 复核。第二阶段（常规安排结构化 → 一键生成当天任务、接今日处理）待试用后。

## 2026-12-03 — 充值后补译746词条，累计13,339条已生效

- **完成/外部状态**：用户完成阿里云充值并要求继续；生产真实Qwen qwen3.6-plus调用恢复，109批异常内容两轮复核完成。Codex逐条审读799个模型通过候选、剔除63个，95个短语规则修正91词条；新增746条/146书已入库，累计13,339条/187书逐条校验全过。2,487条原中文说明保留，353条仍待原文/语义核查，不能称全错。当前事实以本节与recovery报告为准，下面Arrearage记录为历史状态。新中文仅展示，未改英文/出题/成绩/进度。
- **实施树/Git**：`/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker` / `codex/vocabulary-collocation-zh-20261202`，开工04e53f8c clean，fresh main后fast-forward至`0259a37d1ebe34fb9f7f6acef1a77ed4ed7e95b8`，保留其他任务已上线改动。本轮只新增release/recovery-20261203的云复核/组装/演练/核验脚本与审核JSON、日志、报告，更新维护手册、报告/计划入口和两交接；没有产品改动，以skip-ci提交推两分支，最终文档HEAD用git核对。
- **发布与生产写入**：生产 `/root/apps/studytracker` HEAD `a39e9c1b78f34f6b2e27677b566aab8570cf188d` 是其他任务此前部署；本轮无新部署/重启/schema/环境修改，小程序未改未上传提审发布。746条按146书短事务只写usage_pattern_glosses_json，0冲突/invalid，repeat为0变更/746 unchanged。本轮旧字段SHA前后均b53581c00b9f324838317abb4329f1afbad110fd7c5cf4ecd2f61327becf313b；与上轮cf5494…的期间差异未归因，不覆盖其他人的更新。原12,593条和新增746条累计来源/值/展示全部匹配，无清单外写入。服务59/59通过，active/running、NRestarts0、1worker/gthread6/5002。
- **验证与命令**：实施树使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`：`-m unittest tests.test_vocabulary_collocation_glosses -q` 9通过（既有sqlite ResourceWarning保留）；`docs/reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/test_recheck.py -q` 3通过；同目录rehearse.py导入/幂等/回滚746全过，verify.py累计13,339逐条全过。`docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head a39e9c1b78f34f6b2e27677b566aab8570cf188d --samples`59通过。定向ruff/black/diff通过。未重跑产品未变的整套CI/浏览器，未验真实学生答题/教师UI。
- **归档/回滚**：本轮journal SHA `ec6aff87a55593f7b4a9d3f87e2313bbd9e372a40acf1e896158980dbaafd1ed`，与来源/候选/校准/失败/拆批记录保留本机忽略tmp/collocation-recovery-20261203，缓存压缩包/journal/manifest/待办已在服务器私有 `/root/backups/collocation-zh-20261203/recovery-20261203/`，0700/0600与SHA已核验。先前备份与journal不覆盖；条件回滚仅本轮746新列值。凭据留服务器；不记录金额/支付资料/学生隐私。云请求已退出，本轮无临时.venv或本地服务。
- **原资料树**：`/Users/zhouxin/Desktop/studytracker` / main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，既有8M/27顶层U/0staged保留，包含并行助教跟进方案；只增量镜像两交接，其他6M SHA不变，不pull或覆盖。旧树仍无本轮产品代码，本机交接镜像不等于其Git已更新。
- **下一步**：查看 `docs/reviews/vocabulary-collocation-zh-20261202/release/recovery-20261203/README.md` 与 remaining-exceptions.json。自动生成已恢复，不重复充值排障或全量跑批；教师核查353条，英文修改另审出题/任务影响。两树交接同步；本轮无未提交产品，文档/证据已随skip-ci远端同步，原始缓存仅本机与服务器私有备份可取。

## 2026-12-03 — 表格批量布置已下线；今日处理三处修复已部署，生产只读核验通过

- **需求**：用户请 Claude 评估 Codex 新增的「今日处理」（每日处理台，`dba2a988`）是否可行，并去掉表格批量布置页面和功能。
- **范围**：Claude 云端会话，分支 `claude/laughing-hypatia-s9j3rj`，基线快进到 origin/main `e958197`。
- **移除（`3efc82e`）**：
  - 删除 `/task-planner/batch` 页面、`/api/task-batch/*` 接口、`task_batch*` 前端脚本与样式、侧栏/任务安排/任务管理入口、`docs/TASK_BATCH_IMPORT.md`、对应测试，以及 `services/task_batch_import.py`。
  - 今日处理仍依赖的共享部分保留并精简：`task_batch_directory.students`（拼音、我负责的）；`task_batch_progress` 续排引擎（「建议下一份」用；去掉批量生成，词汇上限改为 1200 与单任务上限一致）；`task_batch_matching` 的 `CatalogIndex.by_id`/`apply_mode`。
  - `task_planner_resources` 去掉仅批量页用的 `payload_memo`，与第二版前一致；`catalog_items`、`ordered_candidates`、`staff_guard` 仍被使用，保留。
  - 共享测试夹具移到 `tests/task_progress_support.py`（`ProgressFixture`），`tests.test_task_daily_desk` 改引用；新增 `tests.test_task_progress`；CI 同步。模块名暂保留 `task_batch_*`，避免与其他会话的在途改动冲突。
- **今日处理修复（`27182fa`）**：
  - 问题：并发重复提交同一补做时，无锁预检会读到中间态而误报「已经布置过」（不会产生重复任务）。
  - 修复：报错行在写锁内复查，若已被并发请求完成则报 done，其他错误不变。
  - 效果：`test_concurrent_same_source_commits_create_exactly_one_task` 原 main 上 12 次失败 7 次（CI 可能随机红），修复后 25/25 通过。
- **今日处理修复二（助教实测报错后）**：
  - 现象：助教杨思梦反馈“推了之后没有出现新任务”，截图显示提交按钮为“加入待确认清单”，清单检查又以“不会自动重复添加”拦下同一份未开始材料。
  - 修复：`static/js/task_daily_desk.js` 只在今日处理「机动选题/原位选题」打开抽屉时收集进清单，顶部「布置新任务」每次打开都恢复直接布置（含原微信提醒），收起面板也关闭收集。
  - 测试：`tests/test_task_daily_client.js` 改为先从今日处理打开再收集，并新增普通布置不进清单用例（Node 6/6）。
  - 真实应用沙箱 `python -m tests.recovery_e2e_support --serve`（合成数据，轻依赖）验证：顶部按钮“添加”直接生成任务；机动选题进清单不生成任务；页面0错误。
- **评估结论（已告知用户）**：
  - 默认拦截直接布置的问题已由修复二解决（见上）。
  - 「建议下一份」一次一份、需原任务已完成，不能提前排多天。
  - 无生产规模耗时与真实助教试用证据。
- **验证**：CI 同款轻依赖、TZ=UTC，task-planner 作业 Python 234 项（含 test_task_progress、test_task_daily_desk）与 Node 83 项全过；改动文件 ruff/black 通过。`test_task_daily_e2e` 需全量依赖，未在本机跑，由 CI test 作业覆盖。未做浏览器验收（移除只删入口与文件）。
- **发布状态（最终）**：用户授权部署。推 main 前发现 main 已有 Codex 搭配中文提交（`3d00fac`/`04e53f8`），合并为 `a39e9c1`（仅两份交接文件冲突，保留双方条目）；合并后本机复跑 progress/desk/搭配测试与 Node 20 项、真实应用沙箱启动（/tasks 302、批量页404）后推分支与 main。[Deploy47028632618](https://github.com/KB77GG/studytracker/actions/runs/47028632618) success；[mainCI47028632911](https://github.com/KB77GG/studytracker/actions/runs/47028632911) 与分支CI47028629337 三个业务作业全成功，lint 仍为既有 advisory 失败。生产公网只读：`/task-planner/batch`、`/api/task-batch/bootstrap`、`task_batch.js` 均404；`/tasks` 302→登录；`/api/task-daily/bootstrap` 匿名401；`task_daily_desk.js` 与本地修复版 SHA 一致；任务安排302、login 200。云端无 SSH，未查服务器 HEAD/systemd；未登录做真实布置。无生产库写入、无 schema 变更、无小程序改动。Claude Docs「表格批量布置使用说明」已过时，未删除，待用户决定。下一步：请助教刷新任务管理后用顶部「布置新任务」确认直接布置恢复。

## 2026-12-03 — 搭配中文已上线，12,593词条回填与逐条验收完成

- **结果/范围**：16,179条有补充内容的词条已全部分类：12,593条补入逐条中文（187书），2,487条已有中文说明保持原样，1,099条原文或语义待核查继续展示原文。网页熟悉与普通/订正/复习答后及恢复共用清爽中英行，窄屏减少嵌套。新译文只作展示，原英文出题/判分/任务hash/学习进度未改；小程序未改、未上传/提审/发布。当前事实以本节为准，下方12月2日记录是历史阶段。
- **工作树/版本**：实施 `/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker` / `codex/vocabulary-collocation-zh-20261202`，起始基线e9581971；业务HEAD `3d00facb8b95c847c959016ad782cac94476e70b` 已commit/push任务分支和main，并已部署。后续收尾仅release工具/证据/说明与fixture import排序，以skip-ci提交推两分支，不重复部署；最终文档HEAD以git log核对。业务代码可跨电脑获取，原始词汇候选只在本机忽略目录和服务器私有备份。
- **部署验证**：分支CI47006805519、main CI47007458898均overall success，test/account-provisioning/task-planner三个业务job全部成功；advisory lint仍有全库格式告警，首次本次fixture两条排序已收尾修正，不宣称全库lint干净。Deploy47007458906成功。生产 `/root/apps/studytracker` HEAD3d00facb、tracked clean、active/running、NRestarts0，08:57:49 CST启动，实际1 worker/gthread6/5002。首次55项、样本后59项、全量后59项代码/静态/鉴权/运行核查均通过；没有生产登录后UI/学生代答验收。
- **数据库与回滚**：先在 `/root/backups/collocation-zh-20261203/pre-migration.db` 私有备份（344686592字节、quick_check=ok），独立加nullable译文列，重复迁移无增量，再发布ORM。4reserve先导入，全量按187书短事务再写12,589条；重复dry-run为0变更/12,593 unchanged，0冲突/invalid。逐条核对12,593条存储JSON、来源指纹与display_items全部通过，清单外新字段0。dictation_word全部旧字段SHA自迁移前到导入后不变：`cf5494a7110f2c2a44b74fe07cc89cfcae143ca138079224d4da19bcfd2a4a0b`。未查询学生表或修改成绩/进度。before/after journal SHA `71f557b90673773f17585805a6b122142587ccb9ec01f06c5e353f17ac2434c2` 已保存同服务器私有目录；回滚用部署的backfill脚本rollback模式，先dry-run，匹配after与来源才还原，不覆盖整库新记录。
- **翻译/外部状态**：15,929严格来源去重组、797批完成生成与独立语义校对，异常小批复核；Codex查看353词条覆盖188书，23类短语修正32词条，最后40词为Codex直接翻译/核对并保留不同origin。不冒称老师全量人工审核。旧默认qwen3-max-2026-01-23真实404，账号模型清单及探针确认qwen3.6-plus可用，两个默认已随业务修正；密钥留服务器进程，无复制/打印/.env修改，无本地重模型。**末段Qwen HTTP400/Arrearage，当前自动生成因账户账务不可用；已有译文正常展示，教师可手动编辑。未付款/改账务/绕用其他密钥。**
- **精确验证**：完整主回归命令在 `docs/reviews/vocabulary-collocation-zh-20261202/README.md`，本轮日志在release：Python214、Node92、原生3.10计28通过，默认修正后新模块9通过（重叠不相加）。`TZ=UTC /Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/test_translation.py -q` 为批量隔离/降级契约3通过；全16,179词条合成库导入演练通过。`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/release/verify_release.py --head 3d00facb8b95c847c959016ad782cac94476e70b --samples` 为生产59/59；同解释器运行release/verify_data.py为12,593逐条全过（只读）。上轮Chromium13项保留，本轮真实长搭配组件320/390/768/1280px无横溢出；未冒称Safari/真机/音频/真实老师使用验收。
- **文件/脏状态与清理**：本轮20个业务路径详release/production-final.json，已随3d00facb提交；收尾修改两交接、维护手册、计划与父报告，新增release生成/审核/导入/核验脚本、JSON日志、异常与抽查清单、长搭配截图，fixture只排序import；全部随收尾文档提交，无未提交产品。临时.venv软链接移除、测试服务已停、云调用进程已退出；本机忽略 `tmp/collocation-release-20261203/` 与缓存压缩包保留，服务器私有备份归档SHA/权限已核对，词汇回滚可用。原树 `/Users/zhouxin/Desktop/studytracker` / main@`6ded77d24586327ad94e151e172ae4811b4a2eed` 原8M/27顶层U/0staged保持，只镜像两交接；其余6M的SHA仍与本任务基线一致，原业务没pull或覆盖。原树未跟踪路径沿既有worktree-status记录，不在本次提交范围，不能当作拥有新代码。
- **下一位可执行**：先进入实施树核对git；最新发布/异常/精确命令/私有回滚位置看 `docs/reviews/vocabulary-collocation-zh-20261202/release/README.md`，维护规则看 `docs/VOCABULARY_COLLOCATION_GLOSSES.md`。阿里云账务恢复后做单条探针再自动生成；老师按release/translation-exceptions.json核查1,099条，原英文修改需另审出题/任务影响。不要重复跑全量生成，不把模型校对说成人工全量审核，不在旧资料树直接pull。

## 2026-12-02 — 搭配中文释义本机实现完成，待全量译文与发布

- **授权/范围**：用户批准实施，并要求页面整洁。网页熟悉材料、普通/订正/复习答后及恢复增加逐条中英；桌面留白、轻分隔、窄屏两列，手机反馈减少嵌套边框。保留原英文出题、判分、任务 hash、学习进度；小程序界面未改。
- **实施树/Git**：`/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker` / `codex/vocabulary-collocation-zh-20261202` / HEAD及基线 `e9581971b92eeb66aa188d8a0bdc0c9ea1f1b4a0`，开工clean，当前未提交。13个既有产品/测试/CI文件修改、6个新文件，完整路径/SHA见该树 `docs/reviews/vocabulary-collocation-zh-20261202/product-manifest.json`；加本轮两交接后15M，未跟踪详见worktree-status。无staged。
- **新增路径/用途**：`services/vocabulary_collocation_glosses.py`（指纹/校验/审核/批量补熟悉/CAS）；`scripts/{migrate,backfill}_vocabulary_collocation_glosses.py`（独立迁移、导出/生成/审核/导入/条件回滚）；`static/js/vocabulary_collocation_editor.js`、`static/css/vocabulary_collocation_editor.css`（教师校对弹窗）；`tests/test_vocabulary_collocation_glosses.py`（行为回归）；`docs/VOCABULARY_COLLOCATION_GLOSSES.md`（维护/发布手册）、`docs/requirements/vocabulary-collocation-zh-plan-20261202.md`（历史计划与当前状态入口）、`docs/reviews/vocabulary-collocation-zh-20261202/`（日志、真实截图、复现脚本、只读盘点和4词条样本）。
- **机制**：新增可空Text字段，原英文/来源指纹匹配且独立已审才显示；生成永远pending，旧整词批准不代审。旧熟悉快照返回时批量补译文，不改groups_json；译文修正/撤回/源变化均生效。后台旧请求兼容，并发更新409；回填只写新增列且幂等/条件回滚。新词增强两入口接候选。
- **验证**：Python3.13主回归213通过，补去重断点测试后新模块9通过（重叠不相加）；Node92通过；原生3.10.20独立环境28通过。真实Chromium13项/0 pageErrors，综合完整错答→反馈→刷新→订正→完成，复习反馈→刷新→结算→返回，后台真实保存；320/390/768/1280/1440无横溢出。4个真实reserve来源样本仅在临时合成库迁移/dry-run4/import4/repeat unchanged4/rollback4通过。定向ruff/black、JS语法/diff通过。精确命令和首次失败/修复保留于报告README及logs；已加入CI，未运行远端CI。
- **数据/阻塞**：通过既有SSH alias用sqlite mode=ro，只读词书/词条必要字段；生产`/root/apps/studytracker/app.db`未删除词书30,282词条，其中16,179带搭配，新列不存在。4个reserve已审样本由本轮agent核对，尚未业务老师复核/导入；2个无搭配reserve跳过。本机无可用Qwen key，未真实调用模型/全量生成，未取用服务器密钥；全量语义审核、分书覆盖与异常待办。不得称全部译文已补齐。
- **发布边界**：本轮后端/网页/数据库均未部署或写生产，无commit/push，全部新增仅本机；同macOS用户可读，其他电脑不可通过Git取得。无小程序改动/上传/提审/发布。本轮未核服务器HEAD/systemd/部署脚本，之前任务的发布记录不作本功能上线证据。只读词库盘点不等于生产UI验收。
- **资料树保护**：`/Users/zhouxin/Desktop/studytracker`仍main@`6ded77d24586327ad94e151e172ae4811b4a2eed`、behind193，原8M/27顶层U/0staged保留。M=AGENTS.md、design-qa.md、两交接、static/style.css、templates/listening/{index,test_practice}.html、templates/login.html；既有U详细路径与SHA审计在本轮worktree-status。此树本轮仅两交接顶部镜像，没有产品代码；其余6M的SHA与进入本任务基线一致，不pull或覆盖。
- **清理/限制/下一步**：临时5122合成服务已停，.venv软链接已删；没有真实学生写入。未验Safari/真机/真实音频/完整后台外壳，Qwen仅mock。下一位进入实施树核Git，配置本机凭据后按书生成并语义复核；获得对应commit/push/生产写入/发布授权后，按手册先私有备份并独立加列、再发布新ORM、先样本再分书导入。先迁移是硬顺序，缺列不可启动新ORM。两树两交接已更新。


## 2026-12-02 — 每日任务处理台已部署，可在任务管理试用

- **工作树/版本**：实施树 `/Users/zhouxin/.codex/worktrees/task-daily-workbench-20261202/studytracker`，分支 `codex/task-daily-workbench-20261202`，基线4ad2e687。业务HEAD `dba2a988fb31290e682941c85c4e3f4178569d74` 已commit、push到任务分支及main并部署；本节及发布证据为基于此HEAD的skip-ci收尾文档，最终文档HEAD以`git log -1`核对。另一台电脑可拉取这些已推送内容。
- **完成**：`/tasks`顶部今日处理，学生未完成/当日/近期记录，同页进度，源任务完整补做，机动选题，明确下一份建议，统一检查确认；明确取消所选学习线全部待发项后人工接手。新建任务保留旧答案/成绩/计时，有旧补做追溯、防重、提交时复核、并发保护及失败隔离；不批量关闭学生自动开关，不发送通知。
- **验证**：本机安排回归260，追加适配用例后daily31（含2个真实应用助教→学生阅读提交E2E）通过；Node90通过；定向ruff/black/diff通过。CUA合成库跑通补做冲突→明确取消→发布、机动选题→清单→刷新恢复、同页进度；705px无横溢出，console0error。精确命令/曾失败及修复/边界在 `docs/reviews/task-daily-workbench-20261202/README.md`。
- **发布**：分支CI46887026421三个业务job成功，非阻断全库lint既存失败；Deploy46887906042成功。主分支CI46887906172也已overall success、三个业务job全部成功（main-ci.json），既有advisory lint仍failure。生产只读验收38/38：HEAD/10产品SHA/2公网资源SHA一致，trackedclean，21:06:47CST启动active/running/NRestarts0、实际1worker/gthread6/5002，登录与匿名401/no-store门禁正常。未进行真实学生写入/代答；标准部署既有幂等迁移照常，无本轮新增schema/配置，小程序未改未上传提审发布。
- **脏状态/清理**：实施树开工clean；本轮产品18文件已提交推送，本次新增生产验收器与4份发布JSON、README/两交接作为收尾文档同步；完成后clean。临时.venv软链接已移除，5098合成服务已停止。原资料树 `/Users/zhouxin/Desktop/studytracker` / main / `6ded77d24586327ad94e151e172ae4811b4a2eed` 既有8M/27顶层U保留，业务未修改未pull；本轮仅向其两交接顶部镜像本节，仍仅本机可见，不能认为该树已有产品代码。
- **原树既有路径**：M=AGENTS.md、design-qa.md、docs/CODEX_HANDOFF.md、docs/WORKLOG.md、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html。U=.tmp/、GEMINI.md、artifacts/、data/idictation_vocab_books/、data/idictation_zyz_vocab/、data/reading_study/{browse,preview}.html、data/toefl_practice/ets-practice-{2,3,4,5}/、docs/GEMINI_QUICKSTART.md、docs/VOCABULARY_REVIEW_PLAN.md、docs/design/、docs/dictation_input_policy_proposal.md、docs/dictation_strict_result_layout_fix.md、docs/requirements/、docs/reviews/、prototypes/、scripts/import_idictation_vocab_book.py、scripts/import_zyz_vocab.py、static/brand/auth-staircase-hero.png、templates/auth/、tests/test_auth_entry_pages.py、tests/test_import_idictation_vocab_book.py、tests/test_import_zyz_vocab.py、tests/test_listening_practice_context.py。用途沿既有导入/登录/听力/设计资料，不在本轮覆盖或提交。
- **未验证/下一步**：助教打开 `/tasks` 刷新，在「今日处理」用少量固定、补做、机动学生试用，核对耗时与异常提示；无真实试用与生产规模耗时证据。本版补做是完整新任务，未实现自动切剩余题目；没有可靠来源关联的重复历史仍阻断并提示核对。使用说明 `docs/TASK_DAILY_DESK.md`。下位agent在实施树先核对Git，不在旧资料树直接pull覆盖改动。

## 2026-12-01（第二版）— 表格批量布置：按进度生成 + 可编辑表格，已部署，生产公网只读核验通过

- **需求**：用户看过第一版（粘贴表格，已于 `2709962` 上线）后要求：表格直接在网页里编辑，学生/内容/方式下拉选择；不手打学生名；按每个学生自己的进度自动排内容（用户确认“主要是每个学生按自己进度排”，1+2+3 一起做）。
- **实现**：`/task-planner/batch` 改为“① 按进度生成 + ② 可编辑任务表”。
  - 学生：拼音首字母搜索，“只看我负责的”用 `teacher_student_link`/`primary_teacher_id`。
  - 内容：搜索下拉，标出“已布置过”。
  - 生成：按学生最近一次布置位置往下，跳过已布置、自动推送待布置、表格已有的内容；无记录且无起点时只提示、不猜。
  - 保留 Excel 粘贴。
  - 新增 `services/task_batch_progress.py`、`services/task_batch_directory.py`，`task_batch_import` 改为结构化行（`student_id`/`content_id`），前端拆为 widgets/generator/main 三个脚本。
  - 共享改动（行为不变，已有测试全过）：`task_planner_sequence.ordered_candidates` 从 `sequence_sources` 抽出；`task_planner_resources` 加只在批量请求内生效的 `payload_memo()`。
  - 说明见 `docs/TASK_BATCH_IMPORT.md`。
- **验证**：
  - 自动化（CI 同款轻依赖、TZ=UTC）：task-planner 作业 Python 230 项（`tests.test_task_batch_import` 39 项）全过；Node 85 项（`tests/test_task_batch_client.js` 7 项）全过；改动文件 ruff 通过。
  - 浏览器：本机 Chromium harness（真实蓝图 + 仓库真实阅读/题型题库 + 合成学生/词书/历史任务，替身 base.html）走通拼音选人、起点搜索、生成18行（续接/起点/词汇跨册均正确）、单元格改学生、内容“已布置过”标记、粘贴含多项与找不到的行、下拉解决、批量删除、布置、移除已布置、再次生成接着新布置往下、390px 无横向溢出，0 页面错误。
  - 修复的界面缺陷：快速输入回车取到旧候选；Esc 清空内容；内容标题截断。
  - 性能：约200行检查 1.0s、生成 0.7s（本机合成数据）。
  - **未验证**：生产真实学生历史下的续排效果、听力/精听（仓库无音频）、真实词书标题的“同系列”分组、完整后台渲染。
- **发布状态（最终）**：用户授权上线。`9835bfa`（业务）+ `99ee608`（交接）推分支，[分支CI46671244418](https://github.com/KB77GG/studytracker/actions/runs/46671244418) test/account-provisioning/task-planner 全成功后快进 main 到 `99ee608`。[Deploy46676956855](https://github.com/KB77GG/studytracker/actions/runs/46676956855) success；[mainCI46676956922](https://github.com/KB77GG/studytracker/actions/runs/46676956922) 三个业务作业成功；advisory lint 仍为既有文件（app.py 21条），新改文件0条。生产公网只读：新脚本 task_batch_widgets.js / task_batch_generator.js 由部署前404变为可取，6个页面静态文件 SHA 与本地一致；`/task-planner/batch` 302→登录；bootstrap/search/generate/parse/preview/commit 匿名均401（路由已上线）；`/task-planner` 302、login 200。云端无 SSH，未查服务器 HEAD/systemd；未登录看真实页面；无生产库写入、无 schema 变更、无小程序改动。助教使用说明文档（Claude Docs「表格批量布置使用说明」）已按第二版改写。下一步：先请一位助教用自己负责的学生生成一周、核对续排（尤其词汇分册衔接）后再推开。

## 2026-12-01 — 表格批量布置已部署，生产公网只读核验通过

- **背景**：助教反馈任务安排的自动推送“推得比计划多”“莫名其妙被终止”，仍每天手动推送约2小时。本会话只读代码分析（云端无 SSH/生产库，**原因未用生产数据核实**）：多推更可能是一条安排拆成多条（词汇跨分册、整套阅读3篇、补做顺延另加），未见重复发送（幂等键 `planner:<id>:<student>` 防护）；终止更可能是“等待上一学习日”阻塞、内容重叠进入待处理、过期不补发、学习线最长31天、仅03:05–09:00运行。核实可在服务器只读查 `task_planner_event` 中 action in (blocked, failed) 的 detail 分布。
- **本次实现**（用户批准“方案二，保留原自动推送”）：新页面 `/task-planner/batch` 粘贴表格→逐行检查→确认后立即写正式 Task/PlanItem，不经凌晨定时器；去重沿用任务安排规则并拦截与自动推送待布置安排的重叠；提交时整表复查、hash 不符返回409不写入；逐行加锁、幂等键 `batch:<批次>:<行>:<摘要>`。不新增表/不改 schema、不发微信。原 `api/task_planner.py` 的 before_request 抽成 `staff_guard` 供两页复用（行为不变）；`task_planner_resources` 新增公开 `catalog_items`，`catalog()` 改为调用它。说明见 `docs/TASK_BATCH_IMPORT.md`。
- **验证**：基线 fresh origin/main `df82e4fe`。CI 同款轻依赖、TZ=UTC：task-planner 作业全部 Python 219 项（含新增 `tests.test_task_batch_import` 22 项）与 Node 84 项（含新增 `tests/test_task_batch_client.js` 6 项）通过；新文件 ruff 通过（`api/__init__.py` 原有1条 import 排序告警未动）。本机 Chromium 用真实蓝图+仓库真实阅读题库+合成学生/词书的 harness（替身 base.html）走通：检查→下拉选择→改表变“需重新检查”→布置4条→复查显示“本批已布置”→新批次同内容被拦→390px 无横向溢出，0 页面错误。真实 app.py 整站渲染、生产题库中听力/精听（仓库无音频）与真实词书名的匹配效果**未验证**。
- **发布状态（最终）**：用户授权上线。业务提交 `b8189af` + 分支文档 `1753ee7`（该提交带 [skip ci] 导致首次分支推送未跑 CI）经 `--no-ff` 合并为 `2709962`（merge: 表格批量布置上线）；先推分支，[分支CI46658048645](https://github.com/KB77GG/studytracker/actions/runs/46658048645) test/account-provisioning/task-planner 全成功，再快进 main。[Deploy46659189066](https://github.com/KB77GG/studytracker/actions/runs/46659189066) success；[mainCI46659189113](https://github.com/KB77GG/studytracker/actions/runs/46659189113) 三个业务作业成功。两次 advisory lint failure 均为既有文件（app.py 仍21条），新文件0条。生产公网只读：`/task-planner/batch` 由部署前404变为302→`/login?next=/task-planner/batch`，匿名 bootstrap/template.csv/preview 均401，`/task-planner` 仍302、login 200；task_batch.js/css 与 task_planner.js/css 公网 SHA 与本地一致。云端无 SSH，未查服务器 HEAD/systemd/gunicorn；未登录看真实页面；无生产库写入、无 schema 变更、无小程序改动。下一步：助教登录用1–2名真实学生小批量试用，并提供实际表格样例校准“内容”写法（词书名、听力/精听）。

## 2026-11-29 — 7天热榜听力逐句精听：代码与真实数据验收完成，待本机素材激活

- **发布（本条最终状态）**：用户本轮要求按仓库约定完成兼容后端上线。业务 `7093254e722da4c086517ec17a6d403bd978a304` 已 commit/push 任务分支并快进 main；分支 CI46240262127、main CI46240586453 三个业务 job 全成功（含新精听步骤），既有 advisory lint failure（app.py 原有 21 条未增）；Deploy46240586452 success。收尾报告/交接另以 skip-ci 文档提交同步两分支，最终文档 HEAD 以 Git 为准，生产业务保持 7093254e。生产公网只读回查：80 页新脚本、3 静态 SHA 一致、80 音频可取、列表“80/80 可练习·0 可逐句精听”、65 原生显示“暂未生成”、15 旧映射按页面逐句可播；浏览器 0 错误/0 非 GET。云端无 SSH，未查服务器 HEAD/systemd/worker；无 DB/schema/配置改动、无小程序上传提审发布。**生产精听素材未上传/激活、Mac runtime 未升级**——须按报告“本机阶段”执行。
- **范围/树**：Claude 云端会话，工作树 `/home/user/studytracker`，分支 `claude/studytracker-intensive-listening-ekwr82`，基线 fresh origin/main `060d461545aa9030af74ba49877266b090f4a348`（含 11/28 导航与词汇修复），开工 clean。未接触 Mac 旧资料树 `/Users/zhouxin/Desktop/studytracker`（本会话无 Mac 连接）。云端为读取真实数据新建个人环境，仅放行 `www.9fnnn.com`、`static.9fnnn.com`、`studytracker.xin`（只做公开 GET）。
- **根因与修复**：`_transcript()` 只留外层 segment（最长 296.5s）；`renderDictation()` 只 seek 不停；`msToSeconds()` 以 >1000 猜单位（仓库 345 个机经 part 全为 int ms，17 个有 ≤1000ms 起点会误判）。新增独立精听：`services/exam_sprint_intensive.py`（官方 `sentences[]`/旧映射自有逐句时间、秒、三类有记录的最小修正、内容寻址文档绑定题目JSON SHA+音频SHA+原文SHA）、`services/exam_sprint_intensive_pipeline.py`（增量构建、逐条 checkpoint、版本缓存/按 digest 补取公开考试、服务器合并激活、整版回滚）、`services/exam_sprint_intensive_view.py`（页面/列表只给校验通过的数据）、`scripts/build|publish|activate_exam_sprint_intensive.py`、`static/js/listening_intensive.js`、`static/css/listening_intensive.css`。改动：`app.py` 机经路由 1 处调用、`services/exam_sprint.py` 列表计数/入口、`templates/listening/jijing_part.html`（精听挂载、ms 显式换算、seek 取消句窗、Storage 被禁不再整页中断）、`templates/practice/exam_sprint.html`+css、`static/js/listening_clip_player.js`（strict 不回退、计时精确停止、倍速、拖动接管）、`scripts/sync_exam_sprint.py`（prepare 后、publish 前构建精听，失败不阻断）、`scripts/run_exam_sprint_weekly.py`（精听候选与快照 SHA 同时冻结；题目发布后单独发布；失败日重试、发布 24h 最多 8 次；`--check` 状态）、`scripts/install_exam_sprint_launchd.py`（CODE_FILES+5、`intensive_enabled`、隔离 runtime 精听 dry-run）、CI 新步骤、`tests/test_exam_sprint_store.py` 路由隔离测试补依赖。不改已发布题目 JSON、target ID、模考试卷、数据库或小程序。
- **真实数据（云端离线镜像生产 80 篇）**：80/80 来源 digest 与导入版本一致，65/65 原生原文逐字一致，80/80 构建；65 官方、15 旧映射自有时间轴（本地音轨与官方不同，官方时间不适用），5,095 句，旧映射 951 句带原中文。修正：stretched_word×90、overruns_next_start×1（xiahuar_019_p3）、after_audio_end×2（xiahuar_006_p4、xiahuar_024_p4）。帧遍历时长 vs ffprobe/Chromium 最大差 0.056s。重新从零构建 80 个文档 SHA 完全一致；55 篇原生与 11/15 种子题目 JSON 字节一致，故 `expected-documents.json` 可与 Mac 构建逐篇比对。Mac 缺的 2 个原始缓存可经公共接口按 digest 补齐（演练已验证）。
- **验证（精确命令见报告 README）**：本地 CI 全部 25 个步骤复放通过（test/account-provisioning/task-planner，TZ=UTC，.venv 为 CI 同款轻依赖）；新增 Python `tests.test_exam_sprint_intensive`+`tests.test_exam_sprint_intensive_pipeline` 48 项、Node `tests/test_listening_intensive.js` 16 项；冲刺全套 290+ 通过。Chromium 真实音频：80 页 0 错误；Part1–4 16 篇 48 次首中末句（含 5 篇外层段>120s 原生、旧映射与 3 篇修正篇）全部窗口内起播、停止误差 ≤0.059s、0 次串句；交互 21/21（快速切句、1.25×、刷新恢复、Storage 失败、切标签停播、任务草稿隔离、越界时间轴、错版音频、音频 404、普通判分、返回导航、非热榜机经、手机 390px）；5,095 窗口信号检查原生仅 2 处短促回复，旧映射 61 处（说明句长停顿、整秒精度、疑似“You”残留）列在 coverage-80.md 待本机人工抽听。周更演练：缺缓存补齐、同输入零重建、新增仅建 1 篇、部分失败隔离并重试、中断续跑复用 29 篇、上传失败服务器不变、服务器音轨不符只撤该篇后恢复、整版回滚、题目与快照全程不变。基线既有失败（不在 CI、非本次）：`tests.test_listening_jijing_index_workspace`、`tests.test_web_teacher_jijing_assignment` 各 1。
- **证据**：`docs/reviews/exam-sprint-intensive-20261129/`（README、coverage-80.md/json、expected-documents.json、browser-*.json、audio-alignment-check.json、weekly-drill.json、screenshots/、全部可复现脚本与 `tools/`）；用法见 `docs/EXAM_SPRINT_RUNBOOK.md` 新增节。
- **待办**：生产精听素材上传/激活、Mac runtime 升级与人工抽听**必须在本机执行**（云端无 Mac、无 SSH 凭据），步骤见报告“本机阶段”：installer `--install --legacy-assets-root /Users/zhouxin/Desktop/studytracker` → runner 一次（或等 30 分钟检查）→ `verify_mac_candidate.py` 预期 80/80 identical → `--check` → `verify_production_intensive.py` 预期 80 ready。仅 push 代码不会更新本机定时任务；每周一 06:00 不变。
- **下一步**：后端部署并生产只读回查后，在 Mac 执行本机阶段；人工抽听报告列出的 16 篇首中末句及旧映射标记句；如确认个别旧映射错位，再对该篇做本机对齐，不默认全量转写。

## 2026-11-28 — 词汇反馈修复已部署，开关保持开启

- **授权/版本**：用户明确“把修好的先上线”；暂停新增中文尾字/同义表达容错，发布已验证的完整列义规则版本，事先已明确“合理/合理的”尚未放宽。产品9d1387d3，整合最新main b71c85b3后业务`f2ed254d11bfbcbcd56ca3d2ef9c178ed9013886`已commit/push任务分支及main，Deploy46162013488成功，2026-11-28 23:51:31 CST生产启动。收尾文档另以skip-ci同步两远端分支，不重复部署；最终文档HEAD用git核对，生产保持已验业务SHA。
- **实施树/范围**：`/private/tmp/studytracker-web-vocabulary-feedback-20261128` / `codex/web-vocabulary-feedback-20261128`，原基线9c211ee8，开工继承局部修复8M/2U；完整13产品+5测试+1CI及全部既有反馈证据已提交推送。原答案留空/正确词误拒、G1反义包含误判、G2格式容错、D1合法搭配、D2目标词、F1旧结果说明/草稿、F2丢回包刷新反馈全部修复；零DML recover服务、Storage和新结算journal边界经独审。无模型/表/巨型app.py/miniprogram.py/微信前端修改，历史首答不重评。当前完整列义规则也影响共享后端的小程序中文输入，未承诺任意同义改写通过。
- **整合验证**：13产品与5测试SHA与complete-fix最终版一致，只有CI合并保留双方；两交接冲突保留双方记录。`release/run_checks.py py313|py310|node`分别执行，两Python各652主回归+20日期+69刷题/导航+27旧听写全部通过；Node243、退出9、拼写guard通过。解释器为旧资料树`.venv/bin/python`与`tmp/web-vocab-py310-20261126/bin/python`，TZ=UTC同CI；3.10主套件有旧datetime.UTC兼容入口，之前新增23原生验证仍有效。12静态/19源SHA通过。首轮误将导航放普通runner导致缺表、非UTC旧测试日期偏移已保留失败并修测试运行入口，未改产品/断言。原始log/patch尾空格单列，不声称所有历史证据diff检查无警告。
- **CI/生产**：分支CI46161434783 overall success、三个业务job成功；非阻断advisory lint失败披露。main CI46162013385同一SHA overall success、三个业务job全部成功。生产只读预检17/17、后验48/48：HEAD f2ed254d、tracked clean、active/running/NRestarts0、实际单worker、gthread6/5002，13产品及公网6JS SHA一致；词汇page/state匿名401 identity_missing/no-store，开关仍开启。未读学生库/会话、无生产POST/手工历史写入/配置改动，无小程序上传提审发布；正常部署重启由既有Actions脚本完成。
- **证据/边界**：`docs/reviews/web-vocabulary-feedback-20261128/release/README.md`及*-commands.json/CI/生产JSON可跨机取得，原测试/审计为历史不混淆当前发布状态。真实HTTP物理丢回包验证已通过且产品SHA一致，不是浏览器实测；Chrome连接/锁屏未打开验收页，IME/原生缩放/手机互切仍未补。完全禁Storage整页刷新无本地receipt保证，组内被后续覆盖的旧订正不能凭空恢复。旧5117合成服务已停，其余服务未动。
- **未提交/下一步**：仅`docs/reviews/web-vocabulary-feedback-20261128/meaning-variants/material/probe.py`与`result.json`为暂停的本机材料研究，未跟踪、不部署；没有未提交产品修复。收尾文档随后skip-ci提交推送。学生需刷新页面取得新脚本。后续中文容错若恢复，先定受控等价表达及正反例，不能恢复任意子串/全局删字，也不要自动改旧成绩；新任务在fresh main隔离开发。主报告留清晰限制。

本树是实施树，业务HEAD f2ed254d，产品/测试已同步远端；收尾文档另以skip-ci提交推送，最终文档HEAD用git核对；暂停材料研究2文件为1顶层U。

## 2026-11-28 — 网页刷题第二批导航已部署

- **授权与发布**：用户明确允许修复后直接部署；产品提交`9bf0cf7a677bf95d13039cc43732fd219b66cd72`，随后仅测试契约适配提交`695f84d68d2d29657ee9526918ab0365e21eaefa`已commit/push任务分支及main（普通fast-forward）。生产业务HEAD为后者，2026-11-28 12:23:20 CST启动。本次收尾证据/交接另以skip-ci文档提交同步main及任务分支，不重复部署；最终文档HEAD请用git核对，生产保持上述已验业务SHA。
- **实施树/源树**：`/private/tmp/studytracker-practice-web-batch2-20261128` / `codex/practice-web-batch2-20261128`，基线`9c211ee807fa1084017cbf8e8a05c1c9fe95de77`，开工clean。15产品与测试/CI/flows/复现工具29项清单见release/source-manifest.json；新header、新导航测试和批2证据已随代码提交。收尾两交接及报告/CI/生产JSON通过独立skip-ci文档提交同步，最终应clean。旧资料树`/Users/zhouxin/Desktop/studytracker`仍main@6ded77d24586327ad94e151e172ae4811b4a2eed，原8M/27顶层U/0staged保持；仅更新其两份交接，业务文件未覆盖，未在此树pull/切分支/提交。
- **完成范围**：依第二批#6/#9/#12/#18，共享顶栏、品牌与唯一来源返回、冲刺多层父级/重访环路、精听去重复任务与记录、页面h1/title；学生/课堂/教师权限与入口保留。独审修复家长未确认孩子时不误标为学生、已确认显示孩子。未改判分/计时/保存主体、数据库模型或第三批视觉方案。保护235文件及8项逐字对照通过，含shell init到EOF、精听宏/进度管理脚本。
- **本地验证**：双Python3.13/原生3.10各85/85；扩展冲刺/写作/模考/完整性66/66；Node207/207及退出探针9/9；CI旧精听任务断言适配后同CI组合94/94、pytest日期门禁20/20、原生3.10契约5/5。Python主runner临时SQLite、无.env/app.db/network0；原生3.10无兼容别名。精确argv、退出码、日志见release/python-commands.json、extra-commands.json、ci-contract-fix-commands.json；本机解释器分别为旧资料树`.venv/bin/python`与`tmp/web-vocab-py310-20261126/bin/python`。静态范围39/39（14Jinja/4JS）、定向Ruff、29源/15产品SHA和最终补丁基线apply --check通过。复现命令及最新版161334字节patch在release/README.md，父目录旧patch/manifest/tar明确仅历史。
- **浏览器**：获本机监听/Chromium权限后复用原审计flows.js，最终44/44、22张1440/390截图，8张独审；身份/教师、页面/浏览器返回、冲刺多层与无循环、目录无横溢通过。首轮异步任务等待/折叠条目与缺热榜资源失败保留；仅fixture以醒目标识提供阅读冲刺合成导航入口，未改产品/seed/真实热榜。5116服务已停止、lsof无监听，5055未动。
- **CI**：[首次46105985596](https://github.com/KB77GG/studytracker/actions/runs/46105985596)一条旧精听列表状态断言失败，未因此部署；将断言迁到实际承接任务的练习中心并保留所有日期门禁检查后，[分支46106789381](https://github.com/KB77GG/studytracker/actions/runs/46106789381) overall success，test/account-provisioning/task-planner全成功。[Deploy46107250763](https://github.com/KB77GG/studytracker/actions/runs/46107250763) success；[mainCI46107250772](https://github.com/KB77GG/studytracker/actions/runs/46107250772)同SHA overall success、三个业务作业均成功。既有advisory lint failure仍披露，未称全仓lint干净。
- **生产后验**：只读SSH探针`release/verify_production.py`实际命令见production-postdeploy-command.json；不import app/模型、不读学生库/环境secret、不POST。43/43通过，HEAD匹配/tracked clean/active-running/NRestarts0/实际1worker，gunicorn配置gthread6/5002保持；回环与公网10目录结构、写作匿名跳转、登录/后台门禁/健康通过，15产品及公网practice_shell.js SHA一致。词汇此前已开启，本轮匿名page/state保持401 identity_missing/no-store，此事实覆盖11/27更早默认关闭记录，未改开关。无本次schema变更、人工学生记录写入或小程序上传/提审/发布。
- **边界与下一步**：未验Safari、原生zoom/IME、微信真机、真实登录后师生UI、当前热榜内容和真实音频/CDN；合成Chromium不是这些项目的验收。本批线上已生效，可从main获取完整代码及报告；后续任务fresh main隔离开发，不在旧脏树套旧补丁，第三批需另定范围。

## 2026-11-27 — 词汇默认关闭与刷题批1已联合部署

- **授权/版本**：用户明确“你部署吧”。依此前联合发布和默认关闭约定，产品 **`efeac80c468cc47a6347d6136b6736c1ddbd0996`** 已commit/push联合分支及main并部署。词汇flag仍false，不是开放给学生；不包含网页批2/批3或微信前端发布。收尾报告/生产证据与两交接通过独立skip-ci文档提交同步main/联合分支，最终文档HEAD看Git；服务器业务HEAD保持efeac80c。
- **实施树/来源**：`/private/tmp/studytracker-practice-web-joint-release-20261127` / `codex/practice-web-joint-release-20261127`，fresh main f5b06cc3新建clean树，ff词汇0ab901e8，再将批1源树14项SHA核验后3way导入。CI/index_content/listening模板自动合并并独审保留全部改动；未合Claude文档分支。只有两测试适配（window事件mock/缓存返回身份断言、已审模板SHA），无额外产品行为修改。源三树业务未改，详本树状态。
- **验证**：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/practice-web-joint-release-20261127/run_checks.py py313|py310|node`（每模式独立执行）→双Python各574 unittest+20日期+57批1私有SQLite通过；Node198、独立退出9、拼写guard通过。3.10大套件仍仅对旧datetime.UTC测试使用已审兼容入口，57+20原生无别名；71项原生3.10编译/Jinja/JS/YAML、定向Ruff和产品diff通过。初Node mock/旧模板SHA失败与重跑日志均保留。原始patch/log及复制runner尾空行有文档diff格式告警，未改原始证据，不能称全量diff零告警。
- **CI/部署**：[分支CI45859881600](https://github.com/KB77GG/studytracker/actions/runs/45859881600) overall success，test/account-provisioning/task-planner全部成功，旧非阻断lint failure保留。[Deploy45860718737](https://github.com/KB77GG/studytracker/actions/runs/45860718737) success。[main CI45860718805](https://github.com/KB77GG/studytracker/actions/runs/45860718805)同SHA overall success，三个业务作业均成功；旧非阻断lint failure保留，完整结果见报告main-ci.json。
- **生产验收**：`verify_production.py`经SSH/stdin只读运行，精确argv在production-postdeploy-command.json；不导入app/模型、不调用POST、不读学生会话。生产/root/apps/studytracker HEAD efeac80c/ tracked clean、active/running、NRestarts0、实际1worker，gthread6/5002配置保持，00:39:46 CST启动。28产品SHA、11公网JS/CSS SHA全匹配；loopback+公网词汇task0页面/state均403 feature_disabled/no-store，boot blocked且无身份/CSRF，`/practice`与登录健康、后台登录门禁仍在。环境开关未配置、default_false，未改环境值。无本次schema变更、人工生产学生记录写入、微信上传/提审/发布。
- **证据/未验**：报告 `docs/reviews/practice-web-joint-release-20261127/README.md`，manifest75项、完整命令/日志/独审/CI/预检后验/版本事实可复核。旧浏览器订正刷新、Chrome网络恢复和离页603秒只计95秒证据有效；系统IME/物理长按（Safari截图空白待查）、指定宽度原生缩放、手机互切、教师家长真实UI仍待，不因部署标绿。匿名GET不冒称已登录学生逐个看卡片。
- **下一步**：本次默认关闭部署已完成，刷题批1修复已生效。要对学生开放词汇，先完成余下验收并按用户新授权开启开关。后续开发以fresh main建立隔离树，不继续用旧Mac主树或批1源树直接发布。原测试端口本轮未启动，未遗留本地合成服务。

- **本树状态**：联合树本轮发布前15个产品/测试/CI变化（批1原14项加模考快照测试）、复制审查证据/新报告与两交接已随产品commit；收尾仅发布证据/交接待skip-ci文档同步，之后应clean。

## 2026-11-26 — 原生浏览器补验已恢复，离页计时与网络恢复通过

- **范围/版本**：用户要求再次尝试真设备验收。本轮使用实际Chrome/Safari窗口操作本机合成任务，实施树 `/private/tmp/studytracker-web-vocabulary-20261126` / `codex/web-vocabulary-task-page-20261126`，开工HEAD `e87325ab107034355c44844a31faca3180557883` 与远端相同且clean；产品仍合并提交 `96ce82de`，64项SHA与main-integration manifest全部相同。没有产品、测试或CI改动；新增 `docs/reviews/web-vocabulary-task-page-20261126/browser-retry/`（报告、合成故障服务、HTTP自测、原始截图/AX、审计与只读证据核对脚本）并更新两交接。
- **实际通过**：Chrome/Safari订正刷新保留原题/正确答案；CUA原生Return保持1500ms未连跳（无硬件event.repeat日志，不冒称完整物理长按验收）。Chrome写作首答保存后socket真实断开，约1秒自动重试，同attempt仍1条记录，刷新进下一题。Chrome DevTools Offline实际ERR_INTERNET_DISCONNECTED；明确先输入focus后断网，回到页面先sync失败，联网重试保留focus，随后answers200且仅1条。阅读任务真实离页603.267秒，总墙钟698.999秒，最终仅记95秒、刷新仍95秒/结算1条；未注入时钟。
- **部分与待验**：Chrome原生125%/150%已实际操作并截图，但未完成1280/1440精确窗口宽度组合；系统拼音候选词/Enter事件、完整物理长按、手机/微信互切、老师家长真实UI仍待。初次Offline未先确认input写入，不能作为草稿保留证据；第二次已确认。QA入口清会话会令别的旧页CSRF过期，已用刷新/独立hostname排除环境干扰，未把该现象归为产品缺陷。HTTP自测仅验证故障工具，不替代浏览器。
- **精确命令/证据**：原服务 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-task-page-20261126/serve_fixture.py`；增强服务同解释器 `docs/reviews/web-vocabulary-task-page-20261126/browser-retry/serve_retry_fixture.py --port 5114`。同解释器执行 `browser-retry/selftest_retry_fixture.py`（完整相对路径同前）通过HTTP工具自测，先前子agent沙箱启动失败日志保留。`/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-task-page-20261126/browser-retry/verify_saved_evidence.py` →ok，离页603.267/用时95/settlement1/丢回包与Offline各唯一记录/64SHA匹配；完整README与evidence-verification.json可复核。产品未改，本轮未重复整套回归或CI，沿用上一条已通过的合并版本结果。
- **清理/发布**：本轮5111、5114服务均正常停止，5115自测服务已停止，`lsof -nP -iTCP:5111 -iTCP:5114 -iTCP:5115 -sTCP:LISTEN`无输出(exit1无监听)。仅关闭本轮Chrome测试标签/独立窗口与Safari测试窗口；No throttling、Chrome100%已恢复。无生产访问、DB写入、部署、开关开启或微信上传提审发布；合成内存数据库随进程结束。沿已有原审查分支文档同步授权共享本轮证据与词汇树交接，仅该分支；最终文档SHA和push状态用Git核对，不推main。
- **下一步**：先读browser-retry/README.md，余下真设备项不能标绿。需要重开本机服务时用上述命令，禁止使用真实学生作答来替代合成验收；补齐门槛后再整合网页批1及届时最新main，按用户授权联合部署，默认开关保持关闭。

- **本树状态**：本词汇树本轮新增browser-retry证据目录，提交前两交接为2M、目录为1顶层U；仅证据与交接同步原审查分支，产品/CI无变。

- **截图复核限制**：Safari两张held-enter截图为空白内容区，虽AX记录正确反馈/未连跳，但不能据此判视觉通过；原因未确认，随真实IME/物理长按一起复核。Safari订正刷新截图完整，Chrome网络/计时截图完整。

## 2026-11-26 — main f5b06cc3 合入词汇候选，联合部署暂缓

- **范围/工作树**：用户接受计时复核，要求先将最新main合入词汇审查分支再推送CI。`/private/tmp/studytracker-web-vocabulary-20261126` / `codex/web-vocabulary-task-page-20261126` 开工f6f0f104 clean，fresh main f5b06cc3（共同基线f81a5e4）。本轮仅该分支合并/推送授权，不推main/部署/开启。合并提交`96ce82dec4401407d03e32d8eeadf378a824ac56`已commit/push，仅词汇分支；CI已成功。收尾证据/交接以独立skip-ci文档提交共享，最终文档HEAD以Git核对，词汇树收尾clean。
- **合并/独审**：仅CI、两交接文本冲突；保留pytest与main的Sprint HTTP步骤，所有双方CI/交接内容保留。产品自动合并无手改，词汇timing/events/page不变。全函数AST/import与双方并集匹配、web_practice_tasks字节同main，64文件SHA及完整独审见`docs/reviews/web-vocabulary-task-page-20261126/main-integration/`。
- **精确验证**：`.venv/bin/python docs/reviews/web-vocabulary-task-page-20261126/main-integration/run_regressions.py py313|py310-project|node`（根解释器完整路径在commands JSON），双Python各574 unittest+20日期，Node111通过；43模块覆盖原词汇、小程序、老师家长、冲刺目录/布置/组卷、会话维护与模考完整性；40 Python原生3.10编译、CI YAML、runner Ruff/diff通过。3.10先/tmp解释器5errors、后base+PYTHONPATH子进程1failure，均测试环境问题/日志保留；最终旧资料树忽略tmp/web-vocab-py310-20261126内venv复用既有依赖后全过，无网络安装/产品检查放宽。全套仍有旧datetime.UTC测试兼容入口限制，详报告。
- **远端CI/收尾**：[45842043031](https://github.com/KB77GG/studytracker/actions/runs/45842043031)对合并96ce82de overall success，test/task-planner/account-provisioning三作业全部success；旧非阻断advisory lint failure/format skipped仍披露。ci.json/ci-evidence.json保存完整步骤及gh读取命令。64候选SHA与批1原14SHA收尾全部匹配，产品没有测试后修改。三树各自两交接更新；只有词汇树随审查分支共享，旧资料和批1交接仅本机。
- **浏览器/未完**：本轮未进入浏览器任务页。先原生Chrome工具连接未返回/root中断366.6s，后合成服务普通启动EPERM、正规提权启动无返回/root中断209.1s，均非用户拒绝/非测试失败；未执行扩展标签。14:46:42UTC root lsof确认5111无监听、无已确认PID/session。browser/status.json记录全部未验项。原生IME/长按/缩放、真断网丢响应、微信互切、订正刷新、离页10min、老师家长UI未以自动测试代验。计时localStorage条目累积记非阻断后续，不在本次合并改行为。
- **其他树/发布**：批1`/private/tmp/studytracker-practice-web-batch1-20261126`仍f81a5e4、13M/7U/0staged，14SHA匹配，仅本机。三个共用文件临时文本三方预演均无冲突，尚未实际联合合并/测试，批1CI引用runner需随提交。旧资料`/Users/zhouxin/Desktop/studytracker`仍main6ded77d2原8M/27U，本轮仅两交接和忽略测试venv；保留并行冲刺发布记录。无本轮生产/DB/环境/服务/微信发布行为，flag默认false。下一位先取最终词汇分支CI/报告，补真设备后整合批1及届时main，再按授权联合发布。


## 2026-11-26 — 词汇页改为累计实际学习时间，联合部署仍暂缓

- **用户选择/授权边界**：用户明确选择页面可见且最近5分钟有人为操作才累计，刷新不丢；先做完词汇，与网页批1一起部署。沿此前仅`codex/web-vocabulary-task-page-20261126`提交推送跑CI授权同步此改动；没有本轮合main、部署或开启行为。产品`166d23b726dc18823217d20c8143b7ef7beb7919`已commit/push，CI已通过；收尾证据与交接另用`[skip ci]`文档提交推同分支，最终文档HEAD以Git核对，收尾应clean。
- **树/基线/改动**：`/private/tmp/studytracker-web-vocabulary-20261126`，开工`fc3b049afafcc5800dd7f974ef75b37e8653ccc1` clean并与远端相同；fresh fetch main`79388e269e924e9ce591dd3e6de3762a61614ddf`。本轮5产品+2测试+1CI，新`static/js/practice_vocabulary_timing.js`/`tests/test_practice_vocabulary_timing.js`；4旧产品、core测试与CI更新；报告`docs/reviews/web-vocabulary-task-page-20261126/active-time/`和旧README/branch-review加新口径入口，两交接同步。36文件SHA/本轮8变化见active-time/manifest.json。
- **规则/兼容**：visible+近5分钟真实input/IME/key/pointer/wheel；进入有效页或从hidden回来开始当前段，后台/离页/超时/错误/结算等待停计，自动sync/render/focus/scroll不续。每页独立已发生区间、同浏览器并集去重，task含其review、review按session隔离；正常5s脏段落盘/离页即时flush；冻结首次settle、incomplete从恢复点续不补等待、complete不改。旧v1未结算无法还原，不转入active；旧pending payload原样重放/服务端历史结果不改。无存储退本页内存，不能跨刷新或设备；浏览器冻结可能丢未落盘段，5秒不是绝对上界；5分钟闲置宽限仍计入。服务端/评分/schema/小程序未改。
- **验证**：新core33+timing21、旧任务/导航/词汇反馈27，共Node81/81：`node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_timing.js tests/test_practice_task_lists.js tests/test_practice_shell.js tests/test_vocabulary_feedback.js`；独立`node docs/reviews/web-vocabulary-task-page-20261126/active-time/independent_timing_probe.js`16/16，含25分钟示例、跨tab/冻结/存储/事件。双Python3.13与原生3.10的`-m unittest tests.test_practice_vocabulary_routes tests.test_vocabulary_task_submission tests.test_practice_vocabulary_web -v`各47/47，无兼容别名；日志/完整argv见active-time。4JS语法、Jinja实际渲染/9脚本存在与顺序、CI YAML/diff通过。新CI登记timing测试。
- **远端CI**：[45836063646](https://github.com/KB77GG/studytracker/actions/runs/45836063646)对产品166d23b7 overall success；test/account-provisioning/task-planner全成功，新计时和词汇身份/结算步骤成功。既有advisory lint failure/format skipped，本轮无Python/Ruff变更，不称全仓lint绿。active-time/ci.json与ci-evidence.json保存结果、命令。词汇36项与批1的14项SHA收尾再次匹配。
- **浏览器/发布门槛**：本轮浏览器未执行，服务启动沙箱Operation not permitted，提权请求未完成后root中断等待，5111无监听；browser-status.json如实记录，不称刷新/真设备通过。之前IAB订正刷新是旧版历史证据；Chrome/Safari系统IME、原生缩放、真断网/丢响应、微信互切和老师家长UI清单继续保留。本轮未访问生产、无DB/环境/服务或微信上传提审发布，flag仍默认false。
- **并行main收尾观察**：收尾读取共享远端跟踪引用时，`origin/main` 已由并行任务推进至 `3b26404ce21f7528e3c7e63703ca7f8268ad0465`（考前冲刺布置/组卷，追加4提交）；这是本轮观察值，非本轮推送。较开工79388e26又涉及 `app.py`、`api/miniprogram.py`、`services/web_practice_tasks.py`、CI及听力模板等共用路径。当前词汇候选和批1均未合入该版本，之前只针对79388e26的临时CI合并检查不能代表这次整合。联合发布前须重新fetch、实际整合并验证，不把本分支CI当成整合后验收。
- **联合交接/下一步**：批1仍`/private/tmp/studytracker-practice-web-batch1-20261126` / `codex/practice-web-batch1-20261126@f81a5e4a`，13M/7U/0staged，仅本机，14产品/测试/CI SHA不改；尚未合进本词汇分支。旧资料`/Users/zhouxin/Desktop/studytracker` main6ded77d2原8M/27U保持，仅两交接追加。三树交接同步本轮最终状态，保留并行记录；本词汇交接随分支共享，旧树/批1两交接本机可见，不能据此声称那些产品已推送。联合发布前整合届时最新main与两批，保留双方CI/交接，不合Claude文档分支；完成真设备门槛并按授权先默认关部署、再按授权开启。

## 2026-11-26 — Claude 六项审查修复已推送，新CI成功，仍默认关闭

- **授权/版本**：沿用户仅审查分支commit/push+CI授权修复六项，产品 **`364336db69cfb887a09eeeb4d16be50e88e7c7b2`** 已push至 `codex/web-vocabulary-task-page-20261126`。CI结果与交接后续纯文档 `[skip ci]` 共享，最终文档HEAD用Git核对。没有合并/推main、部署或开启授权；本轮不执行这些操作。
- **工作树**：实施 `/private/tmp/studytracker-web-vocabulary-20261126`，开工同分支 `f804998fd5f09bc7d062defe19d91367905e8537` clean；本轮6产品+5测试、报告证据/两交接已随修复提交，产品提交后clean，收尾文档提交后无残留。final fetch `origin/main=f81a5e4a4d81282eb67b994a4cfcc5574fb78747`不变，479cab8a文档分支未合并。旧资料 `/Users/zhouxin/Desktop/studytracker` main6ded77d24586327ad94e151e172ae4811b4a2eed原8M/27U/0staged保留，仅两交接更新，本机可见。
- **修复事实**：Origin按合法http/https主机+端口，不依赖内部scheme、不信Forwarded；CSRF/identity/归属保留。body安全流限读16KiB+1，声明超限0读取，未知无EOF保持空流400不探跨报文。任务/身份localStorage计时、复习session隔离，首次结算冻结、明确incomplete恢复用generation防旧页签回写，存储失效退内存；仍墙钟含离页、不跨设备，清空存储无法跨刷新。active排序、批量book、共用标题及专属payload移service，mixed旧类型优先；app相对main14+/3-。无schema/配置/小程序变更；34文件当前SHA见review-fix-manifest，11文件相对审查基线变化。
- **本地验证**：报告validation/review-fix-commands.json给原20模块完整argv/cwd/log：3.13 unittest242/242(34.702s)，3.10兼容入口242/242(38.378s)，旧datetime.UTC测试别名限定仍披露；两版本pytest tests/test_task_date_gate.py各20(0.35s)；node --test tests/test_practice_vocabulary_core.js tests/test_practice_task_lists.js tests/test_practice_shell.js tests/test_vocabulary_feedback.js 66/66(新页39)。原生3.10编译10产品、新Python/Ruff、JS语法、diff与34文件暂存SHA通过。新增12Python/8Node，A02fixture/历史snapshot不改仍通过；新增book/flow各1查询不是整个列表总查询。
- **新远端CI**：[45821205587](https://github.com/KB77GG/studytracker/actions/runs/45821205587) overall success，三个业务job(test/account-provisioning/task-planner)成功，网页后端步骤94unittest+20pytest及新前端步骤成功。既有advisory lint failure/format skipped，新文件无诊断；4旧Python基线对照无新增诊断消息。review-fix-ci.json与review-fix-ci-evidence.json保存完整job/关键输出/gh命令；独审generation多实例60→120秒、存储读写/仅写失败恢复、换身份均通过，无提交阻塞。纯文档后续不重复跑CI，源码/测试与已过CI提交相同。
- **浏览器/未验**：合成IAB实际reload depend/focus订正仍原题/正确答案/第1次，depend订正后可继续；最终generation脚本再次reload通过。截图及DOM在报告，IAB标签与5111服务已关闭。Chrome导航工具失败、Mac原生锁屏，未报Chrome/Safari、物理F5、IME、长按通过；真实断网/丢响应、微信含订正互切、原生缩放、老师家长UI待。未查询真实代理配置，不能断言原生产一定触发scheme问题。范围见review-fixes.md。
- **发布/交接/下一步**：无生产访问/DB/环境变量/服务/通知/微信上传提审发布，flag默认false。两树docs/CODEX_HANDOFF.md/WORKLOG.md已更新；实现树报告/交接随任务分支可跨机获取，旧树非本任务仍仅本机。Claude可fetch并用 `git diff f804998f..origin/codex/web-vocabulary-task-page-20261126`复审；部署与开启按原两道门槛另行授权，不自动上线。

## 2026-11-26 — 网页背词审查分支已推送，CI 通过，默认关闭

- **授权/结果**：用户认可原验收，明确授权仅 commit/push `codex/web-vocabulary-task-page-20261126` 跑CI。本轮已完成；不推/合main、不部署不开启。产品/补测提交 **`2f83ebd145b23f6dc38d68c0cccf15a733498539`** 已push，后续CI结果/交接仅文档以 `[skip ci]` 共享，最终文档HEAD用Git核对。代码和完整报告/截图现可跨电脑读取。
- **工作树/Git**：实施 `/private/tmp/studytracker-web-vocabulary-20261126`，分支同上，开发基线 `f81a5e4a4d81282eb67b994a4cfcc5574fb78747`；收尾fetch确认origin/main仍同值，479cab8a文档源未合并。开工8M/25U均为此前本任务；本轮新增4个tests/fixtures/补测报告，已随代码提交，代码提交后clean。收尾只追加CI证据及两交接/报告文档，独立提交后保持clean，无未提交产品。旧资料 `/Users/zhouxin/Desktop/studytracker` 仍main@6ded77d24586327ad94e151e172ae4811b4a2eed、原8M/27U/0 staged保留（含考前并行记录），本轮仅其两交接，本机可见，不把旧树当已推代码。
- **补测/改动**：off真实有效身份枚举11路由全部403 feature_disabled（页面/state/9POST含sync/review），请求0SQL、10类学习表0；A02同11合成任务在f81a5e4真实app历史archive与当前off/on输出8行×26字段及顶层/分组/顺序全部相等，3.10/3.13再生字节一致、7历史源码SHA复核。CI显式Node20/pytest并登记原判分/日期。原30文件仅CI/两个测试变化，无产品变化；34文件当前候选见prepush-manifest，原验收证据保留。
- **精确本地验证**：完整argv/cwd/log见 `docs/reviews/web-vocabulary-task-page-20261126/validation/prepush-commands.json`。3.13 `-m unittest <原20模块> -v`230/230(33.806s)；3.10 `run_compat_tests.py <同模块>`230/230(37.312s)，旧datetime.UTC测试进程别名限定保留；两版本 `-m pytest tests/test_task_date_gate.py -q`各20(0.32/0.34s)；`node --test tests/test_practice_vocabulary_core.js tests/test_practice_task_lists.js tests/test_practice_shell.js tests/test_vocabulary_feedback.js`58/58；新Python/捕获器Ruff、diff/staged-manifest核查通过。
- **远端CI**：[45805497320](https://github.com/KB77GG/studytracker/actions/runs/45805497320) overall success，test/account-provisioning/task-planner全部success；新关闭开关/历史off/on/provenance逐项ok，该步骤82unittest+20pytest。既有advisory lint失败，format skipped；新文件无诊断，4旧Python对照f81a5e4诊断数量及忽略行号后的消息相同，不扩修旧债。`ci-review.json`、`ci-evidence.json`保存状态/输出摘录/精确gh命令。后续纯文档skip-ci不重复跑产品检查，非未经测试的产品新版本。
- **发布/门槛**：未访问生产、无DB/环境变量/服务/通知/微信上传提审发布；只任务分支CI，main部署未触发。全局flag仍默认false，本轮不选名单或全量。默认关闭部署仍需Claude代码审查和明确部署授权；开启前Chrome/Safari系统拼音/长按、订正F5、Offline及丢响应刷新、真实微信含订正互切、Chrome原生缩放、老师家长真实UI全部保留待实测，见branch-review.md。
- **交接与下一步**：本树docs/CODEX_HANDOFF.md、docs/WORKLOG.md和新branch-review/CI证据随审查分支共享；旧树两交接本机更新。Claude可fetch任务分支，对比origin/main逐行审身份/CSRF/结算和巨型文件；无需再找Mac临时路径。保持默认关，未获授权不部署。

## 2026-11-26 — 网页背词验证补全文，明确尚未全部验收

- **本轮要求/结论**：用户贴回Claude称验证正文截断、云端无实现代码。本轮只补完整可粘贴验证正文并复核已有证据，不将第三方“需要授权推分支”当成commit/push授权。明确更正：实现完成不等于A01–A14全部验收通过。
- **工作树**：实施 `/private/tmp/studytracker-web-vocabulary-20261126`，`codex/web-vocabulary-task-page-20261126@f81a5e4a4d81282eb67b994a4cfcc5574fb78747`，保留原8M/25U、0 staged；资料 `/Users/zhouxin/Desktop/studytracker`，`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，保留8M/27U、0 staged及并行考前冲刺记录。未fetch、切分支或写产品。
- **文档变化**：实施树 `docs/reviews/web-vocabulary-task-page-20261126/README.md` 收窄完成措辞；同目录新增 `claude-verification-paste.md`（完整命令、A01–A14逐项证据和待补、5个重点测试）、`verify_report_evidence.py`（只读产品/日志复核器）、`verification-recheck.json`（实际复核结果）；两个工作树同步两交接。既有30产品/配置/测试文件和日志未改。
- **精确复核**：实施树运行 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-task-page-20261126/verify_report_evidence.py` →30文件0散列差异、原3.10日志逐项计数226；同脚本定向Ruff与git diff --check通过，git status/log核对如上。没有重跑产品测试，不把此次读日志当新执行。原日志为双Python各226 unittest+20pytest、Node58；3.10旧测试UTC标准别名入口仍须披露；原小程序group API10项、grading6项均ok。
- **补充边界**：A01缺boot元数据独立断言/实际列表点击证据；A02是最终代码off/on对比，不是基线历史payload快照；订正状态经sync保留已测，但订正态F5未专门实测；原生125/150缩放、真实键盘长按/系统中文IME、Player慢加载/8秒超时、真离线/网络层丢响应后刷新、微信真机和老师家长真实UI待补。现有1152/960视口与503模拟不可冒充这些验证。五个重点（清洗、fallback、实际换身份409、active列表、订正sync）均有通过测试，具体函数名见粘贴稿。
- **可见性/发布/下一步**：代码和本轮报告仍仅Mac本机，未commit/push/merge/deploy、远端CI未运行；无生产/数据库/服务/微信发布操作。用户可复制最终回复正文让Claude先审核验证事实；云端逐行代码审查仍需要用户明确授权后仅推任务分支，不推main。之后按列明缺口补人工验收，默认开关仍false。

## 2026-11-26 — 网页背词本地实现与验收完成，默认关闭

- **授权与范围**：用户批准 Claude 计划 §9 全部九项。复用现有助教/老师任务列表，新增背词详情页；姓名会话可写且拒绝同名、综合目标照答案订正不计分、任务内复习门禁、允许粘贴、听音拼写答前不显音标、当前端首次结算时长、排除旧听写。`PRACTICE_VOCABULARY_WEB_ENABLED` 默认 false。没有 commit/push/deploy 授权。
- **实施树**：`/private/tmp/studytracker-web-vocabulary-20261126`，`codex/web-vocabulary-task-page-20261126@f81a5e4a4d81282eb67b994a4cfcc5574fb78747`，fresh origin/main 基线，开工 clean。计划来源 `origin/claude/clever-heisenberg-8evbm0@479cab8af3b6b3e7abb364224edeca5ffe91fae8` 只用 git show 提取，未合并。来源散列和基线在本树 `docs/reviews/web-vocabulary-task-page-20261126/baseline.json`。
- **本轮工作树状态**：实施树 8 modified / 25 顶层 untracked、0 staged，精确路径在同报告 `final-worktree-status.json`，30 产品/配置/测试文件 SHA 在 `manifest.json`。已修改 `.github/workflows/ci.yml`（登记测试）、`api/__init__.py`（注册蓝图）、`api/miniprogram.py`（共享结算抽取）、`app.py`（列表薄接入）、`config.py`（默认关）、`templates/practice/index_content.html`（bfcache刷新）及两交接。未跟踪包括 `api/practice_vocabulary.py`、`services/practice_student_identity.py`、`services/practice_vocabulary_tasks.py`、`services/practice_vocabulary_web.py`、`services/task_plan_item_sync.py`、`services/vocabulary_task_submission.py`、`templates/practice/vocabulary_task.html`、`static/css/practice_vocabulary.css`、7 个 `static/js/practice_vocabulary_*.js`（core/events/page/recovery/render/render_details/transport）、9 个新增测试及报告目录；完整清单见 manifest，未遗漏暂存提交。
- **功能与复核**：11端点、6题型、订正/复习/结果、身份CSRF同源、GET零写、断网同attempt重试、跨端共享进度和PlanItem同步。重复结算只读原结果，不能增时长/证据。独审与浏览器发现并修复选择题反馈内部ID、结果阶段标记复位、切焦点重置复习计时、跨题订正错音频；未改教学算法、数据库schema或小程序前端。
- **精确验证**：报告 README 和 `validation/commands.json` 记录完整命令。`.venv/bin/python -m unittest <20个明确模块> -q` →226/226（29.723s）；`/private/tmp/studytracker-web-vocab-py310/bin/python docs/reviews/web-vocabulary-task-page-20261126/run_compat_tests.py <相同模块>` →226/226（32.947s）；两解释器分别 `-m pytest tests/test_task_date_gate.py -q` →各20/20；`node --test tests/test_practice_vocabulary_core.js tests/test_practice_task_lists.js tests/test_practice_shell.js tests/test_vocabulary_feedback.js` →58/58（新增31）；Ruff、10产品Python原生3.10编译、2Jinja解析、7JS语法、diff check通过。3.10仅旧test_miniprogram_grading导入datetime.UTC需测试进程标准别名；第一次全组缺pytest失败补装后重跑，未掩盖。日期文件是pytest函数，已单独收集执行。临时.venv链接已清理，复跑可用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`。
- **浏览器**：内存合成数据完整走综合/写作结算、六mode、复习返回原任务、保存丢包/持续失败重试、结算失败重试、音频失败重播、未来只读、键盘帮助/焦点；1440/1280/1024/390视口及1152×720、960×600缩放空间代理无横溢/主按钮裁切。真实浏览器125%/150%缩放未验证，不能把代理视口冒充缩放。截图/fixture/日志在报告目录，本机服务已停止。localhost链接不能给手机当远程预览。
- **旧资料树**：`/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原8M/27U、0 staged保持；本轮仅更新两交接，不含实施产品。不能说旧树已拥有新实现。源计划已在远端文档分支，但本轮产品和报告仍仅本机。
- **发布与未验证项**：未commit/push/merge/deploy，无生产DB/环境变量/服务重启/通知，未访问生产，小程序未上传/提审/发布；远端CI未运行。未全仓、其他浏览器、真实输入法/微信设备、真实TTS或生产性能验收。不开启默认flag。
- **下一步**：从实施树读取 `docs/reviews/web-vocabulary-task-page-20261126/README.md` 与 manifest，核Git事实；按报告启动合成fixture供本机验收。补真实缩放/浏览器和微信切换后，用户明确授权才fetch核main漂移、提交推送部署，先保持flag关闭，生产验收后再按授权开启。不要在旧资料树开发，也不要合并Claude文档分支。

## 2026-11-26 — 7天热榜已接练习布置与模考组卷并上线

- **范围/授权**：用户追加热榜可在模考和练习推送，并询问九分学长写作。延续本会话完整冲刺模块提交、推送、部署及自动周更的明确授权。本轮提供老师布置/组卷能力，没有代老师给真实学生布置任务、发消息或新增来源空白交卷。
- **工作树/Git**：实施 `/Users/zhouxin/Desktop/studytracker/.tmp/exam-sprint-distribution-20261126`，分支 `codex/exam-sprint-distribution-20261126`，clean基线 `79388e269e924e9ce591dd3e6de3762a61614ddf`。核心dcfbd46d，CI依赖e82decbe、北京时间fixture e596e20e及兼容/摘要3b26404c；最终业务 **`3b26404ce21f7528e3c7e63703ca7f8268ad0465`** 已commit/push分支和main、已部署。23个产品/测试/CI文件SHA在报告validation.json；本轮新增catalog/papers/student/access独立service与mock创建handler，app.py净减行。收尾仅两交接、runbook和新报告未提交，随后独立skip-ci文档提交同步，最终文档HEAD以Git为准；生产无需重复部署。
- **已上线行为**：`/tasks`听力“7天热榜”筛选、阅读热榜分组，服务端复核版本/可用媒体并锁定单篇；沿用Task、日期、token、自动判分、完成回写及教师/家长报告。重复布置优先保留原resource与篇章，缺失时不静默换成新版。`/admin/mock-exams/create`两科可各自选原整卷或热榜自选，4听力Part/3阅读Passage各40题，支持按热度选完整组合；pincode分发沿旧流程。
- **稳定性/权限**：新模考保存固定内容摘要ID及完整试卷/来源映射，位于生产 `instance/exam_sprint/papers/`，周更不覆盖已发卷；备份搬迁须带该目录、content/assets与DB。公开练习/JSON/匿名判分不能读组卷答案，既有授权模考处理器才可读；simulation仍剥离答案、解析及transcript。小程序后端补精确网页任务指引和旧原生阅读版本/图题兼容，没有修改微信前端或上传/提审/发布。
- **精确验证**：实施树运行 `PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_sprint_catalog tests.test_exam_sprint_assignments tests.test_exam_sprint_student tests.test_exam_sprint_papers tests.test_mock_sprint_creation tests.test_miniprogram_web_practice tests.test_miniprogram_teacher_jijing tests.test_miniprogram_parent_report tests.test_parent_web_practice_report tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_exam_sprint_routes -q` →96/96；`PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes -q` →115/115（两套有重叠）；`node --test tests/test_exam_sprint_assignment_picker.js tests/test_mock_sprint_picker.js tests/test_listening_practice_client.js tests/test_mock_review_paper.js` →30/30。定向Ruff/Black、Python3.10 AST、Jinja及diff通过；组卷/权限/学生链路独立复核无剩余阻塞。
- **真实题库验收**：`EXAM_SPRINT_STATE_DIR='/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint/instance/exam_sprint' /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-sprint-distribution-20261126/verify_current_papers.py` →20听力+20阅读组卷、1600/1600判对，真实模板函数1600控件/14图/850占位通过。离线读取140篇，不调用来源API，不写真实学生库。HTTP链路单测用合成身份/临时SQLite验证布置→token拒绝→判分→Task.done；当前榜撤下后旧任务仍能完成。
- **CI/生产**：分支CI45836190657、main CI45836191351均success，test/account-provisioning/task-planner成功，既有advisory lint failure保留。Deploy45836191831 success。`verify_production.py --expected-head 3b26404ce21f7528e3c7e63703ca7f8268ad0465`经SSH只读运行通过：生产 `/root/apps/studytracker` HEAD一致/ tracked clean、active/running、NRestarts0、实际1 worker，5002/gthread6约束保持；目录60阅读80听力/11月26日20:27，两科GET200、内存各40/40判分；公网新JS200且SHA一致。无本任务schema变更、生产学生记录写入或保存生产模考，标准部署链正常执行。
- **采集运行与写作**：本机 `/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint` collector仍已验7bde8d67，本轮不改runtime/会话/调度；周一北京时间06:00、每日会话维护保留，下次11/30。官方客户端v0.9.20-rc.1静态代码存在写作专辑、按题型选择、输入/草稿/交卷复盘；实际题目数量/质量、图表、范文或AI/教师评分未核实，不能断言永不评分。本次未导入写作、未交作文/付费/读取凭据。
- **限制/资料**：浏览器启动审批和写作公开目录在线核查审批均被用户中止，没有换工具绕过；1440/390浏览器、微信真机和写作具体样题未验，不将Node/源码视作视觉实测。报告 `docs/reviews/exam-sprint-distribution-20261126/` 含README、validation、全量/生产验收、release-facts、写作研究及可复现脚本；用法 `docs/EXAM_SPRINT_RUNBOOK.md`。代码/报告随Git共享，登录凭据与实际Mac调度仍只在本机。
- **旧树/并行工作**：旧资料 `/Users/zhouxin/Desktop/studytracker` 仍main@6ded77d24586327ad94e151e172ae4811b4a2eed，原8M/27顶层U、0staged保留，本轮只增量更新两交接，不pull/覆盖业务。修复树exam-sprint-repair-20261126@79388e26、固定小程序树studytracker-release@d03a2749及其既有脏改动未动。并行词汇候选166d23b7/文档f6f0f104仅其分支，网页批1仍本机，均未混入本次发布；下次整合须以3b26404c之后的fresh main为基线保留共用路径双方改动。
- **下一步**：老师可直接在tasks选择学生/日期布置，或创建热榜模考后用原pincode分发；无需为周榜更新重新部署代码。下次真实周更及长期会话稳定性尚未发生，按runbook观察安全日志。浏览器/写作目录取消后仅在新的明确核查指令下再补验。新开发从最新远端隔离树开始，不从旧main资料树部署。

## 2026-11-26 — 考前冲刺漏更已修复，最新140篇上线及每日会话维护启用

- **授权/根因**：用户在状态核查后明确“你处理”，随后确认已解锁并正常登录；延续本会话每周必要空白交卷、本机会话受限长期保存与提交推送部署/自动发布的明确授权。旧保存会话官方只读GET返回HTTP401；公开榜单/140题面正常，非旧题库损坏。11/23新增Spinning Jenny停prepared、未POST。根因是独立保存会话副本失效；正常客户端会续期，旧采集器未跟进。未尝试绕过认证。
- **代码/Git**：修复树 `/Users/zhouxin/Desktop/studytracker/.tmp/exam-sprint-repair-20261126`，分支 `codex/exam-sprint-repair-20261126`，fresh基线f81a5e4；业务HEAD **`7bde8d672d8067b3b8b62236b299d7f9bafa53d7`**。9个产品/测试/CI文件已commit并push分支/main、部署。新增services/ninefen_auth.py与测试；更新weekly/sync/installer、session结构化HTTP状态及CI。报告/runbook/两交接随后独立skip-ci文档提交推送，精确最终文档HEAD看Git，不重复部署。修复树初始clean；当前剩余本任务文档与报告，提交后应clean；公开诊断cache在忽略的instance/exam_sprint/diagnostic，旧媒体忽略链接仅本机。
- **旧资料树**：`/Users/zhouxin/Desktop/studytracker` 仍main@6ded77d24586327ad94e151e172ae4811b4a2eed，原8M/27U、0 staged保持，本轮只追加两交接，未pull/切分支/覆盖业务或并行背词文档。精确路径清单见修复报告recovery-summary.json。旧/tmp实施树已无有效Git，不能作为发布源；新修复树和已安装Library runtime才是当前接续入口。
- **恢复数据**：用户新登录后，从已知xxgg-electron精确token日志记录取会话，官方GET验证后存本机600；JWT userid仅作为预期owner（不冒称本地签名验证），后续真实官方renew返回同owner验证通过。只存token/owner及续期时间，不保存user资料或上传凭据。本次完整抓取时间 **11/26 20:27:01 CST**；140篇ready（阅读60＋听力80，125原生＋15旧映射），1600题齐。414个public白名单文件增量上传，服务器原子激活SHA `eaea443d63fa4775caad5f070ff838f90ba971e07ff12b08c0d03824c82b8e79`；已有所有历史练习保留。源码种子仍11/15，生产/runtime current已11/26，不能把种子当最新周。
- **新运行行为**：官方0.9.20-rc.1客户端静态证据确认正常POST `/user-auth/v1/session/renew`（token头、空JSON），实际续期成功且目录fsync确认；续期后软件原会话只读GET也仍有效，但不能推断永远不撤销其它会话。每天最多尝试一次正常续期，同owner/600原子写/无重定向/无盲POST重试；认证或owner拒绝时暂停新采集、保旧榜，须正常登录。sync输出固定安全错误码/阶段，runner限量白名单日志，不能泄漏HTTP body/token/user。周采集仍最多3次，pending成品可独立重发，原交卷checkpoint不清空。
- **验证**：修复树 `PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_sprint_weekly tests.test_ninefen_session tests.test_ninefen_auth tests.test_exam_sprint_import tests.test_exam_sprint_publish -q` →130/130；定向Ruff/Black、Python3.10 AST、diff通过。`EXAM_SPRINT_STATE_DIR='/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint/instance/exam_sprint' PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-sprint-repair-20261126/verify_imported.py` →140GET/140匿名POST、1600/1600判对、850占位、1450长ID、14图，内存学生/提交记录不增。源码/错误边界由两独立review复核，修复手动恢复中断/缓存冒充认证/重复恢复幂等问题；不叠加重叠测试数。
- **发布验收**：分支CI45825718426、main CI45828206265 overall success，三个required jobs成功、既有advisory lint仍failure；Deploy45828206189 success。数据发布后运行verify_release.py经SSH stdin：140GET、94媒体HEAD（80音频14图）、匿名阅读13/13听力10/10且synced=false全过。代码部署后`ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < docs/reviews/exam-sprint-repair-20261126/verify_postdeploy.py > docs/reviews/exam-sprint-repair-20261126/production-code-acceptance.json` →ok，生产7bde8d67 trackedclean、active/running、0自动重启、worker1；5002/gthread6未改。两公网列表200、显示11/26 20:27、无过期提示。没有人工生产学生库写入、数据迁移/通知或微信上传提审发布；原部署链照常。
- **本机调度已升级**：同解释器`-B scripts/install_exam_sprint_launchd.py --source-root /Users/zhouxin/Desktop/studytracker/.tmp/exam-sprint-repair-20261126 --state-source '/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint/instance/exam_sprint' --legacy-assets-root /Users/zhouxin/Desktop/studytracker --python /Users/zhouxin/Desktop/studytracker/.venv/bin/python --install`成功。runtime `/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint` 14代码SHA匹配7bde8d67，flag session_renewal_enabled=true；launchd首次run exit0，session_renewal_completed后already_published。线上确认后record_recovery.py持锁标last_success_week=2026-11-23，保留attempt3与补更证据，没有清历史失败或重复交卷。每周一06:00/1800秒补查保留，下次 **11/30 06:00 Asia/Shanghai**；private700/session600不变。
- **交接/边界**：证据 `docs/reviews/exam-sprint-repair-20261126/`（README、session-lifecycle、imported-acceptance、production-data/code-acceptance、schedule-acceptance、recovery-summary及可复现助手），用法docs/EXAM_SPRINT_RUNBOOK.md。代码/资料随Git同步；会话与Mac实际任务仅本机、公开题库已生产。代码/数据/本机安装无剩余阻塞；跨日、11/30真实周更与长期稳定性尚未发生，桌面/移动端浏览器视觉本轮未重新验。Mac需登录开机联网，长时间离线导致会话失效仍须用户正常登录。后续观察runtime安全日志即可；出现认证阻断按runbook正常登录/受限替换并显式恢复，勿盲清周计数或checkpoint。

## 2026-11-22 — 后台左上角 Logo 已部署，生产验收通过

- **授权/变更**：用户在本地验收后明确要求部署。仅2产品文件 `static/tasks_workspace.css`、`templates/tasks.html`：移除任务页两处侧栏/品牌专属覆盖，继承公共白底42×42Logo/34×34图片/17px品牌字；901–1120px页头搜索和按钮移至标题下避免挤压。无业务、API、数据库模型或小程序改动。
- **工作树/版本**：实施树 `/private/tmp/studytracker-admin-sidebar-logo-20261122`，分支 `codex/admin-sidebar-logo-20261122`，基线e9d1069a；产品 **b68d49d8ceec127871456c39f5a7d0b41cc75965** 已commit并原子push至任务分支及main，已部署。发布前fetch无漂移。报告/两交接另以skip-ci文档提交同步，文档后HEAD以git回读，服务器业务HEAD仍b68d49d8。无残留未提交产品。
- **精确验证**：`node --test tests/test_admin_suite_v2_structure.js tests/test_tasks_workspace_structure.js` 7/7；`node tests/test_dictation_spell_queue.js` exit0；Jinja两模板编译及`git diff --check`通过。前轮离线浏览器 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/admin-sidebar-logo-20261122/visual_check.py` 20场景通过（5屏宽×两页×修前后），修后品牌一致/单行/侧栏无溢出，手机开关/Escape/遮罩关闭正常。发布前两产品SHA再次匹配验收manifest，独立复核无阻塞；未因发布重复整套视觉。1024筛选栏/列表原有内部挤压未扩修，真实任务写入和线上登录态视觉未验。
- **生产**：Deploy **44979890266 success**；11:17:23 CST重启，11:17:56只读验收 `ok=true`：发布HEAD、tracked clean、8文件SHA/5公网资源200及SHA一致；/tasks、/materials匿名302到登录，/login200；active/running、NRestarts0、实际1worker、配置gthread/6threads/5002，重启后warning以上0，原113untracked保留。验证器`docs/reviews/admin-sidebar-logo-20261122/verify_release.py`经SSH stdin运行，精确参数/exit0见`release-commands.json`，结果见`production-acceptance.json`；无app导入/学生库查询。标准部署执行既有幂等迁移、静态同步和重启，无本任务新增schema/业务数据写入；小程序未上传/提审/发布。
- **CI/资料**：main CI44979890271、任务分支CI44979890021均success，三个业务job全通过，既有advisory lint仍failure不扩修；详细状态见报告`release-facts.json`。报告 `docs/reviews/admin-sidebar-logo-20261122/` 包含补丁、前后截图、离线复现脚本/资源、产品及发布manifest、验证命令/回读。产品与同步后的文档可跨电脑获取。
- **主资料树与下一步**：`/Users/zhouxin/Desktop/studytracker`仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，本轮保留原7M/24U，只镜像报告并更新本条与WORKLOG；并行D3试点记录保持，不将其擅自纳入发布。原业务5SHA继续匹配`main-preserved-sha256.json`，全部既有脏路径见`main-status-before.txt`。固定小程序树及其他工作树未改；旧主树源码不是已部署版本，其原未提交内容仍仅本机。下一步用户刷新页面验看；继续开发前先核Git/线上状态，不从旧main直接部署。无待发小程序。

## 2026-11-17 B4 四人错词试点已开启并生产回读通过

- **授权/方案**：用户委托Codex自行审核、选人、执行后几天复查，不再等待名单/参数确认。沿用B2两次隔2自然日首答正确；新增毕业D7机会，与首次答对D7/D30分来源共用每日最多4抽查。每日20、可选10、连续3复测日失败暂停7日/教师周清单、过载>7日转低频不变；无历史导入、不删除学习记录。
- **Git/工作树**：实施树 `/private/tmp/studytracker-vocabulary-error-pilot-20261117`，分支 `codex/vocabulary-error-pilot-20261117`；本轮基线513c732f，产品/运维发布 **b66fa0be249e25a5e5c3ea6b95758bc96c4140d7** 已commit/push分支与main并部署。48文件manifest匹配。收尾生产记录和两交接另以skip-ci文档提交共享，不触发二次部署，最终文档HEAD以git核对。实施树提交后clean；原主树与固定小程序的既有脏业务不覆盖。
- **验证**：双Python3.10/3.13词汇396/396（53.078/45.300秒，原349不漏），另新入组15+原管理16各31/31、生产验收器11/日志9/停启mock6各双版本通过、教师JS6通过。36请求在旧history0/2400/10000下SQL/fetch逐项相同；独立审查修复选中Sense/缺书目标并发变更和代表词错绑。准确命令与日志见 `docs/reviews/vocabulary-pilot-launch-20261117/validation/commands.json`、activation/与各审查文档。
- **性能范围**：每版本主矩阵2220请求、大书777请求全成功，必做/2400词书选10词六并发<1秒；最终源码240请求复验全成功。可选极端partial池六并发多轮最高1.071/1.144秒，严格全C3未通过。根agent明确接受此已披露限制做四人小试点（初始队列0、不导旧积压、主路径不扫可选池），不可称任意词库/人数均恒定或保证全体真实设备无故障。
- **CI/部署**：分支CI44076506774、main CI44084710297三个业务job成功，旧advisory lint仍failure；Deploy44084710211 success。部署后先OFF回读，显式迁移仅新checkpoint表来源/唯一约束及两索引，0旧机会保留、无新增机会；旧schema摘要仍 `c22ec191324dba5f4fdd2565448b50b589008963b9756054ff75cfb678b81e3e`。迁移幂等，`db.create_all`不能替代。
- **实际启用**：北京时间 **2026-11-17 21:13:36**，短stop→锁内重验/四人入组→原子.env `VOCABULARY_ERROR_REVIEW_ENABLED=true`→finally start，避免OFF窗口新建旧批。只新增4 enrollment，初始错误/抽查/分配/事件0；没有代领、代答、代结算或向学生/老师发消息。私有名单/启用事实在服务器 `/root/.studytracker-pilot/vocabulary-20261117.json`（0600，父0700），备份.env仅在服务器私有目录，禁止复制到仓库或输出。
- **生产验收**：21:16回读发布HEAD/48SHA/clean、实际1worker/gthread6/127.0.0.1:5002、active/0自动重启、匿名公网200/401、SQLite DELETE、sources_v1齐全；**恰好名单4人ON、名单外0人**，7参数20/4/10/2/3/7/7一致。四人只读summary最大48.071ms、preflight最大36.864ms，0写。首次同秒配置/启动检查因推算worker时刻早0.808554秒而保守失败，未放宽断言；额外受控重启至21:15:58后全部通过。指标初始4人/0新错，尚无保持率效果数据。
- **选人与随访**：28日19观察、17近期足样本、4同时有有效教师关联且无旧active，选两低错/两高错，非随机代表样本；不宣称老师已表示愿意。已用原生heartbeat创建 `automation-3`（11月20日20:00上海）和`automation-4`（12月1日20:00上海），附当前对话，完成一次后停止。需Mac保持唤醒且桌面应用运行；本机任务配置不在Git。D3看速度/负担/暂停量，D14看毕业D7首答正确率、分母与coverage；80–85%仅参考，小样本不自动改规则或扩全体。
- **其他工作树/小程序**：主资料 `/Users/zhouxin/Desktop/studytracker` 仍main6ded77d2，开始7M/24U，保留业务，仅同步两交接/计划和新报告镜像。固定 `/Users/zhouxin/Desktop/studytracker-release` 仍codex/miniprogram-release@d03a2749，76M/38U保留，本轮仅补交接；完整上传根仍该树miniprogram。本轮没有微信上传/提审/发布；线上旧包兼容此次后端，未做真机或认证HTTP写入端到端。最终各树精确状态见新报告worktree-status.json。
- **下一步**：按本报告 `release-facts.json` 和生产代码b66fa0be核验，不把skip-ci文档HEAD当已部署代码；只读随访工具见live-verification.md、metrics/README.md、http-audit.md。若业务异常先读取当前状态，停用试点仅需关闭全局flag并重启（保留记录，不删表/记录），不能代替学生完成旧批。新教学规则暂不再改动，等自然使用数据；30日保持需更久。旧DB锁两补丁仍未应用，本轮不扩该任务。

## 2026-11-17 B3错词复习默认关闭版本已部署，未启用学生

- **授权与规则**：本会话明确确认的B2已实现：每日20含最多4抽查、两次隔2自然日首答成功、连续3复测日失败暂停7日/老师按词周清单、可选10不门禁；today-first，仅过载时>7日逾期转低频留事件，不导历史marker。B4试点名单/启用未确认，生产无人入组。
- **Git与工作树**：实施树 `/private/tmp/studytracker-vocabulary-error-pilot-20261117`，分支 `codex/vocabulary-error-pilot-20261117`，基线f414a126；产品188d29f6、发布HEAD **79dd34f4f07ff435e882908b5454f46fd8dff4f5** 已commit/push任务分支及main并部署。23产品/测试/CI文件SHA冻结；部署回读/后续C节/本交接独立skip-ci共享，不重复部署，最终文档HEAD用git核对。该树收尾后只应有文档提交且clean，不把当前main旧树混入发布。
- **验证**：双Python最终各349/349（3.10 43.233s、3.13 37.046s）；原259不改断言、新core32/integration24/teacher18/management16，精确命令/log在报告README。独立7边界/2双连接、教师JS6、验收器12mock+旧7安全通过；75旧model AST未变。分支CI44025269334/main CI44026399459三个业务job均success，旧advisory lint failure保留；Deploy44026399460 success。
- **生产**：13:46:47CST重启，13:48回读79dd34/23SHA一致、tracked clean、active/running、NRestarts0、实际单worker/gthread6/5002，公网200/匿名401。标准部署db.create_all新建5空表，旧schema摘要完全一致，总开关env/.env/默认OFF；0入组/队列/抽查/分配/事件。两历史样本只读preflight586/600ms、暖summary1.77/1.26ms，0写/无app或重模型导入。不是全体学生真机或并发验收。
- **预演/数据**：14:02默认SQLite ro预演20活跃、18可新入组/2有旧active批次，0历史导入/初始队列；没有--apply、生产数据写入、代答/代领/代结算或通知。管理摘要绑定显式IDs、开始时间、目标库hash、7参数，写锁下重验/全批回滚；本次默认活跃集合只用于预演，digest过期不能直接启用。指定名单后再预演，旧批需学生正常完成。
- **学生前端**：固定 `/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749`，原76M/37U保留，本轮4原M页面文件增量+1新测试后76M/38U。451来源SHA核查、447非目标保持，实际固定源115/115、两JS语法和两页官方wcc/wcsc通过；备份 `/private/tmp/studytracker-error-policy-client-before-20261117`。完整上传根是 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`，未整包/真机/上传/提审/发布。本轮精确增量归档可从远端取得，但固定源完整历史未提交包仍仅本Mac；禁止main整包覆盖。
- **新讨论与未验项**：fresh fetch看到Claude审计45167aad新增C2三日练到答对不清零，明确仍待用户确认，未替换本次B2。C节和研究补记已保留；C3差距见independent/new-plan-gap.md。双Python7路径在旧history0/2400/10000的SQL/fetch行数相同，但仅合成、未纳CI/未覆盖全部题型；非默认daily30/40会批30/40、锁内新队列扫描、完整1/3/6/ON-OFF/写锁和试点前后一周499仍待。因此不能称C2/C3完整验收，启用前先明确最终规则并补验收。教师权限/功能测试已过，但浏览器视觉因本地监听sandbox权限未完成，未留通过截图。
- **主资料与交接**：`/Users/zhouxin/Desktop/studytracker` 仍main6ded77d2，既有7M/24U保留；本轮只同步两交接、计划和报告镜像，业务未覆盖/未从此树提交。三树精确脏路径在报告worktree-status.json。后端/报告已共享；主资料和固定源其他脏业务仍仅本机。
- **下一步**：先读报告与git核最新文档HEAD；用户手动从固定根整包/真机后上传发布。试点最终规则（已实现B2或新C2）、名单和开启尚未确认；在此之前保持OFF。两周看负担/7日覆盖和保持率，D30须4–6周。不要重复询问已确认B2参数，也不要自行切换到未确认C2。未决DB锁两补丁仍未应用。

## 2026-11-17 缓存按学生失效补丁A已部署；规则B1生产汇总完成，B2待参数确认

- **授权/范围**：用户交接审计分支的 `docs/VOCABULARY_REVIEW_PLAN.md`，执行A应用/测试/部署/回读及B1只读无身份汇总；按其B2要求等用户确认参数后再实现规则。未建新队列表/开关、未迁移或删除学习记录、未启用试点/改判分、未发送通知；另两份DB锁补丁未应用。
- **实施/Git**：`/private/tmp/studytracker-vocabulary-cache-policy-20261117`，分支`codex/vocabulary-cache-policy-audit-20261117`，clean输入`d67e147b`（产品与main45bc3a01一致，审计分支只多文档）。6产品/测试/CI文件提交 **7742a802ed332682671ed8aaaae798e17683d8c6** 已push任务分支/main并部署；随带三审计文档提交进入main。报告/计划状态及两交接单独skip-ci同步，不重复部署，最终docsHEAD以Git回读为准。
- **A实现**：复习状态UPDATE确由student_id=user.id限定，声明本生批量失效；未知范围/词库仍全清。版本拆全局和本生，在途之外不留历史学生版本；双loader/跨日/跨引擎和global变更防ABA。原资格、题目、判分、冷计数和30秒TTL不变，无schema/配置/前端修改。
- **A验证/发布**：Python3.10.20与3.13.3分别251+8=259项通过（分组，未声称全仓），正式8生命周期测纳入CI；原14缓存/8对抗断言不变，端到端负对照及3生命周期回退检出。增强合成并发0/1/3/6写者均12/12真实loader命中，全部HTTP200/ok；6写者12首答落库，短探针未触发settle不冒称覆盖。精确命令/log/SHA见新报告cache/README.md。分支CI44008547379/main CI44010311062业务job成功，旧advisory lint failure如实保留；Deploy44010311144 success。
- **生产回读**：11:27:51 CST启动，12:11核对HEAD7742a802、2产品SHA、tracked clean、active/running、NRestarts0、实际单worker/gthread6/127.0.0.1:5002。两例preflight494/582ms、暖summary1.50/1.34ms，query_only/0changes/无待写ORM；公网登录200/0.139s，匿名review401。既有验收器只读，不是真机或生产并发写入验收；无代领/代答/结算。标准部署既有幂等迁移/服务重启照常，无本轮schema/手工DB操作。
- **B1脚本与执行**：`docs/reviews/vocabulary-cache-policy-20261117/policy/aggregate_policy.py`，最终SHA f1ca56b4d28fff3fcff564a410e9e91a1e3f32c13b5609980536d21b25ffa989。stdlib、URI ro、query_only、列级拒写/拒身份答案；每query3s/总体20s/硬25s/50万行上限，无长读事务。首轮query2超时安全中止，诊断与EXPLAIN证实误选student_id索引；等价CROSS JOIN使用既有student+attempt索引，预算未扩大、生产未加索引。12:14成功8查询/1.429s/0change/0deny。主审通过SSH python -c执行冻结本机源码，仅聚合JSON回传，未复制库或逐学生记录。本组10+独审8项在3.10/3.13通过，真实ORM metadata核列兼容；最终命令与失败记录完整保存。
- **B1发现/限制**：10/20–11/16完整28日，词汇活跃20；383任务观察片段、错词义中位7/P75 12；学习日复习中位/P75/P90均20。active原始到期词义23976中5497带错误状态代理（22.93%），并非首页可领取精确数，不能据其余77%宣称已掌握/可删。后测日差1/2/3正确率51.0/34.1/32.6%，但覆盖仅7.16/21.76/9.16%，近7日方向反转、来源与难度非随机，不支持决定最优成功间隔。无身份汇总与独立核对见policy/production-aggregate.json和independent/data-readback-review.md。
- **下一步**：B2建议待确认：两次不同日成功间隔2自然日（目标D1/D3）、每日20道必做能力题、连续3个不同复测日首答失败转教师、保留7/30天抽查、可选低频≤10。此为试行参数未实施，20不保证消化积压；需新词容量控制和存量只读预演。两周只看负担/7天检查，30天结果需4–6周随访。新增队列表避免遍历低频池但COUNT并非自动O(1)。用户确认参数后才实现默认关闭后端，试点名单/开启另确认。
- **其他worktree/可见性**：桌面`/Users/zhouxin/Desktop/studytracker`仍main6ded77d2，原7M/23U保留，仅两交接/报告镜像/新增计划副本；计划新增1U，当前7M/24U。上轮第二层树45bc3a01未改；固定前端`/Users/zhouxin/Desktop/studytracker-release`仍codex/miniprogram-release@d03a2749，原76M/37U，本轮未触碰或上传/提审/发布。其完整未提交前端仍仅本机；A后台和本轮共享报告可从远端获取，不能用main整包覆盖固定源。

## 2026-11-17 Claude 独立复核第二层 df4124d3：逻辑等价成立；显示缓存在并发写入下失效，补丁待批

- **范围**：云端会话，分支 `claude/student-tasks-db-lock-audit-67jm7t`，已快进到 main `45bc3a01`。只读代码与合成测试，未访问生产、未改产品代码、未部署。报告 `docs/reviews/vocabulary-entry-stage2-20261117/independent-claude/README.md`。
- **复核通过**：600 组随机数据/37,395 候选，新分页选词顺序、精确计数成员、`_has_due`、前 20 题快照与旧 `_due_candidates` 零差异；246 项测试本机 Python 3.13.18 全过；用 11-16 同一探针重测积压 2400 词：领取 1.7 s→0.56 s，6 人同时首次进入门禁 13.3 s→约 7 s、领取 25–27 s→4.3–4.9 s，冷计数仍约 0.75 s（与 Codex 披露一致）。
- **发现缺陷（仅性能，不影响数据正确性）**：`_apply_review_item_state` 的批量 `UPDATE vocabulary_review_item` 被缓存模块按"影响所有学生"处理，且发布用全局版本号，所以任何学生每答一道复习题都会清空所有学生的显示数量缓存。6 个学生每 3 秒各答一题时，另一学生紧接着的第二次首页读取命中率 0/12（无并发写入时 12/12）。多人在线时缓存基本不起作用。
- **待批准补丁（未应用）**：`independent-claude/proposed-fix-cache-per-student-invalidation.patch`，版本号拆为全局+每学生，批量语句可用执行选项声明所涉学生（复习作答处已声明）；未声明的学生表批量语句和词库写入仍清空所有人。命中率回到 12/12；新增端到端测试在 main 上失败、补丁后通过；词汇全套 246→251 通过。临时工作树已删除。
- **对自己 11-16 报告的更正**：同意 Codex 规则审计的两点——"每任务净增 35–39 词"是截面比值应撤回；"每批 20 所以永远清不完"过头，20 是每批上限。仍成立的是代码常量推出的排期需求（阅读目标每词约 12 次按期答对才到最高阶段且之后每 60 天仍到期、无退出；每 40 新词约 480 次复习作答）与样本中每任务约 20 次实际复习作答之间的数量级差距。
- **下一步**：用户表示可由 Codex 执行。可执行计划已写成 `docs/VOCABULARY_REVIEW_PLAN.md`：A 为缓存补丁的应用/部署步骤与验收标准（可立即做）；B 为复习规则调整（先做只读聚合取数，参数待用户确认后再实现，默认关闭的功能开关、只新增表、不删除记录）。教学规则尚未实施。本节、补丁与计划仅在审计分支 `claude/student-tasks-db-lock-audit-67jm7t`，尚未同步 main。

## 2026-11-17 词汇入口第二层已部署并只读验收；教学规则仅审计

- **授权/范围**：用户要求由Codex实施第二层并选择“精确数、短时缓存”，结合本会话“所有修复都部署”授权发布后台性能补丁；未授权改教学规则，未改间隔、轮数、每日放行、20词每批、判分或schema。小程序新包用户确认仍未发布，本轮未操作前端上传/提审/发布。另两份数据库锁候选补丁未应用。
- **实施树/提交**：`/private/tmp/studytracker-vocabulary-entry-stage2-20261117`，`codex/vocabulary-entry-stage2-20261117`，从clean `e19a81045da782bd2a245caee0222dcbdf87b84b`建立；8个产品/测试/CI文件已commit并push任务分支和main，产品HEAD **df4124d3d52f849ce162d398335071e1dc45abf9**。当前未提交仅本报告目录及两交接，按授权skip-ci文档同步后应clean，最终docsHEAD以Git回读为准。对照树`/private/tmp/studytracker-stage2-baseline-20261117`为detached e19a8104、clean；不是发布源。
- **实现**：分页SQL轻量元数据保留旧完整优先级，门禁/选满20词可早停；精确计数只判每词义资格，展示集合缓存30秒、写事务不共享、相关写入失效、跨日/应用/学生隔离并限内存。门禁、出题及继续资格仍查新鲜数据。冷计数移至写锁前，锁内复核本批；并发变化409回滚，显式SQLite外层BEGIN保证首次savepoint失败不残留空active批次。
- **验证**：最终Python3.10.20和3.13.3分别246/246通过（30.269/25.938s），含原216+缓存14+选批8+独审8；12随机数据集资格/全顺序/首20题快照等价，独立双连接对抗及负对照确认边界。8产品/测试及基准脚本Ruff、diff通过，原只读验收器7安全测试在3.10通过。精确16模块命令、单独日志、哈希及局限见`docs/reviews/vocabulary-entry-stage2-20261117/README.md`与independent-review.md。较早237项日志不是最终验收。
- **性能**：同机合成2400词：重复首页464→1.3ms；6人随后领取最大9.43→2.72s；领取写锁484→163ms、结算483→9.5ms。**冷精确计数仍线性**：冷首页约459ms；6人冷门禁最大3.87→4.02s，并未改善。SQL仍排序元数据，不可出题多时仍遍历，锁内题目成本仍受词书大小影响；不承诺O(1)/所有场景固定耗时。旧探针backlog_scans仅计旧函数，不能把其0误称没有冷扫描。
- **实际发布/生产**：分支CI43987181418/main CI43987703914三个业务job成功，旧advisory lint仍failure；Deploy43987703920 success。生产08:27:36 CST启动，08:28回读产品df4124d3、4产品SHA一致、tracked clean、active/running、NRestarts0、实际单worker/gthread6/127.0.0.1:5002。两组实际数据只读preflight776.631/705.578ms、随后的缓存summary1.643/1.274ms；生产有限候选读取20词223.481/339.920ms。query_only+禁写authorizer、0 changes、无ORM待写，无真实claim/答题/结算；公网登录200，匿名review401。不是微信真机全流程验收。标准部署的既有幂等迁移/重启照常，无人工DB/schema/配置写入或通知。
- **已知未验**：子任务第一层深层SSH stdin探针审批被中止、无启动证据；空JSON已明确标未执行，不能算验收。主审另完成上述直接健康与第二层只读验收。未完成部署前后等窗口499对比，未承诺长期零超时。第一层Python3.10兼容疑问通过本轮同环境完整词汇回归及生产运行补充验证。
- **教学审计**：20是每批而非每日上限，但任务入口结算默认返回任务，首页可多批；“到期”混合错误、正确后巩固、未测能力和长期维护，截面存量÷任务数不能推净增/永远清不完。建议不同日期两次无提示首次成功后退出必做错题队列，保留低频维护；D1/D3是可评估参数而非普适定律。详见review-policy-audit.md及一手研究，此方案未实施、未清除历史。
- **其他树/可见性**：旧主资料`/Users/zhouxin/Desktop/studytracker`仍main6ded77d2、原7M/23U，仅报告镜像和两交接增量；固定前端`/Users/zhouxin/Desktop/studytracker-release`仍codex/miniprogram-release@d03a2749、既有76M/37U，本轮未改。完整未提交前端/主目录旧改动仍仅本机；后台业务及随后文档可从远端获取，不能拿main前端覆盖固定源。隔离3.10环境在`/private/tmp/studytracker-stage2-py310`，没有升级生产解释器。
- **下一步**：用户从固定源自行小程序发包；教学规则先明确“原错能力/独立成功/每日容量/存量迁移”后另行实现。保留性能修复，不以清词/降低判分代替修复。若需严格固定冷入口成本，再设计持久化资格计数/异步预计算，不冒称本轮已实现。

## 2026-11-17 背词卡顿第一层补丁已部署（后台），生产健康未能从会话内独立核验

- **授权**：用户看完复查报告后明确"先部署第一层补丁"。只授权这一个补丁；第 2 层（入口成本与积压解耦）、第 3 层（积压规则）以及上一轮锁核查的两份补丁**均未授权、未应用**。
- **已发布**：产品提交 **`c7e852140cc613b708212a352ec680a0f9dcc8a2`**（`review_preflight(gate_only=True)`，三文件 +25/−6、新增 `tests/test_vocabulary_flow_backlog_gate.py` 并纳入 CI 词汇步骤）。先推审计分支 `claude/student-tasks-db-lock-audit-67jm7t`，[分支 CI 43980893811](https://github.com/KB77GG/studytracker/actions/runs/43980893811) 三个测试 job 成功后，推前再次 fetch 确认 main 仍为 69a99a7，快进 main 到 c7e8521（连同此前三个 skip-ci 文档提交，即锁核查与背词复查两份报告）。[main CI 43981304232](https://github.com/KB77GG/studytracker/actions/runs/43981304232) success；[Deploy 43981304179](https://github.com/KB77GG/studytracker/actions/runs/43981304179) success。既有 advisory lint job 仍 failure，不是全仓 lint 通过。
- **部署日志事实**：Deploy job 在 23:40:41–23:41:05 UTC（北京 11-17 07:40–07:41）执行服务器脚本，原有幂等迁移照常运行，`Restarting studytracker service...` 后输出 `Deployment successful.`。本补丁无 schema、配置或数据改动。日志同时显示生产 venv 为 Python 3.10。
- **未能核验（重要）**：云端会话没有服务器访问权限，公网 `studytracker.xin` 也被会话网络策略拦截（curl 返回 000）。因此**没有**独立确认生产 HEAD、服务 active/running、NRestarts、公网 200，也没有任何真实数据的耗时回放。部署成功的依据仅为 GitHub Actions 结论和部署日志。下一位在有权限的机器上请按 `docs/reviews/miniprogram-entry-20261116/verify_production_entry.py` 同样的只读方式核对 HEAD 应为 c7e8521、服务状态，以及任务进行中的取题接口耗时。
- **部署前验证**：分支上按 CI 原样跑词汇步骤 109 项、Codex 当时的 12 模块加新测试共 216 项全过；补丁内容与此前在临时工作树验证的完全相同（北京时区全量 discover 1457 项，失败集合与 main 的 8 项存量相同；合成基准积压 2400 词背 10 词 80.4 秒→1.31 秒）。本机为 Python 3.13，未在 3.10 下实跑，补丁未使用 3.10 不支持的语法。
- **预期效果与边界**：任务进行中的取题、标记已看、提交答案、订正不再扫描积压，线上 105 包无需发版即受益。首次进入任务的门禁检查、领取复习批次、结算和首页复习数仍随积压变慢，多人同时首次进入仍可能超过 10 秒；这是第 2 层，未做。
- **回滚**：`git revert c7e8521` 后推 main 即可，无数据迁移需要撤销。
- **下一步**：①有权限者做上面的只读健康核验；②部署后对比取题接口 499 数量（`audit_onset_logs.py` 思路，新时间窗）；③等用户决定第 2、3 层及锁核查两份补丁；④小程序新包仍待用户发布，与本补丁互不依赖。
- **Git/可见性**：产品提交与报告已在 origin/main 和审计分支；本节以独立 `[skip ci]` 文档提交同步，不会再次触发部署，最终文档 HEAD 以 Git 为准。工作区收尾后 clean。

## 2026-11-16 背词"进不去/卡顿"复查：后台修复不完整，给出待批补丁，未改产品代码

- **范围/状态**：同一云端会话、同一分支 `claude/student-tasks-db-lock-audit-67jm7t`，基线 `main@69a99a7`（线上后台 959c2019 之后只有文档提交）。用户说明多名学生仍反馈背词进不去或过程卡顿，Codex 已修过一次且小程序新包未发，要求复查。本轮未访问生产、未改产品代码、未部署；报告 `docs/reviews/vocabulary-flow-latency-20261116/README.md`。
- **结论**：Codex 的 c0b5274 只消除了"语境选择题逐词重建整本词书"的 7 秒路径。**未修的主因**：`review_preflight()` 无条件执行 `_due_count()`（扫描该生全部到期词），而取题路由调一次、`_require_daily_clearance()` 再调一次（后者被取题/标记已看/提交答案/订正/结束任务调用），所以任务进行中每一步都扫一到两遍，尽管流程已开始时 `required` 恒为 False。生产验收 JSON 本身就是证据：两个样本到期 2406/1816 词、流程已开始，单次 preflight 仍 1660/929 ms。
- **合成测量**（本机容器，单次扫描 2400 词约 0.75 秒）：积压 2400 词的学生背 10 个词共 71 个请求、102 次扫描，服务器耗时 80.4 秒，96% 在扫描；提交答案 0.8 秒+取下一题 1.6 秒/题（无积压为 36 ms）。6 人同时取题每个约 28.6 秒，超过线上 105 包 10 秒超时。按 11-15 日志请求量折算，约 92% 的扫描发生在任务进行中。
- **待批准补丁（未应用）**：`proposed-fix-in-task-backlog-gate.patch`，三文件 +25/−6 行加一个新测试：`review_preflight(gate_only=True)` 在积压不可能影响判定时跳过扫描，六个流程内调用点改用它；任务页 preflight、首页 summary 的返回内容、门禁规则、出题判分、schema 均不变。验证：新增 4 项测试在 main 上 1 失败 1 错误、补丁后全过（8 步学习操作的扫描次数 20→0）；Codex 当时的 12 个词汇模块 212→216 全过；北京时区全量 discover main 1453/补丁 1457，失败集合相同（8 项存量）；探针 80.4 秒→1.31 秒，6 人并发取题 28.6 秒→0.41 秒。验证用的临时工作树已删除，按报告 F 节可重建。
- **补丁之后仍在的问题**：首页复习数每次扫一遍；领取批次扫两遍、结算一遍，且扫描期间占着 SQLite 写锁（约 0.7–0.9 秒，本机）；任务页 preflight 流程已开始时仍扫一遍；6 人同时首次进入时 preflight 约 13 秒、领取约 25–27 秒；根源是积压 1800–2400 词而每批只复习 20 词。均未动。
- **根因（用户追问后补）**：不是近期发布回归。规则自代码入库未变；变的是积压。验收 JSON 两样本：每任务新学约 38–41 词、每批只复习 20 词，已学词的 91.5%/95.3% 同时到期，每任务净增约 35–39 词；请求耗时与积压成正比且每步都付，后台单进程，线上包 10 秒超时。nginx 取题超时率 11-02 起即有并渐增（1.6%→11-09 9.7%→11-15 19.2%）。两样本偏向重度学生，不代表全体。分层方案（止血补丁/入口成本与积压解耦/积压规则/防复发）见报告"根本原因"节；第 2 层未做，第 3 层需用户定教学规则。
- **未发布小程序包的作用**：把超时放宽到 30 秒并加错误/重试，不降低每步服务器耗时，不是卡顿的修复；可照常发布。线上 105 包源码不在本仓库，未核对它是否读取 preflight 的 `due_count`，所以没有改公开接口。
- **顺带发现**：不设时区且在 UTC 16:00–24:00 跑测试时，`test_miniprogram_task_visibility` 等 7 项会失败（测试用 `date.today()`，代码用北京日期），main 同样如此，`TZ=Asia/Shanghai` 下通过；CI 为 UTC，北京时间 0–8 点可能遇到。未修。
- **下一步**：等用户决定是否批准补丁；批准后在新分支应用、跑报告 D 节回归标准、按后端部署链路上线（无需发小程序包），部署后只读核对取题接口 499 数量变化。上一节锁核查的两份补丁仍待用户表态，互不依赖。
- **Git/可见性**：本节报告与补丁文件随文档提交进入审计分支（以 Git 记录为准），补丁未应用，未推 main、未部署。

## 2026-11-16 学生今日/历史任务数据库锁专项核查：只出报告与待批补丁，未改产品代码

- **范围/状态**：云端会话，分支 `claude/student-tasks-db-lock-audit-67jm7t`，基线 `main@69a99a7`，开工 clean。用户要求：只做核查，生产仅允许脱敏日志分析与真正只读检查，**任何实际修复先展示再批准，不合并、不部署、不改生产库**。本轮未访问生产服务器/数据库、未用真实学生身份调用接口；日志依据只有仓库内 `docs/reviews/miniprogram-entry-20261116/log-summary.json`。完整报告 `docs/reviews/student-tasks-db-lock-20261116/README.md`。
- **日志已确认**：3 次 500 为 11-15 14:52:46 今日任务+历史任务（同秒、Android）与 18:12:36 历史任务（iPhone），响应体均 265 字节；journal 仅匹配到 OperationalError 12 处、database is locked 8 处，无其他 `*Error`。**根因仍未确认。**
- **关键判断**：3 次里 2 次在历史任务接口，而它从不写库，所以令牌写入分支不是这些 500 的充分解释；不要再把"GET 写令牌"当作已知根因。
- **合成复现（隔离 SQLite，合成数据）**：①缺令牌并发不产生锁错误，但令牌互相覆盖，失败方拿到的令牌之后 403；②缺令牌+外部写锁超 5 秒 → 今日任务整体 500（265 字节，与生产一致），仓库首页源码随即清空列表显示"今天老师暂未布置任务"且无提示；③**DELETE 日志模式下 COMMIT 因锁失败后，SQLAlchemy 归还连接池不回滚，空闲连接继续持锁，随后 4 个纯读请求各等 5 秒后 500**（SQLAlchemy 2.0.36/2.1.8 均如此，WAL 未复现）；④1 个 CPU 密集线程可让 3000 条历史查询从 0.3 秒变 43–60 秒并诱发 ③。③④ 是"可以这样出错"的证明，不是生产已发生的证明。
- **生产未知项（需用户决定是否做只读确认）**：`app.db` 日志模式（`xxd -s 18 -l 2 app.db`，0101 回滚/0202 WAL，零交互）、SQLAlchemy/SQLite/Werkzeug 版本、4 条 traceback 各属哪个路由和语句（`audit_lock_tracebacks.py`，只读文本、已在合成日志验证不输出参数/身份）、11-16 14:35 部署后是否仍有锁异常、窗口内无令牌任务数量。
- **待批准补丁（未应用到任何分支的产品代码）**：`proposed-fix-1-task-access-tokens.patch`（新增 `services/task_access_tokens.py`，今日任务/任务详情改为条件更新+失败回滚+不拖垮列表，详情失败返回 503 不回显 SQL）；`proposed-fix-2-pool-reset-guard.patch`（`models.py` 连接池 reset 兜底回滚，全局影响，建议单独评估）。验证：新增 8+2 项回归测试在补丁树全过、在 main 上分别 3 项和 1 项失败；13 个相关既有模块 168 项前后一致；探针对比见报告 E 节表格。验证只在临时工作树做，该树不随仓库保存，按报告 F 节命令可重建。
- **未做/下一步**：等用户对补丁 1、补丁 2 分别表态；批准后在新分支应用补丁、跑报告 E 节回归标准、再按后端部署链路走。历史任务接口本身未发现锁缺陷，未改；其 `summary_only` 仍加载全部行与 `IN` 无上限属后续优化。WAL/busy timeout、存量无令牌任务回填、首页 500 处理（小程序发包）、其他无回滚提交的处理函数均未动。
- **Git/可见性**：本轮新增仅 `docs/reviews/student-tasks-db-lock-20261116/` 与两交接，不含任何产品代码改动。会话的停止钩子要求提交并推送后，这些文件以单个文档提交进入审计分支 `claude/student-tasks-db-lock-audit-67jm7t`（是否已到远端以 Git 记录为准）；两份补丁仍只是该目录下的 `.patch` 文件，未应用。未推 main，未触发部署（deploy.yml 只监听 main）。生产仍为 959c2019，小程序发包状态沿用下节。

**最终发布边界补记**：后台959c2019已部署并验收；业务与45文件报告/交接已commit/push文档195adbc7，后续仅补此状态skip-ci。小程序当前明确阻塞：用户两次确认解锁，主审CUA仍报Mac锁定；官方CLI islogin沙箱EPERM，带权限重试被中止，无登录/整包编译/上传/提审/发布证据，无已知发包进程。固定修复源码保持，用户可从`/Users/zhouxin/Desktop/studytracker-release/miniprogram`自行微信扫码/编译/上传及平台提审发布；不再反复请求解锁，不绕过鉴权。生产真实数据服务回放已通过，但尚非真机全旅程验收。详情frontend-release-blocker.json。此状态同步main/任务分支后后台树应clean，旧主资料和固定源其他脏改动仍仅本机。

## 2026-11-16 小程序加载修复后台已部署并验收；前端发包处理中

- **授权/已发布**：用户明确“所有的修复都部署”。后台树`/private/tmp/studytracker-entry-backend-20261116`、`codex/miniprogram-entry-20261116`，先从878209f4快进文档main b85c4746，保留双方交接。6文件产品/测试/CI提交c0b52743，CI依赖修正后发布HEAD **959c2019b5525769cccd33dc16f4cf2ff3cf7c53**，已commit/push任务分支与main。后台已上线；报告/两交接随后以skip-ci文档同步，最终docsHEAD以Git为准。
- **CI/验收**：首轮CI43810754369新纳入的旧反馈测试缺生产已有pyphen，补齐CI依赖后分支43817235115/main43817658023三个业务job全部success；存量advisory lint失败如实保留。Deploy43817657937 success，生产14:34:57 CST起active/running、NRestarts0、单worker/gthread6/127.0.0.1:5002。14:41只读验收HEAD/2产品SHA一致且tracked clean；两组preflight1660.488/929.347ms、summary1388.168/914.995ms，均<5秒。公网登录200/0.167785秒，匿名复习API401正常。证据及精确命令`docs/reviews/miniprogram-entry-20261116/README.md`、production-entry-verifier.md、production-entry-acceptance.json及CI/Deploy JSON。
- **安全与限制**：两组来自故障时间窗口关联，未声称实名匹配；SQLite mode=ro/query_only和拒写authorizer，业务快照counts保持、0 changes、无待写ORM、无app/config/重模型。未造学生/任务/复习或代答、未重算成绩；部署链原有幂等迁移/重启照常，本次无新schema/人工DB/配置修改，无通知。该验收是实际生产数据只读服务回放，非微信真机全旅程；现有105包已经能调用提速后的后台。
- **前端/本机**：固定源`/Users/zhouxin/Desktop/studytracker-release`仍codex/miniprogram-release@d03a2749、76M/37U，精确9文件修复已应用，100Node与两页官方编译通过，442其他文件SHA保持。完整源码仍仅本机，本轮补丁/manifest已归档可共享。CUA持续报告锁屏，用户两次表示已解锁，微信登录/整包编译/平台版本仍处理中；截至本记录未上传/提审/发布，不能声称微信新包已生效。候选副本非发布源，不得拿旧桌面main或后台树前端覆盖固定源。
- **交接/脏状态**：主资料`/Users/zhouxin/Desktop/studytracker`仍main6ded77d2、原7M/23U保留，只增两交接和报告镜像；其他未提交代码未动。后台产品6文件均已提交，当前未提交仅本任务报告/两交接，按授权skip-ci共享后应clean；没有后台待修阻塞。下一步继续固定源整包编译/上传/提审/发布；若微信需扫码需用户正常登录，不绕过锁屏/验证。最终前端结果另补。

## 2026-11-16 加载故障起因追溯：旧瓶颈，近期更新有额外开销

- 同一任务续查用户“为何昨天才出现”。后台完整语境选择题资格构建路径自`771d6c90`（8月27）已存在；11月14 23:10提交`2e82331a`确实增加逐候选同义词过滤。相同Mac/1000合成词，前版75ff855d→未修878209f4为6491→6974ms（约+7.4%），重复释义6551→7015ms；16资格/顺序/响应/题面比较相等。不能声称新增功能完全无关，也不能把它说成全部根因。
- 只读保留nginx日志：11月2日起已有queue499；11月14为59/1243（4.75%），15日174/905（19.23%），均105包。为请求计数非学生人数，历史499可能含离页，不能全认定同因；旧负载瓶颈叠加新增开销越过10秒是证据支持机制，尚缺个体历史到期量/题型/并发归因。昨日17:12截图早于当晚冲刺/诚信部署。原性能测试只覆盖meaning，漏context-choice-only，候选已补。
- 工作树/未提交/发布沿用下节：主资料main6ded77d2原7M/23U、后台codex/miniprogram-entry-20261116@878209f4既有5业务测试脚本与报告修改、固定release d03a2749原76M/37U均保持。本轮只新增主资料及后台树报告`docs/reviews/miniprogram-entry-20261116/onset-history/`、`audit_onset_logs.py`、`onset-daily-logs.json`与两交接；只读历史源副本`/private/tmp/studytracker-entry-pre-synonym-20261116`，非worktree/发布源。精确命令、基线和验证在报告README。无新产品修改、生产DB/配置写入或部署；仍仅本机、未commit/push，固定前端未上传提审发布。下一步仍待后台发布授权，不因解释原因自行回滚或发布。

## 2026-11-16 小程序任务入口加载故障：本机修复完成，待发布授权

- **事实/根因**：两图时间已由用户确认。昨日17:12:55词汇queue nginx499，后台17:12:58返回200；今天10:45:05 preflight499、10:45:08后台200，同窗另有复习成功。客户端10秒超时/任务详情等待preflight导致失败和空白；公共flex:1造成巨大重试按钮。后台复习计数重复解析/排序整本词书已合成复现并修复。trace仅客户端匿名时间，不是服务器请求ID；未线上profiling，实名映射未独立证实，日志同窗关联不能冒充实名确认。
- **后台实施树**：`/private/tmp/studytracker-entry-backend-20261116`，`codex/miniprogram-entry-20261116@878209f4d180ed1a9702b44257044ed394afd731`，基线clean。本轮未提交修改`services/vocabulary_context.py`、`services/vocabulary_autonomous_review.py`、`tests/test_vocabulary_review_performance.py`；新增`tests/test_vocabulary_context_availability.py`、`scripts/benchmark_vocabulary_entry.py`、`docs/reviews/miniprogram-entry-20261116/`和两交接。请求内预处理+等价资格判断；实际题面、判分、复习资格/顺序/日期规则、schema不变。origin/main最新观察b85c4746仅他任务文档增量，未合并。
- **固定前端已应用**：`/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`。原76M/35U→76M/37U；只改task三文件、vocabulary-learning三文件、既有未跟踪`tests/test_web_practice_client.js`，新增`miniprogram/utils/page-load.js`及`tests/test_entry_loading_client.js`，另两交接增量。442其他miniprogram/tests文件SHA保持，备份仅主目录ignored `.tmp/miniprogram-entry-20261116/client-backup/`。详情立即可见，30s总期限/10s慢提示，错误可重试/返回、加载中禁提交，迟到/卸载/跳转失败守卫；词汇GET30s且不自动重新领取，日期门禁保留，修正按钮尺寸。候选`/private/tmp/studytracker-entry-client-20261116`仅文件副本，非上传源。
- **验证**：后台212Python全部通过（主审重跑15.297s，精确12模块命令见报告backend-validation.md），独立48,768资格等价检查0差异；1000语境选择题preflight 6993.708→168.702ms、重复释义6978.527→549.871ms，四场景名单/顺序/响应/题面答案hash16/16保持。固定前端cwd `node --test tests/test_entry_loading_client.js tests/test_vocabulary*.js tests/test_dictation_audio.js tests/test_dictation_spell_queue.js tests/test_web_practice_client.js` →100/100；两页官方wcc/wcsc、JS语法、5Python定向Ruff/diff通过。新增Python/类已格式化，既有全文件Black历史问题未扩大修复；主审首轮误引用不存在test模块的import失败已更正并留日志。非全仓/整包/真机/生产性能验收。
- **主资料树/报告**：`/Users/zhouxin/Desktop/studytracker`仍`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原7modified/23untracked入口保留，具体路径在报告source-status-before.txt；本轮只增报告、ignored私有探针和两交接。新报告同时在主资料与后台树，精确补丁/前后SHA/固定源状态/匿名日志/验证命令齐全。私有姓名查询、数据库关联计数不入Git/交接；只读SQLite mode=ro+query_only，无业务API重放写入。
- **发布状态**：所有本轮修复/报告仅本机、未commit/push/merge/deploy。只读生产最后确认`878209f4` active/running、NRestarts0、单worker/gthread6/5002；本轮无生产DB/schema/服务/配置写入、重启或通知。小程序未上传/提审/发布。生产改善尚未验收，不能称学生已收到修复。
- **下一步**：用户明确授权后从后台实施树核main漂移、提交/推送部署并验收；旧105包亦可受益于后台提速。前端由用户从固定发布目录整包编译/真机后上传发布。不要从旧桌面main/后台树覆盖固定整包，不重算成绩或清除复习记录。全时段3次任务列表/历史500及数据库锁尚未与两图建立因果，作为未证实关联保留；重复释义仍有遍历成本，不承诺任意规模恒定耗时。

## 2026-11-16 雅思诚信一期已部署，生产只读验收通过

- **授权**：用户于2026-11-15确认当日全部模考结束、当时无学生考试，允许一期部署；明确禁止代开监考面板、建试考或改防作弊设置。第二期不做。本节新授权取代以下历史“禁止部署”状态。
- **工作树/基线**：`/private/tmp/studytracker-exam-integrity-20261114`，`codex/exam-integrity-review`，开工clean／已复核 `9275b7a8a460f5105e4cd8f63e015e4b85f9d4d0`。fresh fetch新增main `3d8e7b57732045ecf30bc66037c61f0a04095bc1`（冲刺模块），已合并为 `32b46bd935e0325f2300ea45558da3caac18b6d9`；api入口保留双方蓝图，两交接保留双方历史，CI自动保留两套测试。阅读默认off测试基线随main更新。旧主资料树main6ded77d2及原7M/23U保持，仅最终追加两交接；其脏业务不纳入本次发布。
- **验证**：合并后231＋181＋24＝436 Python，131 Node，两套Chrome合成完整考试通过；验收器8安全自测及定向Ruff/Black通过。完整精确命令、日志、截图和15项范围审计在 `docs/reviews/exam-integrity-release-20261115/README.md`；27产品SHA和24生产文件manifest已冻结。以下两条为核心回归，其他精确命令同报告。

```sh
PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_review tests.test_mock_exam_review_workflow tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_selection_highlight_contract tests.test_practice_highlight_coordinates tests.test_migrate_mock_exam_review tests.test_classroom_vocabulary tests.test_classroom_vocabulary_learning tests.test_dictation_answers -q
PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_sprint tests.test_ninefen_source tests.test_exam_sprint_routes tests.test_exam_sprint_matching tests.test_ninefen_content tests.test_ninefen_assets tests.test_ninefen_session tests.test_exam_sprint_store tests.test_exam_sprint_import tests.test_exam_sprint_publish tests.test_exam_sprint_weekly tests.test_practice_history -q
node --test tests/test_exam_guard.js tests/test_practice_shell.js tests/test_mock_exam_review_frames.js tests/test_practice_renderers.js tests/test_mock_review_paper.js tests/test_simulation_audio.js tests/test_classroom_vocabulary.js tests/test_task_dictation_preset.js tests/test_classroom_synonym_client.js
```

- **部署前只读事实**：生产154a642f，active/running、单worker/gthread6/5002、实际worker1，tracked clean／113untracked；已有登录及章节GET200、无guard，所选会话状态/时间未变。诚信三表不存在，所有场次默认关闭。用mode=ro/query_only，不import app/config，不执行JS/POST，不输出真实学生身份/token。
- **已commit/push/deploy**：发布HEAD **`878209f4d180ed1a9702b44257044ed394afd731`**。推main前再次fetch确认仍为3d8e7b57，分支[CI 43726849639](https://github.com/KB77GG/studytracker/actions/runs/43726849639)成功后快进main；[main CI 43730767904](https://github.com/KB77GG/studytracker/actions/runs/43730767904)和[Deploy 43730767905](https://github.com/KB77GG/studytracker/actions/runs/43730767905)成功。两CI三测试job均成功，既有advisory lint failure如实保留。部署11-15 23:36 CST完成；结果JSON、精确工作流命令及post命令见报告和production-check-command.txt。
- **生产只读验收**：11-16 08:50 CST `production-after.json` exit0/ok=true。生产HEAD878209f4、tracked clean/113untracked、24文件SHA/3公网资源SHA一致；服务active/running、自11-15 23:36:30启动、NRestarts0，配置及实际单worker、gthread6、127.0.0.1:5002保持。已有模考登录/章节GET200且无guard；选定会话状态及开始/截止/提交时间未变。仅SQLite ro/query_only和无JS/POST的GET，不保存真实token/身份/正文。
- **数据库真实状态/计划差异**：诚信三表部署前不存在、部署后已存在，策略0行，monitor/enforce=0，所有场次仍默认off。标准部署日志出现旧create_plan_table.py的固定建表标记，该脚本原有无范围db.create_all()会创建全部已注册模型；因此早于计划所述首次打开老师面板建表。没有手工运行迁移、打开监考面板、建试考或修改任何防作弊设置；旧表/部署脚本未改。验收过程中表状态与策略汇总不变，证据deployment-schema-source.json。
- **交接/下一步**：本次验收JSON与两交接通过独立`[skip ci]`文档提交同步main和审查分支，不再次部署；最终文档HEAD用Git核对，生产代码仍878209f4。本树收尾后clean，已发布代码和共享证据可跨电脑获取；旧桌面main6ded77d2的7M/23U仅两交接增量、其余脏业务仍仅本机。部署任务已完成并停止；用户自行开面板/建试考/设策略，真实iPad/MacSafari验收仍待。小程序未上传/提审/发布；SEB/托福/第二期不做。

## 2026-11-15 Claude 审查五项修复完成，已合入main到审查分支，未部署

- **工作树／提交**：`/private/tmp/studytracker-exam-integrity-20261114`、`codex/exam-integrity-review`，本轮基线14c64d2e clean；修复9ba382610e90f096388a5cf744d18dd012c88a09，合并HEAD `6066e8a7216a7cacb92c1c2ebcddac9822fd2ec8`，main输入 `cb2610166d7654c81238f53c000e37eafa7e68e1`。只在审查分支合入main，两个交接文档冲突保留双方，其余自动合并；没有合并到main。旧主资料树main6ded77d2的7M/23U和其他任务记录保留，仅结束时同步两交接。
- **完成**：五项复现及BFCache/乱序补发/陈旧响应边界已修复。活动科目章节页600秒计1次600秒；每生普通事件软上限、例行心跳不插事件、关键四类始终保留；SQLite500ms等待无进程事件锁排队，503不伪装off；已知锁定连续故障最多60秒保留且不续期，FIFO补发原事件，面板每生离线时长；急停保7/321阈值及读取。旧表/旧模型/草稿/计时/交卷不改。用户明确改原3.14，已在计划顶部记录优先修订，手册/帮助同步；其他官方核对依据和真机边界沿前节。
- **合并后精确验证**：以下命令实际通过181 Python＋50合入主线Python＋130 Node，非全仓测试。9个Python定向Ruff/Black、JS语法、diff通过。15项范围审计通过，27诚信产品SHA及精确命令在 `docs/reviews/exam-integrity-review-fixes-20261115/README.md`／`scope-audit.json`；原14c64d2证据只作历史。日志已准备随分支提交。

```sh
PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_review tests.test_mock_exam_review_workflow tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_selection_highlight_contract tests.test_practice_highlight_coordinates tests.test_migrate_mock_exam_review -q
PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_classroom_vocabulary tests.test_classroom_vocabulary_learning tests.test_dictation_answers -q
node --test tests/test_exam_guard.js tests/test_practice_shell.js tests/test_mock_exam_review_frames.js tests/test_practice_renderers.js tests/test_mock_review_paper.js tests/test_simulation_audio.js tests/test_classroom_vocabulary.js tests/test_task_dictation_preset.js tests/test_classroom_synonym_client.js
INTEGRITY_EVIDENCE_DIR=/private/tmp/studytracker-exam-integrity-20261114/docs/reviews/exam-integrity-review-fixes-20261115 node docs/reviews/exam-integrity-20261114/browser-check.cjs
INTEGRITY_EVIDENCE_DIR=/private/tmp/studytracker-exam-integrity-20261114/docs/reviews/exam-integrity-review-fixes-20261115 node docs/reviews/exam-integrity-20261114/browser-resilience.cjs
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-integrity-review-fixes-20261115/verify_revision.py
```

- **浏览器**：Chrome157合成临时库，三模式完整考试／off零请求／锁定自动交卷／换机／高亮导航和手机面板通过；离线补发1次约2.156秒；缺三表503，已锁保留约63.443秒后撤罩但继续重试，保留期真实draft可存、其后交卷到成绩；紧急关闭约2.855秒。两套pageerror0，服务已退出。visibility/clipboard为控制事件，不冒充OS真机。
- **发布／下一步**：修复、合并、报告已commit并仅push本分支至 `d306ce5b764d58314388a6ef632bab9e054b210f`；[CI 43668175574](https://github.com/KB77GG/studytracker/actions/runs/43668175574) completed/success，test／account-provisioning／task-planner均成功，现有非阻断lint failure如实记录（不是全仓lint通过）。本节及 `ci-review.json` 以仅文档提交补记，最终HEAD以Git核对，其对应CI也完成后才结束。读取命令 `gh run view 43668175574 --repo KB77GG/studytracker --json databaseId,headSha,headBranch,status,conclusion,url,workflowName,event,createdAt,updatedAt,jobs`。实现和证据已可跨电脑获取，本树收尾后应clean；用户只授权推本审查分支，未push／合并到main，未部署／访问生产服务器和数据库／建表／重启／改外部服务／发通知。合入的主线小程序改动原样保留，本任务未上传／提审／发布。完成CI并追加真实结果后停止等Claude意见，第二期/SEB/托福不做；iPad与MacSafari等真机项仍待验。

## 2026-11-15 雅思诚信模式：专用审查分支同步（禁止部署）

- **授权与当前状态**：用户明确授权把第一期完整实现提交并仅推送 `codex/exam-integrity-review`，等待该分支 CI 后停止、等待 Claude 审查。已从实现分支 `codex/exam-integrity-20261114` 创建指定审查分支，工作树仍为 `/private/tmp/studytracker-exam-integrity-20261114`，基线／创建时 HEAD 为 `ecc06f2393a5f3a0646f36f3a6dceda4902c1c08`。完整实现已 commit 并 push 为 **`c653c3ab120cb76b69535e5f4090c3a23c9b654f`**，远端跟踪分支已建立；[实现提交 CI](https://github.com/KB77GG/studytracker/actions/runs/43657508962) **success**。本节和 `ci-review.json` 随后以仅文档提交同步，最终提交 SHA 用 `git rev-parse HEAD` 核对，对应 CI 用 `gh run list --branch codex/exam-integrity-review` 核对，不把实现 SHA 的结果冒称为其他提交的结果。禁止 push／合并 main、部署或访问生产服务器／数据库，未取得此类授权。
- **范围与脏状态**：本分支相对基线共 55 个文件：全部 27 个产品／测试／CI 文件（10 修改、17 新增）与 28 个文档／验收文件，包含老师手册、两份交接和本任务报告／日志／截图；精确逐文件清单见 `docs/reviews/exam-integrity-20261114/REVIEW_FILES.md`。原计划已在基线提交，本轮不改。暂存前 27 个产品 SHA 全部与通过验收时的 `scope-audit.json` 一致，未再次修改业务代码。报告中的 `implementation-status.txt` 和 `main-worktree-status.txt` 是提交前快照。旧主资料树 `/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原 7 modified／23 untracked 顶层入口保留，其他任务记录不覆盖；本轮只在结束时增量同步该树两交接。共享 `origin/main@cb2610166d7654c81238f53c000e37eafa7e68e1` 未合入，审查分支不承担主线整合或发布。
- **远端 CI 实际结果**：运行 **43657508962**，提交 `c653c3ab120cb76b69535e5f4090c3a23c9b654f`，`test`／`account-provisioning`／`task-planner` 均 success；`lint` 为 failure，工作流既有 `continue-on-error: true`，整体 success 不代表全仓 lint 通过。新守卫和新增诚信 Python 回归步骤已执行成功。证据 `docs/reviews/exam-integrity-20261114/ci-review.json`。读取命令：`gh run view 43657508962 --repo KB77GG/studytracker --json databaseId,headSha,headBranch,status,conclusion,url,workflowName,event,createdAt,updatedAt,jobs`。后续文档提交也等待 CI 后才结束。
- **验证证据**：以下命令在本工作树实际运行并通过，Python **158/158**、Node **86/86**；本次提交准备复核文件 SHA 未变化，不把既有日志伪称为本轮重跑。日志／浏览器 JSON／截图随分支提交。9 个新增 Python 文件定向 Ruff／Black、JS 语法、范围审计、diff-check 通过，完整命令见报告 README；未跑全仓测试或全仓 lint。浏览器为本机 Chrome 157.0.8103.78＋临时合成 SQLite，三模式完整流程、锁定自动交卷、教师解锁、2.829 秒紧急关闭、两设备换机、缺三表后 3.795 秒放行且保存／交卷成功、高亮坐标及手机按钮命中通过。

```sh
PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_review tests.test_mock_exam_review_workflow tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_selection_highlight_contract tests.test_practice_highlight_coordinates tests.test_migrate_mock_exam_review -q
node --test tests/test_exam_guard.js tests/test_practice_shell.js tests/test_mock_exam_review_frames.js tests/test_practice_renderers.js tests/test_mock_review_paper.js tests/test_simulation_audio.js
node docs/reviews/exam-integrity-20261114/browser-check.cjs
node docs/reviews/exam-integrity-20261114/browser-resilience.cjs
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-integrity-20261114/verify_scope.py
git diff --check
```

- **【需核对】已核对的官方依据（2026-11-14）**：[Apple 引导式访问](https://support.apple.com/zh-cn/111795)确认设置入口、三击启动和锁定单 App；当前官方选项未列“关闭词典查询”，已删除此断言，Safari 内标签限制仍待真机。[WebKit Safari 16.4](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/)确认 Screen Wake Lock 支持，代码按能力检测且失败静默，不保证一定防息屏。[SEB Config Key](https://safeexambrowser.org/developer/seb-config-key.html)说明现代 WKWebView 需 JavaScript API，不能仅靠 UA／请求头声称强校验；[SEB iOS 手册](https://safeexambrowser.org/ios/ios_usermanual_en.html)说明配置分发与锁定机制。以上是文档核对，不是设备／配置验收。
- **与计划的具体差异及理由**：①普通心跳由 20 秒改 15 秒，配合 4 秒超时给“20 秒撤罩”留余量；遮罩状态仍 5 秒轮询。②monitor 显示规则卡但不禁 Start，只有 enforce 要求确认，符合仅记录不阻碍。③分屏只记录，不遮罩，因真机行为未核验且计划允许保守处理。④听力连 blur／设备冲突也只提示，避免遮住不可重播音频。⑤仅在三张新表补充乱序区间、解锁基准与尝试／实际阻断字段，保留精确计次和风险语义；未改旧表或旧模型。⑥状态 GET 的设备 ID 放 `X-Exam-Integrity-Device` 请求头，防止原值出现在 URL 日志。⑦新增纯规则模块、帮助模板和对抗／真实 app 测试以拆分职责；不改 app.py。⑧模考基线无笔记编辑器，笔记验收记 N/A；其他高亮／导航已验。⑨SEB 打开按钮、配置、require_seb、通用入口和强校验留在计划单独阶段，第一期只有真实下载链接与说明。⑩手册明确断网或未同步输入不能保证已保存，不建议听力直接刷新；遮罩既定提示不作为服务器保存回执。
- **仍未做／只限本机的边界**：iPad Safari、Mac Safari、真实切 App／通知／息屏／分屏／侧拉／台前调度／系统剪贴板、真实学生试考、微信 web-view、线上负载均未验。浏览器 visibility／ClipboardEvent 部分由控制事件注入，不替代 OS 真机验收。SEB 配置与系统锁定未安装验收；第二期异常分析、抽查单和托福都未实施。
- **部署与下一步**：本轮未访问生产服务器／数据库，未在生产建表、重启服务或改变外部设置；小程序未改、未上传／提审／发布。核对现有 deploy.yml 仅监听 main，而 CI 监听全部分支；只推审查分支不会触发该部署工作流。完整实现、计划、手册与证据现已可从远端审查分支获取；本树文档收尾提交完成后应 clean，最终 SHA／CI 以 Git 和工作流为准。完成最终文档提交 CI 后停止，下一位在该分支按计划和报告独立审查，不继续第二期、不自行合 main。只有用户日后另行明确授权并确认无正在进行模考，才讨论主线整合与部署；当前禁止执行。

## 2026-11-15 雅思模考诚信模式第一期：隔离实现与本机验收完成，未发布

- **工作树与基线**：实施树 `/private/tmp/studytracker-exam-integrity-20261114`，`codex/exam-integrity-20261114@ecc06f2393a5f3a0646f36f3a6dceda4902c1c08`，从计划分支新建时 clean。计划已在该基线提交；本轮 27 个产品／测试／CI 文件（10 修改、17 新增）以及老师手册、报告、两交接全部未提交。精确路径、用途和 SHA 在该树 `docs/reviews/exam-integrity-20261114/README.md`、`scope-audit.json`、`implementation-status.txt`。新代码仅在实施树，不在旧桌面 main。
- **主资料树／并行状态**：`/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原 7 modified／23 untracked 顶层入口保留（完整路径在报告 `main-worktree-status.txt`）；本任务仅增量更新该树两交接。收尾观察共享 `origin/main@cb2610166d7654c81238f53c000e37eafa7e68e1`，已有并行课堂同义替换 `2e82331a`，未合入本实施树，不能从旧主树直接发布；这不是本任务的生产部署核验。其他 worktree 未由本任务修改。
- **完成内容**：雅思网页三档诚信策略、可见性计次／解锁再锁、听力仅警告、设备绑定与换机、豁免／紧急关闭、复制粘贴规则、水印／规则确认／可选常亮，手机教师监考、时间线和成绩诚信摘要；`/exam/guide`、`/exam/integrity-help` 和 `docs/EXAM_INTEGRITY_RUNBOOK.md`。只新增三表，无旧表 ALTER／旧模型关系改动；学生无DDL、独立数据库连接失败放行；`app.py` 和原保存／交卷／计时逻辑未改。正常15秒心跳＋4秒超时、遮罩5秒轮询；设备ID只通过POST正文或GET请求头，URL不带原ID；数据库仅hash。
- **精确验证**（cwd实施树）：`PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_review tests.test_mock_exam_review_workflow tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_selection_highlight_contract tests.test_practice_highlight_coordinates tests.test_migrate_mock_exam_review -q` → **158/158**；`node --test tests/test_exam_guard.js tests/test_practice_shell.js tests/test_mock_exam_review_frames.js tests/test_practice_renderers.js tests/test_mock_review_paper.js tests/test_simulation_audio.js` → **86/86**。9新Python定向Ruff/Black、JS语法、diff通过；全仓lint未跑，原api/__init__.py I001保留。真实app缺表／锁定／自动判分／默认off四模板字节不变均有测试；旧模型AST及10关键文件逐字节基线一致。
- **浏览器证据**：`node docs/reviews/exam-integrity-20261114/browser-check.cjs` 和 `node docs/reviews/exam-integrity-20261114/browser-resilience.cjs` 最终成功，Chrome157.0.8103.78、loopback临时合成DB。三模式全旅程／off零诚信请求／锁定自动交卷／教师解锁／紧急关闭2.829秒／390px手机按钮无遮挡／两context换机／删除新三表后3.795秒放行且草稿及交卷成功／原生鼠标高亮和题号点击。JSON及最终截图在报告目录；两个CLI验收服务退出，临时5097服务已停。visibility与剪贴板部分用控制事件，不能视为OS切App或系统剪贴板真机证明。笔记基线模考页无控件，标不适用。
- **已关闭的复核问题**：迟到visible误闭合新区间重复计次；monitor／豁免粘贴误高风险；正常学生点解锁降阈值；旧设备reset后抢回绑定；紧急关闭超时余量；手机侧栏遮挡。独立反例和浏览器复验已覆盖。
- **发布／外部事实**：本轮**未commit、未push任何分支、未合并main、未部署**；生产诚信表未由本轮创建，无生产查询写入／重启／外部设置或通知操作。小程序未改、未上传／提审／发布；这项网页功能不需重发小程序。代码和报告仅本机可见；同Mac换账号可读，其他电脑尚取不到本轮实现。11月15日模考不因本任务发布新版本。
- **未验证／下一步**：本机实施无未解决阻断；iPad Safari、Mac Safari、真实学生、通知／息屏／分屏侧拉／系统剪贴板／微信web-view与线上负载未验。分屏仅记录，monitor不禁Start；SEB配置／打开考试入口／require_seb强校验、第二期异常分析、托福都未做。用户尚未说“可以部署”；先保留候选并按手册准备试考，获得明确发布许可且确认无正在进行模考后才fetch整合main漂移、复跑受影响检查和发布。上线仍默认off，内部与真机验收后第一场真实考试monitor，再决定enforce。具体命令、官方资料修正和设备清单见报告／手册。

## 2026-11-14 模考防作弊：仅完成计划，未写代码、未部署

- 用户要求防止学生模考时离开页面查题或用 AI。已确认的决定：学生主要用 iPad / MacBook Air；后果阶梯为第 1 次警告、累计 3 次或 60 秒锁定等老师解锁、不作废；先做第一期（系统内置检测），第二期（异常标记加抽查）紧跟，第三期为 Safe Exam Browser / 引导式访问。
- 完整实施计划在 `docs/EXAM_INTEGRITY_PLAN.md`，由用户转交 Codex 实施。本轮只读代码、只新增该计划文件并更新两份交接，业务代码、模板、数据库、生产环境均未改动。
- **硬约束：用户 2026-11-15 要用现有模考，用户明确授权前禁止 push `main`。** 新功能默认关闭、只新增表、故障放行、锁定不拦交卷、听力不锁定，详见计划第 1 节。
- 当前状态：计划文件和本条交接在云端会话分支 `claude/dazzling-johnson-a16p7t` 的工作区，基线 `main@75ff855`；是否已 commit / push 以该分支 git 记录为准，未 push 前其他机器不可见。
- 下一步：Codex 按计划在隔离 worktree 实施第一期；计划中标 **【需核对】** 的 iPad 事件行为、Wake Lock 支持、SEB 配置与校验方式须先查真机或官方文档。托福模考（`/toefl/mock`）不在第一期范围。

## 2026-11-15 九分学长考前冲刺已上线，每周一06:00自动更新已启用

- 发布树 `/private/tmp/studytracker-exam-sprint-20261115`，分支 `codex/exam-sprint-weekly-20261115`，基线cb261016，业务HEAD **`154a642fabc017557b92abbefd022dc112a383a5`**。48个业务/数据种子/测试/配置文件已commit并push功能分支与main，后端已部署。验收报告、runbook和两交接随后单独以 `[skip ci]` 文档提交同步；最终文档HEAD以Git为准，不会因此重复部署。该树剩余修改仅本任务文档，提交后应clean；运行数据整体Git忽略。
- 旧主资料树 `/Users/zhouxin/Desktop/studytracker` 保持 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，原7 modified/23 untracked顶层入口保留。本任务只更新该树两交接，未pull/切分支/覆盖5个既有业务改动。原modified为design-qa.md、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html及两交接；完整untracked清单见报告source-state.json。旧main不是发布源；其他原脏改动仍仅本机。
- 用户明确选择“发布并启用每周更新”，授权commit/push/deploy及本机launchd。此前已授权周一北京时间06:00、每周新增/改版且缺官方答案题必要时空白交卷、会话仅本机受限长期保存。累计124份官方答案已取得，另16条听力严格复用；不重复空交已处理版本，不确定POST结果先对账。来源账号已产生授权练习记录，不能声称对源只读；会话/原始复盘/checkpoint不进Git或服务器。
- 线上入口 https://studytracker.xin/practice/sprint/reading 与 https://studytracker.xin/practice/sprint/listening ，四个原听阅目录已加入口。140篇均完整可练（阅读60、听力80；124原生＋16旧映射），支持真实题面、媒体、官方答案与原判分/学习记录路径。95来源媒体（80 MP3、14 PNG、1 JPEG）763206054 bytes已上传，公开发布器只传343个白名单文件及快照，服务器重新验证后原子激活。快照SHA `0eb2ca7f78e1405df312625f4e814100d73555b9bcb76b110657ccd5a42214fc`。失败保旧，不上半份新榜。
- 本机最终验证（cwd发布树）：`PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B docs/reviews/exam-sprint-20261115/verify_local.py` →196 Python及16旧映射真实访客路径通过；同解释器`-B docs/reviews/exam-sprint-20261115/verify_imported.py` →140 GET/140匿名POST、1600/1600判对、95媒体HEAD、828占位、1440长ID，内存学生/任务/提交数量不变；`node --test tests/test_practice_shell.js` 7通过；同Python`-B -m unittest tests.test_practice_history -q` 9通过。全部音频完整解码/图片尺寸通过，新增Python3.10语法及目标Ruff/Black通过。分支CI43710428721、main CI43711098532 overall success，test/account-provisioning/task-planner三组成功；存量advisory lint failure，不能说全仓lint通过。Deploy43711098583 success。
- 生产验收：`ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - --expected-head 154a642fabc017557b92abbefd022dc112a383a5' < docs/reviews/exam-sprint-20261115/verify_release.py > docs/reviews/exam-sprint-20261115/production-acceptance.json` exit0，20:17 CST回读业务HEAD154a642f、tracked clean、active/running、NRestarts0，自19:54:10启动；5002/单worker/gthread6与实际worker1。140 GET、80音频+15图HEAD均200；匿名阅读13/13、听力10/10、synced=false。公网两入口200，音频Range206/1024bytes、图片200。验收不import app/config/DB、不读学生资料或写学生记录；原部署链幂等迁移照常，未人工改业务库。网页前后端已发布，小程序本轮无上传/提审/发布。
- 本机定时已实际安装：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -B scripts/install_exam_sprint_launchd.py --source-root /private/tmp/studytracker-exam-sprint-20261115 --state-source /private/tmp/studytracker-exam-sprint-20261115/instance/exam_sprint --legacy-assets-root /Users/zhouxin/Desktop/studytracker --python /Users/zhouxin/Desktop/studytracker/.venv/bin/python --install --initial-publish-confirmed` exit0。稳定runtime `/Users/zhouxin/Library/Application Support/StudyTrackerExamSprint`，label `com.sagepath.studytracker-exam-sprint`，13份运行代码SHA与发布版相同，所需16旧JSON/音频已独立复制；不从/tmp长期运行。源private700/session600，session未上传。每周一06:00 Asia/Shanghai，1800秒补查；已加载并首次运行exit0，日志already_published，本周2026-11-09已标成功且attempts空，首次没有重复交卷。下次 **2026-11-16 06:00 +08:00**。`ssh -o BatchMode=yes -o IdentityAgent=none -o ConnectTimeout=10 root@47.110.45.193 true` exit0，不依赖交互SSH agent。无需服务器systemd定时，禁止另开重复任务。
- 证据目录 `docs/reviews/exam-sprint-20261115/`：production-acceptance.json、schedule-acceptance.json、release-summary.json、local/imported-acceptance.json、source-state.json及可复现脚本；用法 `docs/EXAM_SPRINT_RUNBOOK.md`。源码/报告同步远端后可跨电脑取得；登录会话、原始采集缓存、Mac定时实际安装仅在本机，公开题库媒体已在生产。部署和启用无剩余阻塞。下一位无需重发同版本；可用 `launchctl print gui/$(id -u)/com.sagepath.studytracker-exam-sprint` 与runtime/logs回看定时，观察首次真实新周更新；如会话过期须用户正常重新登录后在本机更新会话，失败期间线上保留上期。
- 验证边界：Mac需登录、开机联网，睡眠后唤醒补跑；未来新周的真实源采集尚未发生，不把首次跳过已发布周当成新一周已验。本机浏览器阅读13/13与原图已验，后续锁屏导致完整榜单刷新/移动端视觉未补验；HTTP/判分全量验收已完成。隔离内存预览5096已停止；未改用户其他浏览器页。

## 2026-11-14 课堂同义替换扩展已部署；小程序复习提交修复待发包

- 延续本会话用户对课堂录入功能“部署吧”的授权，本轮追加“单词｜=｜同义替换，可能有词组”。实现/发布树 `/private/tmp/studytracker-classroom-vocabulary-20261114`，分支 `codex/classroom-vocabulary-20261114`，基线75ff855d，业务HEAD **`2e82331a9960b5ce09f2636daca1e36f428a2058`**；13个产品/测试/CI文件已commit/push功能分支与main并部署。发布前两次fetch确认没有并行main漂移，不合入无关代码。报告在 `docs/reviews/classroom-synonyms-20261114/`，报告及两交接随后以独立skip-ci文档提交同步，精确最终文档HEAD以Git为准。
- 原入口 https://studytracker.xin/materials/classroom-vocabulary 已支持逐行 `=` / `＝` 自动识别、双侧完整词组、混合普通词性/中文行、TSV/CSV/XLSX、表头/规范化提示/重复自等及空值校验。typed VocabularySense保存关系，同事务/重试校验、坏元数据拒绝出题；无schema、AI/TTS批量生成或真实Task创建。默认reading给左侧、回忆右侧完整表达；复用旧context_fill显示、仍归meaning_recall，英文整体判分，不接受片段/粘连，大小写多空格宽容；不混入中文干扰项或生成伪语境/音频题。
- 验证cwd发布树：`TZ=UTC PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_classroom_vocabulary tests.test_classroom_vocabulary_learning tests.test_dictation_answers tests.test_vocabulary_mastery tests.test_vocabulary_group_learning tests.test_vocabulary_group_learning_api tests.test_vocabulary_autonomous_review tests.test_dictation_review -q` **185通过**；`node --test tests/test_classroom_vocabulary.js tests/test_task_dictation_preset.js tests/test_classroom_synonym_client.js` **28通过**；旧拼写队列守卫、4文件Ruff/Black、7文件Python3.10 AST/diff通过。详细命令/初始时区夹具失败原因见README，不累加agent重复运行、不声称全仓测试/lint全绿。
- 真实内存API混排导入→熟悉→错首答→正确重试→75%结算→next_due复习→错词组订正→仍75%结算通过，任务首分保留。Node执行真实学习/复习页与request封装。浏览器混排预览/保存/词书reading预选通过，未填学生/提交Task；最初内存夹具并发登录/CSRF问题刷新后恢复，申诉stub缺失404如实记录；不冒称零控制台错误。5099服务和测试页均已关闭。真实生产教师导入、微信真机、浏览器xlsx选择器未验。
- [分支CI43608808499](https://github.com/KB77GG/studytracker/actions/runs/43608808499)、[main CI43609063955](https://github.com/KB77GG/studytracker/actions/runs/43609063955) overall success，test/account-provisioning/task-planner通过，旧advisory lint仍failure。[Deploy43609064011](https://github.com/KB77GG/studytracker/actions/runs/43609064011) success。生产只读验收 **2e82331a**、tracked clean、113untracked保持；**23:14:39 CST**起active/running、NRestarts0，5002/worker1/gthread6不变；9运行文件SHA一致、入口302/login200、公网JS200且SHA一致、warning0。检查时间23:22:59 CST，`production-acceptance.json` ok=true。只读文件/systemd/匿名HTTP，无app/config import、学生表读取或人工生产业务库/外部配置写入；部署链原有幂等迁移照常。
- **小程序发布边界**：源码另修复 `miniprogram/pages/student/vocabulary-review/index.js` 唯一1行未定义attempt_id，改成`attempt_id: attemptId`；真实页面行为测试修复前5过2败、后7过。代码已commit/push，但**未上传/提审/发布微信包**，不能承诺此客户端修复已在真机生效；当前线上包未知。后台同义替换题显示本身复用已存在的自由输入分支。下一位从包含2e82331a的最新实现树miniprogram发包并真机验证首次学习与到期复习，保留其他任务待发前端；不要从旧桌面main上传。
- 主资料树 `/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`；原7modified/23untracked入口保留，本轮仅增量更新两交接，5个既有业务文件SHA一致，无pull/reset/覆盖。其他worktree未改。13产品文件全部远端可得；本报告/交接随文档提交同步后亦可跨机。旧主树其他脏文件与最后本机回读注记仍仅Mac。后端无剩余发布阻塞；不要再部署同一业务版本或改写历史学生成绩。

## 2026-11-14 课堂生词后台录入已部署

- 用户明确“部署吧”。业务提交 `ca54816c54c4442e0c2ac8a8bf591fbf0d001a7f`，先合入并行已发布小班任务 `63fa27f9` 得 `ac7e1431`（CI两处冲突保留双方步骤），再保留其文档 `7e203341` 得最终发布HEAD **`21fcd7d4d41025aa6741fe59fab91f00a73dbfce`**。已commit并原子push任务分支 `codex/classroom-vocabulary-20261114` 与main，后端上线成功；没有覆盖小班业务/小程序改动。
- 实现树 `/private/tmp/studytracker-classroom-vocabulary-20261114`，当前业务HEAD21fcd7d4。相对上线前主线7e203341仅16个业务/测试/CI文件；清单 `docs/reviews/classroom-vocabulary-20261114/release-scope.json`。报告及两交接随后独立 `[skip ci]` 提交同步，最终文档HEAD以git为准；完成后该树应clean。旧主资料树 `/Users/zhouxin/Desktop/studytracker` 仍main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，原7modified/23untracked入口保留，本轮只增量更新两交接，其余并行/写作记录未覆盖。旧桌面main不是发布源。
- 入口 **https://studytracker.xin/materials/classroom-vocabulary**，也可从后台材料库“录入课堂生词”进入。Excel/WPS三列粘贴或xlsx首表上传→预览→保存→选择学生布置，默认reading，保存本身不自动发任务/微信消息。保序、词性、短语、多义/重复校验、原子保存/重试复用、权限与CSRF均沿验收版本；没有schema新增、AI/TTS批处理或真实学生资料写入。
- 发布前复跑33Python+19Node及旧拼写队列通过；合并小班后 **99Python+39Node**通过。原168Python/19Node为前轮全面相关回归，不重复累加。独立SHA审计14课堂非共享文件未变、小班10非共享文件保持、两蓝图与两组CI步骤完整；最终12运行文件manifest冻结一致。精确命令见报告README。Python3.10语法、目标Ruff/Black及diff通过，未跑全仓测试。
- CI：原分支43586536996、合并43587031580、最终分支43587357100、[main43587357663](https://github.com/KB77GG/studytracker/actions/runs/43587357663)均success，test/account-provisioning/task-planner三组通过；存量advisory lint仍failure，不冒称全仓lint通过。[Deploy43587357675](https://github.com/KB77GG/studytracker/actions/runs/43587357675) success（37秒）。证据 `ci-release.json`。
- 生产只读验收：`/root/apps/studytracker` **21fcd7d4**、tracked clean、113untracked计数保持；**2026-11-14 18:53:33 CST**起active/running、NRestarts0，5002/单worker/gthread6不变。12运行文件SHA全一致，公网3个新增CSS/JS均200且SHA相同；新入口/材料库未登录302到正确login next，login200，重启后warning以上0。核验UTC10:56:49（北京18:56:49），`production-acceptance.json` ok=true；执行器 `verify_release.py` 只读文件/systemd/匿名HTTP，不import app/config、不读学生表。
- 本轮网页前后端已发布，代码和提交报告可跨电脑从远端获取；主资料树其他脏代码和仅本机同步确认仍只在Mac。无人工生产业务DB写入、成绩重算或外部设置变更；本功能小程序代码未新增变化，未上传/提审/发布。并行小班小程序仍由其任务单独发包，本任务不声称已发布小班前端。
- 未验证/下一步：真实教师生产导入提交、微信真机背词和真实到期复习仍待使用；已由内存真实API集成验证导入→学习→结算→到期词义复习，本轮线上验收不创建测试词书/Task。无需为课堂词表重发小程序包；老师刷新后台即可使用。如反馈问题按词表/行号排查，保留原首次成绩，不重复部署或重算。

## 2026-11-14 课堂生词三列后台录入：本地实现阶段记录（发布状态见上）

- 用户明确“还是在后台录入”。实现树 `/private/tmp/studytracker-classroom-vocabulary-20261114`、分支 `codex/classroom-vocabulary-20261114`，开工clean、基线/HEAD `44f3bccdc9d4cb978c6df4b4c9ab7a5b2baa1211`（fetch origin main成功，未pull主树）。现有6个业务/CI文件修改、10个新代码/测试文件及报告目录、两交接均未提交；完整清单和验收见该树 `docs/reviews/classroom-vocabulary-20261114/README.md`，Git快照见 `source-state.json`。
- 主资料树 `/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`、behind113，开工原7 modified/23 untracked顶层入口保留。本轮该树只改两交接；原 `design-qa.md`、`static/style.css`、`templates/listening/index.html`、`templates/listening/test_practice.html`、`templates/login.html` 和既有未跟踪资料均未触碰。其他worktree未改，切勿认为旧main已有本功能。
- 后台材料库新增“录入课堂生词”：三列粘贴或xlsx首表→预览校验→保存→进入既有任务面板预选词书/阅读目标。保序/短语/多义、规范词性提示、空行/重复/格式错误处理、1,200词上限、教师/助教/admin权限、CSRF、原子保存和重试复用均实现；保存本身不建任务或发微信消息。原词库发布死链已接真实 `/tasks?preset_dictation_book=ID`。
- 复用Book/Word，无schema、无模型生成或全书TTS预热；词性保存在translation前缀，学生熟悉卡正常显示。共享中文判分补齐常见词性与复合前缀，单字中文正确。缺例句沿原规则跳过语境，可正常完成词义学习及复习；不声称生成语境训练。幂等并发锁依现有生产单worker，多进程唯一性未承诺。
- 主审精确验证（cwd实现树）：`PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_classroom_vocabulary tests.test_classroom_vocabulary_learning tests.test_dictation_answers -q`→33；同命令模块替换为 `tests.test_vocabulary_mastery tests.test_vocabulary_group_learning tests.test_vocabulary_group_learning_api tests.test_vocabulary_autonomous_review tests.test_dictation_review`→135；`node --test tests/test_classroom_vocabulary.js tests/test_task_dictation_preset.js`→19。合计168Python+19Node，Ruff/Black/6文件Python3.10 AST/两JS语法/diff检查通过。新用例已接CI，未运行远端CI，未跑全仓。
- 真实浏览器用回环5099内存合成教师库，录入/三列预览/保存/跳转/词书和reading预选/展开布置面板通过，学生栏空且未提交Task；截图/范围见报告。测试内真实学生API走熟悉→裸中文首答→100%结算→next_due复习通过。真实老师POST、浏览器文件选择器和微信真机未验；夹具分页类型错误已修，申诉接口夹具未提供，不冒称整页零错误。预览服务已停、测试页已关。
- **本轮仅本机可见，未commit/push/merge/deploy**。无生产访问、真实数据库/外部服务配置写入，后端未部署，小程序未改/未上传/提审/发布。两树的 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 均已记录。下一位先核Git及实现树报告；发布须用户明确授权，不能从旧桌面main发布；获准后上线后台并以授权账号做真机词汇验收。

## 2026-11-14 小班作业后端已部署，源码已推送；小程序尚未发布

- 用户明确“要的，你部署吧”，授权提交/push及后端部署。发布树 `/private/tmp/studytracker-small-class-homework-20261114`、`codex/small-class-homework-20261114`，从44f3bccd基线提交12个产品/测试/CI文件为 **63fa27f9cefc974ab15c76c90f96e8e1ee0468a7**，已推任务分支和main。发布前fetch确认main无漂移，未合入他任务代码。3个报告/验收文件与两交接以独立 `[skip ci]` 文档提交同步，文档HEAD以Git为准，收尾发布树应clean。修复已可从远端获取，不再仅本机。
- [分支CI43586388378](https://github.com/KB77GG/studytracker/actions/runs/43586388378)、[主线CI43586564442](https://github.com/KB77GG/studytracker/actions/runs/43586564442) overall success；test/account-provisioning/task-planner三job通过，旧advisory lint仍failure，不宣称全仓lint通过。本轮产品未新增修改，不重复已通过的100Python+22Node全套；新增验收脚本Ruff/Black通过，发布范围/隐私/import接线由独立agent只读审计通过。
- [Deploy43586564446](https://github.com/KB77GG/studytracker/actions/runs/43586564446) success。生产 `/root/apps/studytracker` **63fa27f9**，tracked clean/17 untracked顶层入口；2026-11-14 **18:43:19 CST**起active/running，PID737900、NRestarts0。worker1/gthread/threads6/5002未改，worker子进程1个，验收时启动后warning以上0条。9个运行文件/配置SHA与发布树全一致；内网与公网各登录200、名单GET401及group GET401，均返回预期鉴权，不冒用登录、不创建测试作业。
- 精确验收（cwd发布树）：`ssh root@47.110.45.193 'cd /root/apps/studytracker && .venv/bin/python - 63fa27f9cefc974ab15c76c90f96e8e1ee0468a7' < docs/reviews/small-class-homework-20261114/verify_release.py > docs/reviews/small-class-homework-20261114/release-audit.json`；主审本机逐文件SHA对比9/9。脚本不import app/config、不读学生库，只读Git/文件/systemd/匿名HTTP。另`gh run view 43586564442 --json databaseId,headSha,status,conclusion,jobs`及部署run43586564446同命令确认success。SSH一次沙箱拒绝后按批准流程成功复跑。完整证据/边界在该目录README与release-audit.json。
- 部署流水线执行其既有依赖安装/幂等迁移/服务重启，本功能无新增schema迁移。没有人工写生产个人档案/排课名单/Task/成绩、发送真实通知或改变外部配置。**后端已部署，小程序源码已commit/push，但小程序未上传/提审/发布，不能说三人真机已收到。** 真实个案仍需核实补齐独立个人档案，并保存完整排课名单；本轮没有造账号或代布置。
- 主资料树 `/Users/zhouxin/Desktop/studytracker` 仍旧main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，本轮只追加两交接，原7 modified/23 untracked入口保留（精确清单见该主资料树本日只读诊断条）；没有pull/切分支，其他5个modified产品文件和未跟踪资料未覆盖，仍仅本机。只读基线树 `/private/tmp/studytracker-review-highlights-20261111` 仍44f3bccd/clean，其他实施/写作树未改。
- 下一位先核Git及上述报告；后端无发布阻塞，不需重复部署。微信开发者工具须使用本发布树 `miniprogram/` 或包含本提交的最新检出，完成上传/提审/发布后做真机验收。旧微信包尚无小班名单页，合并姓名提交会被后端409保护拦截。生产学生资料修改和真实布置另循明确授权，不从旧桌面main发版。

## 2026-11-14 小班作业逐人分发已修复，100 Python + 22 Node通过（仅本机）

- **授权/工作树**：用户“赶紧修改吧”授权实施。新实现树 `/private/tmp/studytracker-small-class-homework-20261114`、`codex/small-class-homework-20261114@44f3bccdc9d4cb978c6df4b4c9ab7a5b2baa1211`，成功fetch origin main后新建；原先clean，现6既有产品/CI文件、6新增产品/测试文件、报告及两交接未提交，精确清单见该树 `docs/reviews/small-class-homework-20261114/README.md`。代码只在新树，不在旧桌面main。
- **实现**：可信教师课表→完整个人名单预览与签名确认→发布前实时重验→单事务为每人每篇创建独立Task/token/完成状态。缺档案、同名、成员变化一律整批阻止，不能漏发后声称成功。支持原生排课成员数组及旧斜杠名单，不把合并排课ID绑定个人、不自动造档案。既有Task幂等键+审计回执及SQLite writer lock防重复，网络失败跨页同账号重试复用key，重复不再发提醒。逐人作业与微信提醒分别反馈，成绩/历史错题/单人改删保留；quick科目与所属学生双校验，admin可核指定老师课表，普通老师权限不扩大。旧单人入口合并名单409防误发首人。无schema新增；新逻辑独立蓝图/service/helper，巨型api/miniprogram仅import+两行委托。
- **主资料树/他任务**：`/Users/zhouxin/Desktop/studytracker` 仍 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`、behind113、原7 modified/23 untracked顶层入口保留；完整既有清单见主资料树 `/Users/zhouxin/Desktop/studytracker/docs/CODEX_HANDOFF.md` 本日只读诊断条。本轮主树仅两交接新增，不覆盖5个既有产品文件或未跟踪资料。只读基线树 `/private/tmp/studytracker-review-highlights-20261111`、`codex/review-highlights-20261111@44f3bccd` 保持clean；其他并行实施/写作树未修改。
- **验证**（cwd新实现树）：`PYTHONWARNINGS=ignore /Users/zhouxin/Desktop/studytracker/.venv/bin/python -B -m unittest tests.test_teacher_homework_recipients tests.test_teacher_group_homework tests.test_teacher_practice_access tests.test_miniprogram_teacher_intensive tests.test_miniprogram_teacher_jijing tests.test_miniprogram_task_visibility -q` → **100/100**（28名单/34API/38相邻）；`node --test tests/test_teacher_group_homework.js tests/test_teacher_intensive_shortcut.js tests/test_teacher_jijing_options.js` → **22/22**。新增4Python文件Ruff/Black、6文件Python3.10 AST、两JS语法、微信wcc/wcsc实际编译、diff检查均通过，精确命令见报告。合成内存DB、外部课表/通知mock；状态和成绩夹具预置，不冒称真机微信/完整真实学习提交。跨学生quick token、缺人、旧首人误发、非法数值500、通知失败、保存中冲突回滚等反例均覆盖；远端CI未运行。
- **外部/发布**：本轮额外SSH仅只读核排课源码字段；真实数据库/名单/个人档案/Task/通知/配置均无写入，无重启。生产最后只读核对 `/root/apps/studytracker@fb5b2747f4428ee5383b763c3cceb0e9f72178a3`、tracked clean；本轮未部署后端。**全部新增成果仅本机，未commit/push/merge/deploy，小程序未上传/提审/发布。** 另一账号同Mac可读新树，另一机器尚不可获取本轮成果。
- **下一步/限制**：获明确发布授权后核最新main漂移、从实现树整合提交推送并验证后端，再由微信开发者工具上传/提审/发布。真实个案需另行核实/补齐个人档案及保存三人排课名单，不能只改显示名，也不自动造账号。暂未做真机，微信提醒依绑定/订阅；大批同步提醒可能先超时，重试能确认保存但不补发通知；小班隐藏旧单人加布精听按钮，正常精听群发可用。未发现剩余阻断性代码缺陷，不从旧桌面main发布。

## 2026-11-11 刷题/模考原题高亮与解析同页复盘已部署

- 用户明确要求“修好就部署”，并确认不要另加原卷按钮。最终两个既有学生模考复盘入口直接展示听力/阅读原题、高亮、学生答案、对错和题下解析；保留写作与教师反馈及可逆的“只看错题”。普通刷题提交/刷新复盘亦保留原高亮。早期新增“查看原卷”按钮的草案已替换，不是当前行为。
- 实施树 `/private/tmp/studytracker-review-highlights-20261111`，分支 `codex/review-highlights-20261111`，基线 **a673a613786a397b855c2feff9c74ddca5e6f2ff**，业务HEAD **fb5b2747f4428ee5383b763c3cceb0e9f72178a3** 已commit/push任务分支与main并部署。29个业务/测试/CI文件已提交；报告目录 `docs/reviews/review-highlights-20261111/` 与两交接随后独立 `[skip ci]` 提交同步，最终文档HEAD以git log为准，提交后实施树应clean，生产保持业务HEAD。修复源码及已提交报告不再仅本机，其他电脑可从远端取得。
- 旧资料树 `/Users/zhouxin/Desktop/studytracker` 仍 **main@6ded77d24586327ad94e151e172ae4811b4a2eed**，开工behind111；原7 modified（design-qa.md、两交接、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html）/23 untracked顶层入口完整保留，精确旧脏路径在报告source-state.json。本轮该树仅更新两交接，未pull/切分支/改业务；旧树不含修复，不可从它发布，其他未提交业务仍仅本机。其他既有worktree未改。
- 根因：解析卡外围缩进/动态答案工具改变高亮源文本坐标；模考总复盘未还原原题DOM与原session标记路径。现trim卡片并整体排除动态答案工具，原题使用同源自动高度工作区直接展开，保持144套原坐标。保存答案/成绩直接复用，不新增判分；只读页不保存草稿/编辑高亮/初始化导航shell，不增加子页history。整场与科目均交卷才开放；token/subject/payload校验、no-store/no-referrer保留。父子消息核对origin+window，筛选可逆、混合共享题干保留，高度有界；原阅读题型推断差异、缺timer节点和复盘返回自身一并修复。
- 验证：主回归 **83 Python +342 Node**通过；最后补解析实际显示题号后renderer **30/30**和全144套坐标 **4/4**另验通过，不把新增一条混计前轮342。144套（72听/72读）普通→复盘、模拟→原题复盘源文本逐字一致。定向Ruff、JS语法、Python3.10 AST、dictation smoke与diff检查通过。完整精确命令/日志/脚本见报告README；主命令为 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -W ignore::DeprecationWarning -W ignore::ResourceWarning -m unittest tests.test_practice_highlight_coordinates tests.test_selection_highlight_contract tests.test_ielts_exam_payload tests.test_mock_exam_student_review tests.test_mock_exam_template_isolation tests.test_mock_exam_review_workflow tests.test_practice_history tests.test_question_type_practice_contract tests.test_question_type_review tests.test_mock_exam_runtime -q` 及 `node --test tests/*.js`。
- 真Chrome合成内存库：C18T1原考试页标注→既有总复盘无需按钮直接恢复，两科正确/错误作答与解析默认可见；只看错题切换、换部分/刷新、两个学生入口、返回成绩及history数量通过。1440/390px无横向溢出/内嵌纵向裁切，四张截图目视确认；页面异常和作答/草稿提交请求均0。测试只用合成学生/已交卷状态，预览缺真实音频不验播放。5097预览及浏览器已关闭。
- 分支CI **42957976383**、[主线CI42958318865](https://github.com/KB77GG/studytracker/actions/runs/42958318865)均success，test/account-provisioning/task-planner三测试job成功；存量advisory lint failure不等于全仓lint通过。[Deploy42958318830](https://github.com/KB77GG/studytracker/actions/runs/42958318830) success。
- 生产 `/root/apps/studytracker` **fb5b2747**，2026-11-11 **12:18:40 CST**起active/running，tracked clean/113 untracked，NRestarts0、验收时重启以来warning以上0；workers1/gthread/threads6/127.0.0.1:5002不变。14运行文件+gunicorn配置SHA全一致，公网7个JS/CSS均200且SHA一致。公网Chrome普通听读原页高亮→本地DOM复盘恢复、假token复盘404、无页面异常/写请求；私人学生模考页未在生产登录读取，由本地权限/浏览器测试及生产一致文件验证覆盖。证据release-audit.json/public-assets.json/production-browser.json。
- 网页前后端已发布；无schema/依赖迁移、人工生产数据库写入、成绩重算或外部服务设置变更，小程序未改/未上传/提审/发布。服务器验收仅Git/文件/systemd/匿名HTTP，不import app、不查学生表；本次未调用付费模型。
- 边界与下一步：高亮仍存原浏览器localStorage，沿用14天清理，无法恢复已清理标记或跨设备同步；学生用原作答浏览器刷新/重开既有复盘即可。未跑全仓Python，未测真实学生完整交卷、真机微信长按或全套音频。当前无发布阻塞；后续反馈按试卷/题号和原浏览器状态复现，不必重复部署，不修改历史成绩。先核Git和本节生产HEAD，避免从旧资料树发布。

## 2026-11-07 电脑网页听力上下行错位追加修复

- 用户确认发生在电脑网页，具体题号不记得；延续已明确授权的剑桥修复/部署。上一轮结构核查未覆盖全部视觉换行，本轮真实线上复现 C13T1 Q35–39 句尾移到后题、C18T1 在980px时半宽空栏及姓名/年份拆行。
- 实施树 `/private/tmp/studytracker-cambridge-fix-20261107`，分支 `codex/cambridge-explanations-fix-20261107`，开工 **be9b122f49c5fd452dfb0b9fbc89e2f9f07cc0bc** clean。首批业务 **038bd8e049e3a5719d05b54150ab649c97445bed** 和精确断词增补 **be45283f1e337056991c1c1a59b3aba0d945cd94** 均已 commit/push 分支/main；两个提交合计6个唯一文件：`.github/workflows/ci.yml`、`static/js/practice_renderers.js`、`static/css/practice_shell.css`、`tests/test_practice_renderers.js`、`tests/test_cambridge_line_layout.js`、`tests/test_cambridge_form_layout_css.js`。题库JSON、答案、API、评分、小程序均未增量修改。报告与两交接随后独立 `[skip ci]` 同步，最终文档HEAD以git log为准；生产保持最终业务HEAD。
- 修复：共享题干按完整、单次、保序的源ID映射恢复源行，映射不可靠则保留连续完整题干；19题/13组尾句错行→0，57静态行/21组拆行→0，5前导重复→0；32组纸面留白误识别为columns改为按题序完整纵排，同句多空保留。修正980px选择器优先级、输入框宽度与双空基线。线上复核另发现C18T1S4原raw错误分开anti/−poaching laws，经扫描文本与独立转录核实后只精确合并该相邻静态字符串，保留其他真实子项与近似文本。
- 验证：最终 **120 Python +97 Node**（含130个真实JS输入序列化→Python评分场景）通过，新增12项源行测试+3项CSS检查。全普通/模拟144套5760题、专项5702题真实模板控件/题号/源词无异常；39共享簇102题、86源行含11静态行保序。165组1252逻辑题/1255输入框在1280/1024/980/390px实际浏览器几何无越界/相交/整题逆序，C13/C18/C7典型页及C7T4阅读两栏/原图逐屏回归。该全库几何是038bd8e0阶段；be45283f只精确合并一静态要点，另对普通/模拟/已保存专项作答/复盘4模式独立验证10控件、编号、源对象与快照不变，额外4误合并边界通过。
- 精确验证命令与完整日志见 `docs/reviews/cambridge-layout-20261107/README.md`；源审计脚本 `listening-layout-source.py` 固定 be9b122f 对照，不能把 raw 一致当作所有源排版都正确。`node --check static/js/practice_renderers.js`、`node tests/test_dictation_spell_queue.js`、目标Ruff及`git diff --check`通过。旧cambridge-fix/release目录未覆盖；本次新目录含阶段标注的原始审计、最终测试、CI与生产证据。
- 发布已完成：首批038bd8e0及最终be45283f均已部署验收；增补分支CI42376568920、主线CI42376753001、Deploy42376752984均成功。首批分支CI42375565088/main CI42375793132均success，Deploy42375793140成功；所有阶段CI三个测试job成功，存量advisory lint failure不计为全仓lint通过。
- 最终生产 `/root/apps/studytracker` **be45283f1e337056991c1c1a59b3aba0d945cd94**、tracked clean/113 untracked，**21:24:12 CST**起active/running，单worker/gthread6/5002、NRestarts0、warning0；JS/CSS/config SHA一致，公网JS SHA一致。C13句尾及C18姓名/年份/980px布局已确认，最终线上C18S4完整anti-poaching要点和真正tracking子项也已逐屏确认；临时页关闭、视口恢复，两个本机预览服务已停。只读脚本 `docs/reviews/cambridge-release-20261107/verify_release.py` 不import app、不读学生表，无真实学生提交或人工生产DB写入。新增补丁不需要schema、依赖或历史成绩迁移，小程序未改/未上传/提审/发布。
- 旧资料树 `/Users/zhouxin/Desktop/studytracker` 仍main **6ded77d24586327ad94e151e172ae4811b4a2eed**；既有7 modified（design-qa.md、两交接、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html）/23 untracked顶层入口保留，本轮只镜像两交接，未触碰IWA/其他业务。旧树不含此次修复，不可从它发布。实施树业务改动已提交，当前未提交仅新报告目录及两交接，随后文档提交应clean；旧树其他脏改动仍仅本机，修复代码/提交报告可由远端获取。
- 未验证：全5760题逐题人工语义终审、全部音频实听、真实微信设备/真实学生完整提交；165组输入框几何不代表全体文本字形已逐屏人工检查，用户具体反馈题号仍未知。无发布阻断；最终生产已验收，报告与交接以独立文档提交同步。下一位先核git/部署HEAD，新反馈按题号复现，避免重算历史成绩或重跑旧部署。旧网页须刷新/重开。

## 2026-11-07 剑桥解析、题干与双空修复已部署

- 用户明确授权“部署吧”，并要求追加题干准确性复核。实施树 **`/private/tmp/studytracker-cambridge-fix-20261107`**，分支 `codex/cambridge-explanations-fix-20261107`，审计基线40cd8225；保留前轮业务改动并快进至仅新增文档的主线ffee98a7后，业务105文件提交 **5099ac411730062949a4341a9684dd62ade50c7d**，单文件测试隔离提交 **0f51632ca3bef9ac2b438e4efc88f83f3bd59ec3**，均已push任务分支与main并部署。报告和两交接随后独立`[skip ci]`提交同步，最终文档HEAD见git log；生产保留0f51632c。修复源码与共享报告不再仅本机，另一台电脑可从远端取得。
- 根因及修复：剑18T1内部ID与显示题号混查造成21题串解析/错导航（12题跨Section），严格ID查题及摘要题号显式转换后全2880题错配归零。29条解析更正、3条引文、7题定位、5篇漏导语及普通听力/阅读模考依据链路一并交付。阅读heading确认42题错段、40题空标题，200道同类题采用原始明确段码；12道同题号双空（听7/读5）改为两输入但一逻辑答案/一分，保留and/or/to及原文片段。15组说明、5条新增题干错词或缺片段、数字框与共享句、4张缺失原图均已修；原图在普通/模拟/复盘正确位置展示。模拟作答JSON移除定位引文/音频依据等教学字段。
- 精确内容范围见 `docs/reviews/cambridge-release-20261107/release-scope.json`：听力26套42题和9组说明；阅读39套205题和6组说明、5导语、3篇4图。144套/5760题ID、题号、选项及阅读原A–Z正文不变。单独审定答案清单 `listening_answers.json` 只修C4T1Q11、C6T1Q7/19/32四题的双空完整组合规则（其余5756答案不变）；新提交评分及授权展示副本应用，原冻结JSON/hash和已保存成绩不迁移、不重算。题干/解析应用器与答案更正器严格分开，未来导入保留审定清单。
- 最终 **120 Python +82 Node** 通过，含130个真实JS输入序列化→Python评分场景；全普通/模拟144套5760题实际renderGroup核对控件ID/显示题号/缺重题/占位残留/源词。专项验证5702可发布题，原11组58题manual_review门禁保留。独立全库范围、65旧阅读冻结快照、全部84套3360听力评分对比确认仅四题规则变化。targeted Ruff py310、33修改/新增Python3.10 AST、模板JS语法和diff检查通过，不宣称全仓格式/lint通过。
- 关键复跑命令（cwd实施树；完整命令、日志与证据见发布README）：

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_cambridge_content_corrections tests.test_cambridge_answer_corrections tests.test_cambridge_listening_corrections tests.test_cambridge_reading_corrections tests.test_cambridge_reading_stems tests.test_cambridge_pair_grading tests.test_ielts_exam_payload tests.test_cambridge_review_delivery tests.test_question_type_review tests.test_question_type_practice tests.test_mock_exam_review tests.test_mock_exam_template_isolation tests.test_question_type_practice_contract -q
node --test tests/test_practice_renderers.js tests/test_cambridge_reading_introduction.js tests/test_cambridge_reading_figures.js tests/test_cambridge_stem_controls.js tests/test_listening_review_audio.js tests/test_question_type_review_readonly.js tests/test_listening_clip_player.js tests/test_practice_scoring.js tests/test_listening_practice_navigation.js tests/test_reading_practice_navigation.js
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/cambridge-fix-20261107/verify_scope.py
git diff --check
```

- 初次分支CI42365904819因旧测试硬编码个人Mac音频目录失败，已用独立临时存在性fixture替换，并新增缺音频时真实资源门禁阻断回归；未放宽生产检查。[分支CI42366264621](https://github.com/KB77GG/studytracker/actions/runs/42366264621)、[主线CI42367466332](https://github.com/KB77GG/studytracker/actions/runs/42367466332)均success，test/account-provisioning/task-planner三job成功；存量advisory lint仍failure。[Deploy42367466296](https://github.com/KB77GG/studytracker/actions/runs/42367466296)一次success。
- 生产 `/root/apps/studytracker` **0f51632c**，86运行文件SHA与发布树一致，tracked clean、递归未跟踪文件数113、前后不变；**2026-11-07 19:16:57 CST**起active/running，NRestarts0，127.0.0.1:5002/workers1/gthread/threads6，验收时重启以来warning以上0。72套听力2880/2880有依据且clip可用；C18多选双依据完整；C20T1S1生产实际媒体source_original、436.219秒。72套阅读2880题API与本机规范化题库逐JSON哈希一致，页面解析查题器/漏导语检查通过。
- 生产验收脚本 `docs/reviews/cambridge-release-20261107/verify_release.py` 只读Git/文件/HTTP/systemd/journal，不import app、不查学生表；manifest打包及SSH精确命令在README，结果在release-audit.json。公网renderer和4原图SHA一致；真实浏览器确认C6T1Q7两输入及from/to、C10T1例F后Q19–21为G/H/I、C7T4 Table1加载2184×736，console errors=[]；未输入/提交真实学生作答，临时标签关闭。本机合成作答/刷新恢复也已验，5098预览已停。
- 本次按既有部署脚本发布/重启，无新增依赖、migration/schema、手工生产数据库/学生数据写入、重算历史成绩、外部服务设置或付费API。网页前端及后端/数据已上线；小程序代码未改、未上传/提审/发布。已打开旧页面须刷新/重开以加载新模板与JS。
- 旧资料树 **`/Users/zhouxin/Desktop/studytracker`** 仍main **6ded77d24586327ad94e151e172ae4811b4a2eed**，原7 modified（design-qa.md、两交接、static/style.css、templates/listening/index.html、templates/listening/test_practice.html、templates/login.html）/23 untracked顶层入口完整保留，本轮仅两交接镜像，未切分支或覆盖业务。精确旧脏路径见该树前轮核查记录及git status；其旧业务文件不含本轮修复，不可从此树发布。此前IWA/其他工作记录保留。实施树开工业务脏改动均属本任务；发布时106个唯一业务/测试/CI文件已提交，剩两个报告目录及两交接随本轮文档提交同步，提交后应clean；其他worktree未改。
- 当前无发布阻塞。未验证：5760题逐题人工语义终审、全部音频实听、真实微信设备或真实学生完整提交。全量规则/原文保留扫描不保证所有细小措辞无误；20题阅读原依据为空未伪造。2条旧冻结transcript逆时间及不参与运行态的target_para元数据未顺手改；未来听力整库builder重建可能改变337条未审文本，须另审diff。下一位先核Git和生产HEAD，按具体反馈在本发布分支复现，避免覆盖历史成绩；无需重复部署本修复。旧报告的未发布/答案不变均为首次本机阶段历史状态，最新事实以发布README和本节为准。

## 2026-11-04 补做顺延独立师生验收与03:00宽限期修复已部署

- 用户先授权隔离验收及最小修复，随后明确“部署吧”。发布树 `/private/tmp/studytracker-recovery-e2e-20261104`，分支 **codex/recovery-cutoff-20261104**，验收基线 **f0e040416c8a68e66ba1202e558d4c1690bdc91b**；业务提交 **40cd8225db1b0a5da188b1dd99d4521dc5853328** 已push分支/main并部署。发布前两次fetch均无并行主线增量；8候选文件SHA与用户审阅版一致。业务提交仅含 `.github/workflows/ci.yml`、`services/task_planner_recovery.py`、`templates/task_planner.html`、`docs/TASK_PLANNER_RECOVERY.md`、`tests/recovery_e2e_support.py`、`tests/test_task_planner_recovery_cutoff.py`、`tests/test_task_planner_recovery_e2e.py`、`tests/test_task_planner_recovery_student_contract_e2e.py`。两交接及报告随后以独立 `[skip ci]` 文档提交同步，最终文档HEAD见git log；生产保持业务HEAD，文档提交后发布树应clean。
- 发布前已有6 modified/5 untracked入口均来自本次验收（8候选文件、两交接、docs/reviews报告目录），无来源不明改动混入。主资料树 `/Users/zhouxin/Desktop/studytracker` 仍 **main@6ded77d24586327ad94e151e172ae4811b4a2eed**；原7 modified/22 untracked入口完整保留，精确开工列表见报告source-state.json。本轮仅本报告镜像、两交接增量，最终7 modified/23 untracked入口；业务源码在发布树，不能从旧资料树发布。其他既有worktree未操作。
- 真实app反例：02:59仍可写的昨日任务已进入收件箱并允许补做，学生02:59:30真实submit成功13/13后，次日03:05仍被额外补做挡住。修复只复用 `task_date_cutoff_local`：原任务截止前隐藏待处理，preview/apply返回409/source_still_open；03:00整点、更早积压、成功请求幂等重放保留。模板/用法/CI同步，无schema、成绩、自动开关或调度时间变更。
- 隔离验证精确命令（cwd发布树）：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner_recovery_e2e tests.test_task_planner_recovery_student_contract_e2e tests.test_task_planner_recovery_cutoff tests.test_task_planner_recovery -v` → **48/48，15.338s**（新增9真实app旅程+2学生API+11截止回归，另26旧恢复）；`node --test tests/test_task_planner_recovery_client.js` → **16/16**。targeted Ruff、5Python的3.10 AST、Jinja解析、diff/候选patch反向检查通过；发布前 `node tests/test_dictation_spell_queue.js`通过。未把历史335或AST兼容当作本次新增端到端/Python3.10解释器测试。
- Chrome另完成真实回环链路：助教登录/预览/确认→学生登录及姓名验证→打开补做填写13题提交→页面100%且原未完成保留→同库受控03:04:59不发布、03:05发布1、重跑0→刷新打开下一篇空白任务。多日/整套40题/2of3阻塞/剩余单篇/旧Task+PlanItem+Submission+Attempt+ScoreRecord全字段不变/他线隔离/continue/已发布保护通过真实WSGI旅程，小程序真实JWT API可见及跨学生/token隔离通过。未称微信原生GUI已验；业务时钟受控，ORM审计时间仍墙钟。浏览器、5098服务与临时合成库已清理。
- [分支CI41833707165](https://github.com/KB77GG/studytracker/actions/runs/41833707165)、[main CI41838677809](https://github.com/KB77GG/studytracker/actions/runs/41838677809)均success，test/account-provisioning/task-planner三测试job成功，新增截止与师生旅程步骤成功；仓库存量advisory lint failure仍保留。[Deploy41838677873](https://github.com/KB77GG/studytracker/actions/runs/41838677873)一次success。CI/部署JSON随报告保存，独立发布范围和报告敏感信息复审GO。
- 生产 `/root/apps/studytracker` 由cfae76f7升级40cd8225，tracked clean、113个递归未跟踪文件数前后相同（旧交接17为顶层入口计数）。7运行文件SHA与发布树一致；**2026-11-04 21:31:05 CST**起active/running、NRestarts0，127.0.0.1:5002/workers1/gthread/threads6，重启后warning以上journal计数0。公网login200；回环login200、planner302到登录，匿名bootstrap/inbox及preview/apply OPTIONS401，测试控制端点404。Timer enabled/active/waiting，两个unit与仓库逐字相同，下一次 **2026-11-05 03:05 CST**；这不是修复后真实次日业务续排证据。
- 只读上线核验（cwd发布树）：`ssh root@47.110.45.193 'cd /root/apps/studytracker && .venv/bin/python -' < docs/reviews/recovery-e2e-20261104/verify_release.py > docs/reviews/recovery-e2e-20261104/release-audit.json`；`curl -L --fail --silent --show-error --max-time 30 -o /dev/null -w 'public_login_http=%{http_code}\n' https://studytracker.xin/login`。标准库脚本只读Git/文件/HTTP/systemd/journal，不导入app、不查学生表、不执行run_due/dry-run。无新增迁移或手动DB写入，没有代真实学生补做、跳过、提交/布置，无微信消息/付费API；小程序未改、未上传/提审/发布。
- 报告、候选patch、基线复现、测试日志、截图、发布证据见两树 `docs/reviews/recovery-e2e-20261104/README.md`；报告及规范交接与代码均随提交推送，另一台电脑可从远端取得。本机旧主树的其他脏改动依然仅本机。基线复现脚本退出0表示缺陷复现，非旧产品通过；source-state/final-audit等是验收阶段历史快照，最新发布状态以本节及release-audit为准。
- 未验证：真实iOS/Android微信WebView、真实学生恢复后的完整体验、修复后下一次实际凌晨续排；新增端到端主要阅读，词汇真实训练结算和精听媒体未升级为端到端证据。下一位agent先核Git与本交接；可只读观察11月5日实际timer结果，不为验收执行生产排程。具体真实学生仍须由助教选择并明确授权，真机测试需要实际设备；无需重复已通过的隔离旅程或再次部署本修复。

## 2026-11-03 学生网页当前任务优先已上线

- 用户明确授权提交部署。实施树 `/private/tmp/studytracker-active-tasks-20261103`，分支 `codex/active-student-tasks`，基线 `6904252ea40d93731d2552afcf1419cf3a65b4da`；业务提交 **`cfae76f7a07a5702c37068cdf160a491b7fc0c6c`** 已push任务分支与main并部署。发布前只有前轮5业务/测试/CI文件和两交接的已知改动；业务提交仅含 `.github/workflows/ci.yml`、`templates/listening/index.html`、`templates/practice/index_content.html`、`static/js/practice_task_lists.js`、`tests/test_practice_task_lists.js`。本两交接以随后的独立 `[skip ci]` 文档提交同步，最终文档HEAD见git log；完成后实施树应clean，无业务未提交/未跟踪文件。
- 精听首页只显示当前可做前4项并正确计数，“查看全部任务与历史”始终可见；练习中心当前任务在前，尚未开放、已提交/完成、未完成已截止三组默认折叠。共享逻辑依服务器availability/task_status/权限，保留次日03:00宽限、完成结果链接、历史数据和老师补做流程。未改API/后端逻辑/DB/排程器/日期规则/小程序；无需数据库迁移或小程序重新发布。
- 发布前51项本地验证保持有效（业务未再改）：cwd实施树，`node --test tests/test_practice_task_lists.js` →19/19（4项实际模板脚本集成）；`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest tests/test_task_date_gate.py tests/test_task_date_gate_display_contract.py tests/test_practice_history.py -q` →32/32、117既有utcnow弃用警告。两JS `node --check`、两模板渲染/inline JS检查、`git diff --check`通过；独立发布范围复审通过。Chrome390×844合成40截止+1当前、历史展开/空态/完成href、无横溢已验；局部模板/合成fetch，不等于完整登录或微信真机验收。预览页关闭、视口reset、loopback服务退出。
- [分支CI41655000878](https://github.com/KB77GG/studytracker/actions/runs/41655000878)、[main CI41655448224](https://github.com/KB77GG/studytracker/actions/runs/41655448224)均success；test/account-provisioning/task-planner三job均success，新增任务列表Node步骤成功。仓库存量Python advisory lint仍failure（本次无Python业务修改），未隐藏该结果。[Deploy41655448219](https://github.com/KB77GG/studytracker/actions/runs/41655448219)一次success。
- 生产 `/root/apps/studytracker` 由d636398e升至cfae76f7，tracked clean、原17未跟踪保留，3运行文件+gunicorn.conf共4SHA与本地一致。服务自 **2026-11-03 22:37:37 CST** active/running、NRestarts0，仍127.0.0.1:5002 / workers1 / gthread / threads6；自重启warning以上journal计数0。回环`/practice`与`/practices`均200、当前标题/新JS引用存在，练习中心含全部3折叠区域；login200、匿名`/api/practice/tasks`401，新JS200。公网JS SHA256 **d7286e542c1f9a5d963dff749b7c0c0db49150fdab870bc10677390fab460a37**与本地/服务器一致。
- 精确上线验收：`ssh root@47.110.45.193 'cd /root/apps/studytracker && .venv/bin/python -' < /Users/zhouxin/Desktop/studytracker/docs/design/active-task-list-20261103/verify_release.py > /Users/zhouxin/Desktop/studytracker/docs/design/active-task-list-20261103/release-audit.json`；标准库脚本只读Git/文件/HTTP/systemd/journal，不导入app或查询学生表。`curl -L --fail --silent --show-error --max-time 30 https://studytracker.xin/static/js/practice_task_lists.js -o /private/tmp/active-tasks-public.js` 后比对manifest SHA通过。本机详细报告/脚本/JSON在资料树 `docs/design/active-task-list-20261103/`，未单独push这些本机产物；两份规范交接及修复代码已同步远端。
- 旧资料树 `/Users/zhouxin/Desktop/studytracker` 仍main6ded77d2及原7 modified/22 untracked入口，保留来源不明改动；本轮仅报告/上线证据和两交接镜像增量，不能从旧资料树发布代码。其他既有worktree未改。无真实学生任务/答案/成绩写入、无手动DB/schema/外部配置变更，无消息发送；小程序未上传/提审/发布。下一步学生刷新或关闭重开网页即可使用；微信真机及真实登录学习流程尚未现场验收，可正常观察反馈，不需再次部署本业务。

## 2026-11-02 助教未完成收件箱、补做顺延已上线

- 实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`，开工 HEAD **`a7387f5f14f19829ea33453a2774cc014102e909`**。本阶段开始时已有本日诊断留下的 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 脏改动，已保留并将诊断置于本节之后。本轮16个业务 / 测试 / 用法文件已提交 **`d636398e54a59ecbe123ad20f39275e24c5c2fa0`**、推送任务分支与 main，并已部署。本两交接随后以独立 `[skip ci]` 文档提交同步，最终文档 HEAD 见 git log；业务无未提交 / 未跟踪改动，文档提交后工作区应 clean。源码可从远端获取，临时验收脚本和截图仅本机。发布前 fetch 确认 main / 任务分支均仍为 a7387f5f，无需合并其他主线变化。旧 `/Users/zhouxin/Desktop/studytracker` 仅借用 Python 环境，其他 worktree 未改。
- 用户确认两种明确处理：**补做并顺延**为今天新建本组未完成内容的原生任务，将本线全部尚未发布内容按同一日数后移，最早不早于明天，包含过期未发布内容；**忽略本次，继续计划**只豁免本次原 entry，重新校验并立即发布今天的原安排，过期未发布内容在预览中明确列为跳过后取消。都不改原 Task 日期、答案、成绩、完成状态，不改其他学习线或学生自动开关。手动确认不依赖自动时间窗或开启状态；未来自动执行仍遵守原开关及等待策略。
- 新入口整合于“任务安排”页，按学生筛选，按学习线和原日期汇总昨天及更早未完成作业，提供待处理 / 已处理、内容和日期影响预览、二次确认。来源只限 planner 学习线生成的 Task，不猜普通手工作业归属。今天或之后已发布本线新任务时拒绝补做顺延，避免撤回学生已见任务；星期分布可能因按天顺延改变，预览和学习线详情均提示以实际日期为准。用法见 `docs/TASK_PLANNER_RECOVERY.md`。
- 后端新增 `task_planner_recovery_decision` 独立表，记录处理人、源任务、精确豁免 entry、补做链、日期调整和幂等请求。只豁免所选原 Task 及其明确补做祖先的历史重复，其余任务 / 待发布安排仍受保护；后续等待检查新补做的有效提交或对应学生词汇结算，退回 / 部分通过仍不算完成。冻结 rows 日期和阅读 bundle 同步，整套阅读三原生任务同事务；只剩 P2 时生成一个独立篇章补做。SQLite writer lock、预览状态 hash、跨日请求重放和异常回滚防止重复生成 / 重复顺延；不依赖 `previous_entry_id` 猜关系。旧单类型 frozen rows 没有 kind 的情况保留兼容，最近学习日的豁免不会回溯阻塞到更早日期。
- 本轮业务提交范围：修改 `.github/workflows/ci.yml`、`api/task_planner.py`、`models_task_planner.py`、`services/task_planner.py`、`services/task_planner_bundles.py`、`services/task_planner_history.py`、`services/task_planner_series.py`、`static/js/task_planner.js`、`static/js/task_planner_series.js`、`templates/task_planner.html`；新增 `services/task_planner_recovery.py`、`static/js/task_planner_recovery.js`、`static/css/task_planner_recovery.css`、`tests/test_task_planner_recovery.py`、`tests/test_task_planner_recovery_client.js`、`docs/TASK_PLANNER_RECOVERY.md`，本两交接另行提交。共16个业务 / 测试 / 用法文件及两份交接，无其他来源不明改动；CI 已收录新增 Python / Node 测试。
- 本地验证覆盖 **335 项**：原 planner 160 + 最终 recovery 26 + 旧回归 71 + Node 78。先完成含25项 recovery 的 planner 整组 **185 tests OK / 27.245s**，最终补齐第26项后单独 recovery **26 tests OK / 5.808s**；不是声称最终186项曾单次整组重跑。旧回归 **71 tests OK / 6.418s**，Node **78 passed**。精确命令如下（使用合成临时 SQLite，隔离模型与联网，未使用生产库）：

```bash
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary tests.test_task_planner_weekly tests.test_task_planner_reading_test tests.test_task_planner_auto_skip tests.test_task_planner_bundles tests.test_task_planner_recovery -q
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner_recovery -q
TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auto_student_accounts tests.test_task_assignment_deduplication tests.test_task_assignment_history tests.test_task_assignment_routes tests.test_task_date_gate tests.test_task_timer_date_gate tests.test_task_date_gate_display_contract -q
node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js tests/test_task_planner_recovery_client.js
node --check static/js/task_planner.js
node --check static/js/task_planner_series.js
node --check static/js/task_planner_recovery.js
node tests/test_dictation_spell_queue.js
git diff --check
```

- 上述 JS 语法、词汇队列脚本和 diff 检查通过。`/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check --no-cache api/task_planner.py models_task_planner.py services/task_planner.py services/task_planner_bundles.py services/task_planner_history.py services/task_planner_series.py services/task_planner_recovery.py tests/test_task_planner_recovery.py` 全通过；同8文件 Python3.10 AST 解析及 Jinja 模板解析通过。独立复审 **GO，无剩余业务阻断**；临时探针额外确认逾期整体顺延与 frozen 日期一致、连续补做祖先链、未完成的新补做继续挡后续、同 key 两并发只生成一次、跨北京时间重放、资源变化使旧预览失效，以及 continue 整套阅读第二笔写失败后三 Task 全回滚且同 key 重试成功。探针仅本机 `/private/tmp/planner-recovery-review-probe.py`、`/private/tmp/planner-recovery-review-bundle-probe.py`，可用上述 Python 解释器加 `TZ=UTC PYTHONDONTWRITEBYTECODE=1` 直接运行；未写生产或真实学生数据。
- Chrome 合成库验收：模拟甲确认补做后今天出现新补做、本线后续统一顺延1日；模拟乙确认继续后今天原安排成功发布；模拟丙今天已有本线新任务时补做被阻止。冻结版再次点击甲 / 乙确认并读取页面结果通过；390×844 无横向溢出，控制台 `errors=[]`。截图仅本机 `/private/tmp/task-planner-recovery-preview.png`、`/private/tmp/task-planner-recovery-mobile.png`、`/private/tmp/task-planner-recovery-confirmed.png`。视口已 reset、agent 创建的 Chrome 页已关闭、本地5097临时 server 已 Ctrl-C / exit0；未额外检查临时 fixture 数据库 cleanup 的最终磁盘结果。
- 发布状态：生产后端 / 网页已为 **`d636398e54a59ecbe123ad20f39275e24c5c2fa0`**。[分支 CI41411725919](https://github.com/KB77GG/studytracker/actions/runs/41411725919)、[main CI41412040645](https://github.com/KB77GG/studytracker/actions/runs/41412040645)均 success，test / account-provisioning / task-planner 三个测试 job 全通过；仓库存量 advisory lint 为 failure，本次8个 Python 文件 targeted Ruff 通过。[Deploy41412040622](https://github.com/KB77GG/studytracker/actions/runs/41412040622)一次成功。沿用本线程试用部署授权，无真实学生补做 / 跳过 / 排程处理、无新增付费 API 或微信通知；小程序无改动，未上传 / 提审 / 发布。
- 上线前一致性备份 `/root/backups/studytracker/planner-recovery-20261102-161702/app.db`，239800320 bytes，目录0700 / 文件0600，quick_check=ok。由本地已提交 SQLAlchemy 模型编译 SQLite DDL（1 CREATE TABLE + 2 CREATE INDEX），通过 `/private/tmp/init-planner-recovery-schema.py` 在独立 SQLite `BEGIN IMMEDIATE` 事务创建唯一新增表 `task_planner_recovery_decision`，避免历史上导入 app 的旧迁移持锁；执行后新表0行、旧 sqlite_master 定义零变化，再推 main 触发标准部署。没有改旧表或业务数据，不应以整库备份覆盖后续新增学生记录来撤销代码。
- 生产只读验收 `/private/tmp/verify-planner-recovery-release.py`：本地 `manifest --root /Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker` 生成20运行文件 SHA 清单；经 SSH stdin 在生产 `.venv/bin/python - verify --expected-head d636398e54a59ecbe123ad20f39275e24c5c2fa0 --backup /root/backups/studytracker/planner-recovery-20261102-161702/app.db --expected-shas-json '<manifest JSON>'` 检查。生产 HEAD 符合、tracked clean、20 SHA 一致；与备份比仅新增 decision 表及索引，旧表结构零变化，live / backup quick_check=ok。login200、planner302指向login、含inbox的7个匿名API401、4JS+2CSS200且SHA一致，模板已引用收件箱。生产文件目录74来源 / 128完整阅读套题；独立 `sqlite://` 合成探针确认历史P2使整套跳过、下一套40题 / 3任务 / 1套、预览零写入。脚本不导入 app.py / 重模型，不查询生产学生表；schema读取使用 mode=ro + query_only。
- 服务自 **2026-11-02 16:18:42 CST** 起 active/running、NRestarts0，仍 `127.0.0.1:5002 / workers1 / gthread / threads6`；原 timer enabled/active/waiting，下一次 **2026-11-03 03:05 CST**。`journalctl -u studytracker --since '2026-11-02 16:18:42' -p warning --no-pager -o cat | wc -l` 返回0。公网 `https://studytracker.xin/static/js/task_planner_recovery.js` 与本地 SHA256 均 `275c089815e8351158f0ac39f41fb532c4352dd944d9f8776891630d95e9fd1b`。本机证据：`/private/tmp/task-planner-recovery-{backup,schema,release-manifest,release-audit}.json`；备份和预建表均用 `ssh root@47.110.45.193 'cd /root/apps/studytracker && .venv/bin/python -' < /private/tmp/{backup-planner-recovery-release,init-planner-recovery-schema}.py`，不在 Git 保存真实数据库。
- 下一步：助教刷新 `/task-planner`，在“未完成收件箱”选择具体学习线，先查看影响再确认补做顺延或继续计划。尚未验证真实学生恢复后的学习端、下一次凌晨续排与微信 WebView；不把本地合成验收或 timer waiting 当成这些实际结果。保持学生原自动开关 / 学习线等待策略，未获具体授权不要代助教决定任何学生的补做或跳过。当前业务已完成 commit / push / deploy，不需要重复发布。

## 2026-11-02 未完成后停排与手动补发的诊断（本轮实现前的历史事实）

- 诊断阶段实施树 /Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker，分支 codex/task-planner-beta，HEAD a7387f5f14f19829ea33453a2774cc014102e909；进入时 git status --short --branch clean，git log -5 核实。已读目录链AGENTS、CLAUDE与两交接，未碰其他worktree。该阶段只新增本节和WORKLOG，未修改业务或生产数据；此后实现和当前发布状态以上一节为准。
- 助教反馈前一天未完成后停止自动布置，无法指出具体学生，手动重推入口也仅推测是任务安排。源码确认 services/task_planner.py::_series_prerequisite 仅在 wait_for_previous=true 时检查同线最近上一学习日全部原entry及其published_task_id；不是按相同题目寻找另建补做Task。默认false不查前日完成情况。blocked不进入run_due候选，也不能直接publish；series仅draft可确认且子entry禁止单独重确认，故阻塞后缺少原地恢复/补做关联入口。现有公开恢复路径只有取消未布置部分后重新安排。旧Task次日03:00只读，不能假定学生仍可在03:05调度之后完成旧任务。
- 手工“立即布置”只绕过自动开关和自动时间窗，不绕过当天日期、前置或重复校验，也不自动开启学生开关。另建同题Task即使完成也不恢复旧线；手工内容若占了明天冻结材料，明天仍可能被重复校验阻塞。不要仅改previous_entry_id，该字段不是运行时实际放行依据。独立agent用临时SQLite复现：第1日未完成→第2日原entry blocked→第2日独立同题补作有效submitted→第3日原entry仍blocked；原blocked发布、子entry重确认及ready series重确认均409。未据此擅自修改既有学生节奏。
- 相关回归精确命令：TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner_series.TaskPlannerSeriesTest.test_default_schedule_proceeds_if_previous_was_not_published tests.test_task_planner_series.TaskPlannerSeriesTest.test_wait_previous_blocks_unpublished_and_does_not_shift tests.test_task_planner_series.TaskPlannerSeriesTest.test_wait_previous_requires_matching_settlement_and_honors_returned_review tests.test_task_planner_series.TaskPlannerSeriesTest.test_unpublished_or_cancelled_prior_day_item_is_not_skipped -q → 4 tests OK / 1.008s。独立补做复现为同一解释器stdin执行、未保存脚本，夹具tearDown已清理临时SQLite；无持久复现日志。
- 生产只读核对：/root/apps/studytracker HEAD31d729fe67ae6e696c59643bb253df99555a4c02、tracked clean；timer enabled/active/waiting，2026-11-02 08:50:04最后触发，service结果success/exit0，下一次2026-11-03 03:05 CST。journal 11月2日02:55–09:00共24次运行，合计eligible7/published4/blocked3/failed0/skipped0。3条当前blocked全部因为上一学习日未完成；明日ready中有3个前置关系仍指向这些blocked，保持当前状态将继续受阻。另有前置今日已发布但pending或今日ready，结果仍取决于后续完成/布置，不作必然失败推断。今日planner事件只有auto_publish4/blocked3及enable1，未发现staff publish事件，无法核实助教所说手工重推已经成功。
- 只读脚本仅本机 /private/tmp/planner-unfinished-audit-20261102.py，经 ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < /private/tmp/planner-unfinished-audit-20261102.py 执行。SQLite mode=ro + query_only，仅11月1–3日安排状态、等待/启用标记、原Task状态及事件聚合；输出不含姓名/资源详情/凭据，未import app.py、未运行调度写入。服务核对使用systemctl show timer/service与git rev-parse/status，journal按上述时间窗汇总。无数据库结构/后端/网页/小程序发布变化。
- 后续用户已确认提供“补做并顺延”和“忽略本次，继续计划”两个由助教逐项确认的入口，已按上一节实现，原先“等待策略答复 / 补齐入口”的下一步已结束。此诊断仅确认旧规则下真实凌晨有执行；没有据此处理任何具体学生，也不等于新恢复功能或真实学生端完成已验收。

## 2026-11-01 听阅周轮换、自动排除历史与严格整套阅读已上线

- 实施工作树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`。本轮开工HEAD `6dfa37628d9f30be6d579a0f0ab79599db38f8bc`，只有前两轮能力核对留下的 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 未提交改动，已保留并在此归并。业务19文件已提交 **`31d729fe67ae6e696c59643bb253df99555a4c02`**，任务分支与main均已push，且业务已部署。本两份交接随后以独立 `[skip ci]` 文档提交同步任务分支/main，最终文档HEAD见git log；业务无未提交/未跟踪文件，交接同步后工作区应clean。代码和用法已远端可得，临时探针/截图仅本机。旧 `/Users/zhouxin/Desktop/studytracker` 仅借用Python环境/只读音频，其他worktree未改，不将旧资料树的既有脏状态或其他任务成果归入本树。
- 历史结论：此前两次只读核对（固定星期/隔周轮换、自动排除题目）指出单线不能混合轮换、阅读三篇不保证整套、只有重复拦截。这些是 `6dfa3762` 基线的历史限制，**已被本轮实现替代**；不再作为当前能力描述。
- 周安排支持1周重复或A/B两周循环，开始日期所在周一为A周锚点；每个星期可配置多个练习项，每项有独立明确教材/起点/训练模式/预计分钟/说明，最多12项。可以在一份安排组合周一/周四听力P1与阅读P1、周六/周日整套听力与阅读，并按B周规则交换。示例填充需显式点击，不自动选择教材。范围仍为1–31天、未来90天内，不是永久续排。周安排“等待前一学习日”检查这份安排上一学习日全部科目；同日互不等待，不自动顺延旧日期。
- 新建连续/周安排默认自动跳过已布置内容。按当前学生正式任务（包括更早未完成的题型任务）、ready/blocked/failed安排和本批此前选定内容共同去重，从所选起点向后补足每日配额；取消Task/安排、未确认草稿不占用。不同练习项各自推进但共享本批去重，整套与P1/专项相交时跳过整套；词汇逐词排除后合并连续可用范围。预览显示跳过记录，内容不足整批不能保存。保存冻结资源，确认/执行时再次严格校验新占用，冲突进入待处理，不临时换题。关闭自动跳过仍保留原重复保护；旧请求不带新字段时保留原预览/hash和显式补做策略。只依据系统稳定资源身份，不把自主练习或自由文本猜成作业历史。
- 新增严格 `reading_test` 目录：必须同一Test的P1/P2/P3有效，真实题号1–40完整且无重复；不猜全局question.id、不跨Test拼三篇。每套展开同日三条原生 `reading_passage` Task，预计分钟按每篇计。冻结bundle_id，执行前一次核完三篇，单事务发布；任一篇冲突整套blocked，写入失败全部回滚后failed，重试幂等。runner同次只处理每套一次，计数按原生entry。旧无bundle标记的三篇继续独立执行，无schema/model/旧快照迁移，无付费API/微信消息/小程序改动。
- 本业务新增4个服务：`services/task_planner_allocator.py`、`services/task_planner_history.py`、`services/task_planner_weekly.py`、`services/task_planner_bundles.py`；新增前端 `static/js/task_planner_weekly.js`、4个Python测试 `tests/test_task_planner_{auto_skip,bundles,reading_test,weekly}.py` 及 `tests/test_task_planner_weekly_client.js`。修改 `.github/workflows/ci.yml`、`api/task_planner.py`、`services/task_planner.py`、`services/task_planner_sequence.py`、`services/task_planner_series.py`、`static/css/task_planner.css`、`static/js/task_planner_series.js`、`templates/task_planner.html`、`docs/TASK_PLANNER_SERIES.md`，共19业务/测试/用法文件。交接两文件另行同步；交接同步前这两文件是本树唯一未提交项，无业务未跟踪文件。
- 本机最终 **293项** 验证通过：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary tests.test_task_planner_weekly tests.test_task_planner_reading_test tests.test_task_planner_auto_skip tests.test_task_planner_bundles -q` → **160 tests OK / 20.403s**；`PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auto_student_accounts tests.test_task_assignment_deduplication tests.test_task_assignment_history tests.test_task_assignment_routes tests.test_task_date_gate tests.test_task_timer_date_gate tests.test_task_date_gate_display_contract -q` → **71 tests OK / 6.400s**；`node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js tests/test_task_planner_weekly_client.js` → **62 passed**。本机日志 `/private/tmp/task-planner-weekly-{python,legacy,node}-tests.log`，详细用法与可复现入口见 `docs/TASK_PLANNER_SERIES.md`。
- 静态检查：`/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check --no-cache api/task_planner.py services/task_planner.py services/task_planner_allocator.py services/task_planner_bundles.py services/task_planner_history.py services/task_planner_sequence.py services/task_planner_series.py services/task_planner_weekly.py tests/test_task_planner_auto_skip.py tests/test_task_planner_bundles.py tests/test_task_planner_reading_test.py tests/test_task_planner_weekly.py` 通过；同12个Python文件 `ast.parse(feature_version=(3,10))`、`node --check static/js/task_planner_series.js`、`node --check static/js/task_planner_weekly.js`、`node tests/test_dictation_spell_queue.js`、Jinja模板解析与 `git diff --check` 通过。CI已收录全部新增Python/Node测试。独立复审GO无剩余发布阻断；对4种旧kind逐项对比 `git show 6dfa3762:services/task_planner_series.py` 基线的完整preview及request hash相等，合成alias/旧局部选题/跨kind/取消与草稿/严格确认发布/批内去重通过。80词合并1任务探针16SQL、0.017s；bundle独立9测试复现lateP2全阻塞、第二次写失败全回滚和runner不重复重试。
- Chrome合成临时库GUI：两周轮换8个学习日、12个任务、6项跳过，明确A/B日期与听阅内容；同14天切换每周固定重复预览正确、30天资源不足拦截、保存整批→确认→详情→取消未发布部分通过。390px详情和A/B规则无横向溢出，新页控制台error0。视口已恢复、页关闭、临时server停止。仅本机证据 `/private/tmp/task-planner-weekly-confirmed.png`、`/private/tmp/task-planner-weekly-mobile.png`、`/private/tmp/task-planner-weekly-mobile-rules.png`；未给真实学生布置任务、改自动开关、提交成绩或发消息。
- 发布前SQLite一致性备份 **`/root/backups/studytracker/planner-weekly-20261101-122835/app.db`**，**235966464字节**、`quick_check=ok`。本轮无新schema，不能用整库回滚覆盖后续学习记录。[分支CI41273256084](https://github.com/KB77GG/studytracker/actions/runs/41273256084)、[main CI41273366937](https://github.com/KB77GG/studytracker/actions/runs/41273366937)均success，test/account-provisioning/task-planner三个测试job通过；advisory lint为仓库存量failure，本轮12Python Ruff通过。[Deploy41273366947](https://github.com/KB77GG/studytracker/actions/runs/41273366947)一次成功。
- 发布后只读验收：`/private/tmp/verify-planner-weekly-release.py manifest --root /Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker` 生成17运行文件SHA（本机 `/private/tmp/task-planner-weekly-release-manifest.json`），经SSH stdin在生产 `.venv/bin/python - verify --expected-head 31d729fe67ae6e696c59643bb253df99555a4c02 --backup /root/backups/studytracker/planner-weekly-20261101-122835/app.db --expected-shas-json '<manifest JSON>'`。脚本只读生产git/文件/schema、`mode=ro+query_only`核schema及quick_check；不import app.py，不读生产学生表或密钥，不执行重模型。真实文件阅读目录只输出数量，算法检查在独立 `sqlite://` 内存库：合成P2历史使整套跳过，下一套3原生任务/40题/1套，预览零写入。本机探针自测74来源、128完整Test通过。生产 `/root/apps/studytracker` HEAD **31d729fe67ae6e696c59643bb253df99555a4c02**、tracked clean，17运行文件SHA全部匹配；schema与发布前备份零差异、live/backup quick_check=ok。服务自 **2026-11-01 12:31:12 CST** active/running、NRestarts0，保持127.0.0.1:5002/单worker/gthread/threads6；12:30以来warning及以上journal计数0。原timer enabled/active/waiting，下一次 **2026-11-02 03:05 CST**。回环login200/planner302，匿名六个API均401，三个JS与CSS200/SHA相同；真实文件目录74来源/128套完整40题阅读Test，内存P2占用探针正确跳整套、3原生任务/40题/1套/预览0写。公网 `weekly.js` SHA **70a92d6d03a2c9574caf9c2c7a4db09a5a309d0bdf049bb5dc45fabc754ee4e9** 匹配。验收JSON仅本机 `/private/tmp/task-planner-weekly-production-audit.json`，ok=true。
- 尚未验证真实学生新规则凌晨执行、学生学习端与微信WebView实机；不把timer enabled/active当成实际布置验收。小程序本轮未改、未上传/提审/发布。下一位agent：后端无需再次部署；先核对本树与远端状态，之后由助教小范围试用并观察真实凌晨布置与学习端结果。有新冲突先查待处理与执行记录，不重复发布旧任务。助教可刷新 <https://studytracker.xin/task-planner> → “连续/每周安排” → 加入听阅四项并明确教材/起点 → 配置每周或A/B周/日期范围 → 查看实际材料与跳过记录 → 保存、确认并由助教开启学生自动布置；学生无需另行确认。

## 2026-11-01 词汇分册多选与跨册连续安排已上线

- 实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`；开工HEAD `1dee3d99`、clean，fetch核main无并行新提交。沿当前试用发布任务处理用户分册反馈，11业务/测试/用法文件提交 **`7e0b66be651d2b296f0a584163e76a7675d4f51b`**，先任务分支CI通过后非强制推main部署；本两份交接与用法验证命令随后独立 `[skip ci]` 同步，最终文档HEAD见git log。最终应无未提交/未跟踪文件。旧 `/Users/zhouxin/Desktop/studytracker` 只借用Python运行环境/只读音频，未覆盖旧main6ded77d2及既有7 modified/22 untracked；其他worktree未修改。
- 词汇新增搜索、多选、显式选择当前搜索结果/清空、已选顺序、起始分册/真实起始词序。按名称数字排序Day1→Day2→Day10、WL 5-2→5-10，只消费所选且起点之后的内容；不按前缀猜母书、不自动增选、不物理合并词库。每日配额按真实DictationWord行数与实际sequence分配，跨册拆同日原生单book Task/PlanItem；同日任务互不等待，下一学习日沿旧“全部有效提交/结算”门禁。保留单册请求/旧preview与request hash、已确认快照及原词汇成绩/复习规则。新增selection.book_ids，book_id仍是起始册；服务器冻结ordered_book_ids，生成条目仍单册选择。空/停用/删除/重复词序/缺起点/词量不足拒绝，词序空洞按真实行处理。无新schema、收费API、消息或小程序改动。
- 本轮新增 `services/task_planner_vocabulary.py`、`tests/test_task_planner_vocabulary.py`；修改 `.github/workflows/ci.yml`、`services/task_planner_resources.py`、`services/task_planner_series.py`、`static/css/task_planner.css`、`static/js/task_planner_series.js`、`templates/task_planner.html`、`tests/test_task_planner_resources.py`、`tests/test_task_planner_series_client.js`、`docs/TASK_PLANNER_SERIES.md`，另本两份交接。代码和规范交接均已远端可得；private/tmp探针/截图只在本机。
- 验证：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence tests.test_task_planner_vocabulary -q` → **113 tests OK**（12.995s）；`PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auto_student_accounts tests.test_task_assignment_deduplication tests.test_task_assignment_history tests.test_task_assignment_routes tests.test_task_date_gate tests.test_task_timer_date_gate tests.test_task_date_gate_display_contract -q` → **71 tests OK**（5.738s）；`node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js` → **46 passed**。本机日志 `/private/tmp/task-planner-vocabulary-{python,legacy,node}-tests.log`。新增14项跨册回归+1项目录自然排序/真实边界，独立探针对旧单册预览逐项与HEAD相同、跨册10+20、Day2起跳前册、缓存词数失实均通过，复审GO无P1/P2。
- `/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check --no-cache services/task_planner_resources.py services/task_planner_series.py services/task_planner_vocabulary.py tests/test_task_planner_resources.py tests/test_task_planner_vocabulary.py`、上述5Python文件 `ast.parse(feature_version=(3,10))`、`node --check static/js/task_planner_series.js`、`node tests/test_dictation_spell_queue.js`、Jinja模板parse、`git diff --check`通过。
- Chrome合成临时库验收：21册每册50词，Day1第41词起每天30，7天210词/10任务；首日Day1 41–50十词+Day2 1–20二十词，次日Day2 21–50继续，保存→整批确认→每天详情→取消全通过。30天900词/42任务预览通过。390×844实际文档宽375无横溢，WL 5-1/5-2/5-10、Upper list1/2/10排序正确，搜索不丢已选/不擅自增选，清空后起始册为空，控制台error为空。视口已恢复、页已关、5097临时server已停。截图仅本机 `/private/tmp/task-planner-vocabulary-preview.png`、`task-planner-vocabulary-confirmed.png`、`task-planner-vocabulary-mobile.png`；测试未向真实学生布置或改变开关。
- [分支CI41266718073](https://github.com/KB77GG/studytracker/actions/runs/41266718073)成功后推main；[main CI41266813671](https://github.com/KB77GG/studytracker/actions/runs/41266813671)success，test/account-provisioning/task-planner三个测试job通过；advisory lint仍为仓库存量failure，本轮改动Ruff全过。[Deploy41266813371](https://github.com/KB77GG/studytracker/actions/runs/41266813371)一次成功（36s），无手动schema迁移或timer重配。
- 发布前只读线上词书metadata（无学生表）确认195个active分册，四级Day1–21存在且各册实际词数不尽相同；无空册/重复词序。SQLite备份 `/root/backups/studytracker/planner-vocabulary-20261101-104723/app.db`，235823104 bytes、0700/0600、quick_check=ok；部署后schema与备份零差异，不新增表，不改词库或学生任务/成绩，不用整库回滚覆盖学习记录。
- 生产 `/root/apps/studytracker` HEAD **7e0b66be**、tracked clean，12运行文件SHA与本机一致；服务自 **2026-11-01 10:51:18 CST** active/running、NRestarts0，保持127.0.0.1:5002/单worker/gthread/threads6。重启后warning以上journal计数0；原timer enabled/active/waiting，下一次 **2026-11-02 03:05 CST**。本轮未检查今日凌晨真实学生执行，不把timer状态等同于执行验收。
- 发布只读探针 `/private/tmp/verify-planner-vocabulary-release.py`：最终本机 `manifest --root /Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker` 生成12SHA，经SSH stdin在生产 `.venv/bin/python - verify --expected-head 7e0b66be651d2b296f0a584163e76a7675d4f51b --backup /root/backups/studytracker/planner-vocabulary-20261101-104723/app.db --expected-shas-json '<manifest JSON>'`。仅models/词书查询，SQLite mode=ro/query_only=ON，不importapp/建表/读学生表。探针exit0/ok，schema unchanged/live与备份quick_check=ok；195分册分页自然排序和真实边界匹配，四级21册共1099词，30天每日30共900词/47原生任务片段、最后到Day18。真实Day1第46–55词10词接Day2第1–20词20词。回环login200/planner302，匿名dictation catalog等5个API均401，两个JS与CSS200/SHA一致；公网series.js SHA `e6ddffa65f2c31aa9b6ee04db89afa42d17272898a4b4444bbfa7b710907ca72` 匹配。
- 当前代码已commit/push/deploy；两交接单独同步，最终无遗留脏文件。小程序未改、未上传/提审/发布。下一步助教刷新 <https://studytracker.xin/task-planner> → 连续安排 → 词汇 → 搜索并多选分册 → 起点/7或30天/星期配额 → 预览确认；学生无需确认。真实新规则凌晨触发、学生学习端与微信WebView仍待试用，本轮不声称替学生执行或验证了真实提交。

## 2026-10-31 整篇连续安排补齐已上线

- 实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`，开工HEAD `891054ea`、clean；本轮沿用户“上线部署看看”后的“补齐吧”继续同一试用发布。已fetch核主线无新提交。旧 `/Users/zhouxin/Desktop/studytracker` 仅借用Python运行环境及只读音频；未覆盖旧main6ded77d2及7 modified/22 untracked，其他worktree未改。
- 已实现听力整套/固定Part 1–4、阅读全部或固定Passage、精听全部或固定Part与训练模式的连续安排。明确多选教材+起点，按系列/册号/Test/篇章数字顺序跨书衔接；7/30/自定义1–31天，星期配额共用顺序，同日多篇各成一任务，学习日与任务数分开统计。等待条件检查本线上一学习日全部任务，同日互不等待；保留旧请求重放。无需学生确认，无新收费API/微信消息，无新schema/模型变化。
- 本轮新增 `services/task_planner_sequence.py`、`tests/test_task_planner_sequence.py`；修改 `.github/workflows/ci.yml`、`api/task_planner.py`、`services/task_planner.py`、`services/task_planner_resources.py`、`services/task_planner_series.py`、`static/css/task_planner.css`、`static/js/task_planner.js`、`static/js/task_planner_series.js`、`templates/task_planner.html`、`tests/test_task_planner_resources.py`、`tests/test_task_planner_series.py`、`tests/test_task_planner_series_client.js`、`docs/TASK_PLANNER_SERIES.md`及本两份交接。无来源不明既有脏文件；15个业务/测试/用法文件已提交 **`3da2cad1a5c48a13be6b697b00d2aee3714bb921`** 并推任务分支与main，已部署；本两份交接随后独立 `[skip ci]` 同步，最终文档HEAD见git log。全部成果可从远端取得；临时截图/探针仅本机。
- 本地：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series tests.test_task_planner_sequence -q` → **98 tests OK**（所有修复冻结后11.023s）。`PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auto_student_accounts tests.test_task_assignment_deduplication tests.test_task_assignment_history tests.test_task_assignment_routes tests.test_task_date_gate tests.test_task_timer_date_gate tests.test_task_date_gate_display_contract -q` → **71 tests OK**（修复冻结后6.325s）；`node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js` → **39 passed**。日志仅本机 `/private/tmp/task-planner-sequence-{python,legacy,node}-tests.log`。独立复审发现的阅读/听力/精听别名重复与下线绕过均已修复，原复现全部闭合、正式Task仍1、旧prepared重验通过，最终GO且无剩余P1/P2；保持既有人工明确复习规则与旧快照哈希。
- `/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check --no-cache api/task_planner.py services/task_planner.py services/task_planner_resources.py services/task_planner_series.py services/task_planner_sequence.py tests/test_task_planner_resources.py tests/test_task_planner_series.py tests/test_task_planner_sequence.py`、上述8文件Python3.10 `ast.parse`、两个客户端 `node --check`、`node tests/test_dictation_spell_queue.js`、`git diff --check`通过。
- Chrome合成库GUI完整验证固定Part1：剑雅10/11/12，从10 Test1起，11月1–7日、平日1周末2，7学习日9独立任务；预览→保存整批→确认→查看每天内容→取消全部未布置成功。同一天的标题正确，不重复显示；末尾为12 Test5 Part1。另验整套听力9套、阅读Passage1九篇、精听Part1关键词听写九篇的跨书预览；30天需要39项但只有12项时显示缺27项且保存禁用。390×844视口文档宽375无横溢、按钮可用，控制台error为空；恢复视口、关闭页并停止5097临时server。证据仅本机 `/private/tmp/task-planner-part1-confirmed.png`、`/private/tmp/task-planner-sequence-mobile.png`。没有真实学生写入；手机微信WebView、真实凌晨执行与学生学习端仍待实际试用。
- [分支CI41177671648](https://github.com/KB77GG/studytracker/actions/runs/41177671648)成功后才推main；[部署41177784565](https://github.com/KB77GG/studytracker/actions/runs/41177784565)一次成功（34s），没有重复建表/手动迁移或重配timer。[main CI41177784665](https://github.com/KB77GG/studytracker/actions/runs/41177784665)已success，test/account-provisioning/task-planner三个job全过；advisory lint为仓库存量failure，变更文件Ruff已全过。
- 发布前生产4b992e79/tracked clean，SQLite只读源backup `/root/backups/studytracker/planner-series-20261031-143841/app.db`，234131456 bytes、0700/0600、quick_check=ok。部署后只读比对整个sqlite_master零变化/live quick_check=ok，未新增表、未改真实学生任务/开关/答案/成绩、无消息发送。不要用整库备份恢复覆盖后续学习记录。
- 生产 `/root/apps/studytracker` HEAD **3da2cad1**、tracked clean、11运行文件SHA与本机一致；服务自 **2026-10-31 14:44:24 CST** active/running、NRestarts0，5002/单worker/gthread/threads6保持。重启后warning以上journal计数0；原timer enabled/active/waiting、下一次 **2026-11-01 03:05 CST**，不声称已观察真实凌晨布置。
- 只读发布验收脚本 `/private/tmp/verify-planner-sequence-release.py`：本地 `manifest --root /Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker` 生成11SHA，经ssh stdin在生产 `.venv/bin/python - verify --expected-head 3da2cad1a5c48a13be6b697b00d2aee3714bb921 --backup /root/backups/studytracker/planner-series-20261031-143841/app.db --expected-shas-json '<manifest JSON>'` 验收ok。回环login200/planner302，匿名bootstrap/series/series-sources/新sequence-sources均401，两个JS和CSS200/SHA一致；轻量文件目录听力/精听20来源、阅读74来源，所选两册各8份Part1/整套/精听、24篇阅读，首末快照重验通过；未导入生产app/重模型。公网新series.js SHA `c498cf62ccb35196da21300fb16878d978e22d0b1f749ee7d75a5a54f8075802` 与本地一致。
- 当前代码已commit/push/deploy，无待部署业务；两交接以独立[skip ci]提交同步后，工作树无遗留未提交/未跟踪文件（最终以git status复核）。不改小程序、未上传/提审/发布，也不需要为本网页功能重发小程序。下一步：助教刷新 <https://studytracker.xin/task-planner>，选择连续安排、教材/Part/起点和日期配额，预览后确认并为学生开启自动布置；观察首轮凌晨结果与待处理。真实学生学习端、微信WebView仍未实测；无剩余开发阻塞。

## 2026-10-31 连续安排与整套听力已上线

- 用户明确授权“你上线部署看看”。实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`、分支 `codex/task-planner-beta`；开工HEAD93681a57，12 modified/5 untracked均为上一轮本任务成果（完整清单见下方发布前记录）。本轮仅追加CLI help文案纠正，16业务/测试/用法文件提交 **`4b992e7929b0a2de019e913300a643d0326d2c31`**，先push任务分支CI通过，再非强制push main部署；无远端主线冲突。两份既有未提交交接保留，本轮与用法发布记录一起独立 `[skip ci]` 同步；最终文档HEAD见git log。全部功能与规范交接可从远端取得，无待部署业务代码。
- 已上线：同学生多学习线、星期配额和休息日、7/30/自选1–31天、明确题型/词汇来源与起点、逐日内容预览、整批草稿确认/取消、请求防重；听力整套/Section单日选择。听力整套/阅读整篇/精听尚不支持连续排程；前置未完成不自动顺延，助教需处理剩余安排。无需学生开启或确认，不新增付费API/微信提醒。入口 <https://studytracker.xin/task-planner>，详细范围与限制见 `docs/TASK_PLANNER_SERIES.md`。
- 发布前本地72项planner Python+71项旧任务回归+31项Node通过（精确命令见下方记录）；独立复审GO；本轮 `node tests/test_dictation_spell_queue.js`、CLI Ruff、`git diff --cached --check`通过。[分支CI41172481854](https://github.com/KB77GG/studytracker/actions/runs/41172481854)、[main CI41172849083](https://github.com/KB77GG/studytracker/actions/runs/41172849083)成功，test/account-provisioning/task-planner均成功，advisory lint为已有failure。
- [Deploy41172849064](https://github.com/KB77GG/studytracker/actions/runs/41172849064)首次失败于旧迁移导入app后CREATE新表遇database is locked，Git已更新但原服务未重启。用 `ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/run_task_planner.py --init-schema'` 成功创建缺表，再 `gh run rerun 41172849064 --failed`，第二次成功。未定位持锁者，静态复核未发现init_api前自行写事务证据；未杀进程、未改服务器部署脚本。后续新增表先执行纯模型CLI，再运行导入app的旧迁移；不要吞锁错误。
- 部署前SQLite只读源backup到 `/root/backups/studytracker/planner-series-20261031-132940/app.db`，233811968 bytes，0700/0600、quick_check=ok。生产与备份schema逐表对比只新增 `task_planner_series` / `task_planner_series_item`，旧表定义变化0；新表验收各0行，live quick_check=ok。没有真实学生任务/开关/成绩/消息写入，不删除旧表，不用整库覆盖恢复撤销发布。
- 生产 `/root/apps/studytracker` HEAD=4b992e79、tracked clean，10运行文件SHA逐字匹配。`systemctl show studytracker -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp`：**2026-10-31 13:36:02 CST** 起active/running、NRestarts0；只解析gunicorn非敏感配置确认127.0.0.1:5002/workers1/gthread/threads6。`journalctl -u studytracker --since '2026-10-31 13:36:02' -p warning --no-pager -o cat`无记录。Timer enabled/active/waiting、下次11月1日03:05，未重复配置；`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/run_task_planner.py --dry-run` exit0、outside_window=true、发布0，不声称观察真实凌晨触发。
- 只读验收 `ssh root@47.110.45.193 'cd /root/apps/studytracker && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -' < /private/tmp/verify-planner-series-release.py`通过：回环login200/planner302、匿名bootstrap/series/series-sources401，两JS与CSS200/SHA一致；生产资源84整套Test、336Section、阅读来源146/听力来源102。公网login200、series.js SHA=`71798f41cdf2cae0afac9c6696210c67d8f7ce54c8ed9f66ce640e36c592a0df`与本地一致。探针仅模型/资源模块与只读schema，不导入app/ML、无正式任务写入。
- 未验：Mac仍锁屏，Chrome不可用，完整新GUI/390px/微信WebView及真实学生听力端到端未完成；不将服务器/接口验收替代GUI结论。现可由助教刷新页面试用，先少量学生、预览后确认并按学生开启；凌晨结果与待处理需实际观察。小程序无改动，无上传/提审/发布；网页功能无需重发小程序。
- 旧资料树 `/Users/zhouxin/Desktop/studytracker` 仍保持main6ded77d2及原7 modified/22 untracked，本轮只借用Python环境，未更新镜像或覆盖旧内容。其他worktree未动。下一步为解锁后的合成GUI验收及助教试用反馈；线上业务无需再部署，若全局暂停沿原timer停用步骤。共享源码/两交接已随文档提交同步，临时探针只在本机/private/tmp。

## 2026-10-31 连续安排与整套听力：发布前本地验收记录（现已上线）

- 实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`、HEAD `93681a57`，未新增commit/push/deploy。开工已存在的未提交改动只有本两份交接（上一轮部署只读复核）；本轮保留其内容。旧资料树 `/Users/zhouxin/Desktop/studytracker` 的 main6ded77d2及7 modified/22 untracked未修改；只复用其Python环境和只读音频目录。其他worktree未改，不能据本树状态声称其他树已拥有本增量。
- 根据试用反馈新增有限学习线：同学生可多线；同线周一至日分别设量、0表示休息，共用材料顺序；7天/30天/自定义1–31天，开始和结束仍受未来90天限制。题型按明确教材/试卷、题型、起始题组自然排序；词汇从明确词书/起始词序连续分配。预览列每日具体题组或词序，资源不足报错，不换书/重复/静默截短。整批保存、确认、取消均原子执行，预览摘要校验、请求键防重放。托管单条禁止编辑/确认/取消，调整需取消剩余后重建，已布置Task保留。
- 可选等待本线上一项有效提交；默认按已确认日期继续。未发布/未完成/退回只阻塞本线，不自动顺延。旧任务次日03:00只读，不能宣称03:05后等待学生补交便自动恢复。自动开关由助教开启，无需学生确认。新增听力整套Test及单个Section单日安排与交叉去重；本次连续安排只支持题型和词汇，整套听力/阅读整篇/精听周期排程未实现。详情见 `docs/TASK_PLANNER_SERIES.md`。
- 当前12个modified：`.github/workflows/ci.yml`、`api/task_planner.py`、`models_task_planner.py`、`services/task_planner.py`、`services/task_planner_resources.py`、`static/css/task_planner.css`、`static/js/task_planner.js`、`templates/task_planner.html`、`tests/test_task_planner_client.js`、`tests/test_task_planner_resources.py`及本两份交接。5个untracked：`services/task_planner_series.py`（有限批量安排服务）、`static/js/task_planner_series.js`（独立连续安排UI）、`tests/test_task_planner_series.py`、`tests/test_task_planner_series_client.js`、`docs/TASK_PLANNER_SERIES.md`。全部仅本机可见，尚不能从另一台电脑取得。
- 验证：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_task_planner tests.test_task_planner_resources tests.test_task_planner_series -q` **72 tests OK**；`PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auto_student_accounts tests.test_task_assignment_deduplication tests.test_task_assignment_history tests.test_task_assignment_routes tests.test_task_date_gate tests.test_task_timer_date_gate tests.test_task_date_gate_display_contract -q` **71 tests OK**；`node --test tests/test_task_planner_client.js tests/test_task_planner_series_client.js` **31/31通过**。覆盖中途失败整批回滚、重复提交、日期/配额/资源不足、权限CSRF、前置隔离、取消保留历史与自然排序；故障注入日志为测试预期，既有datetime弃用告警不影响通过。
- `/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check --no-cache api/task_planner.py models_task_planner.py services/task_planner.py services/task_planner_resources.py services/task_planner_series.py tests/test_task_planner_resources.py tests/test_task_planner_series.py`、两个客户端 `node --check`、上述7个Python变更文件 `ast.parse(..., feature_version=(3,10))`、`git diff --check`通过。独立复审未见P1/P2，另用内存SQLite探针验证事务/事件回滚、重放、本线隔离。只读本地资源目录可列84套完整听力+336个Section；没有生产学生任务/答案写入。
- 浏览器：合成临时库预览脚本 `/private/tmp/studytracker_planner_preview.py`（200个示例词、两名合成学生，无生产app导入），端口5097。IAB成功渲染新版首页与学习线入口、无控制台error；电脑锁屏且Chrome不可用，IAB点击/Enter未能打开弹窗，**未完成新版本创建→预览→保存→确认/取消与移动布局GUI验收**，已请求用户解锁；不可复用初版GUI通过结论。本轮结束已停止5097服务并关闭验收页；续接用 `PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python /private/tmp/studytracker_planner_preview.py` 重启，数据每次新建。
- 发布状态：本轮未访问/更改生产、未新增付费API或外部服务、未重新配置定时器。线上仍为上一轮已核的ae3f079d（含初版f8319d9e）；新后端、新网页与新增 `task_planner_series` / `task_planner_series_item` 两表均未部署，旧表不迁移。小程序无改动，未上传/提审/发布。初版真实凌晨首次执行仍待观察。
- 下一步：用户解锁后以合成预览完成GUI（重点7天题型顺序/周末加量、词汇、全套/Section、整批确认取消和390px），核当前Git状态；再在明确发布授权下备份生产库、提交/推送并走原部署链路，确认只新增两表和原timer运行，禁止为验收给真实学生创建任务。当前未授权本增量commit/push/deploy，不因初版已上线而自动发布本增量。

## 2026-10-31 用户询问部署状态：只读复核通过

- 本树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`、HEAD `93681a57`；开工 `git status --short --branch` clean，`git log -5 --oneline`与下方发布记录一致。本轮仅更新本两交接，未改业务源码、数据库或其他工作树，未新增commit/push/deploy。
- 通过 `ssh root@47.110.45.193` 在 `/root/apps/studytracker` 执行 `git rev-parse HEAD`、`git status --short --untracked-files=no`、`systemctl show studytracker -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp`：生产仍ae3f079d、tracked clean、12:29:36 CST起active/running、NRestarts0。执行 `systemctl show studytracker-task-planner.timer -p ActiveState -p SubState -p NextElapseUSecRealtime -p UnitFileState`：enabled/active/waiting，下一次11月1日03:05 CST。回环5002 GET `/task-planner`为302到login，匿名GET `/api/task-planner/bootstrap`为401，鉴权正常。
- 任务安排业务此前已提交、推送和部署；本轮新复核记录仅本机未提交。未验证真实学生首次凌晨执行，未重新发布小程序。下一步仍由助教选择学生、确认内容并启用自动布置，无新增发布阻塞。

## 2026-10-31 网页“重做”已提交、推送并部署

- 用户明确授权“提交部署上线”。实施树 `/Users/zhouxin/.codex/worktrees/practice-redo-button/studytracker` 建立 `codex/practice-redo-button`；从原detached ee94abb3衔接已上线的并行任务安排主线 f8319d9e，6个目标文件内容在rebase前后完全一致。业务提交 **`ae3f079dd7f268035191dfd194cbf192a69a43e4`** 已推送任务分支与main，未强推、未覆盖其他任务。
- 功能范围：听力/阅读共享刷题模板右上“重做”（普通复盘可用），独立本地草稿标记防刷新、迟到恢复、history_attempt与pagehide回灌；保留成绩/笔记/划线，提交中禁用，存储失败回滚。精听右上“重做”保留首答记录，已做句仅本地订正、未做句继续正式首答，刷新保留新输入与难度。只读、日期、模考与听辨限制未放宽；已提交只读专项不会因本按钮重新开放。
- 本轮开工5 modified/3 untracked均为此前本任务：3模板+两交接，`static/js/practice_redo.js`+`tests/test_practice_redo.js`+`tests/test_listening_player_redo.js`。6功能/测试文件已全部入业务提交；两份旧交接另存命名stash `practice-redo handoff before upstream rebase 20261031` 和本机 `/private/tmp/practice-redo-handoff-predeploy.patch`，不要整体apply到新主线。本两份发布交接随后以独立[skip ci]提交同步，最终文档HEAD见git log；无待部署业务源码。
- 发布前 `node --test tests/test_practice_redo.js tests/test_listening_player_redo.js tests/test_practice_modes.js tests/test_listening_practice_navigation.js tests/test_reading_practice_navigation.js tests/test_question_type_review_readonly.js tests/test_practice_shell.js tests/test_listening_cloze.js tests/test_listening_cloze_exercise_contract.js` **78/78通过**，`node tests/test_dictation_spell_queue.js`、`git diff --check`通过。新主线重做两文件再验45/45；独立复审66/66及共享35/35均通过，无新增发布阻断。
- 历史回归 `tests/test_cambridge_same_day_retry.py`+`tests/test_practice_history.py` **13 passed/153既有弃用告警**：旧基线原pytest命令通过；新主线默认app启动建planner表时被沙箱只读数据库限制挡住，改为合成config、sqlite内存库、临时UPLOAD_FOLDER、禁止socket联网，使用`TZ=UTC PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python`运行`pytest.main(['-q','-p','no:cacheprovider','tests/test_cambridge_same_day_retry.py','tests/test_practice_history.py'])`后通过，无真实学生数据库操作。
- [分支CI41168588721](https://github.com/KB77GG/studytracker/actions/runs/41168588721)、[main CI41168741418](https://github.com/KB77GG/studytracker/actions/runs/41168741418)、[Deploy41168741460](https://github.com/KB77GG/studytracker/actions/runs/41168741460)均success；CI的test、account-provisioning、task-planner成功，advisory lint延续已有failure，不是本次运行文件变更。main部署前已确认并行f8319d9e部署41168421279成功。
- 生产 `/root/apps/studytracker` 业务HEAD=ae3f079d，tracked clean、原17 untracked保留；服务自 **2026-10-31 12:29:36 CST** active/running、NRestarts0。ExecStart通过`-c gunicorn.conf.py`加载配置；只解析bind/workers/worker_class/threads确认 `127.0.0.1:5002 / workers=1 / gthread / threads=6`。12:29起warning以上journal无输出。初验误把参数当命令行内联而断言失败，改为配置文件核对后通过，未改服务配置。
- 只读生产验收 `ssh root@47.110.45.193 'python3 -' < /private/tmp/verify-practice-redo-release.py`通过：4运行文件SHA与审阅一致；回环听力`/listening/test/ielts20_test1`、阅读`/reading/test/ielts20_test1_reading`、精听`/listening/ielts20_test1_s1`均HTTP200且含重做代码，JS200哈希一致。公网curl验证听力页200且有resetBtn、JS200且SHA=`fb19d0ecf55183a66fa6c5a8227897104f40f4999db61cf23bbab68a8a714972`。检查未import app/运行模型、未读取或提交学生答案；不把HTML检查当完整GUI验收。
- 发布沿既有脚本（含已有迁移与重启），本功能无新增Python/schema/依赖/生产数据库手工操作或外部服务配置。小程序无本轮改动，无需为网页重做重新发布，本轮未上传/提审/发布小程序。
- 桌面旧资料树 `/Users/zhouxin/Desktop/studytracker` 仍main6ded77d24586327ad94e151e172ae4811b4a2eed，原7 modified/22 untracked入口保留，本轮只更新两交接镜像；发布业务时behind89，后续纯文档提交会继续增加。完整旧脏路径见该树10月28日记录及git status；固定小程序树和其他任务树未改。业务/规范交接可从远端取得，旧资料树镜像和旧脏内容仍仅本机。
- 未验与下一步：IAB确认弹窗曾使自动化超时，真实确认后导航/移动端/真机音频没有完整实测；合成测试覆盖重做和刷新保护。学生刷新网页使用，若反馈异常从本分支对应版本复现，不删除历史成绩。当前无发布阻塞，无待执行部署步骤。

## 2026-10-31 任务安排试用版已上线，凌晨定时器已启用

- 用户已授权试用上线；网页入口 <https://studytracker.xin/task-planner>。人工预选题组/篇章/词汇范围/精听→草稿→确认→按日期布置，支持学生级启停及可选前置。学生开关默认关闭，不发微信、不新增付费API；长期教材顺序自动选下一段未提供。具体用法见 `docs/TASK_PLANNER_BETA.md`。
- 实施树 `/Users/zhouxin/.codex/worktrees/task-planner-beta/studytracker`，分支 `codex/task-planner-beta`，业务HEAD **f8319d9e35bb2b5622ce283fde39aac99223cca7**，基线ee94abb3/开工clean；22文件业务已commit/push main及任务分支并部署。业务提交后clean；本两交接及部署记录以独立 `[skip ci]` 文档提交同步，最终文档HEAD以git log为准，无待发布业务代码。纯文档同步因并行主线推进被非快进保护拒绝，随后接到1ddddbbb，保留网页重做业务ae3f079d及其交接，未强推。
- 46专项Python+71既有回归+17Node通过，目标Ruff/diff/Python3.10 AST通过，Chrome合成选书→保存→确认→立即布置→日志→学生启用与390px布局通过；独立复审无新增阻断、CLI不导入app/ML/通知。精确命令与限制见 `docs/TASK_PLANNER_VALIDATION.md`。分支CI41168358998、main CI41168421301、Deploy41168421279均success；advisory lint为仓库存量，三测试job通过。
- 本轮初次部署生产f8319d9e、12:24:45 CST起active；并行网页重做随后部署ae3f079d。最终只读复核当前生产 `/root/apps/studytracker` HEAD=ae3f079d、tracked clean、12:29:36 CST起active/running/NRestarts0；planner七个SHA仍与本轮完全一致、API401、timer仍enabled/active，5002/单worker/gthread6保持。备份 `/root/backups/studytracker/task-planner-20261031-122157/app.db`已quick_check；只增planner三表、原表定义变化0、三表0行。HTTP login200/planner302/匿名API401/JS200。
- systemd timer已安装并enabled/active/waiting，下一次 **2026-11-01 03:05 CST**；每日03:05–08:50每15分钟。12:33合成空执行门禁检查success/exit0、outside_window=true/发布0；尚未观察凌晨真实触发。没有给真实学生布置测试任务、启用学生或写成绩/发消息。精确部署/停用命令见 `docs/TASK_PLANNER_DEPLOYMENT.md`。
- 旧资料树 `/Users/zhouxin/Desktop/studytracker` main6ded77d2原7 modified/22 untracked入口保留，仅本两交接与原计划本机镜像更新；另一“网页重做”任务已独立上线，完整保留其代码与交接；本轮不重复部署。固定小程序树未动，本轮无小程序上传/提审/发布，也无需为本网页功能重发小程序。
- 下一步：助教选少量学生、准备未来两天内容、确认并开启，集中查看待处理及执行记录；实际首轮凌晨发布、所有资源真实浏览器和微信真机待试用反馈。可在页面暂停学生，全局停止用 `systemctl disable --now studytracker-task-planner.timer`。无本任务上线阻塞；未发布的旧资料树内容仍仅本机，业务与最终规范交接可从远端取得。

> 这是账号无关、滚动更新的“当前状态”，不是聊天记录或永久变更日志。
> 最近更新：2026-11-01；听阅周轮换、自动排除历史与严格整套阅读业务31d729fe已提交、推送、部署，293项验证及桌面/390px合成GUI、生产只读验收通过。当前事实与命令以本文顶部为准；真实学生凌晨执行与学习端仍待试用，无小程序变更。

## 2026-10-27 自动学生/家长账号创建修复已部署

- 用户明确授权“没问题就部署吧”。实施树 `/Users/zhouxin/.codex/worktrees/auto-student-parent-fix/studytracker`、分支 `codex/auto-student-parent-fix`，原detached65f18596、4 modified/1 untracked为前轮任务内容；只提交app/CI/新测试三文件，rebase到最新主线676569c6后业务提交 **`2d0dbdb6cce48a98095e0fce8d75edff2420850b`**。先任务分支CI通过，再非强制推main部署；原已审三文件SHA保持不变。
- 运行时只补ParentStudentLink导入和扩大原try/rollback覆盖首次flush及Profile/Link写入；不改账号命名/密码/权限/登录契约，不合并/改绑身份。13项真实app合成内存回归覆盖完整创建、重名、各阶段失败回滚/重试、旧新登录和模拟微信；新主线干净依赖环境组合 **81 tests OK**（13专项+原CI68），Node拼写、目标F821、新测试Ruff/格式、Python3.10语法、diff检查通过，独立复审通过。
- [分支CI40503784820](https://github.com/KB77GG/studytracker/actions/runs/40503784820)、[main CI40504015846](https://github.com/KB77GG/studytracker/actions/runs/40504015846)、[Deploy40504015784](https://github.com/KB77GG/studytracker/actions/runs/40504015784) 均success。新增account-provisioning和原test均成功；advisory Ruff有既有failure，日志不再含目标F821，未扩大清理。
- 生产 `/root/apps/studytracker` HEAD2d0dbdb6、tracked clean，app/CI/测试三SHA一致；服务 **2026-10-27 20:29:04 CST** 起active/running、NRestarts0，5002/单worker/gthread/6threads保持。回环/公网login200、匿名家长children401、自动创建接口GET405，重启后warning及以上journal0。发布前只读schema核对user/profile/link必要列齐全，未读取身份记录或创建真实账号。
- 沿既有自动部署（含七个已有迁移步骤和启动检查），本功能无新增schema、迁移或手工生产SQL/身份改动。没有真实微信或生产自动创建端到端测试，不据此声称历史生产曾发生故障。同名独立Profile按姓名关联的既有歧义、并发冲突可能返回db_error的边界保留；多进程压力/全量ML未验。精确命令、SHA与限制见[验证与部署记录](design/auto-student-parent-fix-20261027.md)。
- 两份旧本机交接在Git stash和 `/private/tmp/studytracker-auto-accounts-deploy-20261027/` 历史备份保留，勿整体apply到新交接。当前本两交接及验证记录随随后独立 `[skip ci]` 文档提交同步main/任务分支，最终文档HEAD见git log；提交后实施树clean，无待发布业务源码。
- 旧桌面资料树 `/Users/zhouxin/Desktop/studytracker` 仍main6ded77d24586327ad94e151e172ae4811b4a2eed、原7 modified/22 untracked入口，本轮仅滚动两份交接镜像；原业务/数据/素材不动，不用于部署。固定小程序树未触碰，无本任务上传/提审/发布。业务和规范交接可从远端取得，旧资料树脏内容仍仅本机。下一步正常观察，无本任务发布阻塞；另做同名身份治理须独立授权。


## 2026-10-26 网页练习与家长结果后台已部署，小程序待用户重新发布

- 用户明确授权“部署上线吧，我还需要重新发布小程序对吗”。业务提交 **`80f215b5b94a90e592c4669c2bee41f7c55eb562`** 已非强制原子推送 `main` 和 `codex/web-practice-parent-results`。范围仅5运行文件+3测试，backend SHA与上轮审阅完全一致；无models/schema/依赖/生产配置变更。后端本轮正式生效，小程序不会随push自动更新。
- 实施树 `/Users/zhouxin/.codex/worktrees/web-practice-parent-results/studytracker`，分支`codex/web-practice-parent-results`，从65f18596推进至业务80f215b5；随后本两交接及 `docs/design/web-practice-parent-results-20261026/`（含本任务前端增量、manifest、验收/部署报告、只读探针）以独立 `[skip ci]` 文档提交同步，最终文档HEAD以`git log -1`为准，不重复部署。开工6 modified/6 untracked入口均为前轮任务；同步完成后只有`.tmp/`原文冻结与临时验证仍未跟踪，仅本机，无未提交业务源码。
- [main CI40328912509](https://github.com/KB77GG/studytracker/actions/runs/40328912509)、[分支CI40328912836](https://github.com/KB77GG/studytracker/actions/runs/40328912836)、[Deploy40328912486](https://github.com/KB77GG/studytracker/actions/runs/40328912486) 均success，test与拼写门禁通过；仓库advisory Ruff仍有既有failure，目标Ruff通过。发布前主回归172 passed/31subtests、CI同款68 tests OK，独立40 passed/23subtests、5运行文件SHA复核GO。
- 生产 `/root/apps/studytracker` 实际HEAD80f215b5、tracked clean，五运行文件SHA与审阅逐字相同。服务自**2026-10-26 21:15:23 CST** active/running，NRestarts0，`127.0.0.1:5002 / workers=1 / gthread / threads=6`保持；回环/公网login200、未认证parent API401、部署后warning以上journal0。生产Python3.10两测试模块使用合成内存SQLite **20 tests OK**；没有真实学生写入。
- 独立真实库只读探针 `mode=ro+query_only`：写作/专项各1条有active parent link既有任务，家长GET均200、kind/summary正确、无可写token；未绑定家长均403。选定Task/attempt原列前后SHA一致；student GET=0、POST=0，未上传脚本、未读生产密钥、未import app.py或运行重模型推理。部署走既有自动脚本（含7个原有迁移步骤），本功能无新迁移，没有手工生产SQL或旧成绩回填。精确命令/范围/结果见[部署报告](design/web-practice-parent-results-20261026/DEPLOYMENT.md)。
- 固定小程序树仍 `/Users/zhouxin/Desktop/studytracker-release`、`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，76 modified/35 untracked入口原样保留；本轮11目标SHA和补丁反向检查再次一致，Node窄集11/11。**小程序源码未commit/push、未上传/提审/发布**，实际修改仍仅本机；本任务增量patch随后台文档同步可跨电脑取得，但不等于完整小程序发布包。唯一上传目录 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`，AppID `wx75cdd8fc1ca68c69`、root `./`。
- 桌面旧资料树仍 `/Users/zhouxin/Desktop/studytracker`、`main@6ded77d24586327ad94e151e172ae4811b4a2eed`，7 modified/22 untracked入口；本轮仅两份交接，原业务/数据/素材未改，不用于发布。发布业务完成时本地origin/main=80f215b5，旧主树behind84、固定树behind62；后续文档提交再推进远端，不改这两个树的HEAD。
- **下一步**：后端无需再部署。用户从固定目录上传体验版，核写作/听力专项/阅读专项→网页完成→家长结果，再提审发布；完整GUI/真机/新客户端线上联调仍未验，旧精听250ms限制继续保留。部署前已打开、未绑定的旧打字attempt需刷新从原任务重新开始，localStorage草稿保留而旧用时不继承；旧历史无绑定继续只显示原Task结果及明细缺失提示，不猜测归属。微信提醒送达依赖订阅授权。没有任何小程序已上线的证据。

## 2026-10-26 网页写作/题型练习本机验收（发布前记录，后台现已上线）

- 生产只读核实已有后台 `/tasks`「写作练习」可布置真题打字/母题，题型专项同样已有布置入口；生产HEAD `aa394ef09da2e1e84d71df71dc6b5439ee436857`、tracked clean、service active，四个相关文件SHA与最新主线一致。创建任务沿现有微信订阅提醒逻辑，送达依赖授权。本轮没有给真实学生布置/提交/推送消息，也没有生产SQL、迁移或重启。
- 本轮新增：学生小程序首页/详情明确「去刷题网页练习」，可复制绑定任务链接；禁止两类任务走普通计时/上传/提交，服务端Task与PlanItem备用路径也拦截。写作start持久绑定attempt到Task快照，阻止同题旧记录串新任务及并发覆盖；母题保存完成时长。家长报告及近况读取打字准确率、词数/速度/用时/原文，题型专项读取保存的逐题答案/判定，保留多选部分分和真实0分；未提交不显示默认0分或泄漏答案，范文Band不当学生雅思成绩。旧写作无绑定只显示已有Task结果并注明明细缺失，不猜测最近记录。
- **后端实施树** `/Users/zhouxin/.codex/worktrees/web-practice-parent-results/studytracker`，`codex/web-practice-parent-results@65f1859683c94ef41c938319515702e12709e96c`，从fetch后的origin/main建立，开工clean。当前6 modified：`api/miniprogram.py`、`api/writing_library.py`、`services/writing_assignments.py`、`tests/test_writing_library_routes.py`、本两交接；6 untracked入口：`services/web_practice_tasks.py`、`services/web_practice_reporting.py`、`tests/test_miniprogram_web_practice.py`、`tests/test_parent_web_practice_report.py`、`docs/design/web-practice-parent-results-20261026/`（审阅/补丁/哈希）、`.tmp/`（发布树原文冻结/本轮验证）。五个运行文件SHA保存在审阅目录。无schema变更，无新迁移。
- **固定小程序树** `/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`、本地origin/main behind61；原75 modified/34 untracked入口，现76/35。仅叠加学生home/task三文件、家长task-detail三文件、家长home WXML共10前端文件，新增 `tests/test_web_practice_client.js`，另滚动更新两份交接。原精听/数字/词汇改动不变；更新交接前101无关脏文件SHA全部一致。完整原dirty路径与SHA、目标原文见后端树 `.tmp/client-before/`，可交接的清单/增量patch在审阅目录，禁止把旧固定树后端代码当本轮后端。
- **桌面资料树** `/Users/zhouxin/Desktop/studytracker` 保持 `main@6ded77d24586327ad94e151e172ae4811b4a2eed`，fetch后behind83，仍7 modified/22 untracked入口；既有业务/数据/素材全部保留，本轮只滚动两份交接。原modified/untracked路径用途见本文件历史基线及现git status，未pull/切分支。三个树成果必须分开看。
- 验证：后端13测试文件组合 **172 passed/31 subtests**；覆盖真实网页start/finish/专项submit→家长API、权限/隔离、绑定重放/并发、日期门禁、Task/PlanItem别名写入禁止。独立复审复现并关闭PlanItem备用入口绕过，最后独立20 passed/23subtests无新阻断。小程序实际固定树Node **185/185**，最终家长首页一行标签追加后窄集 **11/11**；3JS语法、4WXML官方编译、整包WXSS、Ruff、Python3.10语法及diff检查通过。所有精确命令、计数、SHA和限制见[本轮验收记录](/Users/zhouxin/.codex/worktrees/web-practice-parent-results/studytracker/docs/design/web-practice-parent-results-20261026/README.md)；后端组合必须在实施树用主资料树`.venv/bin/python`、`TZ=UTC`运行，不能用旧发布树后端替代。
- **发布/下一步**：本轮全部仅本机可见，未commit/push/deploy，未上传/提审/发布小程序；已有生产功能仍是aa394ef0。本轮未验证完整微信GUI、真机或新后端线上联调，旧精听250ms模型问题仍保留，不能宣称整包已正式验收。先获用户明确发布授权，核最新远端后发布本轮后端，再从唯一固定小程序目录编译/真机验写作、听力/阅读专项和家长结果，由用户手动上传发布。没有新增数据库迁移需求；不要回填旧写作关联或把自主练习猜成某次布置成绩。

## 2026-10-25 模考成绩明细入口已部署

- 用户明确要求“部署上线吧”。工作树 `/Users/zhouxin/.codex/worktrees/mock-exam-detail-entry/studytracker`、分支 `codex/mock-exam-detail-entry`，从 `origin/main@1de662f0` 建立。业务提交 **`aa394ef09da2e1e84d71df71dc6b5439ee436857`** 已非强制原子推送 main 和任务分支；只改 `templates/admin/mock_exams_index.html`。本交接与 WORKLOG 用随后独立 `[skip ci]` 文档提交同步，最终文档 HEAD 看 git log。旧 Desktop 主树 `main@5a142e86` 既有脏内容保留，未切分支或覆盖。
- 根因：50 场模考撑高 grid，操作区 `margin-top:auto` 把唯一复盘按钮推到约 3570px。修复为模考页局部 `margin-top:0`、模考名称直链现有成绩页、主按钮“查看成绩明细”和同步操作说明；不改全局布局、后台权限/判分、数据库 schema 或小程序。
- 本地原验证 Node 后台结构 3/3、Python 模板 7/7、Chrome 合成 50 场桌面和 390×844 窄屏通过。发布前独立复审一致，`git diff --check`、`node tests/test_dictation_spell_queue.js` 均 exit 0；使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_miniprogram_guest_access tests.test_miniprogram_dictation_grouping tests.test_inventory_toefl_materials tests.test_organize_toefl_materials tests.test_extract_toefl_answer_keys tests.test_map_toefl_answers_to_practice_docs tests.test_import_toefl_official_reading tests.test_reading_vocab_grading tests.test_stats_utils -v` → **68 tests OK**。未跑全量 ML 套件。
- [主线 CI 40172013242](https://github.com/KB77GG/studytracker/actions/runs/40172013242)、[任务 CI 40172013298](https://github.com/KB77GG/studytracker/actions/runs/40172013298)、[Deploy 40172013321](https://github.com/KB77GG/studytracker/actions/runs/40172013321) 顶层均 success；test/拼写门禁全过，仓库 advisory Ruff job 仍有既有失败，未改 Python。GitHub 连接器 commit runs 只查询 PR 触发运行，push 运行列表使用 gh，具体 jobs 使用连接器复核。
- 生产 HEAD **aa394ef0**，模板 SHA-256 **`cd5fae7fa24b612a17d155cbd384c380d2e8a48181f6ffd11fd71460ce5d4464`** 与本地一致，tracked clean。服务自 **2026-10-25 15:14:48 CST** active/running，NRestarts=0；`127.0.0.1:5002 / workers=1 / gthread / threads=6`。本机回环与公网 `/login` 均 200，重启后 warning 及以上 journal 无记录。发布沿既有自动脚本（含既有迁移步骤）；本轮无新增迁移、手工数据库操作、答题提交或学生通知，未审计生产库前后差异。
- 线上 Chrome 1440×727：50 个名称直链，“查看成绩明细”按钮 top=525.4px / bottom=565.4px，首屏可见；点击已有模考名称进入正确成绩页，再点复盘到达逐题页面，16 组学生答案/正确答案表头存在。验收使用独立标签页，未点击换口令/停用；用户原标签页保留当前查看的成绩列表。小程序未改、未上传/提审/发布。
- 临时本地合成服务 5097 已停止，脚本及截图位于 `/tmp/studytracker-mock-detail.2vQipm/`；线上截图 `deployed-desktop.png` 含真实页面内容，只保留本机，不加入 Git。业务及这两份交接均已发布/同步后，无本任务待发布源码或阻塞项；下一步正常使用观察。

## 2026-10-24 数字听写后台已部署，小程序待另一台电脑发布

- 发布工作树 `/Users/zhouxin/Documents/Codex/2026-10-24/task-2/numeric-dictation-release`，分支 `codex/numeric-dictation-release`，从最新主线 `99dc19ad` 建立干净目录；只复制已测后台 5 运行文件+4 测试文件。业务 **`1cac6c0ce3544dbc7d982f24885da652ad29725c`** 已非强制原子推送 main/任务分支，生产实际 HEAD 与五文件 SHA 全匹配。候选树 `numeric-dictation-fix@9ae4ed9a` 原有 9 modified/7 untracked 为本任务上一轮内容，保留；旧 Desktop 脏树不动。此后仅以 `[skip ci]` 文档提交同步交接/证据/待发前端补丁，最终文档 HEAD 看 git log。
- CI `40105560862` / `40105560891` 与 Deploy `40105560898` 全 success。生产服务 2026-10-24 23:08:23 CST 起 active、NRestarts0、5002/单 worker/gthread/6 threads，login200，音频验收后 warning/error journal0。一致性备份 `/root/backups/studytracker/numeric-dictation-20261024T150621.422224Z/app.db`，212156416 bytes、SHA `e6bf28a400000b588843ba2b504483d5c9bb8651f061f8a4382bedfa8d0b59f3`、quick_check ok；不在Git保存真实库。
- 原三本 book199/200/201 的2511条/259章已上线。本次生产只读建题2511全过，旧英文过滤142条全覆盖。新数字-only/部分范围/混合及四goal兜底、已有任务冻结已测；本地205 passed/206 subtests，生产Python3.10内存SQLite20 tests OK。未创建学生任务/作答/通知，词书/词条/task摘要不变；期间3条其他词库正常新作答引起对应学习状态更新，冻结题目/标准答案不变，无删除。不能把活跃库说成逐字不变。
- 真实音频7样例HTTP200、完整解码及本机afplay全通过，离线Whisper small内容核对吻合（号码前导零/日期/小数等）。6条新DashScope缓存与HTTP哈希相同，金额1条使用已有绑定录音；没有全库预热或新服务。初次沙盒播放器失败，正常设备权限后7项exit0；无安全配置更改。**没有人工主观听感评价**，未做微信真机真实学生提交。
- 小程序本次未上传/提审/发布。用户确认待发代码在另一台电脑桌面，后天处理；该机实际目录和Git状态待核。旧学习页可接受numeric的audio_to_en/原生字符串/冻结音频URL，仅提示旧；自主复习基线 `miniprogram/pages/student/vocabulary-review/index.js:187` 错用未定义 `attempt_id`，而175行声明 `attemptId`，非空答案提交时抛ReferenceError且未发请求。补为 `attempt_id: attemptId`，与两页提示和8项行为测试打入 `docs/design/numeric-dictation-20261024/client-pending.patch`，本发布树apply --check过，未应用。实际线上小程序包版本未核；若同基线，自主复习仍阻断，不能宣称全部入口可用。
- 详细复现/发布步骤/音频表/结构化证据/兼容回滚均在 `docs/design/numeric-dictation-20261024/README.md`。回滚包仅关闭新题生成并保留numeric读取/判分/反馈/音频，134 passed/198 subtests及8冻结快照三项专项通过；未执行回滚，不得直接回旧代码/恢复旧DB。下一步在另一台电脑核现有脏变更、应用前端增量、11项Node回归、微信开发者工具发布并真机验学习/自主复习。后台已经完成，无需再触发部署或给学生推送。

## 2026-10-23 词汇范围校验与老师端书末提醒已上线

- 用户明确要求“把那部分修复上线”。工作树 `/Users/zhouxin/.codex/worktrees/vocabulary-load-error/studytracker`、分支 `codex/vocabulary-load-error`；原基线 `e5f40bcc`，发布前 fetch 并 rebase 到 `170add3e`，保留前一任务的姓名筛选修复。业务提交 **`9ae4ed9a3a58838beded8850258b313f4be72e43`** 已非强制原子推送任务分支及 main；本交接与 WORKLOG 随后以 `[skip ci]` 纯文档提交同步，准确文档 HEAD 以 `git log` 为准。旧脏主树未切分支、未覆盖。
- 本次业务提交仅 7 文件：`app.py`、`templates/tasks.html`、`services/dictation_assignment_range.py`、`services/vocabulary_group_learning.py`、`tests/test_task_assignment_routes.py`、`tests/test_vocabulary_group_learning_api.py`、`tests/test_dictation_range_hint.js`。老师布置到书末时提示换书或手动选复习范围；超界/反向/空词库/无效数字在创建 Task/PlanItem 前被拦截，并显示实际最后词序号。范围按真实 sequence 校验，不静默截断、不自动换书、不修改既有任务。学生空队列 API 保留原 409/error code，增加可操作 message 和 retryable=false。
- 部署前重跑：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_task_assignment_routes.py tests/test_vocabulary_group_learning_api.py tests/test_task_assignment_history.py tests/test_task_assignment_deduplication.py tests/test_vocabulary_group_learning.py tests/test_task_date_gate.py tests/test_miniprogram_vocabulary_learning.py` → **118 passed / 10 subtests passed**。`node --test tests/test_dictation_range_hint.js tests/test_tasks_workspace_structure.js tests/test_tasks_filter_input.js` → **16 passed**；`node tests/test_dictation_spell_queue.js` exit 0；CI 同款 9 模块 unittest **68 passed**；新 service/两 Python 测试 Ruff 与 diff check 通过。group service 的旧 I001 未扩大。
- [主线 CI 39877445261](https://github.com/KB77GG/studytracker/actions/runs/39877445261)、[任务分支 CI 39877445165](https://github.com/KB77GG/studytracker/actions/runs/39877445165)、[Deploy 39877445234](https://github.com/KB77GG/studytracker/actions/runs/39877445234) 均 success。生产 HEAD **9ae4ed9a**，服务自 **2026-10-23 08:20:12 CST** active/running，NRestarts=0，`127.0.0.1:5002 / workers=1 / gthread / threads=6`，部署后 error journal 空。自动部署执行原有迁移脚本，本次没有新增 schema/迁移或手工业务数据写入。
- 发布前使用 SQLite backup API 从只读连接创建私有备份 `/root/backups/studytracker/vocabulary-range-20261023-9ae4ed9a/app.db`，206,819,328 字节，SHA-256 `7a1fcbb77cb4a1c7e0ba6de984819ca40eeafaf0fea7409e6d785b19f84e4a5a`，quick_check=ok，目录0700/文件0600。备份只在服务器，含真实数据，不能提交；后续有新答案时不能直接覆盖恢复。代码回退基线为 `fc07c1c7cd7844c9a245b8507812e7403276d97d`，不得因此回滚学生新数据。
- 生产 Python 3.10 轻量 Flask + 模型 + **只读** SQLite 验证：真实《wl 库 3-2》144–174 返回“最后一个词的序号为143”，121–143合法；最近越界历史得到 exhausted=true / next_start=null。使用仅保留在进程内的临时 staff 会话进行 5002 `/tasks?period=month&page_size=10` GET：200、2.773秒，真实渲染含正确书末提示、中文发布错误和保留的查询按钮；未发送发布 POST 或真实学生队列 GET。公网 `/login` 200。三项原任务、关联 PlanItem 和既有 settled review 与备份逐字段一致；当前库 quick_check=ok、foreign_key_check=0。
- 本机/服务器六源码 SHA 一致：app.py=`d93702683580c54eb9377e4bffbc9090e1ec19e059c3471de3ea923fb7691661`；新 range service=`ad88e0b292780b550719cda868a0a9d7f2cda53c9978e5034ab3bed9dfdf4c8e`；group service=`b0e870765bf327b78f39866244208aeb9f758454d882d6636ae2c371d2692c22`；tasks.html=`29a88ac888c96d3b5c34c83ce6a1f965a5c914b3f0f4612125a84aa349f50e28`；既有 workspace JS=`ff90548b504cf1fbfcbbc3e1edd665c51423379d4cb6a7929d39b6cff81b957e`、CSS=`c6a1c6db608fb2afc15dec2f1acf5a1ea8844da4d1087db5234a2b164f6e74ca`。
- 小程序候选 **没有纳入本次业务提交或上传/提审/发布**。仍仅本机 3 modified：`miniprogram/pages/student/vocabulary-learning/index.js/.wxml/.wxss`；1 untracked：`tests/test_vocabulary_learning_load_error.js`。它们与发布前备份哈希逐字一致。正式 `/Users/zhouxin/Desktop/studytracker-release` 仍不在本机，不能从本主线目录全量上传；应从实际发布机器找回源码，移植空范围提示与按钮 flex 修复，再完整编译/真机验收。老师网页提醒和后端拦截已经生效，不依赖这次小程序发版。
- 临时本机副本与只读验收脚本位于 `/private/tmp/studytracker-vocab-deploy-n3iufts7`，不含生产数据库或会话令牌。rebase 时精确暂存的四个客户端文件已恢复并验 SHA；两份交接冲突已合并保留双方记录。所有业务/交接已推送后，只有上述小程序候选仍仅本机。
- 未完成的业务决定：用户确认了词书但没有指定新的有效词汇范围；原无效任务保持不变，不可误报为学生已经能做旧任务。下一步按教师安排选择 1–143 内复习范围或换书，再处理原任务；本轮不发送额外通知，不创建提醒自动化。完整微信运行时/iOS/Android验收仍待前端源码找回后进行。

## 2026-10-23 词汇任务仍失效的只读复核

- 本工作树仍为 `codex/vocabulary-load-error@e5f40bcc`，既有 10 modified / 3 untracked 保留；本轮只更新两份交接文档，不改业务代码，未重复跑无变化的测试。生产已由另一个任务部署至 `fc07c1c`（任务姓名输入修复），`app.py` 仍使用无界 end+1 建议，group service 仍返回旧空词汇错误，本次词汇修复没有上线。
- 匿名化历史证据：同一反馈对象在 10 月 19 日完成《wl 库 3-2》121–143；10 月 20、21、22 日的三个任务都配置为 144–174，状态 pending、实际选词数全部为 0；词书范围仍是 1–143。这确认同一越界范围被连续布置，而非“单词重复作答导致编号自动累加”。第一个越界起点与 end+1 自动建议一致，数据库本身不能证明每次通过哪个界面动作提交。
- 生产 journal 进一步对应 10 月 22 日新任务：22:18:31 CST preflight 200，随后的 queue 在 22:18:31/33/35/36 均返回 409、45 字节，与旧 `empty_vocabulary_task` 响应一致，确认最新反馈仍是同一类空范围问题。
- 用户补图已确认《wl 库 3-2》，但没有给出新的有效范围，也未授权提交/推送/上线；不能推断为整本或下一本书。原任务和复习记录保持原样，前次自主复习仍 settled。后续应按教学意图选本书有效复习范围，或换书继续新词；本地修复与发布源码缺失边界仍见下节。两份交接仅本机可见。

## 2026-10-22 词汇范围越界导致小组学习失败（仅本机候选）

- 工作树 `/Users/zhouxin/.codex/worktrees/vocabulary-load-error/studytracker`，分支 `codex/vocabulary-load-error`，基线/HEAD `e5f40bcc`（完整值以 `git rev-parse HEAD` 为准），从已 fetch 的 `origin/main` 建立，开工干净。当前所有修复未 commit/push/deploy。旧主树 `/Users/zhouxin/Desktop/studytracker` 仍为 `main@5a142e86`、ahead 1 / behind 144；原 2 modified 和 21 untracked 入口未改，只刷新远端引用。
- 只读生产日志与 SQLite（`mode=ro`、`PRAGMA query_only=ON`）确认：2026-10-21 21:08:50 CST 自主复习结算成功，21:08:52 起及截图对应 21:09:42 的小组队列持续返回 409。匿名化根因是指定《wl 库 3-2》144–174，而实际只有 1–143，选词数 0、未创建 learning flow；已结算 review 保留。生产 HEAD `5e7d3d6`，tracked clean。没有调用真实学生的可写队列 GET、代答、改任务、写生产库或重启服务；学生身份、任务 ID、令牌和答案不写本交接。
- 根因链：教师端范围建议直接取上次 end+1，书末仍会建议无效起点；任务发布未验证实际词库范围；客户端把 `empty_vocabulary_task` 统一显示为重试错误；纵向错误面板中的按钮使用 `flex:1` 导致拉长。
- 新增 `services/dictation_assignment_range.py`：按实际 sequence 校验词书存在、整数/正序/上界/非空，不信任缓存 word_count，不静默截断；按最新布置和真实序号生成有界续学建议（支持序号空洞）。`app.py` 仅接入校验并用 helper 替换原 hint 循环，在创建 Task/PlanItem 前返回带中文 message 的 400。`templates/tasks.html` 显示书末提示、清掉自动填入的失效起点、保留手选复习范围，发布错误优先展示 message。
- `services/vocabulary_group_learning.py` 保留 409/原 error code 并增加 `retryable=false` 和明确 message。主线小程序学习页 JS/WXML/WXSS 将空范围显示为联系老师并返回任务，网络故障仍可重试；按钮设为 `flex:none`，横向导航原有专用 flex 规则保留。
- 未提交 tracked：`app.py`、`templates/tasks.html`、`services/vocabulary_group_learning.py`、`miniprogram/pages/student/vocabulary-learning/index.js/.wxml/.wxss`、`tests/test_task_assignment_routes.py`、`tests/test_vocabulary_group_learning_api.py`、本文件、`docs/WORKLOG.md`。未跟踪：上述新 service、`tests/test_dictation_range_hint.js`、`tests/test_vocabulary_learning_load_error.js`。仅这些文件属于本轮。
- 验证（cwd 为本工作树）：`TZ=UTC PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_task_assignment_routes.py tests/test_vocabulary_group_learning_api.py tests/test_task_assignment_history.py tests/test_task_assignment_deduplication.py tests/test_vocabulary_group_learning.py` → **90 passed / 10 subtests passed**。修前两主要测试文件 **31 passed**；新增回归覆盖 144–174/143 词、部分越界、空结束、负/反向/非法值、序号空洞、最后一词可发布、不产生 Task/PlanItem/flow/record，以及书末建议。
- `node --test tests/test_dictation_range_hint.js tests/test_vocabulary_learning_load_error.js tests/test_vocabulary_feedback.js tests/test_tasks_workspace_structure.js` → **11 passed**。学习页 `node --check`、微信官方 `wcc -o /dev/null` WXML / `wcsc -lc -o /dev/null` WXSS 编译和 `git diff --check` 通过。新 service 和两个 Python 测试 Ruff 通过；`services/vocabulary_group_learning.py` 仅 I001 import 排序告警，已用 HEAD 原文 stdin 检查确认是既有问题，未改无关导入。
- **重要发布边界**：本机不存在历史固定发布树 `/Users/zhouxin/Desktop/studytracker-release`，也不存在此前“忘了”前端候选树 `9ee5`；主线学习页不包含截图中的诊断编号和若干已上线客户端增量。因此这三个前端文件只是基于主线的最小补丁候选，**不可把整个主线小程序目录直接当成最新发布包上传**。须先找到另一台机器上的真实发布源码，精确移植改动、编译和真机验证。当前没有完整微信运行时/iOS/Android验收。
- 待办：用户补图确认原词书为《wl 库 3-2》，有效范围仍未指定；不能自行推断成整本、下一本书或修改日期/成绩。获得正确意图后再准备该任务的精确更正（保持既有复习记录）；如需上线，按用户明确授权提交/推送后端，前端从真实发布源码手动发版。本轮没有生产 schema 变化或迁移，所有代码和交接仅本机可见。

## 2026-10-22 任务姓名输入跳屏与筛选重置（已上线）

- 用户报告姓名输入中断、记录不显示，随后明确要求上线。独立工作树 `/Users/zhouxin/.codex/worktrees/task-name-filter/studytracker`，分支 `codex/task-name-filter`，基线 `e5f40bcc4bea6a56e166902d4bb1bfd746c5912b`。接续时仅本任务的三文件未提交改动；完成剩余旧事件移除并新增行为回归后，业务提交 **`fc07c1c7cd7844c9a245b8507812e7403276d97d`** 已原子、非强制推送到任务分支及 main。旧主树 `/Users/zhouxin/Desktop/studytracker` 的既有未提交内容未触碰。
- 根因：姓名与顶部搜索框 `input` 停顿 350ms 就 `location.assign`，中文组字/连续输入会被整页跳转打断；组合查询同时保留顶部搜索词及精确日期，而旧重置遗漏顶部 `q`。现在输入只更新本地候选，选中候选、回车或点击新增“查询”才提交；composition/keyCode 229 不触发提交或候选选择。类别/状态/日期仍即选即查，重置清除全部筛选词；保留所选周/月/年范围及每页数量，页码回到 1。空结果提示说明日期和组合筛选限制。
- 代码仅 `templates/tasks.html`、`static/js/tasks_workspace.js`、`static/tasks_workspace.css`，新增 `tests/test_tasks_filter_input.js`。`node --test tests/test_tasks_filter_input.js tests/test_tasks_workspace_structure.js` → **13 passed / 0 failed**；`node --check static/js/tasks_workspace.js`、`node tests/test_dictation_spell_queue.js`、借用 Desktop `.venv/bin/python` 的 Jinja `Environment().parse()` 和 `git diff --check` 均通过。行为测试还加载模板旧筛选块（若重现）以捕获双重监听回归。
- [CI 39760251182](https://github.com/KB77GG/studytracker/actions/runs/39760251182) / [Deploy 39760251251](https://github.com/KB77GG/studytracker/actions/runs/39760251251) 均 success。生产运行 HEAD `fc07c1c7`，tracked clean；服务自 **2026-10-22 18:04:29 CST** active/running，NRestarts=0，配置 `127.0.0.1:5002 / workers=1 / gthread / threads=6`。5002 `/login` HTTP 200；部署后 error journal 无条目。
- 本机与生产三个源文件 SHA-256 一致：tasks.html=`dd8b176e232f4683ad5b578ff7ea11569d48782fa4f9aa0076b34234c702b65d`；JS=`ff90548b504cf1fbfcbbc3e1edd665c51423379d4cb6a7929d39b6cff81b957e`；CSS=`c6a1c6db608fb2afc15dec2f1acf5a1ea8844da4d1087db5234a2b164f6e74ca`。公网 JS/CSS 同哈希。Chrome 实测输入拼音后跨工具停顿仍保持焦点和值、姓名查询及候选选择返回目标学生 8 条记录、顶部搜索 Enter 可得空结果、重置后 q/student/date 均清空且恢复 390 条本周任务。用户原标签已打开清除额外条件的目标学生列表。证据截图仅本机 `/Users/zhouxin/.codex/visualizations/2026/10/22/01a16307-6c9a-78b3-a24b-7978163499c4/task-name-filter-live.png`，不提交学生界面截图。
- 没有改业务 Python/schema、生产配置或小程序，没有手工业务数据写入；自动部署执行既有标准步骤。中文 IME 事件序列已用 Node 模拟验证，未做真实操作系统输入法候选窗、Safari/移动端真机验收。本交接与 WORKLOG 另以 `[skip ci]` 文档提交同步，业务代码已上线；最终文档 HEAD 以 git log 为准。下一步正常使用并观察真实中文输入，查历史记录时明确调整日期/周月年范围。

## 2026-10-22 ICP 备案页脚整改（已推送并部署）

- 用户要求处理阿里云备案风险，随后明确授权提交并推送 main。Chrome 备案控制台确认 `studytracker.xin` 的问题是底部缺少正确备案号或工信部链接；网站号 **苏ICP备2025214908号-1**，主体号不带 `-1`。控制台截止 **2026-10-23 00:00 CST**，短信为 09:00，已在更早期限前完成。阿里云页面说明到期自动复查；本轮尚未取得复查通过结果。
- 独立工作树 `/Users/zhouxin/.codex/worktrees/icp-footer/studytracker`，分支 `codex/icp-footer`，干净基线 `cc6323e0cfa85342a34711480eac9def9c3fefaf`。业务提交 **`5e7d3d675af318e18e5fd2b8e7d79a2d332adb13`** 仅含 `templates/base.html`、`templates/auth/_entrance_shell.html`、新增 `templates/_icp_footer.html` 三模板，已非强制推送 `origin/main`。本交接及 WORKLOG 另以纯文档 `[skip ci]` 提交同步，准确文档 HEAD 以 `git log` 为准。旧主树 `/Users/zhouxin/Desktop/studytracker` 既有脏内容未改，仅刷新远端跟踪引用。
- 普通 HTML 页脚显示完整网站号，链接 `https://beian.miit.gov.cn/`，新窗口加 `noopener noreferrer`。覆盖公共基础页、登录/课堂/学生入口共享认证壳和后台。先于 16:42 CST 热更新确保及时整改，旧模板备份 `/root/backups/studytracker/icp-footer-20261022-164219/`；正式自动部署于 **16:52:36 CST** 重启服务并将三模板纳入版本控制，后续部署不再丢失引用。
- [CI 39750969543](https://github.com/KB77GG/studytracker/actions/runs/39750969543) 与 [Deploy 39750969448](https://github.com/KB77GG/studytracker/actions/runs/39750969448) 均 success。生产 HEAD 为 `5e7d3d675af318e18e5fd2b8e7d79a2d332adb13`，tracked clean，原 17 个 untracked 备份/静态快照/调度入口保留；service active/running，NRestarts=0。
- 验证：三模板 Jinja 语法通过；匿名/已登录 base 和共享 entrance shell 三种渲染各有一个正确链接。正式部署后 5002 的 `/`、`/login`、`/classroom`、`/practices`，以及公网 HTTP/HTTPS 主域名与 HTTP www 入口，**7 个 GET 全部最终 200**，编号与 href 均正确。Chrome 已检查登录页可见页脚，并点击抵达工信部 `https://beian.miit.gov.cn/#/Integrated/index`。`git diff --check` 通过。
- 生产与本地 SHA-256 一致：`_icp_footer.html`=`8fd4f7eff188f72da2fc6ec21df73e422984531707e77f67b94234ef8f1b2651`，`base.html`=`e92fd46e1b6d527b959789d3efb9ce3f7acc6b352cfbf16694147986897a9faa`，`auth/_entrance_shell.html`=`fc988098b4e573cb55763df1797b932edc401b69e1f7e98d992dfcea588aa36c`。截图 `/Users/zhouxin/.codex/visualizations/2026/10/22/01a162bd-1745-7fc0-8ddf-a976b885692f/icp-footer-live.png` 仅本机；生产旧模板备份仅服务器。
- 本轮未修改数据库/schema、业务 Python、生产配置或小程序；未上传/提审/发布小程序。既有自动部署会执行其常规迁移脚本，本轮没有新增迁移或人工业务数据写入。剩余外部事项是阿里云到期自动复查；没有申请延期、提交虚假通过声明或创建监控自动化。

## 2026-10-15 词汇“忘了”后端已上线，小程序待用户上传

- 后端实施树 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker`，分支 `codex/vocabulary-forgot-button`，已审基线 `14b665cdec243615d50baa8e1b55abf3fdd0e29c`，业务提交 `3990007cd8ab36eb2eff918153c244487499b9d2` 已非强制原子推送到任务分支和 `origin/main`。该提交只含 9 个后端源、5 个 Python 测试和 `docs/design/vocabulary-forgot-backend-deployment-20261015.md`；没有提交隔离前端候选。随后本交接、`docs/WORKLOG.md` 和部署报告以 `[skip ci]` 纯文档提交同步，准确文档 HEAD 以 `git rev-parse HEAD` 核对。开工前本树 13 modified/5 untracked 入口（51 个未跟踪文件）；业务提交后代码已提交，文档提交后仅 `docs/design/vocabulary-forgot-button-implementation-review-20261010.md` 与整个 `docs/design/vocabulary-forgot-client-candidate/` 两个未跟踪入口仍仅本机可见，后者保留锁定前端补丁与基线备份。旧脏主树 `/Users/zhouxin/Desktop/studytracker` 未触碰。
- [部署报告](design/vocabulary-forgot-backend-deployment-20261015.md)记录 9 个源码 SHA、精确命令、生产备份、迁移、测试、CI/Deploy 与回滚入口。提交前本树 `TZ=UTC PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_migrate_vocabulary_forgot_response.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_group_learning_api.py tests/test_vocabulary_autonomous_review.py tests/test_vocabulary_mastery.py tests/test_dictation_review.py tests/test_miniprogram_parent_report.py tests/test_miniprogram_vocabulary_learning.py tests/test_task_date_gate.py tests/test_vocabulary_review_performance.py` → **173 passed / 2 subtests passed**；`node tests/test_dictation_spell_queue.js` 和 `git diff --check` exit 0。生产 Python 3.10.12 先通过脚本编译与合成 SQLite 的 inspect/backup/migrate/verify 流程，无真实学生写入。
- 生产真实库 `/root/apps/studytracker/app.db` 于 2026-10-15 09:28:56–09:29:03 CST 短维护窗口先备份至 `/root/backups/studytracker/vocabulary-forgot-20261015-14b665cd/app.db`（190,242,816 字节，SHA-256 `c8572b2fd6e3670282f919352bec01701528f407eccd18df16730a31d3e8997a`，目录 0700/文件 0600、`quick_check=ok`），再运行已审迁移脚本显式补四表五列。五列均 `NOT NULL=1`、默认 `answer`、NULL=0；四张迁移表原列全部逐行一致，另 `task.accuracy/completion_rate`、学习和自主复习结算 `result_json` 逐行未变；外键错误 0。备份只在服务器，含真实数据，不得放进仓库；后续有新写入时不得直接用旧备份覆盖当前库。
- [CI `38666056690`](https://github.com/KB77GG/studytracker/actions/runs/38666056690)、[Deploy `38666056649`](https://github.com/KB77GG/studytracker/actions/runs/38666056649) 均 success。生产 `/root/apps/studytracker` 的业务运行 HEAD/`origin/main` 为 `3990007cd8ab36eb2eff918153c244487499b9d2`，tracked clean，17 个既有 untracked 入口保留；9 个运行时/迁移源码 SHA 与已审候选一致。服务自 09:31:36 CST active，`NRestarts=0`，`127.0.0.1:5002`、单 worker/gthread/6 threads；`GET /` 302、未认证复习 GET 401、自 09:30 起 error journal 0。上线后数据库 `quick_check=ok`、外键 0，五列约束不变；生产 Python3.10 合成探针确认 `forgot` 可识别、旧客户端缺字段默认 `answer`，无 app/DB/真实学生 HTTP 写入。
- 固定前端工作树 `/Users/zhouxin/Desktop/studytracker-release` 仍是 `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，补丁 11 路径已在本机合入；原 75 modified/28 untracked 入口变为 75 modified/30 untracked 入口（展开 31 文件），此前 Node 49/49、JS/WXML/WXSS 官方编译通过。本次后端部署未复制、提交、上传、提审或发布小程序。下一位 agent 先核两树实际 Git 状态，再指导用户从唯一固定目录 `/Users/zhouxin/Desktop/studytracker-release/miniprogram` 手动上传；随后用 iOS/Android 真机做忘了/旧答题、恢复、分数与双端并发端到端验收。完整微信项目和真实新客户端在线联调仍未验证。

## 2026-10-14 词汇“忘了”前端合入固定发布树（仅本机，未发布）

- 后端实施树 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker` 仍为 `codex/vocabulary-forgot-button@14b665cdec243615d50baa8e1b55abf3fdd0e29c`；开工干净，本轮截至交接为 **13 modified / 5 untracked 入口（展开为 51 个文件）**，均为前述后端、测试、审阅包和交接文件，本次合入未把后端复制到发布树。固定发布树 `/Users/zhouxin/Desktop/studytracker-release` 仍为 `codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，落后 `origin/main` 49；合入前 **75 modified / 28 untracked 入口**，合入后 **75 modified / 30 untracked 入口（展开为 31 个文件）**。旧主树 `/Users/zhouxin/Desktop/studytracker` 未触碰。
- 从隔离候选的锁定 `CLIENT_INCREMENT.patch`（SHA-256 `b0e78d29593ab15c43bef76ab1a98609f6c1cf5d30d2e0c8219b9a7fdc216d9b`）仅合入 11 个路径：学生学习页与自主复习页各 `index.js/.wxml/.wxss`，共享 `miniprogram/styles/vocabulary-forgot.wxss`、`miniprogram/utils/vocabulary-forgot.js`、`miniprogram/utils/vocabulary-review-submit.js`，以及 `tests/test_vocabulary_forgot_client.js`、`tests/test_vocabulary_review_submit.js`。新增未跟踪文件是共享样式、忘记工具和忘记客户端测试；其中共享样式位于原已未跟踪的 `miniprogram/styles/` 目录，因此 `git status --short` 仅增加两个未跟踪入口。提交工具与其测试在发布树合入前已未跟踪，本次仅叠加审阅增量。发布树另仅更新 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`，原有其他脏文件不归本轮。
- 合入前 `/private/tmp/studytracker-forgot-release-before.json` 的 103 个既有脏路径与当前路径及 SHA-256 全一致，17 个来源与备份、3 个旧测试与备份均匹配 `SOURCE_SHA256.json`（SHA-256 `e31e99c56565fabbe328f670ae7a04ca6ff9419f10361da46b5e07bf73025c4a`），`git apply --check --whitespace=error` 通过。合入后 11 个目标文件逐字等于隔离候选，93 个非准许既有脏文件 SHA-256 均未变，也无额外脏路径；`git apply --reverse --check --whitespace=error` 通过。来源清单记录的是**合入前**基线，不再运行 `generate_patch.py` 或重生成补丁。
- 在固定发布树执行 `node --test tests/test_vocabulary_forgot_client.js tests/test_vocabulary_learning_client.js tests/test_vocabulary_review_navigation.js tests/test_vocabulary_review_submit.js` → **49 passed / 0 failed**；四个增量 JS 各 `node --check` 通过；微信开发者工具自带 `wcc -o /dev/null` 编译两页 WXML、`find miniprogram -type f -name '*.wxss' -print0 | xargs -0 .../wcc-exec/wcsc -lc -o /dev/null` 编译整包 WXSS 均 exit 0。后端此前在实施树 `TZ=UTC PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_migrate_vocabulary_forgot_response.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_group_learning_api.py tests/test_vocabulary_autonomous_review.py tests/test_vocabulary_mastery.py tests/test_dictation_review.py tests/test_miniprogram_parent_report.py tests/test_miniprogram_vocabulary_learning.py tests/test_task_date_gate.py tests/test_vocabulary_review_performance.py` → **173 passed / 2 subtests passed**；本次未重复运行后端测试。
- 两树改动均**仅本机可见**，未 commit/push；没有部署后端、执行生产数据库迁移或写入、微信小程序上传/提审/发布。本轮未读取生产状态，旧交接中的生产版本仅为历史。尚未做完整微信开发者工具项目编译、iOS/Android 真机、在线联调及生产验收。下一位 agent 先读两树状态与本节，再在固定目录做完整项目和真机验收；发布需先明确授权并备份真实生产 SQLite、显式迁移与核验四表五列、部署兼容后端，最后从固定目录上传小程序。

## 2026-10-10 词汇“忘了”按钮首版（本机候选，待原对话核验与合入）

- 实施工作树 `/Users/zhouxin/.codex/worktrees/9ee5/studytracker`；分支 `codex/vocabulary-forgot-button`；HEAD/基线 `14b665cdec243615d50baa8e1b55abf3fdd0e29c`，开工与本地 `origin/main` 一致且干净。开工既有未提交/未跟踪改动为零。本轮未 commit/push，全部本机可见。
- 只读前端来源 `/Users/zhouxin/Desktop/studytracker-release`，`codex/miniprogram-release@d03a2749eb99cde041cdae18305b624956d46e90`，本轮前后均为 **75 modified / 28 untracked**；其既有内容未改写。脏旧主树 `/Users/zhouxin/Desktop/studytracker` 为 `main@6ded77d2`，其未提交方案 `/Users/zhouxin/Desktop/studytracker/docs/design/vocabulary-forgot-button-plan-20261009.md` 已读取，主树未被本轮修改、pull 或覆盖。不同树的改动不能混称已合入。
- 本轮已修改且未提交：`models.py`；`api/dictation.py`、`api/vocab_review.py`、`api/miniprogram.py`；`services/vocabulary_group_learning.py`、`services/vocabulary_autonomous_review.py`、`services/vocabulary_mastery.py`；`tests/test_vocabulary_group_learning.py`、`tests/test_vocabulary_group_learning_api.py`、`tests/test_vocabulary_autonomous_review.py`、`tests/test_miniprogram_parent_report.py`；本交接和 `docs/WORKLOG.md`。本轮未跟踪新增：`services/vocabulary_attempt_reporting.py`、`scripts/migrate_vocabulary_forgot_response.py`、`tests/test_migrate_vocabulary_forgot_response.py`、`docs/design/vocabulary-forgot-button-implementation-review-20261010.md` 和整个 `docs/design/vocabulary-forgot-client-candidate/`（来源备份、隔离候选、11 路径增量补丁及测试）。无既有未知改动被覆盖。
- 功能：两条后端链路持久化显式 `response_kind=forgot`，空/部分输入、首答错误、原计分资格、组末有界再练、相关维度延期排程、自主复习原批次结算与恢复、旧客户端默认普通作答、无效材料隔离。服务端能力标识限制新按钮，稳定 attempt ID 与首答幂等恢复；自主复习状态 CAS 防交错重放重复消耗预算，组末再次忘记不会在本组追加相关题。现有 `/api/dictation/history` 回忘记类型和显示文案，家长旧明细识别忘了；老师词汇逐题入口尚不存在，首版未新增。固定发布候选的**两学生页**增量只保存在隔离补丁，**尚未写回固定目录**。
- 审阅包：[实施与迁移报告](design/vocabulary-forgot-button-implementation-review-20261010.md)、[前端增量说明](design/vocabulary-forgot-client-candidate/REVIEW.md)、[固定候选来源 SHA](design/vocabulary-forgot-client-candidate/SOURCE_SHA256.json)、[最小补丁](design/vocabulary-forgot-client-candidate/CLIENT_INCREMENT.patch)。补丁 SHA-256 `b0e78d29593ab15c43bef76ab1a98609f6c1cf5d30d2e0c8219b9a7fdc216d9b`、来源清单 SHA-256 `e31e99c56565fabbe328f670ae7a04ca6ff9419f10361da46b5e07bf73025c4a`；固定候选只读 `git apply --check --whitespace=error <补丁绝对路径>` 对 11 路径全部通过，仍 75 modified/28 untracked。
- Python 隔离 SQLite 验证：在本工作树执行 `TZ=UTC PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_migrate_vocabulary_forgot_response.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_group_learning_api.py tests/test_vocabulary_autonomous_review.py tests/test_vocabulary_mastery.py tests/test_dictation_review.py tests/test_miniprogram_parent_report.py tests/test_miniprogram_vocabulary_learning.py tests/test_task_date_gate.py tests/test_vocabulary_review_performance.py` → **173 passed / 2 subtests passed**。`TZ=UTC` 避免既有测试 fixture 在北京时间下午误建次日任务；未改产品日期门禁。本工作树没有 `.venv`，借用同项目 Desktop `.venv`；没有读写生产 DB。自主真实交错探针 `PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python /private/tmp/studytracker-forgot-autonomous-race-root.py` → exit 0、预算仍 1、首答 1 条。`py_compile`、目标 Ruff（`api/miniprogram.py` 有既有 4 个无关 F401）、`git diff --check` 均通过。后端独立复审聚焦 87 passed/2 subtests，未发现新缺陷。
- 前端隔离候选目录执行 `node --test tests/test_vocabulary_forgot_client.js tests/test_vocabulary_learning_client.js tests/test_vocabulary_review_navigation.js tests/test_vocabulary_review_submit.js` → **49/49**（新学生 35、旧导航 12、旧脚本各 1）。指定迟到按钮/键盘探针 `node /private/tmp/studytracker-forgot-late-event-review.js` exit 0；独立复审另复现旧输入/选项污染新题，新增四个用例修复前 0/4、修后 4/4，新题 POST 使用新答案。原协调对话新探针 `node /private/tmp/studytracker-forgot-queue-race-review.js` 原 exit 1（GET 空窗重复 POST、晚到 GET 回退新题），现在 exit 0；五个新交错回归 5/5 覆盖持锁、重叠 GET 旧成功/失败、GET 失败重试、deadline/unload。最新版只读复审又用独立 Node harness 确认双 GET 乱序与失败后重试正常，未见新本轮 P1/P2。JS `node --check`、官方 `wcc` 两页 WXML、`wcsc` 两页及共享 WXSS 编译退出 0；精确命令在前端说明中。故意注入的网络超时日志不是失败。
- 后端、数据库、服务器、外部服务本轮均**未部署/未写生产**；小程序**未上传/提审/发布**。历史生产版本与服务健康本轮没有重新验收。兼容迁移仅在内存/临时 SQLite 验证。将来发布前须先备份真实生产 DB，**显式迁移成功并核验四表五列，再部署新版服务**；启动补列可能吞掉异常，不能代替迁移验证。回滚可保留新增兼容列并退回旧代码/小程序；任何数据库恢复都必须先停写且考虑新答题数据。
- 未验证：完整微信开发者工具项目、iOS/Android 真机、两个真实终端并发、前后端在线联调、生产环境。原对话下一步从本审阅包及真实 `git status` 做最终核验，再按锁定 SHA 决定是否将最小前端增量精确合入固定发布树。旧纠正输入/按钮无同类事件身份校验是既有基线技术债，忘记动作不经过该路径。任何 commit、push、部署、生产迁移、微信上传/提审/发布仍须另有用户明确授权，不能由交接推定。

## 2026-09-17 题型专项跨日再次布置与历史记录（已上线，独立生产验收 GO）

- 工作树 `/Users/zhouxin/.codex/worktrees/86d7/studytracker`，分支 `codex/question-type-review-audio`，干净基线 `7b7e9fa2ec874a0f4d7b838250020ddb066a4115`；业务提交 **`675a34731d54410738a4499b0c55eaf349624d20`**（`fix: allow next-day question type reassignment`）已用非强制原子推送同步任务分支与 `main` 并部署。本条最终状态由随后 `[skip ci]` 纯文档提交同步，不再次部署。未触碰脏旧目录 `/Users/zhouxin/Desktop/studytracker` 或其他任务成果。
- 已完成：题型专项旧未完成任务在 `old_date < target_date` 时可直接再次布置；同日/倒序/缺失/非法日期仍保守阻断且保留既有显式人工复训覆盖。自动选题不再排除更早未完成题组，已提交/完成仍受保护；状态统一读取 Task/PlanItem/提交信号。新发布生成独立 Task/PlanItem/token/snapshot，旧快照、答案、成绩、提交与计时不改，幂等重试不重复创建。
- 昨日任务现可安全恢复题型专项的科目、标准题型、完整 group_ids、节奏、用时和备注；重复矩阵显示同一学生×题组的全部历史并使用服务端 `blocking/requires_confirmation`。老师可从昨日卡、矩阵和普通任务行打开无 token 的专项记录；未开始、仅计时/进行中、缺逐题记录的已提交/完成及正常已提交结果均有只读显示，GET 不创建 attempt。没有暴露 token、snapshot hash、答案 key 或内部截止字段。
- 验证：相关 Python **129 passed / 7 subtests passed**、Node **46 passed**；最后一项昨日卡 workflow 一致性调整后窄集 **23 passed**。目标 Ruff、py_compile、`node --check static/js/task_assignment_matrix.js`、`git diff --check` 均通过。独立首轮另跑 Python **101 passed / 2 subtests passed** + 旧链路 **31 passed**、Node **59 passed**；最终候选另跑 Python **41 passed**、Node 矩阵 **4 passed**，Reading/Listening 独立路由 probe 再次全过。5093 Chrome 最终通过昨日卡精确恢复、三条具体状态历史、同日确认/次日直发、内存库 3→4、旧记录不变、无 0 分只读草稿、北京时间 03:00 与任务列表直达，结论 **GO**。六个运行时 SHA 已锁定，完整值及命令见 `docs/QUESTION_TYPE_NEXT_DAY_REASSIGNMENT_EXECUTION.md`。
- GitHub Actions：任务分支 CI [35234417214](https://github.com/KB77GG/studytracker/actions/runs/35234417214)、主线 CI [35234417432](https://github.com/KB77GG/studytracker/actions/runs/35234417432)、Deploy [35234417419](https://github.com/KB77GG/studytracker/actions/runs/35234417419) 均为 **success**。test 与拼写门禁通过；advisory Ruff 只列仓库既有旧迁移脚本问题，本任务目标 Ruff 通过。
- 生产 `/root/apps/studytracker` 为 `main@675a3473`、tracked 干净，原 17 个 untracked 备份/静态快照/调度文件保留；14 个运行时/解析音频保护文件 SHA 均与候选一致，公网 matrix SHA 为 `e67a2d32…32378`。服务自 2026-09-17 22:34:34 CST 起 active，`NRestarts=0`；5002、`workers=1 / gthread / threads=6`、实际一主一 worker。SQLite 只读 `quick_check=ok`、外键 0，启动后 warning journal 0。
- 独立生产验收最终 **GO**：`/tmp/studytracker-reassignment-deploy-rhP5Sy/verify_runtime_reviews.py` 确认 Listening 12/12 解析/依据/片段、3/3 题组音频和 Reading 17/17 解析/依据均 200 / `read_only=true`，GET 前后 snapshot/hash/answers/results/submission/grade/duration 不变。`verify_staff_history.py` 以 SQLite `mode=ro/query_only`、服务器内存 staff 会话做 GET 与无写入 duplicate-history POST，四类无 attempt/saved draft 样本均通过 staff 200、匿名拒绝、未提交无成绩；同日阻断、次日放行无需确认、完整矩阵、任务中心入口、昨日 repeat 精确字段均正确，Task/PlanItem/attempt 整行前后不变且没有创建 attempt。正式生产未用真实学生执行发布写入；探针初版两处仅为临时字段/时间范围适配，未改业务或生产数据。
- 范围与现场：无 schema、题库、MP3、生产配置、小程序或微信页面改动，小程序未上传/提审/发布。5092/PID 45861 用户预览继续运行且 `/preview` 为 200；5093/PID 54517 已停止、两张验收标签已关闭。匿名本机验收材料仍在 `/var/folders/ly/2q45cg3x51zdj5g09p6p56gh0000gn/T/studytracker-reassignment-review-pfya96ut`，生产只读探针在 `/tmp/studytracker-reassignment-deploy-rhP5Sy/`。
- 下一步：业务与生产验收已完成，只观察真实网页反馈；若未来调整跨日政策，继续以任务目标日期为准，不要把次日 03:00 学生写闸门混入老师布置判断。

## 2026-09-17 Web 题型专项解析与听力片段（已上线，独立终审与生产验收 GO）

- 发布工作树 `/Users/zhouxin/.codex/worktrees/86d7/studytracker`，分支 `codex/question-type-review-audio`，干净基线为 `origin/main@df1463f9363996a2495477d5615935ada3e54e05`。业务提交 **`f881ef436c04c88ac15e287296009f5db39cd4da`** 已原子推送任务分支与 `main` 并部署；本条最终状态以随后 `[skip ci]` 纯文档提交同步。未从旧 Desktop main 发布，也未夹带其他工作树脏文件。
- 已完成：提交后恢复冻结题目的解析 / 答案依据；Listening 训练态题组范围、复盘逐题片段、终点自动暂停、单音频互斥和完整 Section 回退。运行时深拷贝派生，不改旧 / 新任务 snapshot、hash 或成绩；提交前继续去答案 / 解析 / 原文 / 逐题片段，考试节奏不暴露定位窗口。Reading 兼容真实题库数组形态的 `central_sentences`。
- 首轮独立审阅发现并已修复两项：一是冻结题目坐标不能和当前 sidecar 来源坐标直接数值重叠，现由坐标选冻结 transcript 证据，再以完整句 / 拆合句语义对齐当前 sidecar，并用 `source_order` 消歧；二是失效时间轴下原文行仍能触发 seek 且 `playFrom` 绕过时长校验，现原文只读、精听 / 听写禁用，`playFrom` 与片段播放共用可信媒体闸门。
- 第二轮独立复审已确认首轮两项、fallback 页和 Reading 页通过，同时发现 IELTS20 T1S1 Q2 冻结长句拆成两条 sidecar 后只保留后半句、漏掉 `roof`。现拆合句映射选择有新增词覆盖的有序 sidecar 行，并用 `SequenceMatcher(autojunk=False)` 要求组合文本完整覆盖冻结整行。最终合成 probe 进一步要求长铺垫后的短答案尾句不能因提前达标而丢失，且一题重叠的每条冻结 evidence 都必须成功映射；缺任一词或整行都回退。
- 时间基准：按当前资产选择 `sidecar_current` 或 `source_original`，不使用语义不一致的 `lyc_index`，也不再假定冻结 / 当前坐标同轴。同名媒体由 sidecar SHA 和每个已知版本的媒体 SHA / 大小 / 时长显式绑定；C20T1S1 本机纯对话轨选 `sidecar_current`，生产完整轨选 `source_original`，C21T3S1 原容器 / seek-index 重封装均选 `sidecar_current`。未知版本、缺失、改变、无语义证据或非法边界全部回退。没有新增或改动受版本控制的 MP3、题库 JSON、schema、生产配置。
- 审计：84 文件 / 336 Section 全部有可用时间轴；3,358 / 3,360 题和 656 / 658 题组可定位。每道可用题的每条冻结重叠 evidence，在当前 evidence 有序组合中的按词覆盖率必须为 100%；没有样例白名单。`ielts10_test2` S1 Q1 无冻结 transcript 重叠行、`ielts4_test3` S1 Q4 边界倒置，两题及对应组明确回退完整 Section。IELTS21 T3 Q1/Q2 为 `Northern Ferries` / `seven days a week`；IELTS20 T1S1 Q2 覆盖 `roof` 与 `need to book` 两段 66.84–81.48，Q6 只落 `Baxter Bridge` 189.24–193.88。实际媒体只读根是 `/Users/zhouxin/Desktop/studytracker/static/listening`。
- 验证：完整 Python **756 passed / 72 subtests passed**（临时挂载桌面仓已有 MP3 fixture 后通过，fixture 链接已清理）；最终相关 Python **66 passed / 19 subtests passed**、Node **92 passed**；目标 Ruff / 编译 / JS syntax / diff check 通过。独立终审另跑 Python **54 passed / 2 subtests passed**、Node **55 passed**，自建两个边界 probe、336 Section / 3,358 可用题的 100% 冻结词序覆盖、snapshot 不变和 336 个真实 MP3 `ffprobe` / 边界均通过。Chrome `roof` 从 64.160604 秒播放、83.682981 秒已暂停、duration 279.84，两条依据完整，console 空；最终结论 **GO**。证据在 `docs/evidence/question-type-review-audio-2026-09-17/`，详细命令和契约见 `docs/QUESTION_TYPE_REVIEW_AUDIO_EXECUTION.md`。
- 临时环境已清理：`127.0.0.1:5091` 已停止，本轮四个 worktree 媒体 symlink 均删除，没有覆盖桌面真实文件。桌面 `ielts20_test1_s1.mp3` 仍为 4,510,888-byte 普通文件，SHA-256 `ec0bc0dc1ab21bd1d18e6397a9c4b7978a292a66da8273c2637798dfa1c9dfa4`。
- 用户查看用新预览当前运行于 `http://127.0.0.1:5092/preview`，稳定无 token 入口为 `/preview/open/listening-practice`、`/preview/open/listening-review`、`/preview/open/reading-review`；入口页 200，三个跳转均已跟随到最终 200。三个虚构示例覆盖 Listening 训练、Listening / Reading 已提交复盘，后两者都含正确 / 错误 / 未作答；Chrome 已确认 IELTS20 T1S1 Q2 的 `roof` 完整原句、解析和有界片段，媒体时长 279.84 秒。
- 该预览仅使用 `tests/test_question_type_practice_routes.py` fixture、`sqlite:///:memory:` 和 loopback Flask 对 Desktop 音频的只读发送，不读写生产或真实学生数据，工作树没有媒体 symlink。隔离目录 `/var/folders/ly/2q45cg3x51zdj5g09p6p56gh0000gn/T/studytracker-user-preview-w25d9d1g` 内含 `preview.py` / `preview.log` / `preview.pid`；发布后旧 PID 42674 已停止，最终模块以 PID 45861 继续监听 5092，三个稳定入口 / health 和 C20 `dialogue_current / 279.84` 契约已复核。运行时 token 每次重启重建，不写仓库。服务需保留给用户查看；清理前先核对 PID 命令确实指向该绝对 `preview.py` 且监听 5092，再只停止该进程并删除该精确临时目录，不能删除 Desktop 源媒体。
- 发布前生产媒体只读审计覆盖 336 / 336 个文件；99 个整文件 hash 差异进一步做去容器 MP3 packet hash 后 99 / 99 内容一致。唯一实际不同的 canonical 音轨是 C20T1S1 的生产完整轨与本机纯对话轨；生产完整轨和保留原轨 packet 相同。多版本契约修复后，用生产实体只读临时副本验证 C20 自动选择 `source_original`，Q2 `roof` 两条依据为 107.285–121.925 秒；C21 自动选择生产 seek-index 版本，语义定位不变。临时副本已删除，生产未改；摘要证据已入执行报告 evidence。
- 独立发布复审已通过：候选 service / registry SHA-256 分别为 `6dfdb1469efefd1443e7bfef2713786108bf159bbea66c14758d61967c135192` / `1e460ddadbc0aac7e16c308397f9d6a7b26a6ea78240500eb14164fca2b22234`，与生产 Python 3.10 内存全库审计和已部署文件一致；独立五文件窄集 **56 passed / 2 subtests passed**。
- GitHub Actions：任务分支 CI [35202935845](https://github.com/KB77GG/studytracker/actions/runs/35202935845)、主线 CI [35202935884](https://github.com/KB77GG/studytracker/actions/runs/35202935884)、Deploy [35202935965](https://github.com/KB77GG/studytracker/actions/runs/35202935965) 均 **success**。test / 拼写队列门禁通过；advisory Ruff 仅报仓库既有旧脚本问题，本任务目标 Ruff 通过。
- 生产 `/root/apps/studytracker` 为 `main@f881ef43`、tracked 干净，原 17 个未跟踪备份 / 静态快照 / 调度库保留；服务自 2026-09-17 17:03:02 CST 起 active，`NRestarts=0`，5002 / workers=1 / gthread / threads=6 / 实际一主一 worker，Python 3.10.12。SQLite 只读 `quick_check=ok`、外键错误 0，部署后应用错误 0。9 个运行时哈希与候选一致，生产 C20 / C21 MP3 未变；运行时正确选择各自媒体版本和时间基准。
- 独立线上只读旧任务验证：Listening 12 题全部有解析 / 依据 / 片段且 3 个题组范围可用，Reading 17 题全部有解析 / 依据；两页均 200 / `read_only=true`，GET 前后 snapshot / hash / 已存作答 / 成绩 / 提交时间 / 计时不变。公网目录、Listening、Reading 均 200，三份静态资源 SHA 与候选一致且新增 JS no-cache；Chrome 三页控件、真实 C20 duration 436.218776 / readyState 4 / paused、console 空均通过。没有填写 / 提交 / 建任务或写学生数据。
- 发布状态：网页后端已 commit / push / deploy；没有 schema、题库、MP3、生产配置或小程序改动，未上传 / 提审 / 发布小程序。用户最终范围只保障浏览器刷题网页，并明确排除微信页面、小程序与微信内置 WebView；Safari 未单独验证，主观音频听辨未做。下一步只观察真实网页反馈。

## 2026-09-06 Web 题型专项执行复核与三页收敛已上线

- 独立工作树为 `/Users/zhouxin/.codex/worktrees/87b6/studytracker`，分支 `codex/question-type-web-refinement`，干净基线为 `origin/main@dbf781e51f2689052920b59459fd58f1a2265a26`。业务提交 **`b3fceb11f8e40314988e0ec4583b2fdc794fc104`**（`feat: refine web question type practice`）已原子推送任务分支与 `origin/main` 并部署；本条最终状态由随后 `[skip ci]` 纯文档提交同步。业务改动集中在 `services/question_type_practice.py`、`static/css/practice_shell.css`、两个共享 JS、Listening / Reading / 题型目录四个模板及相关测试；新增 scanner、四份测试、执行复核、根 `design-qa.md` 和 14 张参考 / 实际截图。题库 JSON、答案、评分、schema、生产配置和小程序均未改。
- 全库事实源 `scripts/audit_practice_markup.py` 覆盖实际可达 **558 文件 / 1,068 单元 / 2,452 题组 / 11,969 题**。修复三项共因：顶层 `collect` 的安全结构 HTML 不再外露；完整 placeholder ownership 优先于宽泛 matching 启发式，覆盖旧分发风险 47 组 / 228 题（canonical completion 43 / 208，其中 Cambridge 35 / 171、ZYZ 8 / 37）；缺 marker 的旧 Listening 结构题补中性答题行。sanitizer 只保留固定标签 / class 和受限 span / scope，兼容可选闭标签、重复 marker、非法结构与未知 placeholder。
- 目录、Listening、Reading 视觉已按现有 Sage Path 语言收敛：目录首屏紧凑筛选 + 固定选择 CTA；Listening 紧凑头部 / 播放器与唯一底栏；Reading 38%–62% 双栏分隔、独立滚动、全题号跨 Passage 定位及焦点竞态保护；题型专项复盘在 capability 重绘后保持只读。题干、答案、评分、提交协议、schema、小程序和生产配置均未改。审阅曾发现无依据题文变更，已恢复原文；`static/reading_tests/ielts21_test2_reading.json` 与 HEAD 无差异，Reading 截图在恢复后重拍。
- 最终自动化：`node --check` 两文件 + `node tests/test_practice_table.js` 通过；独立终审六份 Node test runner **46 / 46**；八份 Python 定向 **58 passed / 169 warnings / 10 subtests passed**；CI 同款 unittest **68 passed**，spelling queue、目标 Ruff、scanner JSON 和 `git diff --check` 全通过。scanner 的 `ok:false` 是 11 组重复 marker + 1 组缺 marker 的 12 个既有源 finding，`--strict` 按设计非零；运行时保护和回归已覆盖。独立终审结论 GO、无阻断项。
- Codex 应用内浏览器已在 1440×1000、1366×768、1024×768 验收目录选择 / 开始、Listening 文本 / radio / select / combined checkbox / 跨 Section / 实际音频 play-pause、Reading 语义 5×3 table / 键盘分栏 / 跨 Passage / 直达 P3 / 草稿恢复 / 提交只读复盘 / 手动焦点竞态，全部通过且无横向溢出或固定栏遮挡。逐项记录见 `docs/WEB_PRACTICE_EXECUTION_REVIEW.md` 和 `design-qa.md`，证据在 `docs/design/question-type-web-execution-20260905/`；本地预览保留在 `http://127.0.0.1:5117/practice/question-types`，只使用 `/tmp/studytracker-question-type-preview.WuIvug/preview.db` 合成学生。
- GitHub 顶层任务分支 CI [34000980578](https://github.com/KB77GG/studytracker/actions/runs/34000980578)、主线 CI [34000980567](https://github.com/KB77GG/studytracker/actions/runs/34000980567) 和 Deploy [34000980581](https://github.com/KB77GG/studytracker/actions/runs/34000980581) 均 **success**。两个 CI 的 test job 通过；全仓 Ruff advisory job 仍因 `app.py`、旧迁移 / 调试脚本等存量问题失败，但 `continue-on-error`，且本任务全部 Python 目标 Ruff 通过。deploy 与 CI 是独立 workflow，发布复核已分别等到终态。
- 生产 `/root/apps/studytracker` 已核对 HEAD **b3fceb11**、分支 main、tracked 干净，部署前后同一批 17 个未跟踪备份 / 静态快照 / 调度库保留；service 自 **2026-09-06 08:20:02 CST** 起 active/running、`NRestarts=0`，`127.0.0.1:5002`、master + 1 worker、gthread / 6 threads。SQLite `quick_check=ok`、外键错误 0，启动后 journal 无 warning / error。公网根路由 302，目录、Reading 整套 / 直达 P3、Listening 整套 / 旧机经均 200；三个变动静态资产的本机 / 服务器 / 公网 SHA-256 分别一致：PracticeTable `5978d142…675`、PracticeRenderers `3333b1c3…25cd`、CSS `074b51ef…5335`，公网 `Cache-Control: no-cache`。
- 生产 Chrome 只读复核通过：Reading IELTS 21 T2 是 5 行 / 15 cell、5 个唯一答案控件且无 raw table 标签；Listening IELTS 21 T1 S1 为 10 题号 / 唯一提交；目录为 8 个筛选按钮 / 固定选择栏 / 唯一开始；旧机经 group 2903 所在 Part 的 Q21–30 十个输入均存在。全程未输入、提交、播放或写学生数据，临时生产标签页已关闭。本地隔离预览仍保留在 `http://127.0.0.1:5117/practice/question-types`。
- 发布状态：业务代码、测试、文档和截图已 commit / push，后端已部署；没有生产数据库业务写入或 schema 改动，小程序无本轮改动且未上传 / 提审 / 发布。下一步只需观察真实学生反馈；仍未覆盖真实账号提交、Safari / WebKit、微信 WebView 和真机触屏。未来若引入把文本 / placeholder 直接置于 `<table>` / `<tr>` 下等非法源结构，应先正规化数据或扩展 parser。

## 2026-09-05 次日 03:00 截止已部署（小程序待用户上传）

- 用户确认“先部署后端、再上传小程序”的发布顺序，继续使用 `/Users/zhouxin/.codex/worktrees/task-cutoff-3am/studytracker`、`codex/task-cutoff-3am`，发布前 `HEAD=origin/main=ac863d361be2`；此前 15 modified / 1 untracked 均为本需求候选。主线无新增冲突；生产部署前业务 HEAD 为 `67a0fded`、tracked 干净，17 个既有未跟踪备份/静态目录/调度库保留。
- 生产实际 Python 为 **3.10.12**（本地文档的 3.13 仅对应开发/CI）：发布复核发现候选 `datetime.UTC` 导入不能在 3.10 运行，已恢复 `timezone.utc` 并用单行 UP017 豁免注明兼容原因。候选模块以 stdin 在生产解释器内存中执行，02:00 可写、03:00 截止、任务日期不变、UTC 计时边界全部通过，没有写服务器文件或数据库。另恢复无日期旧词汇来源任务的已完成只读检查，新增真实服务回归确认不会写入答案。
- 最终聚焦命令：`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_task_date_gate.py tests/test_task_timer_date_gate.py tests/test_vocabulary_autonomous_review.py tests/test_cambridge_same_day_retry.py tests/test_miniprogram_task_visibility.py tests/test_role_attempt_history.py tests/test_teacher_practice_access.py` → **91 passed / 5 subtests passed**；三份改动 Python 目标 Ruff、`git diff --check`、首页 Node 3/3 通过。此前全仓结果仍见下一节。
- 业务提交 **`ea56d1070a74a93159f9d015790dceb1d6944630`** 已原子推送任务分支及 `origin/main`。主线 CI [33933078048](https://github.com/KB77GG/studytracker/actions/runs/33933078048)、任务分支 CI [33933078074](https://github.com/KB77GG/studytracker/actions/runs/33933078074)、Deploy [33933078068](https://github.com/KB77GG/studytracker/actions/runs/33933078068) 全部 success。最终交接通过 `[skip ci]` 纯文档提交同步，不再重启生产。
- 生产 `/root/apps/studytracker` 已核对 HEAD **ea56d107**、tracked 干净、原 17 个未跟踪路径保留；service 自 **2026-09-05 08:28:51 CST** 起 active/running、`NRestarts=0`，实际 master + 单 worker，`127.0.0.1:5002`、workers=1/gthread/threads=6。直接导入已部署纯日期模块验证午夜新开始、02:59:59 可写、03:00 截止、原日期不变、跨边界只计 10 秒全部通过；根路由 302、Listening 页 200、无 token 学生首页 API 401，均为预期。只读 SQLite `quick_check=ok`、外键错误 0，部署后 warning journal 无记录。没有新增 schema 变更、业务数据写入或代学生提交；标准部署脚本仅运行既有幂等迁移。
- 用户再次澄清：任务在所属日的次日 **03:00 前均可开始、继续、提交，不要求午夜前已开始**；03:00 整截止，日期按任意任务所属日动态计算，聊天中的具体日期仅是例子。线上已按此口径生效。
- 小程序上传目录仍为 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`，其首页三文件 SHA-256 与业务提交完全一致，既有 75 modified / 27 untracked 候选保留，本轮仅更新两份交接文档。该候选其余未提交改动仍仅本机可见；本次后端业务和首页变化已经 commit/push/deploy，但**小程序尚未由本轮上传/提审/发布**。下一步用户从固定目录上传体验版，真机验收背词/做题/提交及凌晨边界后再发布；勿从干净后端 worktree 上传，以免漏掉 release 候选的输入/音频/恢复加固。

## 2026-09-05 学生任务延长至次日 03:00（实现时记录，现已随 ea56d107 部署）

- 后端实现位于干净工作树 `/Users/zhouxin/.codex/worktrees/task-cutoff-3am/studytracker`，分支 `codex/task-cutoff-3am`，基线/当前 HEAD 均为 `origin/main@ac863d361be2`；开工时工作树干净。本轮未触碰落后且脏的 `/Users/zhouxin/Desktop/studytracker`。当前业务改动为 `app.py`、`api/miniprogram.py`、`api/question_type_practice.py`、`services/task_date_gate.py`、`services/vocabulary_autonomous_review.py`、学生首页三文件、五份 Python 回归及新增 `tests/test_student_home_grace_client.js`；另由本条更新两份交接文档。全部仅本机未提交改动，尚未 commit/push/deploy。
- 最终时间口径：日期为 D 的任务始终归属 D，可操作区间为上海时间 **D 00:00（含）至 D+1 03:00（不含）**。例如 9 月 4 日任务在 9 月 5 日 02:00 完成，任务和完成统计仍归 9 月 4 日，`submitted_at` 如实记录 9 月 5 日 02:00；到 03:00 整转为“未完成·已截止”。当天任务不与昨日任务混表，未来任务仍为“尚未开放”，历史已提交仍显示“已提交，待批改”。教师、助教、管理员及既有申诉/题库报错入口不受学生写闸门限制。跨截止计时精确截到 03:00。
- 日期闸门继续作为所有学生写接口的统一判定，不改各题型提交实现。首页接口冻结一次服务端上海时钟，仍按请求日期精确返回任务，同时在 00:00–02:59:59 返回昨日未完成数量；学生首页常驻“次日 03:00 截止”提示，宽限时段出现“昨日未完成”入口，进入后明确展示任务归属日期。正确上传候选中的对应首页文件与干净分支 SHA-256 已逐一一致。
- 为避免“首页可做、今日复习却在午夜被旧会话逻辑拒绝”，来源任务的词汇自主复习批次在宽限期保持原任务日期，答案/纠正/结算都复用任务日期闸门；无来源的首页独立复习继续按自然日。既有首答、后续作答、`PracticeSubmissionAttempt`、词汇 `VocabularyReviewAttempt` 等留痕未删除或覆盖，相关历史/权限回归通过。新任务订阅通知的三条发布链也统一显示任务归属日的**次日 03:00**，通知触发和模板未改。
- 当前验证：日期闸门、计时、首页/API、路由、题型、听写、词汇、首答/历次记录、staff 权限组合为 **228 passed / 8 subtests passed**；通知补齐后的聚焦组合为 **109 passed / 5 subtests passed**，最终全仓 Python 为 **720 passed / 2 个既有缺失 MP3 的 404 / 72 subtests passed**。干净主线 Node 为 **102 passed / 2 个既有网页只读 VM fixture 失败**，失败涉及的测试和 Listening/Reading 模板均未被本轮修改；新增首页 Node 3/3 通过。目标 Ruff 全通过，`app.py` 的全文件 F821 仍只指向主线既有 `ParentStudentLink`，Python 编译与 `git diff --check` 通过。
- 唯一正确小程序上传候选仍为 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`；该长期脏工作树开工前已有 74 modified / 26 untracked，本轮仅叠加首页 `index.js/.wxml/.wxss`、新增首页 Node 测试及交接文档，未覆盖其他候选。候选全部 Node **58 passed**，no-undef、52 个 JS、37 个 JSON、微信官方 32 个 WXML / 34 个 WXSS 编译通过。微信开发者工具已核对 URL 中 `projectpath=/Users/zhouxin/Desktop/studytracker-release/miniprogram`，普通编译后 Debugger 为 0 errors / 0 warnings，模拟器可见新提示；没有点击“上传”。
- 发布状态：生产仍运行此前版本，本轮**未部署后端、未上传/提审/发布小程序、未写生产数据**。正确顺序是先在明确授权后提交/推送并部署本干净后端，再从固定 release 目录上传小程序；否则客户端提示已是 03:00，而生产闸门仍可能按旧截止执行。仍待真实学生账号在 00:00–03:00、03:00 精确边界以及 iPhone/Android 体验版端到端验收。

## 2026-09-04 IELTS 同日错题重做回归（后端已上线，小程序待手动上传）

- 发布工作树为 `/Users/zhouxin/.codex/worktrees/vocabulary-review-stale-session/studytracker`，分支 `codex/fix-cambridge-completed-retry`，基线 `85def1d0d61e2a42762eb7e6567ce622531db2d9`；业务提交 `67a0fded48adfa8fc4ca70696779a947040b9081`（`fix: preserve same-day IELTS practice retries`）已原子推送任务分支与 `origin/main` 并部署。本条最终状态将以 `[skip ci]` 纯文档提交同步。桌面主工作树 `/Users/zhouxin/Desktop/studytracker@6ded77d2` 仍落后远端 62 个提交并保留原有已修改 / 未跟踪文件，本轮未触碰。误生成的两个重复 Luna 侧边任务均已停止并归档；停止前留下的过期测试已清除，最终代码和测试由主任务重新逐项审阅。
- 根因是日期闸门把“任务已经自动判分完成”一律解释成不可写，覆盖了剑雅刷题长期存在的同日错题重做入口；不是该功能从未有人使用。生产只读数据确认听力、阅读均存在多次提交，既有 `practice_submission_attempt` 会按 `(kind, task_id, attempt_number)` 保存不可变首答 / 后续答卷。本轮没有改表、迁移或历史数据，也没有代学生提交。
- 六条全局日期规则保持默认不变：仅所属上海自然日可操作；历史未提交为“未完成·已截止”；历史已提交待批改保持“已提交，待批改”；未来为“尚未开放”；计时截到午夜；教师 / 助教 / 管理员及历史申诉 / 题库报错不受学生写闸门影响。新增的是显式窄例外：只有任务自身绑定 `reading_test_id`，或绑定 Cambridge listening 资源且日期就是今天时，已完成任务才可同日重做；次日立即只读，无日期任务、普通任务和未保存逐次快照的听力机经不会获得该能力。阅读机经沿用 Reading 提交链，仍会保存每一次答卷。读取已完成答卷时仍只在 `task_date_state == today` 的未完成态做旧成绩刷新，不会因为开放重做而静默重写历史成绩。
- 小程序 Cambridge Listening / Reading 成功提交后以服务端 `read_only / can_write` 为准，不再前端强制锁死同日错题重做；跨午夜或历史提交被 403 日期闸门拒绝时，会立即结束 loading、转只读、显示准确原因并重新载入已保存结果，历史页不再显示可点的“重做错题”。首答和第二次提交的快照均有数据库级回归；另有反例固定历史 Cambridge、普通已完成任务、无日期任务仍不可重做，并固定 staff 例外。
- 最终规则聚焦回归命令 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_task_date_gate.py tests/test_cambridge_same_day_retry.py tests/test_miniprogram_task_visibility.py tests/test_task_date_gate_display_contract.py tests/test_task_timer_date_gate.py tests/test_dictation_answers.py tests/test_role_attempt_history.py tests/test_teacher_practice_access.py` 为 **75 passed / 5 subtests passed**；新增客户端行为测试为 **4 passed**。全仓 Python 为 **714 passed / 3 个既有基线失败 / 72 subtests passed**：一项旧听写测试在本机当前时区生成次日任务而得到预期 403，另两项因该 worktree 缺既有测试 MP3 返回 404；全仓 Node 为 **99 passed / 2 个既有 fixture 基线失败**，均是只读复盘 VM 不识别主线既有 capability selector。新增测试文件 Ruff、Python 编译、全部 JS 语法与 `git diff --check` 通过；CI 的 test job 通过，advisory Ruff 仍只报告仓库既有问题。
- GitHub 主线 CI [`33888547000`](https://github.com/KB77GG/studytracker/actions/runs/33888547000)、任务分支 CI [`33888547208`](https://github.com/KB77GG/studytracker/actions/runs/33888547208) 与 Deploy [`33888547001`](https://github.com/KB77GG/studytracker/actions/runs/33888547001) 均为 **success**。生产 `/root/apps/studytracker` 已核对运行 `67a0fded`、tracked 文件干净并仅保留原有 17 个未跟踪备份 / 静态快照 / 调度库；`studytracker.service` 自 2026-09-04 23:17:13 CST 起 active，`NRestarts=0`，监听 `127.0.0.1:5002`，实际一主一 worker，配置为 `workers=1 / gthread / threads=6`。回环根路由 302，Listening / Reading 样例页均 200；SQLite `quick_check=ok`、外键错误 0，部署后应用错误 0。
- 正确小程序候选目录为 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`。Listening / Reading Cambridge 的四个本轮 JS / WXML 与提交工作树 SHA-256 逐一一致，共用 `utils/request.js` 也一致；release 目录全部 JS 语法和同一套 4 个客户端行为测试通过。微信开发者工具当前打开的 projectpath 已核对为该目录，手动“普通编译”后 runtime 已刷新，调试错误 0、问题 0；界面保留的一条“代码上传成功”是先前通知，不能证明当前候选已上传。本轮没有点击上传，因此当前修复候选尚未由本轮上传、提审或发布。下一步由用户在这个已打开窗口先上传 / 体验，再真机验证同日错题重做可提交且首答仍在、历史任务只读；如通过再提审 / 发布。

## 2026-09-04 “今日复习”跨日旧会话提交卡住（热修已上线）

- 发布工作树为 `/Users/zhouxin/.codex/worktrees/vocabulary-review-stale-session/studytracker`，分支 `codex/fix-stale-vocabulary-review`，基线 `9f5c0c2232963a5faee8d569dc6a95926e55c9f4`。业务提交 `b58566f1d17c7394ab5ddeecbd32d6f0f5b38ede`（`fix: expire stale vocabulary review sessions`）已原子推送任务分支与 `origin/main`；本条最终状态将以 `[skip ci]` 纯文档提交同步。桌面主工作树及其他 worktree 的既有改动未触碰。按用户要求发起的侧边 Luna 任务初始化另生成 `/Users/zhouxin/.codex/worktrees/22b6/studytracker`，该 worktree 仍为 clean detached `9f5c0c22`、无任何实现改动；实际最终独立审阅由 Luna 子 agent 完成。
- 生产只读诊断确认：`GET /student/vocabulary-review/today` 会把前一自然日未结算的 active 冻结批次重新当成今日批次返回，而随后 `POST /sessions/<id>/answers` 又被已上线的任务日期闸门以 403 拒绝，客户端因此表现为提交持续等待。受查样本仍指向两天前的部分完成批次；今天的重复提交没有写入新答案，旧答案 / 尝试记录也未丢失。只读扫描共发现 **6 个学生账号**存在不同日期的 stale active 自主复习会话，说明是服务端日切换状态错误，不是单一设备、网络或输入框问题。
- 本地热修新增 `expired` 会话状态：领取当天复习时，把同一学生所有非当天 active 批次标记为 expired 并释放 claim key，保留旧 item / attempt / mastery 审计记录，不结算、不补做、不把旧队列滚到今天；只恢复当天 active 会话，否则按当天到期记忆重新冻结新批次。summary / preflight 只暴露当天 active，会话答案、纠错和结算即使没有来源任务也先校验 `review_date`，因此直接重放旧 session token 仍返回 `task_expired`。同日刷新 / 恢复逻辑保持不变，无 schema migration、无小程序代码改动。Luna 初审发现两台设备并发懒过期时 SQLite 写锁异常会泄漏为 500；现已在 stale flush 边界统一转成可重试 `review_claim_in_progress` 409，由 HTTP 层回滚事务。
- 精确回归覆盖“旧批次仅答一题 → 次日 summary / preflight 不再返回旧 session → 领取新批次 → 旧会话 expired 且旧 attempt 保留 → 当天首题成功提交”，以及真实 Flask HTTP 链路的 `GET /today` 换新 session、当天 answer 200、旧 answer / correction / settle 全部 403、attempt 数不变和模拟 SQLite 写锁时 HTTP 409 / 回滚。无来源任务的旧 Home 会话也不能跨日直接写。`tests/test_vocabulary_autonomous_review.py` 为 **28 passed**；最终四文件聚焦回归命令 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_vocabulary_autonomous_review.py tests/test_task_date_gate.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_group_learning_api.py` 为 **76 passed**。全仓 Python 为 **702 passed / 3 failed / 72 subtests**，3 项均复现当前主线已知基线（1 项随当前日期跨到未来任务、2 项 worktree 缺既有测试 MP3）；全仓 Node 为 **95 passed / 2 failed**，两项均为当前主线只读复盘 VM fixture 的 capability selector 基线。改动文件 Ruff、Python 编译、`git diff --check` 均通过。Luna 最终复审结论为 **GO，无剩余 P0 / P1 / P2**；残余风险仅为写锁测试采用异常注入而非双连接压力，以及按 session ID 的显式只读接口仍可短暂展示旧快照但所有写入已阻断。
- GitHub 主线 CI [`33881848059`](https://github.com/KB77GG/studytracker/actions/runs/33881848059)、任务分支 CI [`33881848139`](https://github.com/KB77GG/studytracker/actions/runs/33881848139) 与 Deploy [`33881847763`](https://github.com/KB77GG/studytracker/actions/runs/33881847763) 均为 **success**。生产 `/root/apps/studytracker` 已核对运行 `b58566f1`，tracked 文件干净且既有 17 个未跟踪数据库备份 / 静态快照 / 调度库未变；`studytracker.service` 自 2026-09-04 22:07:22 CST 起 active/running，`NRestarts=0`，监听 `127.0.0.1:5002`，实际一主一 worker，配置保持 `workers=1 / gthread / threads=6`。回环根路由为预期 302；SQLite 只读检查 `quick_check=ok`、外键错误 0，部署后 warning journal 为空且实时小程序请求正常返回 200。
- 部署验收前只读聚合仍显示 6 个跨日 stale active 会话，符合惰性清理设计；没有批量改库，也没有代学生调用会创建新批次的 `/today`，因此本轮除正常部署脚本的既有幂等迁移外没有生产业务 / 学生数据写入。学生关闭旧页面并重新进入“今日复习”后，自己的旧批次才会原子标记 expired 并取得当天新批次。小程序不是本次根因且无需为该热修重新上传；此前正确合并候选仍在 `/Users/zhouxin/Desktop/studytracker-release/miniprogram`，当前未上传 / 提审 / 发布。下一步请受影响学生重新进入并完成一题真机复核；若仍异常，按时间点只读核对该次 GET / POST 状态。

## 2026-09-04 写作任务布置与 `/tasks` 性能优化（已上线）

- 唯一工作树为 `/Users/zhouxin/Desktop/studytracker-writing-mother-topics`，分支 `codex/writing-task-assignment`；业务提交 `be84b20f12daaddeb374c3746c2631d7ecf73c4b`（`feat: connect writing tasks and speed task workspace`）已原子推送任务分支与 `origin/main`。桌面旧工作树 `/Users/zhouxin/Desktop/studytracker` 的既有改动未触碰。
- 写作链路已完成：助教 / 教师可在 `/tasks` 选择并搜索 **40 道写作真题 + 27 个 Task 2 母题**，服务端重新校验并冻结任务快照，接入重复检查、昨日复用、批量发布、学生网页直达和完成回写；没有改 schema、题库内容或小程序。
- 任务页性能优化已完成：列表的关键词、学生 / 拼音、分类、状态、日期和指定任务过滤全部改为 SQL 查询，默认只查询 / 渲染当前 10 行并提供 10 / 25 / 50 服务端分页；听力 337 份精听目录与 84 份整套目录做单 worker 进程缓存，15,765 个句段不再写入首页，而由 staff-only `GET /api/task-assignments/listening-segments?exercise_id=...` 在选中具体练习后读取；材料题数由逐材料 N+1 改为一次分组统计，并对当前页的听力 / 阅读提交关系 eager-load。昨日任务“管理 / 删除”遇到不在当前页的记录会通过 `task_id` 精确打开。
- 400 条合成任务的真实 Chrome 隔离验收：完整加载约 **470ms**，只渲染 **10 行 / 2,408 个 DOM 节点 / 563,352 HTML characters**，页面显示“1–10 / 共 400”；搜索 `399` 后 URL 变为 `/tasks?q=399&page=1` 且只返回 1 行，写作入口存在、句段大对象不在 HTML。与生产诊断基线 **2499ms / 383 行 / 23,242 nodes / 约 4.34M characters** 相比，隔离环境 DOM 约减少 90%、HTML 约减少 87%。
- 精确验证：写作 + 布置 + 导航定向 pytest **53 passed / 4 subtests passed**；任务结构 + 批量渲染 Node **6 passed**；CI 同款 Python **68 passed** 且拼写队列通过；排除三个与本轮无关的已知基线问题后全仓 pytest **697 passed / 72 subtests passed / 1 deselected**。原始全仓为 **698 passed / 3 failed / 72 subtests**：一项日期测试在当前主机时区边界把任务算到次日，两项为工作树缺既有测试 MP3；仓库全 Node 为 **95 passed / 2 failed**，两项只读复盘 VM fixture 不接受既有 capability selector，本轮未改相关文件。改动模块 Ruff、Python / JavaScript 语法和 `git diff --check` 均通过。
- GitHub CI [`33861834422`](https://github.com/KB77GG/studytracker/actions/runs/33861834422) 与 Deploy [`33861834460`](https://github.com/KB77GG/studytracker/actions/runs/33861834460) 均为 **success**；CI test job 通过，advisory lint 仍只列仓库既有迁移脚本问题。生产 HEAD 已核对为 `be84b20f`、tracked 文件干净（服务器保留既有未跟踪数据库备份 / 听力备份），`studytracker.service` 自 `2026-09-04 18:09:42 CST` 起 active，`NRestarts=0`，监听 `127.0.0.1:5002`，实际保持 1 worker / gthread / 6 threads。SQLite `quick_check=ok`、外键错误 0；部署后 journal warning 为空，服务 worker RSS 约 241MB，机器可用内存约 696MB、无 Swap。
- 生产只读鉴权 HTTP 验收使用服务器本地临时签名 staff session，临时 Cookie / HTML 随即删除，未写任务或学生数据：首次冷请求 `/tasks` TTFB **1.310s**，随后两次为 **0.446s / 0.292s**；Nginx 压缩响应 **124,677 bytes**（旧版 842,241，减少约 **85.2%**），解压 HTML **785,501 bytes**，实际只有 **10 行**且不含 `listeningExerciseSegments`。第 2 页返回 10 行、25 条分页返回 25 行；写作目录 API 为 200 / 40 真题 / 27 母题 / 约 51ms，精听句段 API 为 200 / IELTS 9 T2 S4 共 29 句 / 约 48ms。macOS 当时处于锁屏，无法完成同一生产 Chrome 标签页的全页面计时和点击，未伪称该项已验证；本地真实 Chrome 视觉 / 搜索已通过，生产服务端与 HTTP 合同已通过。
- 本轮无 schema、题库或小程序改动，没有生产业务 / 学生数据写入；小程序仍未修改、上传、提审或发布。本条将以 `[skip ci]` 纯文档提交同步最终事实，生产业务 HEAD 保持 `be84b20f`、无需二次部署。下一步由用户正常刷新 `/tasks` 体验；若仍感觉慢，先补同一真实 Chrome 的 Performance / Network 采样，再看静态资源或本机扩展因素。

## 2026-09-04 生产后台任务页卡顿诊断基线（修复已上线）

- 用户反馈“后台网页打开巨卡”时，真实登录 Chrome 当前页面为 `/tasks`。同一浏览器、同一网络下实测完整刷新：`/tasks` **2499ms**，`/materials` **586ms**，`/admin/word-examples` **652ms**，且浏览器 console 无 error / warning，因此问题集中在任务页，不是今天的全站网络或持续服务器过载。
- `/tasks` 默认周视图只显示每页 10 行，但服务端实际一次返回并在 DOM 中保留 **383 条任务**，生成 **23,242 个 DOM 节点**；页面原始 HTML 约 **4.34M characters**，Nginx access log 对应响应约 **842KB（压缩后）**。月视图当日响应已约 964KB，年视图曾出现一次客户端中止的 499，数据量越大卡顿越明显。
- 第二个主要放大器是任务布置下拉：每次 GET `/tasks` 都同步扫描并解析 `static/listening/*.json`。生产当前为 **337 份 JSON / 15,765 个句段 / 6,683,178 bytes 源文件**，仅内嵌的 `listeningExerciseSegments` JSON 就约 **1,926,866 characters / 2,024,599 UTF-8 bytes**；这些句段即使助教没有打开“布置新任务”也会随首页下载、解析并常驻浏览器。
- 服务器在诊断时没有故障：load average `0.22 / 0.07 / 0.02`，`studytracker.service=active`、`NRestarts=0`，生产业务 HEAD `6eafb2ad`，回环绝大多数路由 TTFB 约 2–3ms；`/practice` 为约 340ms。同步刷新任务页时服务器 CPU 短时峰值约 39%，未饱和。机器仍只有约 1.67GB RAM、无 Swap，服务占约 551MB、可用约 451MB，这是额外的抖动风险，但不是本次持续卡顿的首要根因。数据库 `app.db` 约 136.8MB，`PRAGMA quick_check=ok`，磁盘使用 66%，今日错误日志仅见用户拒收微信订阅消息的既有业务错误，无 Traceback / worker timeout / OOM。
- 本轮只读检查生产系统状态、响应体量、数据库完整性、Nginx / service 日志和真实登录浏览器，没有修改代码、数据库、任务或学生数据，没有重启 / commit / push / deploy，小程序未改。诊断提出的服务端分页、句段按需 API、资源目录缓存和材料题数 N+1 清理随后均已随 `be84b20f` 上线，生产压缩响应前后对照为 842,241 → 124,677 bytes。

## 2026-09-04 写作练习接入统一任务布置（已随 `be84b20f` 上线）

- 当前工作树为 `/Users/zhouxin/Desktop/studytracker-writing-mother-topics`，分支 `codex/writing-task-assignment`；本节实现已包含在业务提交 `be84b20f` 并进入生产。桌面旧工作树 `/Users/zhouxin/Desktop/studytracker` 的既有改动未触碰。
- 助教 / 教师的 `/tasks` 统一布置抽屉新增“写作练习”来源，可在 **40 道具体写作真题**与 **27 个 Task 2 母题**之间切换并搜索；选择后自动填充标题、说明与默认用时（Task 1 为 20 分钟、Task 2 为 40 分钟、母题为 30 分钟）。服务端通过 staff-only `GET /api/task-assignments/writing-catalog` 提供目录并重新校验提交的资源 ID，任务中冻结安全快照；重复布置检查、昨日任务复用、批量发布和任务列表操作均识别写作资源。
- 学生网页 `/student/today`、`/api/practice/tasks` 与 `/api/student/practices/today` 已展示写作任务并生成直达链接。具体真题在完成打字练习时自动把 legacy Task 与关联 PlanItem 标为完成 / 已提交；母题页提供“确认完成学习”，同样回写任务和计划。两条完成接口均验证登录学生、任务归属、任务日期和资源 ID，其他学生不能代完成。没有数据库 schema 或题库内容改动，复用现有 `Task.question_ids` 快照与 PlanItem 通用资源字段。
- UI 延续 Sage Path 任务工作台的 teal / 象牙色、抽屉结构和卡片语言，并补充搜索空态、选中反馈、44px 点击区、键盘焦点和移动端两列布局。真实 Chrome 本地验收覆盖打开抽屉、搜索“太阳能”、真题 / 母题切换、母题选择和一次临时内存数据库发布；临时服务已关闭，未触碰仓库数据库或生产 / 学生数据。
- 精确验证：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q tests/test_task_assignment_deduplication.py tests/test_task_assignment_history.py tests/test_task_assignment_routes.py tests/test_practice_navigation_routes.py tests/test_writing_library_routes.py tests/test_writing_library_service.py` → **51 passed / 4 subtests passed**；`node --test tests/test_tasks_workspace_structure.js tests/test_task_assignment_matrix_renderer.js` → **6 passed**。`python -m py_compile`（6 个改动模块）、两份写作 JS 的 `node --check`、渲染后 `/tasks` 内联脚本语法检查和 `git diff --check` 均通过；Python 测试只有既有 SQLAlchemy 弃用警告。
- 同批提交还包括性能服务 `services/task_workspace.py`、资源缓存 / 句段服务 `services/task_assignment_catalogs.py` 及对应模板、CSS、JS、路由与测试。生产已验证目录和按需 API，未创建真实学生任务，因此“生产写作布置 → 学生完成”的写入式端到端仍由实际使用自然覆盖；没有改动、上传、提审或发布小程序。

## 2026-09-04 IELTS 大作文母题库已上线

- 唯一发布工作树为 `/Users/zhouxin/Desktop/studytracker-writing-mother-topics`，分支 `codex/writing-mother-topics`；已在用户明确要求“部署看看”后整合 `origin/main@8aaa8d6b`。业务提交 `6eafb2adcd306ffb748ddd13229bc826220c131b`（`feat: add IELTS writing mother topics`）已原子推送任务分支与 `origin/main`。桌面旧工作树 `/Users/zhouxin/Desktop/studytracker` 的既有脏改动未触碰。
- 新增 `/writing/topics` 与 `/writing/topics/<topic_id>`：共 27 个 Task 2 母题，归入 6 个教学领域，覆盖用户提供题库的 252 道大作文题干。每个母题含代表题、明确立场、3 档代表题范文（6.0 / 6.5 / 7.0+，均不少于 250 words）、4 条 Claim → Mechanism → Example → Result → Boundary 逻辑链、8 组按功能整理的表达、常见失分点、审题追问和迁移练习；题干库默认折叠。4 条源题干的明显语法 / 标点错误（序号 89 / 127 / 188 / 211）已规范化并透明标记。
- 现有 30 道 Task 2 试点题全部与母题双向链接；10 道 Task 1、现有三档范文、结构拆解、打字计时 / 速度 / 准确率和服务端练习记录未改。写作首页新增突出母题入口，练习中心写作摘要同步更新。
- 内容文件为 `data/writing_library/mother_topics.json`（约 279 KB）；母题中的 27 组教研内容由本轮编写，原始 252 题干来自用户提供的本机 `题库数据.json`，未把外部原始文件或任何账号信息加入仓库。没有数据库 / schema / 小程序改动，也没有写入学生或生产数据。
- 整合最新主线后精确验证：`PYTHONDONTWRITEBYTECODE=1 /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q tests/test_writing_library_service.py tests/test_writing_library_routes.py tests/test_practice_workspace_regression.py` → **14 passed / 8 subtests passed**（26 条既有 SQLAlchemy 弃用警告）；JSON、Python / JS 语法和 `git diff --check origin/main..HEAD` 通过。服务层断言固定 27 母题 / 252 唯一题干 / 108 条逻辑链 / 216 组表达 / 30 条试点回链，三档范文字数区间分别为 277–298 / 257–278 / 351–376 words；本地 `1440` 桌面目录、T01 详情和窄屏预览已检查。
- GitHub CI `33824034205` 与部署 `33824034233` 均为 **success**；CI test job 通过，advisory Ruff 仍只列仓库既有迁移脚本问题。生产 `/root/apps/studytracker` HEAD 已核对为 `6eafb2ad`、tracked 工作树干净；`studytracker.service` 自 `2026-09-04 09:00:46 CST` 起 active/running，`NRestarts=0`，实际一主一 worker，监听 `127.0.0.1:5002`，配置保持 `workers=1 / gthread / threads=6`。SQLite 只读检查 `quick_check=ok`、外键错误 0；部署后 journal 中 Traceback / Exception / CRITICAL / ERROR / worker failure 为 0。
- 公网课堂模式 `/writing/`、`/writing/topics`、`/writing/topics/t01`、`/writing/t2-018` 均为 200；母题目录含 27 张卡、252 题统计和 T01 链接，T01 详情含三档范文、4 条 Mechanism、28 道同母题题干及 NO.018 链接，NO.018 页面反向链接 T01 且保留逐字输入训练。CSS 与两份新 JS 的本机 / 生产 SHA-256 一致。未填写或提交答案，没有数据库 / schema / 小程序改动，也没有生产业务 / 学生数据写入；小程序未修改、未上传、未提审、未发布。
- 本条将以 `[skip ci]` 纯文档提交同步最终发布事实；届时远端 `main` 会领先生产业务 HEAD 一个文档提交，无需重启或二次部署。下一步仅需用户在浏览器查看实际母题内容与布局，并反馈需要细化的母题或范文措辞。

## 2026-09-04 学生任务所属日期严格开放闸门（后端已上线，小程序待上传）

- 本轮独立工作树为 `/Users/zhouxin/.codex/worktrees/task-date-gate/studytracker`，分支 `codex/task-date-gate`，基线 `d5356e08522ce60b254cc5e53af04c6316230936`；业务提交 `5c0521ff6f20df74a0a53e56243dbf709f29cf59`（`feat: enforce student task date boundaries`）已原子推送任务分支与 `origin/main`，本条最终发布事实随后以 `[skip ci]` 纯文档提交同步。桌面主工作树 `/Users/zhouxin/Desktop/studytracker` 的既有脏改动未触碰。
- 新增共享服务 `services/task_date_gate.py`：所有排期日期统一按 `Asia/Shanghai` 自然日判断，`[00:00, 次日 00:00)` 才可写；统一返回 `task_not_open` / `task_expired` / `task_completed_read_only`、HTTP 403、中文消息和 `task_date_state` / `availability_label` / `read_only` 等字段。提交态与完全完成态分开派生：历史真正未提交任务的 `status_label` 为“未完成·已截止”，学生已提交待批改任务保持“已提交，待批改”且历史只读，教师审核完成保留“已完成”；同日仍保留既有撤回/继续流程，原始 `status` / 完成字段不改写。日期字段只表达可用性，历史任务统一返回 `availability_label=已截止`；所有 banner、Toast、列表和详情展示优先 `status_label` / `task_status_label`，因此历史提交用户不会被误判成未完成。未来任务为“尚未开放”，无日期的旧自练习任务继续走兼容路径。
- 后端已在 PlanItem 与 legacy Task 的网页、学生首页/详情、普通网页听力/阅读任务页、计时、保存、提交、完成、听写/词汇四维/自主复习、口语、剑桥听力/阅读、听力机经/精听、题型专项、材料题、证据上传、通用 session 等入口接入同一闸门；普通网页任务旧链接现在也获得服务端只读上下文，客户端禁用重置/提交并仍由后端拒绝写入；历史/未来 GET 尽量只读，不初始化队列、token 或进度。教师、助教、管理员不受该学生闸门影响；没有扩展系统。
- 现有小程序页面已同步显示未来/过期/已完成状态并禁用答题、计时、保存、录音、上传、重做、提交等操作；历史已完成任务从首页进入通用详情页查看成绩/老师反馈，未来和已截止任务也统一进入只读详情；`miniprogram/utils/request.js` 统一识别三类机器码。面向已布置任务的录音/文件上传会携带 `task_id`，不带任务 ID 的自主练习保留原能力。改动覆盖 `miniprogram/pages/student/{dictation/practice,dictation/spell,hammer,home,listening/cambridge,listening/practice,material-choice/practice,reading/cambridge,speaking/practice,task,vocabulary-learning}` 下相关 `index.js/wxml/wxss` 与公共 request 工具，以及四个网页练习模板。
- 测试覆盖北京午夜边界、未来、历史未完成、历史完成只读、三种提交态来源（legacy status/flag 与 PlanItem.student_status，含直接 PlanItem 对象）、PlanItem 日期优先级、重新布置到今天、五类主要资源形状，以及听写/词汇小组/词汇掌握/自主复习/题型专项/小程序/听力进度等写入口。小程序任务首页、详情和任务历史/复习中心均断言历史提交态保持“已提交，待批改”；网页/小程序展示优先级有静态契约测试。新增真实计时路由回归覆盖 `/api/v1` PlanItem、`/api/miniprogram` PlanItem 和网页 legacy `StudySession` 的 23:59:50→00:00:05 收尾、幂等和同日 stop。人工答案申诉与题库内容报错保留原权限逻辑，不受任务日期闸门限制，并有历史任务 API 回归。rollout 截止日仍保持 `2026-07-16`，历史 strict task 继续 403。最终代码执行 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --tb=short --disable-warnings` 结果为 **687 passed / 2 failed / 72 subtests**；仅 `tests/test_static_audio_headers.py` 两项因当前独立工作树缺少既有 `ielts10_test1_s1.mp3` 夹具而失败（桌面主工作树存在该未跟踪音频，但本轮未复制或修改）。执行侧最终聚焦命令（含展示契约、申诉/报错和相关旧回归）为 **196 passed / 3 subtests**：`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short tests/test_task_date_gate.py tests/test_task_date_gate_display_contract.py tests/test_question_type_practice_contract.py tests/test_question_type_practice_routes.py tests/test_miniprogram_task_visibility.py tests/test_miniprogram_task_routing.py tests/test_vocabulary_group_learning_api.py tests/test_listening_cloze_progress_api.py tests/test_vocabulary_mastery.py tests/test_dictation_review.py tests/test_dictation_answers.py tests/test_dictation_input_policy.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_autonomous_review.py`；主审对最终 availability/status 字段拆分另复跑四个核心文件，**42 passed**。Python `py_compile`、全部改动 JS `node --check`、`git diff --check` 均通过；测试输出有既有 SQLAlchemy/Python 弃用警告。
- 发布前追加包含三条真实计时路由的聚焦回归，结果为 **200 passed / 3 subtests**；命令为 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --disable-warnings --tb=short tests/test_task_date_gate.py tests/test_task_date_gate_display_contract.py tests/test_task_timer_date_gate.py tests/test_question_type_practice_contract.py tests/test_question_type_practice_routes.py tests/test_miniprogram_task_visibility.py tests/test_miniprogram_task_routing.py tests/test_vocabulary_group_learning_api.py tests/test_listening_cloze_progress_api.py tests/test_vocabulary_mastery.py tests/test_dictation_review.py tests/test_dictation_answers.py tests/test_dictation_input_policy.py tests/test_vocabulary_group_learning.py tests/test_vocabulary_autonomous_review.py`；`git diff --check` 同次通过。
- GitHub CI `33817598499` 与部署 `33817598491` 均为 **success**。生产 `/root/apps/studytracker` 业务 HEAD 已核对为 `5c0521ff`、tracked 工作树干净；`studytracker.service` 自 `2026-09-04 07:26:49 CST` 起 active/running，`NRestarts=0`，实际一主一 worker，监听 `127.0.0.1:5002`，配置保持 `workers=1 / gthread / threads=6`；回环根路由为预期 302，SQLite 只读检查 `quick_check=ok`、外键错误 0，部署后十分钟 journal 应用错误计数 0。没有生产数据库或学生业务数据写入。
- 本轮未改数据库 schema、题库数据或部署配置。微信开发者工具已打开并普通编译正确目录 `/Users/zhouxin/.codex/worktrees/task-date-gate/studytracker/miniprogram`，工程路径和 AppID 均由工具识别；未点击“上传”，因此小程序仍未上传、提审或发布。开发者工具自动改写的配置键顺序和本地基础库版本已撤回，不进入提交。未做真实设备端到端验收；下一步由用户在当前已打开的正确工程点击上传，再提审/发布，并在真机复核任务卡片、旧链接只读页和主要专项页面。

## 2026-09-02 网页听力表单题干重复审计与共享多空题干修复（已上线）

- 发布工作树为 `/Users/zhouxin/.codex/worktrees/e777/studytracker`，分支 `codex/fix-listening-shared-stems`，基线 `4a9228ba40100078a797f0bcf5307244b4b97c79`。业务提交 `7ab2c510131bf0fbafa7dd45ab58cab35e6d6799`（`fix: deduplicate shared listening form stems`）已原子推送任务分支与 `origin/main`；本条最终发布事实随后以 `[skip ci]` 纯文档提交同步。桌面旧工作树 `/Users/zhouxin/Desktop/studytracker` 的既有改动未触碰。
- 根因在整套 Cambridge / Reading 共用的 `PracticeRenderers.renderForm()`：`question.title` 已含完整题干，但 `group.collect` 的纸面表格左列前缀同时被 `staticFacts()` 或后续 section context 当作独立事实输出。IELTS 18 Test 1 Section 1 的 Q4/Q5 因而在末尾出现 `Travelled by bus because cost of`、`Got on bus at`；Q8 的 `Goes to the` 还会被错误放到 Q9 前。题库 JSON、答案、题号、判分和提交链路未改。
- 修复只针对“同一视觉行、紧邻目标 blank 左侧、且已是非空题干前缀”的纸面 cell，并以共享 `visualCells` 的精确 index 跟踪；`staticFacts`、`beforeFacts`、`context` 都按 cell index 处理，没有按 normalized 文本全组删除。仅 fallback context 与 duplicate index 精确相交时释放 inherited context；正常 section context 只移除命中的 cell，保留其他内容与顺序。没有做“删除所有目标前缀”。IELTS 18 顺序现锁定为 `Travelling by car` → Q8 `Goes to the [input] by car` → `Travelling by bicycle` → Q9 → Q10。
- 另一处根因是 38 个 Listening 多空题组的每个 `question.title` 都复制了完整共享题干；旧逻辑逐题调用单空 `questionTemplate()`，只替换第一个 blank，导致题干重复且后续空位失去对应题目。新增通用 `sharedFormClusters()`：按连续相同的多 blank title 聚类，按 `targetIndex` 将 title 分成同一 source cell 的连续片段；同一共享题干只渲染一次，按 placeholder 顺序注入全部 control、question anchor 和 `renderExtras`。没有 JSON 特判、批量数据改写或判分改动。
- 共享题干回归覆盖 IELTS 13 Test 3 S4 Q38–40、IELTS 5 Test 1 S4 Q36–40、IELTS 8 Test 1 S4 Q38–40、IELTS 18 Test 1 S4 Q33–34，并覆盖 same-cell / distinct-cell / mixed-cell 三类 target 分组。全量不变量为 Listening **38 clusters / 31 sections / 100 questions**，每组重复题数等于 title blank 数；Reading form 为 **0 clusters**；每题 control、anchor、extra 均恰好一次。
- 最终又把重复标题检查扩到全部 Listening 题型：84 份数据、336 个 Section、658 个题组、3,360 道题共有 43 组连续同标题；其中 38 组是上述多空共享题干并已统一处理，4 组是不同 source row 合法复用单空短模板，另 1 组是 type-3 表格中两个不同活动行合法复用 `in the [blank]`。跨 group 的连续同标题为 0；位于 Section 末尾的 7 组连续同标题全部属于已处理的多空共享题干，因此本缺陷范围内没有未覆盖的其余篇目。
- 第三类重复来自同一个 source `contextIndex` 被多个字段重复渲染；最终独立 normalized 审计找到 **30 个 excess 文本项 / 25 个表单组**（均为 source=1、页面 rendered=2/3，包括 IELTS 13 T3 S4、IELTS 15 T3 S4、IELTS 19 T4 S4）。现在渲染阶段以 source cell index 做 emitted/used 去重，同一 index 在一个 form 中只输出一次，同文案不同 index 仍保留；全库 source-vs-rendered excess audit 为 **0**，并有 repeated-context synthetic 回归。
- 完整性审阅又发现 preceding label 候选可能吞掉同 cell 尾随值：`[[LABEL:Andrea]] Brown`、`[[LABEL:home]] 796431`、`[[LABEL:No. of passengers:]] One` 等不再被当作纯 label；只有移除 LABEL token 后无残余文本的 cell 才可作为 preceding label。三处真实回归现在分别保留 `Andrea Brown`、`home 796431`、`No. of passengers: One` / `Type of ticket: Single` / `From: London Heathrow` 各一次，且不生成错误题目前缀。
- 纯 label 判定同时允许去除 LABEL token 后只剩装饰性 bullet/dash 的 cell，例如 JFDR6 Test 2 S4 G1 的 `• [[LABEL:Methodology:]]`；JFDR6 Q31 前保留 `The study by Cunningham in 1995`，Q32 前保留 `Methodology`，Q32/Q33 不再误继承 `The study`。另审计 IELTS 10 T1、IELTS 10 T4、IELTS 16 T4、IELTS 6 T3、IELTS 7 T1、JFDR6 T2 六个 labelChanged group，静态值与顺序均无丢失。
- 共享 cluster 另补通用 direct/group label 路径：按 `labelIndex` 精确认领冒号结尾标签，避免同一源 cell 被相邻 cluster 重复消费。IELTS 6 Test 4 S1 G1 的 Q7–8、Q9–10 现在在共用题干前保留一次 `Location:`，四个 control 各一次且仍按 Q7→Q8→Q9→Q10；全量 38 个 shared cluster 的 source label 保留扫描无“源有、页面为 0”。
- 全量旧渲染器对 `static/listening_tests` 与 `static/reading_tests` 的 type-5 form audit 找到 **9 个实际 standalone 重复片段**（IELTS 18 Test 1 S1 3 个、IELTS 18 Test 4 S1 2 个、IELTS 5 Test 3 S1 1 个、IELTS 8 Test 2 S1 3 个）；修复后同一审计为 **0**。另有 68 个保守前缀候选，其中多数是合法字段标签或上下文，未一并删除。回归测试明确保留 IELTS 17 Test 4 Maple syrup 的 `• added to food or used in cooking`、`• needs sunny days and cool nights`，以及 IELTS 5 Test 4 的 `Problems: been affected by`。
- Jijing 不走该链路：`templates/listening/jijing_part.html` 直接用 `renderWithPlaceholders(group.collect)` 渲染 structured group，题目标题只在独立 analysis tab 使用；345 个 part / 675 个 group（277 structured，1,483 item）只读扫描中，structured collect 与 item title 重叠 **0**。没有 Jijing 数据改动。
- 精确验证：`node --check static/js/practice_renderers.js`、`node --check tests/test_practice_renderers.js`、`node --test tests/*.js` → **97 passed**；使用桌面主项目现有环境执行 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest -v tests.test_practice_workspace_regression tests.test_listening_test_index_workspace tests.test_reading_test_index_workspace tests.test_listening_jijing_index_workspace tests.test_practice_history` → **21 passed**；`git diff --check` 通过。独立旧版↔候选渲染审计覆盖 195 个 form group / 1,476 个控件，候选共改变 70 个表单组，均可由共享题干、精确前缀去重、label 纠正、静态/context excess 去重或同源 label 单次输出解释，未解释变化为 0；旧版可见的非答题源文本丢失为 0。旧的 9 个 standalone 重复均消失，第三类 source-vs-rendered excess audit 为 0；两个同文案 / context 顺序 synthetic 反例、重复 context synthetic、三处 trailing-value 数据保留回归、JFDR6 decorated-label 回归、shared stem 回归、38 个 shared source-label 保留扫描、IELTS 6 `Location:` 相邻 cluster 回归和普通字段与 shared cluster 之间无数组分隔符回归也通过。未创建环境或安装依赖。
- GitHub CI `33646017816` 与部署 `33646017805` 均为 **success**。生产 `/root/apps/studytracker` HEAD 已核对为 `7ab2c510`、tracked 工作树干净；`studytracker.service` 自 `2026-09-02 23:03:33 CST` 起 active/running，`NRestarts=0`，监听 `127.0.0.1:5002`，配置保持 `workers=1 / gthread / threads=6`，实际一主一 worker。部署日志仅见正常 stop/start/worker boot；SQLite 只读检查 `quick_check=ok`、外键错误 0，回环根路由为预期 302。
- 公网 `practice_renderers.js` 与本机、服务器 SHA-256 一致（`abd0d4c69a6ac2fa37f7003e7a6ce9ec793b5db543883e04d5f0b3e3a3ccf652`，`Cache-Control: no-cache`）。Chrome 真实 DOM 验收确认 IELTS 18 T1 S1 三个错误 standalone 尾部片段为 0、Q1–10 输入框为 10；IELTS 18 T1 S4 Q33–34、IELTS 13 T3 S4 Q38–40、IELTS 5 T1 S4 Q36–40、IELTS 8 T1 S4 Q38–40 均为单一共享题干块，对应题号 anchor 各一次且每页仍为 10 个输入框。完整性样例 `Andrea Brown`、`home 796431`、`No. of passengers: One` / `Type of ticket: Single` / `From: London Heathrow`、`Location:`、`The study by Cunningham in 1995` / `Methodology` 在线均各出现一次。
- 审阅结论：初版因按 normalized 文本整组过滤及整段清空 context 被退回；后续版本又因 trailing value 丢失、decorated label 错归属和 shared direct label 缺失被逐次退回。当前实现完成精确 cell-index、完整性、全库差异与生产 DOM 审计后通过验收并已上线。本轮未主动写生产业务 / 学生数据，没有 schema 或题库 JSON 改动；小程序未修改、未上传、未提审、未发布。下一步只需学生刷新旧标签页复核实际篇目。

## 2026-09-02 网页听力复盘题目与音频定位回归已上线

- 修复工作树为 `/Users/zhouxin/.codex/worktrees/listening-review-audio-diagnosis`，分支 `codex/listening-review-audio-diagnosis`。业务提交 `09a26d604587faca98f847cbcbf019d6138feb5c`（`fix: restore listening review audio mapping`）已原子推送任务分支与 `origin/main`；桌面旧工作树 `/Users/zhouxin/Desktop/studytracker` 仍在旧 `main@6ded77d2` 且含来源不明改动，本轮未触碰。
- 学生反馈属实，但不是题库时间戳丢失，也不是整套音频定位能力被有意删除。生产 `6335485b` 中 `seekTo()`、原文整行点击、精听/解析定位仍存在；剑 20 Test 4 的 Q1–Q10 `start` 均为有效非零值，例如 Q3 `127.75s`、Q4 `150.4s`、Q7 `240.25s`。
- 精确根因在 `a31ac484` 的复盘重构：旧版 `answerTools()` 会在首次渲染时生成提交后显示的“定位 mm:ss”按钮；新版增加 `!experienceCapabilities.canShowCorrectness` 提前返回。页面首次渲染处于练习态，因此该 DOM 根本没有生成，切到 review 只改变能力/替换复盘卡，不会重新生成定位入口。同时新 `openReviewCard()` 和底部 `.q-chip` 点击仅展开复盘卡、滚动/聚焦题目，不调用 `seekTo()`；于是学生点错题/题号时音频仍停在初始 `0:00`，体验上就是“都跳到最开始”。
- 修复不再依赖某个题型的答案区：每道听力题在练习态预生成不含答案、默认隐藏的时间戳定位入口，进入复盘后显示；表单、普通题、匹配、地图、collect/table/组合题都走同一生成器。`openReviewCard()` 统一按题目内部 ID 或显示题号解析 `question.start`，错题摘要、底部题号、当前题解析、题面/复盘卡点击和显式“定位音频 mm:ss”均切换到正确 Section、定位并播放，同时同步对应原文；首次加载复盘仍保持静默。缺失/非法 start 只切题不 seek，合法 `0` 被正确识别；选中文本或操作输入/按钮不会误触发播放。
- 新增 `tests/test_listening_review_audio.js`，覆盖显示题号到内部 ID 映射、同/跨 Section、缺失 start、合法 0、全部渲染分支和五类复盘入口。`node --test tests/*.js` 为 **84 passed**；定向 Python 为 **23 passed / 8 subtests**；全仓 Python 为 **660 passed / 72 subtests / 2 failures**，两项失败仍是仓库缺少 `jfdr6_test1_s1.mp3` 夹具导致静态音频 header 404，与本轮无关。84 份 Listening JSON 共 3,360 题扫描为 `missing_start=0 / invalid_start=0 / zero_start=0`；`git diff --check` 通过。
- 本地真实浏览器以剑 20 Test 4 完成匿名合成复盘：待核对 Q7 定位 `240.80s` 并同步高亮 “vegetarian” 对应原文；底部 Q3、当前题解析、显式按钮和复盘卡均回到约 `127.75s`；点击 Q17 自动切换 Section 2 / `ielts20_test4_s2.mp3` 并定位约 `349.3s`，题面点击也可从 Q18 回到 Q17。整套为 40 题 / 40 定位入口 / 40 可点击复盘卡；`390×844` 下 Q7 定位约 `240.74s`、无横向溢出，页面 console error/warning 为空。QA 临时数据库和四个 MP3 软链接均已精确清理，本地服务已停止。
- GitHub CI `33613290896` 与部署 `33613290696` 均为 **success**。生产 `/root/apps/studytracker` HEAD 已核对为 `09a26d60`、tracked 工作树干净；`studytracker.service` 自 `2026-09-02 17:17:59 CST` 起 active，`NRestarts=0`，监听 `127.0.0.1:5002`，保持 `workers=1 / gthread / threads=6` 和一主一 worker；部署后 journal 未见 Traceback、Exception、CRITICAL、ERROR 或 worker failure。SQLite 只读检查为 `quick_check=ok`、外键错误 0。
- 公网 `https://studytracker.xin/listening/test/ielts20_test4?section=1` 为 200，真实页面已包含 Q1–Q10 十个默认隐藏的正确时间入口（Q7 `定位音频 4:00`）以及错题、题面点击定位代码，console error/warning 为空。为避免写生产学习记录，生产没有提交合成答案；端到端点击证据来自同代码的本地匿名环境。没有后端、schema、生产数据库、题库 JSON 或小程序改动，也没有生产业务/学生数据写入；小程序未上传 / 提审 / 发布。本条将以 `[skip ci]` 文档提交同步，生产业务 HEAD 保持 `09a26d60`，无需二次部署。下一步仅需让学生刷新旧标签页后复核实际错题。

## 2026-09-02 网页刷题移动端高亮与复盘保留修复已上线

- 唯一发布工作树为 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`。业务提交 `6335485b2259cc41212885efc60300f3933e6612`（`fix: restore mobile practice highlighting`）已原子推送任务分支与 `origin/main`；既有未跟踪 `artifacts/` 保持原样，桌面脏旧工作树 `/Users/zhouxin/Desktop/studytracker` 未触碰。
- 学生“手机无法选中单词进行高亮”的反馈不能由桌面窄视口测试否定，且生产脚本确有对应缺口：它只在 `touchend` 后单次延迟读取当前 Selection；iOS / WKWebView 原生长按选区可能在该时点之后才最终确定，或在系统菜单切换时短暂折叠，导致高亮操作条不出现。当前候选同时监听 `selectionchange`、缓存最近有效范围、在 `0/120/320/600ms` 重试，明确恢复 `-webkit-user-select:text` / touch callout；移动操作条固定在底部导航上方，直接处理 `touchend`，长按自动滚动也不再丢失待处理选区。桌面 mouseup / 右键路径保留。
- 复盘丢失还有独立根因：8 月 30 日 `a31ac484` 新增的复盘卡 / 汇总 / 操作栏与动态多选提示会改变 `data-hl-root` 的文本指纹，MutationObserver 找不到旧 key 后拆掉画面高亮。修复将全部动态判分 / 复盘 chrome 排除出指纹，并让 Reading 使用始终存在、练习态隐藏的单一 review wrapper，保持旧 offset 兼容。高亮仍以当前浏览器 `localStorage` 保存 14 天，不是跨设备服务器同步。
- 题型专项提交后不再落到只有成绩摘要、没有题面的旧结果模板：学生 `/result` 现在复用完整 Listening / Reading 原题工作区，以 `read_only=true` 锁定所有答题与清除控件，提交成功统一 `location.replace(next_url)`。练习页与结果页共用无 token 的稳定任务路径作为高亮域，刷新复盘仍可恢复；错误 token 为 404、提交前 payload 继续脱敏。Reading 机经历史复盘 URL 同时修正回原 `/reading/jijing/...` 路径，避免 pathname 改变造成看似丢失。
- 精确验证：`node --check static/js/selection-highlight.js`、`git diff --check` 通过；`node --test tests/*.js` 为 **79 passed**，其中新增只读 DOM VM 回归 **4/4 passed**；高亮 / 题型专项 / 历史 / 工作区定向 Python 为 **38 passed**。全仓 Python 为 **611 tests / 2 failures**，失败仍是 `tests/test_static_audio_headers.py` 两项因仓库缺少静态音频夹具得到 404，与本轮无关。隔离 DOM 运行时验证“有效 selectionchange 后短暂折叠”“选区晚到 280ms”“touchend 后单次应用”和刷新恢复均通过；本地 `390×844` Listening / Reading / 听力机经用浏览器拖选均能出现工具条，Listening / Reading 点击高亮并刷新后仍在，页面无应用错误。独立移动竞态审阅与题型专项路由 / 安全审阅均为 **GO**。
- 功能覆盖需按页面族准确表述：原高亮功能的 Listening 整套、Reading 整套、听力机经三套模板均已修复；Reading 机经和雅思模考中的 Listening / Reading 复用这些模板，因此练习态同样覆盖；题型专项 Listening / Reading 现也复用完整模板并新增复盘保留。合并模考总复盘页、精听播放器、写作、TOEFL、入学测试等从未接入高亮器的页面不在本次范围，不能表述成“整个网站任意页面都支持高亮”。
- GitHub CI `33609634597` 与部署 `33609634380` 均为 **success**。生产 `/root/apps/studytracker` HEAD 已核对为 `6335485b`、tracked 工作树干净；`studytracker.service` 自 `2026-09-02 16:37:16 CST` 起 active，`NRestarts=0`，监听 `127.0.0.1:5002`，保持 `workers=1 / gthread / threads=6` 和一主一 worker；部署后 10 分钟日志未见 Traceback、Exception、CRITICAL、ERROR 或 worker failure。
- 生产 SQLite 只读检查为 `quick_check=ok`、外键错误 0。本机、服务器与公网 `selection-highlight.js` SHA-256 一致（`74da7e6b...`），两份模板本机 / 服务器哈希一致；公网 `/practice` 为 200，未登录 `/tasks` 为预期 302。公网 Listening 整套、Reading 整套、听力机经、Reading 机经四个样例页均为 200，并同时含 `data-hl-root` 与新高亮脚本。本轮没有数据库 / schema / 静态题库或小程序客户端改动，也没有生产业务数据写入；无需数据库迁移，小程序未上传 / 提审 / 发布。
- 仍需如实保留一个验证边界：自动化和桌面 Chromium 不能复制 iPhone Safari / 微信内置浏览器的原生长按手柄；部署后的浏览器控制连接在导航时超时，因此没有伪称完成生产交互点击。下一步请学生正常刷新（静态脚本为 `Cache-Control: no-cache`；若旧标签页仍异常则强制刷新），在 iPhone Safari / 微信内分别验证“长按选词 → 点击高亮 → 提交 → 进入复盘 → 刷新仍保留”。本条将以 `[skip ci]` 文档提交同步，不触发二次部署。

## 2026-09-02 `/tasks` 现场问题修复已上线

- 唯一发布工作树为 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`。业务提交 `5f9fedc2b3ebac6f1c8d0511ba9fbe798e5bca0c`（`fix: harden task management workflows`）已推送任务分支与 `origin/main`；桌面脏旧工作树 `/Users/zhouxin/Desktop/studytracker` 未触碰。既有未跟踪 `artifacts/` 仅存本机 QA 证据，没有提交或上传。
- 三个现场断点已合并修复：昨日任务列表不再被抽屉 flex 布局裁切，可独立滚动；每条昨日任务可直接进入准确任务并在检查器看到显式“删除任务”；主任务学生筛选输入中文姓、姓名、连续拼音或空格拼音时会显示可触摸 / 键盘操作的候选并同步筛选任务。
- 删除能力已从前端可发现性修复扩展为后端安全闭环：`/tasks` 与网页删除接口仅允许 teacher / assistant（admin 由全局角色规则放行），teacher 只能删除自己布置的任务；网页与小程序共用 `services/task_deletion.py`。仅 `pending` 且没有计时、提交、批改、练习或任何已映射 `task.id` 外键记录的误布置任务可取消，否则返回 409；共享 `PlanItem` 不会被提前软删，最后一个有效引用取消时才软删；操作保留审计记录。
- `Task` 删除采用不可复活的软取消：新增独立 `cancelled_at` tombstone，普通 ORM 查询全局排除该标记；即使学生请求在取消后迟到并把 `status` 覆盖为 `progress/done`，任务仍不可见。启动时 `ensure_legacy_schema()` 以 additive 方式增加 `task.cancelled_at` 与 `ix_task_cancelled_at`；重新布置会释放旧幂等键和访问 token。生产发布前只读预检为 SQLite `quick_check=ok`、外键错误 0、共享 `PlanItem` 11 组。
- 发布前精确验证：定向 Python **52 passed**；全仓（排除仓库既有缺失音频资产的 `tests/test_static_audio_headers.py`）**655 passed, 72 subtests passed**；Node 工作台 / 后台 / 矩阵 **9 passed**；GitHub CI 同款 dependency-light unittest **68 passed**、拼写队列通过；Python / JS syntax 与 `git diff --check` 通过。两路独立删除 / 安全审阅均给出 **GO**；其中一位额外用两个 SQLAlchemy 连接复现“取消后迟到写回 progress”，确认默认不可见、子记录保留且 `foreign_key_check=0`。
- 昨日任务滚动 / 删除的 1280×868 浏览器对照已通过并保存在本机 `artifacts/tasks-yesterday-delete-qa-20260902/`。学生筛选的结构、路由、姓名 / 拼音合同与自动化已通过，但因当时浏览器控制超时，没有新的 390×844 实现截图；根 `design-qa.md` 如实保留 `final result: blocked`。用户已明确接受该视觉证据缺口并要求与其他修复一起部署；这不等同于补拍完成。
- GitHub CI `33592609749`、任务分支 CI `33592601082` 与部署 `33592609800` 均为 **success**。生产 `/root/apps/studytracker` 业务 HEAD 已核对为 `5f9fedc2`、tracked 工作树干净；`studytracker.service` 自 `2026-09-02 12:55:15 CST` 起 active，`NRestarts=0`，监听 `127.0.0.1:5002`，保持 `workers=1 / gthread / threads=6` 和一主一 worker。部署后 journal 无 Traceback、Exception、CRITICAL、ERROR 或 worker failure。
- 生产 SQLite 只读复核：`quick_check=ok`、外键错误 0、`task.cancelled_at` 列与 `ix_task_cancelled_at` 索引均已创建，当前取消墓碑 0 条。未创建 / 删除真实任务，也未写学生数据；因此没有用生产数据执行破坏性“删除再重布置”冒烟。公网与内网 `/tasks` 未登录均按预期 302 到登录；两个 workspace CSS 与任务 JS 的本地 / 服务器 / 公网 SHA-256 一致，模板本地 / 服务器哈希一致。小程序接口代码随服务端部署，但本轮不包含微信小程序客户端上传 / 提审 / 发布。
- 本条之后以 `[skip ci]` 文档提交同步最终发布事实；届时远端 `main` 会领先生产业务 HEAD 一个纯文档提交，生产无需再次重启。下一步仅需管理员刷新正式 `/tasks`，用真实账号确认昨日列表滚动、删除入口和中文 / 拼音候选观感；不要为验收删除已有学习记录的任务。

## 2026-09-02 `/tasks` 学生姓名 / 拼音筛选候选（发布前记录，视觉 QA 待补）

> 本节保留发布前实现与证据现场；commit / push / deploy 状态以上一节为准，勿按本节旧“未发布”描述重复发布。

- 工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`，HEAD `852f4d822de62753be78bd22c76938b9ac6aa976`；`HEAD...origin/main=0 0`、`HEAD...origin/codex/admin-option2-full-suite=0 0`。桌面脏旧工作树 `/Users/zhouxin/Desktop/studytracker` 未触碰。当前未提交 tracked 改动为 `design-qa.md`、`docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`、`templates/tasks.html`、`static/js/tasks_workspace.js`、`static/tasks_workspace.css`、`static/tasks_workspace_final.css`、`tests/test_task_assignment_history.py`、`tests/test_tasks_workspace_structure.js`；另有既有未跟踪 `artifacts/`。其中昨日任务滚动 / 删除入口改动来自同一未提交工作批次，本节新增的是主筛选自动补全、匹配与相应测试 / 文档。
- 根因是主筛选 `#filterStudent` 只有普通输入和任务行字符串过滤，虽能把 352 条过滤到相关任务，却从未渲染学生候选。现在输入框下方新增可访问 listbox，复用既有 `student_picker_options.search`，支持中文姓 / 姓名、连续拼音与空格拼音；点选后填写完整姓名、立即过滤并收起。ArrowUp / ArrowDown / Enter / Escape、鼠标 / 触摸点选、失焦、清空和“没有匹配的学生”空态均已覆盖。
- 主任务过滤同步使用同一姓名 / 拼音匹配器，因此输入 `xin` 不只显示候选，也会真正筛出对应学生任务；未建档历史任务仍保留中文姓名字符串包含匹配作为后备。移动候选最多 12 人、`max-height:min(260px,32dvh)`、独立纵向滚动、触摸项最小 `44px`，字段使用独立 `<label for>` 和完整 combobox / listbox ARIA 合同。
- 用户源截图为 `/tmp/codex-remote-attachments/01a05850-a764-7672-8bbb-93aafacb13ce/D5615B5D-4066-4DE0-814D-484871EC44D3/1-照片-1.jpg`（`589×1280`）。本轮本机内置预览窗口无可控会话，已连接 Chrome 能列出本地任务页但新建 / 接管 / 截图均超时，因此未取得实现截图或同图对照；根 `design-qa.md` 最新结果按 Product Design 规则为 `final result: blocked`，阻塞项仅为浏览器渲染证据，不是代码 / 路由失败。下一位 agent 必须先在 `390×844` 补拍“辛”与 `xin` 候选展开态并完成同图比较，再把 QA 改为 passed。
- 本机忽略的合成 `app.db` 曾临时加入固定 ID `99001/99002` 的两名“辛”姓合成学生及两条任务；登录态 Flask 路由返回 200，HTML 包含中文姓名、`xintongxuejia` 与对应任务行。4 条临时记录已精确清理，剩余 `0`，`PRAGMA quick_check=ok`、无外键错误。开发预览目前运行于 `http://127.0.0.1:5088/tasks`，数据库仍只含原有合成数据。
- 精确验证：`node --check static/js/tasks_workspace.js`；`node --test tests/test_tasks_workspace_structure.js tests/test_admin_suite_v2_structure.js` → **7 passed**；`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q tests/test_task_assignment_history.py tests/test_task_assignment_routes.py` → **12 passed**（仅既有 SQLAlchemy deprecation warnings）；登录态 Flask 路由 / 合成中文与拼音合同检查通过；`git diff --check` 通过。
- 当前全部业务 / 文档改动均未 commit、未 push、未 deploy；生产数据库 / 服务 / 公网未触碰，小程序未改 / 未上传 / 未提审 / 未发布。下一步先补浏览器视觉证据；用户明确授权发布后，再从本工作树提交并推送 `main` 触发部署，随后做生产只读健康检查与登录后的真实数据冒烟。

## 2026-09-02 `/tasks` 昨日任务可滚动、删除入口可发现（发布前记录）

> 本节保留发布前实现与浏览器验收现场；commit / push / deploy 状态以上一节为准。

- 工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`，HEAD `852f4d822de62753be78bd22c76938b9ac6aa976`；`HEAD...origin/main=0 0`、`HEAD...origin/codex/admin-option2-full-suite=0 0`。起始 tracked 工作树干净，仅有既有未跟踪 `artifacts/`；本轮修改 `templates/tasks.html`、`static/tasks_workspace_final.css`、`static/js/tasks_workspace.js`、两个定向测试、根 `design-qa.md` 与本交接 / 工作日志。桌面脏旧工作树 `/Users/zhouxin/Desktop/studytracker` 未触碰。
- 根因是抽屉正文为纵向 flex，而昨日任务 panel 允许 shrink 且自身 `overflow:hidden`，造成数据已渲染但被裁切。最终级联禁止抽屉正文直接子项收缩，并把昨日任务列表变成有 max-height、独立 `overflow-y:auto`、可键盘聚焦的滚动区；抽屉自身仍可继续滚到任务类别、后续选择器与底部“添加”。
- 每条昨日任务新增“管理 / 删除”：关闭抽屉，按学生 + 昨日日期过滤主列表，翻到对应分页并选中准确任务。右侧检查器新增折叠区外的显式危险态“删除任务”；仍转发既有受权限保护的删除接口与不可恢复二次确认。成功后同步列表、昨日快照、周期 / 工具栏计数和检查器；403、网络及非 JSON 错误均恢复按钮并给出中文反馈，“更多操作”不再重复复制编辑 / 删除。
- Chrome 使用本地忽略的合成 `app.db` 与合成管理员在 CSS viewport `1280×868` 验收：6 条昨日任务时 list `clientHeight=278` / `scrollHeight=476` / `overflow-y=auto`，默认桌面进一步验证 `scrollTop 0→168`；drawer body `658/828`，无横向溢出。“管理 / 删除”共 6 个，首个入口准确选中任务并聚焦显式删除按钮。未接受删除确认、未通过产品删除任何现有任务。
- 视觉证据仅本机可见：`artifacts/tasks-yesterday-delete-qa-20260902/`；用户截图与实现同图对照为 `reference-vs-drawer.png`，根 `design-qa.md` 顶部为 `final result: passed`。验收临时增加的 4 条合成记录已按固定 ID 精确清理，剩余 0，`PRAGMA quick_check=ok`；既有忽略 `app.db` 保留，合成数据预览已重新运行于 `http://127.0.0.1:5088/tasks` 供用户检查。
- 精确验证：`node --check static/js/tasks_workspace.js`；`node --test tests/test_tasks_workspace_structure.js tests/test_admin_suite_v2_structure.js` → **6 passed**；`/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q tests/test_task_assignment_history.py tests/test_task_assignment_routes.py` → **12 passed**（仅既有 SQLAlchemy deprecation warnings）；`git diff --check` 通过。
- 当前所有本轮 tracked 改动均未 commit、未 push、未 deploy；生产数据库 / 服务 / 公网未触碰，小程序未改 / 未上传 / 未提审 / 未发布。下一步是在用户明确授权后，从本工作树提交并推送 `main` 触发部署，再做生产只读健康检查与登录后的真实数据冒烟。

## 2026-09-01 后台左上角 Logo 已恢复清晰显示

- 工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`。业务提交 `f2a7c647e1a48512769611752458c4c8a98d0eae`（`fix: restore visible sidebar logo`）已推送任务分支与 `origin/main`；本条交接随后以 `[skip ci]` 文档提交同步。桌面脏 `main@6ded77d2` 仍未触碰。
- 根因有两项：共享后台的 teal 图标落在近似 teal 底块上，轮廓对比度过低；独立入学测试页则把带大面积白边的 1024×1024 整张品牌图压进 42px，主体几乎不可见。用户提供的 `/Users/zhouxin/Desktop/entrepreneurship/宣传材料/logo.PNG` 与仓库 `static/brand/sagepath-logo.png` SHA-256 完全相同，因此没有重复提交二进制资产。
- `templates/base.html` 与 `entrance_web/admin/invitations.html` 统一使用已存在的透明 `static/brand/sagepath-mark.png`；图标容器改为米白底、细描边和轻阴影，深墨侧栏上可清晰识别。入学测试页改用绝对 `/static/...` 路径，避免目录相对路径和整图缩放问题；新增结构回归锁定路径与高对比底色。
- 验证：`node --test tests/test_admin_suite_v2_structure.js tests/test_tasks_workspace_structure.js` → **5 passed**，`git diff --check` 通过。本机浏览器实际核对材料库与入学测试两种壳层：图片均 complete，原始尺寸 `238×210`、显示尺寸 `42×42`、背景 `rgb(255,250,242)`，左上角截图确认清晰。
- GitHub CI `33523054279` 与部署 `33523054249` 均 **success**。生产 HEAD `f2a7c647`、tracked 工作树干净；服务 active，监听 `127.0.0.1:5002`，保持 `workers=1 / gthread / threads=6`。生产 SQLite 只读 `quick_check=ok`、外键错误 0，部署后 journal 无应用错误。公网 CSS、入学测试 HTML 与品牌图均已核对为新版本；未写生产业务数据，小程序未改 / 未发布。
- `artifacts/` 与本地合成 `app.db` 继续未跟踪、仅本机可见。下一步只需管理员刷新正式后台（若标签页长期未刷新可强制刷新一次）确认现场观感。

## 2026-09-01 方向 2 后台全功能区已发布

- 发布工作树 `/Users/zhouxin/.codex/worktrees/admin-option2-full-suite`，分支 `codex/admin-option2-full-suite`。业务提交 `b05e15b42672ccde39a722e9672e36f02cf639a2`（`feat: redesign full admin suite`）已推送任务分支与 `origin/main`；本条交接随后以 `[skip ci]` 文档提交同步。桌面原工作树 `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`、落后 origin 且含来源不明的既有改动；本轮完全未触碰。
- 本轮在现有 `/tasks` 方向 2 与统一布置 / 防重复功能之上，为侧边栏全部 12 个入口落地统一后台壳层：`templates/base.html`、新增 `static/admin_suite_v2.css` / `static/js/admin_suite_v2.js`，以及材料、词汇、任务、批改、课程计划、刷题、配卷、入学测试、报表、阶段报告、批量添加、用户模板。继续使用真实 Sage mark、页头波纹与 Font Awesome；未伪造 SVG / emoji 图标。
- `/tasks` 取消超宽屏横向摊薄：主内容最大 1680px，日期带、筛选、任务行、进度与检查器恢复自然桌面高度；`1440×1024` 与 `2048×872` 均已浏览器复验。题型专项仍在“布置新任务”抽屉内，旧入口保留兼容；历史矩阵、重复确认、复训原因、幂等 / 409 服务端能力均未回退。
- 其他 11 页统一为适合各自业务的紧凑列表 / 表格 + 右侧检查器或业务预览。原有真实操作入口均保留：发布 / 查看 / 编辑 / 删除、批改、计划 / 报告 PDF、模考口令 / 成绩、入学邀请、筛选 / 图表 / 导出、批量预览 / 创建、学生与系统账号管理。浏览器首次发现并修复 `templates/users.html` 的循环变量作用域 500；同时把刷题页新增的导航 / 预览入口改为按钮驱动，避免重复输出既有题库链接。
- 浏览器本地服务为 `http://127.0.0.1:5088`，使用忽略的合成 `app.db` 与合成管理员；12 / 12 路由均返回 200。`artifacts/admin-suite-v2-qa-20260901/` 保存本机忽略的逐页截图，根 `design-qa.md` 顶部记录目标 / 实现成对对照与 `final result: passed`。本地测试账号凭据未写入交接；`artifacts/` 仍为未跟踪、本机可见，不属于发布包。
- 精确验证：`node --test tests/test_tasks_workspace_structure.js tests/test_admin_suite_v2_structure.js` → **5 passed**；`node --check static/js/admin_suite_v2.js` 与 `node --check entrance_web/assets/admin.js` 通过；`git diff --check` 通过。`python -m pytest -q tests/test_practice_portal_catalog_grouping.py tests/test_task_assignment_routes.py tests/test_question_type_practice_routes.py tests/test_teacher_practice_access.py tests/test_entrance_sessions.py` → **34 passed**；`python -m pytest -q --ignore=tests/test_static_audio_headers.py` → **642 passed, 72 subtests passed**。完整 pytest 的仅剩两项失败来自仓库本地缺少既有静态音频测试资产，和本轮页面实现无关。
- GitHub CI `33520182316` 与部署 `33520182295` 均为 **success**。生产 `/root/apps/studytracker` 业务 HEAD 已核对为 `b05e15b4`，tracked 工作树干净；`studytracker.service` active，监听 `127.0.0.1:5002`，为 `workers=1 / gthread / threads=6`，实际一主一 worker。部署后 journal 无 Traceback、Exception、CRITICAL、ERROR 或 worker failure。
- 生产 SQLite 仅做只读检查：`PRAGMA quick_check` 为 `ok`、外键错误 0；未写生产业务 / 学生数据。公网 `/practice` 与入学邀请页 200，十个需登录后台入口均按预期 302 到登录；新 CSS / JS 的本地、服务器与公网 SHA-256 一致。小程序无改动、未上传 / 提审 / 发布。下一步只需由管理员登录正式站逐页做真实数据冒烟；不得从桌面脏 `main` 合并或覆盖。

## 2026-09-01 `/tasks` 统一任务布置与防重复已发布

- 发布工作树为 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`，分支 `codex/unified-task-assignment`，基线 `846900c65e3b094354c4ebb3d3367a7a918b0b0a`。业务提交 `e971556fb9eae40b9584d419b782b197e5d09611` 和仅整理本任务 imports 的 `6e82b264506ec5dcbfb8c77fd21e01b2c258f1b4` 已推送任务分支与 `origin/main`。生产业务 HEAD 为 `6e82b264`。
- GitHub Actions 部署 `33512182679` 与最终部署 `33512536754` 均为 success；对应 CI `33512182660` / `33512536726` 的 test job 通过。全仓 Ruff job 仍会报既有 `add_*.py` 迁移脚本的 advisory 问题，但本任务 5 个 Python 文件的定向 Ruff 已 `All checks passed`。
- Sol 发布前/质量修正后均重跑：任务与路由 **46 passed, 254 warnings, 2 subtests**，旧任务/学生端/听写 **55 passed, 1189 warnings, 3 subtests**，Node **23/23**；py_compile、两个 JS syntax check、`git diff --check` 通过。警告均为既有 SQLAlchemy deprecation。
- 生产 `/root/apps/studytracker` 的 tracked 文件干净（保留 17 个既有未跟踪备份/调度文件），`studytracker.service` 自 `2026-09-01 21:18:33 CST` 起 active；监听 `127.0.0.1:5002`，为 `workers=1 / gthread / threads=6`。最终部署后日志只有正常 stop/start/worker boot，无 Traceback、Exception、CRITICAL 或 worker failure。
- 生产 SQLite 只读核对为 `quick_check=ok`、外键错误 0；`task.assignment_idempotency_key` 及唯一索引 `ix_task_assignment_idempotency_key` 已存在。发布仅应用这项 additive schema 兼容补齐，没有创建测试任务、修改学生记录或写生产业务数据。
- 公网 `/tasks` 未登录请求按预期 302 到 `/login?next=%2Ftasks`。两个 workspace CSS、两个 JS 与页头图的本地/生产/公网 SHA-256 一致；本轮不登录生产后台，避免读取或触碰真实学生数据。小程序无改动，未上传/提审/发布。
- 本机 `artifacts/` 视觉证据仍为未跟踪文件，忽略的合成 `app.db` 与 5079 体验环境未纳入 Git 或生产。本节随一个 `[skip ci]` 文档提交推送，不触发第三次业务部署；下一步只需观察真实 Admin 使用反馈。

## 2026-09-01 `/tasks` 方向 2 · Sol 第四次 exact Chrome 最终验收通过

- 事实现场：worktree `/Users/zhouxin/.codex/worktrees/c56a/studytracker`，detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`，`HEAD...origin/main=0 0`。统一任务入口、防重复、视觉返修、测试和证据仍全部为本机未提交/未跟踪改动；未 commit、push、deploy 或写生产数据库。
- Sol 已读取最终真实 diff，并在 Chrome capability 设置的 CSS viewport `1440×1024` / `390×844` 独立复验。桌面实现图 `artifacts/sol-visual-qa-20260901/tasks-workspace-1440x1024-sol-approved.png`，目标同图对照 `target-vs-sol-1440x1024-approved.png`；移动首屏/普通抽屉/题型专项/检查器证据同目录以 `*-sol-approved.png` 命名。`design-qa.md` 当前覆盖结论为 `final result: passed`。
- 1440 实测：sidebar 176、header 110、tabs/date/filter `46/44/64`、thead/row/footer `32/59/40`、inspector 460，核心工作区 `y=272..733`；`innerWidth=1440`、document/body `1425`。390 实测 document `375`；移动状态与截止日期 computed `display=block`，卡片首屏可见。
- 抽屉是 header/body/footer 三段：390 题型专项 header `0..127`、body `127..623`（`1498/496` scroll/client）、footer `623..844`，overlap `0`；五来源、专项多学生与后续预览/历史区域可滚动，发布区不遮字段。移动检查器完整显示信息、状态/计时与并排主操作。
- Sol 交互抽查：搜索 1 条、日期 2 条/复原 6 条、任务行同步检查器、编辑弹窗打开/取消、更多操作菜单、题型专项来源切换均通过；页面源 console error/warning `[]`，两视口无横向溢出。本轮没有再次发布任务或写本地业务数据。
- 最终自动化（Sol 重新执行）：Python `40/46/55 passed`（分别 `152/254/1189 warnings`，`2/2/3 subtests`）；Node `23/23 passed`；py_compile、两个 node check、`git diff --check` 通过。防重复、幂等、409、复训审计、专项矩阵和旧任务/学生端能力无回归。
- 本地体验环境仍保留：合成 `app.db`，Flask `127.0.0.1:5079` 正在运行，Chrome 停留于最终 `/tasks` 页面；仅本机可见。生产浏览器、生产数据库和部署均未验证/未执行。下一步必须由用户决定是否统一 commit/push/deploy；未获授权前不得发布。

## 2026-09-01 `/tasks` 方向 2 第四轮视觉残留修复（Luna，待 Sol 第四次 exact Chrome 复验）

- 继续在 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`、detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`、`HEAD...origin/main=0 0` 工作；仅修抽屉覆盖和桌面检查器空高，未改任务防重复/409/幂等/复训业务逻辑，未 commit、push、deploy 或写生产数据库。
- `templates/tasks.html` 现在把抽屉拆成 header、独立可滚动 body、静态 publish footer 三行；`static/tasks_workspace_final.css` 最终级联强制 `align-items:stretch`、body `overflow-y:auto`、footer `position:static`，并把桌面 inspector 高度压为 `clamp(460px, calc(100vh - 564px), 500px)`。`tests/test_tasks_workspace_structure.js` 覆盖非 overlay footer、body 滚动、compact inspector、移动状态/截止日期和双主操作并排。
- IAB 实际视口仅为 `1280×720`：题型专项 body `y=113..623`、client `510`、scroll `1034`，静态 footer `y=623..720`、无覆盖；普通/专项五来源均可见。工作区 header/tabs/date/filter/table/row/footer 为 `110/46/44/64/32/59/40px`，inspector `460px`，`document/body.scrollWidth=1265`，页面源 console error/warning `[]`。证据：`artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-final.png`、`tasks-drawer-qtype-1280x720-final.png`、`target-vs-drawer-qtype-1280qa-final.png`（后者明确标注非 exact 对照）。
- 最终回归：五文件 Python **40 passed, 152 warnings, 2 subtests**；扩展六文件 **46 passed, 254 warnings, 2 subtests**；旧任务/学生端/听写 **55 passed, 1189 warnings, 3 subtests**；Node 指定三文件+矩阵 renderer+工作台结构 **23/23**；`py_compile`、两个 `node --check`、`git diff --check` 通过，仅既有 SQLAlchemy deprecation warnings。
- `design-qa.md` 仍为 **`final result: blocked`**：IAB 无 viewport capability，Luna 未伪造 1440×1024/390×844，等待 Sol 用可控 Chrome 完成第四次 exact 复验与同视口目标对照。临时 5087/临时库待本轮收尾清理；用户体验环境 app.db/5079 不触碰、继续仅本机可见。

## 2026-09-01 /tasks 方向 2 第三轮视觉残留修复（Luna，等待 Sol exact Chrome 复验）

- 继续在 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`、detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`、`HEAD...origin/main=0 0` 工作；未 commit、push、deploy 或写生产数据库。
- 只处理视觉级联与首屏密度：新增最后加载的 `static/tasks_workspace_final.css`；移动任务卡强制恢复状态/截止日期可见，抽屉发布区使用 sticky CTA 并预留 `scroll-padding-bottom`，桌面页头/页签/日期/筛选/任务行/分页压缩，检查器“调整任务/查看学生进度”并排，未改防重复、409、幂等、复训审计和 API 合同。新增结构回归在 `tests/test_tasks_workspace_structure.js`。
- IAB 实际仅 `1280×720`：页头 110.09、页签 46、日期条 44、筛选 64、表头 32、首行 59、分页 40；状态/截止日期 computed visible，检查器两主操作同一行，`document.scrollWidth=1265`，页面源 console error/warning `[]`。新截图：`artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-repair-final2.png`；目标与实现同次组合图：`artifacts/tasks-workspace-qa-20260901/target-vs-current-repair-final2-1280qa.png`。IAB 无 viewport capability，未伪造 1440/390 证据；`design-qa.md` 保持 `final result: blocked`，等待 Sol 第三次 exact Chrome 复验。
- 本轮精确回归：指定五文件 Python **40 passed, 152 warnings, 2 subtests**；六文件任务路由扩展 **46 passed, 254 warnings, 2 subtests**；旧任务/学生端/听写 **55 passed, 1189 warnings, 3 subtests**；Node 三指定文件+矩阵 renderer+工作台结构 **23/23**；`py_compile`、两个 `node --check`、`git diff --check` 通过。仅既有 SQLAlchemy 弃用类 warnings。
- 本轮独立临时 5087/数据库仅用于 IAB QA，已清理；用户体验环境的 `app.db` 与 5079 未触碰、继续保留供用户体验。下一步仅由 Sol 用可控 Chrome 复验 exact 移动状态/截止日期、sticky CTA 覆盖边界、1440 密度和目标并排图，不要宣称 Sol 已验收。

## 2026-09-01 /tasks 方向 2 第二轮视觉返修（Luna，本轮仍待 Sol exact viewport 复验）

- 现场仍为 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`、detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`、`HEAD...origin/main=0 0`；既有未提交/未跟踪统一入口、防重复、矩阵和测试成果均保留，本轮未 commit、push、deploy 或写生产数据库。
- 根据 Sol 的精确视口审阅，继续收紧 `/tasks` 首屏：侧栏 176px；页头 overline 为 `TASKS`，说明独立显示；日期当前日使用 Sage 实心选中态；筛选压成单行桌面/两列移动布局；隐藏额外任务列表标题工具条；任务行压缩并保留状态、进度和截止日期；检查器改为信息体滚动、状态/计时与“调整任务/查看学生进度”固定可见，打开学生任务留在“更多操作”。
- 布置抽屉新增明确 `task-assignment-meta` 单列/双列布局和五来源 grid；移动发布区改为非覆盖式流布局，修复来源被 sticky 发布区遮挡及日期/学生之间的空洞。无服务端防重复逻辑、API 合同、题库、答案或评分规则改动。
- 本轮实际浏览器仅能使用 IAB 的 `1280×720`：侧栏 176px，工作区从 y=146 开始，`document/body.scrollWidth=1265`；检查器主操作可见，编辑弹窗可打开/取消，抽屉五来源数量为 5，刷新后页面源 console error/warning `[]`。新证据：`artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-repair-final.png`、`target-vs-current-repair-final-1280qa.png`。IAB 无 viewport capability，未伪造 1440×1024 或 390×844。
- 最终回归：用户指定五文件 Python **40 passed, 152 warnings, 2 subtests passed**；扩展六文件 **46 passed, 254 warnings, 2 subtests passed**；旧任务/学生端/听写 **55 passed, 1189 warnings, 3 subtests passed**；Node 指定三文件 **19/19 passed**；Node 含矩阵与工作台结构 **23/23 passed**；`py_compile`、两个 `node --check`、`git diff --check` 通过。新增结构断言覆盖 `TASKS`/说明、主操作语义、移动状态/截止日期 cascade、紧凑检查器和抽屉布局。
- 本轮独立临时 `/tmp/studytracker-visual-repair.HjtLhZ` 与 5087 已清理；用户保留的合成体验 `app.db` 与 5079 未触碰、仍仅本机可见。`design-qa.md` 当前结论为 **final result: blocked**，阻塞仅为等待 Sol 使用可控 Chrome 补 exact 1440×1024/390×844 渲染、overflow、console 和同视口对照；不得把历史 Sol passed 记录当作本轮结论。

## 2026-09-01 /tasks 方向 2 首屏信息架构返修（Luna，本轮待 Sol exact viewport 复验）

- 现场：`/Users/zhouxin/.codex/worktrees/c56a/studytracker`，detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`，`HEAD...origin/main=0 0`。起始状态为 `## HEAD (no branch)`，既有未提交/未跟踪的统一入口、防重复、矩阵、测试和旧视觉证据全部保留；本轮未 commit、push、deploy 或写生产数据库。
- 本轮改动：`templates/base.html`、`static/style.css`、`templates/tasks.html`、新增 `static/tasks_workspace.css`、`static/js/tasks_workspace.js`、正式页头资产 `static/brand/tasks-header-wave.png`、新增 `tests/test_tasks_workspace_structure.js`，并更新 `design-qa.md`、本交接文档和 `docs/WORKLOG.md`。未改服务端防重复 API 合同、题库 JSON、答案或评分规则。
- 首屏已重排为深墨侧栏 → 页头搜索/提醒/布置 → Week/Month/Year → 逐日日期条 → 学生/分类/状态/截止日期筛选 → 统一列表 → 右侧检查器；统计/Recent/Top/备忘录降为次级折叠区。列表行迁移为头像/姓名、类型图标、标题范围、计划/实际用时、状态进度、截止日期；检查器保留状态、计时、完成率、正确率、编辑、删除、批改、轨迹等真实入口；抽屉五种来源和专项多学生逻辑继续复用。
- 视觉/行为模块拆到 `static/tasks_workspace.css` 与 `static/js/tasks_workspace.js`；基础导航改用仓库正式 Sage Path mark 和 Font Awesome 图标；页头使用 sage 曲线资产。新增静态结构回归覆盖首屏顺序、五种来源、正式资产、响应式类和分页/日期模块。
- 自动化：用户指定五文件 Python **40 passed, 152 warnings, 2 subtests passed**；含任务路由扩展六文件 **46 passed, 254 warnings, 2 subtests passed**；旧任务/学生端/听写回归 **55 passed, 1189 warnings, 3 subtests passed**；Node 三指定文件 + matrix renderer + workspace structure **23/23 passed**；`py_compile`、`node --check static/js/tasks_workspace.js`、`git diff --check` 通过。警告仍为既有 SQLAlchemy datetime/Query deprecation。
- IAB 当前可控视口实际为 `1280×720`，没有 viewport capability，未伪造 exact `1440×1024` 或 `390×844`。干净任务页：`document/body.scrollWidth=1265`，console error/warning `[]`；已实测首屏顺序、搜索、日期选择、分页、检查器更多菜单、普通/题型专项抽屉。证据：`artifacts/tasks-workspace-qa-20260901/tasks-workspace-1280x720-clean.png`、`task-assignment-drawer-1280x720.png`、`target-vs-current-1280qa.png`。根目录 `design-qa.md` 已按规范记录五项 fidelity surfaces、同一次并排输入、P2 viewport evidence gate，并保持 `final result: blocked`。
- 本轮创建的独立临时 QA 数据库 `/tmp/studytracker-qa.IUENjE` 已清理，5087 已停止；用户保留的合成体验环境 `app.db` 与 5079 不动、仍仅本机可见。下一步由 Sol 使用可控 Chrome 独立补 exact 1440×1024/390×844 截图、overflow/console 和同视口目标对照，再决定 design QA 最终结论。

## 2026-09-01 用户触发的独立视觉复核：方向 2 未通过

- 用户指出 Luna 最终实现没有忠实按照任务管理效果图设计。独立复核使用最终截图
  `artifacts/tasks-list-inspector-desktop-1440x1024-final.png`，不是早期版本；与目标图并排证据为
  `artifacts/audit-tasks-design-20260901/01-target-vs-final-implementation.png`。
- 结论为结构级视觉未通过：目标的周/月/年主标签、逐日日期条、统一任务列表、头像/类型/进度/截止日期信息、完整右侧检查器、
  页头曲线和图标化导航均未忠实还原；实现仍保留旧后台的二级标题、日期摘要卡、筛选卡、按学生分组、备忘录和表格控件堆叠。
- 统一任务入口、题型专项合并、重复矩阵、幂等和 409 防护等功能成果可继续保留；下一步应只重做视觉壳层与任务首屏信息架构，
  不回退已完成的服务端防重复能力。`design-qa.md` 顶部已写入覆盖性结论，原有“视觉验收通过”不得再作为当前事实。
- 本轮只新增独立对照图并更新审计/交接文档，没有修改业务代码、数据库或生产服务；未运行项目功能测试，未 commit、push、deploy。

## 2026-09-01 /tasks 方向 2 统一任务入口与重复发布防护（仅本机，未发布）

### 本轮本地真实体验环境（仅本机，保留中）

- Sol 为用户测试页面真实体验，在本工作树创建并保留本地 `app.db`：仅含合成数据（1 个体验管理员、3 个 Demo 学员、1 个 Demo 材料、6 条多来源/多状态任务）。
- 本地 Flask 开发服务当前保留在 `http://127.0.0.1:5079`；Chrome 已登录本地体验管理员并停留在 `/tasks`，统一“布置新任务”抽屉已打开，供用户继续体验。
- 没有生产数据库写入或部署；`app.db*`、5079 服务及浏览器会话均仅本机可见，可随时清理。未记录演示账号密码、令牌或其他敏感信息。

### 2026-09-01 P1 返修：题型专项学生 × 题组矩阵

- 事实工作树仍为 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`；detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`，本次返修前沿用上一轮脏状态 `## HEAD (no branch)`，`HEAD...origin/main=0 0`；没有 commit、push、deploy 或生产数据库写入。
- `services/task_assignment_duplicates.py` 现在为 question_type 返回 staff-safe `resource.units` 和完整 `matrix_rows`；每名学生、每个请求的 `group_id` 恰好一行。命中行保留原任务/日期/状态/完全或部分重复/查看入口，未命中行明确“未布置”；普通文字仍为“无法自动判断”。
- `static/js/task_assignment_matrix.js` 为可单测 renderer，`templates/tasks.html` 通过它渲染预览和 409 冲突；409 不会退化成历史 matches 的笼统汇总。新增 `tests/test_task_assignment_matrix_renderer.js`，并补服务与路由级 2 学生 × 2 题组回归，断言四格结构和 token-free 响应。
- 真实本地 Chromium `127.0.0.1:5079` 使用合成 Demo Student One / Demo Student Two：预览四格为“一格历史 + 三格未布置”；预览后制造第二位学生并发历史，点击发布真实返回 `409 duplicate_assignment_conflict`，抽屉仍显示四格；1440×1024 和 390×844 均无横向溢出，console error/warning `[]`。截图：`artifacts/tasks-qtype-matrix-desktop-1440x1024-final.png`、`artifacts/tasks-qtype-matrix-mobile-390x844-final.png`、`artifacts/tasks-qtype-matrix-409-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-mobile-390x844.png`。
- 本次新增/修改文件：`services/task_assignment_duplicates.py`、`static/js/task_assignment_matrix.js`、`templates/tasks.html`、`tests/test_task_assignment_deduplication.py`、`tests/test_question_type_practice_routes.py`、`tests/test_task_assignment_matrix_renderer.js`、`design-qa.md`、本交接文档和 `docs/WORKLOG.md`；上一轮未提交改动仍全部保留，未跟踪浏览器证据在 `artifacts/`。
- 精确验证命令与结果：用户指定 Python 五文件命令 **40 passed, 2 subtests passed**；含 `tests/test_task_assignment_routes.py` 的扩展集合 **46 passed, 2 subtests passed**；相关任务/学生端/听写回归（`tests/test_task_review_permissions.py tests/test_miniprogram_task_visibility.py tests/test_miniprogram_task_routing.py tests/test_listening_cloze_progress_api.py tests/test_dictation_review.py`）**55 passed, 3 subtests passed**；用户指定 Node 三文件命令 **19/19 passed**；新增 `node --test tests/test_task_assignment_matrix_renderer.js` **1 passed**；Python `py_compile`、`node --check static/js/task_assignment_matrix.js`、`git diff --check` 均通过。下一步 agent 只需复核最终 `git status --short --branch`；如需跨机器同步，先取得 commit/push 授权。

### 2026-09-01 P2 返修：原子题组格状态语义（仅本机）

- 保留任务级重复结果的事实：G1+G2 请求命中历史完整 G1 时，`students[].matches[].overlap_type` 仍是 `partial`，不改发布阻止/确认策略或审计；仅在 question_type 的每个 `student × group` `matrix_rows` 命中格返回 `overlap_type: exact`。
- `static/js/task_assignment_matrix.js` 现在优先使用 `row.overlap_type`，无该字段的旧响应仍回退到 `match.overlap_type`；原任务 ID、日期、状态、staff-safe 查看入口仍从 `match` 读取。
- Python/JS 回归明确断言：2 名学生 × 2 个 group 为 4 格；甲-G1 task-level 为 `partial`、matrix row 为 `exact` 且 HTML 为“完全重复”，另外三格为“未布置”，返回与渲染均不含 token。
- 真实本地 Chromium 用临时合成 Demo Student One / Demo Student Two 重做四张证据图：预览桌面/390px 与真实 `409 duplicate_assignment_conflict` 桌面/390px；预览命中 G1 显示“完全重复”，409 命中 G1/G2 亦显示“完全重复”。桌面 `innerWidth=1440 / document.body.scrollWidth=1425`，移动 `innerWidth=390 / document.documentElement.scrollWidth=375 / body.scrollWidth=375 / drawer.scrollWidth=358`；四图矩阵单元均完整可见，console error/warning `[]`。路径仍为 `artifacts/tasks-qtype-matrix-desktop-1440x1024-final.png`、`artifacts/tasks-qtype-matrix-mobile-390x844-final.png`、`artifacts/tasks-qtype-matrix-409-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-mobile-390x844.png`。
- 本次最终验证：用户指定 Python **40 passed, 2 subtests passed**；扩展任务路由集合 **26 passed**；相关旧回归 **55 passed, 3 subtests passed**；用户指定 Node **19/19 passed**；矩阵 renderer **1 passed**；py_compile、JS syntax check、`git diff --check` 均通过，仅有既有 SQLAlchemy datetime/Query deprecation warnings。
- 本地 Flask 服务已停止，`app.db`、`app.db-shm`、`app.db-wal` 临时数据已清理；仅用于浏览器验收。本轮未 commit、push、deploy、写生产数据库；不要宣称 Sol 已验收。

### 2026-09-01 P2 返修：409 内部错误码改为可操作中文提示（仅本机）

- API 合同保持不变：后端继续返回 `error=duplicate_assignment_conflict`；前端共享 renderer 新增错误码映射，用户看到“检测到重复任务：请查看下方历史记录；如需复训，请二次确认并填写原因。”，未知错误仍显示通用“发布失败：…”文案。
- 题型专项 409 先调用 `__renderTaskDuplicateResult(data)` 保留完整学生×题组矩阵，再设置中文 `#taskQtaStatus`；普通/材料/听力/阅读 409 也先保留矩阵，再将中文提示插入历史容器，不覆盖逐学生/逐资源详情。
- 新增 renderer JS 测试断言映射不泄露内部码、未知错误不误映射；既有矩阵、409、token-free 与 task routes 回归继续通过。
- Chrome 真实本地验收：Chrome 页面源实际收到 409，桌面和 390px 均显示完整四格；桌面同时可见中文提示，移动端 DOM 中文提示和四格均核对；1440 `body/document scrollWidth=1425`，390 `body/document=375`、抽屉 `358`，页面源 console error/warning `[]`，Chrome 扩展自身日志不计入。截图：`artifacts/tasks-qtype-matrix-409-chrome-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-chrome-mobile-390x844.png`。
- 本轮无数据库/schema 改动。最终用户指定 Python **40 passed, 2 subtests passed**；用户指定 Node **19/19 passed**；矩阵 renderer **2 passed**；task routes **6 passed**；`node --check` 与 `git diff --check` 通过，只有既有 deprecation warnings。Chrome 本地服务已停止，`app.db*` 已清理；未 commit、push、deploy、写生产数据库，不宣称 Sol 已验收。

### Sol 独立最终复验（不覆盖此前 Luna 结果）

- Sol 在同一工作树完成真实 diff 审阅，确认 P1/P2 均已返修关闭：普通来源幂等/409、服务端事务重检、客户端 `retraining_mode` 不可绕过、staff API token-free、服务端推导审计来源、完整学生×题组矩阵、原子格 exact 语义及中文 409 提示。
- 现场基线仍为 `/Users/zhouxin/.codex/worktrees/c56a/studytracker`、detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`、`HEAD...origin/main=0 0`；本轮只更新交接文档，既有未提交/未跟踪业务、测试和截图改动均保留，未 commit、push、deploy 或写生产数据库。
- Sol 自动化：用户指定五文件 Python **40 passed, 152 warnings, 2 subtests passed**；含 `tests/test_task_assignment_routes.py` 的六文件集合 **46 passed, 254 warnings, 2 subtests passed**；旧任务/学生端/听写回归 **55 passed, 1189 warnings, 3 subtests passed**；指定 Node 三文件加 matrix renderer **21/21 passed**；`node --check`、`git diff --check` 通过。仅有既有 SQLAlchemy deprecation warnings。
- Sol 用自己新建并清理的本地合成数据独立完成 Chrome 复验：1440×1024 任务列表+右侧检查器首屏可见、`document/body.scrollWidth=1425≤1440`、无孤立题型专项入口；题型专项两学生×两题组恰好四格，真实并发 POST assign 返回 409 后四格仍完整，命中格“进行中/待批改 · 完全重复”、其余“未布置”；显式二次确认+原因后两名学生发布成功，普通单学生任务成功，旧入口正确重定向。
- 390×844 的 `document/body=375`、drawer `client/scrollWidth=358`，无横向溢出；最终 409 提示为“检测到重复任务：请查看下方历史记录；如需复训，请二次确认并填写原因。”，页面源不含 `duplicate_assignment_conflict`，页面源 console error/warning `[]`。Chrome 扩展自身的 number input `setSelectionRange` 日志已排除，不计入页面源结果。
- Sol 将目标图与最终实现图置于同一次视觉输入比较，确认深墨侧栏、暖象牙工作区、Sage 主操作、列表+检查器、抽屉层级和移动响应式符合方向 2；真实数据密度与既有控件仍保留。最终结论：**Sol 独立功能、自动化、浏览器、视觉验收通过**。证据截图：`artifacts/tasks-qtype-matrix-409-chrome-desktop-1440x1024.png`、`artifacts/tasks-qtype-matrix-409-chrome-mobile-390x844.png`。
- Sol 创建的临时 `app.db`、`app.db-shm`、`app.db-wal` 已删除，5079 已停止；合成记录仅用于本地 QA 且不可恢复。生产浏览器、生产数据和部署环境仍未验证（本任务明确禁止）。

- 事实工作树：`/Users/zhouxin/.codex/worktrees/c56a/studytracker`；detached HEAD `846900c65e3b094354c4ebb3d3367a7a918b0b0a`；起始 `git status --short --branch` 为 `## HEAD (no branch)`，远端跟踪为 `origin/main`，`HEAD...origin/main` 为 `0 0`。最终仍有本轮未提交改动，未 commit、push、deploy。
- `/tasks` 已采用方向 2 工作台：深墨导航、暖象牙背景、日期窗口/筛选、任务列表+右侧检查器；统计、Recent、Top、备忘录仍可达但不再占据核心首屏。布置新任务为抽屉，普通任务/材料库/听力/阅读/题型专项并列；普通来源单学生，题型专项多学生；`/tasks/question-types` 重定向到统一入口。
- `services/task_assignment_duplicates.py` 统一定义资源身份、批量历史查询和 staff-safe 矩阵：题型专项为 `subject + standard_type + snapshot group_ids`；Listening 为资源类型/练习/Section/题号；Reading 为 Test/Passage/题号；材料为 material/question IDs/范围；听写与口语为书本/序号范围；无法可靠判断的普通文字保持“无法自动判断”。历史矩阵按学生×单位/题组显示原任务、日期、状态、重叠单位和安全查看链接。
- 发布接口在同事务内复核并返回 HTTP 409 `duplicate_assignment_conflict`，整批原子；前端和服务端均拒绝未完成完全重复。完成/部分重叠需显式确认和原因；错题完整组 repush 走已验证来源任务，服务端派生 source IDs，写入 actor/reason/source 审计。所有 staff 发布/幂等/repush/history 响应均不含学生 token。
- 统一表单首次提交生成并复用幂等 key；旧客户端无 key 使用确定性 fallback；`Task.assignment_idempotency_key` 有唯一索引，SQLite 使用 `BEGIN IMMEDIATE` 防双击/重试/并发重复。没有新增任务表，也没有独立数据库 migration；旧库由同一次 `ensure_legacy_schema` 补 nullable 列和 unique index。
- 本轮改动文件：`app.py`、`models.py`、`templates/tasks.html`、`api/__init__.py`、`api/question_type_practice.py`、`api/task_assignments.py`、`services/question_type_assignments.py`、`services/task_assignment_duplicates.py`、`tests/test_question_type_practice_routes.py`、`tests/test_task_assignment_deduplication.py`、`tests/test_task_assignment_routes.py`、`design-qa.md`、`docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md`；未跟踪 `artifacts/tasks-*.png` 是本机视觉证据。
- 精确验证：原任务书 Python 命令 `38 passed, 2 subtests passed`；含新增路由/旧库 schema 测试的扩展集合 `44 passed, 2 subtests passed`；Node `19/19 passed`；py_compile 和 `git diff --check` 通过。仅保留既有 SQLAlchemy deprecation warnings。
- 真实 Chromium 本地验收服务 `127.0.0.1:5079`：1440×1024 和 390×844 均无横向溢出；专项多学生预览、Listening Section、Reading Passage、材料题号、听写交叉范围、普通 409 抽屉回显、显式复训、真实“更多操作”菜单、旧入口重定向通过；console error 为 `[]`。最终截图和组合视觉记录见 `design-qa.md`。
- 本机浏览器数据使用临时合成记录；本地服务已停止，`app.db` 已从工作树清理，不写生产数据库，也不把合成学生数据带入 fixture、文档或日志。下一位 agent 直接复核最终 Git 状态即可；若需同步到其他机器，必须先获得用户对 commit/push 的明确授权。

## 2026-08-31 听力表格题题干缺失热修（网页已上线）

- 本轮在干净工作树 `/Users/zhouxin/.codex/worktrees/listening-form-stem-hotfix`、分支
  `codex/listening-form-stem-hotfix` 完成；基线为 `d6618d3a358eefd96c35939e2459a1aa1ba72f4e`，业务提交
  `4520fd68f1114f675314105dbee945f08739d750` 已推送任务分支与 `origin/main`。桌面旧工作树
  `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`、继续落后远端；其中原有的样式/模板/交接文档改动、大量数据/脚本/测试/原型未跟踪内容，以及与本问题
  有关但只固定顶部上下文、不能恢复逐题题干的 `templates/listening/test_practice.html` / `tests/test_listening_practice_context.py`
  候选均未触碰、未覆盖、未纳入本热修。
- 学生截图中的剑桥雅思 20 Test 4 Listening Part 1 是真实题干缺失，不是浏览器缓存或源数据丢失。该题组 Q1-Q10 的
  `question.title` 全为空，但完整题干仍在 `group.collect` 中；统一 Practices 表格渲染器此前只在 `question.title` 非空时输出题干，
  因而 Q3/Q4/Q6/Q7/Q8 等退化成孤立输入框。进一步全库审计发现旧纸质表格还存在“题干与空格分处同一行左右 cell”和“源行以空格结尾”
  两种同类结构，不能只补截图中的一套题。
- `practice_renderers.js` 现会在逐题标题为空时从对应 `$question.id$` 的 collect cell 恢复空格前后原句，并合并同一视觉行上被大段
  `&nbsp;` 分开的前缀 cell；解析视觉行前先去除尾部空白，避免整行被正则漏掉。关联到题干的前缀 cell 不再作为孤立静态事实重复渲染，
  原有非空题名、判分、答案控件、题组标题/说明和语义 section 逻辑不变。
- 新增剑20 Test 4 完整句、剑19 Test 4 左右列、剑21 Test 4 尾部空白三个定向回归，以及听力/阅读全表格题库扫描。扫描结果为
  **195 个 form group / 1,476 个 control / 230 个空 `question.title`，0 个缺 source target，全部 control 恰好渲染一次**。
  其中 5 个没有行内文字的 control 已逐一对照原 `collect`，均为共享标题/列表下原本就只包含空格的合法项目，并以固定 ID 清单加入回归，
  不属于题干丢失。
  `node --test tests/test_practice_renderers.js tests/test_practice_shell.js tests/test_practice_modes.js tests/test_simulation_audio.js`
  为 **22/22 passed**；`node --check static/js/practice_renderers.js` 与 `git diff --check` 通过。
- 发布前临时只读挂接桌面正式 MP3，并设置
  `STUDYTRACKER_AUDIO_ROOT=/Users/zhouxin/Desktop/studytracker/static/listening` 后，全仓
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q` 单次运行 **623 passed / 72 subtests passed**；临时链接随后已删除，
  工作树无残留。`scripts/check_ielts_practice_library.py --audio-root /Users/zhouxin/Desktop/studytracker/static/listening` 为 **PASS**：
  84 套 Listening、128 套在线 Reading、1 套明确隔离 Reading、8,480 道在线题、336 个有效音频和 48 张图片。
- 本地 5066 真实浏览器验收通过：剑20 Test 4 Part 1 的 Q3/Q4/Q6/Q7/Q8 均显示 collect 中完整句子并把输入框嵌回原位；剑19
  Test 4 Part 1 的 supervisor/coat/mobile 左右列表格题干恢复；剑21 Test 4 Part 4 Q32 的尾部空白行题干恢复且控件可见。
  没有填写或提交答案、没有创建任务、没有写本机或生产学生数据；本地验收服务已停止，临时浏览器页无需保留。
- 用户于 2026-08-31 明确授权部署。GitHub Actions
  [33321922334](https://github.com/KB77GG/studytracker/actions/runs/33321922334) **success**，deploy job 37 秒；生产
  `/root/apps/studytracker` HEAD 为 `4520fd68`，tracked 文件干净并保留 17 个既有未跟踪备份/快照/调度库。服务自
  `2026-08-31 00:15:39 CST` 起 active，监听 `127.0.0.1:5002`；配置和实进程均为 `workers=1 / gthread / threads=6`、1 个 worker。
  数据库只读 `quick_check=ok`、外键错误 0；部署后日志无 Traceback/Exception/CRITICAL/worker failure。
- 本地、生产文件及公网 `practice_renderers.js` SHA-256 均为
  `32483b94ae039e1254f1b5c4af694fcbc7574a64d31f1a70043aa15a3db71646`。公网剑20 Test 4 Part 1、剑19 Test 4 Part 1、剑21
  Test 4 Part 4 均 HTTP 200；真实浏览器确认目标题干恢复且控制台 0 error。本轮没有后端、schema 或小程序改动，没有显式写入生产
  数据库或学生业务数据，未上传/提审/发布小程序。本节将以一个后续 `[skip ci]` 文档提交推送，不触发第二次部署；生产业务 HEAD
  保持 `4520fd68`。下一步只需观察真实学生浏览器反馈；若出现严重回归，应创建 revert `4520fd68` 的新提交，不能重置或覆盖其他 worktree。

## 2026-08-30 登录入口视觉改造（网页已上线）

- 为保护桌面旧工作树，发布在干净工作树 `/private/tmp/studytracker-auth-release.Jmg0DD` 完成；分支
  `codex/auth-entry-redesign`，基线/父提交为 `01690d928e57b99f604ac5568fadf9036f91e2be`，业务提交
  `f3e363aa05437bfa6abaf2839550d45e3e1c7d74` 已同时推送任务分支和 `origin/main`。桌面
  `/Users/zhouxin/Desktop/studytracker` 的 `main` 仍保留原有未提交/未跟踪内容且未被覆盖，并继续明显落后远端；不得在该旧脏工作树
  pull/rebase/切换或部署。本任务在旧工作树内原有的本机候选包括 `design-qa.md`、两份交接文档、`static/style.css`、两个入口模板，以及未跟踪的楼梯图、共享壳层、
  定向测试和 `artifacts/` 截图；其他既有数据导入、原型和文档目录也保持原状。
- `/login` 与未验证 `/practices` 现在共用 `templates/auth/_entrance_shell.html`：110px 白色品牌栏、49% / 51% 分栏、真实 Sage Path
  Logo、独立生成的暖白弧形楼梯图和无悬浮卡片表单。登录页保留用户名/密码 POST 字段、安全本地 `next` 隐藏字段、Flask flash、
  有无障碍标签的密码显示按钮、`/practices` 学生入口和低调 `/classroom` 入口；学生页保留原 `/api/listening/verify`、
  session/localStorage 进度恢复、验证后练习目录及当前 `practice_shell.js` 导航，只改未验证门禁与错误交互。
- 新素材 `static/brand/auth-staircase-hero.png` 为 1102×1428 PNG，SHA-256
  `d0470165d7b35ab0d1ea1ac296807242e1f1229447a8e4a37addff098ac3d433`；没有把参考界面或文字裁成背景。最终视觉证据在本机
  `/tmp/studytracker-auth-release-qa/`，含本地与生产的 1440×1024、390×844 四视口截图；截图不在 Git 中。
- 精确验证：
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m unittest tests.test_auth_entry_pages tests.test_practice_portal_catalog_grouping tests.test_practice_workspace_regression`
  为 **14 passed**；`node tests/test_dictation_spell_queue.js` 与 `git diff --check` 通过。真实浏览器验证两个页面四视口均
  `scrollWidth === innerWidth`，桌面品牌栏 110px、表单 560px，移动品牌栏 82px、主按钮 58px；密码切换、账号错误、姓名为空/
  不存在、按钮恢复和现有 Practices shell 均通过，生产控制台 0 error / 0 warning。
- GitHub Actions [33284599698](https://github.com/KB77GG/studytracker/actions/runs/33284599698) success，deploy job 37 秒。
  生产 `/root/apps/studytracker` 业务 HEAD 为 `f3e363aa`，tracked 文件干净；`studytracker.service` 自
  `2026-08-30 08:59:48 CST` 起 active，监听 `127.0.0.1:5002`，配置和实进程均为
  `workers=1 / gthread / threads=6`、1 个 worker。发布文件本机/生产 SHA-256 一致；公网
  `https://studytracker.xin/login` 与 `https://studytracker.xin/practices` 均 200，楼梯图公网哈希一致，最近十分钟日志没有
  Traceback/Exception/CRITICAL/worker failure。
- 本次没有修改或写入学生数据、生产数据库或外部业务数据；没有上传、提审或发布小程序。业务代码已 commit/push/deploy；本节已以
  `[skip ci]` 文档提交推送，不触发第二次部署。若出现严重视觉或入口回归，应通过新提交 revert `f3e363aa`，不要重置或覆盖其他
  worktree；下一步仅需观察真实用户浏览器的首次图片加载与登录/姓名验证反馈。

## 2026-08-30 Practices 三项成果整合、导航与 39 题 Test 下架（网页已上线）

- 唯一整合工作树为 `/Users/zhouxin/.codex/worktrees/practices-interaction-refactor`，分支
  `codex/practices-interaction-refactor`。统一业务发布提交为 `a31ac48402659963654e7ca8a381a2f729831fc8`，已推送任务分支和
  `origin/main`；发布前基线为 `f8152ff01df98d04cca9860d31d49b8e2697aaef`。开工前已逐项审计
  status/diff/staged diff/全部分支/全部 worktree/全部历史；题型专项与 IELTS on
  Computer 两项成果都只存在于当前脏工作树，没有可安全重复 cherry-pick 的另一提交。根目录
  `PARALLEL_WORK_INTEGRATION_REVIEW.md` 是本轮整合定位、冲突面、数据库变化和执行方式的事实报告。
- 本轮在上述真实整合候选上增加统一的两层导航，不重写前两项成果。`services/practice_navigation.py` 负责服务端同源目标校验和
  student/staff/classroom/verified-guest 四类默认出口；`static/js/practice_shell.js` v2 负责“返回当前模块内上一层”与“退出整个
  Practices”的独立上下文、跨新标签页 query 传递、刷新/滚动恢复和浏览器后退护栏。外部 URL、协议相对 URL、反斜杠和控制字符
  均不能成为返回目标；登录页和课堂 gate 的 `next` 也只接受安全本地路径。
- 导航已适配 Practices 首页、听力/阅读真题与机经目录、写作/精听目录、Test/Section/Passage、题型专项创建/任务/结果、学生今日
  计划、助教任务中心、模考登录/流程/写作/成绩/复盘和 Reading Study。学生账号退出回今日计划，staff 回工作台/任务中心，课堂
  模式显示“退出课堂刷题”，姓名验证/访客退出到登录；目录内部返回到 `/practice`，练习页返回各自目录，不再把公开学生错误送入
  StaffAuthGuard。移动 390×844 实测保留返回图标和退出按钮，页面无横向溢出。
- 浏览器真实验证：`/practice -> /listening/tests -> ielts21 Test 1 -> 返回剑雅听力 -> 浏览器后退 /practice`；Reading 目录与整卷
  同样正确；显式 student_today/staff_tasks/classroom/guest 上下文分别显示正确标签与目标。题型专项 task 3 为 7 个正常 matching
  行，1280px 无页面横向溢出；三个测试标签页 console error 均为 0。本轮没有提交表单、没有创建任务或写学生记录。
- 精确自动化结果：
  - `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q`：
    **618 passed, 72 subtests passed**（只有仓库既有 SQLAlchemy/Python deprecation warnings）。
  - `node --test tests/test_practice_shell.js tests/test_practice_modes.js tests/test_practice_renderers.js tests/test_simulation_audio.js`：
    **18/18 passed**。
  - 导航/题型/模考目标集：**21 passed, 17 subtests passed**；Writing 与导航隔离蓝图回归：**7 passed, 4 subtests passed**。
  - `node --check static/js/practice_shell.js` 与 `git diff --check`：通过。
- 用户明确授权把缺 Q40 的 `reading_jijing_83_test_95` 暂时下架。原 JSON 与历史记录解析能力保留，公开网页目录、助教网页/小程序
  选题目录和题型专项索引统一通过 `static/reading_jijing/offline_tests.json` 隔离；原文件 SHA-256 锁定为
  `6951e219ea404a5a614e90f4e04d26a2c813f38b3569bb8cf6bafe51c4c81947`，补得可信 Q40 后才能恢复。门禁新增校验：源文件丢失或哈希
  漂移、隔离题仍出现在 catalog、隔离题数与清单不符，任一项都会 P0 阻断。
- 发布资源门禁以桌面正式音频根运行
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/check_ielts_practice_library.py --audio-root /Users/zhouxin/Desktop/studytracker/static/listening`
  后为 **PASS**：84 套 Listening、128 套在线 Reading、1 套明确隔离 Reading、8,480 道在线题、336 个有效音频和 48 张图片。
  浏览器复核 `/reading/jijing` 为 56 张卡、0 个下架 ID 链接，题型专项听力/阅读入口正常，0 个下架 ID 引用。
- 发布前生产代码回滚点为 `f8152ff01df98d04cca9860d31d49b8e2697aaef`。生产 SQLite 已用在线 `.backup` 保存到
  `/root/apps/studytracker/backups/app.db.predeploy-a31ac484-20260830-0751.sqlite3`，大小 125,489,152 bytes，`quick_check=ok`，
  SHA-256 为 `c5552508eff96359a98a748222204779757c8e93a4417fd4accce685f9e8f6e5`；这是数据回滚点。
- 项目既有 main 工作流仅触发一次正式部署：[GitHub Actions 33281910942](https://github.com/KB77GG/studytracker/actions/runs/33281910942)
  success，deploy job 41 秒。生产 `/root/apps/studytracker` 当前业务 HEAD 为 `a31ac484`，tracked 文件干净（既有未跟踪备份/静态快照/
  调度库保留）；服务自 07:51:02 CST 起 active，监听 `127.0.0.1:5002`，配置和实进程均为 `workers=1 / gthread / threads=6`、1 个 worker。
- 部署后 SQLite `user_version=0`、`quick_check=ok`、外键错误 0、72 张表；additive `question_type_practice_attempt` 已创建且 0 行，没有
  回填或覆盖现有学生记录。生产题库 gate 再次 PASS（84 Listening、128 在线 Reading、1 隔离 Reading、8,480 在线题、336 音频、
  48 图片）；公网 `/practice`、听力/阅读目录、阅读机经、题型专项均 200，三个代表 Test 题面 200，机经目录 56 张卡且下架 ID 为 0。
  发布后 journal 无 Traceback/Exception/CRITICAL/worker failure，关键发布文件本地/生产 SHA-256 一致。
- 本机忽略 DB 仍为 9 个 QA Task / 8 个 attempt，本轮发布验证未创建生产测试任务或写学生业务数据。网页三项成果已 commit/push/deploy；
  小程序兼容源码已入 Git，但**未上传、未提审、未发布小程序**。本节部署事实将以 `[skip ci]` 文档提交推送，不触发第二次部署。
- 下一步仅需现场观察；若严重回归，代码回退到 `f8152ff0`，数据使用上述 predeploy 备份。取得可信 Q40 和答案后，先恢复源数据、移除
  offline manifest 项并重跑同一全库 gate，不能直接把 39 题 Test 放回公开 catalog。

## 2026-08-29 Question Group 题型专项完整通路（仅本机，功能 GO / 仓库发布 NO-GO）

- 当前唯一开发工作树仍为 `/Users/zhouxin/.codex/worktrees/practices-interaction-refactor`，分支
  `codex/practices-interaction-refactor`，HEAD/基线均为
  `f8152ff01df98d04cca9860d31d49b8e2697aaef`，跟踪 `origin/main` 且提交左右差值为 0/0。本轮在已有脏候选上继续，
  没有 reset、checkout、pull 或覆盖来源不明改动；桌面 `/Users/zhouxin/Desktop/studytracker` 只读提供现有 MP3 和 `.venv`。
- 新增 `services/question_type_practice.py` 的语义题型分类、Question Group 安全门禁、完整组过滤、题号/占位符重映射、
  冻结 snapshot hash 和 public redaction；新增 `services/question_type_assignments.py` 把专项复用现有 `Task + StudyPlan + PlanItem`。
  `models.py` 新增 `QuestionTypePracticeAttempt`，`api/question_type_practice.py` 提供学生自建、助教多学生批量发布、token 任务页、
  服务端草稿/恢复、考试态开始/音频结束/截止、提交、逐题结果和错题完整组/同题型新题再推送。当前仓库没有独立 Class 实体，
  助教页明确说明并用现有学生档案多选；没有伪造班级表。
- 专项没有复制第三套 renderer。Listening/Reading 冻结快照继续进入
  `templates/listening/test_practice.html` / `templates/reading/test_practice.html`，共享
  `PracticeRenderers`、`PracticeTable` 和服务端评分。提交前 DOM 无 `data-answer`，答案/解析只在 submit 后 review mode 出现。
  Listening 考试态真实验收为 1 Part / 7:11，单一无 controls 音频连续播放，倒计时为实际音频 431.992 秒 + 120 秒复核，
  训练视图不可见、音频结束前最终交卷隐藏；服务端 attempt 窗口为 552 秒。
- 2026-08-29 21:48 按用户给出的正式题库分类收拢学生/助教 UI：听力固定为“全部、填空题、单选题、多选题、地图题、匹配题”，
  阅读固定为“全部、填空题、单选题、多选题、匹配题、判断题”。页面不再暴露表单/笔记/摘要、T/F/NG 与 Y/N/NG、四类
  Reading matching 等内部细分；canonical type 仍保留在 source group 中供 renderer、评分和安全门禁使用。广义筛选和冻结快照
  支持同一大类包含多个 canonical type，错题重练/同类新题再推送仍按大类校验；旧 canonical 快照/API 继续兼容。
- 学生页的科目和题型改为与参考图一致的横向标签。选择听力或听力题型会自动显示匹配的 Section，选择阅读或阅读题型会自动显示
  匹配的 Passage；同一个 Section/Passage 下的多个完整 Question Group 会合并为一张来源卡，仍不会拆共享题干、选项库、文章或音频。
  2026-08-29 21:55 又把来源卡改为可操作选择：默认不选、开始按钮禁用，学生可以只点一张练单篇，也可以继续点选多篇；显式选择后
  创建任务只冻结所选 Section/Passage 内的完整题组。浏览器实测 Listening Section 1 只选中 2 个完整题组 / 10 题，Reading
  Passage 1 只选中 3 个完整题组 / 13 题。`QUESTION_TYPE_INVENTORY.json` / `QUESTION_TYPE_AUDIT.html` 继续保留内部细型审计，
  题库统计未改变。
- 2026-08-29 22:06 纠正“全部剑雅”被候选数量截成首批剑10的错误语义：学生页删除“显示前 N 篇”，新增只读 catalog API，按
  剑雅册数（剑4—剑21）、Test、Section/Passage 三级展示所有符合当前题型且可发布的篇目。全部范围真实返回 18 册 / 72 套；
  Listening 当前为 287 个可练 Section，Reading 为 216 个可练 Passage。册数下拉可直接缩到任一册，例如剑雅10阅读为 4 套 /
  12 个 Passage；每张篇目卡均为独立按钮，选中状态、题组/题数汇总、清空和“开始练习（已选 N 篇）”都明确可见。
- 2026-08-29 22:49 修复 Reading 双栏中的匹配题二次横向分栏：半屏题目区约 428px 时，旧布局的 220px 选项库、14px 间距和
  至少 150px 答案列会把题干计算宽度压到 0px，导致英文逐字竖排。现仅在 Reading 页面把共享选项库堆叠到题目行上方，题目行保留
  约 254px 题干列与 160px 答案列；同一任务实测 Q6 正常三行显示，题干原始文本和共享选项均未改动。
  后续全量静态核对确认该规则覆盖全部 136 个 Reading `renderMatching` 可发布题组 / 113 个 Passage，包括 classification、通用
  matching、matching features、matching headings、matching information 与 matching sentence endings 六类；逐类打开 6 个代表
  Passage 读取计算布局，全部最小题干宽度为 254px，0 个仍为 0px。
- 新增根目录 `PRACTICE_ARCHITECTURE_REVIEW.md`、`QUESTION_TYPE_INVENTORY.json`、`QUESTION_TYPE_AUDIT.html`。
  全库语义清单为 1,271 个 group / 6,240 题，1,260 组 publishable、11 组因重复占位符引用进入 manual review 并默认排除、
  0 组 blocked；共 20 个 canonical type、按科目/numeric subtype 展开 38 条事实记录。生成脚本为
  `scripts/build_question_type_inventory.py`。
- 浏览器真实跑通助教预览/安全检查/批量发布、学生任务中心、自动保存、刷新恢复、提交、提交后逐题复盘、助教逐题结果、错题完整组
  和同题型新题再推送。固定 Cambridge IELTS 21 Test 3 Listening Part 1 与 IELTS 7 Test 2 Section 1 均为 10 控件、
  0 空 Question 标签且 MP3 metadata/duration 有效。本轮再按 inventory 自动访问 17 条 Listening + 21 条 Reading 代表页，
  38/38 DOM 门禁通过并各有整页截图。证据在
  `docs/evidence/question-type-practice-2026-08-29/`：56 张 PNG（约 10 MiB）及 `BROWSER_TYPE_MATRIX.json`；
  `student-reading-broad-types.png` 证明阅读六类标签与自动 Passage 结果，`student-single-passage-selected.png` 证明 Passage 1 单篇选中态、
  3 个完整题组 / 13 题统计和可用的开始按钮；新增 `student-all-cambridge-volumes.png` 与
  `student-cambridge-catalog-single-passage.png` 分别证明 18 册题库范围和剑雅10 Passage 2 的独立选中态；
  `reading-matching-prompt-width-fixed.png` 证明 Reading 匹配题题干恢复正常宽度。浏览器另验证听力“地图题”和阅读“判断题”筛选；
  Listening/Reading 的“全部”均按 Section/Passage 合并来源卡，不会把共享内容拆开。
- 验收中额外修复 Reading 段落匹配异常数据的段落选项/标题提示、未登录学生专项页空白、已保存时常驻“重试”、Listening 专项
  门禁硬编码“四个 Part”等真实回归。新增专项 service/route/contract 测试；目标新增 Python 文件 Ruff 与格式检查通过，
  Python compile、3 个关键 JS syntax、`git diff --check` 通过。最终全仓
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q`
  为 **611 passed, 63 subtests passed**；本次题型目录、单篇选择与 Reading 匹配布局定向 unittest 为 **18 passed**，相关 Node 为
  **15/15 pass**。
- 全题库资源 gate 使用桌面音频根仍扫描到 84 套 Listening、129 套 Reading、8,519 题、336 个有效音频、48 张图片；唯一 P0
  仍是 `static/reading_jijing/reading_jijing_83_test_95.json` 只有 Q1–39。题型专项自身门禁为 GO，但整个仓库发布仍为 **NO-GO**，
  不能杜撰 Q40。必须从可信合卷源补齐/重组后让 gate 返回 0，另补真实手机与完整时长连续验收。
- 本地 Flask 预览当前运行在 `127.0.0.1:5078`（开发 server，仅测试），入口 `/practice`，直接未提交样例为
  `/practice/question-types/task/3`（浏览器内已带本地 token 并标记为交付页）。忽略的本机 `app.db` 只保留本轮明确命名的 1 个 QA
  助教、1 个 QA 学生、9 个专项 Task / 8 个 attempt，供用户当前验收；最新 task 9 / attempt 为用户本轮实际创建并仍在 progress，
  前一阶段 2 个 mock preview session 和 mock exam 已精确删除。
  本地静态目录只保留 5 个只读 MP3 符号链接：既有 Range/固定回归夹具 `ielts10_test1_s1.mp3`、`ielts21_test3_s1.mp3`、
  `ielts7_test2_s1.mp3`，以及为用户本轮已实际打开任务补齐的 `ielts15_test1_s2.mp3`、`ielts12_test6_s1.mp3`；两个新增链接
  均已通过本地 HTTP 200，只指向桌面主工作树已有文件，不应提交。
- 当前全部业务代码、文档、证据、QA 数据和预览仅同一台 Mac 本机可见；**未 commit、未 push、未部署、未写生产库、未操作小程序
  上传/提审/发布**。下一位 agent 先读 `PRACTICE_ARCHITECTURE_REVIEW.md` 与浏览器矩阵，复跑专项/全仓测试和 library gate；
  解决 39 题包与真机/完整时长缺口后，再向用户请求 commit/push/deploy 明确授权。

## 2026-08-29 IELTS on Computer 四模式与正式模考候选（仅本机，NO-GO）

- 唯一工作树为 `/Users/zhouxin/.codex/worktrees/practices-interaction-refactor`，分支
  `codex/practices-interaction-refactor`，当前 HEAD/基线均为
  `f8152ff01df98d04cca9860d31d49b8e2697aaef`，跟踪 `origin/main`。本轮继续该工作树中上一轮尚未提交的 Practices
  交互重构，没有切换、pull 或覆盖来源不明改动。桌面旧主工作树 `/Users/zhouxin/Desktop/studytracker` 仍为
  `main@6ded77d24586327ad94e151e172ae4811b4a2eed`、落后 `origin/main` 31 个提交且有其自身脏改动，本轮只读使用其中
  已有 MP3 资源，未修改其 Git 工作区。
- 先按官方 IELTS、British Council、IDP 和当前 Inspera familiarisation 建立
  `docs/IELTS_EXPERIENCE_BASELINE.md`；明确官方与 demo 的已确认差异、未知项和证据来源。
  `docs/SIMULATION_PRACTICE_MODE_MATRIX.md` 把 Simulation / Practice / Intensive Listening / Review 的能力和 DOM 边界
  固化为单一矩阵；`static/js/practice_modes.js` 强制四个显式模式恰有一个激活。
- Simulation Listening 新增四段音频 URL/metadata/duration 预检和一次用户动作开考。考试态全程只用一个无原生 controls
  的 `<audio>`，禁止 pause/seek/rate/replay，只在 `ended` 时推进播放列表；切 Part 不替换 `src`，刷新依据服务端开考时间
  映射回正确段落和偏移。播放完毕把原截止时间收紧到最多两分钟检查，不能借刷新或重复请求延长。
- 新增 `services/mock_exam_runtime.py` 及学生模考 start/complete-audio/draft 路由：服务端拥有开始时间和 deadline，开考与
  音频完成均幂等；过期后的新客户端答案被拒绝，用最后一份服务端草稿结算。Reading/Listening 为本地即时草稿 + 服务端
  防抖和 `pagehide` 兜底保存。此次复用 `MockExamSession.*_answers_json`，没有 schema migration。
- 新增 `services/ielts_exam_payload.py`，Simulation payload 递归剥离答案、正确答案、解析、原文、翻译等字段；模板也不创建
  review/score/training/transcript DOM。浏览器和 HTML 契约确认提交前无泄露。Practice 仍有自主音频和提交，成功提交后才
  进入 Review；精听播放器只激活 `intensiveListening`，四种模式没有并存。
- 阅读考试态为约 50/50 文章/题目双栏和独立滚动；题号状态、标记、Previous/Next、10/5 分钟提醒、退出确认、保存状态
  均保留。修复 `type=8` 与 matching 的数字碰撞：没有共享选项池时继续按 completion 渲染，不再出现虚假“清除答案”。
  form/note/table/matching/map 题型语义改造、来源感知返回和逐题复盘继续保留；缺少坐标的 drag-to-gap/map 只能降级为选择控件，
  未伪造数据。
- 新增 `scripts/check_ielts_practice_library.py` 全库 gate。使用桌面主工作树音频根扫描为 84 套 Listening、129 套 Reading、
  8,519 题、336 个非空且 `ffprobe` 时长有效的音频、48 张图片；JSON、容器、题号连续/唯一、占位符及资源引用均通过，
  唯一 P0 是 `static/reading_jijing/reading_jijing_83_test_95.json` 只有 Q1–39。第三篇
  `Ancient Societies Classification` 的可查题源本身止于总体 Q39，不能杜撰 Q40；必须回到该套合卷的可信原始来源补齐或重组。
  gate 因此正确返回非零，整体发布状态为 **NO-GO**。
- 精确验证（工作目录均为该隔离 worktree）：挂接桌面主工作树已有但未版本化的
  `static/listening/ielts10_test1_s1.mp3` 测试夹具后，
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --tb=short` 为
  `593 passed, 61 subtests passed`；不挂接时唯二失败是该静态资源 404 的既有 Range 测试。
  `node --test tests/test_practice_modes.js tests/test_practice_renderers.js tests/test_practice_shell.js tests/test_simulation_audio.js`
  为 `15/15 pass`；四个相关 JS `node --check`、新增/目标 Python 文件 Ruff、`git diff --check` 均通过。全库 gate 的精确
  FAIL 如上一条，不得省略。
- 真实 Chromium 证据版本化在 `docs/evidence/ielts-experience-2026-08-28/`：Listening 预检为 4 Part / 25:19，开考后
  只有一个无 controls 音频且切 Part 不换 `src`；Reading 双栏无训练/评分 DOM；Practice、Review、Intensive Listening
  三种状态均有独立截图。没有完成华为真机、Safari/Chrome 各一遍完整 40 题、Listening 全约 25 分钟 + 2 分钟检查或
  Reading 全 60 分钟连续录像，故这些仍是未验证项，不能用局部截图替代。
- 上一阶段的 `127.0.0.1:5077` 预览已停止，两条 mock preview session、对应 mock exam 和四个
  `ielts17_test1_s*.mp3` 临时链接已精确清理。当前本机预览和 QA 状态以上一节为准；桌面主工作树源文件仍未修改。
- 当前 tracked 修改：`api/mock_exam_student.py`、`app.py`、`models.py`、`static/css/exam.css`、
  `templates/admin/mock_exams_form.html`、`templates/base.html`、听力 6 个模板、阅读 3 个模板，以及本交接/工作日志；未跟踪交付为
  4 份 IELTS/Practice 文档、`docs/evidence/ielts-experience-2026-08-28/`、全库 gate 脚本、2 个 service 模块、
  `practice_shell.css`、4 个 JS 和 9 个新测试文件。完整路径以 `git status --short` 为准；全部仅同一台 Mac 本机可见。
- 下一位 agent 先在此 worktree 读取 `docs/IELTS_EXPERIENCE_ACCEPTANCE.md` 并复跑全库 gate。首要内容阻塞是从可信合卷源修复
  39 题包；然后做华为真机及完整时长流程。只有 gate=0 和真实体验证据补齐后，才能请用户授权 commit/push/deploy；生产
  发布还必须复核端口 5002、`workers=1 / gthread / threads=6`。

## 2026-08-27 网页端助教可布置虾滑听力与 ZYZ 阅读（网页已上线）

- 本轮为避开桌面旧主工作树的既有脏改动，从最新 `origin/main@378d4e83` 建立独立工作树
  `/Users/zhouxin/.codex/worktrees/teacher-practice-jijing-options/studytracker`，分支
  `codex/teacher-practice-jijing-options`，跟踪 `origin/main`。业务与首次交接提交后两条远端 ref 均为
  `4269c338976fbc1a5323934bb785d6748e226eb9`。桌面
  `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`、落后远端且未更新；其中原有两份交接文档修改、
  `.tmp/`、`artifacts/`、题库数据、导入脚本、测试、设计文档和原型等未提交/未跟踪内容均未触碰或覆盖。
- 用户澄清主要入口是网页 `/tasks`，助教需要能布置两个来源。网页听力选择器原本只有精听与整套 Test，服务端即使收到
  `jijing` 也会降级成精听；ZYZ 数据其实已进入阅读下拉框，但只显示为笼统的“阅读机经”，来源不清晰。业务提交
  `c09f2ee19da513142a4d079ed2751a81f82ae393` 增加“虾滑刷题”筛选与 113 个题目，明确显示“ZYZ 阅读”及 57 个
  Test；支持昨日任务回填、创建任务、助教任务列表和学生网页入口文案。ZYZ 可按整套或单篇 Passage 布置。
- 新增安全目录/资源加载模块 `api/teacher_practice_catalog.py`。网页创建虾滑任务时验证 ID 与 `xiahuar` collection，写入
  现有 `listening_resource_type=jijing`、生成 token 与 `/listening/jijing/<part_id>` URL，默认 15 分钟；ZYZ 单篇默认
  20 分钟、整套 60 分钟并使用分类 `雅思-阅读-ZYZ`。同一提交也补齐了小程序后台来源能力，但本轮不会上传、提审或发布
  小程序，网页上线不依赖小程序发版。
- 一次性内存数据库以真实助教 session 访问并 POST `/tasks`：页面为 HTTP 200，渲染 113 个虾滑 option 与 57 个 ZYZ
  Test；成功创建 `jijing/xiahuar_001_p1/15min` 和 `reading_jijing_5_test_59/Passage 1/20min` 两个 Task，均归属助教。
  虾滑 URL 正确，ZYZ 首题保留 3 个选择项；没有写本机正式数据库。
- 精确验证（Python 使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`）：
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q -p no:cacheprovider --disable-warnings tests/test_web_teacher_jijing_assignment.py tests/test_miniprogram_teacher_jijing.py tests/test_miniprogram_teacher_intensive.py tests/test_task_assignment_history.py tests/test_practice_history.py tests/test_jijing_scoring.py tests/test_reading_jijing_index_workspace.py tests/test_listening_jijing_index_workspace.py tests/test_practice_workspace_regression.py`
  网页/机经专项为 `38 passed, 8 subtests passed`；`node --test tests/*.js` 为 `44/44 pass`。微信开发者工具内置
  `/Applications/wechatwebdevtools.app/Contents/Resources/app.asar.unpacked/node_modules/wcc-exec/wcc` 全量编译
  `32/32 WXML`，同目录 `wcsc -lc` 全量编译
  `33/33 WXSS`，另有 `49/49 JS` 语法和 `36/36 JSON` 解析通过。目标 Ruff、两份新增 Python 文件 Black check、
  相关 Python `py_compile` 与 `git diff --check` 均通过。
- 全仓命令
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q -p no:cacheprovider --disable-warnings --tb=short`
  为 `561 passed, 48 subtests passed, 2 failed`；排除整个既有静态音频夹具文件后为
  `560 passed, 48 subtests passed`。仅失败
  `tests/test_static_audio_headers.py::{test_plain_200_advertises_accept_ranges,test_range_request_still_returns_206}`，原因是干净
  工作树没有仓库未版本化的 `static/listening/ielts10_test1_s1.mp3`，所以返回 404。桌面旧主工作树本机有该未跟踪/忽略
  夹具，但它不属于 `origin/main`，不能作为干净工作树或另一台电脑的仓库事实；这两项与本轮题目推送链路无关。
- 用户已明确授权部署。业务提交 `c09f2ee1` 与首次交接提交 `4269c338` 均已原子推送分支
  `codex/teacher-practice-jijing-options` 和 `origin/main`；两次 push 后 GitHub Actions 均未生成对应 check/run，故按项目
  既有受限入口手动执行 `ssh aliyun-server 'sudo /usr/local/sbin/deploy-studytracker'`。脚本成功 fast-forward 到
  `4269c338`、执行标准迁移检查并重启服务，输出 `Deployment successful.`；本功能不需要 schema/data 迁移，没有创建
  测试任务或写学生业务数据。
- 生产 `/root/apps/studytracker` 当前 HEAD 为 `4269c338`，tracked 文件干净；原有 17 个未跟踪数据库备份、听力静态快照
  与 `training_scheduler.db` 保留未动。`studytracker.service=active`，于 `2026-08-27 00:17:24 CST` 重启，监听
  `127.0.0.1:5002`，配置为 `workers=1 / worker_class=gthread / threads=6` 且只有一个 StudyTracker worker。部署后
  journal 的 traceback/exception/error/failed 计数为 0，SQLite `quick_check=ok`、外键错误数为 0。
- 生产选择器数据只读核对为 113 个虾滑 Part、57 套 ZYZ Test / 171 个 Passage；`templates/tasks.html` 同时包含
  “虾滑刷题”“虾滑听力”“ZYZ 阅读”入口。回环及公网的 `/listening/jijing/xiahuar_001_p1`、
  `/reading/test/reading_jijing_5_test_59` 均为 HTTP 200；公网页面分别出现“虾滑听力”和“阅读机经”。未登录
  `/tasks` 按预期 302 到登录页；助教登录态的实际 GET/POST 已由前述内存数据库覆盖。生产 `app.py`、新 catalog 模块及
  两个模板的 SHA-256 与发布工作树完全一致。
- 小程序源码兼容改动已随业务提交入库，但固定小程序发布目录未触碰，本轮没有上传、提审或发布小程序。下一位 agent 可从
  `origin/main` 取得网页已上线代码；若助教现场仍看到旧下拉框，先强制刷新 `/tasks`，再确认登录账号为 assistant/teacher。

## 2026-08-24 网页精听遗漏句收口（网页已上线；小程序 Android 修复仍待上传）

- 为避开桌面旧主工作树和固定小程序发布目录中的既有脏候选，本轮从最新
  `origin/main@fced2502` 建立干净发布工作树
  `/private/tmp/studytracker-listening-completion-20260824`，分支
  `codex/listening-web-completion-20260824`。业务提交
  `b974b04ab320c8866ad88019d65971b97d545dc9` 已原子推送同名分支与 `origin/main`；只包含
  `templates/listening/player.html` 和 `tests/test_listening_cloze.js`，没有夹带固定目录里的小程序、词汇、申诉或后端候选。
- 只读诊断确认反馈任务的实际状态是 `57/58`，缺第二句；不是已保存单句阻止了整项提交。既有后端会在所有句子保存齐后
  自动把任务置为 `done`，网页原问题是最后一句“下一句”越界静默返回，也没有解释自动完成规则或返回遗漏句。
- 网页现在打开任务时直接进入第一条未完成句；普通“下一句”、成绩区“下一句”和 `]` 快捷键支持跨 Part 前进，到末尾时
  若仍有遗漏会明确提示并跳回第一条缺句。任务面板显示已保存/总句数，全部齐全后明确提示“最后一句保存后，系统已自动
  提交整项精听任务，无需再次整批提交”。自由练习仍保持原有本地进度逻辑。
- 发布前验证：`node --test tests/*.js` 为 `43 passed`；精听 API/策略专项为 `13 passed, 3 subtests passed`；
  排除仓库长期缺失静态 MP3 夹具的全仓 Python 为 `532 passed, 48 subtests passed`；Jinja 模板编译和
  `git diff --check` 均通过。
- 分支 CI `32743783522`、main CI `32743786121` 与生产部署 `32743784037` 全部 success。生产
  `/root/apps/studytracker` 为业务 HEAD `b974b04a`，tracked 工作区干净，原有 15 个未跟踪备份/静态快照/调度库保持；
  `studytracker.service=active`，于 `2026-08-24 23:16:30 CST` 重启，监听 `127.0.0.1:5002`，配置仍为
  `workers=1 / worker_class=gthread / threads=6`，StudyTracker 仅一个 worker。部署后 journal 的
  traceback/exception/error/failed 计数均为 0，SQLite `quick_check=ok`、外键检查无输出。
- 回环与公网 `/listening/ielts12_test8_s1` 均为 HTTP 200；公网 HTML 已包含自动提交说明。生产模板 SHA-256 与业务提交
  文件一致，为 `6604961da901254eadae1ab37f228c3856fb8a68a38bd87f3d9a2d23dcbc06b5`。本轮没有生产数据库写入，
  没有代学生补写遗漏句，也没有修改/上传/提审/发布小程序。
- 小程序 Android `seek` 落点核验与末句回缺句修复仍只存在于固定目录
  `/Users/zhouxin/Desktop/studytracker-release/miniprogram` 的未提交本机候选中；网页部署不会让该客户端修复生效。
  后续应从固定目录真机验证后人工上传：若 `16.0.86` 已使用则发 `16.0.87`，否则可继续使用 `16.0.86`。

## 2026-08-24 网页听力刷题提交后高亮保留（网页已上线）

- 为避开桌面旧主工作树的既有脏改动，本轮从最新 `origin/main@1c945a500a5f` 建立独立工作树
  `/Users/zhouxin/.codex/worktrees/listening-highlight-persistence/studytracker`，分支
  `codex/listening-highlight-persistence`；开始时与 `origin/main` 左右计数为 `0/0`、工作区干净。
  桌面 `/Users/zhouxin/Desktop/studytracker` 的旧 `main@6ded77d2` 及其交接文档、题库、脚本、原型等
  已有未提交/未跟踪内容均未触碰或覆盖。
- 根因是共享 `static/js/selection-highlight.js` 用“高亮根节点名 + 过滤后全文指纹”保存坐标；听力提交会在
  `listening-questions` 根节点内给 `.option-feedback` 注入选对/选错文字，MutationObserver 随后先拆除高亮，
  再用已经变化的指纹恢复，因而读不到旧指纹下的记录。阅读常用高亮位于不随判分改写的 Passage 根节点，
  所以表现为阅读保留、听力消失；两科高亮实际都只存浏览器 `localStorage`，没有提交后端。
- 修复只把 `.option-feedback` 加入高亮文本过滤器，使判分反馈不再参与指纹；该节点提交前为空，因此不会改变
  现有未提交状态的指纹，也不需要迁移已有浏览器高亮。新增
  `tests/test_selection_highlight_contract.py` 固化听力题目根、动态反馈写入和过滤器三者契约。
- 精确验证：
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_selection_highlight_contract.py tests/test_practice_workspace_regression.py tests/test_listening_test_index_workspace.py tests/test_reading_test_index_workspace.py tests/test_practice_catalog.py tests/test_practice_history.py`
  为 `25 passed, 101 warnings, 8 subtests passed`（warnings 均为既有 SQLAlchemy UTC 弃用提示）；
  `node --test tests/*.js` 为 `42 pass`；`node --check static/js/selection-highlight.js`、
  `node tests/test_practice_scoring.js`、`node tests/test_practice_table.js` 与 `git diff --check` 均通过。
  另用真实 Chromium 加载实际脚本，自动执行“题干高亮 → 注入 Correct answer → 等待 MutationObserver 重绘”，
  最终 DOM 为 `data-result=pass` 且 `.ex-hl` 仍存在；临时 HTML 已删除，Chrome 临时 profile 已移入废纸篓。
- 业务提交 `66c935f0d096a65025149f8b053b93729cb2dca5` 已原子推送
  `codex/listening-highlight-persistence` 与 `origin/main`。GitHub CI `32741622722` 整体 success，其中测试 job
  成功、仅 continue-on-error 的全仓 Ruff advisory 继续报告既有问题；部署 `32741622780` success。
- 生产 `/root/apps/studytracker` 为业务 HEAD `66c935f0`、tracked 工作区干净，`studytracker.service=active`；
  仍监听 `127.0.0.1:5002`，`workers=1 / worker_class=gthread / threads=6`，StudyTracker 主进程只有一个 worker。
  SQLite `quick_check=ok`、外键检查无输出，部署后 journal 应用错误计数为 0。公网 `/listening/tests` 与回环地址
  均返回 200；公网 `selection-highlight.js` 含 `.option-feedback` 排除规则，且 SHA-256 与本次发布文件一致：
  `1827c6c4138ee96bdea485fb9f7693117e6813bf0551dfcbddec26380ae6d639`。本地真实 Chromium 的提交后保留断言
  已通过；直接从 `file://` 加载公网脚本的额外验收因本机 Chrome SSL handshake/update 进程异常未产出断言，
  但公网 200、内容哈希及已通过的相同文件运行时测试共同覆盖了发布内容与行为。
- 本轮没有后端接口、数据库 schema/data 或小程序改动；未上传、提审或发布小程序。桌面旧主工作树的既有脏改动
  仍未触碰。后续若学生端仍显示旧行为，先完整刷新网页以淘汰既有标签页脚本，再复测“高亮题干 → 提交 → 复盘”。

## 2026-08-14 IELTS 写作范文与打字训练网页模块（后端/网页已上线）

- 正式发布工作树为 `/private/tmp/studytracker-ielts-writing-web`，分支
  `codex/ielts-writing-web`，由干净的 `origin/main@d500b396` 开始；业务提交
  `587ab585dfb6e6240308ce2af7770848b61b61b0` 已原子推送同名分支与 `origin/main`。桌面主工作树
  `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`、落后远端 9 个提交；原有两份交接文档修改以及
  `.tmp/`、`artifacts/`、iDictation/ZYZ 导入数据与脚本、阅读/TOEFL 临时数据、设计/提案/原型等未跟踪内容
  均未覆盖或纳入本次提交。
- 用户在生产 `/listening/tests` 发现旧工作台顶部只有听力、阅读、学习报告，缺少反向进入写作的科目项。
  跟进提交 `fce9468e71a6deab9480eb9664666a7dad5536ea` 已在听力/阅读的真题与机经共 4 个目录模板补入唯一
  `/writing/` 链接，保留当前科目的 `aria-current` 与既有品牌色/移动端规则；没有新增视觉语言或改动练习页。
  对应回归覆盖 4 个公开目录，防止后续再次漏项。
- 用户随后要求三科切换更大更清楚，并确认该工作台不需要学习报告。提交
  `0e921208a87518e255f83be0a7db56a1a1567b66` 将共享科目导航提升为桌面 16px / 移动端 15px、全项 700 字重、
  64px / 48px 最小宽度与 3px 品牌绿激活线；链接仍占满 60px / 56px 顶栏高度，键盘焦点与 `aria-current`
  保持。听力/阅读真题与机经 4 个目录已同时删除登录态“学习报告”，写作页原本即只有三科，因此六个同款页面现统一为
  “听力 / 阅读 / 写作”。没有使用新字体、胶囊按钮或另一套颜色。
- 网页 `/practice` 的“剑雅真题”新增写作入口；新蓝图 `/writing/` 提供 40 道试点题目录（30 道 Task 2、
  10 道 Task 1），支持全文搜索和题型筛选。每题包含原题、小作文原图、6.0 / 6.5 / 7.0+ 三档完整教学范文、
  立场或总览、两组核心论点/特征、四段式与五段式结构、逐段功能和 3 条可复用表达。版本化内容位于
  `data/writing_library/pilot_40.json`，10 张原图位于 `static/writing_library/images/`；三档字数门禁保证
  Task 1 均不少于 150 词、Task 2 均不少于 250 词。题目与图片来自用户本机九分达人资料，范文和教学拆解为
  Sage Path 教研内容，并在页面明确不是官方评分样文。
- 页面复用现有听力/阅读的 `practice-workspace` 外壳、Sage Path `#2F8E87` 主色、暖白背景、左侧目录、
  圆角卡片、键盘焦点和移动端抽屉；没有引入另一套紫色或小程序视觉。打字工作台支持档位切换、浏览器草稿自动保存、
  目标/输入双栏、实时字数/WPM/前缀准确率/计时，以及完成时服务端按规范化全文 Levenshtein 距离重算最终准确率。
  学生练习通过服务端 `started_at` 计时并写入新增 `writing_typing_attempt` 表；完成接口校验学生归属、题号和档位且
  幂等。老师与课堂模式只做本页统计，返回 `client_only`，不会伪造学生记录。
- 访问模型沿用现有刷题身份：正式学生账号优先，其次为 `/practice` 已验证姓名；admin/teacher/assistant 与课堂模式
  可直接讲题但不落学生记录，未验证访客会回到 `/practice#ieltsPractice`。模块仅接网页，**未修改、上传、提审或发布
  小程序**；前一任务的小程序包仍是用户所述“已上传、审核中、尚未发布”。
- 验证均在发布工作树执行，Python 使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`：新增/入口专项
  `12 passed`；全仓 `520 passed, 44 subtests passed, 2 failed`，仅两个长期缺失且被忽略的
  `static/listening/ielts10_test1_s1.mp3` Range fixture 继续返回 404，与本次无关。目标 Ruff、Python
  `py_compile`、两个新增 JS 的 `node --check`、JSON 解析和 `git diff --check` 均通过。真实 Chrome 桌面目录、
  小作文原图详情、打字工作台及 CDP 390px 视口无横向溢出；课堂模式实际完成一次 39 词练习，实时准确率 100%、
  草稿和完成状态正常，历史仅显示在本页。QA 图仅本机位于
  `/Users/zhouxin/.codex/visualizations/2026/08/14/01a00084-1c7a-7801-b5e9-8c22c5dfe707/`，未纳入仓库。
- 首次上线 GitHub CI `31813362019` 与部署 `31813362004` 均 success。首次生产业务 HEAD 为
  `587ab585`，tracked 工作区干净；已有 15 个未跟踪数据库备份/本地资源（本轮部署前即存在）保持原样。服务于
  23:13:28 CST 重启后 active，监听 `127.0.0.1:5002`，`workers=1 / worker_class=gthread / threads=6`，
  主进程仅一个 worker 子进程，部署后 journal 的 traceback/exception/error/failed 计数为 0。
  新表存在且当前 0 行，SQLite `quick_check=ok`、外键检查无输出。公网 `/writing/` 为 HTTP 200、40 张题卡，
  `/practice` 含唯一写作入口，小作文原图为 `200 image/png / 176,951 bytes`；公网课堂模式 start API 返回
  `client_only=true`，复核表仍为 0 行，因此生产验收没有写学生练习数据。
- 导航跟进提交已原子推送 `codex/ielts-writing-web` 与 `main`；CI `31814058995`、部署 `31814059057` 整体
  success（lint job 仍仅为仓库既有 advisory 失败，目标测试成功）。随后并行发布的 `88480851` 线性包含本修复，
  2026-08-14 23:25 CST 生产 `/root/apps/studytracker` HEAD 为 `8848085`、tracked 工作区干净、服务 active；
  `gunicorn.conf.py` 仍为 `127.0.0.1:5002 / workers=1 / gthread / threads=6`，StudyTracker 主进程只有一个 worker
  子进程，部署后应用错误计数为 0。公网 `/listening/tests` 与 `/reading/tests` 均为 200，科目导航各含唯一
  `href="/writing/">写作</a>`；专项命令
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest tests/test_practice_workspace_regression.py tests/test_writing_library_routes.py tests/test_writing_library_service.py -q`
  为 `11 passed, 8 subtests passed`，`git diff --check` 通过。本跟进没有数据库写入，也没有修改/上传/提审/发布小程序。
- 第二次导航优化已原子推送同名分支与 `main`；CI `31815149885`、部署 `31815149801` 整体 success，lint job
  仍只报仓库既有 advisory，测试 job 成功。2026-08-14 23:37 CST 生产 HEAD 为 `0e92120`、tracked 干净、
  `studytracker.service=active`，5002 / 1 worker / gthread / 6 threads、部署后应用错误 0。公网
  `/listening/tests` 含唯一写作链接且学习报告计数为 0；真实 Chrome 1170×770 与 390×844 页面均无横向溢出，
  三科标签、激活线和移动端 56px 点击高度正常。专项仍为 `11 passed, 8 subtests passed`，`git diff --check`
  通过；未写数据库、未修改/上传/提审/发布小程序。
- 下一位 agent 可直接从 `origin/main` 获取已上线模块。内容扩充应继续编辑版本化题库并跑字数/图片完整性测试；若要
  增加教师布置、批改或小程序入口，应作为独立需求设计，不要把逻辑继续堆入 `app.py`，也不要把当前教学档位误称为
  IELTS 官方评分。上线后的首个真实学生完成记录应只读抽查题号、档位、server duration、WPM 与 accuracy 是否合理，
  不要修改学生原文。
## 2026-08-14 精听正式训练方式（后端/网页已上线，小程序待用户上传）

- 正式工作树为 `/Users/zhouxin/.codex/worktrees/2b72/studytracker`，分支
  `codex/listening-dictation-release`。业务提交
  `8848085145ffe256ad0533c558721127174a5843` 已线性整合写作模块和写作导航修复，并原子推送同名发布分支与
  `origin/main`。既有未跟踪 `.tmp/product-audit-listening-modes-20260814/` 审计截图原样保留，未纳入提交；
  桌面主工作树的既有脏改动与未跟踪资料均未覆盖。
- 助教网页与小程序布置端现可为精听任务选择并保存
  `system / review / basic / standard / challenge`（系统推荐 / 听辨核对 / 关键词 / 标准 / 整句）。
  新任务正式首答由任务字段 `Task.listening_training_mode` 锁定；首答保存后开放句子复盘、跟读和不低于原档位的
  升档练习，订正仍只在本地核对，不覆盖不可变首答。学生已开始的任务不可修改训练方式；历史 NULL 任务继续保持
  学生自选，助教编辑历史任务时不会被误升级为系统推荐。
- 共享策略位于 `services/listening_training.py`：系统推荐通常给标准档，超过 15 秒或 20 个内容词的长句降为关键词；
  整句档遇长句降为标准。任务 API 给每句下发 `assigned_training_level` 与 `challenge_allowed`，提交接口校验新客户端
  上报的正式档位并把实际首答档位写入 `ListeningSegmentResult.training_level`。旧已安装小程序不上传档位时继续接受
  原有三档合法形态，避免灰度期间任务不可用；新客户端显式上报错误档位则返回 409。
- “听辨核对”是完成制：学生必须完整播放本句、再揭示原文，才可调用幂等 completion API；网页在未完成前禁用向前
  跳播，小程序没有句内跳播入口。该模式不写 0% 到任务汇总，教师明细显示“已核对/完成制”，不把它混入词级正确率。
  新 review API 对双设备并发重复提交使用唯一键和冲突回读，避免返回 500。
- 两端兼容门禁：小程序助教选择器只有在目录 API 返回 `capabilities.listening_training_modes=true` 时出现；旧任务和
  旧已安装小程序继续按原逻辑工作。网页由同一后端模板与契约一起上线。现有“已上传待审核”的小程序包来自本轮之前，
  **不包含本节训练方式改造**；本功能仍需要本次的新包另行上传、审核和发布。
- 本轮业务/测试改动包括：`models.py`、`app.py`、`api/{__init__,miniprogram,listening_training}.py`、
  `services/{listening_training,task_assignment_history}.py`、网页布置/播放器/教师明细模板、小程序助教和学生精听页三件套，
  以及 4 个精听/助教测试文件。启动时的 legacy schema safeguard 已在生产安全补齐两个 nullable 列
  `task.listening_training_mode` 与 `listening_segment_result.training_level`；未改已有任务、答案或进度数据。
- 整合最新 `origin/main` 后验证（Python 使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`）：精听专项
  `19 passed, 3 subtests passed`；全仓排除长期缺失且被 gitignore 的
  `tests/test_static_audio_headers.py` 静态 MP3 fixture 后为 `531 passed, 48 subtests passed`；全部
  `tests/*.js` 为 `42 pass`。Jinja、网页内联 JS、两个小程序 JS、Python compile、新增文件 Ruff/Black、微信官方编译器
  目标 WXML/WXSS 与 `git diff --check` 均通过。
- CI `31814253746` 与部署 `31814253358` 均 success。生产 `/root/apps/studytracker` 业务 HEAD 为 `88480851`，
  tracked 工作区干净；`studytracker.service` 于 23:24:15 CST 重启后 active，监听 `127.0.0.1:5002`，配置为
  `workers=1 / worker_class=gthread / threads=6`，主进程只有一个 worker 子进程，部署后 journal 的
  traceback/exception/error/failed 计数为 0。数据库 `quick_check=ok`、外键检查无输出；公网精听页为 200，
  受保护的小程序目录 API 返回预期未登录 401。
- 微信开发者工具 Stable 2.01.2510290 已打开正确目录
  `/Users/zhouxin/.codex/worktrees/2b72/studytracker/miniprogram` 并重新普通编译；界面显示 `Errors: 0`、
  `Problems: 0`（调试器仍列 3 条既有 warning）。本轮没有代替用户点击上传，也未提审或发布；下一步由用户直接在当前
  工具窗口上传新包，之后真机覆盖五种布置方式、首答锁定、首答后复盘升档、听辨完成制与历史任务兼容。

## 2026-08-14 电话/邮编逐字符发音修正与小程序整合（后端已上线，小程序已上传待审核）

- 正式发布工作树为 `/Users/zhouxin/.codex/worktrees/2b72/studytracker`，分支
  `codex/listening-dictation-release`。先从干净的精听发布 HEAD `d5d2e70f` 线性快进合入数字发音
  `1222b2f0` / `5f2ba4b4`，再形成业务提交
  `6635b32011aee0b5216233cc026c44f90da53469`；该提交已原子推送发布分支与 `origin/main`，因此本目录
  同时包含精听智能听写升级、数字音频失败保护、电话/邮编逐字符发音和音频 URL 修复。桌面主工作树
  `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`、落后远端 5 个提交，原有两份交接文档修改及
  `.tmp/`、`artifacts/`、iDictation/ZYZ 导入数据与脚本、阅读/TOEFL 临时数据、设计/提案/原型均未覆盖。
  本轮核对时正式发布工作树另有未跟踪目录 `.tmp/product-audit-listening-modes-20260814/`，内含 2 张产品审计截图、
  共约 184 KiB，来源不属于本次状态更正，已原样保留且未纳入提交。
- 语义审计确认第一阶段生成的数字音频会把长号码按基数/分组数朗读，不符合电话号码、邮编和编号的听写目的。
  现以受版本控制的
  `data/dictation_tts_overrides/ielts_sun_number_dictation_phone_postcode.json` 固定 19 个精确序号：
  `22,24,27,31,36,40,43,51,73,89,90,103,113,114,116,118,122,123,124`。规则为每个数字/字母
  单独读，`0` 读 `oh`，重复数字不合并成 double/triple；例如 `94635550` 为
  `nine, four, six, three, five, five, five, oh`。日期、年份、价格、数量及 `17A`/`201 A` 等地址门牌
  没有纳入，不改变其自然读法。映射同时钉死 book ID `196`、完整书名、序号和原词，任一不符都会在生成前失败。
- `scripts/backfill_dictation_book_tts.py` 新增 `--spoken-text-map`：映射模式不受全局重复次数影响，只读一遍；
  仍保持默认 dry-run、MP3 校验、原子落盘、全量成功后单事务绑定，并拒绝把映射用于错误书本、部分范围或错位词条。
  生产 dry-run 先确认 19/19 精确匹配；写库前用 SQLite 在线备份
  `/root/apps/studytracker/app.db.bak-20260814-book196-digitwise-before`，大小 `85,270,528` bytes，SHA-256
  `180425bff5411515e126b0d857bc9ea4c0c818e98d77de7ca6ec8c039fee26d4`，`quick_check=ok`。
  随后 DashScope 新生成 19 份逐字符 MP3 并在一个事务内替换对应 `audio_us`；旧缓存文件未删除，上一阶段备份也保留，
  没有修改学生答案、进度或任务状态。
- 生产写入后 19/19 文件均大于 1 KiB，回环与公网 word-id 请求全部为 `200 audio/mpeg`，样例 Range 为
  `206 / 1024 bytes`；数据库 `quick_check=ok`、外键错误 0。成品拉回本机后用缓存的 Whisper small/base
  逐条核验，并对容易混淆的 6 条再用阿里云 ASR 交叉检查；号码已不再被读成千/百万位基数，孤立 B/D、R/are 等
  字母在 ASR 文本中仍会出现识别混淆，故最终事实源是受测的逐字符 spoken-text 映射与实际 TTS 输入。
  本机忽略证据位于 `output/transcribe/phone-postcode-digitwise-20260814/`；生产机没有运行 Whisper/Kokoro。
- 验收又发现第一阶段回填的数据库值为服务端文件路径 `uploads/tts_cache/...`，旧小程序以
  `https://studytracker.xin/api` 为 base 时会误拼为不存在的 `/api/uploads/...`。业务提交 `6635b320` 增加共享
  `services/dictation_audio.py`：书本接口和 legacy 任务队列现在把绑定音频统一序列化为带文件指纹的
  `/dictation/words/{id}/tts?v=...`；151/151 个词均已在生产核对为该契约，样例公网 Range 206。
  版本指纹也避免换音频后命中旧缓存。新小程序的 `resolveAudioUrl` 同时正确处理根目录
  `uploads/` / `static/` 资产。已打开旧页面仍持有旧队列和内存缓存，因此学生需要完全退出练习/小程序并重新进入一次；
  后端兼容已上线，不需要等新版小程序发布才能恢复。
- 自动化与编译：专项 Python `43 passed`；项目级
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `512 passed, 44 subtests passed`；全部 Node 为 `40 pass`。目标 Ruff、Black（新增/独立文件）、Python
  `py_compile`、JS `node --check`、JSON 解析与 `git diff --check` 通过。微信开发者工具 Stable 2.01.2510290
  地址栏再次确认项目为本 worktree 的 `miniprogram`，普通编译为 `Errors: 0`、`Problems: 0`；调试器唯一 warning
  是工具自身 SharedArrayBuffer 弃用提示。安装包内官方 `wcc` / `wcsc -lc` 全量为 `32/32 WXML`、
  `33/33 WXSS`，另有 `49/49 JS` 语法及 `36/36 JSON` 解析通过。
- CI `31806798880` 与部署 `31806798923` 均 success。生产 `/root/apps/studytracker` HEAD 为 `6635b320`，
  tracked 工作区干净；`studytracker.service` 于 21:53:42 CST 重启后 active，监听 `127.0.0.1:5002`，
  `workers=1 / worker_class=gthread / threads=6`，主进程只有 1 个 worker 子进程，重启后应用错误计数 0。
  远端三个 `/tmp` 验证脚本/映射副本已删除，正式音频和两份可恢复数据库备份保留。
- 用户于 2026-08-14 22:20 CST 更正外部状态：完整功能小程序只是刚上传并等待审核，**尚未发布**；此前“已发布”的
  记录无效。上传包来自正确目录 `/Users/zhouxin/.codex/worktrees/2b72/studytracker/miniprogram`，包含精听升级及
  电话/邮编逐字符发音相关客户端修复。平台版本号、上传时间和审核进度尚未独立读取；审核通过后仍需确认已经执行发布。
  后端兼容及逐字符音频已经上线，当前线上旧包的学生可完全退出练习/小程序再进入后先测数字音频；只有随新包提供的客户端
  改动需要等审核通过并发布后再做完整真机联合回归。

## 2026-08-14 数字听写发音恢复（第一阶段；已由上节逐字符修正接续）

- 发布工作树为 `/private/tmp/studytracker-number-audio-hotfix`，分支
  `codex/dictation-number-audio-hotfix`，基线 `d5d2e70f5722446538a004d33d172768050c02ab`；业务提交
  `1222b2f0c3ed0eb5e8453aeaba35453d35e733bf` 已 commit，已推送同名分支并快进到 `origin/main`。
  主工作区 `/Users/zhouxin/Desktop/studytracker` 仍为 `main@6ded77d2`，其既有两份交接文档改动及
  `.tmp/`、`artifacts/`、词书导入数据/脚本/测试、阅读/TOEFL 临时数据、设计/提案/原型等未跟踪内容
  均未覆盖或纳入业务提交；同一 macOS 用户仍可见，另一台电脑只能取得已推送的 `1222b2f0`。
- 故障确认为真实服务端音频故障而非小程序未重新进入：数字练习没有随导入绑定音频，部分合法数字表达被
  纯词形校验拒绝为 400，另一些表达在 Youdao 失败后为 502；小程序再把明确 HTTP 失败交给
  `InnerAudioContext`，Android 媒体栈会放大为重复请求并停在「正在加载」。来源站导出不含逐题源录音，
  当前站点实现本身也是有道发音 URL 与签名重试，故未搬运或热链第三方音频。
- 按用户授权改用项目已配置的阿里云 DashScope TTS。写生产库前创建 SQLite 在线备份
  `/root/apps/studytracker/app.db.bak-20260814-book196-dashscope-before`，大小 `84,992,000` bytes，
  SHA-256 `d83a7eddf9dc3dfb0bed61b35015292b5733ddd338b3dcd0b2384e212e62a98c`。数字练习词书 151 条均已
  生成/复用本地 MP3 缓存并绑定 `audio_us`：150 条新生成，大小写重复的同文本 1 条复用；先生成并验证
  全部目标文件，再以单事务绑定数据库。未修改学生答案、学习进度或任务状态。
- 新增 `scripts/backfill_dictation_book_tts.py`：默认 dry-run，支持限定书本/序号/提供商/音频字段，MP3
  校验、原子文件写入、有限重试和全量成功后单事务绑定；失败时不提交数据库。后端 word-id TTS 对含数字的
  数据库合法表达保留原文并优先使用 DashScope，默认生成链改为 `youdao,dashscope`，缓存读取链包含
  DashScope 且会复用已生成缓存。小程序 `dictation-audio.js` 对明确 4xx/5xx 立即退出 loading、只报告一次，
  不再把同一错误 URL 交给播放器内部重试。
- 精确验证：专项 Python `18 passed`；全仓首次为 `509 passed, 44 subtests passed, 2 failed`，两个失败仅是
  长期缺失且被忽略的 `/static/listening/ielts10_test1_s1.mp3` fixture；明确忽略该文件后为
  `508 passed, 44 subtests passed`。CI 同款依赖轻量门禁 `68 tests OK`；16 个 `tests/test_*.js` 文件全部
  通过，目标高信号 Ruff、JS `node --check`、Python `py_compile` 与 `git diff --check` 通过。
- 生产数据写入后及代码部署后均逐条请求 151 个 word-id 音频接口：全部为 `200 audio/mpeg`、长度大于
  1 KiB，无缺绑定、缺文件或失败接口；当前练习的 Range 请求为 `206`。SQLite `quick_check=ok`、外键错误 0。
  GitHub CI `31797920336` 与部署 `31797920393` 均 success；生产 HEAD 为 `1222b2f0`，服务于
  2026-08-14 19:52:24 CST 重启后 active，`127.0.0.1:5002`、`workers=1`、gthread、`threads=6`、
  单 worker 子进程。部署后 journal 的 traceback/exception/error/failed 均为 0；公网当前音频 Range
  返回 `206 audio/mpeg`。远端 `/tmp/backfill_dictation_book_tts.py` 已删除，正式缓存和上述可恢复备份保留。
- 后端代码与生产数据已经上线，学生可立即重新进入练习；小程序的“HTTP 失败不重复请求”保护代码已 commit/push，
  但尚未上传、提审或发布，需下一次小程序人工发版才生效。现有线上小程序因服务器已稳定返回音频，不依赖该发版
  才能继续当前练习。若后续发现某个邮编/号码需要特定的逐位读法，应记录词书序号后按指定 spoken text 定点重生，
  不要重新依赖来源站内部签名。

## 2026-08-14 精听智能听写稳定升级（后端/网页已上线，小程序待用户发布）

- 本轮工作树为 `/Users/zhouxin/.codex/worktrees/2b72/studytracker`，发布分支为
  `codex/listening-dictation-release`，基线为 `6ded77d24586327ad94e151e172ae4811b4a2eed`。业务提交
  `18484d1ee1f6f861e1f370dd5ab89c9222a43d91` 已 commit、推送发布分支并快进到 `origin/main`，后端/网页
  已部署；没有生产数据库写入、小程序上传/提审/发布，也没有改动 16 份剑20 JSON 或 MP3。业务改动包含
  `app.py`、新服务 `services/listening_cloze.py`、`templates/listening/player.html`、小程序精听页三件套、
  网页/小程序两份 `listening-cloze.js` 纯函数模块，以及契约 fixture 和 5 个精听测试文件；本节与
  `WORKLOG.md`。主工作区既有用户/其他任务脏改动未触碰；仅在其已存在的 `.tmp/` 下写入
  本轮浏览器与微信模拟器审阅截图。
- 网页与小程序共用同一份契约 fixture：新选择器保留原始 `segment.text` 的 whitespace
  坐标，把 `MAN:`/`WOMAN:` 等说话人标签标为不可答而不重编号。新网页写入原始
  `segment_text`、数值 `hidden_word_indices` 和平铺逐词 `answers`；旧网页的 stripped
  文本坐标、旧小程序的完整文本坐标均按保存文本原样恢复，绝不重算。任务进度 API 现返回
  已保存的 `segment_text`，使客户端能够区分这两种历史基准。
- 三档实现为“基础·关键词 / 标准·辨音 / 挑战·整句”：基础和标准使用确定性候选排序、
  数量边界与相邻降级；挑战只显示不泄露长度的整句输入，但仍保存逐词数组和数值下标。选择器默认
  排除说话人、纯标点、问候/填充、未明确拼写的人名；数字/时间/地址/明确拼写优先。`right`、`fine`、
  `sure` 只在回应语境排除，支持连字符和分开的逐字母拼写序列；名称白名单可配置。
- 网页“句子精听”恢复为先听、可显示原文核对；听写首次进入显示“先听，再填 / 开始作答”，
  不锁播放。两端使用固定宽度单词槽、可读 `aria-label`、挑战 textarea 和立即逐词反馈；订正
  只在本地评分，不会第二次 POST 或覆盖首答。保存进度、已开始作答和保存失败的首答均冻结本句难度；
  历史记录仅在下标恰好覆盖全部 spoken token 时才渲染为挑战，旧 60%/50% 记录保留逐词 UI。
  网页自由练习只有在 `localStorage` 真正写入后才显示侧栏勾选；任务模式只有服务端确认后才标记完成。
  小程序现在跨模式/切句保存未提交草稿，汇总值始终由可见 `progressMap` 重算，避免陈旧 Task 汇总与页面不一致。
  两端挑战模式保留并惩罚多输单词（显示“多余”），不再截断后仍给 100%；分数统一保留到一位小数。
  较长正确答案在反馈态按答案有限扩展，`restaurants` 不再被固定宽度截断。
- 音频链路也完成稳定修正：网页时间条、±5 秒和进度点击都限制在当前句范围；播放按钮由真实
  `play/pause` 事件驱动，`play()` 拒绝会显示错误；`requestAnimationFrame + timeupdate` 双保险在精确句尾停播。
  小程序不再用固定 120ms 猜测 seek 完成，而是等待 `onSeeked`，另有 400ms 兼容兜底；播放 token 能取消
  切句/暂停后的待播任务，50ms 边界监视与 `onTimeUpdate` 双保险避免越界。加载/失败状态现在可见。
- 服务端新增 canonical 首答判分：从任务对应 JSON 找到原句，兼容旧网页 stripped 坐标和完整说话人坐标，
  验证文本、下标、说话人标签和答案形态，并完全忽略客户端上报的 `correct_words/total_words` 后重算。
  首答记录改为幂等不可覆盖；网络丢响应后的重复 POST 返回第一次已保存结果，不增加 attempt 或篡改成绩。
  服务端现在同时返回 canonical 逐词结果，网页和小程序均以它覆盖客户端临时判色；模拟器用故意冲突的
  “本地 2/3、服务端 1/3”响应复验后，总分 `33.3% / 1 of 3` 与逐词 1 绿 2 红完全一致，不再出现总分和颜色矛盾。
- 验证（均在此 worktree，Python 使用
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`）：`node --test tests/*.js` 为 `40 pass`；新增覆盖
  标准/挑战草稿恢复、挑战多余词、66.7% 小数、陈旧汇总、完整 `canplay→seeked→单次 play` 事件链、
  取消待播、句尾停播和全剑20契约。
  `tests/test_listening_cloze_exercise_contract.js` 扫描 16/16 个正式 Section、594 句，验证时间单调、
  三档确定性、说话人不可答，以及基础/标准不挖问候词或未拼写人名。进度 API 定向为
  `4 passed, 3 subtests passed`，覆盖服务端拒绝伪造文本/说话人下标、客户端伪造 100% 被重算、canonical
  逐词结果及首答幂等。
  `node --check`、Python `py_compile`、`git diff --check` 均通过。
- 全仓 `pytest -q` 结果为 `504 passed, 44 subtests passed, 2 failed`。两个失败仍为
  `tests/test_static_audio_headers.py`：它固定请求
  `/static/listening/ielts10_test1_s1.mp3`，但该 MP3 在本 worktree 不存在且被
  `.gitignore` 的 `static/listening/*.mp3` 忽略，故返回 404；本轮未伪造该旧 fixture。正式剑20 T1S1 资产则
  实测普通请求 `200 / 4,510,470 bytes / Accept-Ranges: bytes`，Range 请求
  `206 / Content-Range: bytes 0-1023/4510470`。
- 当前轮浏览器 QA 真实挂载剑20 T1S1 音频，不再只是静态界面：音频 `readyState=4` 后正常播放，第一句在
  `4.526825s` 自动暂停；句2时间条显示本句 `00:00–00:08`，不再显示全轨 `04:39`，连续两次前进5秒被
  正确限制为 `9.52s / 13.21s`。标准档切换模式后草稿仍在，真实 4/4 提交显示 `100%` 且侧栏只在保存后勾选；
  挑战整句多输 `EXTRA` 显示“多余”并得 `95.5%`；刷新后整体 `3/45、86.2%` 与逐句首答一致，已保存结果
  可恢复且不会因查看自动播放。长答案 `restaurants` 截图确认完整显示。16 个正式 XDF MP3 也逐一用
  `ffprobe` 核对：每份 JSON 最后 `end` 与对应音频时长差均为 `0.00s`。
- 微信开发者工具 `/Applications/wechatwebdevtools.app` 已登录，官方 CLI 打开的是本 worktree 的
  `miniprogram`。第一次真实编译暴露出 `app.json` 所列 5 个页面缺少同名 page JSON，SummerCompiler 因此报
  `path must be string`；已为 `pages/index`、`pages/student/{home,task,stats}`、`pages/parent/report` 补齐
  `{ "usingComponents": {} }`，并新增门禁保证 app.json 每个页面均有 JS/JSON/WXML/WXSS 四件套。
  清洁重编译后调试器 `Errors: 0, Warnings: 0`；安装包内官方 `wcc` / `wcsc -lc` 全量复验仍为
  `32/32 WXML`、`33/33 WXSS` 通过。
- 微信模拟器（基础库 3.17.1）用内存隔离任务跑完运行时验收，没有生产任务 POST 或数据库写入：默认先听页正常，
  点击开始后 3 个真实 input 可见，草稿 `table/six/evening` 在“句子精听 ↔ 听写模式”往返后不丢；提交只发
  1 次，服务端权威总分、汇总和逐词颜色一致。真实公网剑20 T1S1 音频 `audioReady=true`，第二句从非零时间戳
  播放 1.6 秒后显示 `00:01/00:08`；切回第一句立即取消旧播放且保持停止；第一句再次播放后在
  `00:04/00:04` 自动停止，运行期 exception/console error 均为 0。验收注入已通过再次普通编译彻底清除，
  自动化连接和 27MB 临时 npm 目录已删除，开发者工具保留在干净的 `pages/index/index`。
  浏览器与模拟器证据仅本机位于
  `/Users/zhouxin/Desktop/studytracker/.tmp/listening-release-qa-20260814/`，不是待发布产品资产。
  验收用 `5062` 开发服务器与浏览器页均已关闭；指向主工作区真实 T1S1 MP3 的临时只读 symlink 已精确删除，
  未复制、改写或删除主工作区音频。仍未做手机真机调试、微信上传/提审/发布；用户明确表示将自行上传发布。
- 发布分支 CI `31766305566`、主分支 CI `31766349645`、部署 `31766349635` 均为 success；CI 的 Ruff
  失败仅是仓库既有 advisory lint job，工作流整体成功且本次未修改所报旧文件。生产目录 HEAD 为
  `18484d1e`，`studytracker.service=active`（2026-08-14 11:18:00 CST 重启）；Gunicorn 监听
  `127.0.0.1:5002`，配置为 `workers=1 / worker_class=gthread / threads=6`，主进程仅 1 个 worker 子进程。
  生产数据库 `PRAGMA quick_check=ok`、外键错误 0，重启后 journal 的 traceback/exception/error/failed 计数为 0。
  公网 `/listening/ielts20_test1_s1` 与 `/static/js/listening-cloze.js` 均为 200，新脚本 SHA-256
  `a99d3ec8984d428612729808d77afc255c212d97e509fafe00321a7fed37b721` 与本地一致；页面含新流程代码，
  正式 T1S1 音频 Range 为 206。后端/网页已上线；微信小程序包仍待用户从本 worktree 手动上传、提审、发布。

## 2026-08-13 剑20 Test 1 Section 1 覆盖为45句纯对话版（已上线）

- 当前工作树为 `/Users/zhouxin/Desktop/studytracker`、分支 `main`。业务提交
  `9aadc1525b3d58452f30bbe42262d830cc75d73c` 已 commit/push 到 `origin/main` 并部署。
  后续复现性修正 `8b1c69dc568be66355dd36d4726671c7568a0e05` 也已 commit/push/deploy：正式资源
  覆盖后，生成器默认使用日期化原轨备份，并优先读取每句保存的 `original_start/end`；实测可重新生成
  完全相同 SHA-256 的279.840秒MP3。
  提交包含生成器 `scripts/build_xdf_intensive_pilot.py`、正式覆盖的
  `static/listening/ielts20_test1_s1.json`、门禁测试
  `tests/test_xdf_intensive_replacement.py`，以及
  `miniprogram/pages/student/listening/practice/index.js` 的句尾停止修正。
  本轮结束前另有来源不属于本任务的未跟踪 `data/idictation_zyz_vocab/`、
  `scripts/import_zyz_vocab.py`、`tests/test_import_zyz_vocab.py` 出现，与原有 `.tmp/`、`artifacts/`、
  阅读/TOEFL临时数据、设计/提案和 `prototypes/` 一样均未触碰、未提交。
- 生成脚本通过新东方公开接口 qId `1817` 取45句结构，规范化后与本地原58句的742个词逐词完全一致；
  再把新东方的两段剪辑时间轴映射回本地原音频。试点纯对话音频由本地原 MP3 的
  `40.990–205.280s` 与 `251.990–367.540s` 两段拼接生成，删去中间 `46.710s` 看题/说明块；
  成品 `static/listening/ielts20_test1_s1.mp3` 为 `279.840s`、`4,510,888` bytes、
  SHA-256 `ec0bc0dc1ab21bd1d18e6397a9c4b7978a292a66da8273c2637798dfa1c9dfa4`。
  该 MP3 命中仓库 `static/listening/*.mp3` ignore 规则，已在 JSON 部署前单独 rsync 并原子替换生产同名文件。
  本机旧原轨备份为 `static/listening/ielts20_test1_s1_pre_45sentence_20260813.mp3`；生产旧 JSON/MP3
  也分别备份为 `static/listening/ielts20_test1_s1_pre_45sentence_20260813.{json,mp3}`，可恢复。
- 覆盖前只读查询生产库：`listening_exercise_id='ielts20_test1_s1'` 的任务数为0，关联
  `listening_segment_result` 也为0，因此本次用原 canonical ID/文件名直接覆盖，没有旧任务进度错位。
  线上教师目录与原链接无需改变，之后新布置任务自动使用45句。
- 小程序逐句停止条件从 `segment.end - 0.05s` 改为精确 `segment.end`，去掉会主动削短尾音的50ms；
  网页原本已按精确 `end` 停止。本轮没有改后端代码或数据库记录，但已按用户授权替换生产JSON/MP3资源。
- 对试点 MP3 跑 Whisper base 全轨逐词校验：期望742词、ASR 744词，LCS 匹配732词（98.652%）；
  44个内部句界中41个可由相邻匹配词可靠核验，没有句界早于当前句最后一个词结束，最小尾部余量约
  `0.200s`。拼接点前后完整识别 `Not sure ... quite limited` 与
  `I've just thought of another idea ...`，没有把对话剪断。`scripts/audit_listening_alignment.py`
  单文件审计为 `checked=1 / issue_count=0`。
- 用户已在同一播放器中实际对比原58句版与45句纯对话试点，并明确反馈“45句的版本确实更好”。
  产品方向因此确定为：纯对话音轨、减少脆弱短句切点、播放器不提前50ms停止；后续扩展应沿用这三个原则，
  而不是只在旧时间戳上无条件增加尾部余量。
- 精确验证：`.venv/bin/ruff check scripts/build_xdf_intensive_pilot.py tests/test_xdf_intensive_replacement.py`、
  `.venv/bin/black --check ...`、Python `py_compile`、
  `node --check miniprogram/pages/student/listening/practice/index.js` 均通过；覆盖发布前新增/目录定向测试为
  `6 passed`，复现性修正后定向为 `7 passed`；全部 `tests/test_*.js` 通过；`.venv/bin/python -m pytest -q` 为
  `496 passed, 7 subtests passed`（仅存量弃用警告）。结束前仍需保持 `git diff --check` 通过。
- GitHub 首次覆盖的 CI `31711801740` / 部署 `31711801774`，以及复现性修正的 CI
  `31712275524` / 部署 `31712275451` 均 success。生产 HEAD 为 `8b1c69dc`，
  `studytracker.service=active`；Gunicorn 监听 `127.0.0.1:5002`、gthread、单 worker 子进程。
  生产页面/API为200且API返回45句（0.00–279.84秒），MP3 Range为206、大小4,510,888 bytes、
  SHA-256与本机一致；公网同样页面/API 200、音频206，`cache-control: no-cache`，不存在长期旧音频缓存头。
- 网页与后端资源已上线。小程序代码中的精确 `end` 停播修正虽已 commit/push并进入生产仓库，
  但微信小程序包尚未由用户上传、提审、发布；当前已发布旧包仍提前50ms停止，不过会立即使用新的45句JSON和
  纯对话MP3。下一步在实际使用中记录具体“第几句”问题，定点修正；扩展其他Section前仍先只读检查是否有旧任务。
  复现性修正后生产仍为45句/279.84秒，`workers=1 / worker_class=gthread / threads=6`，部署后日志未发现
  traceback/exception/error/failed。

## 2026-08-13 剑雅精听时间戳来源与越句现象核验（只读诊断）

- 当前工作树为 `/Users/zhouxin/Desktop/studytracker`，分支 `main`，诊断基线/`origin/main`
  均为 `a3a5fedf843797478842a78a05f9801720f47e3a`，左右差异为 `0/0`。本轮开始时没有 tracked 业务改动；
  已有 `.tmp/`、`artifacts/`、`data/reading_study/{browse,preview}.html`、
  `data/toefl_practice/ets-practice-{2,3,4,5}/`、`docs/design/`、两份 dictation 提案和 `prototypes/`
  均为本轮前存在的未跟踪内容，未修改。
- 已确认当前剑雅精听导入器 `scripts/import_idictation_xyy_listening.py` 不重新对齐句子：
  它直接读取 iDictation part 响应 `content[]` 的 `start_time/end_time/en_text/cn_text`，
  时间只做毫秒→秒与两位小数四舍五入，同时保留 `source_start_time/source_end_time`；
  播放音频 URL 也直接来自同一 part 响应的 `file_url`。
- 对本地保留的 iDictation 原始 API 响应
  `data/idictation_xyy_listening/raw.json`、导入报告与 `static/listening/ielts*.json`
  做了全量只读逐句对账：288 个 Cambridge Section、13,104 句全部存在，句数差异 0、
  文本差异 0、源音频 URL 差异 0。12,949 句时间与原始 API 值一致，导入四舍五入的
  最大改变仅 0.005 秒；余下 155 句全部是剑21 四套 Section 1，已在提交
  `78a7721a34b4083685316b79487996d16b541c1a` 因原站整段偏移而使用官方 MP3 轨重对齐修正。
- 原始 API 数据的 12,816 个相邻句边界中，307 个出现 `next.start < previous.end`
  的时间重叠，4,027 个间隔不超过 50ms；还存在少数明显的时间轴回跳。
  因此“句尾几个词落到下一句”可以来自原站逐句边界本身，不是导入换算制造的数秒级误差。
  原站当前公开 `/main/book` 页面可 200 加载，但精确到某个登录后练习的 UI 播放表现
  本轮没有冒充已对比；原站如果整段连续播放，同一数据缺陷可能不如逐句硬停明显。
- 本项目小程序句播放在 `segment.end - 0.05s` 到达时暂停；网页播放器按
  `segment.end` 暂停。小程序的 50ms 余量可能削掉极短尾音，但不足以单独解释“几个词”。
  本轮只诊断，没有修改播放器、JSON、MP3、数据库或生产状态。
- 用户随后提供新东方 IELTS Cat 对照页
  `https://ieltscat.xdf.cn/intensive/intensive/1817/2/1`。公开接口确认它是“剑雅20 Test 1
  Section 1 / Recommendation for Restaurants”：新东方为 45 句，本地/iDictation 在排除
  `PART 1` 后为 58 句；去掉每句重复说话人标签并规范标点后，两边 742 个英文词完全一致。
  新东方 44 个内部句界中有 42 个与本地/iDictation 落在相同词位（95.5%），另有 2 个
  新东方独有句界和 15 个本地独有句界，说明新东方主要是把较短片段合并成更长的精听句。
- 两边不能直接比较绝对秒数：新东方使用独立剪辑的纯对话 MP3，时长 `279.013875s`；
  本地/iDictation 原轨为 `435.570917s`，保留开场说明、看题时间和结尾。按共同词位分段校正后，
  前半段时间轴固定偏移中位数为 `40.620s`，共同句界残差绝对值中位数 `0.030s`、95 分位
  `0.120s`、最大 `0.140s`；中间删去约 `46.755s` 看题/说明块后，后半段固定偏移中位数
  为 `87.375s`，残差绝对值中位数 `0.015s`、95 分位 `0.055s`、最大 `0.075s`。
  因此这一个样本没有显示新东方逐句微调明显优于 iDictation；它听感更干净主要来自删掉非对话段、
  减少 13 个分句切点。新东方前端也没有显式句尾缓冲：`timeupdate` 到达 API `end` 后暂停/循环，
  浏览器事件粒度只可能带来少量越界播放，不能视作对时间戳缺陷的系统修复。
- 验证：`git status --short --branch`、`git log -5 --oneline`、
  `git rev-list --left-right --count HEAD...origin/main` 分别确认工作树、基线与 `0 0`；
  全量对账使用 `.venv/bin/python` 只读加载上述 raw/report/288 份 JSON，逐 part id 比较
  数量、文本、时间和 `file_url`，结果数字见上；`git show --stat 78a7721a`
  确认剑21修正只涉及四套 Section 1 JSON。新东方对照使用
  `curl -sS https://ieltscat.xdf.cn/api/newquestion/getIntensive -H 'content-type: application/x-www-form-urlencoded' --data 'qId=1817'`
  获取公开数据，再由 `.venv/bin/python` 对本地 `ielts20_test1_s1.json` 做规范化词序、共同边界及
  分段偏移统计；`ffprobe` 核对两条 MP3 时长，前端公开 bundle 只读确认逐句停止条件。
  本轮未改业务代码，不需重跑项目级测试；
  交接文档更新后 `git diff --check` 需保持通过。
- 下一位 agent 如要修正：先让用户给出 2–3 个可复现的“剑几 / Test 几 / Section 几 /
  第几句”，在同一 MP3 上核对该句与前后句的真实语音边界，再决定是只修数据、调整播放余量，
  还是对 288 个 Section 做一次可审计的批量重对齐。若采用新东方方案，必须重建或逐段映射其剪辑时间轴，
  不能把 0–279 秒的时间戳直接套到当前 0–435 秒原轨；可先以剑20 Test 1 Section 1 做 45 句试点。
  不要无条件给每句加大尾部余量，否则会把下一句的开头泄到当前句。

## 2026-08-12 听力 / 精听任务在小程序打开为空（后端已部署，小程序待用户发布）

- 当前工作树为 `/Users/zhouxin/Desktop/studytracker`，分支 `main`；本轮业务基线为 `bef6ca5450aa`，
  修复提交为 `db49c13c26cf`，已 push 到 `origin/main`。本轮开始时先安全暂存旧工作区改动，再 `git pull --ff-only`
  从 `fd711f1c` 快进到 `bef6ca54`；旧改动完整保留在
  `stash@{0}: codex-safety-before-pull-20260812`，没有丢弃或覆盖。
- 生产后台 Chrome 登录态只读核验：当前隐藏的“学习目标”下拉框实际为 `display:none`、`disabled=false`、
  `value=reading`；后台代码会把该值写入任何任务的 `Task.vocabulary_goal`。小程序首页和通用任务页又只凭
  `vocabulary_goal` 先走词汇 v2 门禁，所以被污染的听力任务会跳过原生听力路由，最终停在空白通用任务壳。
  生产“昨日任务”内嵌数据进一步显示 5 条听力记录中 4 条已完成记录 goal 为空，另 1 条待完成记录已误写为
  `reading`，解释了“昨天多数任务正常”与本故障可以同时成立。
- 当前故障任务的精听网页链接已只读打开并正常加载 58 句，剑雅整套网页链接正常加载 10 题，证明题库 JSON、
  token 链路和网页 URL 本身可用。生产 SSH 目前在密钥交换阶段由远端关闭，无法直接查询当前两条任务行；因此
  当前两条记录的 `vocabulary_goal` 仍是由相同创建路径、生产表单状态和小程序落页行为作出的高置信度推断，
  没有冒充数据库直查结论，也没有写生产数据库。
- 三层隔离已上线/就绪：`/tasks` 后端只允许 `dictation-*` 材料写学习目标；隐藏控件默认禁用并在离开词书来源时
  清空；小程序 API 对没有 `dictation_book_id` 的任务隐藏 stray goal；现有小程序首页、计时入口和通用详情页也
  必须同时看到词书 ID 与合法 goal 才能进入词汇 v2。后端/API/网页部分已部署，可兼容已污染任务且不依赖先清库；
  新增小程序防线需下一次由用户上传、提审、发布后生效。
- 本轮 9 个代码/测试文件已包含在 `db49c13c26cf`：`app.py`、`api/miniprogram.py`、
  `services/vocabulary_mastery.py`、`templates/tasks.html`、两个小程序任务页和三个回归测试文件。其余
  `.tmp/`、`artifacts/`、`data/reading_study/{browse,preview}.html`、
  `data/toefl_practice/ets-practice-{2,3,4,5}/`、`docs/design/`、两份 dictation 提案文档和 `prototypes/` 均为
  本轮前已存在的用户/其他任务内容，未修改。
- 验证：`.venv/bin/python -m pytest -q` 为 `492 passed, 7 subtests passed`；定向两轮分别为
  `45 passed`、`57 passed`；全部 `tests/test_*.js` 通过；两个改动小程序 JS 的 `node --check`、Python
  `compileall` 与 `git diff --check` 通过；新回归文件 Ruff/Black 通过。对旧巨型文件执行 Ruff 安全选择仍报告
  基线已有的 `app.py:2464 ParentStudentLink` 未定义，本轮未扩大范围修理。
- GitHub CI `31611257505` 的强制 test 与旧拼写门禁通过，整体 conclusion 为 success；存量 advisory Ruff job
  仍因仓库旧问题红，不阻断。部署 `31611257508` success，23:15:45 CST 重启服务并于 23:15:47 报告
  `Deployment successful`。登录态生产页刷新后真实 DOM 已变为隐藏控件 `disabled=true`、空值、占位
  “请选择学习目标”；公网 `/listening/tests` 为 200，根路由和未登录 `/tasks` 为预期 302。
- 本机到生产 SSH 仍在密钥交换阶段被关闭，因此未独立复核生产 Git HEAD、5002 进程参数、数据库 quick-check/
  外键和当前两条任务行；部署 workflow 的受限 SSH job 已成功完成。没有主动写业务数据，也无需清理历史任务行。
  小程序尚未由 agent 上传/提审/发布；用户应从当前主工作树
  `/Users/zhouxin/Desktop/studytracker/miniprogram` 发布，不能继续使用此前打开的
  `vocabulary-review-hotfix` 工作树。发布后让学生完全退出再进入，并先复测原听力/精听任务。

## 2026-08-12 取消单词严格键盘与输入授权（后端已部署，小程序待用户发布）

- 在同一正确发布工作树
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker`、分支
  `codex/vocabulary-review-hotfix` 完成一次性改造，并在提交前整合远端新增的“学生做题记录”
  `bec2dd27`，没有覆盖该并行功能。业务提交 `51623206d270` 已原子推送到任务分支和 `main`。
- 学生端所有五条单词自由文本作答链现在统一使用微信系统原生 `<input>`：旧听写练习、强化拼写、今日复习、
  词汇小组学习和自主间隔复习。严格键盘、输入模式切换组件及对应页面策略调用已删除；新客户端统一提交
  `input_mode=native`。首答判分、服务端幂等 attempt、错词纠正性重试、错词队列和后续间隔复习均保留，
  未改变判分归一化或掌握度结算规则。
- 后端输入策略改为 native 默认；为发布滚动期兼容，旧客户端提交的 `strict`、`compatible` 仍被接受，
  `compatible` 不再检查授权。已有有效授权只会作为旧提交的可选审计关联，不影响接受/拒绝。历史
  `dictation_input_grant` 表、记录和兼容 API 均保留，没有 schema 迁移、记录删除或生产数据写入。
- 网页 `/tasks` 的“单词任务输入授权”面板（含脚本/样式）和教师小程序学生页的“单词任务实体键盘”入口均已移除。
  旧授权 API 暂留只为兼容/审计，不再有产品入口；测试覆盖未授权 compatible、撤销后 compatible、native
  和旧 strict 均能提交，以及历史授权关联的保留行为。
- 整合最新 `main` 后，全部 Node 测试、全量小程序 JS 语法与 JSON 解析、目标 Ruff、Python compile 和
  `git diff --check` 通过；项目级
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `482 passed, 7 subtests passed`。仓库长期缺失的静态音频 fixture 仍按既有约定忽略。
- `main` CI `31575728750`、任务分支 CI `31575728809`、部署 `31575728757` 均 success。生产
  `/root/apps/studytracker` 已运行 `51623206d270`，服务于 15:52:00 CST 重启后 active；回环根路由 302，
  `127.0.0.1:5002`、1 worker、gthread、6 threads、单 worker 子进程均正确。数据库 `quick_check=ok`、
  外键错误 0，部署后应用错误 0；生产只保留既有未跟踪备份/调度库，没有 tracked 脏改动。
- 微信开发者工具 CLI 已重新打开正确项目
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker/miniprogram`（CLI 返回 `open`，HTTP 服务
  `127.0.0.1:63551`），等待用户手动上传、提审和发布。本地代码与后端已就绪，但小程序包尚未由 agent 上传；
  用户发布后仍应真机覆盖 `saving` 拼写、`incline` 所在流程、错答重试和跨复习到期点恢复，未完成真机验证前
  不把客户端闭环误报为完成。

## 2026-08-12 词汇任务中途复习门禁 / 自主复习确认键热修（后端已部署，小程序待发布）

- 本轮从最新 `origin/main@79698f2b` 创建独立工作树
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker`，分支
  `codex/vocabulary-review-hotfix`；业务提交 `1df19dfb8574` 已原子推送到该分支与 `main`。桌面原工作树
  带有来源不明的修改/未跟踪文件，本轮未触碰；没有写生产数据库，也没有代替用户上传或发布小程序。
- 生产只读核验确认两名学生不是同一个表面故障：蒋雅诺任务 `3364` 的 `saving` 维度于
  13:30:37 CST 到期，13:30:40 的下一次 queue 正好被服务端返回 409，随即创建自主复习 session `1`；
  陈相予任务 `3337` 也被引到 session `2`，首题为 `incline`。两人的教师任务学习流分别仍为 active
  （flow `13` / `2`），复习 session 也仍为 active，均为 0 答；Nginx/Gunicorn 没有任何对应 answer POST，
  `vocabulary_review_attempt` 也无两人的记录。因此已确认的共同根因是 queue 每次换题都重跑到期门禁，
  会把已经开始的任务在中途打断；没有服务端拒绝答案或数据丢失。
- 截图还确认严格键盘已显示 `saving`，但确认键处于不可用外观且点击没有到达服务端。服务端日志无法判定
  是独立 Boolean 属性与显示值短暂分叉，还是请求前客户端状态卡住，不能把具体微信运行时子因说成已证实。
  热修因此采用防御式处理：确认资格直接以组件当前显示值为事实源，不再由冗余 `canConfirm` 硬拦截；
  v2 两页提交时显示“提交中…”，answer 请求 15 秒超时后恢复可重试，attempt id 仍保证重复提交幂等。
- 后端保留“开始新任务前先复习”的规则，但已有 `VocabularyLearningFlow` 的任务不再被复习到期或 active
  session 中断；首页的复习欠账和 active session 不会清除。生产两人的任务都已有 flow，部署后可直接退出
  复习页并恢复原任务，无需删 session、重置 flow 或修改学生数据。
- 定向 51 个后端/API/小程序结构测试通过；项目级
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `482 passed, 7 subtests passed`。全部 `tests/test_*.js`、三个变更 JS 的 `node --check`、目标 Ruff 和
  `git diff --check` 通过。目标 Python 文件在本轮前就全部不符合当前 Black，未为热修批量格式化存量代码。
- CI `31573492201` 与部署 `31573492198` 均 success。生产 `/root/apps/studytracker` 已运行
  `1df19dfb8574`，服务于 15:20:11 CST 重启后 active/running；5002、1 worker、gthread、6 threads、单 worker
  子进程均正确，回环根路由 302，`quick_check=ok`、外键无错误，部署后 10 分钟应用错误计数为 0。两人的
  active flow / review session 均保留，按新规则 task gate 为 0，无需数据操作即可恢复原任务。
- 微信开发者工具 CLI 已打开正确项目
  `/Users/zhouxin/.codex/worktrees/vocabulary-review-hotfix/studytracker/miniprogram`（CLI 返回 `open`，HTTP 服务
  `127.0.0.1:63551`），等待用户手动上传、提审和发布。小程序发布后还需真机验证 `saving` 类拼写确认会发出
  answer POST、`incline` 类非拼写题也可提交及 15 秒失败恢复提示；未完成真机验证前不能宣称客户端问题闭环。

## 2026-08-11 教师任务页“昨日任务 / 再次布置”（已部署并通过生产验收）

- 本轮为避免覆盖桌面主工作树的来源不明改动，从最新 `origin/main@35991ae5` 创建独立工作树
  `/Users/zhouxin/.codex/worktrees/tasks-yesterday-repeat/studytracker`，分支 `codex/tasks-yesterday-repeat`，
  基线为 `35991ae5`，业务提交/生产 HEAD 为 `ecda60e1`；最终部署状态记录提交见当前 Git 日志。
  业务改动范围为 `app.py`、`templates/tasks.html`、新增 `services/task_assignment_history.py`、
  新增 `tests/test_task_assignment_history.py` 与交接文档；本轮未带入其他工作树改动。
- `/tasks` 布置表单现在会在学生/任务来源下方、具体材料选择上方显示选中学生的昨日任务。
  卡片包含任务名、类别、状态与资源来源；词书任务使用真实 `DictationBook.title` 并显示精确
  `第 X–Y 词`。结束位未存储时用词书总词数补充展示，但再次布置仍保留原始“至全部”语义。
- 只有未完成且未提交待批改的昨日任务显示“再次布置”。按钮不会立即写数据，而是安全回填
  今日现有表单的学生、来源、材料/题库、词序/句序、学习目标、出题顺序、计划用时与备注；
  老资源已停用或不存在时拒绝部分回填。教师仍必须复核后点原有“添加”，因此本轮没有新的直接写入端点。
  动态内容用 `textContent` 生成，并增加 `aria-live`、键盘焦点样式、窄屏单列和 44px 触控目标。
- 精确验证：
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q tests/test_task_assignment_history.py tests/test_dictation_input_policy.py tests/test_task_review_permissions.py`
  为 `16 passed`（只有既有 SQLAlchemy / `datetime.utcnow` 弃用警告）；
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check services/task_assignment_history.py tests/test_task_assignment_history.py`
  为 `All checks passed!`；同两文件 `black --check` 通过；
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python -m py_compile services/task_assignment_history.py app.py` 与
  `git diff --check` 通过。此外用 Jinja 假数据渲染完整 `tasks.html`，抽取所有内联脚本后 `node --check`
  通过；Google Chrome 桌面宽度静态样例渲染已目视核对，截图为
  `/Users/zhouxin/.codex/visualizations/2026/08/11/019ff13b-61b4-7be2-a0bf-7505ec06606b/qa-yesterday-task-tall.png`。
  发布前项目级回归
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `481 passed, 7 subtests passed`；`node tests/test_dictation_spell_queue.js` 与最终 `git diff --check` 通过。
- 业务提交 `ecda60e1f9cda1e0aa30e959df29e66b9e73419d` 已原子推送到
  `origin/codex/tasks-yesterday-repeat` 与 `origin/main`。CI [31505122657](https://github.com/KB77GG/studytracker/actions/runs/31505122657)
  整体 `success`：强制轻量测试和 Node 门禁通过；存量全仓 Ruff 仍在 advisory job 报既有错误，该 job
  因 `continue-on-error` 不阻断，本轮新 service/test 的定向 Ruff 已单独通过。部署
  [31505122726](https://github.com/KB77GG/studytracker/actions/runs/31505122726) `success`，SSH 部署 job 用时 41 秒。
- 生产 `/root/apps/studytracker` 已运行 `ecda60e1f9cd`，只有既有未跟踪备份/调度库，无 tracked 脏改动。
  `studytracker.service` 于 2026-08-11 23:06:01 CST 重启后为 `active/running`；Gunicorn 仍是
  `127.0.0.1:5002`、`workers=1`、`worker_class=gthread`、`threads=6`，主进程加单 worker 子进程正常。
  本机回环 `/` 与 `/tasks` 均返回预期的未登录 `302`，部署后 `journalctl` 未见
  Traceback/ERROR/CRITICAL/OOM。
- 已在用户现有 Chrome 登录态中新建标签页验收真实生产 `/tasks`。选择“蒋雅诺”后显示
  2026-08-10 的 4 条已完成任务，两条词书分别显示 `第 31–104 词` 和 `第 1–52 词`，且无“再次布置”。
  选择测试账号后，未完成 `wl 3-1` 正确显示“进行中 / 第 1–50 词 / 再次布置”；点击后表单回填
  `material=dictation-7`、范围 `1–50` 并显示复核提示。验收未点“添加”，未创建任务或写数据库；
  原 Chrome 页中的未提交表单选择也未被刷新/覆盖。新生产验收标签已留给用户查看。
- 本轮无 schema/数据迁移，未改小程序，也无小程序上传/提审/发布。真实“无昨日任务”和
  “已停用旧资源拒绝回填”分支未在生产逐项点击，已由代码分支与定向测试覆盖。
- 桌面主工作树 `/Users/zhouxin/Desktop/studytracker` 本轮只读，仍为
  `main@fd711f1c`、明显落后 `origin/main`，且有多个已修改/未跟踪路径；本轮没有覆盖或并入这些改动。
  本任务已完成；若用户在真实日常学生上发现某类历史任务回填不全，下一位 agent 可直接从该任务 ID
  的 source/range 字段和浏览器回填值开始定向排查，不要更改生产任务数据。

## 2026-08-10 词汇答后辅助记忆卡与结果按钮比例（小程序已发布，后端待部署）

- 工作树为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，分支
  `codex/vocabulary-v2-release-20260809`，本轮基线/当前未提交前 HEAD 为 `386594064b08`。本轮在已发布热修之上新增答后反馈增强。
  用户已于 2026-08-10 晚间从正确 worktree 手动上传并发布本轮小程序；语义版本号和微信平台发布时间尚未由 agent 独立读取。
  对应代码及后端增强仍未 commit、push 或更新 `main`，生产后端仍未部署本轮增量。
- 新增共享 `vocabulary-feedback-card` 和响应归一化工具。小组学习页在提交成功后用既有平铺响应显示目标词、音节、音标、核心义、
  必要搭配、双语例句和可选用法提醒，并可重播发音；切题/刷新队列时清空旧反馈。自主复习服务只在答后响应和
  `first_attempt_id` 已存在的恢复分支返回同结构 `answer_feedback`，未答公开题面和同批其他未答项不携带该字段，避免
  `audio_to_en` / `zh_to_en` 提前泄词。此增量不需要数据库迁移。
- 用户截图中的浅绿色空块根因是严格键盘在结果态隐藏键列后仍保留组件外壳和 iPhone safe-area padding。两个词汇页现只在
  未出结果时渲染严格键盘；结果态使用独立 StudyTracker 绿色按钮。视觉初版的百分比宽度在虚拟 WXML block 下退化到
  `320rpx`，经二次对照改为稳定 `520rpx`（约页面宽度 70%），不再有空外壳，按钮上下留白正常；自主复习最后一题文案为
  “完成本批复习”。
- 回归结果：
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/python -m pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `475 passed, 7 subtests passed`；全部 `tests/test_*.js` 通过；四个变更 JS 文件 `node --check` 通过；目标 Ruff 和
  `git diff --check` 通过。微信开发者工具打开的是正确 worktree，iPhone 15 Pro Max 模拟状态同时覆盖答后卡顶部和滚动到底部的
  CTA，最终编译 `Errors: 0`；当前提示均为基础库/既有 WXSS 规则警告。设计对照记录为
  `/Users/zhouxin/.codex/worktrees/9478/studytracker/design-qa.md`，`final result: passed`；对照图保存在
  `/Users/zhouxin/.codex/visualizations/2026/08/10/studytracker-vocabulary-feedback/`。
- 当前业务改动涉及两个词汇页各自的 JS/JSON/WXML/WXSS、共享反馈组件/工具、
  `services/vocabulary_autonomous_review.py`、三个测试文件；交接与 QA 文件也为未提交修改。未触及生产数据或生产服务，生产后端仍是
  `26764e17677f`。截至 21:13 CST 的只读 Nginx 日志仍只见 `/83/` 页面引用，尚未看到新 page-frame 编号，因此“小程序已发布”目前
  以用户的微信平台操作确认为准，尚无新客户端拉包证据。未验证项为该新卡在真实登录 iPhone/Dynamic Type 下的最终密度、自主复习
  真实答题/刷新恢复，以及发布包被真机实际拉取；发音播放器本身未改且上一版真机已验收。
- 用户已明确授权提交、推送并部署后端。下一位 agent 先用 `git status --short --branch` 核对上述改动，重跑门禁后将发布分支快进
  更新到 `main` 触发部署；本轮后端字段为纯追加、无数据库迁移，旧客户端忽略，新前端在旧后端缺字段时安全隐藏。部署后核验
  生产 HEAD、CI/deploy、5002、1 worker/gthread/6 threads、错误日志和答后 `answer_feedback` 契约，再用真实学生验收普通小组学习
  答后卡及今日自主复习的答后/刷新恢复。

## 2026-08-10 词汇 v2 真机音频 / 输入 / 品牌色热修（已发布并通过真机音频验收）

- 正确发布 worktree 仍为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，分支
  `codex/vocabulary-v2-release-20260809`；热修业务提交为 `26764e17677f`。本轮开始时只有上一轮未提交的
  `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 修改；现新增词汇学习/自主复习页面、共享音频与选项工具、
  两个词汇服务及对应测试修改。业务提交已推送到发布分支和 `main` 并部署；用户已从正确 worktree 发布热修小程序，上传时
  约定版本号为 `16.0.75`。微信公众平台版本详情页受浏览器安全策略限制，agent 未绕过限制二次读取语义版本号；生产访问日志已
  独立证明真实 iPhone 拉取了新的 `/83/` 小程序包。
- 线上 `16.0.74` 真机暴露三项问题：播放按钮无声且熟悉/听音题没有可靠自动播放；听音写中文走 iOS 原生键盘、
  听音拼英文走小程序严格键盘，体验不一致；词汇 v2 正常交互误用了橙色而非 StudyTracker 品牌绿。生产访问日志此前已证明
  word-id TTS 返回 206 且有完整音频字节，故根因位于新页面的 iOS 播放生命周期：未设置
  `obeyMuteSwitch=false`，并在 `canplay` 前直接 `play()`。
- 已抽出可靠播放器：全局与实例均关闭“跟随静音键”，音频先下载/缓存，兼容 200/206，等 `onCanplay` 后播放，处理快速切题、
  重播和销毁竞态，并给按钮显示“正在加载 / 正在播放”。熟悉阶段首次进入、上一词/下一词，以及所有 audio 题切题后都会自动播放；
  手动按钮复用同一播放器。TTS 端点本来就是公开播放契约，不需要另加认证头。
- 听音→中文现统一为稳定四选一（尾组不足时按可用唯一释义降级），不再打开系统键盘；听音→英文继续使用小程序严格键盘。
  当前已冻结的任务 `3331` 由客户端从该组 familiarity 安全生成稳定选项，正确项强制保留且题序不依赖词位；新题快照由后端生成
  最多四个稳定中文选项，但仍提交选项标签并沿用 `answer_type=chinese`，所以旧 `16.0.74` 可继续手输中文，向后兼容。
  已存在的自主复习 session 会在公开响应时动态补选项，不改数据库快照或答案。普通交互色改为 `#087f77` 品牌绿和配套浅绿；
  橙色已从两个词汇页移除，红色只保留错答/错误语义。播放图标改为 CSS 三角形，避免系统 emoji 外观差异；触控项不低于 88rpx。
- 验证：`node tests/test_dictation_audio.js` 通过，覆盖静音键配置、206 下载、`canplay` 门禁、播放器销毁、正确释义不被裁掉及稳定乱序；
  六个词汇/小程序定向 pytest 文件合计 `78 passed`，包含“自主复习选择标签仍按中文正确判分”；全部 `tests/test_*.js` 通过。
  全仓 pytest 为 `474 passed, 7 subtests passed, 2 failed`，两个失败均是 worktree 长期未带
  `static/listening/ielts10_test1_s1.mp3` 导致既有 `test_static_audio_headers.py` 404，与本轮无关；同一 JSON fixture 通过。
  四个变更 JS 文件 `node --check`、`git diff --check` 通过。微信开发者工具 CLI 已打开正确 worktree，日志确认本轮文件逐项触发编译，
  IDE 底部为 0 errors / 0 warnings；未做真机声音/静音键终验。
- 生产发音抽样：任务 `3331` 当前组 8 个 word-id 音频均为有效 48 kHz 单声道 MP3；`analyst`、`assignment`、
  `audience`、`adventure`、`ankle`、`anger` 的生产文件 SHA-256 与有道词典 `type=2` 真人录音逐字节一致；词典对
  `abstract`、`advertisements` 只提供被质量门禁拒绝的低质量合成版本，因此生产按既有策略使用 Kokoro
  `af_heart / en-us / 0.88` 回退。word-id 路由先取 `audio_us`、再取 `audio_uk`，都缺失时才走上述质量门禁；
  送入发音的文本先去掉词性并由 `canonical_vocabulary_word` 取安全词形，生产默认每词只读一次。该审计不替代热修版真机听感终验。
- 发布状态：用户已明确授权 commit/push/deploy；`26764e17` 已推送到发布分支与 `main`。CI
  [31373716673](https://github.com/KB77GG/studytracker/actions/runs/31373716673) 和部署
  [31373716678](https://github.com/KB77GG/studytracker/actions/runs/31373716678) 均 success，部署前旧错词无限回插门禁通过。
  生产 `/root/apps/studytracker` 已运行 `26764e17677f`，服务于 17:15:50 CST 重启后 active/running；5002、1 worker、gthread、6 threads
  和 1 个 worker 子进程均正确。`PRAGMA quick_check=ok`、外键错误 0，根路由 302；`analyst` word-id 音频普通请求为
  `200 audio/mpeg 11757 bytes`，Range 为 `206 audio/mpeg 1024 bytes`，部署后日志应用错误为 0。本热修没有 schema 迁移或主动生产数据写入。
  生产自主复习 item 当前为 0；任务 `3331` 已冻结的 50 个 `audio_to_zh` 快照仍无 options，符合兼容设计，由热修客户端从当前组 familiarity
  补出选项，无需重建 flow 或修改任务数据。
- 用户确认热修小程序已发布。生产日志从 18:12:47 CST 起看到真实 iPhone（MicroMessenger 8.0.75）的页面资源由旧 `/82/`
  切换到新 `/83/`；截至 18:14:21 共 43 个新包请求，全部为 200、无 4xx/5xx。任务 `3331` 的 summary、detail、preflight、
  vocabulary queue、submit 及本组 8 个 word-id TTS 均连续 200；没有重新请求 familiarity 属预期，因为 flow 已在发布前越过该阶段，
  当前为 `retry`、`state_version=36`。近 30 分钟生产日志中 Traceback/ERROR/CRITICAL/OOM 为 0，服务与进程参数仍正常。
- 用户随后在真实 iPhone 确认新包发音正常，服务端无法证明的物理出声门禁已通过；本次音频热修发布闭环完成。本轮没有修改任务数据、
  数据库或生产服务。
- 真机截图同时暴露新的非阻断 UX 缺口：`错题再测` 答后反馈只显示“你的答案 / 正确答案”，没有呈现辅助记忆材料。不是资料缺失：
  learning 提交响应已有音节、音标、核心义、搭配、英例、中译和用法备注，任务 `3331` 的 50 词中前六项均为 50/50、用法备注 43/50；
  熟悉阶段也已有同组材料。最小后续方案是在**提交后**复用旧听写页的词汇反馈卡，严禁在作答前泄露；learning 仅需前端渲染，
  autonomous review 还需后端只在答后响应及已答恢复分支返回 enrichment。该增强已在后续本地工作中实现，尚未发布，见上一节。

## 2026-08-10 正确小程序 16.0.74 已发布并通过真机验收（发布事故已关闭）

- 15:55–15:57 的首个真实 v2 任务 `3331` 已正确保存为 `dictation_book_id=7`、范围 1–50、
  `vocabulary_goal=listening`；生产后端详情和 `dictation-queue` 均返回 200，新队列响应约 5.4 KiB。手机却进入旧“听写练习”页，
  显示“当日布置 0 词 + 自动复习 0 词”。访问日志证明客户端没有调用新版必经的
  `vocabulary-review/preflight`，而是直接让旧页面读取新 group queue；旧页面只识别 `res.words`，因此把新契约显示为空。
- 根因不是任务或数据库，而是小程序 `16.0.73` 上传了错误工作树。上传时微信开发者工具指向
  `/Users/zhouxin/Desktop/studytracker/miniprogram`；该主工作树仍为 `main@fd711f1c`、落后 `origin/main` 23 个提交，
  `home/index.js` 不含 `vocabularyGoal` / `vocabulary-learning` 路由。正确且已回归的前端在
  `/Users/zhouxin/.codex/worktrees/9478/studytracker/miniprogram`（发布分支业务基线 `21398163`，当前 docs HEAD 见 Git）。
- 已用微信开发者工具 CLI 将正确目录打开；解锁后确认 IDE 地址中的 `projectpath` 和资源管理器均指向正确发布工作树，
  手动重新编译为 `Errors: 0`、`Problems: 0`，4 条 warning 均为基础库/开发工具提示。正确目录定向回归：
  `tests/test_miniprogram_vocabulary_learning.py`、`tests/test_miniprogram_task_visibility.py`、
  `tests/test_vocabulary_group_learning_api.py` 合计 `20 passed`；旧错词 Node 门禁、四个关键页面 `node --check`、
  `git diff --check` 均通过。
- 用户已从确认无误的正确项目
  `/Users/zhouxin/.codex/worktrees/9478/studytracker/miniprogram` 发布 `16.0.74`，线上发布时间为
  2026-08-10 16:27:56（Asia/Shanghai）。iPhone 完全退出并重开后，线上客户端路径从错误版本 `/81/` 切换为
  `/82/`；任务 `3331` 依次调用 summary、task detail、`vocabulary-review/preflight`、`vocabulary-queue` 和
  `vocabulary-learning/familiarity`，全部返回 200。服务端 flow `id=1` 为 listening / 8 词一组，已从 familiarity 正常推进到
  `active_recall`，`state_version=8`，冻结题 100 道；`PRAGMA quick_check=ok`、服务 active、发布后应用错误为 0。
  因此发布事故已关闭，可以恢复创建新词汇任务；任务 `3331` 保留并继续使用。本次没有回滚或重新部署后端。

## 2026-08-10 词汇 v2 已正式上线（当前规范状态）

- 发布工作树为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，分支为
  `codex/vocabulary-v2-release-20260809`。业务发布 HEAD `21398163fa98a647d66cbf29be8a320a88fd60b4`
  已快进推送到 `origin/main`；最初发布的错误源版本 `16.0.73` 已由正确发布工作树构建的 `16.0.74` 于
  2026-08-10 16:27:56（Asia/Shanghai）取代。当前业务代码已 commit、已 push、已部署；本节交接更新会作为 docs-only 提交只推送到发布分支，避免再次触发
  `main` 部署，精确文档 HEAD 以 `git log -1` 为准。
- 更新 `main` 前已暂停创建新词汇任务，并对生产 `/root/apps/studytracker/app.db` 做 SQLite 在线备份：
  `/root/apps/studytracker/app.db.bak-20260810-vocabulary-v2`，大小 `64,397,312` bytes，SHA-256
  `dd5c1ec42c028e3913d54519a9a76aed1e11190b834739b4c69ebab63b6a2854`；备份
  `PRAGMA quick_check=ok`，含 194 本词书、3,190 个任务、最大任务 ID 3326。备份为生产机本地文件，未同步到 Git，
  不得把它加入仓库。
- GitHub `main` CI [31351428148](https://github.com/KB77GG/studytracker/actions/runs/31351428148) 整体 success：
  强制 test 和旧错词无限回插 Node 门禁通过；lint 仍因仓库存量 Ruff 问题失败但为 advisory。部署
  [31351428153](https://github.com/KB77GG/studytracker/actions/runs/31351428153) success，部署前同一旧错词门禁通过；
  生产 `/root/apps/studytracker` HEAD 为 `21398163fa98`，`studytracker.service` 于 11:02:42 重启并保持 active。
- 生产迁移核验：`PRAGMA quick_check=ok`、`pragma_foreign_key_check` 为 0；历史任务仍为 3,190 条且
  `vocabulary_goal IS NOT NULL` 为 0，没有把旧任务误升级。10 张词汇 v2 表均已创建且初始业务行数为 0。
  词书目标共回填 188 本：`reading=127`、`listening=39`、`comprehensive=21`、`writing=1`；课程体系为
  `IELTS=38`、`TOEFL=129`、`general=21`；ID 174 的目标和课程体系均保持 NULL。生产 gunicorn 仍为
  `127.0.0.1:5002`、`workers=1`、`worker_class=gthread`、`threads=6`。
- 生产 HTTP 与真机冒烟：`/` 返回预期登录重定向 302；未带令牌的新 summary 路由返回预期 `401 missing_token`。
  服务重启后真实 Android 学生继续提交 legacy 任务成功；正确小程序 `16.0.74` 发布后，真实 iPhone 学生又用任务 `3331`
  完成 summary → preflight → vocabulary queue → familiarity 的新版链路并进入 active recall，相关请求全部 200，未见迁移或应用错误。
  创建新词汇任务的暂停已解除；后续继续观察 context 阶段、任务结算与次日自主复习。
- Codex 已将 active 线程提醒 `d-30`（名称“背单词旧版退场门禁”）改以正确版本为起点：2026-09-09 16:27:56
  做 D+30 旧入口检查，2026-10-09 16:27:56 做 D+60 旧兼容检查。D+30 仅在新版覆盖率达到 95% 且连续 7 天无未完成 legacy 任务时规划移除 UI
  旧入口；D+60 还要求 D+30 已完成、无活跃 legacy 任务且无旧客户端依赖。提醒不会自动删除历史成绩或未经回归直接发布。
- 下一位 agent 的直接动作：无需再次部署本次代码；先检查实际 Git/生产状态。跟踪首个新 v2 任务的学习链、context 题与次日
  自主复习数据；到 D+30/D+60 由提醒按真实生产指标决定是否退场旧入口。若需回滚业务代码，先保留当前数据库及上述上线前备份，
  不要删除新表或历史记录。

## 2026-08-09 词汇 v2 正式发布分支（历史发布准备记录）

- 正式发布工作树为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，分支
  `codex/vocabulary-v2-release-20260809` 已将完整实现重放到最新 `origin/main@67927544888e`；两份交接文档冲突已人工
  合并，保留主线 TOEFL 已部署事实和词汇 v2 全部事实。重放后的业务提交为 `ba8b214d`，本节写入后会 amend，精确 HEAD
  以 `git log -1` 为准。
- 重放后完整发布回归：全部 `tests/*.js` 通过；
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `472 passed, 7 subtests passed`，只有既有 SQLAlchemy/UTC 弃用警告；旧强化拼写 50 词门禁包含在 Node 全量中。
  微信开发者工具仍为 0 errors / 0 code problems。模拟器登录态失效，真实接口/真机仍必须在发布链路中完成。
- 发布分支已推送为 `ba51085a68726a0a7674f557ef914949af3b8619`；CI
  [31318885765](https://github.com/KB77GG/studytracker/actions/runs/31318885765) 成功，强制 test job（含旧错词 Node 门禁）通过；
  lint job 仍因仓库存量问题失败但按工作流为 advisory，整体结论为 success。不得先更新 `main`。后续顺序保持：
  用户在微信开发者工具上传，并在公众平台提审/发布、确认线上可获取 →
  暂停创建新词汇任务 → 备份生产库 → 更新 main 触发后端部署 → 核验迁移/映射/quick-check/5002/进程 → 真实登录学生与真机
  冒烟 → 恢复任务创建。用户已明确由本人处理小程序上传/提审/发布；完成后需告知实际版本和发布时间。
  D+30/D+60 提醒以实际小程序发布日期创建。

## 2026-08-09 旧强化拼写错词无限回插（已修复，发布门禁通过）

- 学生反馈“错一个词后，该词会持续与新词组合出现”。代码核对与 50 词队列复现确认该问题真实存在于旧版
  `miniprogram/pages/student/dictation/spell/index.js`：每次答错都会调用 `reinsertCurrentWord()`，按
  `REINSERT_GAP=3` 把当前词再次插回队列；没有每词重试次数上限，揭示答案也不会把该词标记完成。
- 50 词模拟中，若首词 `n` 始终答错、其余 49 词均答对，`n` 会先夹在新词之间出现 17 次；到第 66 次作答后
  队列只剩 `n`，之后可无限循环。因此并非固定“打 50 遍”，而是没有有限上限。
- 词汇 v2 小组状态机不存在同一问题：首答错题只在组末生成一次纠错重试，重试仍错会完成本组并记入
  `needs_review`。定向执行
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q tests/test_vocabulary_group_learning.py -k "wrong_mastery_encounter_requires_one_retry or retry_wrong_can_finish"`
  得到 `2 passed, 14 deselected`。但历史 `vocabulary_goal=NULL` 任务仍明确保留旧入口，所以仅部署 v2 不会消除
  现有学生遇到的循环。
- 已把旧强化拼写改为与 v2 一致的有限策略：主轮错词只追加到队尾一次；纠错轮仍错时把该词计为本轮完成并依赖首答时
  已建立的后续复习安排，不再回插。纠错项有显式页面标签；恢复到已有错误首答时会复用该首答，不会把纠错答案误当作新首答。
  首答成绩和教师统计保持不被纠错覆盖。
- 新增纯队列模块 `miniprogram/utils/dictation-spell-queue.js` 与 50 词发布门禁
  `tests/test_dictation_spell_queue.js`：持续答错的 `n` 只出现主轮、纠错轮各一次，50 个词共 51 次作答即可有限完成；重复点击
  重新拼写不会追加多个纠错副本，多错词按首错顺序进入纠错，纠错仍错不再排队。门禁已接入 `.github/workflows/ci.yml`，也在
  `.github/workflows/deploy.yml` 的 SSH 部署前执行，未来回归会直接阻止生产部署。
- 验证：相关定向 pytest 为 `17 passed, 26 deselected`；全部 `tests/*.js` 通过；零 deselect Python 回归命令
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q --ignore=tests/test_static_audio_headers.py` 为
  `458 passed, 7 subtests passed`；目标 Ruff、Node syntax 与 `git diff --check` 通过。微信开发者工具热重载后为 0 errors、
  0 code problems；模拟器登录态失效，真实词书请求返回 401，故尚未完成真实登录学生/真机端到端。
- 发布阻断已经解除，可以恢复既定“小程序先、后端后”流程；但本节更新时仍未 commit、push、写生产数据库、部署后端或
  上传/提审/发布小程序。真实登录学生与真机冒烟仍是发布过程门禁。

## 2026-08-09 登录页顶部比例修正（功能工作树，本地未提交）

- 用户在主工作树的小程序预览中指出登录卡片顶部“返回 / 账号登录”比例失衡。本轮只在词汇发布候选工作树
  `/Users/zhouxin/.codex/worktrees/9478/studytracker` 增量修改：`miniprogram/pages/index/index.wxml`、
  `miniprogram/pages/index/index.wxss`、`tests/test_miniprogram_guest_access.py` 以及本交接文档/工作日志；主工作树
  `/Users/zhouxin/Desktop/studytracker` 的既有脏改动没有被覆盖或改写。
- 第一版三列居中方案在整窗缩略图里被误判为通过，但用户提供的局部截图明确显示小程序原生按钮仍被拉宽，并把
  “账号登录”挤到只剩“登录”；该方案已撤回，交接不得继续把它写成正确结果。最终实现恢复为左右结构：返回使用原生
  `size="mini"`，同时用 `width/min-width/max-width/flex-basis=132rpx` 强约束，触控高度为 `80rpx`；右侧“账号登录”
  使用不换行纯文本标签。既有品牌色、卡片、主登录按钮和授权逻辑保持不变。
- 微信开发者工具 Stable 2.01.2510290 已切换到上述功能工作树，iPhone 15 Pro Max（430×932）同状态对照通过：
  用户局部截图与修正版完整截图已放在同一比较输入中核对，返回现为左侧紧凑按钮，“账号登录”在右侧完整显示且没有重叠；
  编译为 0 errors、0 code problems，3 条为工具/基础库提示。辅助功能树仍把“返回”识别为按钮、“账号登录”识别为文本；
  实际点击返回可回到欢迎页，再次进入登录页正常。审查截图暂存于 `/tmp/studytracker-login-auth-audit-2/`。
- 验证命令与结果：
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q tests/test_miniprogram_guest_access.py`
  为 `5 passed`；
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q --ignore=tests/test_static_audio_headers.py`
  为 `457 passed, 7 subtests passed`；
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/ruff check tests/test_miniprogram_guest_access.py` 与
  `git diff --check` 均通过。未做真机 VoiceOver/读屏专项验收。
- 当前功能工作树仍为 detached HEAD `e1f1b3fafecf68cb065d29e0c76e67d30758fa8e`，共有 33 个 tracked 改动条目、
  13 个 untracked 路径（包含此前整套词汇 v2 工作）；全部仅本机可见，未 commit、push、写生产数据库、部署后端、
  上传/提审/发布小程序。下一位 agent 可从此工作树继续正式发布准备，不要误从当前主工作树上传小程序。

## 2026-08-09 词汇 v2 发布就绪审查（错词循环门禁已补齐）

- 结论：本地实现与自动化发布门禁已通过，微信开发者工具编译及关键模拟器交互也已通过，可以进入“整理发布分支 →
  提交/推送 → 小程序先发 → 后端后发”的正式发布流程；当前仍不是已提交或已上线状态。本轮修改了两个测试缺陷和交接文档，
  没有 commit、push、写生产数据库、部署后端或上传/提审/发布小程序。上方旧强化拼写错词门禁已补齐且完整回归通过。
- 词汇功能工作树为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，仍是 detached HEAD
  `e1f1b3fafecf68cb065d29e0c76e67d30758fa8e`；核对的 `origin/main` 为
  `67927544888eff91e3aadfa505d73377c13ada4f`，功能基线落后 7 个提交。当前共有 30 个 tracked 改动条目和 13 个
  untracked 路径；本轮只增量修改了本来已属词汇实现的词汇 context 服务、学习/复习页、对应测试以及两份交接文档，
  没有覆盖其他来源改动。
- 两个测试缺陷已修正：HTTP 测试现在把固定复习时钟同时注入 preflight 与 group queue；稳定排序测试把相邻 pair 改为
  等长的 `zip(seq[:-1], seq[1:], strict=True)`。功能工作树运行
  `PYTHONPATH=. /Users/zhouxin/Desktop/studytracker/.venv/bin/pytest -q --ignore=tests/test_static_audio_headers.py`
  得到 `456 passed, 7 subtests passed`；最新 `origin/main` 临时集成副本运行同一命令得到
  `470 passed, 7 subtests passed`，没有 deselect。唯一 ignore 的 `test_static_audio_headers.py` 依赖仓库长期缺失的两个静态音频
  fixture；两个变更测试文件 Ruff 为 `All checks passed`。此前 6 个 Node 测试文件共 11 项、词汇模块 Ruff、Python 编译/
  3.10 grammar、JS/JSON 和迁移幂等验证仍有效。
- 最新 `main` 临时 worktree 中，业务 tracked diff 通过三方应用，untracked 词汇文件也完整复制；只有
  `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 因主线同时更新而产生文档冲突，正式发布分支需人工保留双方最新事实。
  临时集成 worktree 仅用于验证，收尾时删除，不是可发布分支。
- context 填空中文辅助已补齐：例句有 `example_zh` 时题面明确显示“句子翻译”；缺少配套句译但有已审核中文词义时，
  显示“目标词义”，不会把词义冒充整句翻译；搭配补词同样显示“目标词义”。连中文词义都缺失的资料失败关闭，不再生成下方
  空白的填空题。学习页和今日复习页使用同一契约及视觉区块，新增服务端/页面结构测试覆盖标签和值。
- 分组大小按目标固定为 reading/listening/writing/comprehensive=`10/8/8/6`，只有综合掌握是 6 词一组。熟悉卡按老师选定的
  词书顺序（任务选择 random 时按服务端稳定随机顺序）浏览；主动提取、语境辨析、语境产出分别用 phase-specific seed 稳定乱序，
  与熟悉顺序及相邻阶段解耦，并尽量避免同一 sense 在阶段边界连续出现。稳定性只用于刷新/换设备恢复同一题序，不代表沿用词位。
- 教师真实 `/tasks` POST 冒烟通过：ID188 未显式选择时采用 `writing`，显式 override 可保存 `reading`，共创建 2 个任务，
  同时验证 PlanItem shadow 与 material mode。真实文件 SQLite 并发/CAS 冒烟连续 10 轮通过：每轮两个独立 session/线程竞争
  同一道首题，结果为 10 次成功、10 次预期冲突、0 重复首答，`state_version` 每轮只推进一次。两项均使用临时数据库，未写生产。
- 用户登录后，微信开发者工具 Stable 2.01.2510290 已用官方 CLI 打开功能 worktree；补齐中文辅助区后再次编译仍为
  0 errors、0 code problems；
  仅有热重载、SharedArrayBuffer、`getSystemInfo` 与灰度基础库等工具/基础库警告。模拟器已检查熟悉、中文主动提取、严格键盘输入、
  context 四选一、今日自主复习、错答反馈和下一题；iPhone 5（320×568）错题页无横向溢出或按钮遮挡。由于生产后端尚未部署，
  新接口返回 404 属预期；本轮用页面状态 mock 做 UI/交互验收，尚未做真实后端端到端、真机、上传或提审。
- 发布顺序必须固定为：① 在最新 `origin/main` 上创建 `codex/` 发布分支并人工合并两份交接文档；② 完整回归；③ **先上传、
  提审并发布新版小程序，确认线上已可获取新版本**；④ 在后端切换完成前暂停老师创建新的映射词书任务；⑤ 备份生产
  `app.db`，再部署后端并立即核验迁移 schema/映射计数、`PRAGMA quick_check`、5002 与进程参数；⑥ 做登录学生真实接口/
  真机冒烟后解除任务创建暂停。原因：新版小程序连接旧后端时，summary 404 会降级为 0 且旧任务继续 legacy 流程；反向顺序下，
  尚未更新的旧客户端会拿到带 `vocabulary_goal` 的 v2 任务，却不能理解 preflight/强制复习 409。
- 生产只读状态仍为“未部署”：HEAD `67927544888e`、服务 active、Python 3.10.12、约 15G 空间，数据库
  `quick_check=ok`、194 本/3,174 任务且无词汇 v2 schema；gunicorn 为 127.0.0.1:5002、1 worker、gthread、6 threads。
  `/usr/local/sbin/deploy-studytracker` 不备份数据库且不显式核验词汇迁移，不能直接裸跑；迁移由启动链间接触发且异常可能只记日志。
- 下一位 agent 可直接执行：获得用户明确授权后，在最新 main 建正式 `codex/` 发布分支，合入功能改动并解决两份文档冲突，
  重跑上述零 deselect 回归；随后严格按“小程序先、后端后”的顺序发布。真实后端/真机 E2E、生产库备份与迁移验收仍是发布操作中的
  必做门禁；完成前不得写成“已上线”。

## 2026-08-08 词汇 v2 小组学习链（本地未提交）

- 工作树仍为 `/Users/zhouxin/.codex/worktrees/9478/studytracker`，detached HEAD `e1f1b3fa`；本轮未
  commit、push、部署、写生产数据库或上传小程序。已有未提交改动均保留并在其上增量修改。
- opt-in `vocabulary_goal` 任务已接入服务端固定分组与 A–E 可恢复状态机：熟悉、稳定主动提取、语境辨析、
  语境产出、错题纠正重试；reading/listening/writing/comprehensive 分组大小分别为 10/8/8/6，最后组取余数。
  legacy `vocabulary_goal=NULL` 仍走原链路。新小程序专页显示组号/阶段，旧 practice/spell v2 入口在门禁后跳转。
- 服务端保存组边界、题目快照、queue token、attempt id、CAS `state_version` 和首答/重试字段；熟悉不改 mastery，
  同一 sense×dimension 遭遇最多结算一次，context 产出优先、缺失时显式 degraded choice 降级。错题至少重试一次，
  重试不改首答/教师分母/mastery；重试仍错计入 needs_review 但不阻塞完成。跨日变更继续执行自主复习 preflight。
- 稳定洗牌使用剩余计数优先和 hash tie-break，承接熟悉末词及正式阶段末词边界；存在可行排列时不会相邻出现同一 sense；
  listening 目标不会生成 context 题。已有 schema 会为中间版本补齐 `state_version` 等字段，SQLite 锁冲突归一为可重试 409。
- 验证：group+HTTP 20 项已通过；词汇/听写/小程序相关 Python 128 项、Node 测试脚本全量通过，未出现 skipped。
  全仓 Python 共 427 项，仅 2 个既有静态音频 fixture 缺失用例仍因 404 失败；本轮相关 128 项全部为绿。目标文件
  Ruff、`py_compile`、Python 3.10 grammar parse（19 个变更 Python 文件）、JSON/WXML 结构和 `git diff --check` 通过，Node 页面
  `--check` 通过。
- 在 61MB 生产只读副本的再副本上完成新增小组表迁移演练：二次迁移 SHA-256 不变，`PRAGMA quick_check=ok`，
  `state_version` 存在。随后用真实 ID188 写作词书初始化 922 词任务，得到固定 8 词/组、116 组、尾组 2 词、
  2,131 道冻结题；队列未出现答案字段，首次全书快照在本机耗时约 5.66 秒。原副本和生产数据库均未写入，临时
  验收副本已移入系统废纸篓。
- 未验证：当前机器没有独立 Python 3.10.12（grammar 用 Python 3.13 的 `feature_version=(3,10)` 检查）；未做真实文件
  SQLite 双会话/多线程压力测试、微信开发者工具/真机窄屏视觉验收或生产接口演练。WXML 结构检查对小程序专用属性做了
  XML 兼容化后解析，仍应在开发者工具中做最终编译检查。

## 使用规则

1. 开工先完整阅读根目录 `AGENTS.md`、`CLAUDE.md`、本文件和 `docs/WORKLOG.md`。
2. 随后运行 `git status --short --branch` 与 `git log -5 --oneline`。如果实际 Git 状态与本文不一致，以 Git 和可复现验证结果为准，并更新本文。
3. 不覆盖或删除来源不明的本地改动；先确认它们是否属于用户或另一项任务。
4. 每个项目任务收尾都做交接审计；有任何持久化事实变化时，更新“当前基线、近期完成、验证状态、发布状态、待办与下一步”，并在 `docs/WORKLOG.md` 顶部追加简短记录。
5. 不在本文记录密码、令牌、Cookie、服务器密钥或学生隐私。
6. 交接必须区分各 worktree 的绝对路径、分支/HEAD、既有与本轮脏文件，并区分本机未提交、已 commit、已 push、后端已部署及小程序已上传/提审/发布。
7. 未获用户明确授权时，不得为了完成交接自行 commit、push、部署、写生产库或发布；只更新本地文档并明确其同步范围。
8. 最终回复必须说明交接文档是否更新、位于哪里，以及下一账号或下一台电脑能否直接取得本轮内容。

## 2026-08-08 跨账号交接机制固化（本地未提交）

- 本机全局 `/Users/zhouxin/.codex/AGENTS.md` 已加入强制收尾交接审计；仓库根 `AGENTS.md`、
  `CLAUDE.md`、本文件和 `docs/WORKLOG.md` 也同步写明账号无关的事实源、交接字段和授权边界。
- 截至本次审计，主工作树 `/Users/zhouxin/Desktop/studytracker` 为 `main` / `fd711f1c`，落后
  `origin/main` 21 个提交，且在本轮开始前已有多项未提交和未跟踪工作；本轮没有覆盖这些业务改动。
- 词汇功能工作树 `/Users/zhouxin/.codex/worktrees/9478/studytracker` 仍为 detached HEAD
  `e1f1b3fa`，四维词汇、自主复习和小组学习链的本地未提交实现保持不变，其详细验证与待办见本文件
  对应章节。
- 本轮只固化交接规则和日志，没有改业务代码、生产数据库或外部系统，也没有 commit、push、后端部署、
  小程序上传/提审/发布。同一 macOS 用户下切换 Codex 账号可立即读取；另一台电脑暂时无法取得本轮文档改动。
- 规则验证：本机不存在会遮蔽全局规则的 `AGENTS.override.md`；全局与项目 `AGENTS.md` 合计不足 7 KiB，
  低于默认 32 KiB 指令上限；两个工作树的四份目标文档均通过 `git diff --check`。本轮是纯文档改动，未重复运行业务测试。

## 2026-08-08 四维词汇掌握与 context_use v1（独立工作树，未提交/未发布）

- 工作树：`/Users/zhouxin/.codex/worktrees/9478/studytracker`，detached HEAD 基线
  `e1f1b3fa`；全部改动仍为本地未提交状态，没有 commit、push、后端部署或小程序上传。
- 新任务按 `reading / writing / listening / comprehensive` 目标进入四维状态；历史
  `vocabulary_goal=NULL` 任务继续走旧听写/错词链路。四维独立 stage/due，间隔为
  1/3/7/14/30/60 天，跨过 30 天后仍以 60 天维护；提前答对不推进，答错次日重置。
- 新增保守 sense 归并、同日到期领取、严格首答幂等与结算、按词条 ID 的音频/TTS、老师目标选择、
  小程序逐题模式，以及 context_use 四类确定性题目。题面和服务端答案分栏固化；choice 固定 4 个
  真实候选框架，fill 会遮蔽全部批准变体；缺素材时失败关闭，不调用模型临时生成或判分。
- 词书空值回填：2–39 listening/IELTS；40–165 reading/TOEFL；166–173、175–187
  comprehensive/general；188 writing/TOEFL；192 listening/TOEFL；194 reading/TOEFL。
- 生产只读副本验证：原库 `quick_check=ok`，194 本/18,410 词条/3,157 任务；迁移首跑创建
  四张 v2 表与旧表索引，二次运行文件 hash 不变。历史任务非空 goal 为 0；回填 listening 39、
  reading 127、comprehensive 21、writing 1、未映射 6，ID174 保持空；partial unique 首答约束存在。
- 真实资料审计覆盖 188 本映射词书/16,181 词条：15,979 条有安全 target 且至少一种 context 题；
  `example_fill/collocation_fill/meaning_choice/collocation_choice` 可生成数依次为
  13,470/13,879/15,975/12,280。所有 choice 均为 4 个唯一选项且唯一答案 ID，fill 目标残留为 0。
  ID188 为 727/922，195 条脏数据继续隔离；另有 ID194 的 6 条未批准斜杠表达和 ID35 的
  `0.75 m` 失败关闭。
- “今日复习”现为独立 session/claim/answer/settle/continue 闭环，最多 20 题，跨词书按错误优先、
  逾期程度和到期时间稳定排序；30/60 天从同一队列消费。新版任务入口及 queue API 的服务端
  preflight 会拦 active session；当日完整 settlement 形成 student+review_date clearance，
  当天第二个新版任务不重复强制，但剩余 due 仍显示在今日复习。`reviewDone=1` 仅 UX 防循环，
  不是放行凭证。生产数据库、部署、commit/push 和小程序上传均未执行。
- 主审补掉了首版未覆盖的边界：客户端 `limit=1` 不能缩小强制批次；首答立即、且只一次更新维度
  状态，答错的 +24h 从真实答题时刻计算；真实错词优先级与首次解锁的 stage 0 分开；听力书的
  meaning recall 保持“听音→中文”；首次作答有数据库唯一索引，结算用 active→settling 原子状态
  抢占并要求 queue token。跨午夜会以完成日形成 clearance，全部答完但尚未结算的 active session
  仍会显示在首页。
- 小程序自主复习页复用严格英文键盘，支持现库实际存在的数字词和 `fiancé`，不会用原生输入冒充
  strict；补齐 audio→中文、context target/翻译展示、从首个未答项恢复、全答后自动结算，以及
  多标签页按当前页面来源返回任务。preflight 与 queue 之间若发生竞态，queue 的 409 也会正确回到
  自主复习页，不会只显示“网络错误”。
- 在生产只读库副本的再副本上重新验证自主复习迁移：四张新表与首答 partial unique 索引存在，
  二次执行 SHA-256 不变，`PRAGMA quick_check=ok`，四表历史行数均为 0；生产原库未访问写路径。
- 当前最终验证：四维/自主复习 Python 41 项、legacy/dictation/小程序结构 Python 66 项，共
  107 项通过；3 个 Node 脚本通过（输入策略 6 个子测试）；`py_compile`、Python 3.10 grammar
  parse、相关 Ruff、JS 语法、JSON 与 `git diff --check` 通过。当前机器仍无独立 Python 3.10.12
  运行时；尚未做微信真机、生产接口、教师网页完整 POST 或并发压力测试。

## 2026-08-08 TOEFL v2 正式考试流程与倒计时对齐（已部署）

- 开发 worktree `/Users/zhouxin/.codex/worktrees/fe6e/studytracker`，分支
  `codex/toefl-mock-review`；实现提交 `10c805f6`、听力状态串行修复 `02cd395e` 已推送任务分支与 `main`。
- 新 attempt 固定按 Reading → Listening → Writing → Speaking 推进；旧 attempt 通过
  `flowVersion` 缺省兼容原 R/L/S/W 顺序，避免进行中的学生被换序。
- 每个 Module / 写作任务先显示说明页，说明与 Speaking 麦克风检查不计时；点击开始后服务端才启动
  权威时钟，运行中不能暂停。Reading 使用 18/9 分钟（OG 保留来源可核对的 20/9），Listening 使用
  18/9，Writing 使用 6/7/10，Speaking 使用 3/5。
- 到时后封闭当前整个阶段，不再逐题快速跳转；Listening 不能回退，音频自动连续播放一次，不显示原生
  暂停/拖动/倍速控件，音频结束后才显示题目；Speaking 在进入本科前检查麦克风。
- 浏览器已验证四科顺序、说明页不计时、开始后倒计时、Reading M1→M2、Listening 门禁、Writing
  6→7 分钟切换、Speaking 开始前麦克风门禁。生产浏览器进一步验证正式 OGG 自动播放、播放中隐藏题目、
  播放结束后自动显示题目且短对话不泄露文字原句；顶部状态为“音频播放完毕”，无并发保存假警报。
- 定向 TOEFL 测试 73 passed；Node response queue 2 passed；变更文件 Ruff、JS syntax、diff check
  通过。全量 pytest 402 passed、2 failed，仍是既有缺失
  `static/listening/ielts10_test1_s1.mp3` 导致的静态音频 404。
- 最终 CI [31261278421](https://github.com/KB77GG/studytracker/actions/runs/31261278421)、任务分支 CI
  [31261069712](https://github.com/KB77GG/studytracker/actions/runs/31261069712) 与部署
  [31261278408](https://github.com/KB77GG/studytracker/actions/runs/31261278408) 均成功。生产业务代码包含
  `02cd395e`，服务 active，5002 保持 1 worker / gthread / 6 threads，近五分钟无服务错误；六套官方
  definition 均为 R/L/W/S，P1–P5 计时 18/9、18/9、6/7/10、3/5，OG Reading 保留 20/9；正式听力
  OGG Range 返回 206。本次无数据库迁移。

## 2026-08-08 TOEFL v2 批改、复盘与 2026 评分边界（已部署）

- 实现提交 `0dd91fd2`、评分收紧 `3c51e96d`、迁移状态保护 `e27092eb` 已推送
  `codex/toefl-mock-review` 与 `main`。开发 worktree 为
  `/Users/zhouxin/.codex/worktrees/fe6e/studytracker`。
- 教师口语 Listen and Repeat / Take an Interview、写作 Write an Email / Write for an Academic Discussion 现固定为 ETS task-level 0–5 整数；服务端拒绝 4.5、6 和自定义满分，旧 `score_max` 列保留但服务端固定为 5。
- 新增 `services/toefl_rubrics.py` 的简洁中文锚点/关注项和 `rubric_code` / `rubric_version` 审计字段；SQLite 迁移幂等回填已知 rubric，未知 manual task 仍为 pending 且 rubric 为空。
- `/report` 保留旧 `objective.correct/auto_total/answered/accuracy`，新增 `practice_breakdown.by_subject`，按 definition/answer key 实际可判题数分开 Reading/Listening；OG 覆盖 R=50/L=47，P1 覆盖 R=40/L=34。Writing/20、Speaking/55 仅在人工评分齐全后显示，绝不生成 1–6 band。
- 学生完成页、历史摘要、复盘页已明确本站练习统计与 ETS 官方成绩的边界；教师页显示四类 2026 rubric 的短中文量表与审计标识。录音私有存储、Range、权限、发布/重开、乐观锁和旧字段兼容链路保持不变。
- 最终验证：全部 `tests/test_toefl*.py` 共 70 passed；变更文件 Ruff、JS syntax、Node 14 项、
  `git diff --check` 通过。全量 pytest 为 398 passed、2 failed，仍只是缺失既有
  `static/listening/ielts10_test1_s1.mp3` 导致的 404。生产库副本迁移连续两次通过；真实生产库已先备份为
  `app.db.bak-20260808-toefl-review-v1`（完整性 `ok`），再新增 6 个 attempt 字段与 8 个 response
  字段，迁移后完整性 `ok`，没有历史 response 需要回填。
- CI [31252331389](https://github.com/KB77GG/studytracker/actions/runs/31252331389)、任务分支 CI
  [31252329005](https://github.com/KB77GG/studytracker/actions/runs/31252329005) 与部署
  [31252331391](https://github.com/KB77GG/studytracker/actions/runs/31252331391) 均成功。生产业务代码包含
  `e27092eb`，服务 active，5002 保持 1 worker / gthread / 6 threads，近十分钟无应用错误。
  公网 `/toefl/mock` 和 OG 开考页均为 200；真实浏览器显示 9 套 / 965 题、OG 120 题、四科选择和麦克风门禁正常，控制台无 error/warn。生产尚无已交卷新版 attempt，因此未用真实学生数据执行“老师发布 → 学生查看”冒烟；该闭环已由本地权限/发布测试覆盖。

## 2026-08-07 TOEFL v2 教师批改与学生错题复盘（实现基线，已随上节部署）

- 本节记录部署前的实现基线；最终提交、测试、迁移和发布状态以上一节为准。
- 已新增新版 attempt/response 的 review 状态、版本、评分、反馈、reviewer 和发布时间字段；新增
  `scripts/migrate_toefl_mock_review.py`，使用外部环境运行：
  `/Users/zhouxin/Desktop/studytracker/.venv/bin/python scripts/migrate_toefl_mock_review.py --database /path/to/app.db`。
  脚本只做显式 SQLite `ALTER TABLE`/索引/状态回填，重复执行幂等；生产执行前应先备份 SQLite。
- 已新增独立 `services/toefl_mock_review.py` 与 TOEFL 蓝图内的教师列表/详情、草稿保存、乐观锁、发布/重新开放、
  学生历史/逐题复盘和受保护录音流；新版录音改存公共 `/uploads` 之外的 `private_uploads/toefl_mock/`，
  只保留内部相对 token，播放支持 Range、`private/no-store`，并校验 attempt 归属、真实路径边界、后缀/MIME 和大小。
  运维与保留策略见 `docs/TOEFL_MOCK_REVIEW_RUNBOOK.md`。
- 本地定向结果：`tests/test_toefl_mock_v2.py` 及新迁移/闭环用例通过；当前共 29 项定向通过（含原有 24 项回归）。
  全量 pytest 为 `393 passed, 2 failed`；2 个失败均是既有 `tests/test_static_audio_headers.py` 依赖缺失的
  `static/listening/ielts10_test1_s1.mp3` 返回 404，未修改该静态链路。本次未执行生产迁移、部署或浏览器真实账号 QA。
- 本次本地变更路径：`.gitignore`、`config.py`、`api/toefl_mock.py`、`models.py`、`services/toefl_mock_review.py`、
  `scripts/migrate_toefl_mock_review.py`、`templates/toefl/{attempt_history,teacher_attempts,review_detail}.html`、
  `static/css/toefl_mock.css`、`static/js/toefl_mock.js`、`templates/toefl/mock_index.html`、
  `docs/TOEFL_MOCK_REVIEW_RUNBOOK.md`，以及相关测试文件。

## 2026-08-07 ETS Official Practice / OG 六套 v2（已部署）

- 新增 `ets-practice-1` 至 `ets-practice-5` 与 `ets-og-chapter-6` 六套完整四科题包：
  P1–P5 各 97 题，OG 120 题，合计 605 个原子题、0 blocked；Reading、Listening、Writing、
  Speaking 均来自本地官方 PDF/答案/媒体，公开内容和私有答案继续分离。
- 新增确定性导入流水线 `scripts/build_toefl_official_v2.py` 及官方媒体/三科解析模块；支持
  P1–P5 与 OG 的不同版式、OG 无下划线填词、Build a Sentence 多词块与干扰项、OG 口语
  8/10/12 秒源计时。v2 runtime 兼容每个 Listening group 独立原音频，旧三套整段音频行为不变。
- 六套严格 `--require-release-ready` 全部通过；210 个新媒体文件（约 64.5 MB）本地逐项核对
  SHA-256/大小，并已先同步到生产 `static/toefl/v2/ets-*`。rsync checksum dry-run 无文件差异，
  抽查 OGG/MP3/MP4 的 5002 Range 请求均返回 206。
- 本地验证：TOEFL 定向 39 passed；全仓排除既有缺失静态音频 fixture 后 384 passed、7 subtests；
  完整运行仅有同一基线的 2 个 `tests/test_static_audio_headers.py` 404 失败。Ruff、JS syntax、
  Node response queue、`git diff --check` 均通过。
- 实现提交 `0ab9a0a6` 已推送任务分支和 `main`；CI
  [31184914430](https://github.com/KB77GG/studytracker/actions/runs/31184914430) 与部署
  [31184914554](https://github.com/KB77GG/studytracker/actions/runs/31184914554) 均成功。生产 HEAD
  为 `0ab9a0a6`、服务 active，5002 保持 `workers=1 / gthread / threads=6`。
- 生产验收：公网 `/toefl/mock` 为 200，真实浏览器显示 9 套 / 965 题、九张卡均为
  `published / 正式门禁：通过`；P1 开题页显示 97 题 / 9 phase / 四科选择 / 麦克风门禁，
  控制台无 error/warn。六个 definition 均为 200、release ready，题量与听力 group 数为
  `97×5 + 120` 和 `23×5 + 29`，每套 Speaking 都是 11 题。

## 2026-08-03 刷题页姓名绑定可查看模考历史（已部署）

- 修复 `/practice` 已通过姓名绑定、今日任务正常显示，但 `/api/practice/mock-exams` 仍返回
  `401 not_verified` 并把“我的模考”整块隐藏的问题。根因是模考复盘只接受正式账号 profile 绑定或
  当前单场 token，没有复用刷题页已有的 `practice_student_name` 轻量身份。
- 现在无需学生密码：匿名姓名绑定可查看唯一 active `StudentProfile` 下的全部模考；已登录但尚未直绑
  profile 的学生也可通过显式“切换账号 → 输入姓名”使用同一规则。正式账号直绑仍优先，教师/管理员
  不会走姓名绑定；同名的多个 active profile 一律拒绝猜测，避免串号。
- 新增姓名绑定历史、跨学生隔离、同名歧义拒绝、已登录未直绑后显式姓名绑定回退测试；模考相关
  48 项通过，Ruff 与 `git diff --check` 通过。提交 `9a503252` 已推送任务分支与 `main`；CI
  [30810970416](https://github.com/KB77GG/studytracker/actions/runs/30810970416) 与部署
  [30810970394](https://github.com/KB77GG/studytracker/actions/runs/30810970394) 均成功。
- 生产业务代码已包含 `9a503252`、服务 active，5002 保持 `workers=1 / gthread / threads=6`。使用真实已交卷学生的
  姓名绑定链路做不输出内容的冒烟：模考列表从 401 改为 200，返回 1 场已交卷记录，复盘详情为 200。

## 2026-08-03 网页模考教师批改与学生复盘闭环（已部署）

- 开发工作树：`/Users/zhouxin/.codex/worktrees/7691/studytracker`；任务分支
  `codex/mock-exam-review-web` 已推送，业务 HEAD `4f4fefd3` 已 fast-forward 到 `main`。实现基于
  `origin/main@f5a7b2c7`，并保留当时主线最新的
  `api/mock_exam_student.py`、`exam/_review_components.html`、`_review_assets.html`、答题状态隔离和 TOEFL 发布内容。
- 已实现教师写作批改草稿/发布、独立签名批改 capability、短期编辑 scope、乐观锁与排队式自动保存；发布后
  capability 只读，可由后台重新开放。学生 token 复盘和 profile/当前浏览器授权复盘共用同一 context/组件，草稿
  不可见，已发布反馈在现有 token 复盘页展示。学生原文只读。
- 已补登录学生绑定校验、匿名模考 session 授权、链接版本/过期/撤销隔离、统一 `no-store`/`no-referrer`/
  `noindex` 响应头，以及无 `app`/模型导入的自包含迁移脚本。匿名 session 绑定 access-token proof，
  不能只伪造 session id；生产 `SECRET_KEY` 从环境读取，session cookie 明确 HttpOnly/SameSite=Lax，Secure
  由 `SESSION_COOKIE_SECURE` 环境布尔值控制。迁移命令：
  `.venv/bin/python scripts/migrate_mock_exam_review.py --database /path/to/app.db`；运行前应先备份生产 SQLite。
- 后台 issue/revoke/reopen POST 要求 JSON；capability URL 使用配置的 HTTPS 或受限的
  `X-Forwarded-Proto`。页面同时保留桌面双栏与窄屏布局。
- 验证：目标 review/migration/config 用例 45 项通过；Jinja 9 个模板解析、变更文件 Ruff、Python 编译和
  `git diff --check` 通过。官方全量 unittest 共发现 354 项，其中 2 个既有静态音频 fixture 缺失导致 404，
  另有 1 个既有 TOEFL unittest 模块因环境未安装 pytest 无法导入；这三项与本任务无关。本地 test client
  覆盖桌面/窄屏模板结构、发布链路和权限隔离；CI
  [30757325387](https://github.com/KB77GG/studytracker/actions/runs/30757325387) 与部署
  [30757325373](https://github.com/KB77GG/studytracker/actions/runs/30757325373) 均成功。
- 生产发布前已将 `app.db` 备份为 `app.db.bak-20260802-mock-review` 并通过完整性检查；迁移首次唯一回填
  8 场历史会话，第二次为 0 变更，歧义/缺失均为 0。生产 `.env` 已配置随机 `SECRET_KEY`、
  `SESSION_COOKIE_SECURE=1`、`MOCK_REVIEW_PUBLIC_SCHEME=https`，因此旧网页会话需重新登录一次。
  生产 HEAD `4f4fefd3`、服务 active、5002 `/practice` 返回 200，gunicorn 保持
  `workers=1 / gthread / threads=6`；匿名 history 为 401，错误 capability 为 404 且隐私头完整。
  真实已交卷学生 token 复盘和无登录教师批改页均完成不输出学生内容的生产冒烟，测试教师链接已立即撤销。
  家长端本次未接入。未记录任何 token、Cookie、密钥或学生隐私。

## 2026-08-02 当前任务：模考复盘与答题状态隔离（已部署）

- 工作树：`/Users/zhouxin/.codex/worktrees/mock-exam-review-isolation/studytracker`；分支：
  `codex/mock-exam-review-isolation`；基线：`origin/main@3d5a74fd`。没有改主工作树或其用户未跟踪文件。
- 本地实现已完成：复盘页显示完整题目结构、错题题干、选项、定位原句、解析，以及可展开的
  Section transcript / Passage 全文；“只看错题”会连同上下文一起筛选；写作 Task 1 显示题库图表，
  并可点击查看原图。
- 补齐学生端入口：成绩页提供「查看逐题复盘」，学生使用当前随机 session token 查看同一套复盘组件；
  仅整场 `submitted` 后才加载答案，错误 token 为 404，考试中访问会退回流程页。Task 1 图表也直接显示
  在学生成绩页。
- 学生端模考草稿改为 `exam_id + session_token + section + test` 隔离；听力不再复用旧姓名/guest 草稿，
  阅读不再加载普通刷题历史，并新增当前模考会话的本地草稿保存/恢复；成功交卷即清理。
- `NOT GIVEN` 的题库拆分值 `NOT` 已加入前后端判分别名。仅当历史结果明确为 `answer=NG/NOT GIVEN`、
  `value=NOT` 且旧判 0 分时，后台成绩列表/复盘才从保存答案幂等重算；其他历史成绩不动。
  用剑21 Test4 截图答案复现：32/40 → 37/40，Band 7.0 → 8.5，错题只剩 Q18/Q23/Q37。
- 验证：定向 Python 34 passed；全部 Node passed；Ruff、Black、模板普通/模考双模式渲染、
  `git diff --check` 通过；剑21 Test4 Task 1 图表静态请求返回 200 `image/png`；Chrome headless 1440px
  实际渲染复盘页布局正常。全仓 Python 327 项为
  325 passed + 2 个既有静态音频 fixture 404 失败。
- 提交 `bdb76d57`、`efc0896f` 已推送任务分支与 `main`；CI `30740988787`、部署 `30740988779`
  成功。生产 HEAD `efc0896f`，服务 active/running，5002 返回 200；学生成绩页入口、Task 1 图表、
  错误 token 404 与 gunicorn `workers=1 / gthread / threads=6` 均已核验。
- 下一步仅剩真实浏览器业务验收：用两名测试学生同机同卷确认草稿隔离，并分别从成绩页进入本人复盘。

## 当前双工作树基线（2026-08-08）

| 项目 | 当前状态 |
|---|---|
| 仓库 | `git@github.com:KB77GG/studytracker.git` |
| 发布工作树 | `/Users/zhouxin/.codex/worktrees/9478/studytracker`；`codex/vocabulary-v2-release-20260809` 已基于 `origin/main@67927544`，精确 HEAD 以 `git log -1` 为准 |
| 主工作树 | `/Users/zhouxin/Desktop/studytracker`；已有其他任务的未提交/未跟踪文件，本次未覆盖或改写 |
| 远端 | 发布分支尚未 push；精确远端状态以接手时 `git fetch` 与 `git log -1` 为准 |
| 本次交接范围 | 四维词汇、自主长期复习、小组学习链、context_use、旧强化拼写有限纠错、登录页比例和发布门禁 |
| 后端生产 | 词汇 v2 尚未部署；仍须遵守 5002、workers=1、gthread、threads=6，并在部署前备份数据库 |
| 小程序 | 尚未上传、提审或发布；必须先于后端发布并确认线上可获取 |

## 2026-07-29 三套 TOEFL 2026 正式题包（已上线）

- 正式套题：`2026-01-27_A`、`2026-01-28_A`、`2026-01-28_B`；每套 120 个原子题、0 blocked，manifest 为 `publish_status=published`，runtime 与严格 release gate 均为 ready。
- 用户明确免除额外来源终审；manifest 用 `release_authorization.status=owner_authorized` 记录发布授权，四科 `subject_reviews` 继续保持真实的 pending，未伪写 approved。
- Speaking 已按 `docs/TOEFL_MOCK_FLOW_SPEC.md` 重塑为 11 个单题 group：
  - Q1–Q7 Listen and Repeat：准备 0 秒、录音 12 秒；
  - Q8–Q11 Take an Interview：准备 0 秒、录音 45 秒；
  - module 计时 180 + 300 = 480 秒。
- 逐题 cue 复用现有三条原始 speaking MP3，不转码、不改源文件。范围由转写逐词时间戳生成；Q1/Q8 含 intro/scenario，门禁校验 cue 边界、原音频时长和 ≥0.96 对齐置信度。公开 definition 只给 cue/计时，不给口语原文。
- 学生端流程为一次点击 → 原题播放一次 → 自动录音 → 到时停止 → 上传 → 自动下一题。服务端按当前 group、题级 response time 与 one-take policy 校验；正式模式不能重录，preview 可失败重试。
- 线上音频状态：9 条 listening/speaking URL 全部 Range 206；三条 speaking MP3 的生产 SHA-256 与本地来源一致，因此本次没有重复上传音频。

### 验证与发布

- 三套严格 `--require-release-ready` 均通过；七套 source-traceable validator 均通过。
- 相关 Python 30 passed；全部 Node 14 passed；相关 Ruff、JS syntax、Python compile、diff check 通过。
- 全仓 Python 329 passed，2 个既有静态音频 fixture 测试因本 worktree 没有目标音频返回 404，与本次 TOEFL 链路无关。
- CI [30416264782](https://github.com/KB77GG/studytracker/actions/runs/30416264782) 与部署 [30416264768](https://github.com/KB77GG/studytracker/actions/runs/30416264768) 成功；生产仓库 HEAD `a6d20e4a`，服务 active，端口和 gunicorn 约束已复核。
- 生产浏览器确认目录为 3 套 / 360 题、三卡均 `published / 正式门禁：通过`，Speaking 单项显示 11 题 / 2 phase / 正式模考按钮；控制台无 error/warn。
- 未在自动化浏览器授权真实麦克风，以免采集环境音。后续真实设备 QA：登录学生完整录完 11 题，再核对教师人工批改、报告与断线恢复。

## 2026-07-27 TOEFL V2 学生端考试工作台（历史记录，已由 2026-07-29 发布取代）

- 实现提交：`281ca626 重建 TOEFL v2 学生端考试工作台`；当前分支为
  `codex/toefl-student-workbench`，没有 push、merge、生产部署或小程序上传。
- 页面保持旧 TOEFL 刷题路由可用，新 `/toefl/mock` 入口继续显式显示 `STAGING PREVIEW`，支持套题目录、考前门禁、科目选择、设备检查、Reading → Listening → Speaking → Writing、resume、完成和报告。
- 服务端继续使用 v2 package、public definition、`ToeflMockAttempt` / `ToeflMockResponse`；新增/收紧了角色权限、同站 `returnTo`、definition-driven phase/group 导航、服务端倒计时、M1 route-m2 闭环、完成后只读、题型/重复 token 校验、录音时长与 MIME 校验、私有录音 token 隔离。
- Reading 使用来源 definition 的完整 passage/邮件/notice/inline Complete Words/MC/order；M1/M2 显示 18/9 分钟。Writing 的 Build a Sentence 保留重复 token，Email / Discussion 使用 7/7/10 分钟。
- Listening 已有真实音频组件契约：单次播放、禁拖动、audio-driven 状态；`local_source` 或不可用资产会明确阻断，并只在 Staging 提供显式跳过。Speaking 有独立麦克风测试、准备/作答倒计时、自动停止上传、失败重试；当前来源缺少可验证的题级 Speaking timing，正式模式仍阻断。
- 报告只把 `auto` 客观题纳入分母，blocked 题明确排除，manual 显示 `pending_teacher_review`；报告标注为 staging preview，不冒充正式成绩单。当前 Reading/Listening 仍只返回已验证的 `default` M2，`adaptive_available=false`。
- 新增结构/API/前端测试覆盖：权限、状态跳转与计时防篡改、route-m2 绕过、快速输入 flush、重复 token、录音题型、resume、单项模式、returnTo、blocked 分母、public definition 不泄露答案/来源路径。

### 终审修复（`cb268bb9`）

- `validate_navigation_state` 现在读取 definition 的 module `navigation.back_policy`：Listening disabled 回退返回 409，Reading/Writing 的 `within_module` 回退仍可用。
- attempt state 增加服务端维护的 `phaseTimers` 快照；跨 writing 子 phase 返回时恢复已访问 phase 的剩余值，客户端不能把已访问 phase 重置为定义满时长。
- state 的 audio 只接受 definition 内 Listening phase、`ready/skipped/played` 三个布尔字段；`skipped=true` 只允许 preview，并可通过 PUT → resume 恢复。
- response/recording 现在只允许当前 phase 的题，不能在 Reading M2 修改 M1；前端 flush 抽为 `toefl_response_queue.js`，实际等待 pending 与已 in-flight 请求，任一失败都会阻止前进并保留重试值。
- 终审复现新结果：`listening_forward_status=200`、`listening_forbidden_back_status=409 back_navigation_disabled`；`audio_state_put_status=200`、`audio_persisted=True`；Writing `100 → 420 → 100`，再次前进/返回保持 `≤200 / ≤100`；past-module response 为 `409 question_not_current`。
- 目录卡片现在区分 `题包审计：ready` 与 `正式门禁：未通过`；只有 `release_ready=true` 才显示正式门禁通过，不再把 manifest 的 ready 写成含混的“发布状态：ready”。

### 验证与浏览器 QA

- `python3 -m pytest -q tests/test_toefl_mock_v2.py tests/test_toefl_mock_frontend.py`：20 passed；`node --test tests/test_toefl_response_queue.js`：2 passed。
- TOEFL v2 + 旧 TOEFL rescue / 题库质量 / 导入 / 审计兼容集：72 passed。
- 全仓 `python3 -m pytest -q`：323 passed；2 个既有 `tests/test_static_audio_headers.py` 失败，均因该 worktree 缺少测试音频 fixture 而返回 404，未改静态音频链路。
- 相关 Ruff、`node --check static/js/toefl_mock.js`、Python 编译检查、`git diff --check` 均通过。
- 本地 `127.0.0.1:5001` fresh browser session 已走查目录、桌面/390×844 移动布局、Reading 18:00 与 inline 输入、快速输入后切题/刷新恢复、Listening `local_source` 明确跳过且题目仍显示、Writing Build a Sentence 重复 token；fresh session 控制台无 error/warn。真实麦克风权限弹窗和 MediaRecorder 录音未在无测试设备的浏览器中执行。

### 尚未完成 / 下一步

- 七套四科 source review 仍为 pending；现有音频仍是 `local_source`，未进入发布存储；Speaking 题级准备/作答时长证据仍缺；因此正式 release gate 仍不可用。
- 真实 adaptive easy/hard 分支没有来源证据，不能实现或伪造；当前仅允许 default 路由。
- 需要在真实学生登录、教师 review 流程和有麦克风/可播放音频的设备上继续 QA。上线前还需逐套完成来源复核、音频发布和正式门禁验证；本提交不包含部署。

## 背景记录：TOEFL 题库抢救与模考系统重做

### 用户目标与发布约束

- 用户要求按 `docs/TOEFL_MOCK_FLOW_SPEC.md` 的四科、自适应、计时和恢复流程完整重做 TOEFL 模考系统。
- 题库按“一套一套抢救、一套一套人工审阅、通过后再上线”的方式推进。
- 禁止模型猜测题目、选项、答案或音频对应关系；无法从来源证据确定的内容保持 `review_required`。
- staging 预览不等于线上发布；四科人工来源复核、媒体发布与严格门禁通过前，不得把套题状态改成 published。

### 2026-07-27 七套整合、证据清理与 spec-driven staging 纵向流程（历史记录；实现已随上方提交落盘）

- 七套 v2 包已全部进入 rescue worktree，共 840 个原子题、7 个 source-blocked：
  - `2026-01-21_A`：120 / blocked 4
  - `2026-01-21_B`：120 / blocked 1
  - `2026-01-21_C`：120 / blocked 1
  - `2026-01-27_A`：120 / blocked 0
  - `2026-01-27_B`：120 / blocked 1
  - `2026-01-28_A`：120 / blocked 0
  - `2026-01-28_B`：120 / blocked 0
- 清理阶段逐页渲染并复核了原来的 18 个 blocker，其中 11 个有充分来源证据，已固化到通用
  builder：B 卷 Reading M2 Q13、Listening M1 Q1/Q7 与 M2 Q1；C 卷 Listening M2 Q1/Q5；
  1 月 27 日 A 卷 Listening M1 Q1/Q2 与 M2 Q1；1 月 28 日 A 卷 Reading M2 Q6 与
  Listening M1 Q24。后两题的答案 PDF 与其他来源冲突，因此自动判分证据明确改用完整原文/听力原文，
  不把错误答案 PDF 当作证据。
- 剩余 7 题没有足够证据，继续 blocked：1 月 21 日 A 卷 Listening M1 Q15/Q18/Q21、M2 Q9；
  1 月 21 日 B 卷 Reading M2 Q12；1 月 21 日 C 卷 Reading M1 Q24；1 月 27 日 B 卷
  Listening M1 Q25。
- 七套均重新用本地原始来源根目录校验 SHA-256、引用、公开/私有答案分离与结构，全部 `pass`；
  严格 `--require-release-ready` 则七套全部按预期 `blocked`。1 月 27 日 A、1 月 28 日 A/B
  已达到 0 source-blocked / `publish_status=ready`，但四科人工审阅仍为 `pending`，不能正式发布。
- 新增 definition-driven 运行层：
  - `GET /toefl/mock` 七套 staging 目录；
  - `GET /toefl/mock/<testId>?preview=1` 新流程预览；
  - `GET /api/toefl/tests/<testId>/definition` 只返回 public-safe definition；
  - attempt start、response 增量保存、录音、M2 路由、resume、state、complete、report API 已接通；
  - `ToeflMockAttempt` / `ToeflMockResponse` 保存服务端续考状态，启动时幂等建表。
- 流程顺序按 spec 为 Reading → Listening → Speaking → Writing；Reading M1/M2 使用 18/9 分钟，
  写作三个阶段使用 7/7/10 分钟，听力保持 audio-driven。题数从来源 definition 读取，
  不把第一套 Listening 32+15 强裁成 spec 示例的 18+16。
- Reading / Listening M1 结束后调用服务端 M2 路由，但七套来源都只有一份可核对 M2；
  当前明确返回 `route=default`、`adaptive_available=false`，没有跨套拼接或猜造 easy/hard 题。
- blocked 题在 staging 可见但禁用，不进入判分分母；非 preview attempt 对所有未过门禁套题返回 409。
- 浏览器实测：
  - 目录正确显示 7 套 / 840 题与每套 blocked 数；
  - 1 月 21 日 A 卷可建立 staging attempt，计时从 18:00 开始；
  - Complete Words 已按 spec 在段落内联输入；
  - 输入答案后服务端显示“已保存”，刷新通过 URL `attemptId` 恢复答案与计时；
  - 快速连续填写两个文本题后立即切题，两题均在刷新后恢复；修复了共用 debounce 导致的丢答风险；
  - Reading M2 第一组的 Back 正确禁用，不能跨 Module 回退；单项完成后 `returnTo` 正确生效；
  - 导航到 Reading Q33，题干/四选项正确显示，选择 C 后服务端保存；
  - 浏览器控制台 0 error。
- 自动化：TOEFL v2、题库审计、旧导入与旧刷题兼容回归共 45 项通过；新服务/API/模型/
  测试/通用 builder Ruff、前端 JS 语法和 `git diff --check` 均通过。
- 尚未完成：
  - 学生端工作台实现已由上方 `281ca626` 在本地提交，但当前分支仍未 push；
  - 未部署生产，线上仍没有这七套新流程；
  - 原始音频仍是 `local_source`，未复制到发布存储；staging 只呈现不可用状态；
  - 剩余 7 个 blocked 题和七套四科人工来源复核仍需逐项完成；
  - 需要在真实登录学生/教师账号下再做一次权限与人工批改闭环 QA。

### 2026-07-27 续做：Q33 与 v2 staging（任务分支同步）

- 实际分支仍为 `codex/toefl-rescue`；本段从 `f2b54c00` 继续并随任务分支同步，精确 HEAD 以 `git log -1` 为准。
- 已视觉核对 `2026-01-21_A` Reading M1 Q33：
  - 题卷 `1.21新托福真题A卷/新托福真题01.pdf` 第 7 页给出完整题干与四选项；
  - 答案 `1.21新托福真题A卷/新托福真题01参考答案.pdf` 第 1 页明确为 C；
  - 两个来源文件 SHA-256 与 `data/toefl_quality/source_profiles.json` 一致。
- 没有修改 `data/toefl_practice/2026-01-21_A/reading.json` 或其他现有发布 JSON。已建立独立
  `data/toefl_practice_v2/2026-01-21_A/` staging：公开 `content.json` 不含答案，私有
  `answer_key.json` 记录 Q33=C 及题卷页/答案页证据。
- 复用了本地“新托福真题 v2 重建”契约、schema、pilot builder 与 validator，并做了 rescue 融合：
  - 单套生成不再强制依赖另一工作树的全库 inventory；
  - 发布门禁新增 `--require-release-ready`，结构通过但仍有 blocked 题时必须非零退出；
  - 四科人工审阅状态从 `data/toefl_quality/source_profiles.json` 写入 staging manifest，
    未全部 `approved` 时不能发布。
- 当前 staging 为 120 个原子题：Reading 50、Listening 47、Writing 12、Speaking 11；
  103 auto、13 manual、4 blocked。结构与来源校验 0 error。
- 严格发布门禁按预期 exit 1：Listening M1 Q15/Q18/Q21、M2 Q9 仍缺来源选项；
  套卷仍是 `pilot` / `blocked`；四科 source review 仍为 `pending`。
- 七套 v2 后续已全部整合进本 rescue worktree；清理后总计 840 个原子题、7 个 blocked。
  `2026-01-27_A`、`2026-01-28_A`、`2026-01-28_B` 已为 0 blocked / `ready` 候选，
  但仍需四科人工 `approved` 才能成为可发布套卷。详见上一节。
- 已验证：

```text
.venv/bin/python -m unittest \
  tests.test_toefl_practice_v2_rescue \
  tests.test_toefl_bank_quality \
  tests.test_import_toefl_real_exams \
  tests.test_toefl_practice
38 tests passed

.venv/bin/python scripts/validate_toefl_practice_v2.py \
  data/toefl_practice_v2/2026-01-21_A \
  --source-root '/Users/zhouxin/Desktop/新托福资料'
passed; 120 questions; 0 validation errors

.venv/bin/python scripts/validate_toefl_practice_v2.py \
  data/toefl_practice_v2/2026-01-21_A \
  --source-root '/Users/zhouxin/Desktop/新托福资料' \
  --require-release-ready
exit 1 as expected; 4 source-blocked questions + pilot/blocked/pending-review gates
```

- 下一步优先处理剩余 7 个明确 blocker；没有新增来源前不得猜补。随后对 0 blocker 的三套逐科
  做人工抽验并把审阅状态从 `pending` 改为 `approved`。

### 本次已完成（随任务分支同步）

- 新增纯逻辑审计模块 `services/toefl_bank_quality.py`：
  - 检查 manifest 发布状态、题目 ID/题号/Module 覆盖、四选项、答案可用性、填空数量、组句可构造性、音频引用与静态文件；
  - 检查不同 Listening Module 是否错误复用同一整段音频；
  - 只有无 critical/high、且来源科目人工标记 `approved` 时才判定为 release-ready。
- 新增 CLI `scripts/audit_toefl_practice_bank.py`：
  - 默认生成 `data/toefl_quality/latest_audit.json` 与 `docs/toefl_quality_audit.md`；
  - `--require-release-ready EXAM_ID` 在目标套卷仍有 critical/high 时以退出码 1 阻断发布。
- 新增 `data/toefl_quality/source_profiles.json`：
  - 已为 `2026-01-21_A` 建立源题卷、答案、听力原文、M1/M2 听力和口语音频的相对路径、SHA-256、页数/时长证据；
  - 四科 `review_status` 均为 `pending`，未冒充已审阅。
- 新增 `tests/test_toefl_bank_quality.py`，覆盖完整可发布样例、不完整已发布套卷、非四选项、来源缺题、模块共用音频和人工审阅门禁。
- 原始 PDF 已做视觉页级核对：
  - `2026-01-21_A` Reading：M1 Q1-Q35、M2 Q1-Q15；
  - Listening：M1 Q1-Q32、M2 Q1-Q15；
  - Writing：10 道 Build a Sentence + Email + Academic Discussion；
  - Speaking：7 道 Listen and Repeat + 4 道 Interview。
- 重要冲突：用户提供的 wofo 流程 spec 写 Listening M1 18 / M2 16，但第一套原始 PDF 明确是 M1 32 / M2 15。后续引擎必须 definition-driven；在用户审阅前不要把第一套强行裁剪成 spec 数量。

### 审计结果

- 全库：47 套、143 科、2,863 个题目对象、4,033 个计分项。
- 47 套全部处于 published，其中 32 套仍为 partial（68.1%）。
- critical 226、high 386、medium 23；严格门禁下 0/143 科可直接发布。
- 50 道选择题不是完整四选项；99 个自动题缺可靠答案；13 套听力的 M1/M2 复用同一整段音频。
- `2026-01-21_A` 当前发布门禁有 14 项 critical/high：
  - Reading M1 缺 Q33；
  - Listening M1 缺 Q7/Q15/Q18/Q21；
  - Listening M2 缺 Q3/Q9；
  - Writing Q2/Q3/Q4/Q5/Q7/Q8/Q10 的正确序列无法由当前展示词块构造；
  - 四科均未经过人工 `approved`。
- Listening 当前 `order` 不连续是导入器过滤上述残缺题后未重新编号造成的 medium 问题。

### 已运行验证

```text
.venv/bin/python -m unittest tests.test_toefl_bank_quality tests.test_import_toefl_real_exams tests.test_toefl_practice
33 tests passed

.venv/bin/ruff check services/toefl_bank_quality.py scripts/audit_toefl_practice_bank.py tests/test_toefl_bank_quality.py
All checks passed

git diff --check
passed

.venv/bin/python scripts/audit_toefl_practice_bank.py \
  --source-root '/Users/zhouxin/Desktop/新托福资料' \
  --require-release-ready 2026-01-21_A
exit 1 as expected; 14 critical/high blockers
```

### 本次任务分支同步文件

本次新增：

- `services/toefl_bank_quality.py`
- `scripts/audit_toefl_practice_bank.py`
- `tests/test_toefl_bank_quality.py`
- `data/toefl_quality/source_profiles.json`
- `data/toefl_quality/latest_audit.json`
- `docs/toefl_quality_audit.md`
- `docs/TOEFL_MOCK_FLOW_SPEC.md`（此前由 Claude 生成，本次只读取、未改）

本次没有修改现有题库 JSON、`toefl_practice.py`、前端、数据库或生产。

用户既有未跟踪文件仍需保留：

- `data/reading_study/browse.html`
- `data/reading_study/preview.html`
- `docs/dictation_input_policy_proposal.md`
- `docs/dictation_strict_result_layout_fix.md`
- `prototypes/`

### 次日精确起点

1. 开工先读本文件、`CLAUDE.md`、`docs/TOEFL_MOCK_FLOW_SPEC.md` 和 `docs/toefl_quality_audit.md`，再运行 `git status --short --branch` 与 `git log -5 --oneline`。
2. Reading Q33 已在 v2 staging 完成双证据恢复；不要写回现有发布 JSON。
3. 七套 spec-driven staging 运行层已经完成；不要重复实现，也不要把 staging 误写为已上线。
4. 继续处理剩余 7 个 blocker：A 卷 Listening M1 Q15/Q18/Q21、M2 Q9；B 卷 Reading
   M2 Q12；C 卷 Reading M1 Q24；1 月 27 日 B 卷 Listening M1 Q25。没有新增题卷页、
   答案或音频证据时保持 blocked。
5. 每完成一科就运行审计门禁并生成审阅清单；用户人工确认后才把该科 `subject_reviews` 改为 `approved`。
6. 0 blocker 的三套先做真实登录学生/教师账号 QA，再处理音频发布存储；严格门禁通过后才考虑生产发布。
7. 学生端工作台已在本地提交 `281ca626`，当前分支仍未 push；合并 `main`、部署和发布仍需单独明确授权。

### 本次提交涉及的已跟踪文件

以下文件已随实现提交 `d890cfa4` 推送；不要擅自覆盖、删除或重复实现。

实现提交已包含的文件：

- `miniprogram/components/english-keyboard/index.js`
- `miniprogram/components/english-keyboard/index.wxml`
- `miniprogram/components/english-keyboard/index.wxss`
- `miniprogram/pages/student/dictation/practice/index.wxml`
- `miniprogram/pages/student/dictation/practice/index.wxss`
- `miniprogram/pages/student/dictation/review/index.wxml`
- `miniprogram/pages/student/dictation/spell/index.js`
- `miniprogram/pages/student/dictation/spell/index.json`
- `miniprogram/pages/student/dictation/spell/index.wxml`
- `miniprogram/pages/student/dictation/spell/index.wxss`
- `miniprogram/utils/dictation-review.js`
- `services/dictation_review.py`
- `tests/test_dictation_review.js`
- `tests/test_dictation_review.py`
- `tests/test_miniprogram_spelling_markup.py`
- `design-qa.md`
- `docs/CODEX_HANDOFF.md`
- `docs/WORKLOG.md`
本次新增的未跟踪设计稿 `docs/dictation_strict_result_layout_fix.md` 仅作审阅参考，未纳入提交；它与本次相关但不作为部署事实来源。

本次新增并已随实现提交跟踪的生产资源：

- `miniprogram/images/growth-path-background.jpg`
- `miniprogram/images/icons/backspace-outline.svg`
- `miniprogram/images/icons/check-outline.svg`
- `miniprogram/images/icons/flag-outline.svg`
- `miniprogram/images/icons/speaker-wave-outline.svg`

用户既有的未跟踪内容：

- `data/reading_study/browse.html`
- `data/reading_study/preview.html`
- `docs/dictation_input_policy_proposal.md`
- `prototypes/`

上述用户既有文件本次没有修改。

## 近期完成

### 单词任务键盘可用性修复（已提交至 main，待小程序手动发布）

- 强化拼写页已按选定 Sage Path 参考图重做生产界面：品牌头、成长路径进度、居中中文释义、中央重听、方格拼写区和清新背景均已接入；未显示“严格拼写”和“实体键盘需教师授权”常驻文案。
- 初始方格全部为空，不预填或提示首字母；只有学生实际点击的字母会进入方格。视觉 QA 中的 `c`、`o` 是手动点击产生。当前输入位只用琥珀色方格描边标记，不在方格内显示容易产生错位感的闪烁竖线。
- 强化拼写只保留页面中央“重听”；强化记忆和词汇复习继续使用页面原有播放入口，共享键盘不再承载任何重听按钮。
- 键盘顶部新增只显示学生当前输入的“你的拼写”答案区，点击字母会即时更新；不读取或渲染目标答案。
- 共享键盘字母改为小写，使用独立文本层做光学垂直居中；确认键占满键盘宽度，背景图压缩为约 104KB JPEG，避免小程序主包被近 1MB PNG 占满。
- 强化记忆严格模式改为“题目卡占剩余空间 + 键盘固定底部”，移除严格模式下的空操作栏；无实体键盘授权时不再保留空的模式切换栏。
- 严格模式范围仍只限单词任务白名单的 `spell`、`practice`、`review`，阅读和听力页面未接入。

### 听写严格拼写首答恢复与结果态修复

- 实现提交：`d890cfa4`（2026-07-24）。根因是稳定的 task 首答幂等键正确锁住历史判定，但旧幂等响应缺少历史答案，前端把本次输入与历史判定错误拼接。
- 服务端新增兼容字段：幂等/重试响应返回历史 `student_answer` 和首答快照，任务队列返回已完成词的首答答案/判定；不改变首答计分、finalize、`queue_incomplete`、自动复习或权限语义。
- 前端恢复以服务端队列为事实源；历史答案和 `is_correct` 始终来自同一条记录，丢本地进度时从首个未首答词继续。没有开放学生重开改分入口；网络重试仍使用稳定幂等键。
- 结果态布局只作用于严格英文模式：收起输入控件、保持播放按钮圆形不压缩；compatible/native、`en_to_zh`、音频和三页既有交互保持原作用域。

### 单词任务严格拼写与提交失败防复发

- 提交：`ad258bc0`（2026-07-21，单词任务启用严格拼写与教师兼容授权）。
- `practice` 和 `spell` 两条学生答题流程均增加了切词锁，避免连续点击导致跨题或漏记。
- 提交接口报告队列缺题时，前端会根据 `queue_incomplete` 定位漏掉的单词并引导补做，不再只显示失败后卡住。
- 共用漏题识别逻辑位于 `miniprogram/utils/dictation-review.js`。
- 同批改动还包含严格英文输入和教师/助教兼容授权逻辑。

### 随后的主线改动

- `918126e4`（2026-07-21）：助教后台增加单词输入授权。
- `9607915a`（2026-07-21）：导入剑桥雅思21听力阅读真题（4套）。

## 验证状态

- 在 `ad258bc0` 状态下，Python 完整测试共 288 项通过，仓库内 JavaScript 测试全部通过。
- 本次只新增交接文档与入口规则，不涉及业务代码，未重复运行完整业务测试。
- 后续提交 `918126e4`、`9607915a` 的验证情况应以各自提交记录、CI 和实际复测为准；本文不推断未亲自验证的结果。
- 2026-07-23 最终本地验证：Python 全量 294 项通过；随后针对最终资源路径再跑相关 Python 21 项通过；仓库全部 Node 测试 12 项通过。
- 微信开发者工具清理临时 QA 条件后的普通编译为 0 error、3 条 warning，均为基础库/开发工具提示；已检查 iPhone 5（320×568）、iPhone 12/13 Pro（390×844）和 iPad（768×1024）模拟尺寸。
- 2026-07-23 20:08 再次在强化记忆测试状态验证：iPhone 12 点击 `Q` 后“你的拼写”即时显示 `q` 且确认键启用；iPhone 5 窄屏完整显示答案区、三行键帽及操作区。随后移除强化记忆/词汇复习键盘内重复“重听”，仅保留页面原有播放入口；临时 QA 分支和编译条件已全部移除。
- 2026-07-23 21:53 强化拼写最终视觉复核：390×844 初始答案为空，手动点击 `c`、`o` 后仅对应方格显示字母；确认键完整铺满键盘。来源与生产实现同屏对照记录在根目录 `design-qa.md`，结果 `passed`。
- 2026-07-24 严格拼写首答恢复：服务端 + 小程序结构定向 38 项通过，全部 Node 测试通过；Python 全量执行 295 项，本次相关用例通过，另有 3 项既有静态音频 fixture/Accept-Ranges 测试失败（工作树没有测试 mp3，未改无关静态链路）；`git diff --check` 和提交检查通过。

## 发布状态

- 后端和小程序是两条独立链路，详见 `CLAUDE.md`。
- 后端：实现提交 `d890cfa4` 已推送到 `main`。GitHub Actions [30082924695](https://github.com/KB77GG/studytracker/actions/runs/30082924695) 与后续状态提交的 [30083176762](https://github.com/KB77GG/studytracker/actions/runs/30083176762) 均成功；生产已部署包含 `d890cfa4` 的 main，`studytracker.service` 为 active，日志确认 `127.0.0.1:5002`，`/listening/tests` 返回 HTTP 200。
- 生产硬约束已核验：`gunicorn.conf.py` 为 `workers = 1`、`worker_class = "gthread"`、`threads = 6`；本次未在生产机运行 Whisper/Kokoro 等重模型。
- 小程序：此前已准备上传单词防复发改动，但本文没有“已上传/已提审/已发布”的确认记录。
- 2026-07-23 的键盘体验修复随 `d890cfa4` 一并进入后端仓库，但前端仍须单独通过微信开发者工具上传；后端无数据库迁移。
- 本次修复保持服务端首答定分、task finalize/queue_incomplete、自动复习和输入授权语义；新增字段是向后兼容的。旧客户端会忽略字段，新客户端遇到旧服务端幂等响应不会把当前输入冒充历史答案，但旧服务端无法提供队列历史快照，部署窗口需优先后端、再由用户上传小程序。
- 小程序仍未上传、提审或发布；上传版本、审核状态和实际发布时间待用户本人填写。

## 当前待办与下一步

1. 用真实学生账号在微信开发者工具/真机检查强化拼写与强化记忆的重听、长词、答错重试、暂时跳过、任务重进/换设备恢复，并确认严格英文结果态布局。
2. 由用户本人手动上传、提审、发布小程序；本任务未执行这些操作。
3. 若要消除全量测试中的 3 项静态音频失败，需补回对应测试 mp3 fixture 后单独修复/复测；该问题不属于本次改动。

## 收工更新模板

更新时替换过期内容，不要在文件末尾无限追加：

```markdown
最近更新：YYYY-MM-DD HH:mm（Asia/Shanghai）

当前分支 / HEAD / 远端状态：
本次完成：
涉及文件或提交：
已运行验证及结果：
后端部署状态：
小程序上传 / 审核 / 发布状态：
尚未提交或未跟踪内容：
已知问题：
建议下一步：
```
