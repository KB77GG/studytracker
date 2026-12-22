# D1.12 文件清单

> 审阅问题修复与单人换卷（基线 `96cab0ee` 之后）的文件不在此表，见[复验报告](REVERIFICATION.md)及各阶段说明。

相对 D1.11 `93d57d1c` / 交接提交 `3d71d563`。没有删除文件；历史清单 `stages.json` 与各阶段资料未改。

## 产品

| 文件 | 状态 | 用途 |
|---|---|---|
| `static/js/desktop_tasks.js` | 新增 | 搜索、分类、复盘对应、返回状态与列表控制，仅桌面学习桌加载 |
| `static/css/desktop_tasks.css` | 新增 | 工具栏、折叠区和复盘行样式，仅桌面学习桌加载 |
| `templates/practice/desk.html` | 修改 | 在桌面分支引入以上两个文件 |
| `static/js/desk.js` | 修改 | 传入完整记录，渲染后挂接任务工具 |
| `static/js/desk_v2.js` | 修改 | 桌面首页改用新列表；仅回执标签；单词按钮文字 |
| `static/js/desktop_desk.js` | 修改 | 任务行显示材料、分段和区分编号 |
| `services/desktop_paper.py` | 修改 | 摘要增加 `attempt`，统一 `score_only` 判定 |
| `api/desktop_reading.py` | 修改 | 摘要按当前材料版本核对回执 |
| `api/desktop_listening.py` | 修改 | 同上，含音频版本 |

## 模考修复（R1、R2、R3、R7）

| 文件 | 状态 | 用途 |
|---|---|---|
| `desktop/src/main/exam.ts`、`desktop/src/main/preload.ts` | 修改 | 考试中保留窗口并通知页面 |
| `static/js/desktop_exam_guard.js`、`static/js/desktop_exam.js` | 修改 | 事件时间校正；关窗提示 |
| `services/desktop_exam_guard.py`、`api/desktop_exam.py` | 修改 | 续接页面时间；标记需核实的中断；记录本场试卷版本 |
| `services/desktop_exam_paper.py`、`services/desktop_exam.py` | 修改 | 开考时保存试卷副本，之后都用副本 |
| `services/mock_exam_paper_copy.py` | 新增 | 两端共用：保存、核对和读取本场试卷 |
| `app.py`、`api/mock_exam_student.py` | 修改 | 网页端考试页、交卷和到点收卷取本场试卷 |
| `services/exam_integrity.py`、`api/exam_integrity.py` | 修改 | 汇总待核实中断；新增“已核实中断”操作 |
| `templates/admin/mock_exam_integrity.html` | 修改 | 监考页提示与按钮 |

## CI 遗留修复

| 文件 | 状态 | 用途 |
|---|---|---|
| `templates/practice/_cambridge_review.html` | 新增 | 剑桥听力复盘的三行资源，内容不变 |
| `templates/listening/test_practice.html` | 修改 | 改为引用上面的文件 |

## 测试

| 文件 | 状态 | 用途 |
|---|---|---|
| `tests/test_practice_desktop_tasks.js` | 新增 | 9 项：分类、搜索、筛选、重名、复盘对应、返回状态、列表 |
| `tests/test_practice_desktop_reading_app.py` | 修改 | 回执编号、换版标记 |
| `tests/test_practice_desktop_listening_app.py` | 修改 | 回执编号、音频变更标记 |
| `tests/test_practice_desktop_exam.js`、`tests/test_practice_desktop_exam_app.py` | 修改 | 页面时间、重复投递、中断核实、开考后改卷 |
| `tests/test_exam_integrity_routes.py` | 修改 | 中断核实接口，网页端不受影响 |
| `tests/test_mock_exam_paper_copy.py` | 新增 | 网页端考试中改卷、删卷、副本丢失和写入失败 |
| `tests/exam_integrity_e2e_support.py`、`.github/workflows/ci.yml` | 修改 | 合成题库可编辑、状态目录隔离；CI 加入上一行的测试 |
| `tests/test_exam_integrity_e2e.py` | 修改 | 四个模考页的输出不含精听内容；对应新的模板文件 |
| `tests/test_exam_guard.js` | 修改 | 网页端离开记录的先后顺序 |
| `desktop/test/exam-visibility.test.cjs` | 修改 | 考试前、中、后的关窗行为 |

## 文档与验收（均在 `docs/`）

| 文件 | 状态 | 用途 |
|---|---|---|
| `reviews/…/d1-12/REVIEW_BEFORE_D112.md` | 新增 | 开工前复盘 |
| `reviews/…/d1-12/REVIEW_AFTER_D112.md` | 新增 | T01–T11 验收与实现说明 |
| `reviews/…/d1-12/EXAM_FIX_D112.md` | 新增 | 模考修复说明与 Mac 复验步骤 |
| `reviews/…/d1-12/CHANGED_FILES_D112.md` | 新增 | 本清单 |
| `reviews/…/d1-12/CODEX_REVIEW.md` | 新增 | Codex 审阅入口 |
| `reviews/…/d1-12/README.md` | 修改 | 顶部指向审阅入口 |
| `reviews/…/d1-12/acceptance/` | 新增 | Electron 场景、运行脚本 |
| `reviews/…/d1-12/evidence/` | 新增 | 合成截图与数值：`before`、`compare`、`after` |
| `CODEX_HANDOFF.md`、`WORKLOG.md` | 修改 | 交接 |
