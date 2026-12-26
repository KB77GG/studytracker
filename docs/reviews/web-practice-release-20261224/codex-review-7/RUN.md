# 第七轮复跑

## 从独立审阅分支读取

在包含三个待测提交和审阅提交的独立检出中使用。需要项目 Python 环境、Node 和已安装的 Playwright、Chromium。以下设置中的路径按本机替换。脚本会在临时目录导出指定提交的代码，构造合成题目、SQLite、模拟日志和临时录音，不需要正式配置、服务器或任何真实账号。

```bash
git fetch origin codex/sage-review-7-20261226
git worktree add --detach ../sage-review7-material origin/codex/sage-review-7-20261226
cd ../sage-review7-material
Q=docs/reviews/web-practice-release-20261224/codex-review-7
export PRACTICE_PYTHON=/absolute/path/to/.venv/bin/python
export NODE_PATH=/absolute/path/to/node_modules
export CHROME=/absolute/path/to/chromium
bash "$Q/run.sh" baseline
bash "$Q/run.sh" web c49fb3a9
bash "$Q/run.sh" dev c360474d
```

三条命令分开运行。它们都按**修复后的正确结果**断言，本轮三个版本均返回 1。修正后把 web 或 dev 后面的提交号换成新的本地可解析 SHA。对照用的 baseline 固定为 `f1160de9`。测试总数包含子用例，不能把断言个数当成缺陷数。运行错误、依赖缺失、未启动浏览器和超时均不能作为问题复现。

| 断言组 | 线上基线副本 | 网页候选 | 第二批候选 |
|---|---|---|---|
| 判分一致性 | 1 失败 | 1 失败 | 1 失败 |
| 关旧页重进 | 双科失败 | 双科失败 | 双科失败 |
| 已拒绝的答案值再次出现 | 无该协议 | 双科失败 | 双科失败 |
| 账号状态和家长目录 | 未跑 | 3 项中 2 失败 | 3 项中 1 失败 |
| 预检 | 不适用 | 不适用 | 4 项中 3 失败 |
| 反馈收件 | 不适用 | 不适用 | 4 项中 2 失败 |
| 录音清单 | 不适用 | 不适用 | 4 项中 2 失败 |

- 判分测试只在 SQLite 已执行更新、尚未提交时控制线程先后，观察真实判分函数。未改答案、时钟或判分逻辑。三个版本都是两个 200，存下正确答案却得到 0。
- 浏览器使用本机回环地址，其他访问全部阻断。关旧页时旧基线观察到 200、200、200，候选观察到 200、200、409、200。跨设备复现使用两个浏览器上下文，观察到 200、409、200、409、200。两个候选最后都未显示冲突选择。
- `export_draft_baseline.sh` 只为旧基线借用网页候选的合成路由和浏览器夹具，去掉旧版本没有的测试缓存引用。基线业务代码保持原样。跨设备新增协议只对候选运行。
- 预检脚本直接调用业务检查和报告汇总，未模拟全部命令行环境。家长通知使用仓库已有的模拟发送器。录音只用临时 WAV，不会写入项目清单。

## 正向复验与限制

Mac arm64，Python 3.13.3、Node 25.6.1、Playwright 1.62.1、Chromium 149、Electron 45.8.2。GitHub [网页候选 CI](https://github.com/KB77GG/studytracker/actions/runs/51926418010) 与 [第二批 CI](https://github.com/KB77GG/studytracker/actions/runs/51958988079) 整体成功，两条的 lint 作业均失败。CI 没有包含本目录的新反例。

```bash
git merge-base --is-ancestor f1160de9 c49fb3a9
git merge-base --is-ancestor c49fb3a9 c360474d
git diff --name-only dbfb0974 c360474d
git diff --check f1160de9 c49fb3a9
git diff --check 2f389aa2 c360474d
```

开发分支 `dbfb0974..c360474d` 只变更交接、日志及委审说明。以下为第六轮材料对照，R 指向 `codex/sage-review-6-20261226@c1865c10` 中 `docs/reviews/web-practice-release-20261224/codex-review-6` 的绝对路径。在有对应 Git 对象的独立检出中执行。直接执行的四个 Python 文件读取当前检出，须在第二批候选目录运行。

```bash
export PW="$NODE_PATH/playwright"
bash "$R/timing.sh" baseline
bash "$R/timing.sh" receipts c49fb3a9
bash "$R/drafts.sh" order c49fb3a9
bash "$R/drafts.sh" legacy c49fb3a9
for part in receipts recording-and-void preflight dev-controls controls; do
    bash "$R/timing.sh" "$part" dbfb0974
done
for part in gate_cases owner_check parent_namesake paper_roles; do
    "$PRACTICE_PYTHON" -IB "$R/$part.py"
done
"$PRACTICE_PYTHON" -IB "$R/parent_namesake.py" --linked
```

- W1 基线双科失败，网页候选双科通过。原脚本额外查找的桌面文件在网页候选中不存在，命令整体退出 1。开发版 receipts 3/3。草稿 order 与 legacy 双科通过。
- 录音与作废 4/4，预检 5/5，dev-controls 181 项中 180 通过、1 项需要完整题库而跳过。controls 两组 109、53 通过。控制组存在重叠，不累加。角色、周报、同名作业和检查脚本的原有对照符合预期。
- 从两个候选的代码导出合成测试目录。用开发版 `tests/desktop_exam_fixture.py` 的 `corrections` 和第六轮 `synthetic_library.py` 生成测试材料。私有运行器使用临时配置和临时库，禁止外联。浏览器套件设置 `PRACTICE_REQUIRE_BROWSER=1`，缓存指向已安装的浏览器。以下两组使用各自的临时目录分开运行。

```bash
RUN=docs/reviews/practice-web-batch1-20261126/run_tests.py
# c49fb3a9
"$PRACTICE_PYTHON" -IB "$RUN" tests.test_mock_exam_typing_browser tests.test_question_type_draft_browser tests.test_question_type_drafts tests.test_account_binding tests.test_mock_exam_arrivals tests.test_mock_exam_last_seconds
# dbfb0974
"$PRACTICE_PYTHON" -IB "$RUN" tests.test_practice_desktop_exam_app tests.test_desktop_exam_typing_browser tests.test_parent_ownership tests.test_parent_report_ownership_app tests.test_account_binding tests.test_question_type_drafts
```

网页 55/55，开发版 98/98。首次构造校订夹具不完整、浏览器版本目录不匹配，修正测试环境后复跑。网页浏览器用例有一次报 `examNow is not defined`，整组重跑通过，首次异常的根因未确认。另跑依赖完整题库的 `tests.test_question_type_practice_routes`，用相同合成材料在基线和网页候选上各跑 20 项，两边均为 6 个失败、1 个错误，失败名称及异常相同，未计入通过数。

```bash
# c49fb3a9
node --test tests/test_{practice_shell,practice_resume,practice_redo,practice_server_draft,exam_reading_restore,listening_draft_restore,exam_last_seconds,practice_script_versions,question_type_draft_pages}.js
# c360474d
node --test tests/test_{practice_shell,practice_resume,practice_redo,practice_server_draft,exam_reading_restore,listening_draft_restore,exam_last_seconds,desktop_exam_last_seconds,practice_script_versions,question_type_draft_pages}.js
node --test tests/test_{desktop_exam_stopped,practice_desktop_home}.js
GIT_ALLOW_PROTOCOL=file "$PRACTICE_PYTHON" -B -m unittest tests.test_release_steps
```

按顺序通过 206、241、15、3 项。最后一组只操作合成的本地 Git 仓库。Mac 六组在开发检出上沿用第六轮 mac_smoke.sh 和 mac_adapter.py，临时场景列表末尾加 stopped，尺寸 1280×840。六次均有 LAB_OK 和 D112_CLEAN_EXIT。另行可见窗口点验也正常退出。为保护监考细节，公开材料不含现场观察器或原始日志。
