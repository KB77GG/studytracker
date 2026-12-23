# W6 D0-4 / D0.1 · 渠道隔离设计（普通网页 / Electron / iPad PWA / 小程序）

目标：同一个学生开通 Electron 之后，普通浏览器打开的网页和已发布小程序的行为**完全不变**。没开通的学生，在任何配置、带任何伪造请求头的情况下都不受影响。

D1.2 在独立 Mac 开发树启用旧规格的 entry、eligibility 两组共四项。D2 启用暂停准入、最低版本、扫码和双名单（第 5 至 8 节），九项规格测试全部运行，无跳过。测试：`tests/test_practice_channel_isolation_app.py`。

D0.1 修订：补充了登录前的桌面入口识别、登录后的账号资格、扫码确认、暂停准入、过低版本和双名单行为（第 2–8 节）；D1 验收测试改为按能力逐项启用（第 10 节）。

## 1. 名单依赖普查（更新至 PWA-2G）

`PRACTICE_DESK_USER_IDS` 由 `services/practice_access.py:43 desk_user_ids()` 读取，下表前 17 项为历史行为。2G 新增独立的应用名单，未配置时保持 W5 入口。

| # | 位置 | 作用 | 未来规则 |
|---|---|---|---|
| 1 | `api/study_desk.py:30 participant()` | 名单判定的根 | 普通流仅 W5，桌面由 `practice_channel.denial()` 单独判定 |
| 2 | `api/study_desk.py:39 enabled()` | 学习桌或经典布局 | 公式不变，跟随 1 |
| 3 | `api/study_desk.py:44 require_participant` | `/api/practice/library\|recent\|saved-words` | 跟随 1 |
| 4 | `app.py:1248` | 模板变量 `student_desk`（导航） | 跟随 2，**app.py 不改** |
| 5 | `app.py:7542` | `/practice` 显示学习桌还是经典页 | 跟随 2 |
| 6 | `app.py:7889` | `/listening/tests` | 跟随 2 |
| 7 | `app.py:7943` | `/reading/tests` | 跟随 2 |
| 8 | `api/practice_install.py:14-49`，以及 `desk.html` / `_account.html` 的 `practice_install_eligible()` | iPad 安装入口、manifest、`/practice/app/` | **只认原 W5 / PWA 资格**，并且桌面渠道下永远为假 |
| 9 | `services/practice_qr_login.py` 的 `enabled()`、`_admits()`、`eligible()`，以及 `api/miniprogram.py:1740` | 扫码登录开关、资格；小程序首页能力字段 | 按发起扫码的浏览器所属渠道判定；小程序字段为“任一开放渠道可用”。D2 已按此实现，见第 7 节 |
| 10 | `templates/reading/test_practice.html` 的 `practice_install_eligible()` | PWA-2C 阅读工作台复用第 8 项资格，还须满足 2A、2B、2C 开关和应用内可写剑雅阅读入口。2E 可在同一入口交卷后和经授权的历史记录中精读 | 跟随 8，仅选择界面，不授予材料或作答权限 |
| 11 | `templates/listening/test_practice.html` 的 `practice_install_eligible()` | PWA-2D 听力工作台复用第 8 项资格，要求 2A、2B、2D 开关及应用内可写剑雅或 9 分达人听力入口。学习桌按相同开关修正共用多选计数。2E.1 同一入口交卷后和历史复盘可练同义替换，答案句精听仅剑雅且须核对时间轴 | 跟随 8，仅选择界面，不授予材料或作答权限 |
| 12 | `templates/listening/jijing_index.html` 的 `practice_install_eligible()` | 试点机经目录保留学习桌返回地址 | 跟随 8，仅控制入口 |
| 13 | `templates/listening/jijing_part.html` 的 `practice_install_eligible()` | 仅个人机经回执且材料版本一致时提供同义替换，保留完整录音和原文 | 跟随 8，不改变作答与成绩权限 |
| 14 | `api/study_desk.py` 的 `practice_install.eligible()` | 2F.1 的 `/api/practice/app/words` 要求 2A、2B 和默认关闭的 `PRACTICE_APP_WORDS_V2_ENABLED`，仅返回本人未归档生词和粗分类 | 跟随 8，排除经典布局、小程序及课堂，旧版生词和任务接口不变 |
| 15 | `api/practice_vocabulary_review.py` 的 `study_desk.app_words_eligible()` | 仅从词汇中心进入今日错词复习且唯一的 `return_to` 恰为 `/practice/app/#words` 时，显示返回词汇中心 | 跟随 14，2F.1 的返回按钮与原有规则不变。2F.2 还要求仅有此参数并开启学习工作台 |
| 16 | `api/practice_vocabulary.py` 的 `study_desk.app_words_eligible()` | 2F.2 的词汇任务须属于本人，日期状态为 today 或 completed（保留完成后刷新查看回执），仅含唯一的 `practice_source=practice_library` 与 `practice_return=/practice/app/#words`（可带正整数页码） | 跟随 14，独立开关 `PRACTICE_APP_WORD_STUDY_V2_ENABLED` 默认关闭，取值 1 启用。只选择展示样式与返回位置，不更改学习或复习规则 |
| 17 | `api/study_desk.py` 的 `app_words_eligible()` | 仅向试点学生展示本人已结算的词汇学习与复习记录，任务还需核对当前归属，查看记录不会领取复习 | 跟随 14，同时要求网页背词、2F.2 学习工作台和默认关闭的 `PRACTICE_APP_WORD_HISTORY_V2_ENABLED` 开启 |
| 18 | `services/practice_access.py` 的 `pwa_user_ids()` 与 `api/study_desk.py` 的 `pwa_participant()` | 仅当学习桌、安装和 2A 开关全部开启时接受 `PRACTICE_PWA_USER_IDS`，默认空名单。携带小程序身份或授权头、微信小程序浏览器均无法通过新名单取得资格 | 不赋予普通网页学习桌、微信扫码或桌面资格，双名单沿用 W5 |
| 19 | `api/practice_install.py` 及 `api/study_desk.py` | 应用入口及安装清单接受新增名单。共享目录、最近记录、生词接口还需匹配本人标识。应用专属词汇接口有独立开关。新版试卷限明确的应用题库来源和返回地址 | 不将网址或标识当成登录凭证，材料及作答权限由原流程判断 |
| 20 | `api/toefl_mock.py` 的 `_catalog_desk_return()` | 从新版题库或模考页进入时允许返回三个固定标签，目录不加载外部依赖 | 保留普通网页、微信与旧版入口 |

D1.2 另在 `api/practice_desktop.py` 的全局请求钩子校验桌面主机、标记和账号。只为通过的请求设置本次准入结果，`api/study_desk.py` 的请求钩子复用这个结果，安装资格在专属来源禁止。桌面不读 W5 / PWA 名单来决定权限，也不加入二者。

2G 试点应单独配置新名单并保持 W5 名单原值，学生通过应用入口使用原账号登录。撤销该名单不会取消独立存在的 W5 权限。修改环境变量涉及服务重启，须安排发布窗口，勿在运行中的试点直接改动。

2E.1 复用第 8、10 至 13 项。独立开关 `PRACTICE_APP_REVIEW_V2_ENABLED` 默认关闭，严格取值 1。复盘中心及历史复盘依赖 2A、2B 与既有准入，直接交卷后还要求相应 2C 或 2D 工作台。历史链接只读，须有单一正整数轮次、应用内来源及返回位置。材料版本不可核实时沿用只显示成绩的流程。课堂、教师、模考、小程序和普通网页不加载精读或精听面板。

`ChannelCensusTest` 把上面的源码行写成了清单（29 种源码行）。以后不经设计评审就新增一处读名单的代码，这个测试会失败。

## 2. 判定顺序与渠道

**D1.2 主审确认的修订**（下文第 5 至 8 节仍为后续设计）。专属服务由隔离启动器显式注入 Flask 配置。只在 `services/practice_channel.py` 读桌面键。无生产环境变量、代理头推断或新的公网入口。

1. 小程序蓝图及扫码手机端的 scan / confirm / cancel 路由保持原 Bearer 鉴权流程（缺凭证仍为 401），桌面标记不赋权。专属页面和数据不接受 Authorization、小程序身份、课堂或旧课堂标记。
2. 本阶段只允许一个精确的 `PRACTICE_DESKTOP_HOSTS` 值，即 `127.0.0.1:<1024–65535 的规范十进制端口>`。仅 HTTP，逐字匹配 Host 含端口。仅当总开关严格为 True 且专属来源相符才开放桌面服务。缺配置、其他来源或关闭时，桌面入口和专属退出 404。普通主机的所有旧路径仍按原规则，即便带标记也一样。已配置专属主机关停时，仍带桌面头的请求不可借普通会话读取数据或进入普通登录。
3. 在专属来源逐请求全匹配 `X-StudyTracker-Client: desktop/<SemVer>`，包括大小写、数字前导零与预发布标识规则。无标记或错误标记不能访问桌面页和数据，不能借用 W5 或 PWA 资格。主进程仅向批准的回环源和允许的请求注入该头。标记可伪造，仅用于渠道识别。
4. 专属来源只提供账号表单、学生学习桌首页、退出、界面资源和只读数据。普通网页、PWA、安装、课堂、教师、家长、托福不开放。扫码的四个浏览器路由仅在桌面扫码开关打开时开放（第 7 节）。窗口不扩展到题库和做题。服务端目录测试走真实的 `/api/practice/library/reading` 和 `/api/practice/library/listening`，用临时合成试卷检查非空单元、题量与题号。无科目的路径不存在，404 不能证明校验生效。

## 3. 登录前与退出

匿名 GET `/practice/desktop/` 返回 200 专属账号登录页。复用账号密码表单与 `/login` 的验证及会话切换。成功只回到 `/practice/desktop/`，忽略所有传入的 next。桌面扫码开关（第 7 节）关闭时，入口无扫码文案、控件、脚本、CSRF 初始化或扫码请求，即使普通网页开启扫码也一样。登出 `/practice/desktop/logout` 复用 web_session 清理，关闭页也能退出，固定返回专属入口。页面、数据、拒绝和回跳均 no-store。匿名数据请求 401。

## 4. 账号资格与首页

逐请求检查有效学生、未删除且绑定本人的档案和独立桌面名单。名单复用严格正十进制 CSV 解析，任意项错误整份拒绝。仅当前请求有效，下一次读取立即反映应用内配置撤权或账号停用。非学生 403 desktop_students_only，未开通或撤权 403 desktop_not_enabled。关闭页只提示状态和退出，无学习数据，无普通站回退。首页复用新版学习桌、原账号和任务。身份、任务、最近、历史、模考列表和两科目录全部经相同门禁并沿用原归属和材料检查。只返回本人数据，若带 X-Practice-Owner 必须与当前账号一致。多名单交集也须独立满足本渠道规则。

D1.2 的桌面投影严格只读。沿用原列表的学生归属、日期状态、排序、统计与模考摘要，不给缺少链接的任务补发作答凭据，不给已交卷的模考创建复盘草稿。任务、最近、历史（含精听及嵌套记录）、模考不下发业务链接。首页保留日期与任务状态，只允许回首页或退出。普通网页仍按原逻辑补链接和复盘草稿。

## 5. 暂停准入

`PRACTICE_DESKTOP_ADMISSION_PAUSED` 只有缺省或精确的 `False` 才算没有暂停，其他任何值都按暂停处理。暂停的含义是**不再开始新的，已经开始的做完**。需要立即全部停用时使用总开关 `PRACTICE_DESKTOP_ENABLED`。

| 桌面端的操作 | 暂停期间 |
|---|---|
| 入口 | 503 暂停说明，附网页地址，不含学习数据。有已开考的场次时直接回到考场 |
| 学习桌数据（目录、任务、最近、历史、模考列表） | 403 `desktop_paused`，学习桌随即回到入口说明 |
| 打开练习、词汇、考试页面 | 回到入口说明 |
| 已经打开的阅读和听力页 | 仍可播放录音、交卷、查回执 |
| 已经打开的词汇页 | 当前一组可以做完并结算。领取新的复习组、第一次开始一项作业返回 403 |
| 尚未开考的模考 | 不能准备和开始，不会开始计时 |
| 已经开考的模考 | 两科照常进行到交卷和回执，中途重开应用也能回去。老师给已开考学生换的新卷同样可以开始 |
| 桌面扫码 | 见第 7 节 |

- 暂停**只影响桌面渠道**：同一个学生的普通网页和小程序完全不变（`test_admission_pause_closes_desktop_channel_only` 同时比对网页和小程序，`test_closing_the_desktop_channel_is_not_noticed_elsewhere` 覆盖四类学生的全部对照请求）。
- 本场使用桌面试卷时，监考页会提示老师“桌面端已暂停使用”。
- 暂停不删除任何数据，恢复后学生点“重新检查”即可继续。

与 D0 稿不同的两处，请评审确认：

1. `/api/practice/identity` 在暂停期间仍返回 200。已打开的页面靠它定时核对账号，返回 403 会把正在做题的学生清出页面。
2. 暂停期间仍可登录。应用不保存登录状态，考试中途退出的学生须重新登录才能回到考场。没有进行中考试的学生登录后只看到暂停说明。

## 6. 过低版本

- `PRACTICE_DESKTOP_MIN_VERSION` 缺省或为空表示不限制。不为空时，按 SemVer 优先级与请求头里的版本号比较，正式版高于同号的预发布版，构建信息不参与比较。请求头或配置中的版本号无法解析时都按过低处理（fail-closed）。
- 过低时与暂停一样：不再开始新的，已经开始的做完（第 5 节的表）。入口返回 426 升级说明，数据返回 426 `client_upgrade_required`。暂停和过低同时成立时先报暂停。
- **交卷不受版本门槛影响**：已打开的页面和已开考的模考照常提交、查回执，不返回 426。
- 目前没有下载页，升级说明请学生向老师索取新版，并给出网页地址。有了自有下载页后再换成链接（Mac 未签名版需要手动下载，见 D1_PLAN）。
- 学习桌的账号菜单写明本机的桌面端版本，方便老师排查。`PRACTICE_DESKTOP_LATEST_VERSION` 填了更新的版本号时，再加一行“有新版，可向老师索取”。它只提示，不限制任何功能；缺省、写错或不高于本机版本时不提示。

## 7. 扫码登录

桌面扫码由独立开关 `PRACTICE_DESKTOP_QR_ENABLED` 控制，默认关闭，同时要求 `PRACTICE_QR_LOGIN_ENABLED`、桌面总开关和非空的桌面名单。网页已经开放扫码时，桌面入口不会跟着变化；单独关闭桌面扫码也不影响网页。账号密码登录始终保留。

沿用 W4 流程（`create → 手机 scan/confirm → 浏览器 consume`），每个请求只属于发起它的渠道：

| 步骤 | 规则 |
|---|---|
| 建码 `create` | 专属主机上带有效桌面标记的请求记为 `desktop`，其余记为 `web`。普通主机上的桌面标记不起作用。`practice_qr_login.channel` 只增列，数据库默认值为 `web`，旧代码不读该列也能照常写入 |
| 手机 `scan` / `confirm` | 按该码的渠道核对名单。桌面码：不在桌面名单返回 `desktop_not_enabled`，该码仍可由正确的学生使用；暂停返回 `desktop_paused` 并作废该码。网页码的规则和响应不变 |
| 轮询 `status` | 只读。桌面暂停或版本过低时返回对应原因，页面随即转到入口说明 |
| 完成 `consume` | 除 W4 已有条件外要求渠道一致，否则返回 409 `channel_mismatch`，既不登录也不作废。完成前再次核对名单、账号、档案和微信绑定。固定回到 `/practice/desktop/`，忽略外部 `next` |
| 小程序 `tasks/today` 的 `practice_qr_login` | 这名学生在**任一**开放渠道可以完成扫码。桌面暂停或关闭桌面扫码时，只有桌面资格的学生为 `false`。扫码没有改动 `api/miniprogram.py`，已发布的旧版小程序不读这个字段 |

- 暂停使所有未完成的桌面扫码请求失效，恢复后不会复活，须重新建码。暂停期间入口不提供扫码。
- 专属主机上缺少桌面标记的扫码请求一律 409 `channel_mismatch`。客户端白名单只放行 `create`、`status`、`consume`、`browser/cancel` 四个地址。
- 桌面码的 `scan` 响应多一个 `client: "desktop"`，小程序确认页据此显示“登录桌面端”。小程序改动须随下次发版上传才会生效，旧版忽略该字段。

限制：

- 不记得密码、平时只扫码的学生，在暂停期间重开应用需要老师协助登录。
- 处理小程序请求的服务须有同样的桌面配置，否则桌面码按“暂未开放”作废。
- 使用同一数据库的任何一个服务重启，都会作废两个渠道未完成的扫码请求（原有行为，见第 9 节 I2）。以后若改为不重启的后台开关，切换时须同时作废未完成的桌面请求。

与 D0 稿不同的两处，请评审确认：

1. 新增独立开关。D0 稿只有共用的 `PRACTICE_QR_LOGIN_ENABLED`，合入代码就会让已开放扫码的环境改变桌面入口，也无法只停桌面扫码（W6 计划第 291 行的要求）。规格测试正文未改，只在 `desktop_only` 配置中加入这个键。
2. 暂停时，手机已确认但客户端尚未完成的请求也作废。D0 稿只写了未确认的请求。

## 8. 双名单行为

| 学生在哪些名单 | 普通浏览器 | 桌面客户端 | iPad 安装（`/practice/app/`） |
|---|---|---|---|
| 都不在 | 普通网页 | 未开通页 | 不可用 |
| 只在 W5 名单 | W5 学习桌（与现状一致） | 未开通页 | 可用（与现状一致） |
| 只在桌面名单 | 普通网页（**没有** W5 学习桌，也没有安装入口） | 学习桌 | 不可用 |
| 两个名单都在 | W5 学习桌 | 学习桌（不出现安装入口） | 可用 |

两个渠道是同一个账号：数据和 `owner_key` 相同；同一天在多个设备上作答，按学生计算次数（`tests/test_practice_cross_device_rounds_app.py` 用两台电脑的网页核对，`tests/test_practice_cross_channel_app.py` 用网页、小程序和桌面端各自的真实请求核对）。

## 9. 配置键（默认全部关闭；本轮只在测试中使用）

| 键 | 默认 | 说明 |
|---|---|---|
| `PRACTICE_DESKTOP_ENABLED` | False | 总开关；关闭时请求头被忽略 |
| `PRACTICE_DESKTOP_USER_IDS` | "" | 十进制 CSV，与 W5 名单相互独立；格式错误时视为空 |
| `PRACTICE_DESKTOP_ADMISSION_PAUSED` | False | 一键暂停桌面渠道（网页和小程序不受影响） |
| `PRACTICE_DESKTOP_MIN_VERSION` | "" | 最低客户端版本（semver） |
| `PRACTICE_DESKTOP_LATEST_VERSION` | "" | 最新客户端版本，只用于账号菜单里的新版提示 |
| `PRACTICE_DESKTOP_HOSTS` | "" | 专属服务的单一主机与端口，空或非法一律关闭 |
| `PRACTICE_DESKTOP_QR_ENABLED` | False | 桌面入口的扫码登录，另需 `PRACTICE_QR_LOGIN_ENABLED` |

**I2（后续运维设计）**：既有网页开关从环境变量读取，修改后必须重启；而重启会让 `practice_qr_login.ensure_schema` 取消所有渠道里未完成的扫码请求。
- 如后续改用环境变量，需在运维说明里写明“改名单要选低峰时段重启”。
- D2 把两份名单迁到数据库表（只增表），由管理后台修改，不再需要重启。

## 10. 回归测试与 D1 的逐项启用

### 现在就运行的测试

| 测试 | 断言 |
|---|---|
| `ChannelCensusTest.test_every_desk_list_reader_is_known` | 读名单的源码行与清单完全一致 |
| `ChannelInvarianceTest`（5 项） | 名单外学生、不带桌面请求头的请求、所有小程序响应，在任何配置和伪造请求头下都与关闭时一致；W5 名单只改变名单内学生自己的学习桌页面 |
| `DesktopIsolationTest`（4 项） | D1.2 新增专属来源、多名单交集、账号状态和固定回跳对照，与原九项规格分开 |
| `DesktopCapabilityGateTest.test_declared_capabilities_are_known_and_have_their_prerequisites` | `CAPABILITIES` 里只能出现已知能力，并且前置能力已经声明 |
| `DesktopCapabilityGateTest.test_desktop_keys_are_read_only_by_the_channel_module` | `app.py`、`api/`、`services/` 中除 `practice_channel.py` 外，没有任何地方读取 `PRACTICE_DESKTOP_*` |

**变异验证**（证明测试能抓住问题），脚本在 `mutations/`：天真实现“把桌面名单并入 W5 名单”被抓到（2 处失败）；“任何人带请求头就开学习桌”被抓到（4 处失败）。

### D1 验收测试：按能力逐项启用

`services/practice_channel.py` 用 `CAPABILITIES = frozenset({...})` 声明已经实现的能力。每声明一项，就只解除这一组测试的跳过；未声明的组保持跳过，跳过原因会写明缺哪一项能力。前置能力缺失时，`DesktopCapabilityGateTest` 直接失败。

| D1 步骤 | 声明的能力 | 解除跳过的测试 | 前置 |
|---|---|---|---|
| D1.1 | `entry` | `test_entry_is_recognised_before_sign_in_without_granting_anything` | — |
| D1.2 | `eligibility` | `test_desk_api_needs_both_desktop_marker_and_desktop_list`（D0 原有）、`test_unlisted_student_gets_a_closed_page_with_sign_out_and_no_data`、`test_only_listed_students_pass_and_the_list_is_read_on_every_request`（老师即使在名单里也拒绝；名单格式错误视为空；移出名单后下一个请求立即失效） | entry |
| D2 | `pause` | `test_admission_pause_closes_desktop_channel_only`（D0 原有，D0.1 增加小程序比对）。在途考试、已打开的页面另见 `tests/test_practice_desktop_admission_app.py`、`tests/desktop_receipt_cases.py` 和词汇、换卷两组 | eligibility |
| D2 | `min_version` | `test_client_below_minimum_version_gets_upgrade_answer_only`。版本比较和在途内容另见 `tests/test_practice_desktop_admission_app.py` | entry |
| D2 | `qr` | `test_mini_program_capability_is_any_channel`（D0 原有）、`test_qr_started_on_desktop_needs_a_desktop_listed_phone_and_the_same_channel`（名单外手机被拒；缺少桌面请求头的消费返回 409 `channel_mismatch`；外部 `next` 不被采用；暂停后未确认的请求作废）。撤权、换号、换渠道和旧表升级另见 `tests/test_practice_desktop_qr_login_app.py` | eligibility、pause |
| D2 | `dual_list` | `test_each_list_keeps_its_own_surface`。D1.2 起的行为已满足第 8 节的表，本项只启用测试 | eligibility |

D0 跳过的三项测试分别归入 D1.2、D1.3、D1.5，**不会再因为模块存在就一起启用**：只建立模块而不声明能力时，这三项继续跳过。

D0.1 曾验证九项测试的失败方式（D1.2 已纠正当时未发现的无科目目录路径）：把六项能力全部临时声明后运行（只在开发机上做，不提交），9 项全部因为功能缺失而在断言处失败，没有出现测试代码错误。扫码测试用到的请求辅助函数，已经在现有的网页扫码流程上跑通。

每一步都必须满足：
1. 只改与该能力有关的代码，单独提交，可以单独回退；关闭开关时，行为与现状逐字节一致。
2. 刚启用的测试通过，之前启用的测试保持通过。
3. `run_d0.sh` 输出 `W6_D0_ALL_PASS`：不变式测试和普查通过（新增读名单的代码必须同步更新普查清单和第 1 节），compat 退出码不变（C1 修复前为 2，修复后为 0）。
4. 如果设计需要偏离第 2–8 节，先改这份文档和对应测试，经 Codex 评审后再改代码。

## D1.3 本机增量（2026-12-21，以本节限定第 2、4、10 节）

本轮 D1.3 指单篇剑雅阅读试验。CAPABILITIES 仍只有 entry 和 eligibility，原计划表中的 pause 等五项测试继续跳过。仅在上述已准入的专属源，学习桌任务摘要可含本人单篇阅读的试卷标识、篇次及可开始或只读复盘状态。Electron 只允许此任务页面 GET、该路径下 submission GET（可选单个 round_id）与 submit POST。普通网页链接凭据不下发，不补发。原网页及目录的权限不变，窗口仍禁止目录、扫码、其他业务链接和任意试卷。

每次请求核实任务归属、发布组、日期、状态、试卷与篇次。只允许当前可写任务的首轮，完成后仅重放同一轮或查看本人最新回执。沿用原服务端交卷与版本核对，精读只消费已授权回执。不得进入自由练习、另建 Reading Study 进度或改变名单权限。

## D1.4 本机增量（2026-12-21）

本阶段按单节剑雅听力实施。与 D1.3 共用专属源、身份、首轮及回执规则。仅新增本人指定听力任务页 GET、提交 POST、回执 GET（唯一可选 round_id）和同一路径下绑定材料版本的音频 GET / HEAD（支持单段 Range）。任务的原始章节字段必须是 1 至 4 的整数，逐次核实任务及学生。音频不可由请求指定文件名。普通试卷、静态音频、网页凭据及外链不开放。原文由核验版本的回执提供，仅本节同义替换与整节播放，未启用精听或其他五项能力。

## D1.5 本机增量（2026-12-21）

沿用独立桌面准入并要求网页词汇业务开关严格开启。仅在专属源增加 /practice/desktop/words/tasks/<本人任务正整数> 与 /practice/desktop/words/review 的页面、状态 GET 及各自固定的 2F 动作 POST。每次复核身份、绑定、任务类型和日期，写入复用原身份、同源、CSRF、队列与批次校验。页面和刷新只读，领取、恢复中断写入和未完成结算须明确操作。作业须先通过原复习门槛。独立入口限今日必做复习，不开放自由词书、可选巩固、原网页任务链接或发音服务。涉及必听的未完成作业和批次保留原进度。五项预留不变。

## D1.6 本机增量（2026-12-21）

D1.5 的听音限制在本树内由以下规则取代。作业按原目标和服务器快照进入 2F，今日必做复习及作业前置复习沿用原领取、排题、批次与结算。文字题可选播放，必听题须在页面听完后方可提交或点“忘了”。原网页与小程序路由保持不变，扫码关闭，现有五项预留不变。

- 只在上述两个桌面页面路径下增加 `/audio/<64 位小写十六进制摘要>`。Electron 只允许媒体 GET / HEAD，无查询、片段、文件名或自选词号。每次均核对专属源、渠道、资格、本人身份、可写任务或当日有效批次、日期及当前位置。摘要绑定身份、页面、会话与学习位置。允许本组已看及当前熟悉词、当前题或订正、仍可确认的最近反馈。已结算、跨账号、未来题与可选巩固不授权。
- 仅从受限词典目录读取与当前词条对应的绑定录音或语音缓存，按冻结词形和已有答案规则核对。新数字提示只匹配原数字规则的口述文本缓存，保留旧快照的选择。媒体读不建目录、不生成或写缓存、不领题、不结算。新作答时再次检查必听资源，原答幂等回读仍有效。缺音或词形不匹配可留在原题重试。播放完成由页面检查，服务端核验范围与资源可用性。

## D1.7 本机增量（2026-12-21）

仅上述桌面本人已有的雅思听读双科场次，沿用既有三张诚信表、教师策略与原轮次。学习桌与场次 GET 无业务写入，名单及五项预留不变。只增加 /practice/desktop/exams/<本人场次正整数> 与其下固定的听力、阅读操作及受限材料。桌面开考要求 enforce、设备登记、承诺和考前检查。主进程向本机专属考试路径注入临时资料内随机设备值，窗口事件只报告本窗口的状态。活动期间限制其他桌面学习功能。交卷、超时与草稿在服务端串行校验，锁定不接受新答案。普通网站、小程序、PWA 无新增入口。
