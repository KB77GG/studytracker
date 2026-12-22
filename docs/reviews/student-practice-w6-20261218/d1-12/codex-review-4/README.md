# Sage Path 第四轮复审交接

审阅基线为 `claude/laughing-pasteur-il1c9z@98b67c8b`，网页补丁对照基线为 `main@675e9426`。交接提交只增加审阅材料和交接记录，未改产品或题库。

1. 先看[第四轮复审报告](Sage-Path-98b67c8b-REVIEW.md)，按 A、B、C–E、F 的顺序核查 6 类 P1，另查 503 之后无法重试的 P2。
2. 在隔离检出中复现。报告保留了最初的离线交付说明。当前分支已经包含全部文件，直接用下面的命令即可，无需下载或解压。
3. [阅读第 30 题校订补丁](Sage-Path-98b67c8b-Q30.patch) 供审阅，尚未应用。NOT GIVEN 是依据原文的文义校订，未取得官方勘误。请保留原始导出，不重判旧成绩。另 4 份听力机经缺原题或图，勿按答案反编。
4. 修复时将观察结果转成有明确断言的失败回归。重复场次处理建议见报告，正常换卷不应多一步。补修后更新独立网页补丁、CI 和[复验报告](../REVERIFICATION.md)，保留可复验的提交和结果。

## 复现命令

在仓库根目录执行。使用有项目依赖的 Python 虚拟环境、Node、FFmpeg 和 ffprobe。请使用没有本机配置或真实数据库的独立检出。如果虚拟环境在另一目录，把 PY 改为该环境解释器的绝对路径。

```bash
PACK=docs/reviews/student-practice-w6-20261218/d1-12/codex-review-4
PY="$PWD/.venv/bin/python"
git apply --check --whitespace=error "$PACK/Sage-Path-98b67c8b-Q30.patch"
"$PY" -IB "$PACK/probes/run.py"
```

`--check` 只检查补丁可用性。脚本在临时目录使用合成数据，运行 12 项 Python 观察和 1 项 Node 观察。需检查实际输出，尤其是 `WEB` 的请求时序、`sent` 是否含最新答案、`SHORT SCORE`、`PUBLISHED ORDER`、`LEGACY QID after` 和 `TRUNCATED HEADERLESS`。具体数值可能随机器变化。

Mac 可见窗口四步仍待实点，详见[验收步骤](../EXAM_FIX_D112.md)。保持正式桌面模考和换卷关闭。未授权合并 main、部署或操作生产。
