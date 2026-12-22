> **D1.1 历史记录** · 对应交接提交 90551f35c61d。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path 桌面端 D1.1 主对话验收

2026-12-21，Mac arm64。**本阶段通过，限隔离开发环境。** 本次验证 Electron 外壳、单主窗口与真实学习桌首页。登录使用合成学生和现有应用入口 `/practice/app/`，服务端没有授予桌面资格。测试名 Sage Path Lab 仅在开发环境使用。

## 验收结果

| 项目 | 主对话复查 |
| --- | --- |
| 来源与构建 | PWA-2H 导航树的 377 个改动路径与两代清单一致。核对了 56 份产品摘要，另按原清单复核 3 条听力修订与 12 条导航变更。验前验后 377 个文件内容摘要未变。桌面依赖锁 154 项均有完整性字段，直接依赖与实装一致。临时目录重编译的 5 个 JS 与运行版逐字节一致。 |
| 真实页面 | Electron 45.8.2 在隐藏窗口提交一次登录表单。检查新版学习桌就绪、本人标识和指定合成任务。两次恢复窗口均无需重新登录。退出后历史不能回到原学习桌，重访仍要求登录，进程重启后内存标记清空。 |
| 窗口与异常 | 重复启动保留单窗口。关窗后分别派发 activate 事件和启动第二进程，均恢复一个窗口。启动时离线和连接后停服均显示内置重试页，恢复服务后点击重试返回真实登录页。 |
| 隔离 | 主进程拒绝缺少批准、非回环源和不匹配的父进程。渲染器沙箱启用，越界导航及重定向、弹窗、扫码请求、通知与下载被拦截。备用端口连接、落盘下载、交卷与模考均为零。4 份子进程报告收齐，后端非回环连接尝试、微信调用、端口与进程残留均为零。 |
| 兼容 | 独立复跑原网页和小程序模拟矩阵，13 种配置 × 4 类学生 × 4 个接口，共 208 次读取通过。专项测试共 41 项，32 通过，9 项桌面服务端规格仍跳过。 |

[执行记录及安装方式](README.md) · [脱敏结果](evidence.json)。主对话在执行版和清理命令更新后的最终版各用全新临时 HOME、TMPDIR 和离线 npm 执行 `npm test`、`npm run test:mac`。6 组单测全过，`D11_PASS` 的 JSON 与 `evidence.json` 的 `electronAcceptance` 对象完全一致，并收到 `D11_CLEAN_EXIT`。Ruff 检查和格式、Node 与 Bash 语法、`git diff --check` 均通过。

桌面工作树根目录下的源码与验收驱动摘要，便于在未提交状态下重新核对。期望值为 `32585f3baabed4d51d9763b01e31a0143f16d27bc4a5c37c712674932d5ce600`。

```zsh
cd /ORIGINAL_TREE/d1-1
((cd desktop && shasum -a 256 package*.json forge.config.cjs tsconfig.json src/main/*.ts test/*.cjs); (cd docs/reviews/student-practice-w6-20261218/d1-1 && shasum -a 256 *.py *.cjs *.sh)) | shasum -a 256
```

## 兼容检查复跑

仅在仍保留完整覆盖层的本机候选树运行。临时快照沿用 2H 原有的兼容测试运行器，与桌面启动器的精简快照分开。

```zsh
cd /ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import os, pathlib, subprocess, tempfile, sys
os.umask(0o077)
u=pathlib.Path.cwd()
p=sys.executable
with tempfile.TemporaryDirectory(prefix='sp-d11-compat.',dir='/private/tmp') as d:
    t=pathlib.Path(d)
    (t/'home').mkdir()
    (t/'temp').mkdir()
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(t/'home'),TMPDIR=str(t/'temp'),LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8', GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=p,PYTHONDONTWRITEBYTECODE='1')
    def run(*args, cwd=u):
        r=subprocess.run([p,'-B',*args],cwd=cwd,env=env,capture_output=True,text=True,timeout=180)
        for line in (r.stdout+'\n'+r.stderr).splitlines():
            if line.startswith(('Ran ','OK','FAILED','PRIVATE_CONFIG_OK','CHANNELS_OK','TEMP_REMOVED','MINI_BASE_URLS_FIXED','ERROR:','FAIL:')): print(line,flush=True)
        r.check_returncode()
    run('docs/reviews/student-practice-pwa2-20261219/2h/channels/run.py')
    run('docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py','export','--source',u,'--worktree','--dest',t/'snapshot')
    run('docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_practice_standalone_scope_app','tests.test_practice_install_app','tests.test_practice_channel_isolation_app','tests.test_pwa2g_isolation_app',cwd=t/'snapshot')
assert not t.exists()
print('D11_COMPAT_CLEAN')
PY
```

## 验收边界和下一步

- 仅测真实 Electron 隐藏窗口。未实测可见窗口聚焦、程序坞、Finder 双击、安装包、扫码、真实账号、交卷或复盘。未签名、分发、部署，Windows 与 iPad 均未操作。
- `d0/CHANNEL_ISOLATION.md` 第 10 节把服务端 `entry` 也称为 D1.1。此项仍未实现。后续经授权先核对候选树 `tests/test_practice_channel_isolation_app.py` 第 462、479 行等处的 `/api/practice/library`，实际 `api/study_desk.py` 第 108 行及 `static/js/desk_v2_library.js` 第 211 行需要科目路径。应先确认测试命中真实路由，避免将 404 误判为资格检查结果。
- 在桌面专属入口和学生资格通过独立验收前，勿扩大测试入口的允许路径或启用扫码。后续阅读、交卷和精读复盘沿用既有服务端。
