# Claude 接手 · 先修模考判分，再做单人换卷

2026-12-22 · Sage Path 学生端 · 本轮交付为审阅与方案，尚未实现后续修复或换卷。

**先读两份文件。** [独立审阅结论](CODEX_REVIEW_RESULTS.md)列出 P1、P2、证据、Mac 四步结果和复跑方法。[教师单人换卷并推送方案](EXAM_REPLACEMENT_PLAN.md)列出交互、事务、跨端切换与 S01–S11 验收。

## 获取本次完整交接

在新目录拉取。分支基于此前 Claude 的 `32a0d2d5`，已含原审阅代码、历史和合成工具。无需从别的电脑复制未提交文件。若已在旧分支工作，保留其改动并另用干净检出。

```bash
git clone --single-branch --branch codex/d112-review-exam-replace-20261222 https://github.com/KB77GG/studytracker.git sage-path-review-next
cd sage-path-review-next
cat AGENTS.md CLAUDE.md
head -n 24 docs/CODEX_HANDOFF.md
head -n 16 docs/WORKLOG.md
git status --short --branch
git log -5 --oneline
git merge-base --is-ancestor 32a0d2d52552e87325181032142457d3d1e36f07 HEAD
git diff --name-only 32a0d2d5 HEAD
R=docs/reviews/student-practice-w6-20261218/d1-12
cat "$R/CODEX_REVIEW_RESULTS.md" "$R/EXAM_REPLACEMENT_PLAN.md"
```

首次检出交接提交时，差异只含文档。实际开发请基于这一提交在自己的独立工作分支逐阶段完成，保留本次交接基线。不要将该分支整体合入 main。原审阅对象已比当时主线多 94 个提交。

## 给执行者的任务顺序

1. **先处理线上已有的网页改卷风险。** 按 W1–W5 用合成卷建立失败对照，再修版本固定、错判、写作批改及学生复盘。覆盖手动交、到期收、草稿、重新打开、并发预览、跨端获准接续、历史场次和损坏降级。给出能独立于桌面提交审阅的网页改动清单。主线 CI 有一行需手工兼容。原 `ca0c6016` 不可直接作为已通过的补丁。修复上线前，有人在考网页模考时不要向主线推送试卷变更。
2. **再处理 M1–M2、D1–D4。** 监考核实口径、回执绑定、旧稿、换版和返回定位分别验证。保留现有防作弊要求。补齐 [Mac 四步](EXAM_FIX_D112.md)中未完成的全屏红钮，窗口或监考逻辑再改时重新跑四步。非 Mac 环境注明待验，不以其他平台替代。正式桌面模考保持关闭。
3. **随后做单人换卷。** 老师一次发出，服务器替换该生旧场，学生前台自动进入新准备页。没有学生申请、二次审批或另行作废步骤。不要只生成一个链接就算完成。先做服务端原子替换，再接现有教师后台、网页和桌面。重复材料提醒为可选增强。
4. **每个阶段单独交付。** 记录基线、受影响路径、合成对照、实际命令、失败与跳过、回退方案、剩余风险及下一步。把观察转成断言，区分代码核对、服务测试、真实窗口与未验证的结论。在 [规范交接](../../../CODEX_HANDOFF.md) 和 [工作日志](../../../WORKLOG.md) 更新进展。

## 约束和历史入口

- 只用合成数据、隔离代码导出、临时数据库、独立客户端资料、回环服务和模拟外呼。不要直接导入日用业务树 `app.py`。公开资料不得包含监考问题的具体触发方法、可识别学生的信息、访问凭据或本机配置。
- 本轮仅授权 Codex 推送这份独立文档交接。原 Claude 分支、main、生产服务、真实数据库、真题素材及小程序发布链均未更改。后续提交、推送、合并、部署、迁移或发布按负责人另行授权执行。
- 原材料供核对历史范围和证据，后续判断以本次独立审阅及新复验为准。见[原委托](CODEX_REVIEW.md)、[D1.1–D1.11 复盘](REVIEW_BEFORE_D112.md)、[D1.12 验收](REVIEW_AFTER_D112.md)、[原任务书](CLAUDE_REVIEW_AND_D1_12.md)、[复测环境](portable/USAGE.md)。
