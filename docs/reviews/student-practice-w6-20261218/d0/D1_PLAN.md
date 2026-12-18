# W6 D1 · Electron 正式工程施工方案

**原则**：
- D1 写出来的就是将来正式发布的工程。
- 业务全部沿用 W0–W5 的服务端代码（见 INVENTORY.md §1）。
- 不另建模拟学习桌，不放本地题库副本，不在客户端实现判分、草稿、轮次、归属。

本文件只是方案，D0 不执行其中任何一步。

## 1. 工程位置与目录

**建议**：桌面外壳放进独立的私有仓库 `studytracker-desktop`（Electron Forge + TypeScript），Mac 和 Windows 共用这一个工程。本仓库只接收服务端的渠道代码和测试。
- 好处：外壳的发布节奏、构建产物、更新源与网站部署链路（push main 即部署）完全分开，互不影响。
- 新建仓库需要负责人授权（D1 开工条件 S2）。
- 如果负责人更想放在同一个仓库，就用顶层 `desktop/`。CI 加路径过滤，避免触发后端部署。

```
studytracker-desktop/
  package.json            # productName、version；engines.node 22
  forge.config.ts         # makers: dmg(arm64,x64)、squirrel(win x64)；不配签名
  src/main/
    identity.ts           # 冻结的标识（§2），生产构建不可覆盖
    window.ts             # 单实例、单主窗口、尺寸记忆、全屏
    navigation.ts         # 源白名单、外链确认、禁止新窗口
    permissions.ts        # 默认全部拒绝（含麦克风/摄像头/定位/通知）
    channel.ts            # 只对应用源注入 X-StudyTracker-Client
    session.ts            # 固定分区 persist:studytracker、清理与登录恢复
    update.ts             # 版本检查；Windows 用 Squirrel，下次启动生效；Mac 提示下载
    offline.ts            # 本地离线页（不缓存任何题目）
  src/preload/bridge.ts   # contextBridge：只暴露 version()、openExternal(url)
  src/static/offline.html
  test/
    identity.spec.ts      # 断言 §2 标识不变
    e2e.spec.ts           # Playwright _electron：对 isolated_env 起的本机服务跑阅读闭环
```

## 2. 应用标识与用户数据目录（D1 第一天冻结，需负责人确认名称）

一旦学生装上，这几项就不能再改。改了会让会话失效，并让未交的本地草稿“消失”：草稿还在旧目录里，但新版本找不到（I5、I6）。

| 项 | 建议值 | 说明 |
|---|---|---|
| productName / 显示名 | `Sage Path 学习桌` | 与 W5 PWA 名称一致 |
| Mac bundle id | `xin.studytracker.desk` | 反向域名，用现有站点名，不需要新域名 |
| Windows AppUserModelID / Squirrel name | `xin.studytracker.desk` / `SagePathDesk` | Squirrel 按用户安装，不需要管理员权限 |
| 会话分区 | `persist:studytracker` | 草稿（localStorage）与 cookie 都在这里 |
| userData | Mac `~/Library/Application Support/Sage Path 学习桌/`；Win `%APPDATA%\Sage Path 学习桌\` | 由 productName 决定，所以 productName 必须冻结 |
| 服务基址 | 生产构建写死 `https://studytracker.xin` | 开发构建允许 `--server http://127.0.0.1:<port>`，生产包里编译时删除 |
| 渠道请求头 | `X-StudyTracker-Client: desktop/<version>` | 见 CHANNEL_ISOLATION.md §2 |

`test/identity.spec.ts` 断言上表的每一项，任何修改都会让 CI 失败。

## 3. 窗口、导航与权限

- **窗口**：
  - `app.requestSingleInstanceLock()`：第二次启动时聚焦已有窗口。
  - 只有一个主窗口，最小尺寸 1024×700，记住位置和尺寸；模考页允许全屏。
- **安全基线**：
  - 关闭 `nodeIntegration`，开启 `contextIsolation`、`sandbox`、`webSecurity`；
  - 设置 `setWindowOpenHandler` → deny；`will-navigate` 只允许应用源下的 `/practice`、`/listening`、`/reading`、`/exam`、`/login`、`/logout`、`/static`、`/api`、`/mock-review` 前缀；
  - 其他链接确认后用 `shell.openExternal` 打开。
- **权限**：`setPermissionRequestHandler` 一律拒绝；`fullscreen` 例外（首发不开放托福口语，麦克风拒绝）。
- **考试防护（I1）**：
  - 外壳在考试页（按 URL 判断 `/exam/`）不弹窗、不抢焦点，也不显示更新提示；
  - 更新提示只出现在学习桌首页。
  - 这样 `exam_guard.js` 上报的失焦事件里，不会有外壳造成的记录。

## 4. 登录与恢复

- 启动后加载 `/practice/desktop/`：
  - 会话有效时显示学习桌；
  - 会话无效时服务端 302 到 `/login?next=/practice/desktop/`，提供账号密码和扫码登录。
- **扫码**：沿用 W4 的流程。请求行记录 `channel=desktop`；只有发起扫码的这个客户端能完成登录（已有测试）。
- **换号**：`practice_account.js` 检测到身份变化时，跳回模板注入的 `home`（桌面渠道是 `/practice/desktop/`），不再写死 `/practice`。
- **断网**：
  - 启动时断网，显示本地离线页（不含任何题目），点重试后重新加载；
  - 答题中断网，沿用 W1 的回执和重试机制（`practice_resume.js`）。
- **渲染进程崩溃**（`render-process-gone`）：提示后重新加载。草稿在分区的 localStorage 里，不会丢。
- **退出登录**：走 `/logout`（`web_session.end()`），清理范围与网页一致。外壳不另外清理 cookie。

## 5. 安装包（暂不购买签名证书）

| 平台 | 产物 | 未签名的影响 | 对策 |
|---|---|---|---|
| Mac | DMG，arm64 和 x64 各一个 | Gatekeeper 拦截首次打开 | 下载页图文说明：右键“打开”，或在“系统设置 → 隐私与安全性”里点“仍要打开” |
| Windows | Squirrel `Setup.exe`（按用户安装） | SmartScreen 提示“无法识别的应用” | 说明：点“更多信息”，再点“仍要运行”；受管电脑如果拦截 AppData 下的程序，就退回网页版 |

**下载位置**：用现有站点的下载页（不配置新域名），安装包放在境内对象存储。下载页、安装包上传、提审都属于 D3，不在 D1 范围。

## 6. 更新机制

- **服务端**：`GET /practice/desktop/version`（D1 新增，不写库），返回 `latest`、`minimum`、各平台下载地址。
- **Windows**：用 Squirrel.Windows 自动更新（不要求签名）。后台下载，**下次启动生效**，从不自动重启。
- **Mac**：未签名的应用不能用 Electron 内置的 `autoUpdater`（Squirrel.Mac 要求代码签名）。所以只在学习桌首页提示“有新版本”，点击后打开下载页。
- **强制升级**：客户端版本低于 `minimum` 时，服务端对桌面渠道只返回升级页（`PRACTICE_DESKTOP_MIN_VERSION`）。普通网页和小程序不受影响。

## 7. 首批代码改动清单（D1；每项单独提交、可单独回退）

服务端（本仓库，全部默认关闭；关闭时 `run_d0.sh` 必须全绿）：
0. **先修 C1**（D0 发现的兼容问题）：方案、预演证据和验收清单见 `C1_FIX_PROPOSAL.md`（D0.1）。**单独提交，经 Codex 验收后才能进行后面各项。**
   - `practice_attempt_reporting` 中 `wrong_count` 和 `wrong_details` 恢复主线语义（含未答），另外新增 `answered_wrong_count`、`blank_count`、`blank_details`；
   - `tasks.html` 改读新字段；
   - 改完后 compat 退出码变为 0，`tests/test_practice_c1_legacy_contract_app.py` 去掉 4 个 `expectedFailure`，同步修改 `run_d0.sh` 的期望值。
1. `services/practice_channel.py` 与 `PRACTICE_DESKTOP_*` 配置。`DesktopChannelSpecTest` **按能力逐项启用**（`CAPABILITIES`，顺序 entry → eligibility → pause → min_version → qr → dual_list，见 `CHANNEL_ISOLATION.md` 第 10 节），每声明一项能力单独提交。
2. `api/study_desk.participant` 和 `api/practice_install.eligible` 接入渠道；更新普查清单。
3. `api/practice_desktop.py`：`/practice/desktop/`、`/practice/desktop/version`、健康检查；模板注入 `home`，替换写死的 `/practice/app/` 和 `/practice`（desk.js、desk.html、login.html、practice_account.js、practice_install.js）。
4. 桌面渠道下隐藏托福入口和安装入口。
5. 扫码请求行加 `channel` 列（只增），资格按渠道判定，小程序能力字段改为“任一渠道”（对应能力 `qr`，`CHANNEL_ISOLATION.md` 第 7 节）。

桌面仓库：
1. Forge + TypeScript 脚手架，加 `identity.ts` 与 `identity.spec.ts`（§2）。
2. `window.ts`、`navigation.ts`、`permissions.ts`、`channel.ts`、`session.ts`、`offline.ts`。
3. `test/e2e.spec.ts`：用 `isolated_env.py serve --worktree --flag PRACTICE_DESKTOP_ENABLED=1 --flag PRACTICE_DESKTOP_USER_IDS=<合成学生>` 起本机服务。Playwright 启动 Electron，跑通“登录 → 学习桌 → 剑桥阅读一篇 → 交卷 → 回执 → 重启后会话恢复”。
4. `update.ts`：只实现版本检查和提示。Squirrel 的打包验证放到 D3。

## 8. D1 不做的事

签名、公证、下载页、真实更新源、正式域名、小程序发版、生产开关、托福、家长端、iPad 改动。
