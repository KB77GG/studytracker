# 搭配中文释义实施与验证记录

> 当前已于2026-12-03发布，充值恢复后累计13,339条中文生效，353条待核查；详见 [最新记录](release/recovery-20261203/README.md)。下文保留12月2日本地验收的历史状态。

日期：2026-12-02。用户已授权实施，要求前端整洁。功能已在本机完成；没有 commit/push/deploy、生产迁移/导入或小程序上传提审发布。

## 工作树与范围

- 实施树：`/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker`；分支 `codex/vocabulary-collocation-zh-20261202`；HEAD/基线 `e9581971b92eeb66aa188d8a0bdc0c9ea1f1b4a0`，开工 clean。
- 原资料树：`/Users/zhouxin/Desktop/studytracker`；main / `6ded77d24586327ad94e151e172ae4811b4a2eed`，behind 193。原有 8M/27 顶层 U/0 staged；保留其他改动，只镜像两交接，不拥有本轮产品代码。
- 新增独立译文字段/helper、候选生成与人工维护、独立迁移/回填/条件回滚；接入网页熟悉、普通答后/订正、复习答后和恢复。原英文继续用于出题，新译文不进入题目生成、判分或任务 hash。
- 前端复用既有字体/颜色，搭配按行左右对应、轻分隔、克制字号；手机答后材料减少嵌套卡片边框。缺译或失效直接保留英文。
- 完整工作树状态见 `worktree-status.json`，19个产品/测试/CI文件的 SHA 见 `product-manifest.json`。未修改 app.py、api/miniprogram.py、小程序前端或生产配置。

## 自动验证

以下命令在实施树执行，`.venv` 当时为原资料树环境的临时软链接，结束时已删除。复跑可使用 `/Users/zhouxin/Desktop/studytracker/.venv/bin/python`，或在本树建立项目环境。

```bash
TZ=UTC .venv/bin/python -m unittest tests.test_vocabulary_collocation_glosses tests.test_vocabulary_context_availability tests.test_vocabulary_group_learning tests.test_vocabulary_group_learning_api tests.test_vocabulary_autonomous_review tests.test_vocabulary_answer_contracts tests.test_task_planner_resources tests.test_practice_vocabulary_web tests.test_practice_vocabulary_routes tests.test_practice_vocabulary_feedback tests.test_practice_vocabulary_recovery tests.test_practice_vocabulary_adversarial tests.test_vocabulary_review_performance tests.test_vocabulary_cache_lifecycle -q
TZ=UTC .venv/bin/python -m unittest tests.test_vocabulary_collocation_glosses -q
node --test tests/test_practice_vocabulary_core.js tests/test_practice_vocabulary_answer_contracts.js tests/test_practice_vocabulary_timing.js
TZ=UTC /tmp/studytracker-collocation-py310/bin/python -m unittest tests.test_vocabulary_collocation_glosses tests.test_practice_vocabulary_web tests.test_practice_vocabulary_feedback tests.test_practice_vocabulary_recovery -q
```

- Python 3.13 主回归 **213 通过**（`python-tests-final.log`）。随后增加去重/断点测试，新模块 **9 通过**（`collocation-tests-final.log`）；两者重叠，不相加。
- Node **92 通过**（`node-tests-final.log`）。新增验证逐条中英、无译文/错配回退、HTML 字面文本和三个展示位置。
- 原生 Python 3.10.20 独立轻依赖环境 **28 通过**（`python310-tests-final.log`），未使用兼容补丁。环境由本机 uv 已安装解释器创建，安装 Flask / Flask-Login / Flask-SQLAlchemy / requests / PyJWT / pypinyin / websocket-client / certifi / openpyxl / pyphen / pytest。
- 覆盖同源新版/撤回/源变化、旧 groups_json 与任务 hash 不变、真实题目对象与 ID 不变、未答不下发译文、反馈/刷新恢复、教师 CAS 冲突与学生403、旧整词批准不批准新译文、迁移/导入/回滚、Qwen 严格原文契约（mock）。
- 首次 212 项中 1 项失败：旧复习反馈测试精确字典未包含新增字段；改为实际已审核搭配数据并增加未答不暴露断言后通过（保留 `python-tests.log`）。首次使用旧共享 Python3.10 环境失败于 Flask-Login 导入；改用独立临时环境验证通过（保留 `python310-tests.log`）。

静态检查命令（通过，结果 `static-checks.log`）：

```bash
.venv/bin/ruff check api/qwen.py services/vocabulary_collocation_glosses.py services/vocabulary_group_learning.py services/practice_vocabulary_web.py services/vocabulary_autonomous_review.py scripts/backfill_vocabulary_collocation_glosses.py scripts/migrate_vocabulary_collocation_glosses.py tests/test_vocabulary_collocation_glosses.py
.venv/bin/black --check services/vocabulary_collocation_glosses.py scripts/backfill_vocabulary_collocation_glosses.py scripts/migrate_vocabulary_collocation_glosses.py tests/test_vocabulary_collocation_glosses.py
node --check static/js/practice_vocabulary_render_details.js
node --check static/js/vocabulary_collocation_editor.js
git diff --check
```

新 Python 模块已加入 CI 的 account-provisioning/vocabulary 作业；本轮未推送，远端 CI 未运行。未运行依赖重模型的整库测试。

## 实际浏览器与版式

Chromium + Playwright 1.65.2，真实学生页面、真实蓝图及 API，合成账号/词条/内存数据库；没有代真实学生答题。后台弹窗使用真实模板内容及 API，但外层为隔离 shell，未验完整生产后台导航。

```bash
TZ=UTC .venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/serve_fixture.py
# 另一个终端；依赖当时安装在 /tmp/studytracker-collocation-qa
NODE_PATH=/tmp/studytracker-collocation-qa/node_modules QA_CHROME='/Users/zhouxin/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing' node docs/reviews/vocabulary-collocation-zh-20261202/browser-check.cjs
```

13 项检查通过，pageErrors=0；综合训练走通「熟悉 → 故意答错 → 中文反馈 → 刷新 → 订正 → 完成」（1次订正）；复习走通「答题 → 中文反馈 → 刷新 → 结算 → 返回熟悉」；后台真实保存审核译文成功。宽 320/390/768/1280/1440 未见横溢出。证据见 `browser-results.json` / `browser-check.log` 和截图。

首轮脚本误用 reading 模式断言立即订正，reading 正常结束却无订正；调整为 comprehensive 场景后通过，未为测试改变产品规则。学生页保留既有内部纵向滚动和固定底栏，截图不代表全屏能放下全部反馈。未验 Safari、手机真机、真实音频和完整生产后台。

![桌面熟悉材料](familiarity-desktop.png)

移动端熟悉见 `familiarity-mobile.png`，答后见 `feedback-mobile.png`；桌面答后/复习/教师编辑分别见 `feedback-desktop.png`、`review-feedback-desktop.png`、`editor-desktop.png`。

## 数据盘点与样本

仅通过已配置 SSH alias 运行只读 sqlite3 查询词书/词条；没有读取学生/成绩/账号、应用配置或密钥，没有导入生产 app。

```bash
ssh -o BatchMode=yes -o ConnectTimeout=10 aliyun-server 'python3 -' < docs/reviews/vocabulary-collocation-zh-20261202/read_inventory.py
TZ=UTC .venv/bin/python docs/reviews/vocabulary-collocation-zh-20261202/verify_sample.py
```

盘点 `production-word-inventory.json`：未删除词书 30,282 词条，16,179 有搭配；新列尚不存在，实际新字段译文覆盖为0。4条有搭配 reserve 来源的已审样本在 `reserve-reviewed-sample.json`，由本轮 agent 核对释义，未声称老师已复核；另2条没有搭配不处理。样本在临时合成 SQLite 的 dry-run4/import4/repeat unchanged4/rollback4，均0冲突/invalid，原字段未改（`sample-import-check.json`）。没有生产导入。

本机进程及已有本机配置未提供可用 Qwen key；未执行真实模型请求/全量生成，没有读取或搬取服务器密钥。候选的语义质量、按书覆盖率/异常清单、生产首批显示仍待后续。已交付工具支持去重、断点续跑及显式审核，不把功能完成当作16,179条译文已补齐。

## 交接与下一步

两树 `docs/CODEX_HANDOFF.md` / `docs/WORKLOG.md` 已更新，实施树计划头部链接本报告。仅本机可读，未 commit/push/deploy；生产本轮只有只读词条盘点，后端/网页仍未发布此功能，DB无新列/无写入，小程序未改未上传提审发布。临时5122服务已停止，临时 .venv 软链接已删除。

下一位 agent：进入实施树核对 Git → 配置本机 Qwen 凭据并按词书生成/语义审核 → 按 `docs/VOCABULARY_COLLOCATION_GLOSSES.md` 核对生产部署脚本/备份和迁移计划 → 获得对应提交/推送/生产写入与发布授权后，先加列、再部署、再样本和分书导入。不可在旧资料树 pull 覆盖既有改动。
