# W6 D0-4 / D0.1 · 渠道隔离设计（普通网页 / Electron / iPad PWA / 小程序）

目标：同一个学生开通 Electron 之后，普通浏览器打开的网页和已发布小程序的行为**完全不变**。没开通的学生，在任何配置、带任何伪造请求头的情况下都不受影响。

本轮只写设计和回归测试，**不改业务代码**。测试：`tests/test_practice_channel_isolation_app.py`。

D0.1 修订：补充了登录前的桌面入口识别、登录后的账号资格、扫码确认、暂停准入、过低版本和双名单行为（第 2–8 节）；D1 验收测试改为按能力逐项启用（第 10 节）。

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

## 2. 判定顺序与渠道

客户端只面向学生。每个请求只计算一次渠道，结果缓存在 `g`，由 `services/practice_channel.py`（D1 新增）统一计算。**桌面配置键只允许这个模块读取**，`DesktopCapabilityGateTest` 会检查这一点。

1. **miniprogram**：`miniprogram` 蓝图和 `/api/practice/qr-login/{scan,confirm,cancel}` 的 Bearer 请求。永远不受桌面配置影响。
2. **desktop 入口**：请求头 `X-StudyTracker-Client: desktop/<semver>`。这个请求头只由 Electron 主进程通过 `session.webRequest.onBeforeSendHeaders` 对应用源注入，并且 `PRACTICE_DESKTOP_HOSTS` 为空或包含 `request.host`。
3. **pwa**：W5 规则原样保留。
4. **web**：其余情况。

对带桌面请求头的请求，按下面的顺序逐条判定，**命中第一条就返回**：

| 顺序 | 条件 | HTML 入口 `/practice/desktop/` | JSON 接口 | 说明 |
|---|---|---|---|---|
| 1 | `PRACTICE_DESKTOP_ENABLED` 为假 | 404 | 按普通网页处理（请求头被忽略） | 客户端显示内置的“暂未开放”页 |
| 2 | 版本号不能解析，或低于 `PRACTICE_DESKTOP_MIN_VERSION` | 426 升级页（附下载页链接） | 426 `{"error":"client_upgrade_required"}` | 见第 6 节 |
| 3 | `PRACTICE_DESKTOP_ADMISSION_PAUSED` 为真 | 503 暂停说明，不提供扫码 | 403 `desktop_paused` | 见第 5 节 |
| 4 | 未登录 | 200 桌面登录页 | 401 | 见第 3 节 |
| 5 | 已登录，但不是学生（老师、家长、管理员） | 403 “学习桌只面向学生”，附退出登录 | 403 `desktop_students_only` | — |
| 6 | 已登录学生，不在 `PRACTICE_DESKTOP_USER_IDS` | 403 “尚未开通”，附退出登录，不显示任何数据 | 403 `desktop_not_enabled` | 见第 4 节 |
| 7 | 已登录学生，在桌面名单内 | 200 学习桌 | 正常 | 渠道 = desktop |

没有桌面请求头的浏览器访问 `/practice/desktop/` 时，302 跳回 `/practice`。

**安全边界**：请求头可以伪造，所以它**不是**授权边界。真正的门槛在第 5–7 条，每个请求都会重新检查。
- 未开通的学生伪造请求头，只会看到第 6 条的关闭页；名单外学生在普通网页上的行为不变（`ChannelInvarianceTest`）。
- 已开通的学生在浏览器里伪造请求头，会看到桌面布局。这是同一个账号、同样的数据和权限，可以接受。
- 数据权限仍然完全由 `practice_access` 和 `practice_materials` 决定。**提交和判分永远不看渠道**：渠道只决定入口和准入，从不改变交卷、判分或写库的路径。

## 3. 登录前：桌面入口识别

- 带请求头的匿名请求访问 `/practice/desktop/`，返回桌面版登录页：账号密码登录和扫码登录都保留；页面不出现家长、老师和托福入口，也不出现 iPad 安装入口；响应 `Cache-Control: no-store`。
- 识别只影响**登录页的外观**，不写会话，不发 cookie（CSRF 除外），不返回任何学习数据。带请求头访问学习桌接口仍然返回 401/403（有测试覆盖）。
- 登录成功后的跳转目标固定为 `/practice/desktop/`，不接受外部传入的 `next`（防开放跳转）。随后按第 2 节第 5–7 条判定资格。

## 4. 登录后：账号资格

- 资格 = 角色是学生 **并且** 在 `PRACTICE_DESKTOP_USER_IDS` 中 **并且** 账号有效。每个请求都重新判定，所以从名单删除后，下一个请求立即失效，不需要等会话过期。
- 不合格时只给关闭页和退出登录，**不回退到普通网页**，避免客户端里出现网页版的家长或老师入口。
- 名单使用十进制 CSV，格式错误时整体视为空（与 W5 的 `desk_user_ids()` 一致，fail-closed）。

## 5. 暂停准入

- `PRACTICE_DESKTOP_ADMISSION_PAUSED = True` 时：
  - 登录前的入口返回 503 暂停说明，不能新建扫码；
  - 已登录的桌面会话访问学习桌接口返回 403 `desktop_paused`，客户端显示“暂停服务，请使用网页”，附网页地址；
  - 还没被确认的桌面扫码请求作废（与 W4.1 的身份边界处理一致），手机端提示“桌面端已暂停”。
- 暂停**只影响桌面渠道**：同一个学生的普通网页和小程序完全不变（`test_admission_pause_closes_desktop_channel_only` 同时比对网页和小程序）。
- 暂停不删除任何数据，恢复后学生重新登录即可。

## 6. 过低版本

- `PRACTICE_DESKTOP_MIN_VERSION` 为空表示不限制。不为空时，请求头里的版本号按 semver 比较；无法解析的版本号视为过低（fail-closed）。
- 过低时：HTML 入口返回 426 升级页，附自有下载页链接（Mac 未签名版需要手动下载，见 D1_PLAN）；JSON 接口返回 426 `client_upgrade_required`。
- **交卷不受版本门槛影响**：正在作答的旧客户端提交答案时，仍然按普通交卷规则处理，不会因为版本过低丢失答案（有测试断言“交卷不返回 426”）。版本门槛只挡新的入口和读取。

## 7. 扫码确认

在 W4 流程（`create → 手机 scan/confirm → 浏览器 consume`）的基础上：

- `practice_qr_login` 表增加 `channel` 列（只增列，旧代码不读，默认 `web`）。`create` 时，如果请求带有效的桌面请求头，就记为 `desktop`。
- 手机 `scan` / `confirm` 时，如果这次扫码的渠道是 `desktop`：确认者必须在桌面名单中，并且渠道没有暂停；否则返回 `desktop_not_enabled` / `desktop_paused`，不建立任何会话。
- 浏览器 `consume` 时：除了 W4 已有的“必须是发起扫码的同一浏览器”，还要求渠道一致。不带桌面请求头的同一 cookie 罐消费桌面扫码，返回 409 `channel_mismatch`。
- 小程序 `tasks/today` 返回的 `practice_qr_login` 能力值 = 这名学生在**任一**开放渠道可以完成扫码。已发布的旧版小程序不读这个字段。

## 8. 双名单行为

| 学生在哪些名单 | 普通浏览器 | 桌面客户端 | iPad 安装（`/practice/app/`） |
|---|---|---|---|
| 都不在 | 普通网页 | 第 6 条关闭页 | 不可用 |
| 只在 W5 名单 | W5 学习桌（与现状一致） | 第 6 条关闭页 | 可用（与现状一致） |
| 只在桌面名单 | 普通网页（**没有** W5 学习桌，也没有安装入口） | 学习桌 | 不可用 |
| 两个名单都在 | W5 学习桌 | 学习桌（不出现安装入口） | 可用 |

两个渠道是同一个账号：数据和 `owner_key` 相同；同一天在多个设备上作答，按学生计算次数（`tests/test_practice_cross_device_rounds_app.py` 已覆盖）。

## 9. 配置键（默认全部关闭；本轮只在测试中使用）

| 键 | 默认 | 说明 |
|---|---|---|
| `PRACTICE_DESKTOP_ENABLED` | False | 总开关；关闭时请求头被忽略 |
| `PRACTICE_DESKTOP_USER_IDS` | "" | 十进制 CSV，与 W5 名单相互独立；格式错误时视为空 |
| `PRACTICE_DESKTOP_ADMISSION_PAUSED` | False | 一键暂停桌面渠道（网页和小程序不受影响） |
| `PRACTICE_DESKTOP_MIN_VERSION` | "" | 最低客户端版本（semver） |
| `PRACTICE_DESKTOP_HOSTS` | "" | 以后的专用主机名白名单（本轮不配置正式域名） |

**I2（重启问题）**：目前所有开关都从环境变量读取，修改后必须重启；而重启会让 `practice_qr_login.ensure_schema` 取消所有渠道里未完成的扫码请求。
- D1 先沿用环境变量，并在运维说明里写明“改名单要选低峰时段重启”。
- D2 把两份名单迁到数据库表（只增表），由管理后台修改，不再需要重启。

## 10. 回归测试与 D1 的逐项启用

### 现在就运行的测试

| 测试 | 断言 |
|---|---|
| `ChannelCensusTest.test_every_desk_list_reader_is_known` | 读名单的源码行与清单完全一致 |
| `ChannelInvarianceTest`（5 项） | 名单外学生、不带桌面请求头的请求、所有小程序响应，在任何配置和伪造请求头下都与关闭时一致；W5 名单只改变名单内学生自己的学习桌页面 |
| `DesktopCapabilityGateTest.test_declared_capabilities_are_known_and_have_their_prerequisites` | `CAPABILITIES` 里只能出现已知能力，并且前置能力已经声明 |
| `DesktopCapabilityGateTest.test_desktop_keys_are_read_only_by_the_channel_module` | `app.py`、`api/`、`services/` 中除 `practice_channel.py` 外，没有任何地方读取 `PRACTICE_DESKTOP_*` |

**变异验证**（证明测试能抓住问题），脚本在 `mutations/`：天真实现“把桌面名单并入 W5 名单”被抓到（2 处失败）；“任何人带请求头就开学习桌”被抓到（4 处失败）。

### D1 验收测试：按能力逐项启用

`services/practice_channel.py` 用 `CAPABILITIES = frozenset({...})` 声明已经实现的能力。每声明一项，就只解除这一组测试的跳过；未声明的组保持跳过，跳过原因会写明缺哪一项能力。前置能力缺失时，`DesktopCapabilityGateTest` 直接失败。

| D1 步骤 | 声明的能力 | 解除跳过的测试 | 前置 |
|---|---|---|---|
| D1.1 | `entry` | `test_entry_is_recognised_before_sign_in_without_granting_anything` | — |
| D1.2 | `eligibility` | `test_desk_api_needs_both_desktop_marker_and_desktop_list`（D0 原有）、`test_unlisted_student_gets_a_closed_page_with_sign_out_and_no_data`、`test_only_listed_students_pass_and_the_list_is_read_on_every_request`（老师即使在名单里也拒绝；名单格式错误视为空；移出名单后下一个请求立即失效） | entry |
| D1.3 | `pause` | `test_admission_pause_closes_desktop_channel_only`（D0 原有，D0.1 增加小程序比对） | eligibility |
| D1.4 | `min_version` | `test_client_below_minimum_version_gets_upgrade_answer_only` | entry |
| D1.5 | `qr` | `test_mini_program_capability_is_any_channel`（D0 原有）、`test_qr_started_on_desktop_needs_a_desktop_listed_phone_and_the_same_channel`（名单外手机被拒；缺少桌面请求头的消费返回 409 `channel_mismatch`；外部 `next` 不被采用；暂停后未确认的请求作废） | eligibility、pause |
| D1.6 | `dual_list` | `test_each_list_keeps_its_own_surface` | eligibility |

D0 跳过的三项测试分别归入 D1.2、D1.3、D1.5，**不会再因为模块存在就一起启用**：只建立模块而不声明能力时，这三项继续跳过。

D0.1 已验证这些测试本身没有写错：把六项能力全部临时声明后运行（只在开发机上做，不提交），9 项全部因为功能缺失而在断言处失败，没有出现测试代码错误。扫码测试用到的请求辅助函数，已经在现有的网页扫码流程上跑通。

每一步都必须满足：
1. 只改与该能力有关的代码，单独提交，可以单独回退；关闭开关时，行为与现状逐字节一致。
2. 刚启用的测试通过，之前启用的测试保持通过。
3. `run_d0.sh` 输出 `W6_D0_ALL_PASS`：不变式测试和普查通过（新增读名单的代码必须同步更新普查清单和第 1 节），compat 退出码不变（C1 修复前为 2，修复后为 0）。
4. 如果设计需要偏离第 2–8 节，先改这份文档和对应测试，经 Codex 评审后再改代码。
