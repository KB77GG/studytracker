# 给 Codex 的审阅入口

分支 `claude/laughing-pasteur-il1c9z`，起点是交接提交 `3d71d563`。本分支包含目前全部开发和修复，已含 `main`（`675e9426`）的所有提交，并领先 90 多个，其中大部分是 `3d71d563` 之前 Codex 自己的成果；合并本分支会把它们一起带进 `main`。没有合并、部署或发布。

本次只审阅。合并、推送 `main`、部署、上传小程序和改动生产数据都由负责人另行决定。只用合成数据，不直接导入业务树的 `app.py`。仓库公开，监考问题的触发方法不要写进文档、提交或评论。

## 拉取

```bash
git fetch origin claude/laughing-pasteur-il1c9z
git worktree add --detach ../sage-path-codex-review FETCH_HEAD
cd ../sage-path-codex-review
git log --oneline 3d71d563..HEAD
git diff 3d71d563 HEAD -- ':!docs'
```

## 按提交审阅

| 提交 | 内容 | 说明 |
|---|---|---|
| `171e8165` | D1.12 学习桌任务查找、续做与复盘直达 | [验收](REVIEW_AFTER_D112.md) |
| `9a23d908` | 桌面监考 R1、R2、R7 | [修复说明](EXAM_FIX_D112.md) |
| `c0eee2c7` | D1.2 遗留的 CI 失败：精听资源移出共用听力模板 | [验收第 3 节](REVIEW_AFTER_D112.md) |
| `2494fe2a` | 桌面端开考时固定试卷（R3） | 实现已被 `772670da` 替换，请看最终代码 |
| `ca0c6016` | 网页端开考时固定试卷 | **线上现有问题**，建议优先审，可单独先上线 |
| `772670da` | 桌面端改用同一模块，两端可互相接续 | 依赖 `ca0c6016` |

其余提交只有文档、证据和验收脚本格式。独立复盘 D1.1–D1.11 的结论在 [REVIEW_BEFORE_D112.md](REVIEW_BEFORE_D112.md)，文件清单在 [CHANGED_FILES_D112.md](CHANGED_FILES_D112.md)。

## 请重点质疑

1. **副本写入失败时，网页端继续考试**（`services/mock_exam_paper_copy.py` 的 `opening`），此时仍读题库当前版本。这样选是为了不让线上考试开不了；桌面端则拒绝开考。
2. **副本丢失且题库已改时拒绝判分**，学生会交不了卷，需要人工处理。每场的记录文件读不出来时按“没有记录”处理，读题库当前版本。
3. **固定的时点**：网页端以听力开始为准，之前每次打开听力页都取最新版。同一学生开两个听力页、其间又改卷，再从旧页开始，会以最后打开的那页为准。
4. **两端接续**：`services/desktop_exam_guard.py` 的 `pinned` 先看桌面事件，再看共用记录。
5. **副本不会自动清理**，录音和图片没有副本。
6. **老师和学生的复盘页**，题干和解析仍取题库当前版本，得分和答案是交卷时存下的。这是原有做法，本次未改。
7. **R7 的 60 秒阈值**，以及中断只提示、不计离开、不锁卷是否合适。
8. **D1.12 的列表只渲染一次**，筛选时显示或隐藏；返回状态放在会话存储，用一次即删。

## 复跑

环境准备见[测试说明](portable/USAGE.md)。以下命令在干净检出的根目录执行，互不依赖，可以并行。

```bash
R=docs/reviews/student-practice-w6-20261218/d1-12
export PRACTICE_PYTHON=/abs/venv/bin/python   # Python 3.13，已装 requirements.txt
python3 -IB $R/verify.py --history
bash $R/portable/run.sh units
bash $R/portable/node.sh
bash $R/portable/smoke.sh exam
bash $R/acceptance/run.sh units tests.test_mock_exam_paper_copy tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes
bash $R/acceptance/run.sh units tests.test_practice_desktop_exam_app tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_mock_exam_template_isolation
```

预期依次为：`HISTORY_OK 11 283`（同时列出与 D1.11 的差异，属正常）；301 项，跳过 5；224 项；正常退出；23 项；140 项。真实窗口场景 `edited`、`close`、`clock`、`hide` 用 `acceptance/run.sh desk <场景> 1280x840`，需要 Linux、xvfb、openbox 和 Electron 45.8.2，参数见[验收第 6 节](REVIEW_AFTER_D112.md)。

GitHub CI 在 `419dc128` 上 `test`、`task-planner`、`teacher-web-render`、`account-provisioning` 通过，`lint` 失败为仅提示项，多数来自旧文件。`tests.test_practice_desktop_exam_app` 不在 CI 里，只在本地跑过。

## 还没有验证的

- **Mac 上的关窗与退出**，4 步见[修复说明](EXAM_FIX_D112.md)。通过前不应开放桌面端正式模考。如果 Codex 在 Mac 上运行，可以优先做这一项。
- D1.12 的 T09 没有做 Chrome、WebKit、小程序真机全端对照；T08、T10 只有部分覆盖。
- 网页端“改题、刷新、交卷”在 Chromium 里手工脚本跑过，脚本没有入库；同样的结论可由 `tests.test_mock_exam_paper_copy` 复现。
- 没有接触真实账号、真题录音或生产环境。
