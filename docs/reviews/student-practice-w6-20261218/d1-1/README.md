> **D1.1 历史记录** · 对应交接提交 90551f35c61d。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path Lab · D1.1 Mac 隔离验收

本机开发版，名称与应用 ID 仅用于测试。真实 Electron 加载 PWA-2H 导航候选的 Flask 模板，入口固定为 `/practice/app/`。只验账号登录、新版学习桌和退出。没有启用桌面渠道、请求头、正式账号或正式域名。旧规格里的服务端 `entry` 仍待单独决策。

[脱敏实测](evidence.json) · [桌面工程](../../../../desktop/) · [原工程方案](../d0/D1_PLAN.md) · [原渠道设计](../d0/CHANNEL_ISOLATION.md)

## 在这台 Mac 复跑

桌面工作树和只读 PWA 候选均需保留在下列位置。依赖已装好，可在桌面树根目录执行这段命令。所有自动测试窗口都隐藏，运行过程中不需要输入账号或操作鼠标。

```bash
set -eu
cd /ORIGINAL_TREE/d1-1
D=docs/reviews/student-practice-w6-20261218/d1-1
B=/ORIGINAL_TREE/daily/.venv/bin
"$B/ruff" check --no-cache "$D"
"$B/ruff" format --check --no-cache "$D"
node --check "$D/driver.cjs"
bash -n "$D/run.sh"
git diff --check
(
  set -eu
  umask 077
  cd desktop
  t=$(mktemp -d /private/tmp/spd11-npm.XXXXXXXX)
  trap 'rm -r -- "$t"' EXIT
  clean_npm() {
    env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$t" TMPDIR="$t" \
      npm_config_userconfig=/dev/null npm_config_cache="$t/npm" npm_config_update_notifier=false \
      electron_config_cache="$t/electron" "$@"
  }
  # 仅首次安装或要重建依赖时取消下两行的注释。仅安装阶段需要公开网络。
  # clean_npm npm ci --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org
  # clean_npm node node_modules/electron/install.js
  clean_npm npm ls --depth=0
  clean_npm npm test
  clean_npm npm run test:mac
)
```

验收以退出码 0、6 组 Node 测试通过、`D11_PASS` 和最后的 `D11_CLEAN_EXIT` 为准。最后一行在移除本轮临时目录后才出现。已有构建只复验 Electron 可在桌面树根执行 `bash docs/reviews/student-practice-w6-20261218/d1-1/run.sh`。入口不会自动下载 Electron。缺安装时按上方两行显式安装。不要使用局域网站、个人浏览器或自行传入服务器地址。直接裸启动会拒绝运行。

## 验证链

1. `run.sh` 切到只读的 `/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker`，在空环境下借用日用树的虚拟环境解释器，使用 `-I -B`。不加载日用项目代码。每轮用权限 0700 的临时根目录。
2. `candidate.py` 检查分支、完整基线、377 个工作区路径及状态、验收工具摘要。按 `2g/candidate.json` + `2h/media/tablet-changes.json` + `2h-nav/navigation.json` 检查 56 个产品文件，在覆盖后再逐项比对。候选漂移时停止，不回退到 HEAD。仅将 D0 导出步骤限制为基线应用代码、模板和界面资源。含学习桌模板直接引用的 `_install.css`，不导出题库、录音、数据库或私有配置。候选覆盖保留在临时目录。
3. 使用 2G 的 `journey_check.AppOnly`、`pwa2a_check.overlay`、PWA-1 的隔离服务和 D0 外呼阻断。测试子进程注入临时 SQLite、合成学生和任务，保留八项新版开关。F6 仅保留 PWA 合成名单，清空 W5 名单并关闭扫码。登录回跳中的 `entry=qr` 是既有模板参数。测试确认扫码控件不存在。
4. `check.py` 只准本轮父进程发放的随机 IPv4 回环源。运行真正的 Electron 二进制，正式入口模块由 `driver.cjs` 在主进程中直接加载。另用 Electron 直接启动桌面包目录检查未配置、外站、错误父进程、重复启动。测试脚本在打包范围外，凭据仅经标准输入送入验收进程，无网页桥接、遥测、远程调试或原始日志落盘。
5. 验收检查系统渲染沙箱、独立内存会话、单窗、最小尺寸、无显示和焦点事件。真实表单只 POST 一次，核对新版标记、任务请求、本人标签与合成任务 ID。关窗后分别派发 Mac `activate` 事件和启动真实第二实例，恢复同一会话。点击实际账号菜单退出，检查历史和再访问。完整退出重新启动后内存标记消失。
6. 测试拒绝弹窗、跨源和同源越界、通知、下载、扫码请求。在临时服务停止后，同一端口短暂只发一个无内容的 302，目标为另一随机回环监听端口，断言未收到连接。另测服务未启动及已连接后停服。离线页仅含固定重试链接，服务恢复后点击该链接回到账号页。
7. 检查临时库交卷和模考会话均为零、下载文件为零、后端报告齐全、外呼与微信调用为零、进程和端口清理、PWA 树状态未变。不要保存原始页面、地址参数、输入数据或临时目录。

## 工程边界

- `desktop/src/main/` 管理启动批准、单实例、窗口、请求策略、会话及离线提示。CSP 只认可两份候选模板的固定内联脚本摘要。若模板变动，先复核脚本、源清单和测试，再更新摘要。未开放题目、其他业务页面和写操作，登录表单除外。
- `desktop/package.json` 保留 Forge 的 `package` 构建入口，`forge.config.cjs` 使用 `xin.studytracker.sagepath.lab`，只收编译后的主进程与包描述。本轮只读取配置，没有打包。已打包状态会拒绝此测试入口。禁止把本测试配置当作发行配置。
- 证据仅覆盖本机 Apple 芯片 Mac 开发运行时。没有通过实际点击程序坞或双击安装包复验，也未验证可见窗口焦点切换、正式桌面权限、扫码、做题、签名、Windows 或 iPad。后续由主对话复核 D1.1，再决定是否改动范围。
