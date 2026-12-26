# 第六轮复跑说明

从仓库根运行。审阅提交只新增本目录。不要用该分支发布。本轮在 Mac arm64 的独立工作树完成，Python 3.13、Chromium 149、Electron 45.8.2。假定本地已有依赖、ffmpeg 和 ffprobe。所有业务用例均使用临时合成数据。无需站点配置、备份或真实录音。

```bash
R=docs/reviews/web-practice-release-20261224/codex-review-6
export PRACTICE_PYTHON=/absolute/path/to/project/.venv/bin/python
git merge-base --is-ancestor f1160de9 2f389aa2
git rev-list --left-right --count f1160de9...2f389aa2
git diff --name-only 856b934e 2f389aa2
git show --cc 414951c7
git diff 45a0571d f1160de9
git diff 9793520c 414951c7
git show d6e7c794
git show 856b934e
git log --oneline ee431fa1..2806e223
git log --oneline 5b7820ec..32498a63
```

## 正向对照

```bash
bash "$R/timing.sh" controls
bash "$R/timing.sh" dev-controls
node --test tests/test_{practice_shell,practice_resume,practice_redo,practice_server_draft,exam_reading_restore,listening_draft_restore,exam_last_seconds,desktop_exam_last_seconds}.js
"$PRACTICE_PYTHON" -IB "$R/paper_roles.py"
```

- controls 109 + 41 通过，dev-controls 167 通过，JS 175 通过。两组后端测试含重复模块。独立角色矩阵 16 条断言通过。
- 首次精简导出缺少写作、听力机经和整套模拟题库，影响 5 项。完整命令用 [synthetic_library.py](synthetic_library.py) 按用例要求构造同结构合成素材，重新运行整组，没有读取实际题库。这验证加载、任务和判分路径，不能用于核准真实材料。
- Python 控制组及新反例用临时目录中导出的代码，私有运行器注入临时配置、SQLite 并阻断外联。录音与作废的测试状态只存在于合成夹具。角色和周报脚本直接使用检出的源码和内存库，避免在日用目录执行。运行器不需要直接启动网站。

## 反例

以下命令要分开执行。**预期失败表示复现了问题**，应核对实际断言，不能把依赖缺失或环境报错算成复现。修复后应逐项通过。需要换待测版本时，给 timing.sh 或 drafts.sh 追加已提交的候选 SHA。baseline 始终测试线上参照。直接调用的 Python 脚本按当前工作树代码执行。

| 命令 | 在被审版观察到的结果 |
| --- | --- |
| `bash "$R/timing.sh" baseline` | W1，网页 2 项失败 |
| `bash "$R/timing.sh" receipts` | W1，网页和桌面共 3 项失败 |
| `bash "$R/timing.sh" recording-and-void` | DEV-2 两项、DEV-3 写忙一项失败，DEV-3 正常写入对照通过 |
| `bash "$R/timing.sh" preflight` | W5，完整预检入口 4 项失败，另一套卷仍在做的对照通过。使用临时模拟服务、伪进程目录和日志，检查前后核对源库字节 |
| `"$PRACTICE_PYTHON" -IB "$R/gate_cases.py"` | W5，分项观察脚本退出 0，只打印合成结果。无来源与带来源的登录缺口分别计 0 和 1 人 |
| `"$PRACTICE_PYTHON" -IB "$R/owner_check.py"` | W3，使用主线同步函数和候选归属判定。原无明确归属，保存后错误归入第一份同名档案，断言失败 |
| `"$PRACTICE_PYTHON" -IB "$R/parent_namesake.py"` | W4，独立周报渲染出现另一档案的任务和备注，断言失败 |
| `"$PRACTICE_PYTHON" -IB "$R/parent_namesake.py" --linked` | P2，关联作业合计为 2 份、50 分钟，断言失败 |

## 浏览器草稿

```bash
export PW=/absolute/path/to/node_modules/playwright
export CHROME=/absolute/path/to/chromium-executable
bash "$R/drafts.sh" legacy
bash "$R/drafts.sh" order
bash "$R/drafts.sh" order f1160de9
```

本轮 Playwright 1.65.2。浏览器请求在本地拦截，通过标准输入输出交给临时 Flask 测试客户端。无站点监听，无真实账号。legacy 对照使用早期无回执模板和当前模板。听读各 4 项通过，覆盖保持当前答案、当前版正常回执、恢复旧答案及编辑后再恢复。order 使用第一批模板及指定版本模板，服务端为指定版本。两个版本各 2 项失败。每次均先断言新稿已到达，再核对同一浏览器的顺序，最后以空本地存储模拟换设备。此处页面启动的 Python 客户端可返回 OK，最终断言在 Node，需检查 shell 退出码。

## Mac 桌面回归

```bash
bash "$R/mac_smoke.sh"
```

在没有本地配置、数据库或站点运行目录的干净检出中使用与桌面锁文件匹配的 Mac 依赖。适配脚本只在临时目录调整测试启动路径、客户端资料位置和窗口可见性。使用原本的服务和场景，检查五次 LAB_OK 与 D112_CLEAN_EXIT。换卷、暂停、考试中暂停、听读跨端、单词跨端已跑两轮，均通过。窗口处于隐藏状态，无法验证原生全屏控件。禁止将临时客户资料、原始日志或截图随报告上传。
