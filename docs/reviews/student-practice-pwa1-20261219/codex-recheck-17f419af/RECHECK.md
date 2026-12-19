# PWA-1.1 独立复验 · 2026-12-19

**暂缓签收。** 本轮仅验收，无产品改动。学生学习桌的弱网重试已生效。按提交复验与工作树复验的完整结果分列在下方。另做的边界复测在第 1、6 项发现可重复的问题，仍需补修测试工具。继续停在 PWA-1.1，未交接 PWA-2，未开放学生试点。

## 版本和范围

- [修复版 17f419af](https://github.com/KB77GG/studytracker/commit/17f419aff5fbd1484ead42f5dd9397d44a0e333c) 为本轮修复版检查对象，直接父提交为 `3a6ed9e5c494e1db351a7e9bf4f7eca65599d39a`。使用独立干净克隆，保留完整对照历史。
- [分支头 eb746972](https://github.com/KB77GG/studytracker/commit/eb746972b5ec7f23b44697f13b073f6e8e61b794) 仅补记交接、工作日志和补修报告。两次 GitHub CI 均成功，见[修复提交](https://github.com/KB77GG/studytracker/actions/runs/50473872531)及[文档提交](https://github.com/KB77GG/studytracker/actions/runs/50479024780)。
- 相对交接版本，产品文件仅 `static/js/desk.js` 增 35 行、减 10 行。后端、数据库定义、业务模板、小程序、工作流均无差异。测试限定合成账号、模拟微信、临时数据库、回环地址和独立无头浏览器。未使用真实学生或线上服务。
- 环境为 macOS、项目 Python 3.13.3、Node 25.6.1、外部 Playwright、Chrome 无头模式和 WebKit。两个 CI 的四个业务任务均通过，Ruff 两项提示失败。本机变动的 Python 文件运行 ruff check 通过，格式检查仍有 9 个文件不符，含新增的 pwa1_unit.py。未在日用桌面安装任何应用。现场数据、临时配置和原始日志不随报告分发。

## 完整检查与首轮中断

| 执行方式 | 结果 | 说明 |
|---|---|---|
| `check --ref 17f419aff5fbd1484ead42f5dd9397d44a0e333c --require-webkit` | 退出 0，PWA1_LOCAL_PASS | 968.4 秒。Chrome 64/64、WebKit 64/64，内外清理检查通过 |
| `check --worktree --require-webkit` 首轮 | 退出 1 | 自检 25/26，`serve_ctrl_c` 未通过。后续依赖步骤被拦截，符合失败即停要求。浏览器临时目录检查受到另一个并行补测影响，已单独核实该目录消失 |
| `check --worktree --require-webkit` 错开浏览器复跑 | 退出 0，PWA1_LOCAL_PASS | 953.4 秒。Chrome 64/64、WebKit 64/64，五项清理检查通过 |

两轮完整检查均做了隔离自检、41 项单测、D0 的 63 项检查和 5 项服务端测试，均通过。另行独立执行 `selfcheck` 为 26/26。四条原验收诊断 `runner_checks.py`、`verify.py contract`、`config_modes.py`、`verify.py <新目录>` 外层均退出 0。第一个诊断内部人为设置失败，看到 D0 被拦截才算成功。最后一个诊断在 30 秒时记录 `retry=true`，随后手动重试恢复。

## 逐项结论

1. **隔离、启动与停止还需修复。** 等待 READY 有界，模拟自检失败能阻止 D0，50 毫秒时限下约 63 毫秒拒绝迟到回报。首次工作树实跑在 Ctrl-C 后子进程退出值为 -9，少一份报告。端口已关、临时目录已移除、残留进程为 0。单独重复服务就绪后退出 6/6 正常，启动中的中断另有稳定复现。
2. **学生首屏恢复通过。** 仅服务器标记的应用窗口、精确路径 `/practice/app/` 且非题库页启用。两轮 Chrome 分别在 15.243 / 15.259 秒显示重试，WebKit 在 15.269 / 15.271 秒显示。触发重试后，四次均在 15.4 秒内完成从进入页面到显示任务的全过程。连点只触发一个额外任务请求，迟到响应未覆盖，普通网页等待行为保留。补测模考提交后进入学习桌，初始、任务挂起时、重试后复盘行数均为 1，答案和成绩未变。退出登录后点重试无旧任务显示，本次约 14.6 秒才返回登录页，未承诺即时跳转。仅验证没有重复交卷。现有模考列表接口仍可能为缺少复盘的已提交模考补建草稿，不能从 GET 断言数据库绝无写入。
3. **报告与平台提示。** Node 25 真实输出 60 通过、0 失败、0 跳过，D0 识别正常。WebKit 两轮原始 I3、I14 均通过，Mac Safari“添加到程序坞”引导可识别，另有错误平台文案反例。
4. **兼容比较。** 原验收比较器探针 5/5 正确，保留空容器、来源和片段。`675e9426` 主线参照的 249 个场景中 92 项相同、157 项为已知预期变化、未解释差异 0。相对 2f3b106e 在 F0、F5 下均为 0 差异，原有与新增各 4 个反例均命中。单列 `201afbdd → 17f419af`，F0、F5 均 0 差异。本结论只覆盖合成回归，未等同于把 W0–W5 上线后所有旧行为不变。
5. **学习流程已独立补证。** 用临时驱动在两个引擎分别加严 S3、S8、S9、S10、S11、S12，均为 6/6。模考阅读答题中刷新，答案、会话和倒计时均保持，听力 4/40、阅读 2/40、模拟暂离计数 1。旧听力第 2 段空卷 0/10，错题 11–20，非空卷 3/10，错题 14–20。原 `pwa1_browser.cjs:2113–2128` 对学生接口只检查任务 ID 和状态，正式分数、次数、错题顺序断言取教师端。补测读取学生自己的结果逐字段与数据库比对，建议把该段及答题中刷新加入正式回归。
6. **HTTPS 原问题已修，输入与配置隔离仍有缺口。** 原空对象在两种模式均正确返回 blocked，调试退出 2。另用只有 `null` 的临时文件，两种模式都未生成预期摘要。只用假的配置路径做参数检查，发现普通依赖探针仍会继承该路径。未使用真实证书或读取真实配置。

[脱敏实测摘要](OBSERVATIONS.json) 仅记录步骤、计数、时间与补测返回值。

## 建议只补以下两处工具问题

### A. 让中断、退出码和清理报告一致

复现脚本包括[就绪后停止](repeat_stop.py)、[启动中断](interrupt_start.py)和[停止时机](stop_timing.py)。后者使用独立微型服务，将信号放在事件等待的特定位置，仅中断本次测试子进程。

- `pwa1_child.py:210–220`。信号回调执行 `stop.set()`。在主线程进入同一事件的条件等待且仍持锁时触发停止，能复现锁等待不返回。对照进程正常结束，受控复现 4 秒超时，栈显示回调停在 `Event.set` 获取锁处。该实验能说明这条路径存在，首次运行未取栈，不能断言它是当时唯一原因。建议回调只设置简单停止标记，主循环定期读取，回调内不获取同一把锁。
- `pwa1_serve.py:95–106,155–164`、`pwa1_env.py:337–379`。测试只向本轮启动的本地演练进程发送 Ctrl-C。在状态为 starting、尚未 READY 时连续 2 次复现，状态文件记录退出 0，实际进程退出 1，缺失子进程报告 1。端口均关闭、无进程遗留。应优先温和取消并等待报告，必要时再强制停止。无法拿到报告时明确记录缺失或中止，返回码与状态文件一致，不能把未核实清理伪装为通过。将准备数据、启动和切换都纳入总时限。
- 验收时分开测试正常就绪后停止、启动中停止、信号恰遇等待、子进程真正失联。只清理本次进程。完整两模式串行复跑，不将其他并发测试的临时浏览器目录当成本轮遗留。

### B. 预检的错误配置必须给出明确结果

[预检补测脚本](check_preflight.py) 使用空白临时环境与虚构路径。

- `pwa1_https.py:108–116` 在确认配置是对象前检查字段。合法 JSON `null` 导致 TypeError。`pwa1_check.py:590–598` 对内层收到的同类内容抛 AttributeError。补校验根对象和字段类型，并把无法读取、类型错误统一记作 blocked，输出可解析摘要和清理状态。缺配置仍为 pending，正确合成配置仅表明预检就绪。
- `pwa1_check.py:617–642` 中 `step_env` 能隔离普通测试步骤，直接启动的 Python 依赖检查未指定环境。在空白环境里用虚构路径和模拟子进程调用确认了继承行为。只证明传递了路径，未发现真实内容传输。在检查入口提取配置参数后，从普通子进程环境移除该变量，测试所有启动路径。按提交运行时仅传递必要的预检结论。

## 复跑

在完整历史、独立干净副本中检出指定版本。沿用[修复任务书](https://github.com/KB77GG/studytracker/blob/3a6ed9e5c494e1db351a7e9bf4f7eca65599d39a/docs/reviews/student-practice-pwa1-20261219/codex-review/CLAUDE_PWA_1_1_TASK.md)第 4 节的 `pwa11_run` 函数，设置外部依赖目录及隔离 HOME、TMPDIR。本机为该函数中的 env 增加 `PRACTICE_BROWSER_CHANNEL=chrome`。`D` 为本目录在仓库外的绝对路径，`T` 为本轮新建的仓库外临时目录。依次执行，不并行跑两套浏览器。先跑真实自检，遇实际隔离问题立即停下相关操作。

```bash
F=17f419aff5fbd1484ead42f5dd9397d44a0e333c
N=docs/reviews/student-practice-pwa1-20261219
R="$N/codex-review"
test "$(git rev-parse HEAD)" = "$F" || exit 1
git status --short --ignored -uall > "$T/before"
pwa11_run "$P" -B "$N/pwa1.py" selfcheck --out "$T/iso" || exit 1
pwa11_run "$P" -B "$N/pwa1.py" check --ref "$F" --require-webkit --out "$T/ref"
pwa11_run "$P" -B "$N/pwa1.py" check --worktree --require-webkit --out "$T/work"
pwa11_run "$P" -B "$N/pwa1_compare.py" --base 201afbddf70830db723d3e692eb73e0c5bab7ff7 --candidate "$F" --out "$T/vs201"
pwa11_run "$P" -B "$R/runner_checks.py"
pwa11_run "$P" -B "$R/verify.py" contract
pwa11_run "$P" -B "$R/config_modes.py"
pwa11_run "$P" -B "$R/verify.py" "$T/extra"
pwa11_run "$P" -B "$D/browser_extra.py" "$T/more-chromium" chromium
pwa11_run "$P" -B "$D/browser_extra.py" "$T/more-webkit" webkit
pwa11_run "$P" -B "$D/retry_after_exam.py" "$T/after-exam"
pwa11_run "$P" -B "$D/repeat_stop.py" "$T/drills" 6
pwa11_run "$P" -B "$D/interrupt_start.py"
pwa11_run "$P" -B "$D/stop_timing.py"
pwa11_run "$P" -B "$D/check_preflight.py"
git status --short --ignored -uall | cmp - "$T/before"
```

最后三条 Python 命令是补充失败用例，在本次修复提交上退出 1。它们分别测试启动中断、特定时机的停止信号、无效配置及环境继承。`check_preflight.py` 的调试跳步只用于复现预检，不能替代完整验收。`browser_extra.py` 临时插入额外断言，`retry_after_exam.py` 只增加合成场景和本次临时库只读计数。升级驱动后按相同验收语义适配。

## 设备复验单

| 项目 | 本轮状态 |
|---|---|
| Mac Chrome 安装、程序坞图标、彻底退出后两轮冷启动 | 待验。当前为日用 macOS 会话。按项目约束不在个人桌面或程序坞安装测试应用，不退出日用浏览器 |
| Windows Chrome 或 Edge | 待验。当前 Mac 测试未涉及 Windows |
| iPad Safari | 环境未就绪。没有获准的独立 HTTPS 测试站，不能使用生产站替代 |
| 微信实扫 | 环境未就绪。缺少指向同一测试站的小程序构建。本轮仅使用模拟微信 |
| M-2、M-3、M-4 | 仅做模拟。请求挂起与恢复、Safari 提示、模考暂离与监考记录均有浏览器自动化证据。真实网络、真实 Safari 菜单、系统级切换窗口均待验 |

补修验收工具后，先在新提交串行复跑两种模式和上面的失败用例。再按同版 `DEVICE_CHECK.md` 另行安排受控设备操作。当前没有开放试点、提交或部署。
