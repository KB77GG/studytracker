# W0–W3 远端审阅与修复记录（Claude，2026-12-17）

审阅对象是 `codex/student-practice-wechat-login-20261217`，基线 `675e9426`，审阅时最新提交 `0e16007e`。

修复都在 `claude/loving-gates-ie47p2` 上，从 `0e16007e` 开出，一个提交只做一件事。

- 没有合入 main，没有部署。
- 没有改动、上传或发布小程序。
- 没有连接生产服务，没有使用真实账号或生产数据。所有复现都用临时 SQLite 和合成身份。

除非另外注明，文中行号以 `0e16007e` 为准。

## 结论

- 原结论"不建议合入"的四个阻断点已经修复。每一项都有回归测试，改动前失败、改动后通过。
- REMOTE_REVIEW 要求保持原始返回值的两条用例，期望值一个没改，现在直接通过。
- 合入前还需要拍板的事见第四节，上线前要在服务器上手动做的事见第五节。
- 第六节的问题与本分支无关，但仓库是公开的，建议尽快处理。

## 一、修复清单

| 问题 | 严重程度 | 提交 | 回归测试 |
|---|---|---|---|
| 全局材料门禁抢在路由自身校验之前（含两项已知问题） | 阻断 | `11ff74a` | `tests/test_practice_task_links_app.py`，两条原用例 |
| 全空卷的 `wrong_numbers` 为空，旧小程序显示"全部答对" | 高 | `6f90077` | `tests/test_practice_blank_numbers.py` |
| 旧课堂标记加学生姓名，可以把记录写到学生名下 | 高 | `94ac49e` | `tests/test_reading_study_tasks.py` 新用例，两条词汇用例恢复通过 |
| 考试模板固定哈希对不上 | CI | `929fbb0` | `tests/test_exam_integrity_e2e.py` |
| CI 一个步骤失败，后面的步骤全被跳过 | CI | `2858a6b`、`ea0dd4b` | actionlint |
| 任务归属查询逐行扫描整张任务表 | 高 | `06f10a6` | `tests/test_practice_owner_filter.py` |
| 课堂口令没有尝试次数限制，默认值写在公开仓库里 | 高 | `ec58170`、`5a9ca06` | `tests/test_classroom_passcode.py`、`tests/test_classroom_passcode_app.py` |
| 部分历史作业上线后可能"消失"，没有工具查 | 中 | `b119891` | `tests/test_audit_practice_task_visibility.py` |
| 无权访问页登录后回不到原链接 | 低 | `44d5059` | `test_practice_task_links_app` 新用例 |
| 学习桌"最近练习"逐条查询任务 | 低 | `2105a3a` | `tests/test_study_desk_recent.py` |
| 我自己引入的：P0-1 让一个抽取测试缺少 `g` | CI | `b2efc56` | `tests/test_exam_sprint_store.py` |

## 二、各项说明

### 1. 门禁顺序（阻断，`11ff74a`）

**位置**：`app.py:1969` 把 `practice_materials.protect` 注册成全局 `before_request`。没有账号、员工或课堂身份时，`services/practice_materials.py:220-222` 直接返回 403，路由自己的校验没有机会执行。

**受影响的旧入口**：

| 入口 | 基线 | 分支 |
|---|---|---|
| 小程序精读内嵌网页（`?task_id&token`，已知问题 1） | 200 | 403 |
| 未登录打开精读记录页 `/reading/study/review`（已知问题 2） | 302 | 403 |
| 机经听力 `/listening/jijing/<id>?task_id&token` 及取卷、交卷接口，已发布小程序在用 | 200 | 403 |
| 未登录打开 `/tasks/question-types` | 302 | 403 |
| 精读术语表 `/api/reading-study/glossary` | 200 | 403 |

**改动**：

- 员工页面和接口（精读记录 5 个、题型教师 4 个）以及术语表不再经过材料门禁，由各自的 `@login_required` 和角色检查处理（`SELF_CHECKED`）。
- 没有任何身份时，只有任务链接可以通过：
  - 精读的 7 个路由交给原有的 `reading_study_tasks.requested_task()` / `load_context()` 校验；
  - 机经的 3 个路由要求 `task_id` 加上该任务的 `listening_access_token`，用常量时间比较，并继续检查任务日期、part 和归属。
- 凭链接打开的机经页面，音频改成签名地址（`?play=`），`templates/listening/jijing_part.html:590` 的正则同步放行。

**验证**：

- 两条原用例不改期望即通过。
- 新测试用不带 cookie 的客户端模拟小程序内嵌网页：打开页面、取签名音频、交卷都成功。
- 以下情况全部拒绝：没有 token、token 错误、他人账号、任务过期或未到日期、part 不对、查询参数和请求体里的 token 不一致。
- 员工页恢复 302 跳转登录，术语表公开，题库目录仍需权限。

**没有恢复**：题型专项的 token 链接和 7 天热榜阅读仍需网页账号，见第四节。

### 2. `wrong_numbers` 的含义（高，`6f90077`）

**位置**：`services/ielts_practice_scoring.py:357`，未作答的题被移出了 `wrong_numbers`。

**复现**：一份全空的剑桥阅读卷，`wrong_numbers` 从基线的 40 个变成 0 个。

**影响**：

- 已发布小程序的教师端显示"全部答对"（`miniprogram/pages/teacher/homework/index.js:930-936`）。
- 成绩备注写成"错题 无"（`app.py:1120-1127`、`1167-1174`）。
- 模考和学生端剑桥结果页也读这个字段。

**改动**：`wrong_numbers` 恢复为"凡未得分的题"，另加 `blank_numbers` 列出其中未作答的题。教师明细里错答和未答的拆分本来就基于 `results_json`，不受影响。

### 3. 旧课堂标记（高，`94ac49e`）

**位置**：`app.py:2473` 只认新的课堂房间，旧的 `classroom_unlocked` 标记被忽略。教室电脑上残留旧标记时，输入学生姓名就能以学生身份写词汇记录：两条词汇用例期望 403，实际 200。

**改动**：

- 旧标记（cookie 或会话）不授予课堂权限，但一律拒绝姓名身份。
- 精读任务恢复基线的拒绝："课堂模式不能代学生完成任务"。

**新测试**：带旧标记的浏览器拿学生 token 交精读，返回 403，没有写入记录；干净的浏览器返回 200。

### 4. 考试模板哈希（`929fbb0`）

分支在 `listening/test_practice.html` 和 `reading/test_practice.html` 里加了练习用的脚本，测试里固定的哈希因此对不上。

**核对**：

- 新增内容都在 `not exam_context` 分支里。
- 考试模式下练习的交卷按钮隐藏，交卷仍走 `ctx.submit_url`。
- 用 Chromium 在基线和本分支上各跑一遍真实模考，使用考试完整性测试的夹具服务器。结果：58 个请求逐个相同，localStorage 相同，写入数据库的答案相同，没有 JS 错误。

据此更新了固定哈希，注释里写明依据。

### 5. CI（`2858a6b`、`ea0dd4b`）

- 每个任务的安装步骤加 `id: deps`，后续步骤的条件改为 `if: ${{ !cancelled() && steps.deps.outcome == 'success' }}`。
- 一个步骤里有多条命令的，改成先记录状态、最后统一退出，前面的命令失败不会跳过后面的。
- lint 仍是建议性检查，但 ruff 检查失败后格式检查照常输出。
- 已用 actionlint 校验工作流语法。

### 6. 任务归属查询（高，`06f10a6`）

**位置**：`services/practice_access.py:71-96` 对每一行任务做相关子查询，新加的 `models.py:581` 字段没有索引。

**改动**：

- 加部分索引 `ix_task_practice_student_id`，只索引非空值。启动时 `ensure_owner_index()` 幂等补建，旧库没有这一列时跳过。
- 查询改成从学生出发的三段 `UNION ALL`：计划分支、绑定分支、唯一同名的旧任务分支。
- 生产库没有 ANALYZE 统计，SQLite 会挑选择性很低的索引（`is_deleted`、`cancelled_at`）。用 `+0` 和不带 ORM 注解的表别名，把它引到正确的索引上。

**一致性**：

- 随机 400 个任务，逐个与 `owns()` 比对。
- 另与原表达式比对 5 个随机种子（27 个档案、6000 个任务），0 差异。

**性能**（合成 13.5 万个任务，不做 ANALYZE，与生产相同）：

| 查询 | 改前 | 改后 |
|---|---|---|
| 本人全部任务 | 62 ms | 2 ms |
| 已完成任务的时长合计 | 53 ms | 2 ms |
| 今日任务 | 1.85 ms | 2.2 ms |

测试同时检查查询计划走这个索引，没有全表扫描，也没有相关子查询。

### 7. 课堂口令（高，`ec58170`、`5a9ca06`）

**尝试次数**：

- 同一客户端 10 分钟内失败 10 次后锁定，返回 429；成功一次就清零。口令比较用 `hmac.compare_digest`。
- 客户端取 `remote_addr`。请求来自本机反代时，取 `X-Forwarded-For` 的最后一项，也就是 nginx 自己追加的那一项，伪造前缀换不来新的次数。
- 计数存在进程内存里，符合生产 `workers=1` 的部署；重启会清零计数，但不会开房。

**默认口令**：

- GitHub 上的仓库是公开的，`config.py` 里的 4 位默认口令任何人都能看到。而本分支上线后，进入课堂就能看所有试卷的答案。
- 所以默认值已删除。服务器没设 `CLASSROOM_PASSCODE` 时课堂模式关闭，`/classroom` 明确提示还没设置口令，启动日志告警；设了但少于 8 位也会告警。
- 已经开着的课堂房间不受影响，到期为止。

**没做**：只允许已登录的老师开房，这需要产品决定，见第四节。

### 8. 可见性对比脚本（中，`b119891`）

新规则下，有些任务不再算在学生名下，例如：

- 所属计划或计划项已删除的任务；
- 同名档案不止一个时的旧任务。

上线前请在 Mac 上对生产库副本运行这个脚本。它以只读方式打开文件，复制进内存后再查询；只输出汇总数字，不输出姓名。

```sh
sqlite3 app.db ".backup /tmp/visibility-audit.db"
python scripts/audit_practice_task_visibility.py /tmp/visibility-audit.db --since 2026-09-01
# 需要逐条核对时加 --ids 20，每类最多列出 20 个任务 id
```

输出的分类：

- 不变：同一个学生。
- 收窄：有同名学生时，现在只给任务真正的主人。
- 换人：主人的姓名和任务上的姓名不同。
- 前后都没人看到。
- 被隐藏，并按原因细分：绑定的档案不存在或已删除、计划项不存在、计划项已删除、计划不存在或已删除、计划属于别的学生、绑定了别的学生、姓名与其他档案或已删除档案重复。

### 9. 低严重度（`44d5059`、`2105a3a`）

- 无权访问页的"账号登录"和"课堂入口"带上当前页面，登录后回到原链接。以前一律回练习中心，学生要再找一遍作业。
- 学习桌"最近练习"从已有的表连接里加载任务。最多 240 条记录，不会再多出最多 240 次查询。

### 10. 我自己引入、已修复的问题（`b2efc56`）

- P0-1 让 `jijing()` 读取 `g.task_link`。`tests/test_exam_sprint_store.py` 会把这个函数抽出来单独执行，它的命名空间里没有 `g`。
- 第一次推送前我没有在本地跑完整 CI，GitHub 上运行 49974466279 的"Test weekly exam sprint source and public pages"因此失败。
- `b2efc56` 补上 `g` 替身后通过。之后每次推送前都先在本地跑完整 CI。

## 三、验证

- 本地按 `ci.yml` 逐步运行 test、account-provisioning、task-planner 三个任务的全部步骤（安装步骤除外）：`ea0dd4b` 上 28/28 步通过。之后 `5a9ca06`（课堂口令）只改了课堂入口，重跑了受影响的测试和下面的复测，全部通过；GitHub CI 在 `5a9ca06` 上的结果见交接文档。
- REMOTE_REVIEW 列出的复测：在 `5a9ca06` 上：`w2 access` 通过；`node --test tests/test_practice_wx_media.js` 4/4；`w3` 的 coverage、contracts、browser（Chrome 158）通过；`regress.py` 132 项通过。
- `w3 devices`（Playwright WebKit 设备模拟）：这个环境没有 WebKit，没有跑。
- 真机微信内嵌网页、真实网络、线上 nginx 配置和生产数据都没有验证。

## 四、需要你或 Codex 决定的事

1. **题型专项 token 链接和 7 天热榜阅读**：分支要求网页账号，我没有恢复成凭链接打开。涉及的链接是 `/practice/question-types/task/<id>?token=` 和 `/practice/sprint/reading/<id>`。如果保持收紧，先在 Mac 上跑 `scripts/practice_account_coverage.py`，看有多少学生设了网页密码。
2. **课堂开房方式**：继续用口令，还是只允许已登录的老师开房。分支已经在开房时登出当前用户，改成"老师开房"的改动不大。
3. **词汇模块的姓名入口**：试卷、精读、写作、题型都只认账号，词汇仍可凭姓名进入（旧课堂标记的漏洞已堵上）。二选一：改成只认账号，或者作为唯一保留的姓名入口写进文档。
4. **教师页面的账号监视脚本**（`templates/base.html:25`）：老师在另一个标签页换账号，教师页会跳到 `/practice`。它在身份切换时保护员工页面，所以我没改；要不要缩小范围由产品决定。
5. **查看时自动重新判分被删除**（基线 `app.py:1192`）：当天修正的答案不会再回写到已交的卷子上。请确认这是有意的。
6. **登录页地图**：`schools.json` 不在分支里，上线后每次打开登录页都会多一个 404 请求。学校标志、QS 排名和品牌还涉及商标与广告合规。建议拆成单独的 PR。
7. **重复导入**：`app.py:152-153` 重复导入 `StudySession`，基线就有，本分支没动，留给专门的清理提交。

## 五、上线前的手动步骤（Git 之外）

1. **nginx**：7 个受保护目录必须经过 Flask 鉴权，最好鉴权后用 `X-Accel-Redirect` 交还 nginx 发文件，不占 Flask 线程。如果线上 nginx 仍然直接提供 `/static`，新门禁根本不会执行，答案文件照样公开。上线后用无痕窗口自查一次。
2. **课堂口令**：在服务器环境里设置至少 8 位的随机 `CLASSROOM_PASSCODE`。不设的话，上线后课堂模式是关闭的。
3. **通知老师**：
   - 开课堂会登出当前账号；
   - 旧的 180 天免输口令失效，每台教室电脑都要重新输入；
   - 课堂 8 小时后过期。
4. **上线时段**：本地草稿的键名变了，签名音频 2 小时过期。选没有学生作答的时间上线。
5. **核对索引**：部署后 `sqlite3 app.db ".indexes task"` 应该包含 `ix_task_practice_student_id`。
6. **可见性对比**：上线前跑第二节第 8 条的脚本，确认被隐藏的任务数量可以接受。

## 六、仓库公开带来的密钥问题（基线就有，与本分支无关）

GitHub 上的 `KB77GG/studytracker` 是公开仓库，`config.py` 里的兜底值任何人都能读到。

- **微信小程序 AppSecret**：环境变量缺失时，`WECHAT_SECRET` 用一个写死的值。请到微信公众平台重置 AppSecret，新值只放在服务器环境变量里，再删掉代码里的兜底值。只删代码不能让旧值失效，必须重置；旧值留在 Git 历史里。
- **Flask `SECRET_KEY`**：环境变量缺失时用开发用的固定值。如果生产没设，任何人都能伪造登录会话。请在服务器上确认 `.env` 或环境里设了随机的 `SECRET_KEY`，只确认有没有，不要把值贴出来。
- **课堂口令默认值**：本分支已删除，见第二节第 7 条。

本文不包含任何密钥的值。

## 七、复测命令

在装好依赖的检出目录里运行：

```sh
# 本分支新增的轻量测试（不导入 app.py）
.venv/bin/python -m unittest tests.test_practice_owner_filter tests.test_audit_practice_task_visibility \
  tests.test_study_desk_recent tests.test_classroom_passcode tests.test_practice_blank_numbers \
  tests.test_reading_study_tasks tests.test_exam_sprint_store

# 需要应用的回归测试：私有配置、临时 SQLite、禁止联网
.venv/bin/python -B docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_reading_study_app tests.test_reading_study_tasks_app tests.test_reading_study_task_ownership \
  tests.test_practice_task_links_app tests.test_classroom_passcode_app

# 全量：按 .github/workflows/ci.yml 的各步骤运行；REMOTE_REVIEW 的复测命令不变
```
