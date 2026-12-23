# Sage Path · 异地审阅入口

> **最新成果**　第四轮复审的 6 类 P1 和 1 项 P2 已补修，老师可以核对并作废重复场次。请从[复验报告](REVERIFICATION.md)开始。

> **上一次交接**　Claude 请从 [CLAUDE_NEXT.md](CLAUDE_NEXT.md) 接手，查看[独立审阅结论](CODEX_REVIEW_RESULTS.md)和[教师单人换卷方案](EXAM_REPLACEMENT_PLAN.md)。下方拉取命令对应上一次交接，当前分支请按最新入口获取。

> 2026-12-22 更新：以下是交给 Claude 时的原始说明。复盘、D1.12 和模考修复已完成，审阅成果请从 [CODEX_REVIEW.md](CODEX_REVIEW.md) 开始。

**先复盘 D1.1–D1.11，再开发 D1.12。** 先读[完整任务书与 T01–T11 验收表](CLAUDE_REVIEW_AND_D1_12.md)，保留修改前的独立结论。D1.12 暂无产品代码。仓库根目录的 AGENTS.md、CLAUDE.md、docs/CODEX_HANDOFF.md 和 docs/WORKLOG.md 仍适用。

## 拉取并确认基线

```bash
git clone --single-branch --branch codex/sage-path-claude-review-20261222 https://github.com/KB77GG/studytracker.git sage-path-review
cd sage-path-review
git status --short --branch
git log -5 --oneline
R=docs/reviews/student-practice-w6-20261218/d1-12
python3 -IB "$R/verify.py" --history
```

使用 Python 3.13，verify.py 只依赖标准库。完整单分支检出预期输出 `HISTORY_OK 11 283` 与 `D111_BASELINE_OK 159`。如果环境只下发当前文件或浅克隆，去掉 --history 可先核对最终 159 份产品、测试和渠道说明。开发前执行校验，产品修改后有差异属预期。不要为让校验通过而改历史清单。

## 产品版本

起点为已有远端提交 `a7c7c85cb1694abe76dfc997925aad37da07b1cd`。以下为从 11 棵本机工作树按时间整理出的 Git 快照，文件内容来自各阶段的实际本地成果。各阶段原始 Git HEAD 相同。完整审阅材料与跨机工具另外提交在分支顶端。用 `git diff b055c22c7198 93d57d1cff00` 可查看最后一轮产品变化。按[路径摘要清单](stages.json)检查完整性。

| 阶段 | 对应提交 | 差异项 / 累计项 | 复盘入口 |
| --- | --- | --- | --- |
| D1.1 | `90551f35c61d` | 11 / 11 | [Mac 窗口与独立资料](../d1-1/MAIN_REVIEW.md) · [实施记录](../d1-1/README.md) |
| D1.2 | `39b476ed0b9d` | 100 / 104 | [学生登录、渠道与学习桌](../d1-2/MAIN_REVIEW.md) · [实施记录](../d1-2/README.md) |
| D1.3 | `24cb33f297ce` | 25 / 110 | [阅读与精读](../d1-3/MAIN_REVIEW.md) · [实施记录](../d1-3/README.md) |
| D1.4 | `99db040e1aa3` | 28 / 117 | [听力与同义替换](../d1-4/MAIN_REVIEW.md) · [实施记录](../d1-4/README.md) |
| D1.5 | `e20da3d19caf` | 24 / 128 | [单词学习和订正](../d1-5/MAIN_REVIEW.md) · [实施记录](../d1-5/README.md) |
| D1.6 | `1ede912d4045` | 17 / 131 | [发音及缺音处理](../d1-6/MAIN_REVIEW.md) · [实施记录](../d1-6/README.md) |
| D1.7 | `5242fab679f5` | 26 / 146 | [听读模考与防作弊](../d1-7/MAIN_REVIEW.md) · [实施记录](../d1-7/README.md) |
| D1.8 | `76fef8695f91` | 2 / 147 | [计时与全时长验证](../d1-8/MAIN_REVIEW.md) · [实施记录](../d1-8/README.md) |
| D1.9 | `a2a491e97e72` | 17 / 149 | [强退、重连和回执](../d1-9/MAIN_REVIEW.md) · [实施记录](../d1-9/README.md) |
| D1.10 | `b055c22c7198` | 14 / 152 | [唤醒和视觉规范](../d1-10/MAIN_REVIEW.md) · [实施记录](../d1-10/README.md) |
| D1.11 | `93d57d1cff00` | 19 / 159 | [学习桌、听读与单词反馈](../d1-11/MAIN_REVIEW.md) · [实施记录](../d1-11/README.md) |

## 复测与视觉对照

在无实际账户、无 .env、无 app.db 或 instance 的干净检出根目录执行。先依据 requirements.txt 准备独立 Python 环境并按 desktop/package-lock.json 安装 Node 开发依赖。已有环境可直接复用。示例使用 Bash、Python 3.13 和 Node 22.13 以上。受限环境使用预装或批准的本地依赖，禁止用真实服务补足缺项。

```bash
R=docs/reviews/student-practice-w6-20261218/d1-12
# 仅在独立环境尚未准备且允许获取依赖时执行下面三行
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix desktop ci --ignore-scripts --no-audit --no-fund
# 以下检查不需要安装或运行 Electron 二进制文件
bash "$R/portable/run.sh" units
for mode in reading listening exam; do bash "$R/portable/smoke.sh" "$mode"; done
bash "$R/portable/node.sh"
node --test "$R/../d1-11/states.test.cjs"
```

[测试前提和检查范围](portable/USAGE.md)。本机交接时，后端选集 285 项中 280 通过，暂停、最低版本、扫码两项和双名单共 5 项按能力声明跳过。依赖真实写作素材的用例单独排除，未运行依赖真题的 test_review_pair_data.js。三场合成服务检查预期 ENTRY 200 和清理完成。Node 210 项及另跑 13 项均通过，含额外的 3912 组事件次序检查和计时边界。新命令不覆盖实际 Electron 窗口、登录作答、真实切屏、锁屏休眠、整场模考、Windows 和 iPad。Node 验证在临时目录编译，使用事件替身。要运行真实 Electron，需另备匹配的二进制文件和安全的隔离驱动。

在本地打开 [D1.9 模考对照](../d1-9/media/Sage-Path-D1.9.html)、[D1.10 六类页面](../d1-10/media/Sage-Path-D1.10.html)、[D1.11 十九个场景](../d1-11/media/Sage-Path-D1.11.html)。HTML 内嵌合成界面，GitHub 文件预览不能替代本地打开。另见[统一视觉规范](../d1-10/VISUAL_SPEC.md)、[规范增补](../d1-11/VISUAL_SPEC.md)和[真实设备待验清单](../d1-10/PHYSICAL_RETEST.md)。

## 资料边界

- 阶段目录 D1.1–D1.11 内的说明、旧脚本及证据反映原机历史情况。路径已经脱敏，部分链接已改为仓库内相对位置。旧版 files.json、delta.json、inherited.json 等历史摘要不用于核对改写后的文档。请勿直接运行旧版 run.sh、npm run test:mac 等原机命令。
- 本分支没有原机应用资料、依赖目录、私有配置、原始日志、真实题库、额外校园照片或真实业务库。无法提供已缺失的 PWA-2H 原工作树及其独立工具。当前分支包含桌面候选继承的学生端产品代码，PWA-2H 真机进度单列。请用现有工具和合成数据构建自己的独立证据。
- 所有发布决定由负责人单独确认。不得推送 main、触发部署、上传小程序、动生产数据或向外部分享用户资料。本次交接只授权推送独立分支。
