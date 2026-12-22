> **D1.2 历史记录** · 对应交接提交 39b476ed0b9d。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path 学生桌面端 D1.2 本机自验

2026-12-21，北京时间。工作树 `/ORIGINAL_TREE/d1-2`，分支 `codex/sage-d12-entry-20261221`，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`。未设上游，未提交。主对话已独立复跑，见[主审报告](MAIN_REVIEW.md)。

[渠道约定](../d0/CHANNEL_ISOLATION.md) · [继承来源](inherited.json) · [本树清单](files.json) · [匿名结果](evidence.json)

## 验收结果

| 检查 | 结果 |
| --- | --- |
| 私有 Flask 运行器 | 157 项，152 通过、5 项未声明能力按设计跳过。旧九项中 entry 一项和 eligibility 三项通过。另有四项来源及账号隔离测试和一项只读回归 |
| 旧网页、W5、PWA 和模拟小程序 | 原 2H 对照脚本从 D1.2 根目录导出本树。13 种配置 × 4 种学生 × 4 个接口，208 次模拟小程序读取通过。普通站带标记也维持原行为 |
| 只读对照 | 同一账号两次查看首页及七个数据地址，SQL 监听未见增删改。缺链接的听读任务、精听、已交卷未复盘及进行中的模考均保留。学生之外的记录不出现，响应无业务链接。切回普通站仍补齐两条链接并只建一份草稿 |
| Node 与构建 | Node 25.6.1，网页与客户端脚本 73/73、桌面策略 7/7。离线检查依赖，TypeScript 构建通过。普通应用的可点链接和桌面静态文本分别断言 |
| Electron 45.8.2 arm64 | 两轮全新临时目录、真实隐藏窗口，结果相同。只在桌面名单的学生完成账号登录、本人任务、退出、匿名重访。只在 PWA 名单的学生收到 403，未读取学习数据，可退出。实测头部高度、日期位置与菜单 |
| 隔离清理 | 每轮 4 份后端子进程报告齐全。外呼尝试、微信调用、备用端口连接、扫码行、交卷、模考会话、下载落盘和残留进程均为 0。端口关闭，临时目录移除，PWA 源树快照不变 |

## 在本机复跑

须保留已核验的只读 PWA-2H 树、日用树的虚拟环境解释器和本树独立的桌面依赖。依赖只从 D1.1 的 `desktop/node_modules` 复制一次，未改其源码、锁文件或构建目录。以下命令均在本树执行。两个 Node 命令都使用私有 HOME，禁止在线安装。

```bash
set -euo pipefail
umask 077
cd /ORIGINAL_TREE/d1-2
T=docs/reviews/student-practice-w6-20261218/d1-2
B=/ORIGINAL_TREE/daily/.venv/bin
D=/ORIGINAL_TREE/d1-1
if test ! -e desktop/node_modules; then cp -R "$D/desktop/node_modules" desktop/; fi
"$B/ruff" check --no-cache "$T" services/{practice_access,practice_channel}.py api/{practice_install,practice_desktop,study_desk,__init__,practice_history,mock_exam_review}.py tests/test_practice_{channel_isolation,desktop_readonly}_app.py
"$B/ruff" format --check --no-cache "$T" api/practice_desktop.py services/practice_channel.py tests/test_practice_desktop_readonly_app.py
for f in "$T"/*.sh; do bash -n "$f"; done
for f in "$T/driver.cjs" desktop/test/policy.test.cjs static/js/{desk,desk_v2,desk_v2_rail,practice_account}.js tests/test_practice_desktop_home.js; do node --check "$f"; done
git diff --check
bash "$T/backend.sh"
bash "$T/node.sh"
(
  tmp=$(mktemp -d /private/tmp/spd12-npm.XXXXXXXX)
  trap 'rm -r -- "$tmp"' EXIT
  cd desktop
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$tmp" TMPDIR="$tmp" \
    npm_config_userconfig=/dev/null npm_config_cache="$tmp/npm" npm_config_update_notifier=false \
    npm_config_offline=true electron_config_cache="$tmp/electron" npm run test:mac
)
```

检查退出码、`CHANNELS_OK`、两处 `PRIVATE_CONFIG_OK`、五项 `DEFERRED`、`D12_BACKEND_CLEAN`、两组 Node 的失败数与跳过数均为 0，以及 `D12_PASS`、`D12_CLEAN_EXIT`。已编译时可单独运行 `bash "$T/run.sh"`。比较 `D12_PASS` 后的对象与 evidence.json 的 electronAcceptance。检查清单时用以下命令，清单本身不参与摘要。

```bash
/ORIGINAL_TREE/daily/.venv/bin/python -IB - <<'PY'
from pathlib import Path
import json, hashlib, subprocess
p=Path('docs/reviews/student-practice-w6-20261218/d1-2/files.json')
rows=json.loads(p.read_text())['files']
current={s[3:]:s[:2] for s in subprocess.check_output(['git','status','--porcelain','-uall'],text=True).splitlines()}
assert set(current)==set(rows)|{str(p)}
for name,row in rows.items():
    assert current[name]==row['status']
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==row['sha256'], name
print('D12_FILES_OK',len(current))
PY
```

## 实现与隔离

- Flask 仅接受显式注入、严格开启的单个 HTTP 回环主机和端口。标记从桌面包版本生成，精确匹配 SemVer。每次数据请求都验证活跃学生、档案、课堂限制和独立名单。普通主机忽略桌面头。只在本次请求存放准入结果，未增加环境变量读取、持久会话标志或表结构。
- 专属入口 `/practice/desktop/` 复用账号密码表单和原会话清理，登录与登出固定回此入口。无扫码控件、脚本、票据或微信请求。普通手机 scan、confirm、cancel 无凭证仍返回原 401，桌面浏览器 create 关闭。首页复用新版模板和渲染器，只显示学习摘要。窗口只允许首页、账号登录和专属退出，五项读取与界面资源。两科目录只在服务端用合成 JSON 验证单元和题量，窗口不开放目录、作答和复盘。
- `backend.sh` 在 D1.2 根使用原私有测试运行器和工作树导出，先验原 2H 检查脚本摘要。两个运行器均在空环境与临时库内运行。历史普通网页扫码测试也是隔离模拟。桌面只读测试独立创建合成模考与历史，Electron 旅程不创建这些记录。
- `candidate.py` 借用只读 2H 的隔离工具，检查其 377 项状态、工具与 56 份产品摘要。服务端、模板和脚本按白名单直接从 D1.2 工作树复制，包含本次未跟踪模块并逐个比对，合计 444 份，含仅临时导入的 5 份 UI 资源。继承配置仅作文件校验。PWA-1 子进程先注入隔离配置、临时 SQLite、合成身份与任务、阻断外呼并模拟微信。没有在工作树直接导入应用。
- `check.py` 监督单实例、关闭重开、断网和恢复，`driver.cjs` 在真实主进程检查渲染沙箱、请求头覆盖、同源越界、跨源重定向、权限与下载拦截、无显示与聚焦。登录数据经标准输入送入临时进程，不保留原始日志。Electron 仅在批准的回环源注入一个桌面标记，固定内置重试页不加头。
- 调试时曾遇到临时静态目录恢复失败、请求头处理误拦离线页和测试摘要解析漏识别带文档字符串的跳过项。已分别修复并整组复验。主审指出的手机取消路由名、两个 GET 写入点和只读页面样式均已修正。只读反例在修前能检出作答凭据。

## 边界

本机自验与主审复验通过，主审另跑 `run_d0.sh` 的 63 项检查。没有用个人浏览器、真实账号、生产或局域网站。未验证可见窗口交互、真实设备、完整考试和打包版。暂停、最低版本、扫码和后续双名单能力未声明。未改小程序、数据库结构、题库、判分、额度或部署链，未提交、推送、合并、签名、部署或发布。
