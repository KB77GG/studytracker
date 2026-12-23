# 网页模考修复：上线步骤

分支 `claude/web-mock-exam-release`，基线 `main@675e9426`。等 Codex 审阅和负责人确认。没有合并，没有部署，没有动生产库。

## 内容

| 提交 | 内容 |
|---|---|
| `9c738263` | 网页补丁，73 个文件，与开发分支 `413536d1` 里的 `web-on-main.patch` 逐字节一致 |
| 之后的提交 | 只读检查脚本和测试、本文档、交接记录。不改网站代码 |

- 不包含换卷、作废重复场次、桌面端和扫码登录，也没有小程序改动。
- 没有新依赖，不改现有的表，只新增两张表：`mock_exam_paper_copy`、`mock_exam_binding`。部署脚本不会建表，要先手工建。

## 上线后的变化

**学生**
- 开始计时前先检查试卷、题图和录音。有问题就不开始，并提示联系老师。
- 倒计时按服务器时间。没存好会显示 Not saved 或“保存失败”，交卷失败可以再试。
- 换电脑接着考时，旧草稿不会盖掉已经保存的答案。

**老师**
- 试卷不完整时，不能用它新建考试，页面会说明缺什么。
- 还没有发布的旧写作批改，发布前要先核对题目并勾选。
- 部署前已经开考、还没有交的听力或阅读，交卷后不会自动出分，要由老师在场次页核对试卷后确认。部署后开考的照常自动出分。
- 旧系统会在打开场次时，按现行题库自动更正 NOT GIVEN 的旧误判。现在只提示有几题疑似误判，不改成绩，由老师核对。第 1 步的脚本会报出有几场。

**旧场次**
- 成绩一律不变。复盘会注明题目取自现行题库；和现行题库对不上的，只显示作答和结果。

**平时练习**
- 判分只有一处变化：阅读机经 92-58 第 30 题的答案由 C 改为 NOT GIVEN，网页和小程序都一样，旧记录不变。
- 网页练习和考试共用保存功能，也是最新的答案存好以后才显示已保存。

## 步骤

部署会重启网站，全站短暂不可用。请选没有人考试的时间。

### 1. 上线前检查（服务器）

把新代码取到单独的目录，不碰正在运行的代码。检查脚本只读，不导入 `app.py`，不打印姓名、口令和答案。

```sh
cd /root/apps/studytracker
git fetch -q origin claude/web-mock-exam-release
git rev-parse FETCH_HEAD    # 应当是审阅通过的提交号
CHECK=$(mktemp -d /root/mock-exam-release.XXXXXX)
git archive FETCH_HEAD scripts services data/cambridge_content_corrections models.py practice_tables.py | tar -x -C "$CHECK"
.venv/bin/python "$CHECK/scripts/check_mock_exam_release.py" --app /root/apps/studytracker
```

第一次运行应当只剩一项 ✗：两张新表还没有建。出现其他 ✗ 先停下：

| 提示 | 处理 |
|---|---|
| 听力、阅读或写作还剩 N 分钟，或还没有开始 | 有人在考试，或者刚登录。等考完再来 |
| 时间已到，还没有收卷 | 让学生重新打开考试页，系统会收卷；或者等两小时后再检查 |
| 考试 N 正在启用，但不能开考 | 上线后学生会开不了这一场。按提示补录音或题图，或者停用后另建一场 |
| 场次 N 的复盘打不开 | 把整段输出发给开发，不要上线 |
| 已跟踪的文件被改过 | 有人在服务器上直接改了代码，先弄清是谁改的 |
| 新表的结构不一致，或磁盘空间不够 | 不要往下做，把整段输出发给开发 |

- 脚本只看雅思网页模考。入学测试和托福模考有没有人在做，要另外确认。
- 组卷文件默认在 `instance/exam_sprint`。如果网站设置了 `EXAM_SPRINT_STATE_DIR`，运行脚本时要用同样的值，否则组卷的试卷会显示“找不到”。

### 2. 备份，再建两张表（服务器）

```sh
BACKUP=$(mktemp -d "/root/backups/web-mock-exam-$(date +%Y%m%d-%H%M%S).XXXXXX")
.venv/bin/python - "$BACKUP/app.db" <<'EOF'
import sqlite3, sys
source = sqlite3.connect("file:/root/apps/studytracker/app.db?mode=ro", uri=True)
target = sqlite3.connect(sys.argv[1])
source.backup(target)
print(target.execute("PRAGMA quick_check").fetchone()[0])
EOF
chmod 600 "$BACKUP/app.db"
ls -l "$BACKUP"
.venv/bin/python "$CHECK/scripts/create_mock_exam_paper_tables.py" --database /root/apps/studytracker/app.db --dry-run
.venv/bin/python "$CHECK/scripts/create_mock_exam_paper_tables.py" --database /root/apps/studytracker/app.db
.venv/bin/python "$CHECK/scripts/check_mock_exam_release.py" --app /root/apps/studytracker
```

备份应当输出 `ok`。最后一次检查应当是“没有发现要先处理的问题”。正在运行的旧代码不受新表影响。

### 3. 部署（有写权限的电脑）

```sh
git fetch origin main claude/web-mock-exam-release
git push origin 审阅通过的提交号:main
```

- 推送到 `main` 会自动部署。被拒绝说明主线有了新提交：先把主线合进本分支，等自动测试通过，再从第 1 步开始。
- 最后一个提交的说明里不能有 `[skip ci]`，否则不会部署。

### 4. 上线后检查（服务器）

等 GitHub 上的 Deploy to Alibaba Cloud 成功以后：

```sh
cd /root/apps/studytracker
git rev-parse HEAD    # 应当是刚推送的提交号
systemctl show studytracker -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp
.venv/bin/python scripts/check_mock_exam_release.py --app /root/apps/studytracker
journalctl -u studytracker --since '10 min ago' -p warning --no-pager | tail -20
rm -rf -- "${CHECK:?}"
```

再用测试学生走一场试考：

1. 听力：开始后倒计时在走；填几题，显示 Saved；刷新页面，答案还在；交卷。
2. 阅读：填几题后交卷，结果页有分数。
3. 写作：刚打字时显示 Not saved，约半分钟后变成 Saved；交卷。
4. 老师：场次页能看到分数和作文，批改后能发布，学生能看到。
5. 停用这场试考。

## 回退

```sh
git fetch origin main
git switch -c rollback-web-mock-exam origin/main
git revert --no-edit 675e9426..审阅通过的提交号
git push origin HEAD:main
```

两张新表留着即可。退回后成绩不变，进行中的考试能继续。已经交卷、但老师还没有确认的科目，退回后没有分数，作答都还在。

## 验证

| 项目 | 结果 |
|---|---|
| GitHub 自动测试 | 见本分支最近一次运行。`lint` 只作提示，主线一直是红的 |
| 生产环境最近一次记录的版本：Python 3.10.12、SQLite 3.37.2 | 全站测试与主线对照，没有新增失败。两边各有同样的 8 项不通过，原因是测试环境，或测试用了 Python 3.11 的写法 |
| 模考测试加测 | 414 项，换 WAL 日志模式也全部通过。Flask 和 SQLAlchemy 降到 `requirements.txt` 允许的最低版本时，有 4 项每周冲刺测试不通过，主线完全一样 |
| 全班同时考 | 用仓库的 `gunicorn.conf.py`（1 个进程、6 个线程），30 人和 60 人同时开考、保存、交卷。没有失败的请求，收到的答案和提交的一致。保存和主线一样快；多了试卷检查，所以点开始后要等得久一点，30 人时最长 1.3 秒，60 人时最长 2.2 秒 |
| 从主线升级 | 用主线代码生成场次，再换成新代码接着考：旧成绩不变；进行中的能保存、交卷，老师确认后的分数与主线相同 |
| 退回主线 | 页面都能打开，成绩不变，考试能继续 |
| 旧浏览器 | 在 Chromium 84 和相当于 Chrome 85–91 的环境里，17 个页面与主线表现相同 |
| 判分 | 213 套听力、阅读试卷各用 5 组作答，新旧结果只有 92-58 第 30 题不同 |
| 线上的公开文件（只读请求） | 脚本和样式每次都向服务器核对，上线后不会用到旧缓存。题库 284 套试卷用到的 460 个录音和题图都能打开；抽查 14 个录音，都在新代码会检查的目录里 |
| 本文的命令 | 原样在模拟服务器上执行过，从检查到回退；回退后的代码与 `675e9426` 完全一致 |

补丁删了 2 项旧测试。它们要求打开场次时自动更正旧误判，这个行为已按第二轮复审去掉。

升级、退回、旧浏览器和判分四项的细节在开发分支 `claude/laughing-pasteur-il1c9z` 的 `docs/reviews/student-practice-w6-20261218/d1-12/REVERIFICATION.md`。

## 没有验证

- 没有登录过生产服务器，没有连过生产库。依赖的实际版本、服务器上组的试卷和旧场次，要靠第 1 步的脚本确认。
- 没有在 iPad、Mac 和 Windows 真机上试过。
- 并发测试在云端机器上做，生产服务器的速度可能不同。
- 听力整卷页在 Chrome 92 以下打不开，主线就是这样，这次没有改。

## 请重点审阅

1. `9c738263` 是否就是审阅过的补丁：
   ```
   git diff --binary 675e9426 9c738263 | cmp - <(git show 413536d1:docs/reviews/student-practice-w6-20261218/d1-12/web-on-main.patch)
   ```
2. `scripts/check_mock_exam_release.py` 是否真的只读，有没有漏掉会影响上线的情况。它自己实现了一份读卷函数（`app.py` 不能导入），测试会拿整个题库和 `app.py` 逐份比较。
3. 到达顺序只在一个进程里有效（`services/mock_exam_arrivals.py`）。生产固定一个 worker，所以成立。
4. 试卷检查会不会误拒。仓库里 285 套全部通过，服务器上组的卷要看第 1 步的结果。
