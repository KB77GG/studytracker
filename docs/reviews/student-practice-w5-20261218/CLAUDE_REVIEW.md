# 学生学习桌 W4.3 与 W5 交叉审阅

本次请 Claude 先审阅并报告，不在本分支上直接修复。只覆盖学生刷题、背单词和模考。已有网页周报只读和教师后台属于兼容性检查，不给客户端增加家长功能。开发到 W5 为止。

## 审阅范围

| 对照 | 重点 |
|---|---|
| `57ef3c18` → `c43d5daa` | [原六项任务书](../student-practice-w4-20261217/CODEX_W4_3_TASK.md)和 [Claude 首次交付](../student-practice-w4-20261217/CLAUDE_W4_3_REPORT.md) |
| `c43d5daa` → `4b572167` | Codex 两轮 W4.3 补修，含机经任务归属、按次回看、扫码状态和自动化测试 |
| `4b572167` → `34f95693` | W5 试点安装、重新登录、换号、弱网提示和回归脚本 |
| `34f95693` → 当前提交 | 交接、真机清单和独立验证脚本 |

在干净的完整克隆中操作，保留旧库测试依赖的 `c070463f` 祖先。不要切换有本地修改的工作树。

```bash
git fetch origin refs/heads/codex/student-practice-w43-w5-review-20261218:refs/remotes/origin/codex/student-practice-w43-w5-review-20261218
git switch --detach origin/codex/student-practice-w43-w5-review-20261218
git log --oneline c43d5daa..HEAD
git diff --check c43d5daa..HEAD
git diff --stat c43d5daa..4b572167
git diff --stat 4b572167..34f95693
```

## 检查顺序

1. **旧客户的日常使用。** 先验安装开关默认关闭、桌面名单内外和旧网页。对照网页周报、教师正常布置及预览、学生作业提交、旧小程序今日任务、背单词和模考，不批量修改旧数据。
2. **作业归属和记录。** 同篇作业和自主练习互不改变草稿、成绩或已刷标记。两个标签换号、教师共享页切回学生、材料换版、作业改派等场景均须核对最终记录归属。已交不得改派，未开始的合法改派仍可完成。回看不增加次数。同一作业跨端同时提交仅记一次，主动新开一轮交相同答案独立计次。
3. **扫码。** 保留两端核对和手机明确确认。模拟不确定回包、已使用、取消、过期及离页后迟到的响应。只报告已确认的结果，保留核实途径。普通账号登录和课堂模式仍能正常使用。
4. **安装。** 入口由已有学习桌名单及独立开关共同决定。主动退出和密码输错后仍可按开关选择扫码。试点换号测试两种响应顺序，先核对真实落点，避免手动跳转掩盖错误。非试点、关停回原页面。安装增强加载慢或不可用时原任务仍能操作。任务未加载完成时不应声称已恢复。
5. **网页边界。** 仅 `/practice/app/` 为安装作用域，原登录和业务路径继续可用。无新离线题库、音频、答案、账号缓存或后台交卷。保留原有草稿策略。听读练习的弱网提示不应改变模考模板、计时、作答或交卷。

## 可复跑命令

仅限本地隔离副本、临时 SQLite、合成身份、回环服务和模拟微信。使用项目测试依赖及 Node 20 或更新版本。无需生产配置、真实账号或模型服务。确保完整 Git 历史可用，不加载真实环境文件。Python 使用已装好依赖的虚拟环境，以下路径可覆盖。

```bash
export PRACTICE_PYTHON="${PRACTICE_PYTHON:-$PWD/.venv/bin/python}"
export NODE_PATH="${NODE_PATH:-$PWD/node_modules}"
P="$PRACTICE_PYTHON"
H=docs/reviews/student-practice-w4-20261217
J=docs/reviews/student-practice-w5-20261218
git cat-file -e 'c070463f^{commit}'
bash "$J/check.sh" portable
"$P" -B "$J/codex_w5_verify.py" --mode compat --mode mock
```

以上检查不依赖浏览器。独立脚本从 Git 归档比较 `4b572167` 和当前 HEAD，工作区未提交修改不参与此对照。关停时对照 34 组，开启后对照 31 组非安装请求，检查状态、禁缓存标记、页面路径、表单和 JSON 结构，不比较个人数据值。完整模考组应保持 115/115。各组有重叠，不相加。

使用已安装 Playwright 的 Node 环境和对应浏览器继续复验。下列两个 Chromium 命令核对 W4.3 的独立提交和最终交付。若只有系统 Chrome，可用 `--browser chrome`。

```bash
"$P" -B "$H/codex_w4_3_recheck.py" 4b572167 --browser chromium
"$P" -B "$H/codex_w4_3_recheck.py" HEAD --browser chromium
```

具备系统 Chrome、Playwright WebKit、ffmpeg 的环境才运行对应浏览器套件。缺少某个引擎时单独指定能运行的模式，并列出未测项。下列最后两条命令仅限支持 sandbox-exec 的 macOS 临时环境，禁止移除写入隔离限制。

```bash
"$P" -B "$J/codex_w5_verify.py" --mode chrome --mode webkit
"$P" -B "$J/run.py" w5 --browser chrome
"$P" -B "$J/run.py" w5 --browser webkit
bash "$J/check.sh" prior
"$P" -B "$J/codex_w5_verify.py" --mode window
bash "$J/check.sh" all
```

## 已知限制与交付要求

- 已在隔离 Chrome 实际安装、以浏览器模式重开和卸载。另用独立窗口验证了学习、换号和草稿。强制已安装应用以独立窗口重开时目标页面关闭，按应用标识重启也曾超时。需要按[真机验证清单](DEVICE_CHECK.md)补证据。
- WebKit 模拟不能覆盖真实 iPad。手机扫码流程使用模拟传输。缺失原始身份、版本标识的历史客户端和已被旧汇总覆盖的答案存在追溯限制。
- 每项请列出通过、失败或未验证，附提交、文件位置、复现条件、预期与实际、对原网页及小程序的影响、最小修复建议。区分已有失败和新增回归。最后明确是否建议仅测试账号进入真机验证。
- 只报告，不提交、推送、合并、部署或上传小程序，不访问生产、密钥和真实用户资料，不开始下一阶段。
