# Sage Path 桌面端全项目审阅 · D0 至 D5.46

**请审阅一名学生从登录到退出所经过的全部代码。** D5.46 是本次审阅的截止点。核心问题是学生能否顺利完成学习、换人前能否确认退出、考试保护能否持续生效，以及复用网站能力后各端能否独立工作。最后按模块给出试用和分发判断。

## 先确定版本

在干净目录获取 `KB77GG/studytracker` 的 `codex/sage-d546-review`。已有本地改动时另用新目录，保留完整历史。以下命令在已取得该分支的仓库根目录执行。先读目录链上的 `AGENTS.md`、根目录 `CLAUDE.md`、[交接](../../CODEX_HANDOFF.md)与[工作日志](../../WORKLOG.md)。

```sh
git status --short --branch -uall
git log -5 --oneline
git rev-parse HEAD
git merge-base --is-ancestor e41c131387dba8919d856c3af0e03c9b6c08d0a7 HEAD
git diff --stat 675e9426..ca616034 -- api services templates static/js tests miniprogram
git diff --stat ca616034..HEAD -- desktop api services templates static/js static/css tests miniprogram
git diff --stat c360474d..e41c1313
```

- **完整范围**以当前分支的文件和调用关系为准。[W5](../student-practice-w5-20261218/CODEX_W5_M2_MAC.md) 的 `ca616034` 是桌面计划的历史比较起点。[W6 方案](W6_PLAN.md)列出了复用项。按 [D0 盘点](d0/INVENTORY.md)回看 W0–W5，特别是 `services/web_session.py`、`services/jijing_draft.py`、`services/practice_versions.py`、`services/practice_vocabulary_http.py` 与 `static/js/paper_connection.js`。更早且未改动的权限、素材、计时、判分、教师查询与回执逻辑也要读。历史中夹有网页等其他工作，按关联性取舍。
- **本次整理**以远端已有的 `c360474d` 为父提交，保留早期桌面实现及修订。`e41c1313` 汇集 487 项后续增量。其后的交接提交仅含说明和索引。只看最后一个提交会漏掉全部实现，只看这 487 项也会漏掉早期架构。
- **与线上分开判断**。本分支沿用独立桌面开发线，未与 `main` 合并。网站精听修复另见 [2263d2c6](https://github.com/KB77GG/studytracker/commit/2263d2c6f4c7e9084d7442440e4c76d4b5a8a434)。`2263d2c6` 与 `e41c1313` 的 `tests/helpers/listening_feedback.cjs` 内容相同，页面模板有差异。可同时取得两条历史时用 `git diff 2263d2c6 e41c1313 -- templates/listening/player.html tests/helpers/listening_feedback.cjs` 直接比较两端，核对原答、错词、听写和正解的呈现。不要把某条线上的验证推广到另一条线。
- **只读审阅**。历史任务书里的分支、开发指令、上线结论与设备路径只代表当时状态。使用本次范围。请勿修改代码或配置、安装依赖、导入业务 `app.py`、连接生产、访问真实资料、启动正式服务、提交或发布。需要设备或私有环境的场景列为待验证。

## 建议分六部分审阅

| 范围 | 从哪里读 | 学生实际会遇到的问题 |
| --- | --- | --- |
| D0–D1.12  桌面基础 | [渠道基线](d0/D0_REPORT.md)、[答题规则](d1-0/D1_0_REPORT.md)、[初版宿主](d1-1/README.md)、[学习桌复验](d1-12/REVERIFICATION.md)。读 `desktop/src/main/`、`desktop/test/`、`api/practice_desktop.py` 与各科 `desktop_*` | 登录后的导航和会话是否限于授权范围。听力、阅读、单词、错词、断线续答、提交回执、成绩与复盘能否接续。离线页、睡眠唤醒、窗口和权限是否符合预期。 |
| 身份、跨端结算与模考 | [D2/D3 复验](d2/README.md)、[换卷方案](d1-12/EXAM_REPLACEMENT_PLAN.md)。定位 `162718c7`、`571e77c0`、`3633039b`、`400a3889` 及后续修订。对照 `services/practice_*`、`services/desktop_exam*`、`api/mock_exam_*`、`static/js/desktop_exam*` | 扫码、版本及名单默认值，账号与任务版本绑定，网页、小程序和桌面切换时只结算一次。检查到点前最后一笔修改、教师停考和换卷、监考事件、强退与补报。 |
| D5 初期–D5.9  暮色书廊与本机内测 | `templates/login.html`、`templates/practice/desk.html`、`static/css/desktop_*`、`static/js/desktop_*`、[账号记录](d5-6/README.md)、[连接恢复](d5-7/README.md)、[内测目录](d5-9/README.md) | 按登录、找作业、作答、看错因、回到原任务逐步走查。看窄屏、键盘、焦点、等待及误触，检查任务名称能否看懂、返回是否多走一步。早期视觉工作合并保存在实现中。 |
| D5.10–D5.18  安装与分发 | [跨机审查](d5-10/README.md)、[原件核验](d5-12-origin/README.md)、[组件材料](d5-16/README.md)、[来源验签](d5-17/README.md)、[回件演练](d5-18/README.md)。查看 `desktop/` 下的 `lab`、`bundle`、`trust`、`compliance`、`sourcing`、`provenance` 等目录 | 哪些源码、依赖、素材和内部测试逻辑会进入交付件。分别核对官方 ZIP 来源、媒体组件许可和重链接材料、应用签名公证、系统保护与另一台 Mac 安装。 |
| D5.19–D5.25  播放与精听 | [可变码率](d5-22/README.md)、[长录音](d5-23/README.md)、[网站时间轴](d5-24/README.md)、[交卷后精听](d5-25/README.md)。查看 `services/desktop_mp3.py`、`services/desktop_listening*`、`static/js/desktop_listening*`、`desktop/clip/` | 音轨版本与时间轴、可用范围是否匹配。选段、循环、快速切换能否及时停止旧音频，能否保留学生原答。交卷前是否隔离答案。复核 22.05 kHz 尾音未达标项。 |
| D5.26–D5.46  精读、任务与原桌 | [资源只读](d5-26/README.md)、[整程验收](d5-41/README.md)、[同页分流](d5-43/README.md)、[正式接入差距](d5-44/README.md)、[统一退出](d5-45/README.md)、[在考优先](d5-46/README.md)。从 `desktop/` 下的 `reader/`、`shelf/`、`taskdesk/`、`studyflow/` 跟到 `deskroutes/`、`desksession/`、`deskexit/`、`deskpriority/`，再与正式入口比较 | 书架能否按原书编号找篇，生词、收藏、解析和续读能否准确回原句。作业回原任务，自主阅读保留筛选。检查缺项、损坏记录、撤权、换版、重复登录和中英文记录隔离。确认借用的内容对学生有用且确有权限。 |

## 需要跨模块复核的三条路径

1. **换人之前**。从页面退出按钮跟到宿主、服务端和会话存储。保存回执迟到、退出时断网、返回旧页、刷新和重新登录时，确认谁还能看到上位学生的内容。退出未确认时不能提示换人。
2. **学习中开考**。交叉检查原生窗口、考试日志、脚本与服务端判定。覆盖检查结束到退出之间开考、断线换卷、已锁时重载、交卷未确认及监考事件补报。核实恢复后仍执行考试优先和防作弊约束。单个演练进程里的顺序保证不能直接外推到远程服务。
3. **实际接入**。标出每条路径由正式应用、共享网页、测试宿主或合成接口中的哪一层提供。分别检查原网站、小程序、iPad PWA 和中英文精读能否独立使用。不要把精读双语支持扩大为整套学习桌已双语化。

## 证据和交付边界

- [SHA-256 索引](SAGE_PATH_REVIEW.sha256)覆盖本次 487 项增量。在仓库根目录运行 `shasum -a 256 -c docs/reviews/student-practice-w6-20261218/SAGE_PATH_REVIEW.sha256`，Linux 可用 `sha256sum -c`。也可核对 `desktop/lab/export.sha256` 的 315 项。后者只描述旧版内测构建的输入。两份清单均不定义整个审阅范围。
- 桌面原型的公开副本保留了合成文章和测试源码。401 项与冻结源逐字节相同，72 份 Markdown 和 14 个本机工具或测试文件做了路径脱敏等交接处理。`/Users/REVIEW_USER` 为占位符。私有环境、截图、原始日志、临时库、安装包与验收目录没有随本次提交上传。请勿照抄历史脚本里的绝对路径或取消路径限制。
- 阶段报告记录过去的本机结果。D5.45 专项为 7 项 Python、7 项 Node、28 组浏览器。D5.46 专项为 7 项 Python、11 项 Node、23 组浏览器，另有独验和回归，场景有重叠。本次交接只核对源码、清单与 Git 状态。最近的原生事件和浏览器演练依赖合成身份、临时数据与隔离宿主，未在真实学生的 Electron 会话中复验。
- **仍不可据此向学生分发。** 现有证据未覆盖正式扫码、真实考试与换卷、真实教材授权、长期留存、跨机安装、Windows 和实体 iPad 的完整流程。官方原件来源已核过，媒体组件材料及应用签名、公证和分发仍待解决。

## 请返回的结果

先列阻止学生试用或分发的问题，再按严重度列其他发现。每条给出文件与行号、触发前提、学生操作、预期与实际影响、证据、最小修复建议及应补测试。分别标明已复现、静态推断和证据不足。最后列出六个范围各自读到的文件、未覆盖的路径以及建议的修复顺序。篇幅不足就分批报告，保留尚未覆盖的清单。
