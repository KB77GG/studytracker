# W4.1 六项修复交付报告（交 Codex 再次独立验收）

**2026-12-17 · `claude/w4-1-fixes` · 基于 `codex/w4-1-handoff-20261217@3783323f`（其基线是 `bcbe5e1`）**

按 [CODEX_W4_ACCEPTANCE.md](./CODEX_W4_ACCEPTANCE.md) 执行：先用 [codex_w4_recheck.py](./codex_w4_recheck.py) 在 `bcbe5e1` 复现（退出 1，六项全部复现），每项先补正式回归测试并确认它在修复前失败，再修复。没有放宽任何断言或权限，原有 W3.1、W4 功能和测试都保留并通过。

本轮没有进入 W5，没有合并 main，没有部署，没有上传或发布小程序，没有连接生产环境或真实账号，没有处理线上密钥。

## 复测脚本前后对照

`codex_w4_recheck.py`：`bcbe5e1` 退出 1，`HEAD` 退出 0。

| 标记 | `bcbe5e1`（修复前） | `HEAD`（修复后） |
|---|---|---|
| DRAFT | 跨学生 True，跨作业 True | 跨学生 False，跨作业 False；同作业刷新续答 True |
| SWITCH | `confirmed 200`，浏览器变回甲 True | `expired 410`，变回甲 False |
| DETAIL | 生成凭据 True、展示 True；其他教师 `403 200 200` | 生成 False、展示 False；其他教师 `403 403 403` |
| TOGGLE | 停用 `disabled` → 重开 `confirmed` → `200`，登录 True | `disabled` → `cancelled` → `410`，登录 False |
| CANCEL_CLIENT | 阶段 `cancelled`，提示“不会登录” true | 阶段 `used`，提示“不会登录” false |
| CONTENT | 表格 False，共享选项 0/5 | 表格 True，选项 5/5；音频 206、100 字节，匿名 403 |

`CANCEL_AFTER_CONSUME`（后端在电脑已登录后取消）前后都是 `200 used`，这是正确的服务器回答。问题出在小程序没有按它提示。

## 六项修复

### 1. 机经未交草稿串号（`44eb1f8`）

- **原因**：草稿键是“篇目 + 旧姓名字段”，缺省为 guest，而且在作业确认之前就恢复。
- **新键**：服务端新增 `services/jijing_draft.scope()`，给页面一个不透明草稿键。
  - 键 = HMAC(已确认的账号，作业及其已提交次数或自主练习轮次，材料内容摘要)。
  - 键里没有姓名、账号或作业令牌。
- **不给键、不保存也不恢复的情况**：
  - 教师、课堂模式、匿名自主练习，这些都是共用屏幕；
  - URL 里带了作业号，但服务端不能确认这份作业。
- **无 cookie 的微信内嵌页**：只有作业链接通过校验，才按该作业保存。
- **何时恢复**：服务端确认了作业、页面不是只读、也没有已提交记录，三者都满足才恢复。
- **提交后**：同步成功即删除草稿；重做（提交次数变了）使用新键。
- **旧格式草稿**（`listening_jijing_answers_*`）：无法确认归属，加载时直接删除，不迁移。
- **新测试** `tests/test_jijing_draft_scope_app.py`，4 项，已加入 CI，覆盖：
  - 同作业刷新同键；
  - 换作业、换学生、提交后重做、自主练习换轮、材料变化都换键；
  - 教师、课堂、未确认作业不给键；
  - 页面脚本在作业确认和只读判断之后才恢复，保存时检查键、确认和只读。
- **浏览器验证**：Codex 复测脚本里的 Chromium 草稿检查通过。
- **附带改动**：`test_exam_sprint_store` 只执行路由函数本身，为新依赖补一个桩，断言不变。

### 2. 同一浏览器换号后，旧扫码批准仍可登录（`4c822d8`）

- **新增** `web_session.end()`。`start()` 和 `end()` 共用 `_leave()`，它清理：
  - 按姓名练习；
  - 课堂房间；
  - 模考范围；
  - 本浏览器未完成的扫码登录：调用 `practice_qr_login.abandon()`，同时作废数据库里的请求和会话里的浏览器证明。
- **调用点**：密码登录、`/logout` 和课堂口令进入都走这条路径。
- **扫码登录本身**：在登录前已经取走会话里的请求，所以不会作废自己。
- **数据库访问**：会话里没有扫码请求时，不访问数据库。
- **新测试**（`test_practice_qr_login_app`）覆盖：
  - 甲只扫码；
  - 甲已确认、电脑还没完成；
  - 乙仍登录时旧票据得到 410；
  - 乙退出后不能恢复甲；
  - 重放换号前保存的会话 cookie 仍是 cancelled；
  - 单独退出，以及进入课堂；
  - 之后重新扫码仍能正常登录，密码登录不受影响。

### 3. 教师二级明细生成学生凭据、权限不一致（`f1ce580`）

- **`/tasks/<id>/listening`**：
  - 先用任务级 `staff_can_review` 判断：任课教师、助教、管理员可以看；
  - 不再生成 token；
  - 原来的“打开练习页”改为“查看题目和音频（只读）”，回到只读预览；
  - 整套 Test 改为跳到不带作答凭据的题目页。
- **`/tasks/question-types/<id>/result`** 与 repush 接口同样使用 `staff_can_review`。
- **新测试**（`test_staff_task_preview_app`）：有 token 和无 token 两类任务，从预览逐层点到二级页。
  - 任课教师、助教、管理员仍能看到 200，页面不含任何凭据，数据库里的凭据不变；
  - 其他教师各级 403，匿名跳登录，学生不能打开；
  - 整套 Test 明细不生成凭据。

### 4. 开关关闭再开启，旧批准复活（`dc835d7`）

- **思路**：开关和学习桌名单都从环境变量读取，改动必须重启。
- **改动**：`ensure_schema()`（启动时执行）在建表后，把所有 waiting、scanned、confirmed 请求改为 cancelled。
- **不变的部分**：状态查询仍然只读；已登录的会话不受影响。
- **新测试**覆盖：
  - 停用期间只有轮询；
  - 停用期间完全没有请求；
  - 学习桌关闭再开启；
  - 等待中的二维码重启后不能再扫；
  - 重启前已登录的账号仍保持登录；
  - 重启后的新请求正常。
- **代价**：每次部署重启都会结束正在进行的扫码登录（最长 120 秒内的请求），学生刷新二维码即可。

### 5. 取消扫码时手机误报成功（`8555880`）

- **按服务器回答提示**：
  - 只有服务器回答 `cancelled`，才显示“已取消”。
  - `used`：电脑已经登录，提示到电脑上核对，不是本人就立即退出登录，并告诉老师。
  - `expired`：说明这台电脑不会用它登录。
- **不确定的情况**：网络失败或其他回答进入“请核对电脑”。
  - 保留扫码内容，可点“重试取消”；
  - 离开页面时再发一次取消；
  - 取消进行中防重复点击。
- **确认结果不明时**：倒计时到期后不再说“电脑没有登录”，而是提示核对，并可重试取消问清结果。
- **按产品决定**：
  - 确认按钮上方醒目提示“只确认你正在操作的电脑。不要扫描别人发来的登录码。”；
  - 保留扫码、两端核对码和手机明确确认，不改为手动输入。
- **新测试**（小程序客户端），5 项：服务器确认、used、expired、断网与非常规回答可重试、连点只发一次、离开页面、确认不明后过期、提醒位置。

### 6. 教师预览缺表格和共享选项（`e0c0a23`）

- **原因**：预览只认 `{key, text}` 选项，而机经实际是 `{title, content}`；也没有渲染 `table` 和 `collect_options`。
  - 所以除了验收单列出的表格和共享选项，26–30 题单选选项此前也是空的。
- **表格**：复用 `practice_tables.normalize_practice_tables`，与学生页同一套布局，保留表头和合并单元格，空格位显示题号（如 `[21]`）。
- **选项**：共享选项只显示一次；两种选项格式都支持；去掉重复的字母前缀。
- **题图**：按学生页规则，只显示站内题图资源或网页图片。
- **不变的部分**：所有文本仍去标签后由模板转义；音频鉴权和只读行为不变。
- **显示细节**（`8458ea5`）：空格位题号两侧留空格，如 `different [21] conditions`。
- **新测试**：
  - 合成标记的私有副本逐项核对：表格、五个选项各一次、单选选项、题图、脚本与 `javascript:` 不出现、题号一一对应；
  - 题库全部 345 个机经 part 的表格单元格数、共享选项数和逐题选项数，与预览逐一对照。

## 测试

| 套件 | 修复前（W4 交付） | 现在 |
|---|---|---|
| `test_practice_qr_login_app` | 18 | 20 |
| `test_practice_qr_login_client.js` | 8 | 13 |
| `test_staff_task_preview_app` | 5 | 9 |
| `test_jijing_draft_scope_app` | — | 4（新增，已加入 CI） |

本轮共新增 15 项回归测试，每项都先在修复前失败、修复后通过。

**最终 HEAD 的验证**（报告与交接提交之前的代码提交是 `8458ea5`）：

- `codex_w4_recheck.py HEAD`：退出 0。
- 本地按 `ci.yml` 跑全部步骤：29/29 通过。
- 任务书基线：`run_tests` 5 个模块共 21 项、wx-media 4/4、`git diff --check`、`w2 access` 通过；`w3 check` 的 coverage、contracts、browser 通过，devices 因容器里没有 WebKit 未跑。
- W4 浏览器验收 `qr_e2e.py`：15 项通过。

## 复跑

```sh
export NODE_PATH=<含 playwright 的 node_modules>
.venv/bin/python -B docs/reviews/student-practice-w4-20261217/codex_w4_recheck.py HEAD   # 预期退出 0
P=.venv/bin/python
"$P" -B docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_practice_qr_login_app tests.test_staff_task_preview_app \
  tests.test_jijing_draft_scope_app tests.test_practice_task_links_app \
  tests.test_classroom_passcode_app tests.test_auth_entry_pages
node --test tests/test_practice_qr_login_client.js
```

## 行为变化与未覆盖项

**需要负责人知道的行为变化**

- 每次应用启动都会作废未完成的扫码登录请求。
- 匿名自主练习和课堂模式不再在浏览器里保存机经草稿。
- 旧格式草稿首次打开页面时被删除：上线时可能正在作答、尚未提交的学生会丢失这部分草稿。
- 教师明细页的“打开练习页”改为只读预览。
- repush 只允许任课教师、助教和管理员使用。

**本轮范围外，保持原样**

- 任务列表里整套 Test 的“打开整套”按钮仍是 W3.1 之前的行为：token 存在时，链接到带学生凭据的作答页。它不在本轮六项和 W3.1 的三个按钮之内，未改动。是否一并改成只读，请 Codex 判断。

**未验证**

- 微信真机：扫码、确认页和取消提示的排版。
- 微信内嵌页里 localStorage 的实际隔离。
- iPad 与 Mac 浏览器。
- `w3 devices`：容器里没有 WebKit，需要在 Mac 上复跑。
