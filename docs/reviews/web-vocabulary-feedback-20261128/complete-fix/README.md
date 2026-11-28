# 网页词汇解答逻辑：本轮确认问题已修复，尚未发布

> **发布更新（2026-11-28）**：修复已随 `f2ed254d` 部署，生产48/48只读核验通过，词汇入口保持开启。当前状态及中文规则边界以 [发布记录](../release/README.md) 为准；下面保留当时的本机/审计验证记录。

实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，HEAD/基线 `9c211ee807fa1084017cbf8e8a05c1c9fe95de77`。本报告覆盖原搭配问题和扩审确认的 G1/G2/D1/D2/F1/F2，以及独立复核追加的边界。**代码、测试和文档仅本机，未 commit/push/deploy；线上尚未获得本修复。** 此轮没有访问生产、重启服务、改开关或改写历史学习记录，没有小程序上传/提审/发布。

## 修复结果

| 问题 | 修复后的行为 |
|---|---|
| 原反馈：正确答案仍是空格，正确单词输入被拒 | 补全并显示 `impose a penalty` 等完整搭配；订正可输入目标词、完整正确搭配或原挖空标签。不是靠页面缩放修复。 |
| G1：相反中文包含正确词就判对 | “不可见”不能冒充“可见”，“不合理”不能冒充“合理”。选择题核对冻结选项，中文填写匹配完整已列义项；未知选项和混入错误释义均拒绝。 |
| G2：半角/全角分号导致订正误判 | 已揭示的正确选项在无害标点、空白、全半角规范化后可订正；不会把任意包含目标词的输入映射为正确。 |
| D1：完整搭配中的单条合法形式被拒 | `intensive training/care/study` 支持 `intensive training`、`intensive care`、`intensive study`；错词、缺词、乱序或任意长句不放行。 |
| D2：例句没出现所问词，题意不清 | 词义题始终单列目标词；材料叫“参考例句”，要求选择目标词的中文释义。没有伪造例句或重写历史快照。 |
| F1：另一个标签页的旧结果被当作本次输入判分 | 明确显示“此前的订正已保存”及旧答案；保留当前输入，继续后先同步，同一道订正题才恢复输入，不自动提交。 |
| F2：订正耗尽、丢响应后刷新绕过解析 | 以确切学生/任务/题目/尝试恢复已保存反馈；先展示完整答案和待复习说明，明确继续才前进。正常 sessionStorage 下再次刷新仍停留反馈。 |

原录屏中第二次前进不代表判对：两次都判错后达到既有订正上限，原网页直接跳过说明。本次保留订正上限和不计首答分的规则，修复误拒与反馈消失。录屏不足以证明另一种“首答未操作就自动跳题”，没有将未证实的表现写成已定位根因。

独立复核另修：源释义换行/CRLF/tab 被选项生成器折叠后误拒、括号例子被误拆成独立义项、recover 非整数/超范围 ID、浏览器拒绝 Storage 后恢复丢草稿、恢复订正后误删新结算请求记录。最后两项通过真实 Page/Client 调用链验证，学习和每日复习结算均只发起一次。

## 中文填写口径

页面明确提示：“按词书填写一个完整中文释义；多义词可答其中一义。” 多个已列释义可任选其一；全半角及无害空白规范化。未收录的同义改写、解释长句不靠子串猜测正确，例如材料只有“合理的”时，“合理”并不自动等价。括号中明确举例可省略例子，但不删除语义限定。这是确定性完整义项匹配，不是通用中文语义判分；详见 [学生输入契约及正反例](grading/student-contract.md)。

中文共享判分修复也用于调用该函数的旧后端/小程序路径；英语变体和数字判分未改变。已保存首答及幂等重放忠实保留旧结果，不自动重新计分。未调查真实学生受影响人数或生产词书分布，合成反例不能作为批量更改历史记录的依据。

## 代码范围与安全

[19 项源文件清单及 SHA](source-manifest.json)：13 产品文件、5 测试文件、1 CI。新增主题恢复服务与 `/recover`，沿用开关、身份、CSRF、身份标识及任务归属门禁；不触碰 `app.py`、`api/miniprogram.py`、数据表结构或小程序前端。新恢复接口只读已保存答案，无 INSERT/UPDATE/DELETE，不 claim、不推进、不结算；只返回已答题，不带下一题。关开关时新接口同样拒绝。

group 只保留最新订正槽位，旧尝试被另一设备覆盖后不能凭空恢复历史；恢复未命中时同步而不伪造判分。每日复习按学生共享会话，可从同一学生自有任务恢复，不能跨学生读取。

## 可复现验证

在实施树执行下列命令，精确 argv/cwd/退出码及完整输出分别在 `py313-commands.json`、`py310-commands.json`、`node-commands.json`、`static-checks.json`：

```bash
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/run_checks.py py313
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/run_checks.py py310
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/run_checks.py node
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/final_static.py
```

- Python 3.13：652 项 unittest、20 项日期 pytest、57 项刷题回归全部通过。
- Python 3.10：同样 652+20+57 通过。652 大套件沿用旧测试 `datetime.UTC` 兼容入口；新增判分+恢复 23 项另用原生 3.10 无别名通过，不把整个大套件说成无兼容。所有改动 Python 源文件原生 3.10 编译通过。
- Node 最终 234/234；另精听退出独审 9/9、拼写 guard 退出 0。最终前端独审 90/90 是前者的子集，不作额外唯一测试数累加。
- 判分相关 189 项、旧 dictation review 27 项和 19 个独立边界反例通过；group/review 从真实生成器→网页转换→HTTP→合成 SQLite 验证首答、订正、再测、旧快照和已存结果重放。九个搭配实际生成/判分正反例两 Python 版本通过。
- 新接口恢复越权/只读探针两 Python 版本通过；新接口未提交答案不能泄漏正确答案，跨学生拒绝。
- 12 条静态检查通过：原生 3.10 编译、8 项 JS 语法、定向 Ruff、CI YAML、git diff。group/mastery 既有两项 Ruff 导入顺序错误单列并以 HEAD 复核未新增，未宣称全仓 lint 全绿。首次 YAML 检查因本机 venv 缺 PyYAML 失败，改用系统 Ruby YAML 解析通过；失败记录保留，未安装依赖或更改产品。

### 实际丢响应测试

[network/socket-drop-result.json](network/socket-drop-result.json) 对最终模块 SHA 记录：真实 Flask HTTP + Node Page/Core/Client/Recovery + 内存 SQLite。服务端已提交第二次错误订正后，物理关闭 socket，连自动重试回包也关闭；新 Page 恢复原题完整答案，再刷新保持反馈；明确继续前 0 次结算，之后 1 次；新增正式记录只有 1 条，首答仍错误、订正次数仍 2，结果刷新不再结算。

命令、合成 fixture 及重跑方式见 [network/README.md](network/README.md)。fixture 仅内存合成数据，没有加载生产库或本机 app.db。初次 fixture 准备漏 retry/queue_item_id 的失败日志保留；补齐准备参数后重新启动新内存库，最终测试通过。根 agent 的本轮 5117 服务已停止，未动其他任务端口。

### 验证边界

这次 Mac 锁屏，Chrome 工具虽可列出标签页，但新建/导航均报内部连接错误，未打开验收页，没有成功截图或浏览器点击记录。**HTTP 实际断连接和 Node 控制器测试不是 Chrome/Safari/真实输入法实测。** 原生缩放、物理长按 Enter、真实 IME、手机互切仍未补齐。两个人工验收 blank 标签页的工具关闭也失败，不能声称已确认关闭。

完全禁止本地存储时，当前页面使用内存保留草稿/请求并可安全恢复；整页刷新会丢失本地 receipt，不能保证仍停在旧解析。这是未增加服务端“已阅读反馈”持久记录的边界。正常 sessionStorage 路径的刷新保持和身份/日期优先已验证。

## 独立复核与历史证据

[后端独审](independent/README.md)、[前端独审](independent/flow-review.md)、[判分](grading/README.md)、[展示](display/README.md)、[恢复](flow/README.md) 已更新最终证据和 SHA，未留下已确认的阻断缺陷。旧 `extended-audit` 的程序专用于证明旧 bug；其退出 0 不是修复通过，不要把它们当修复后的回归脚本。中间失败和前次局部修复证据保留为历史。

## main 与发布交接

验证期间 origin/main 前进到 `695f84d68d2d29657ee9526918ab0365e21eaefa`（刷题批2）。本修复仍在原隔离树，未把批2混进补丁；两边产品文件没有重叠，仅 CI 和两份交接文档相交。临时三方 CI 预览合并通过、未应用/提交；不能将本报告测试说成已在最新 main 整合后运行。发布前须基于届时最新 main 整合、保留双方 CI 和交接、再跑相关回归及远端 CI。

本轮不新增部署授权，不改已开启的生产开关。此前开关 true 是已记录历史事实，本轮没有重新读取生产 HEAD/flag；并行任务可能部署，不将此前 efeac80c 当作当前已核实版本。发布下一步：获得本修复提交/推送/部署明确授权后，按最新 main 整合→任务分支 CI→main 标准部署→只读核对产品 SHA，随后检查错误反馈、正确订正、刷新恢复；不自动改历史学习记录。

规范交接更新到实施树、旧资料树和联合发布树各自的 `docs/CODEX_HANDOFF.md` 与 `docs/WORKLOG.md`。旧资料树产品脏改动及并行批2均保留。工作区明细见 `worktree-status.json`，本轮内容仅同一 Mac 可见。
