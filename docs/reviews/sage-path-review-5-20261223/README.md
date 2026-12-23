# Sage Path 第五轮审阅交接

先读[双分支审阅报告](REVIEW.md)，再按[复跑命令](RUN.md)核对。这里保留 25 个原始文件，包括 17 个脚本和两份 Chromium 观测记录。原件的 SHA-256 见 [SHA256SUMS](SHA256SUMS)。

| 独立处理 | 固定提交 | 先处理的问题 |
|---|---|---|
| 网页模考上线候选 | `claude/web-mock-exam-release@c03a0c42` | W1 最后数秒丢稿和 W2 回退判分。按 W3、W4 核对候选题库和媒体。可单独复审 |
| 开发候选 | `claude/laughing-pasteur-il1c9z@5b7820ec` | DEV-1 桌面写锁超时丢答、DEV-2 热榜录音截断、DEV-3 作废抢先于学生保存 |

本分支从 `main@675e9426` 分出，只用于传递审阅材料。请分别在两条原分支上修复和提交，保持主线、生产、正式桌面模考及换卷开关不变。原生全屏红钮仍待单独点验。

## 从另一台电脑取材料

在已有的 KB77GG/studytracker 仓库根目录执行以下 Bash 命令。使用新的临时目录，不切换正在工作的分支。首次拉取后保留这个终端中的 A 变量，供 RUN.md 使用。

```bash
review=codex/sage-path-review-5-20261223
if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
    git fetch --unshallow origin "$review" claude/web-mock-exam-release claude/laughing-pasteur-il1c9z
fi
git fetch --no-tags origin "refs/heads/$review:refs/remotes/origin/$review" claude/web-mock-exam-release claude/laughing-pasteur-il1c9z
for rev in 675e9426 9c738263 c03a0c42 413536d1 5b7820ec; do
    git cat-file -e "$rev^{commit}" || exit 1
done
folder=$(mktemp -d)
git worktree add --detach "$folder/review" "origin/$review"
export A="$folder/review/docs/reviews/sage-path-review-5-20261223"
export W="$folder/web" B="$folder/dev"
(cd "$A" && if command -v sha256sum >/dev/null; then sha256sum -c SHA256SUMS; else shasum -a 256 -c SHA256SUMS; fi)
```

继续使用 RUN.md 时仅设置本机 P、PRACTICE_PYTHON、PW 和 CHROME。W 和 B 为尚未创建的检出路径。各脚本会从 Git 导出指定的旧提交，修改当前工作区文件不会改变这些反例的输入。验证修复时应改用修复提交与相应的正向断言。

## 如何看结果

- [真实 Chromium](realweb/README.md)和[主线对照](baseline/observed.txt)中持续输入得 0/2、提前停笔得 2/2，说明原问题出现。无需图形桌面。PW 指向绝对路径 `node_modules/playwright`，CHROME 指向可执行文件。另见[确定性时钟回放](webtimer/README.md)。
- [桌面保存及音频](devproof/README.md)按期望行为断言，原版应有 4 项失败，需 ffmpeg 和 ffprobe。环境错误不算复现。[作废场次](dupproof/README.md)按观察到的异常行为断言，3 项通过代表成功复现。请分开执行，防止前一条命令的非零退出码跳过后续检查。
- Linux 跳过 `mac/run.sh`。原有 units 和 web 场景可从开发检出调用 `bash "$B/docs/reviews/student-practice-w6-20261218/d1-12/acceptance/run.sh"`，沿用 RUN.md 的参数与环境变量。Mac 的隐藏窗口测试不能验证原生红钮。
- 各项使用独立临时库和合成数据。不要引入线上配置、真实学生信息或真实录音。
