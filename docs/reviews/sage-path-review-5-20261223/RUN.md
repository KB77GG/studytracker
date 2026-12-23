# 审阅脚本复跑

使用有上述提交的仓库和单独的干净审阅检出。每个脚本均在临时导出运行测试。将这些变量改为本机绝对路径。脚本不需要生产环境或真实录音。保留实际提交号便于复现，对修复后的新提交应调整脚本归档版本并改用正向断言。

```sh
export A=/path/to/review-c03a0c42-5b7820ec
export W=/path/to/detached-c03a0c42
export B=/path/to/detached-5b7820ec
export P=/path/to/studytracker/.venv/bin/python
export PRACTICE_PYTHON="$P"
export PW=/path/to/node_modules/playwright
export CHROME="/path/to/Google Chrome for Testing"
```

本次临时检出已移除。如果需要复跑，先在本地有对应提交的仓库中将 W、B 设为未占用的独立目录，再分别执行下列命令。已有相同版本的干净审阅树可直接使用。

```sh
git worktree add --detach "$W" c03a0c42
git worktree add --detach "$B" 5b7820ec
```

## 网页

```sh
cd "$W"
git diff --binary 675e9426 9c738263 | cmp - <(git show 413536d1:docs/reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)
bash "$A/checks/run.sh" full
sh "$A/realweb/run.sh"
sh "$A/baseline/run.sh"
```

使用 Bash 或 zsh 做字节比较。checks 的 full 先跑项目用例，再跑独立检查，省略 full 只跑后者。检查用例保留特定版本观察到的结果，查看 RENDER、CASE、HISTORY、WAL、DRAFT、ESSAY 和 92-58 行。两份 Chromium 脚本依次取 c03a0c42 和 675e9426 的产品代码。基线仅借用候选的合成试卷夹具准备场次，使用基线页面原本的 Date.now() 计算剩余时间。两份报告 0/2、2/2 且状态码 0 表示复现成功。实际键入时间受负载影响。可用 webtimer 进行确定性时钟及计分回放。

## 开发分支

```sh
cd "$B"
bash "$A/devproof/run.sh" "$B" "$P" 5b7820ec
sh "$A/dupproof/run.sh"
```

分开执行。devproof 需要 ffmpeg 和 ffprobe 生成并核对合成音频，预期四项断言失败。dupproof 的三个用例通过表示复现。目前版本都不应当作交付验收通过。

### 原有测试与 Mac

在干净、独立的 Mac 审阅树中使用与 desktop/package-lock.json 匹配的依赖。本轮核对锁文件后使用已有的 Electron 45.8.2 副本。mac/run.sh 只在临时目录调整 Linux 的启动路径和图形环境，使用隐藏窗口。它不能验收标题栏或焦点切换。没有接入真实微信。

```sh
cd "$B"
review=docs/reviews/student-practice-w6-20261218/d1-12
bash "$A/mac/run.sh" units tests.test_mock_exam_replacement tests.test_mock_exam_replacement_desktop tests.test_mock_exam_duplicates tests.test_practice_desktop_exam_app tests.test_check_listening_recordings
bash "$A/mac/run.sh" units tests.test_practice_channel_isolation_app tests.test_practice_cross_channel_app tests.test_vocabulary_group_learning_api
NODE_PATH="$(dirname "$PW")" D112_CHROMIUM="$CHROME" bash "$A/mac/run.sh" web
for scenario in replaced lost pausedexam crossed crossedwords; do
    bash "$A/mac/run.sh" "$scenario"
done
bash "$review/portable/run.sh" units
bash "$review/portable/node.sh"
"$P" -IB "$review/codex-review-4/probes/run.py"
```

最后一条是上一轮反例，按 REVERIFICATION.md 逐项核对，预期返回非零。可见原生窗口的测试依据 EXAM_FIX_D112.md，使用匿名合成学生、独立资料和回环测试服务。
