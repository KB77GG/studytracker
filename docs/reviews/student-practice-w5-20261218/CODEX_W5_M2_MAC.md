# W5 M2 安装验收报告与桌面启动复查

2026 年 12 月 18 日（北京时间） · 待测代码 `5359d30684f93561e55c3f60358030ee342244c3` · macOS 27.0.1 · Google Chrome 159.0.8154.108

**桌面图标启动尚未验通。** 在受限 Mac 环境下，Chrome 能登记安装，默认启动进入浏览器，随后“在应用中打开”可进入独立窗口。指定直接启动独立窗口时，学习桌和极简对照应用都打开后关闭。Chrome 两次报告无法写入应用启动快捷方式，临时目录里没有生成应用包。没有实际点击系统图标或程序坞图标。当前证据不能判定普通学生的 Mac 也会失败。

本次仅交叉审阅。开发止于 W5。不改产品代码、权限或部署，不操作正式服务、微信账号和用户数据。测试仅在回环地址、临时数据库、临时浏览器配置和合成身份中进行。

## 请优先回答的三个问题

1. **安装登记和系统快捷方式是否都成功？** 核对 Chrome 的 `PWA.install`、`PWA.getOsAppState`、实际生成的 macOS 应用包与写入范围。检查自动化安装的默认显示模式与用户通过原生安装弹窗安装之间可能存在的差异。
2. **独立窗口在哪一步关闭？** 比较 `PWA.launch` 默认行为、`PWA.changeAppUserSettings` 指定 `standalone` 后的启动、浏览器中 `PWA.openCurrentPageInApp` 三条路径。关注页面或目标是否被替换、macOS 启动器能否建立、应用清单与图标加载、登录跳转、作用域和关停回退。区分实测、推断和缺失证据。
3. **下一步最小验证是什么？** 极简对照不依赖学生登录或业务脚本，但与学习桌共用同一来源、浏览器配置、写入限制和两张图标。二者均失败，无法排除共用图标或自动化环境的影响。请给出一次只改变一个变量的对照方法，保留写入隔离，避免触碰日用应用目录和程序坞。如确有产品问题，给出文件位置、最小修复建议及回归边界，先报告再决定是否动代码。

无 macOS 图形环境时，请做静态审阅并明确列出未测项。Linux Chromium、WebKit 模拟和 `--app=URL` 都不能证明 macOS 桌面图标启动成功。

## 优先复现桌面启动问题

从包含上述提交历史的仓库根目录运行。使用装有项目依赖的 Python 虚拟环境、Node、Playwright、系统 Chrome、支持 `sandbox-exec` 的 Mac 图形会话。本轮使用 Python 3.13.3、Node 25.6.1、Playwright 1.62.1。脚本从固定提交归档到临时目录运行，拒绝已有业务配置和数据库。若使用外部依赖目录，请提前把 `PRACTICE_PYTHON` 设为解释器绝对路径，`NODE_PATH` 设为包含 Playwright 的绝对模块目录。

```bash
J=docs/reviews/student-practice-w5-20261218
export PRACTICE_PYTHON="${PRACTICE_PYTHON:-$PWD/.venv/bin/python}"
export NODE_PATH="${NODE_PATH:-$PWD/node_modules}"
P="$PRACTICE_PYTHON"
git cat-file -e '5359d30684f93561e55c3f60358030ee342244c3^{commit}'
node -p "require('playwright/package.json').version"
"$P" -B "$J/w5_m2_shortcut.py"
```

**本次实测退出码为 1。** 只有以下关键事件同时出现才与本次现象一致。解释器、依赖、图形会话、系统不符或缺少 Git 历史导致的失败须单列。

```text
chrome 159.0.8154.108
control registered
Chrome could not write shortcut for app shim.
control standalone opened true alive false
control browser opened true alive true
control page present 1
control removed
Chrome installability []
PASS manifest, identity, narrow scope, no service worker/cache
Chrome could not write shortcut for app shim.
direct standalone opened true alive false
direct temporary application bundles 0
direct temporary app removed
```

Chrome 原始诊断短句为 `Could not write shortcut for app shim.`。上面的工具输出做了归一化，未保存原始浏览器日志。极简对照启动约 2 秒后检测，学习桌约 3.2 秒后检测。应用包数只统计本轮临时目录。常规写入限制、个人浏览器配置和系统程序坞权限均保持不变。

| 查看位置 | 用途 |
|---|---|
| [w5_m2_shortcut.py](w5_m2_shortcut.py) | 额外设置临时用户目录、筛选 Chrome 日志并统计应用包。该入口独立于二维码识别器与 FFmpeg |
| [w5_m2_mac.py](w5_m2_mac.py) 与 [w5_m2_mac.cjs](w5_m2_mac.cjs) | `prepare`、`controlProbe`、`directProbe`、`m2`。区分自动化直接启动和“在应用中打开” |
| [run.py](run.py) 与 [browser.cjs](browser.cjs) | 原有回环测试服务、临时用户目录、写入限制与安装检查。诊断脚本只在临时归档中组合测试逻辑 |
| [安装入口和清单](../../../api/practice_install.py)、[安装前端](../../../static/js/practice_install.js)、[学习桌](../../../templates/practice/desk.html) | 对比 `id`、`scope`、`start_url`、登录返回地址及两种显示模式。清单作用域是 `/practice/app/`，具体试卷和登录可能在范围外 |

## 验收结果

| 路径 | 结果与证据 |
|---|---|
| 安装、浏览器模式与切入应用 | 首轮最终脚本跑两轮，每轮启动 4 次，默认进入浏览器。前 3 次通过“在应用中打开”进入独立窗口，合计 6/6。第 4 次验证关闭功能后的原网页。核对过 `display-mode: standalone`，没有点击原生安装弹窗 |
| 完全退出后重开 | 同一临时 Chrome 配置连同浏览器进程完全退出两次，安装仍登记，两次都需要登录。模拟扫码与密码重登各一次，均看到更新后的版本标记和本人上轮机经草稿。没有自动交卷 |
| 断网与恢复 | 听读断网时计时继续，已填答案保留，取消交卷后可继续。两次用 12 秒合成 MP3 验证本机 HTTP 206、静音播放、已缓冲片段断网继续、恢复后跳转与续播。未测真实长音频与听感 |
| 离线冷启动 | 临时服务在响应前断开连接，显示浏览器错误页，未见学生信息、任务、输入或登录码。恢复后手动重开成功。未新增离线资源包 |
| 关闭开关与卸载 | 关闭功能后返回原练习中心。完全退出后，未登录用户经原网页账号入口正常登录。卸载再重启核实登记已移除，原网页可用 |
| 扫码代码联测 | 用页面二维码像素、确认页代码、模拟摄像头和临时服务验证核对码、取消、刷新、确认和返回。早期单独使用 OpenCV 曾有一张刷新码未识别，未保留图片。最终两轮的 4 张新码均由 Apple Vision 与 OpenCV 读出。未验证实体手机或微信 |
| 词汇学习 | WebKit 26.5 触控模拟，答错、订正和再测后首答 1/2。模拟次日 08:00 复习，820×1180 与 1180×820 互换，未见横向溢出。刷新保留输入及反馈，复习 1/1，仅一份原任务结算，六类原始记录快照未变 |
| 雅思模考 | 浏览器验证进入模考准备页。另用合成试卷在 Flask 内分别跑手动交卷和模拟到时交卷，验证听读重登恢复、计时、重复提交、成绩和复盘。听力 30/40 为 7.0，阅读 35/40 为 8.0，听读综合 7.5。未实测整场时长或写作 |
| 网页与小程序兼容 | 相对 W5 前 `4b572167`，关闭安装功能 34 组、开启 31 组请求结构无差异，包含旧小程序入口。另有 66 项隔离测试通过。没有在正式站或已发布小程序上验证 |

## 其他复跑入口

下列命令沿用上面的环境变量，分别执行。Mac 主流程还需要 Apple 命令行开发工具、Vision、NumPy 与 OpenCV，冷启动音频验证需要 FFmpeg。WebKit 需有与 Playwright 匹配的浏览器，非默认安装目录可指定 `PLAYWRIGHT_BROWSERS_PATH`。不使用日常浏览器配置，不上传生成的临时文件。

```bash
# 直接启动的另一入口，保留上次未通过的结论
"$P" -B "$J/w5_m2_mac.py" --direct
# 已安装应用和模拟扫码
"$P" -B "$J/w5_m2_mac.py"
# 同一安装跨 Chrome 进程重开，音频、回退、移除
"$P" -B "$J/w5_m2_restart.py"
# 早期 --app=URL 对照，无图标安装
bash "$J/w5_cold_start.sh"
# 词汇 WebKit 与模考 Flask
bash "$J/w5_m2_words.sh"
"$P" -B "$J/w5_m2_exam.py"
# 既有兼容检查与相关隔离回归
"$P" -B "$J/codex_w5_verify.py" --mode compat
"$P" -B docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_vocabulary_review_web_e2e tests.test_mock_exam_runtime \
  tests.test_mock_exam_runtime_routes tests.test_mock_exam_review_workflow \
  tests.test_miniprogram_web_practice tests.test_practice_install_app tests.test_practice_qr_login_app
```

新增 M2 脚本固定测 `5359d306`，本地修改产品文件不会自动进入这个归档。既有兼容脚本按自身规则比较当前 HEAD 与基线。远端 CI 不能代替 Mac 桌面复验。

## 仍需独立环境的部分

真实系统图标、实体 iPad、系统 Safari 和微信摄像头保留为待测。现有小程序与部分任务、音频地址使用正式服务。本轮不连接这些地址。后续如有独立测试条件，按[单账号真机清单](DEVICE_CHECK.md)另行安排。请勿把账号、二维码、凭据或个人设备路径写入公开报告。
