# W6 D0-1 · W0–W5 代码整合盘点（相对主线）

- 基线：`origin/main` = merge-base = `675e942`（Git 能确认的最新主线；**生产实际运行的提交未确认**，见 D0_REPORT §5）
- 候选：`codex/student-practice-w6-plan-20261218@99a999b`，领先主线 59 个提交
- 范围：`git diff --numstat 675e942 99a999b -- . ':!docs' ':!tests'`，共 **112 个产品文件**（其中小程序 11 个，未发布）
- 分类口径（写给 Electron 正式版）：
  - **直接复用**：Electron 正式版原样加载、原样依赖，D1 不改。
  - **必须适配**：可以复用，但要接入渠道判定，或者去掉写死的路径、地址、入口（改动点见 CHANNEL_ISOLATION.md 和 D1_PLAN.md）。
  - **需要隔离**：会改变现有网页或已发布小程序的行为。合并主线之前，必须保持开关关闭，或经过兼容对照并由产品签字。
  - **暂不引入**：首发不用。代码保留在仓库，但 Electron 不暴露、不依赖。
- 证据：每一项都能在 `evidence/compat_diff.json`（主线与候选的 241 个场景对照）里找到对应行为，或者由已有、新增测试覆盖。

## 1. Electron 正式版必须以哪些功能为基础（避免重复开发）

| 能力 | 已有实现（直接作为 Electron 的业务层） | 证据 |
|---|---|---|
| 题库访问控制（材料门禁、私有缓存头、签名媒体） | `services/practice_materials.py`、`services/practice_access.py` | compat W0 共 29 行，均为预期差异 |
| 交卷轮次、回执、只计一次、显式重做 | `services/practice_rounds.py`、`practice_versions.py`、`static/js/practice_resume.js`、`practice_redo.js` | `test_practice_cross_device_rounds_app`（新增）、`test_cambridge_self_practice_app` |
| 试卷外壳与渲染 | `static/js/paper.js`、`practice_delivery.js`、`practice_shell.js`、`static/css/paper.css`，以及三个 `*_practice.html` 模板 | compat W1 共 31 行 |
| 机经草稿（按账号/任务/轮次分区）与逐次历史 | `services/jijing_draft.py`、`jijing_attempts.py`、`templates/listening/jijing_part.html`、`jijing_record.html` | `test_jijing_draft_scope_app`、`test_jijing_attempt_history_app` |
| 身份切换统一清理（密码、扫码、退出、课堂） | `services/web_session.py`、`static/js/practice_account.js` | `test_practice_cross_device_rounds_app` 的换号用例 |
| 学习桌（今日任务、题库、最近记录、生词） | `api/study_desk.py`、`static/js/desk.js`、`static/css/desk.css`、`templates/practice/desk.html` | `test_study_desk_recent`、渠道测试 |
| 小程序扫码登录网页 | `services/practice_qr_login.py`、`api/practice_qr_login.py`、`static/js/practice_qr_login.js`、`services/vendor/qrcodegen.py`、小程序 `pages/student/qr-login/*` | `test_practice_qr_login_app`（27 项）、`test_practice_qr_login_client.js` |
| 背单词网页、模考运行时 | 主线已有，W0–W5 只加了门禁和缓存头 | compat `*.web.vocab_*`、`plain.exam.*` |
| 教师只读预览 | `services/staff_task_preview.py`、`api/staff_task_preview.py`、`templates/staff/task_preview.html` | `test_staff_task_preview_app` |

**结论**：Electron 只是一层外壳，负责窗口、登录恢复、更新和渠道标识。判分、轮次、草稿、归属、门禁全部沿用上面这些服务端代码，**不新建任何“桌面版业务”**。

## 2. 逐文件分类

### 2.1 直接复用

- **服务**：
  - `services/practice_access.py`、`practice_materials.py`、`practice_rounds.py`、`practice_versions.py`、`practice_feedback.py`
  - `jijing_draft.py`、`jijing_attempts.py`、`task_link_recovery.py`、`web_session.py`、`staff_task_preview.py`
  - `classroom_passcode.py`、`practice_student_identity.py`、`practice_navigation.py`、`homework_policy.py`、`reading_study_tasks.py`
  - `services/vendor/__init__.py`、`services/vendor/qrcodegen.py`
- **API**：
  - `api/practice_qr_login.py`、`api/staff_task_preview.py`、`api/practice_attempts.py`、`api/practice_history.py`
  - `api/mock_exam_review.py`、`api/mock_exam_student.py`、`api/question_type_practice.py`、`api/students.py`、`api/exam_sprint.py`
  - `api/__init__.py`（只注册 3 个蓝图）
- **前端 JS**：
  - `static/js/paper.js`、`practice_resume.js`、`practice_delivery.js`、`practice_redo.js`、`practice_shell.js`、`practice_qr_login.js`
- **样式与资源**：
  - `static/css/paper.css`、`practice_qr_login.css`、`practice_shell.css`、`desk.css`
  - `static/vendor/lucide/{desk.svg,LICENSE}`
- **模板**：
  - `templates/listening/{test_practice,jijing_part,jijing_record,player,index,jijing_index,test_index}.html`
  - `templates/reading/{test_practice,test_index,jijing_index,study,study_review}.html`
  - `templates/practice/{access,link_expired,_workspace_header,exam_sprint,index_content}.html`
  - `templates/staff/task_preview.html`
  - `templates/writing/{detail,index,topic_detail,topics}.html`
  - `templates/base.html`（一行，按条件 include 账号条）
  - `templates/tasks_listening_detail.html`、`templates/parent_report.html`（W4.3-1 安全修复，保留）
- **其他**：
  - `models.py`（只增：`practice_student_id`、`PracticeRound`、`ClassroomGrant`、`PracticeQrLogin`，不碰 legacy 区块）
  - `toefl_practice.py`（2 行）、`pyproject.toml`（排除 vendor）、`.github/workflows/ci.yml`

### 2.2 必须适配

渠道判定（详见 CHANNEL_ISOLATION.md §1 的 9 处依赖）：

| 文件 | 适配点 |
|---|---|
| `api/study_desk.py` | `participant()` / `enabled()` / `require_participant` 改由 `practice_channel` 决定 |
| `app.py`（4 处：1248、7542、7889、7943） | 读 `study_desk.enabled()`，随第 1 项自动生效，**app.py 不改** |
| `api/practice_install.py` | `eligible()` 只认 W5 名单，桌面渠道永远不出现 iPad 安装入口 |
| `services/practice_qr_login.py` | `enabled()` / `eligible()` 按发起请求的渠道判定；请求行记录 `channel`（只增列） |
| `api/miniprogram.py:1740` | `practice_qr_login` 改为“任一开放渠道可用”，只改字段值，不改结构 |
| `config.py` | 新增 `PRACTICE_DESKTOP_*`（默认关闭）。`CLASSROOM_PASSCODE` 默认值变化见 2.3 |

写死的入口和地址：

| 文件 | 适配点 |
|---|---|
| `static/js/desk.js:135`、`templates/practice/desk.html:22,33,58`、`templates/login.html:28`、`static/js/practice_account.js:9,17`、`static/js/practice_install.js:4` | 写死了 `/practice/app/` 或 `/practice`，改为模板注入的渠道 `home` |
| `static/js/desk.js:157,216` | 托福入口按渠道隐藏（首发不开放托福口语） |
| `static/js/paper_connection.js` | W5 试点的网络提示，Electron 需要另行确认是否复用（离线提示由外壳统一提供） |
| `services/practice_attempt_reporting.py`、`services/ielts_practice_scoring.py` | **C1 兼容问题**（见 2.3），先修复，后接入 |
| `templates/practice/_account.html`、`templates/auth/_login_atlas.html`、`static/js/login-atlas.js`、`static/css/login.css` | 账号条与登录页可以复用，桌面渠道要隐藏“安装到主屏幕”和外链 |

不在差异中、但 D1 必须处理的（主线就有）：
- `static/js/exam_guard.js:540-571`：外壳更新或弹窗造成的失焦会上报（I1）。
- 绝对地址 `https://studytracker.xin`：`services/web_practice_tasks.py:57`、`exam_sprint_student.py:79`、`writing_assignments.py:221`、`app.py:558-584`（I3）。

### 2.3 需要隔离（无开关，合并主线就会改变现有行为）

| 文件 / 变化 | 对现有网页或小程序的影响（compat 证据） | 处理 |
|---|---|---|
| `app.py:1988` 全局注册 `practice_materials.protect` | 匿名访问题库页、试卷 API、静态 JSON 由 200 变为 403；剑桥作业令牌链接匿名打开时由 200 变为 403，页面提供“账号登录”并带回跳；机经令牌链接仍可匿名打开 | 已按设计接受，**合并主线前需产品签字**；部署说明要写明“老链接需登录” |
| 课堂模式（`app.py` classroom_gate、`config.py` 口令默认空、`web_session.py`） | 旧的 180 天 `classroom_unlocked=1` cookie 失效（200 变 403）；服务器没设口令时课堂关闭；加了频率限制 | 部署前必须在服务器设置 `CLASSROOM_PASSCODE`；教室设备需要重新输入一次口令 |
| 登录页改版（`templates/login.html`、`static/css/login.css` 新增 1288 行、`login-atlas.js`、`_login_atlas.html`、`static/brand/atlas/*`） | 只是 HTML 结构变化，登录表单接口不变 | 接受；未连通的生产主机要确认 `schools.json` 缺失时能降级（已有：`login-atlas.js:11-14`） |
| **C1**：`services/practice_attempt_reporting.py:77`、`services/ielts_practice_scoring.py` | 已发布小程序教师端（作业结果）和家长端（任务详情）只显示 `wrong_count` / `wrong_details`；候选把“未答”从“错题”里拿出去了。同一份全空答卷，主线显示“错 13 题”，候选显示“错 0 题”，且旧小程序不会显示未答数。网页教师端已同步改了 `tasks.html` | **合并主线前必须修**：`wrong_count` 保持主线语义（含未答），另外新增 `answered_wrong_count`、`blank_count`；网页改读新字段。compat 用 KNOWN_ISSUE 标记，修复后 `run_d0.sh` 的期望退出码改为 0 |
| 签名媒体有效期 2 小时（`practice_materials.MEDIA_LIFETIME`） | 已发布小程序的剑桥听力页没有 `renewAudio`（未发布版才加）。页面开着超过 2 小时后，音频会失效 | 风险较低（单套约 40 分钟）；需 Codex 在 Mac 上用旧版小程序核实；或者发布新版小程序 |
| `api/miniprogram.py` 的 tasks/today（`assigned_group` 由 null 变为字符串，新增 `practice_qr_login`） | 已发布小程序不读这两个字段（`git grep` 主线 miniprogram 为 0 处） | 接受 |
| `api/miniprogram.py` 及剑桥接口加了 `no-store` | 只影响缓存头，小程序的 `wx.request` 不缓存 | 接受 |
| `mock_exam_review_workflow.py`（-38）、`writing_library.py`（-33）、`reading_study.py`（-37） | 访问检查收进了统一门禁。compat 覆盖了模考，写作、精读只覆盖到页面级 | D1 之前补写作、精读场景（D0_REPORT 未解决 U4） |
| `templates/tasks.html`（教师端尝试历史显示“未答”） | 网页教师端的显示变化，属于有意改动 | 接受（与 C1 一起改为读新字段） |
| `api/practice_install.py`、`practice_install.js`、`templates/practice/_install.{css,html}`、`static/brand/practice-*.png` | 开关关闭时 `/practice/app/` 由 404 变为重定向到 `/practice` | 默认关闭，只给 iPad PWA 用（W5） |
| 小程序 `qr-login/*`、`home/*`、`app.json` | 未发布；新增扫码入口依赖后端字段 | 后端先部署（开关关闭），然后再发版小程序 |
| 小程序 `listening/{cambridge,practice}`、`reading/cambridge` | 未发布：轮次 id、音频续期 | 跟着下一次小程序发版走；旧版的兼容已由 compat 证明（提交 200，只多了 `attempt_id`） |

### 2.4 暂不引入（首发不用）

| 文件 | 原因 |
|---|---|
| `scripts/audit_practice_task_visibility.py`、`practice_account_coverage.py`、`practice_waveform.py` | 运维和审计工具，不随客户端发布 |
| `DESIGN.md` | 设计说明 |
| 托福相关入口（`desk.js` 中的 `/toefl/mock` 链接、`toefl_exam.js` 的麦克风） | 首发不开放托福口语；桌面渠道必须隐藏，且外壳拒绝麦克风权限 |
| 家长功能（`parent_report.html` 的改动只是安全修复） | 首发不开放家长端；Electron 不出现家长入口 |
| iPad 安装 UI 在 Electron 中（`_install.*`、`practice_install.js`） | 只给 PWA 用；桌面渠道不渲染 |

> 按功能分组，不逐项计数。一个文件同时属于“必须适配”和“需要隔离”时，以需要隔离为准。112 个文件的权威清单用 `git diff --numstat 675e942 99a999b -- . ':!docs' ':!tests'` 生成。

## 3. 防止重复建设的硬规则（写进 D1）

1. Electron 不实现判分、草稿、轮次、归属、门禁，也不放任何本地题库副本。
2. 不另建“模拟学习桌”或“桌面专用页面”。桌面入口 `/practice/desktop/` 渲染的就是 `study_desk.page()`。
3. 渠道只能通过 `services/practice_channel.py` 决定；新增读名单的地方会让 `ChannelCensusTest` 失败。
4. 普通网页和小程序的行为由 `ChannelInvarianceTest` 和 `compat_baseline.py` 守住，D1 每个提交都要跑 `run_d0.sh`。
