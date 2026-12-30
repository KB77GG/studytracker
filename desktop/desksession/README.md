# D5.44 学习桌精读与 Electron 会话接入审查

**结论为暂不接入。** D5.43 的同页精读和返回交互可保留作参考。直接挂入桌面会遇到请求不通、退出遮挡无法解除、在考转场缺失三类阻断。此目录只含离线验证，未注册路由、开关、原生能力或产品入口。

## 已复现的边界

| 场景 | 现状与证据 |
| --- | --- |
| 登录进桌 | [桌面蓝图](../../api/practice_desktop.py)与[通道](../../services/practice_channel.py)核专用主机、通道标记、学生身份、绑定、试点及可选的请求 owner。合成登录经 Flask-Login、web_session、302、原桌模板，身份可查。未登录的入口显示登录表单，数据请求 401，错 owner 403。相同账号重登可得到相同 owner，它标识账号绑定，无法区分两次登录。暂停时入口 503、最低版本不足时 426，identity 仍可能 200。详见 [test_channel.py](test_channel.py)。 |
| 精读入口 | [D43 宿主](../deskroutes/web/host.js)在模拟位置与内存存储中让原桌脚本读取快照里的五份数据，未实际访问对应的 identity、tasks、recent、mock-exams、history。快照只接受空考试列表。浏览器样例走 challenge、样例选择和 X-Rehearsal，未使用桌面登录态。实测 39 份脚本和样式中，仅 12 个静态路径按[原策略](../src/main/policy.ts)可用。desk.svg 的 other 请求单列，无素材返回。 |
| 请求对照 | [browser.cjs](browser.cjs) 记录登录至换人的实际方法和请求类型。即使仅在断言中改按已批准源和 xhr 判定，GET 的 /entry、/catalog?scope=free、/routes/snapshot 及 POST 的 /login、/study、/change、/check、/retain、/return、/routes/check、/routes/paper、/logout 全部被拒。桌面 POST /login 仅允许主帧，退出为 GET /practice/desktop/logout 主帧。原桌作业页有固定路径和交卷语义，不适合作精读接口。 |
| 同页与离页 | D43 pushState/replaceState 不存学员信息，同文档后退可回原行，实测未二次请求主文档或登录。pagehide 擦除页面，模拟缓存恢复和真重载均回样例选择，未发退出。原窗口只对相应 did-navigate 清历史，主帧带 #free 不符合 pageAllowed。同页事件不能当成新文档许可。未测 Electron 真实后退栈。 |
| 保留与换人 | [test_rehearsal.py](test_rehearsal.py) 同设备中文保留自由第 8 句、任务第 9 句，英文临时第 17、18 句。中文退出不影响英文，乙无甲记录。同一甲在考两端都失去访问，结束后旧登录不会自动恢复。重建宿主需重新登录，仅中文保留。仅限合成临时设备。 |
| 退出冲突 | 原 [preload](../src/main/preload.ts) 在桌面或登录主帧捕获普通退出点击并立即遮挡。[D43](../deskroutes/web/deskroutes.js) 在 document 拦截同一链接并改走样例退出。将原捕获回调装到隔离页，桌头点击和窄屏菜单回车都重现内部已回选择、遮挡仍在、无原生退出导航。试答与精读的退出按钮也只走内部流程。样例退出已落地但回包丢失时，先给重试，重试 401 可回选择。这个结果无法确认原生退出。 |
| 原生确认 | [窗口](../src/main/window.ts)在允许的退出主帧导航时记意图，单有遮罩不记意图。[会话](../src/main/session.ts)按最新请求号处理，8 秒超时、网络错误、非预期跳转、监考日志清理失败均保持退出态。必须是当前请求 302、唯一正确入口 Location、清理成功并发生对应重定向，才解除请求限制。迟到失败和旧成功不能放行新请求。解除后还需看到匿名登录页才可交机。[session.test.cjs](session.test.cjs) 与 [exam.test.cjs](exam.test.cjs) 分步断言。 |
| 关窗与应用退出 | [启动代码](../src/main/index.ts)静读显示 macOS 关窗后应用可留存，重开使用同一非持久分区。模拟验证普通关窗重开去入口，已发退出意图时重开只重试退出。在考锁窗时拒关，应用 before-quit 仍可结束进程。关窗、进程结束、离页都不能作为服务端退出凭据。未测真实进程重启。 |

## 在考优先与断连

1. [服务端](../../services/desktop_exam.py)决定场次。已开始的适用考试优先于暂停和最低版本限制。入口 302 到该生考场，identity 等受限请求返回 409 exam_active，没有激活窗口的考试头。替换待领时 identity 可为 200，入口仍先转旧场，由[旧场](../../api/desktop_exam.py)返回 finished 和指向新准备页的 302。新准备页未开考时不锁为 active。不能从查询参数、客户端猜测或普通 401 选场。
2. [账号脚本](../../static/js/practice_account.js)对可见页面约每 30 秒和焦点等事件核验。身份核验收到 409 会隐藏并 replace 到桌面入口，普通 GET 的 409 没有这个保证。[原桌加载](../../static/js/desk.js)对 401、403、426 调离桌，409 可能只是加载失败。可见页身份读取 503 也未保证即时遮挡。D43 约 1.2 秒复核另有延时，模拟在考、失效回到样例选择。此处没有真实主帧交接。冻结后复核断连则保持遮挡，重试成功才能显示。
3. [原生考试逻辑](../src/main/exam.ts)根据考场路径响应的 active 锁定分区，匹配场次的 finished 才释放。会话层允许原场或入口用于恢复，已在该场的窗口还会阻止主动导航离开。原桌退出路由在服务端早于在考检查，未锁窗时服务端仍可处理退出。须单独解决转场前退出与接管的竞态。原生断网失败页、HTTPS 专用校验与 HTTP 实验路径有区别，不能假定任意 xhr 失败都会切页。
4. 监考事件由窗口送给考试页，桌面页未收到同等电源事件。原 [guard](../../static/js/desktop_exam_guard.js) 合并原生失焦与文档隐藏，[考试页](../../static/js/desktop_exam.js)将事件经 [journal](../src/main/exam-journal.ts) 留存再上报。普通失焦令答题区 inert，听力时间线可继续。睡眠、锁屏、时钟跳变和返回需要核对服务端时间与监考状态。一般网络失败提示计时继续，不能推断所有断连都会隐藏页面。过期冻结，以服务器确认结果为准。
5. 实测断连时排队 blur、hidden、复制/粘贴拦截、visible，恢复回复跨第二次休眠只能确认事件，不能恢复作答。新一次核验成功才开放。再触发 150 ms 可见性采样，合成库累计三次 blur，复制和粘贴各一次，另一模拟设备 resume 被拒并记一次冲突。这是上报计数，不能当作三次有效离场或锁定判罚。未试真实听力、计时收卷或原生系统休眠。

## 最小接入方案与后续验收条件

以下均未实现。本阶段维持现有权限和导出。下一阶段应先在隔离夹具试验。

- 保留原桌唯一入口、真实账号脚本及既有作业和考试分流。精读只作为原桌同文档视图。不搬入样例登录、内存模拟接口、文件地址或子框架。供下一轮评审的最小服务契约应由桌面服务端判定本次登录、准入、在考及换卷待领、授权材料和版本。只在另行批准且逐条审查路径、方法、资源类型及响应后才可能实现。现有允许范围内没有完整的精读读写能力。
- 新开、唤醒、失焦后返回、恢复连接及写入前都需重新核实。把响应绑定到登录轮次、文档、暂停轮次、学员、语言、任务或自由读、材料版本与写入版本。身份和考试判断应在服务端写入时再次成立。旧响应不可解遮挡或修改新学员。无结果、网络故障和保存不确定时禁止展示旧私密内容或直接重发写入，先查回执。仅对本人按明确选择保留已确认进度，换人清空界面、试选、临时票据及未确认状态。
- 退出从所有视图汇合到原生允许的同一主帧路径。同步遮挡，协调在途保存与退出意图，不吞掉退出导航。退出仅允许重试退出，直到最新请求确认和匿名落地。已锁定考试保持原路径，普通恢复不得解锁。接管与退出并发须用服务端权威顺序裁决，未决保持遮挡，避免在已锁场时进入退出重试死路。
- 收到在考信号立即撤下精读、停写并让主帧回专用入口，由服务器重定向。旧场换卷继续走旧地址和 finished。保留防作弊、设备绑定、断连补报与监考日志边界。普通桌面若需原生休眠保护，须单独评审窄范围的生命周期通知，禁用通用 IPC 和考试能力复用。身份失效后只由入口决定重新登录、拒绝或继续考试。
- 放行前还需真机验证遮挡先于可见、关窗和重新激活、退出与开考交叉、断线补报、设备冲突、过期重登及同文档返回。还缺真实教材和权限对应、长期存储与清除、跨机、Windows、iPad 和学生试用。既有 Mac 分发材料阻断不变。

## 复跑与夹具复用

从 D44 根使用既有本机环境。验证脚本另建私有 HOME。定稿清单不含交接和主审。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-desksession-20261230/qa/env44.sh
cd "$D44" || exit 1
export TMPDIR="$T44/work/tmp"
shasum -a 256 -c "$T44/work/final.sha"
D43="$D44" T43="$T44" zsh desktop/deskroutes/verify.sh
zsh desktop/desksession/verify.sh
git diff --check
```

- [verify.sh](verify.sh) 检查语法、Python 格式与导出边界，按独立进程运行 5 项 Python、11 项 Node、5 组离线浏览器场景。D43 另有 7 项 Python 和 23 组。Node 25.6.1 的 VM 模块及 TS 转换有实验性提示，既有 Python 依赖与代码有 utcnow 弃用提示。
- [channel.py](channel.py) 仅以独立的 `"$P" -IB` 子进程复用，主动禁载 app 与 config。参考 exam.test.cjs 的 fixture、enter、seat。标准输入逐行传固定测试请求或 run、replace、counts，响应经管道返回，不落盘身份数据。真实桌面蓝图、Flask-Login、会话、内存 SQLite 与监考处理。登录和 identity 端点为替身，未验密码或扫码。已开始考试与换卷为合成库预置，prepare/resume 仅用空卷替身。
- [native.cjs](native.cjs) 按 verify.sh 的环境用 `node --experimental-vm-modules --test`。每个 native() 分配私有临时 profile。open、frame、begin、receive、redirect、commit 分别驱动事件，测试显式安排先后。load 用 Node 去类型后直接加载原 TS，模拟 Electron 对象、计时器、DOM 和 IPC，未启动 index 或 Electron，未建立 TLS。此夹具只用于审查，不能作为产品桥接层。
- 浏览器复用 [D43 离线拦截](../deskroutes/offline.cjs)和进程内 Flask，静音无头沙箱、请求仅走管道。安装原 preload 的点击回调时，仅在 VM 选择桌面分支，真实页面留在 .invalid。没有真实原生窗口联调、端口、联网安装或发布。
