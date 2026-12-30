# D5.45 学习桌统一会话与退出确认原型

**结论　通过本机合成环境验收，保持正式接入关闭。** 从桌头、账号菜单、精读与作业离开时，原桌的退出流程可以在隔离演练中完成。没有接入真实账号或给正式应用增加访问路径。

[实现与专项说明](../../../../desktop/deskexit/README.md) · 独立浏览器复核（本机留存） · [接入前的问题](../d5-44/README.md)

## 学生遇到的情况

| 操作 | 实测结果 |
| --- | --- |
| 同一学生重新登录，或另一人接手 | 选择学员一次，原桌和精读按本次登录绑定。原来打开的文档不能继续读取。中英文端各自操作，一端换人，另一端仍能读自己的内容。 |
| 作业试选后退出，再由另一人登录并按返回 | 没有显示前一人的试选或正文。试选不会变成正式提交。 |
| 保存还在进行 | 先遮住旧内容。确认成功后继续，未确认时保留可见的处理入口。没有按退出意图自动重放修改。 |
| 已收到重定向，没看到登录页 | 仍视作待确认。可重试，关窗再开也需要完成确认。登录跳转途中又发生登录时，不能直接把页面交给下一位。 |
| 在考时点退出 | 先读原桌准入，停在考试接管提示，禁止继续普通学习与换人。本轮没有进入考试页面。 |

## 复核及剩余问题

- 执行中 `exit.js` 有变动，验收采用定稿后的重复验证。独立驱动将原 preload 放在隔离环境，复核原脚本对照和 16 组学生操作。320 × 490 下保存提示和两个选项均能操作。收藏已写但回包丢失，手动重试后只有一次写入。明确拒绝保存时，学生重试才会发起第二次写入。另测保留状态、学习中切换前后台与换人后的迟到回包。中英文原型的独立页面已补齐双语，原生默认离线页与原桌作业页仍为中文。

- 主审通过 `bound45.py` 对合成 Flask 客户端发出 150 次请求。包含两端同时使用，同人重登、换人、暂停、要求升级、登录过期、关闭通道、阅读权限过期、在考与旧场被替换。
- `fence45.cjs` 使用原 TS 会话与窗口模块，覆盖 9 种不合格退出回执、5 种不匹配的跟随请求、3 个关窗时点、5 种登录落地失败，并验证重复操作、超时与迟到回复。`land45.cjs` 独验真实浏览器跟随后的断线、落地前同人重登、在考重开及换人后返回。
- `order45.cjs` 专门对比了先后顺序。先判定在考，可把流程交回学习桌入口。如果已经进入原生退出等待，原生同时拒绝普通入口和考试地址。原服务在退出路径先于在考判断放行。隔离实验只能控制检查与请求顺序，正式联网仍需处理检查后才开考的情况。本轮没有通过清锁解决。
- 浏览器基于离线合成域名、逐请求拦截和虚拟窗口，实际运行了页面脚本及原生实现的关键函数。登录和身份端点为合成替身，桌面蓝图、Flask-Login 和临时数据库用于服务端决定。模拟数据调用与资源路径不能据此加入正式客户端。

### 复跑中修正的两处问题

1. 保存时登录过期，旧的重试弹窗可能再次盖住账号提示。现在旧文档失效后停止重试，保留未确认提示。
2. 隐藏旧选择区时把清除对话框一并隐藏。主审复跑中点击后找不到可见的“确认清除”，当时只发过保留请求。执行侧复现并修正 HTML 范围。专项核对确认清除，主审另用 `trace45.cjs` 连续五次保留后立即打开、核对默认焦点位于取消按钮、执行取消，确认仍为保留状态且没有发送清除请求。最初失败记录单列为 `retention-initial.log`。

D5.45 专项 7 项 Python、7 项 Node、28 组浏览器。另独验 150 次合成 Flask 请求、原 TS 退出顺序、4 组登录跳转与返回、原预加载对照与 16 组操作、5 次保留后即清除再取消。回归 D5.43 至 D5.44 共 12 项 Python、11 项 Node、28 组浏览器及原生 50 项和联合事件。上一轮大范围回归见 D5.44 主审，本轮按上述范围独立复跑。

## 核验与交接

日用 H `/Users/REVIEW_USER/Desktop/studytracker` main@`6ded77d24586327ad94e151e172ae4811b4a2eed`，落后本机 origin/main@`2263d2c6` 280，8 M、2727 ??，仅前置 `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` 主审。D44 `/Users/REVIEW_USER/Desktop/sage-path-desksession-20261230` 分支 `codex/sage-desksession-20261230` 项目文件保持原样，D45 `/Users/REVIEW_USER/Desktop/sage-path-deskexit-20261230` 分支 `codex/sage-deskexit-20261230`。两树均在 `c360474d888711db954886575cf3cb9e9f9e2d0d` 无上游。完整继承上轮 48 M、414 ?? 共 462 件，主审后 D45 为 48 M、427 ?? 共 475 件，三树无暂存。

私有 `T45=/Users/REVIEW_USER/.local/share/studytracker/sage-deskexit-20261230` 下 `source/{H,D44,D45}.status`、`source/base.sha`、`qa/final.status` 和 `qa/full.sha` 分列原状、继承与主审后完整清单。继承未跟踪的 `desktop/resume/storage.py`、`desktop/{retain,taskdesk,taskreview,taskresume,taskcare,studyflow,deskentry,deskroutes,desksession}/verify.sh` 共 10 件仅重绑隔离路径。新增未跟踪 `desktop/deskexit/` 共 12 件，bridge.py、host.cjs、session.cjs、views.cjs、exit.js、exit.css、offline.cjs 实现离线原型，其余为专项测试、入口与说明。执行变更逐件列于 `qa/allowed45.txt` 和 `work/final.sha`。另新增 D45 主审 `docs/reviews/student-practice-w6-20261218/d5-45/README.md`，在开发树与日用树同步前置两份交接。

主审分组实跑，复核命令为

```zsh
cd /Users/REVIEW_USER/.local/share/studytracker/sage-deskexit-20261230/qa
source ./env45.sh
"$P" -IB audit45.py full
"$P" -IB pin45.py full
shasum -a 256 -c evidence.sha
(cd "$D45" && shasum -a 256 -c "$T45/qa/full.sha")
zsh suite45.sh
```

- 本机工作目录为 `/Users/REVIEW_USER/.local/share/studytracker/sage-deskexit-20261230/qa`。`evidence.sha` 共 121 件，SHA-256 为 `43ae62a268f2560fdef12fa3d5c317026bf4f4ccaa0614b45b97b98911873cdb`。
- `reviewed-source.sha` 的 SHA-256 为 `1bbc9aa856ecdbcfc48683f46a8a6da23fedef5abd34a6365a9f8a993a43ddba`，另加本报告和两份主审交接构成 `full.sha`。
- 仅同一 macOS 用户本机可见，默认关闭，未加入旧实验导出。未提交、推送、合并、打包、签名、公证、外发或部署。网站前后端、数据库、外部服务、小程序及 03:15 任务未动，小程序未上传、提审或发布。原网页精听 2263d2c6 先前上线未重验。未开真实扫码、模考、换卷和正式交卷。既有 Mac 材料与分发阻断仍在，询证由用户发出，末次反馈暂无回复，未查信。
- 仅原逻辑与合成数据的离线验证，未启动 Electron 实窗。未验证真实账号、教材许可与对应、长期保留、真实断网与整机休眠、正式考试、跨设备、Windows、iPad 或学生试用。不可直接发学生。按用户顺序在下一独立执行对话推进 D5.46 在考优先与断线恢复原型，先核额度、交接、Git 与本轮报告，再继承 `qa/full.sha` 的全部 475 件另建隔离树。不能只取 HEAD。到 D5.46 主审后停止，留待用户让 Claude 审阅。
