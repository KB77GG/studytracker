# D5.44 学习桌精读与 Electron 会话、退出及考试优先接入审查

**结论　保留现有桌面限制，D5.43 不能直接开放。** 在离线浏览器里实际组合原预加载脚本与样例文档后，页内登录页已经准备好，原生的“正在退出账号”仍盖在上面。学生看不到登录或重试按钮。复现使用了受控地址映射，未在正式版验证。

[执行侧审查](../../../../desktop/desksession/README.md) · 原桌与精读对照（本机留存） · 服务端独验（本机留存）

## 需要分开的决定

| 学生操作或事件 | 当前实际结果 | 接入条件 |
| --- | --- | --- |
| 打开学习桌、换人后重登 | 账号标识可能相同。身份接口 200 时仍可能暂停或要求升级 | 每次重新确认本次登录与准入，旧响应失效。不能单凭账号名、身份接口或本地缓存展示内容。 |
| 跳到精读、回到作业 | D5.43 的 `#free` 和 `#task` 在同一文档内定位，单独请求该 URL 不符合主文档规则。39 份脚本样式只有 12 份路径兼容 | 保留同页返回，原生重新进入从规范入口开始。资源与精读数据调用须逐项设计接入，保持正式许可不变。 |
| 点击桌头或账号菜单退出 | 主帧预加载先遮挡，样例页取消原生跳转，仅发内部退出。精读和试答按钮同样没有原生退出确认 | 统一退出意图，先处理待确认修改，遮住旧内容，交给原桌主文档退出。重试必须可见。 |
| 退出失败、关窗再开 | 普通关窗可沿用会话。已要求退出时，窗口重开先重试退出。8 秒超时或只收到 302 而未跟随均不完成 | 主进程确认当前请求、清理与正确跟随。服务端必须已清会话，确认匿名后才能换人。 |
| 精读时开始考试 | 原服务对非考试读取返回 `409 exam_active`。这一响应不会触发原生锁定。D5.43 的模拟撤权 401 只回访客页 | 先遮挡并停止普通学习，回原桌入口。只接受服务端指定场次和考试页的状态，不让页面自选考试。 |
| 待换卷、睡眠或断线 | 身份和任务均可返回 200，入口仍需先转旧场。旧场 finished 后新场准备，开始时才 active。离线监考事件须补报 | 保留原考试窗口和事件处理，等待服务器重新确认，拒绝迟到的旧确认。 |

## 怎么验证

- 原桌与 D5.43 回归 248 项 Python、190 项 Node、原实验导出 315 件。D5.44 专项 5 项 Python、11 项 Node、5 组浏览器，另独验原生 50 项及联合事件、Flask 101 请求含 33 重定向、浏览器 13 组。通过表示已复现上述接入阻断。其中浏览器独验扩大了精读、查词、收藏与保留路径，观察到 18 种演练请求组合，含 4 种 GET 和 14 种 POST，均不符合已有策略。执行侧 12 条是较短路径的结果。五类原桌接口由内存快照提供，未给 Electron 新增接口。
- 主审在临时目录用 Node 内建 TypeScript 转换配合模块语法适配跑 5 份未改的原生规格，另将实际会话、窗口、考试和日志模块放入同一模拟事件环境，核对普通关窗、退出前关窗、超时、旧回包、确认、考中关窗、休眠解锁及第二个独立会话。执行侧另用原 TS、预加载、考试 JS 与进程内合成 Flask 请求复核监考计数。无实际 Electron、监听端口或网络请求。
- 真实桌面蓝图与内存 SQLite 对照了退出、过期、停用、升级、模拟换卷与考试。通道完全关闭时退出可为 404，必须保留待确认。桌面退出路由本身先于在考检查，不能据此替代原生在考限制。
- 准备目录时主审误写 D5.43 私有区的 `source/inherit.py`。已从原生成步骤恢复，SHA-256 `a66536bff0beb8d1df27c5305365c11e7fb3258bdc369beab71ae99f8bd689e9` 与既有清单相同，旧证据 447 项全部复验。原 D43 工作树及体验不变。

后续两轮只做隔离原型。第一轮统一账户与退出，第二轮验证在考接管与断线恢复。两轮都保留正式权限和原有防作弊限制。

## 核验与交接

日用 H `/Users/REVIEW_USER/Desktop/studytracker` main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，落后本机 origin/main@`2263d2c6` 280，8 M、2727 ??，仅前置 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 主审。D43 `/Users/REVIEW_USER/Desktop/sage-path-deskroutes-20261229` 分支 `codex/sage-deskroutes-20261229` 项目文件保持原样，D44 `/Users/REVIEW_USER/Desktop/sage-path-desksession-20261230` 分支 `codex/sage-desksession-20261230`。两树均在 `c360474d888711db954886575cf3cb9e9f9e2d0d` 无上游。完整继承上轮 48 M、404 ?? 共 452 件，主审后 D44 为 48 M、414 ?? 共 462 件，三树无暂存。

私有 `T44=/Users/REVIEW_USER/.local/share/studytracker/sage-desksession-20261230` 下 `source/{H,D43,D44}.status`、`source/base.sha`、`qa/final.status` 和 `qa/full.sha` 分列原状、继承与主审后完整清单。继承未跟踪的 `desktop/resume/storage.py`、`desktop/{retain,taskdesk,taskreview,taskresume,taskcare,studyflow,deskentry,deskroutes}/verify.sh` 共 9 件仅重绑隔离路径。新增未跟踪 `desktop/desksession/` 共 9 件，其中 channel.py、native.cjs 是隔离夹具，其余文件用于退出、考试、会话测试及说明。执行变更逐件列于 `qa/allowed44.txt` 和 `work/final.sha`。另新增 D44 主审 `docs/reviews/student-practice-w6-20261218/d5-44/README.md`，在开发树与日用树同步前置两份交接。

主审分组实跑，复核命令为

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-desksession-20261230/qa
source ./env44.sh
"$P" -IB audit44.py full
"$P" -IB pin44.py full
shasum -a 256 -c evidence.sha
(cd "$D44" && shasum -a 256 -c "$T44/qa/full.sha")
zsh suite44.sh
```

- 本机工作目录为 `/Users/REVIEW_USER/.local/share/studytracker/sage-desksession-20261230/qa`。`evidence.sha` 共 405 件，SHA-256 为 `cdf8e26162d382fe156b00c59c9ccf9a46e983175cd7136b5c310850bf8f229b`。
- `reviewed-source.sha` 的 SHA-256 为 `12667d1edcd3a87143a2ba0516d27b69a8ad40c681f2652cbd4bf641732f7500`，另加本报告和两份主审交接构成 `full.sha`。
- 仅同一 macOS 用户本机可见，默认关闭，未加入旧实验导出。未提交、推送、合并、打包、签名、公证、外发或部署。网站前后端、数据库、外部服务、小程序及 03:15 任务未动，小程序未上传、提审或发布。原网页精听 2263d2c6 先前上线未重验。未开真实扫码、模考、换卷和正式交卷。既有 Mac 材料与分发阻断仍在，询证由用户发出，末次反馈暂无回复，未查信。
- 仅原逻辑与合成数据的离线验证，未启动 Electron 实窗。未验证真实账号、教材许可与对应、长期保留、真实断网与整机休眠、正式考试、跨设备、Windows、iPad 或学生试用。不可直接发学生。按用户顺序在下一独立执行对话推进 D5.45 学习桌统一会话与退出确认原型，先核额度、交接、Git 与本轮报告，再继承 `qa/full.sha` 的全部 462 件另建隔离树。不能只取 HEAD。到 D5.46 主审后停止，留待用户让 Claude 审阅。
