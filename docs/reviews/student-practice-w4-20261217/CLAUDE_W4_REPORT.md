# W3.1 / W4 交付报告（Claude，供 Codex 独立验收）

- **分支**：`claude/w4-development`，从 `codex/w4-handoff-20261217@c1e7cd07` 开出（其基线是 `c62bf01`）。
- **状态**：已提交并推送到这个分支。没有合并 main 或 codex 分支，没有部署，没有上传、提审或发布小程序，没有连接生产、真实账号或真实微信服务，没有处理线上密钥。
- **数据**：所有验证只用合成账号、临时 SQLite、本机回环地址和伪造传输层。
- **提交与验证**：各提交的哈希和验证结果见文末“提交清单”和“验证汇总”。

---

## 一、W3.1 旧入口修复

### A. 老师能看、不能替学生作答（`a5e39cf`）

`templates/tasks.html` 的三个按钮改为指向只读预览页 `/tasks/<id>/preview`：

- 机经和精听的“打开听力题目”“精听明细”；
- “打开专项”。

剑桥整套和阅读保持原有的员工只读通道，没有改动。

**新增文件**

- `api/staff_task_preview.py`（蓝图）
- `services/staff_task_preview.py`（组装逻辑）
- `templates/staff/task_preview.html`（独立页面）

**页面内容**

- 题干。
- 可播放的音频；受保护媒体沿用员工直取规则。
- 学生记录：得分、正确率、作答次数、每题学生答案。
- 答案与解析折叠显示。
- 页面上没有 input、textarea、select 或 form。

**权限**

- 沿用 `practice_access.staff_can_review`：
  - 老师只能看自己创建的任务；
  - 助教、管理员按原规则。
- 其他老师得到 403，学生得到 403 或被重定向，匿名访问跳 `/login`，不存在的任务 404。
- 没有加全局员工豁免，也没有把 403 改成 200。

**学生接口照旧拒绝员工代答**

- 员工调用学生作答接口仍是 401/403。
- 草稿、计时、尝试次数、成绩和任务状态都不变，测试里有断言。

**测试**：`tests/test_staff_task_preview_app.py`，5 项，已加入 CI。

### B. 旧机经链接先提示再答题（`6bfde31`）

**服务端：`services/task_link_recovery.py`**

- 适用条件：已登录，是任务所有者，GET 请求带的是旧 token。
- 门禁通过后不再直接进入题目，而是返回 200 恢复页，标题为“这个作业链接已失效，请从我的任务重新打开”。
- 只有材料一致、在可做时间内时，按钮才带当前链接。
- 已提交的作业只给“查看我的提交”。
- 他人账号、过期作业、换了题目，沿用原来的 403，页面不会泄露当前 token。
- 用旧 token 读回和交卷，仍是 403 `invalid_token`。
- 未登录的微信 webview 用有效链接照常进入，原用例不变。

**前端：`templates/listening/jijing_part.html`**

- 作业链接在服务端确认之前：
  - 作答区和交卷按钮禁用；
  - 不计时（`practiceStartedAt` 在确认后重置）。
- 确认失败时显示提示，带“重试”和“返回我的任务”，不再静默转成自由练习。
- 自由练习不受影响。

**测试**：扩展 `tests/test_practice_task_links_app.py`。

- 完整流程：旧链接 → 登录 → 恢复页 → 当前作业 → 读回 → 交卷 → 复盘。
- 断言重复交卷不加分：只有 1 条 `ListeningTestSubmission`，`attempt_count` 为 1。
- 新增用例：他人账号、过期、换题的拒绝。
- 原有两条 Reading Study 兼容用例保持原期望。

### 修复前后（Codex 复现脚本 `compare_task_links.py`）

| 提交 | 教师入口 | 学生旧链接 |
|---|---|---|
| `c62bf01`（修复前） | 打开专项 403、专项记录 200、精听明细 403、打开听力题目 403 | 登录后进入题目页 200，读回、交卷 403 `invalid_token` |
| `6bfde31`（修复后） | 四项全部 200 | 登录后进入恢复页 200，读回、交卷仍是 403；当前链接 200/200 |

这个脚本只看状态码。“修复后的 200 是恢复页，而不是题目页”，由上面的测试和浏览器检查验证。

---

## 二、W4 小程序扫码登录刷题网页

### 开关与停用

- **`PRACTICE_QR_LOGIN_ENABLED`**：环境变量，值为 `1` 时开启，**默认关闭**。只认布尔真值，字符串 `"1"` 写进 config 字典也不算开启。
- **同时要求学习桌开启**：`PRACTICE_DESK_ENABLED=1`。
- **同时要求账号在名单里**：账号的 User ID 必须在 `PRACTICE_DESK_USER_IDS` 中。名单为空或格式错误时一律拒绝。名单解析抽成了 `practice_access.desk_user_ids()`，`study_desk.participant()` 的行为不变。

**停用方式**：删掉或置空 `PRACTICE_QR_LOGIN_ENABLED`，然后重启。停用后：

- 登录页不再显示扫码入口，也不再创建新请求；
- 尚未兑换的请求无法兑换，碰到的请求会被作废，重新开启后也不能复活；
- 已经登录的会话不会被批量踢下线。

### 流程

```
电脑 create → 手机 scan → 手机 confirm → 电脑 status 每 2 秒轮询 → 电脑 consume
```

### 接口（均在 `/api/practice/qr-login` 下）

| 动作 | 方法 | 发起方 | 要点 |
|---|---|---|---|
| `create` | POST | 浏览器 | 有效期 120 秒；刷新会作废旧码；浏览器已有账号、课堂或模考会话时返回 409 |
| `status` | GET | 浏览器 | 只读、不写库；返回 waiting/scanned/confirmed/cancelled/expired/used/replaced/disabled 和 `signed_in` |
| `consume` | POST | 浏览器 | 校验浏览器证明，重新核对学生、原微信绑定和试点资格；原子单次消费后建立网页会话 |
| `browser/cancel` | POST | 浏览器 | 取消自己的请求 |
| `scan` | POST | 小程序（Bearer） | 严格校验格式；角色必须是学生，档案、绑定、名单都要有效；锁定确认人；返回核对码和掩码姓名 |
| `confirm` | POST | 小程序（Bearer） | 同一学生；再次核对绑定；重复确认幂等 |
| `cancel` | POST | 小程序（Bearer） | 只能取消自己扫过的请求，取消是终态 |

### 安全设计

**凭据分离与存储**

- 二维码内容只有 `sp-qr-login:1:` 加 32 位一次性随机值。
- 浏览器的私有证明是另一个随机值，存在签名的会话 cookie 里（HttpOnly）。
- 数据库只存两者的 SHA-256 摘要、确认人 ID 和绑定摘要。没有外键，过期 10 分钟后删除。
- 凭据不进 URL、日志、localStorage 或页面数据，也不出现在截图里。
- 服务端不打印任何请求日志。轮询 URL 里只有行号 `ticket`，它不是凭据。

**状态机与防串号**

- 每次状态转换都是一条带条件的 `UPDATE ... WHERE status=… AND expires_at>now`。
- 两部手机抢扫：后到的返回 409。
- 两个标签页：旧标签得到 `replaced`，不会读到新标签的请求。
- 换一个浏览器：没有证明，返回 410。
- 同一会话并发兑换：只有 1 个成功（测试里 6 线程并发）。
- 只知道核对码：格式不合法，返回 400。

**角色与资格**

- `require_api_user` 允许管理员通过，所以服务端另外要求角色严格是学生，并且有效档案、微信绑定、试点名单都满足。
- 以下变化都会使进行中的请求失效：
  - 禁用账号；
  - 解绑、换绑（绑定摘要对不上）；
  - 删除档案；
  - 移出名单；
  - 关学习桌、关开关；
  - 手机切换账号。

**请求防护**

- 浏览器端的写操作要求：
  - 会话 CSRF token（只在试点地址渲染时生成）；
  - `Origin` 同源；
  - `Sec-Fetch-Site: same-origin`；
  - JSON 请求体。
- 所有响应带 `private, no-store`、`Referrer-Policy: no-referrer` 和 `nosniff`。
- 限流按来源 IP、会话、用户和动作分别计数。
  - 学校 NAT 下很多人共用一个 IP，所以 IP 维度放得很宽。
  - 计数在进程内存里；生产是单 worker，重启会清零。

**落点**：先过 `safe_local_target`，再限定在 `/practice`、`/student/…`、`/listening/…`、`/reading/…`，路径里不允许点号和百分号。其他目标一律回到 `/practice`。

**不静默替换**：浏览器已有账号、课堂或模考会话时，create 和 consume 都会拒绝，并给出“退出当前会话”的链接。按返回键回到登录页时同样会提示。

**会话建立**：抽出 `services/web_session.py`。密码登录和扫码登录共用同一套清理：姓名会话、课堂、模考范围、Flask-Login、旧课堂 cookie。密码登录的行为和落点不变。

### 网页

- 只有试点地址 `/login?next=/practice&entry=qr` 并且开关开启时，才会渲染入口区块。
- 区块默认 `hidden`，由独立脚本 `static/js/practice_qr_login.js` 显示；样式在 `static/css/practice_qr_login.css`。脚本加载失败时，页面和原来的登录页完全一样。
- 二维码在服务端用 vendored 的 Project Nayuki `qrcodegen` 生成：
  - 1.8.0，MIT，单文件，只依赖标准库；
  - 放在 `services/vendor/qrcodegen.py`，只去掉了行尾空白，以便通过 `git diff --check`；
  - 上游文件 sha256 `b089855c…dcc84`，入库文件 `d9ac5943…4affb`；
  - 没有新增生产依赖，不调用外部服务；
  - 浏览器只拿到模块矩阵，用 SVG 绘制。
- 轮询：
  - 每 2 秒一次；
  - 页面隐藏时暂停；
  - 出错时退避，最长 15 秒；
  - 到达终态或倒计时结束后停止。
- 断网、恢复、过期、取消、已在其他标签页刷新、被禁用、兑换响应丢失（先查是否已登录）等情况，都有对应提示。
- 密码登录随时可以切回。缺少地图素材时，登录区照常可用（浏览器检查里屏蔽了地图素材）。

### 小程序

- **首页入口**：学生首页 `pages/student/home` 的「扫码登录」入口，只在现有 `tasks/today` 响应里 `practice_qr_login === true` 时显示。
  - 旧后端没有这个字段，入口隐藏；
  - 不额外发请求；
  - 游客模式不显示。
- **确认页**：新页面 `pages/student/qr-login`，已登记到 `app.json`。
  - 打开后调用 `wx.scanCode`（只用相机，只识别二维码）。
  - 本地先校验格式，不符合就不发请求，也不打开任何网址。
  - 扫码内容只保存在页面实例上，不进 data、页面路径或本地存储。
  - 页面显示“确认在这台电脑登录刷题网页”、核对码和掩码姓名，提供确认和取消。
  - 只扫描不会登录。离开确认页会自动取消。
  - 有倒计时，过期提示，网络失败时保留选择。
  - 未绑定、无权限、登录过期（401 回到登录页）都有返回路径。
- 所有请求走 `utils/request.js`（Bearer，`/api` 前缀）。没有改全局地址，没有新建登录体系，没有按姓名绑定。

### 新增与修改的文件（W4）

- **后端**
  - 新增：`api/practice_qr_login.py`、`services/practice_qr_login.py`、`services/web_session.py`、`services/vendor/{__init__,qrcodegen}.py`
  - 新模型：`models.py` 中的 `PracticeQrLogin`
  - 修改：`config.py`（开关）、`app.py`（共用会话函数、启动时建表）、`api/__init__.py`（注册蓝图）、`api/miniprogram.py`（today 响应加一个能力字段）、`api/study_desk.py` 与 `services/practice_access.py`（名单解析共用）
- **网页**：`templates/login.html`、`static/js/practice_qr_login.js`、`static/css/practice_qr_login.css`
- **小程序**：`miniprogram/app.json`、`miniprogram/pages/student/home/index.{js,wxml,wxss}`、`miniprogram/pages/student/qr-login/*`
- **测试与 CI**：`tests/test_practice_qr_login_app.py`（18 项）、`tests/test_practice_qr_login_client.js`（8 项）、`.github/workflows/ci.yml`（新增一步）、`pyproject.toml`（lint 排除 vendor 目录）
- **验收脚本**：`docs/reviews/student-practice-w4-20261217/qr_e2e.{py,cjs}`，五张截图在 `screens/`

### 测试覆盖（对照任务书验收表）

- **开关关闭或名单异常**（6 种组合）：
  - 没有入口、不发 CSRF、create 返回 404、库里不新增行；
  - status 返回 `disabled`，today 响应里的能力字段为 false；
  - 密码登录正常。
- **学生 A、B 轮流用同一台电脑**：只看到各自的数据；A 用过的码不能给 B 用。
- **不能批准登录的账号**：教师、助教、管理员、家长、guest、未绑定、不在名单、无档案、已禁用、无 token。
- **多端和异常**：
  - 手机取消、浏览器取消、超时；
  - 错误格式（9 种，含外部网址、换行、超长）；
  - 重复确认、跨浏览器兑换、6 线程并发兑换；
  - 扫码后解绑或换绑、移出名单、关学习桌、关开关、删除档案；
  - 恶意跳转（13 种）；
  - CSRF、Origin、Sec-Fetch-Site、表单提交；
  - 轮询不写库（SQL 事件监听验证）、限流、过期清理。
- **新旧版本混用**：
  - 旧后端没有能力字段时入口隐藏；
  - 新后端只是增加了字段，旧小程序不受影响；
  - 关开关后未兑换的请求不能兑换，已登录会话保持。
- **浏览器验收**（`qr_e2e.py`，Chromium，多个独立上下文模拟不同电脑），共 15 项检查，全部通过：
  - 教师预览；
  - 旧链接恢复，以及确认失败时锁住作答、计时和交卷；
  - 地图素材缺失时降级；
  - 隐藏页面暂停轮询，断网后恢复；
  - 核对码两端一致，只扫码不登录；
  - 另一台电脑不能兑换；
  - 确认后进入本人首页；
  - 返回键不静默替换账号；
  - 手机取消、刷新作废旧码、第二部手机被拒、超时后停止轮询；
  - 切回密码登录；
  - 关开关后回到旧登录页。
- **二维码可扫**：用临时文件经 zxing 解码，结果与期望内容一致（`MATCH`）；文件随后删除，不入库。

**这些都不是真机结果。** 小程序部分是 Node 里的受控替身：真实的 `utils/request.js` 加伪造的 `wx.request` 和 `wx.scanCode`。截图 4 是用确认页自己的 WXSS 和真实 scan 接口的返回值在 Chromium 里模拟渲染的，图上已标注“非真机截图”。

### 五个画面（合成数据，二维码已遮挡）

1. `screens/1-teacher-preview.jpg`：教师只读预览
2. `screens/2-old-link-prompt.jpg`：旧链接恢复页
3. `screens/3-qr-waiting.jpg`：扫码等待（同时屏蔽了地图素材，展示降级效果）
4. `screens/4-phone-confirm-simulated.jpg`：手机确认页（模拟渲染）
5. `screens/5-own-home.jpg`：确认后进入本人首页

---

## 复跑命令

```sh
P=.venv/bin/python
"$P" -B docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_practice_task_links_app tests.test_reading_study_app \
  tests.test_reading_study_tasks_app tests.test_reading_study_task_ownership \
  tests.test_classroom_passcode_app tests.test_staff_task_preview_app \
  tests.test_practice_qr_login_app
node --test tests/test_practice_wx_media.js tests/test_practice_qr_login_client.js
"$P" -B docs/reviews/student-practice-w4-20261217/compare_task_links.py HEAD
NODE_PATH=<含 playwright 的 node_modules> "$P" -B docs/reviews/student-practice-w4-20261217/qr_e2e.py \
  --shots /tmp/w4-shots [--decoder <装有 zxingcpp 与 Pillow 的 python>]
git diff --check
```

---

## 尚未覆盖，需要负责人处理

**真机未验证**

- 微信内 `wx.scanCode` 的实际识别；
- 确认页在各机型上的排版；
- iPad 和 Mac 上的浏览器；
- 微信内置浏览器打开登录页的情况。

本轮只做模拟，按任务书属于后续的真机试点。

**上线前（Git 之外）**

1. 部署后核对 `practice_qr_login` 表已经建好（启动时自动建表，可重复执行）。
2. 试点时设置 `PRACTICE_QR_LOGIN_ENABLED=1`，确认学习桌已开、名单只包含核实过的账号，然后重启。保持 `workers=1`，因为限流计数在进程内存里。
3. 后端部署之后，才能用开发者工具上传小程序：新入口依赖后端返回的能力字段，旧后端会把入口隐藏，所以先后顺序不会出错。
4. 公开仓库里微信 AppSecret 兜底值的轮换，仍按 W3 的交接执行，本轮没有处理。

**剩余风险**

- **远程转发钓鱼**：攻击者把自己电脑上的二维码转发给学生扫，学生一确认，攻击者的浏览器就会登录。缓解手段有三：两端核对码、确认页的醒目提示、120 秒有效期。但这类攻击无法完全杜绝。是否改成“在手机上输入电脑显示的核对码”，请负责人决定。
- **限流计数在内存里**：重启后清零；多 worker 部署时不共享。

**不在本轮**：W5 安装体验、真机试点。

## 提交清单（`claude/w4-development`，基于 `c1e7cd0`）

| 提交 | 内容 |
|---|---|
| `a5e39cf` | W3.1-A 教师只读预览 |
| `6bfde31` | W3.1-B 旧机经链接恢复页，确认作业后才能作答 |
| `efbc0d3` | 重构：抽出共享的网页会话函数与学习桌名单解析，行为不变 |
| `159f4c4` | W4 小程序扫码登录网页（默认关闭）：功能、测试与 CI |
| 最后一个提交 | 本报告、浏览器验收脚本、五张截图与交接 |


## 验证汇总（2026-12-17，云端 Linux 容器，Python 3.13，Chromium）

**任务书基线**

| 检查 | 结果 |
|---|---|
| `run_tests.py`，任务书列出的 5 个模块 | 通过 |
| `node --test tests/test_practice_wx_media.js` | 4/4 |
| `git diff --check`（含整个分支范围） | 通过 |
| `w2 access`（ffmpeg 合成音频） | 通过 |
| `w3 check` 的 coverage、contracts、browser | 通过 |
| `w3 check` 的 devices | 未通过：容器里没有 WebKit，与 W3 时的情况相同，需要在 Mac 上复跑 |

**本轮新增**

| 检查 | 结果 |
|---|---|
| `tests.test_staff_task_preview_app` | 5 项通过 |
| `tests.test_practice_task_links_app`（含扩展用例） | 6 项通过 |
| `tests.test_practice_qr_login_app` | 18 项通过 |
| `test_practice_qr_login_client.js` | 8 项通过 |
| `qr_e2e.py` | 15 项检查通过，二维码解码 MATCH |
| `compare_task_links.py HEAD` | 结果见上文“修复前后” |

**其他**

- 本地按 `ci.yml` 完整跑了 test、account-provisioning、task-planner 的全部步骤：29/29 通过。这次运行在两处小改动之前：返回键提示，以及 scan/confirm 先校验调用者。这两处改动之后，相关测试和浏览器检查都已重跑并通过。
- `efbc0d3` 单独检出后，课堂口令、任务链接、教师预览三组测试通过。
- 新文件的 `ruff check` 和 `ruff format --check` 通过；vendored 目录不做 lint。
- GitHub CI 的结果在推送后记录到交接文档。
