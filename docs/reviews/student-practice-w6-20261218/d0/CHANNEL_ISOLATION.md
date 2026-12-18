# W6 D0-4 · 渠道隔离设计（普通网页 / Electron / iPad PWA / 小程序）

目标：同一个学生开通 Electron 之后，普通浏览器打开的网页和已发布小程序的行为**完全不变**。没开通的学生，在任何配置、带任何伪造请求头的情况下都不受影响。

本轮只写设计和回归测试，**不改业务代码**。测试：`tests/test_practice_channel_isolation_app.py`。

## 1. 现状：名单依赖普查（9 处）

`PRACTICE_DESK_USER_IDS` 由 `services/practice_access.py:43 desk_user_ids()` 读取，以下 9 处都依赖它：

| # | 位置 | 作用 | 未来规则 |
|---|---|---|---|
| 1 | `api/study_desk.py:30 participant()` | 名单判定的根 | `practice_channel.desk_member()`：W5 名单，**或者**当前请求属于桌面渠道 |
| 2 | `api/study_desk.py:39 enabled()` | 学习桌或经典布局 | 公式不变，跟随 1 |
| 3 | `api/study_desk.py:44 require_participant` | `/api/practice/library\|recent\|saved-words` | 跟随 1 |
| 4 | `app.py:1248` | 模板变量 `student_desk`（导航） | 跟随 2，**app.py 不改** |
| 5 | `app.py:7542` | `/practice` 显示学习桌还是经典页 | 跟随 2 |
| 6 | `app.py:7889` | `/listening/tests` | 跟随 2 |
| 7 | `app.py:7943` | `/reading/tests` | 跟随 2 |
| 8 | `api/practice_install.py:14-49`，以及 `desk.html` / `_account.html` 的 `practice_install_eligible()` | iPad 安装入口、manifest、`/practice/app/` | **只认 W5 名单**，并且桌面渠道下永远为假 |
| 9 | `services/practice_qr_login.py:111-125`，以及 `api/miniprogram.py:1740` | 扫码登录开关、资格；小程序首页能力字段 | 按发起扫码的浏览器所属渠道判定；小程序字段为“任一开放渠道可用” |

`ChannelCensusTest` 把上面的源码行写成了清单（14 行源码）。以后不经设计评审就新增一处读名单的代码，这个测试会失败。

## 2. 渠道判定（`services/practice_channel.py`，D1 新增）

每个请求只计算一次，结果缓存在 `g`：

1. **miniprogram**：`miniprogram` 蓝图下的 Bearer 请求。永远不受桌面配置影响。
2. **desktop**：以下条件**全部**满足：
   - `PRACTICE_DESKTOP_ENABLED is True`；
   - 请求头 `X-StudyTracker-Client: desktop/<semver>`，只由 Electron 主进程通过 `session.webRequest.onBeforeSendHeaders` 对应用源注入；版本号不低于 `PRACTICE_DESKTOP_MIN_VERSION`；
   - `PRACTICE_DESKTOP_HOSTS` 为空，或者包含 `request.host`（以后有专用域名再填；本轮不配置正式域名）；
   - 当前账号在 `PRACTICE_DESKTOP_USER_IDS` 中；
   - `PRACTICE_DESKTOP_ADMISSION_PAUSED` 不为真。
3. **pwa**：W5 规则原样保留（`PRACTICE_DESK_*` + `PRACTICE_INSTALL_ENABLED` + `/practice/app/` 作用域）。
4. **web**：其余情况。

**安全边界说明**：渠道标识请求头可以伪造，所以它**不是**授权边界，只决定已经被名单接纳的账号看到哪种界面：
- 未开通的学生伪造请求头，结果仍是 web（有测试）。
- 已开通的学生在普通浏览器里伪造请求头，会看到桌面布局。这是同一个账号、同样的数据和权限，可以接受。

数据权限仍然完全由 `practice_access` 和 `practice_materials` 决定。

## 3. 配置键（默认全部关闭；本轮只在测试中使用）

| 键 | 默认 | 说明 |
|---|---|---|
| `PRACTICE_DESKTOP_ENABLED` | False | 总开关 |
| `PRACTICE_DESKTOP_USER_IDS` | "" | 十进制 CSV，与 W5 名单相互独立 |
| `PRACTICE_DESKTOP_ADMISSION_PAUSED` | False | 一键暂停桌面渠道（网页和小程序不受影响） |
| `PRACTICE_DESKTOP_MIN_VERSION` | "" | 低于这个版本的客户端只显示升级页 |
| `PRACTICE_DESKTOP_HOSTS` | "" | 以后的专用主机名白名单 |

**I2（重启问题）**：目前所有开关都从环境变量读取，修改后必须重启；而重启会让 `practice_qr_login.ensure_schema` 取消所有渠道里未完成的扫码请求。
- D1 先沿用环境变量，并在运维说明里写明“改名单要选低峰时段重启”。
- D2 把两份名单迁到数据库表（只增表），由管理后台修改，不再需要重启。

## 4. 各端准入方案

| 渠道 | 入口 | 准入 | 登录 | 与其他渠道的隔离 |
|---|---|---|---|---|
| 普通网页 | 现有地址 | 无名单（W5 名单内的学生按现状看到学习桌） | 账号密码 + 扫码（扫码开关开启时） | 不读桌面键（不变式测试） |
| Electron | `/practice/desktop/`（D1 新增；渲染 `study_desk.page()`） | 桌面名单 + 请求头 + 版本 | 账号密码 + 扫码；会话存在固定分区 `persist:studytracker` | 不出现安装入口和托福入口；`home` 注入为 `/practice/desktop/` |
| iPad PWA | `/practice/app/` | W5 名单 + 安装开关 | 同网页 | 桌面键和桌面请求头都不影响它（测试已覆盖） |
| 小程序 | 已发布版本 | 无变化 | 微信 | 所有响应结构不随名单变化；只有 `practice_qr_login` 这个值可能翻转，旧版小程序不读它 |

扫码登录跨渠道：在请求行增加 `channel` 列（只增，旧代码不读）。手机确认时：
- 校验确认者是否在**该渠道**的名单里；
- 校验 `consume` 的浏览器渠道与发起时一致（防止 Electron 发起、浏览器消费）。

现有 `test_another_browser_cannot_consume` 已经保证“发起这次扫码的浏览器才能消费”。

## 5. 回归测试（本轮已写入，现在就能跑）

| 测试 | 断言 | 状态 |
|---|---|---|
| `ChannelCensusTest.test_every_desk_list_reader_is_known` | 读名单的源码行与清单完全一致 | 通过 |
| `test_student_outside_every_list_is_unchanged_everywhere` | 名单外学生在 4 种配置 × 有无请求头下，网页 10 个入口、小程序 4 个接口的结构都与关闭时一致，扫码能力值保持 False | 通过 |
| `test_desktop_admission_never_changes_ordinary_web_or_mini_program` | 同一学生加入桌面名单后（含同时在 W5 名单的学生），普通网页和小程序不变 | 通过 |
| `test_desktop_markers_change_nothing_for_students_not_admitted` | 伪造桌面请求头，对名单外学生和只在 W5 名单的学生都无影响 | 通过 |
| `test_mini_program_shapes_ignore_every_list` | 4 名学生 × 3 种配置，小程序结构都不变 | 通过 |
| `test_w5_list_changes_only_desk_surfaces_of_the_listed_student` | W5 名单只改变名单内学生自己的学习桌页面；桌面键不改 PWA | 通过（同时证明这种结构对比能发现差异） |
| `DesktopChannelSpecTest`（3 项） | D1 验收：请求头和名单缺一不可；暂停只关闭桌面渠道；小程序能力为“任一渠道” | 跳过，原因：`services/practice_channel.py` 尚未建立 |

**变异验证**（证明测试能抓住问题），脚本在 `mutations/`：
- 天真实现“把桌面名单并入 W5 名单”：被 `test_desktop_admission_never_changes…` 抓到（2 处失败）。
- “任何人带请求头就开学习桌”：被名单外学生和请求头两组测试抓到（4 处失败）。

## 6. D1 的落地顺序（每步都能单独回退，关闭时与现状逐字节一致）

1. `services/practice_channel.py`：渠道计算，加入配置键（默认关闭），让 `DesktopChannelSpecTest` 开始运行。
2. 改造 `api/study_desk.participant`；`practice_install.eligible` 加上“非桌面渠道”。普查清单同步更新。
3. 新增 `api/practice_desktop.py`：`/practice/desktop/` 入口、不写库的健康检查、最低版本检查；模板注入 `home`，替换写死的路径。
4. 扫码请求行加 `channel` 列，按渠道判定资格。
5. 每一步都跑 `run_d0.sh`：不变式测试、普查、compat 必须保持通过。
