# 网页保存和账号绑定修复：说明和上线步骤

- **基线**：线上版本 `main@f1160de9`。**分支**：`claude/web-save-fix-20261226`。
- **范围**：第六轮复审的 W1、W2，同一段代码里的两个小问题，以及两处账号绑定的核对（负责人 2026-12-26 同意一起修）。
- **没有改**：数据库表、截止时间、计分、收卷规则、小程序。没有新依赖。
- **状态**：没有合并，没有部署，没有连过生产服务器。
- **顺序**：本分支先上线，第二批再以新的主线为基线。

## 改了什么

| 提交 | 问题 | 改法 |
|---|---|---|
| `eac55d77`<br>W1 模考 | 保存的回执回来得慢时，最多只有两次保存在路上，而且同一版答案的重发会一直占着位置。之后改的内容要等回执，到点就丢了 | 新的修改到下一个保存时刻就发出，不等前面的回执。同一版答案最多同时发两次。没有回执的保存最多四个，超出时放弃最早的一个并行保存 |
| `41a5db75`<br>W2 题型专项 | 草稿每次整份覆盖，谁最后到就算谁的。旧页面晚到一步，或另一台设备从旧稿继续做，会换掉已经保存的新答案 | 服务器拒绝旧稿，并把现有草稿交给页面。不同的题合并；同一题显示服务器的答案，本机的那个留在提示里由学生选；被拒之后的新输入保留 |
| `ac3e64ba` | 草稿提示盖住听力页的音量 | 提示贴在顶栏下方 |
| `c19b4922` | 脚本改了，地址没有变，浏览器可能继续用旧脚本 | 四个页面的版本号换成 `20261226-2`。脚本再改而版本号没换，测试会失败 |
| `dae1eedc`<br>老师绑定 | 绑定接口和小程序的老师入口要求不一致 | 老师只能用管理员建的账号和密码绑定。学生、家长的绑定不变 |
| `8bc385a0`<br>家长日报 | 日报接口取学生的方式和其余家长接口不一致 | 按绑定关系取。绑定已停用、档案已删除，或有两份同名档案分不清时，不返回内容 |

**怎样算旧稿**（`services/question_type_drafts.py`）

- 每次保存带三样东西：同一浏览器的编号（多个页签共用）、页面名、接着哪一版草稿往下写。
- 同一浏览器后面的保存已经收下，前面的就不再写入。
- 页面接着的不是现有草稿，也不写入。现有草稿是这个页面自己写的除外，那只是回执还没到。
- 判断和写入在同一次写锁内。截止前到达、排队等写锁的答案照常计入，和模考一样。
- 草稿的版本由答案算出，不用新列。先后编号只在内存里，生产只有一个进程。网站重启后编号清空，版本仍然能挡住旧稿。

**升级前就打开的页面**可以继续用：旧页面加新服务器、旧页面加新脚本都测过。旧页面不报草稿版本，只按编号判断，所以换设备覆盖的问题要重新打开页面才解决。退回以后，还开着的新页面也照常保存。

**账号绑定对使用的影响**

- 小程序里的操作不变，也不用上传新版：老师入口本来就要用户名和密码，现在的页面也不用日报接口。
- 已经绑定的老师照常使用，包括以前没有后台账号、直接绑定的。
- 没有密码的老师账号，解绑后要由管理员在“用户管理”里点“改密”设一个，再用原来的用户名绑定。
- 上线以后要核对一次老师名单，见上线第 7 步。

## 复验

第六轮的反例在 `codex/sage-review-6-20261226` 的 `docs/reviews/web-practice-release-20261224/codex-review-6`。换成本分支的提交号以后，`drafts.sh order` 和 `timing.sh receipts` 的听力、阅读两项应当通过。`receipts` 的桌面一项会报找不到文件，因为本分支没有桌面端的代码。

新用例都进了 CI，规则逐条去掉后都有用例失败：

| 文件 | 内容 |
|---|---|
| `tests/test_question_type_drafts.py` | 服务器：先后、换设备、并发写锁、截止、重启、旧页面 |
| `tests/test_question_type_draft_pages.js` | 页面：被拒后怎样接着做、提示和取舍 |
| `tests/test_question_type_draft_browser.py` | Chromium：两个页签、两台设备、刷新、清空本机副本、限时到点前连续输入 |
| `tests/test_exam_last_seconds.js`<br>`tests/test_mock_exam_typing_browser.py` | 回执全部收不到或慢 6 至 12 秒时，到点前的输入 |
| `tests/test_practice_script_versions.js` | 版本号；升级前的页面配新脚本 |
| `tests/test_account_binding.py` | 老师、学生、家长各自怎样绑定；停用账号马上失效；家长只拿到自己孩子的日报 |

2026-12-26 在 `c19b4922` 上的结果：

- 第六轮反例：听力、阅读的延迟回执和 `drafts.sh order` 修复前在 `f1160de9` 上失败，现在通过。对照用的 `drafts.sh legacy` 前后都通过。
- 本地照 CI 逐步跑：29 步里 27 步通过。另外两步有 6 个用例因为本机 Python 装在临时目录而报错，与改动无关，以 GitHub 上的 CI 为准。
- Chromium：模考连续输入 6 例，题型专项两个页签、两台设备和限时到点前输入，全部通过；Chrome 84 也通过。
- Python 3.10（和生产一致）：相关的 70 个用例通过。
- 本手册的命令在模拟服务器上走过一遍，包括备份、部署、试用、清理和退回；升级和退回时一直开着的页面都能继续保存。

加上账号绑定以后，在 `8bc385a0` 上：

- 本地照 CI 逐步跑：30 步里 28 步通过，另外两步还是那 6 个本机环境的报错。
- Python 3.10：新用例和相关的 58 个用例通过。
- 上线前后的检查脚本对 `20776473` 和 `8bc385a0` 结论相同。核对老师名单的命令在合成数据库上执行过，数据库没有变化。

## 上线

服务器步骤用同一个 Bash 终端，推送在有写权限的电脑上做。任一步失败就停下，不沿用上一次的检查目录。部署和推送要负责人另行批准。

### 1. 检查

```sh
BRANCH=claude/web-save-fix-20261226
RELEASE=审阅通过的完整提交号
CHECK=
prepare_save_check() {
    local folder
    cd /root/apps/studytracker || return 1
    git fetch -q origin "$BRANCH" || return 1
    test "$(git rev-parse FETCH_HEAD)" = "$RELEASE" || return 1
    folder=$(mktemp -d /root/web-save-fix.XXXXXX) || return 1
    (set -o pipefail
     git archive "$RELEASE" scripts services data/cambridge_content_corrections models.py practice_tables.py | tar -x -C "$folder"
    ) || return 1
    CHECK=$folder
}
look() {
    test -n "$CHECK" || return 1
    .venv/bin/python "$CHECK/scripts/check_mock_exam_release.py" --app /root/apps/studytracker \
        --base f1160de9 --release "$RELEASE" \
        --pid "$(systemctl show studytracker -p MainPID --value)" "$@"
}
timed() {
    .venv/bin/python - <<'EOF_TIMED'
import sqlite3
query = "SELECT count(*) FROM question_type_practice_attempt WHERE submitted_at IS NULL AND deadline_at > datetime('now')"
with sqlite3.connect("file:app.db?mode=ro", uri=True) as db:
    print("正在做限时题型专项的人数：", db.execute(query).fetchone()[0])
EOF_TIMED
}
prepare_save_check && look && timed
```

检查脚本和第一批是同一个，只读。各项提示的处理办法见[第一批手册](../web-mock-exam-release-20261223/README.md)第 1 步。

### 2. 停考

重启时网站和小程序会断开片刻，正在路上的保存要重发。

1. 选没有考试、交作业的人少的时段。入学测试和托福模考也要空闲。
2. 记下正在启用的考试编号，然后在“模考配卷”页停用。已经开考的科目让学生做完，新版停用后仍能保存和交卷。
3. 再查一次。应当没有要处理的问题，限时人数是 0：

```sh
look --window && timed
```

### 3. 备份

不改表，备份只为防意外。显示 `ok` 才继续：

```sh
BACKUP=/root/backups/web-save-fix-$(date +%Y%m%d-%H%M%S)
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" make --database app.db --to "$BACKUP"
```

### 4. 部署（有写权限的电脑）

```sh
BRANCH=claude/web-save-fix-20261226
RELEASE=审阅通过的完整提交号
git fetch origin main "$BRANCH" &&
    test "$(git rev-parse origin/main)" = "$(git rev-parse f1160de9)" &&
    test "$(git rev-parse "origin/$BRANCH")" = "$RELEASE" &&
    git merge-base --is-ancestor origin/main "$RELEASE" &&
    git push origin "$RELEASE:refs/heads/main"
```

推送到 `main` 会自动部署。主线有了新提交时停下，先合进本分支，重新测试和审阅。

### 5. 检查和试用

Deploy to Alibaba Cloud 成功以后：

```sh
git rev-parse HEAD    # 应当是刚推送的提交号
systemctl show studytracker -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp
look --window
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" compare --database app.db --with "$BACKUP/app.db"
journalctl -u studytracker --since '10 min ago' -p warning --no-pager --quiet | wc -l
```

应当没有要处理的问题，成绩没有变。然后用测试学生走一遍：

1. 听力练习页的源码里，脚本地址带 `v=20261226-2`。没有的话先处理代理缓存。
2. 试考一场阅读：不停地改答案，Saved 几秒内回来，交卷后有分数。
3. 布置一份听力题型专项，在两个页签里打开。第一个页签答第 1 题，等显示“已保存”；第二个页签把第 1 题改成别的，再等“已保存”；回到第一个页签答第 2 题。两题都要在，第 1 题是第二个页签的答案。
4. 刷新后答案不变，能交卷，能看结果。
5. 小程序：请一位已经绑定的老师退出登录再登录，应当直接进老师端。请一位家长打开首页和作业详情，应当照常。
6. 有测试用的老师账号时，再用没有绑定过的微信试一次绑定：选老师，输入用户名和密码，绑定后能看到课表。

### 6. 恢复

只启用第 2 步记下的考试。正常以后删掉检查目录，备份留着：

```sh
case "$CHECK" in
    /root/web-save-fix.??????) rm -rf -- "$CHECK" && CHECK= ;;
    *) echo '检查目录与本手册不符，停止清理' ;;
esac
```

### 7. 核对老师名单

当天做完。下面的命令只读，列出没有后台密码的老师账号，不显示姓名：

```sh
.venv/bin/python - <<'EOF_TEACHERS'
import sqlite3
query = """SELECT u.id, date(u.created_at), CASE WHEN u.is_active THEN '启用' ELSE '停用' END,
    coalesce(u.scheduler_teacher_id, '无'), (SELECT count(*) FROM task WHERE created_by = u.id)
FROM user u WHERE u.role = 'teacher' AND u.password_hash = 'N/A' ORDER BY u.id"""
with sqlite3.connect("file:app.db?mode=ro", uri=True) as db:
    print("编号 | 建立日期 | 状态 | 排课教师 ID | 布置过的作业")
    for row in db.execute(query):
        print(*row, sep=" | ")
EOF_TEACHERS
```

管理员按编号在“用户管理”里找到这些账号，逐个确认是自己的老师。不认识的点“停用”，马上失效。不要点“删除”，它布置过的作业还要核对。

## 退回

只退代码，不动数据库，不恢复备份。已经保存的答案和成绩不变，但 W1、W2 的丢答案问题会回来，两处账号绑定的核对也会撤掉，所以能向前修就不退。

1. 重新停考：入学测试和托福模考也要空闲，记下各场考试现在的启用状态。检查目录已经删掉的，先按第 1 步重新取一份。请正在做题型专项的学生等到“已保存”。
2. 运行 `look --window && timed`，没有问题才继续。
3. 在有写权限的电脑的独立干净工作树上：

```sh
RELEASE=审阅通过的完整提交号
git fetch origin main &&
    test "$(git rev-parse origin/main)" = "$RELEASE" &&
    test -z "$(git status --porcelain)" &&
    git merge-base --is-ancestor f1160de9 "$RELEASE" &&
    test -z "$(git rev-list --merges "f1160de9..$RELEASE")" &&
    git switch -c rollback-web-save-fix origin/main &&
    git revert --no-edit "f1160de9..$RELEASE" &&
    git diff --exit-code --stat f1160de9 &&
    git push origin HEAD:refs/heads/main
```

4. 部署成功后重做第 5 步的检查。退回是新的提交，所以检查会说服务器上的提交号不对，这一条是预期的；在服务器上运行 `git diff --stat f1160de9` 应当没有输出，其余各项应当正常。
5. 按第 1 步记下的状态恢复考试。

## 已知限制

- **到点规则没有变。** 截止以后才到服务器的听力、阅读答案不收。最后约半秒改的内容，加上网络上的时间，可能来不及。
- **模考换电脑**仍然是后到的整份覆盖先到的，要先等原来的页面显示 Saved 并关掉。版本检查只用于题型专项。
- **先后编号在内存里。** 网站重启后，升级前打开的旧页面如果还有一次更早的保存在路上，可能盖掉新答案。重启前后停考、等保存完成，就是为了这个。
- 题型专项交卷后才到的保存，学生仍会收到原来的只读提示，已交的答案不变。
