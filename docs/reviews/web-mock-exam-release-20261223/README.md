# 网页模考修复：上线手册

分支 `claude/web-mock-exam-release`，基线 `main@675e9426`。还没有合并和部署，没有动生产库。等 Codex 复审和负责人确认以后再用。改了什么、怎么验证的，见[修复说明](FIXES.md)。

范围是网页模考，以及平时练习共用的保存功能。不含换卷、作废重复场次、桌面端和扫码登录，没有小程序改动，没有新依赖。现有的表不改，新增 `mock_exam_paper_copy`、`mock_exam_binding` 两张表。部署脚本不会建表，要先手工建。

## 上线后的变化

**学生**
- 开始计时前先检查试卷、题图和录音。缺文件就不开始，并提示联系老师。
- Saved 只表示服务器已经收到当前的答案，一改动就消失。听力和阅读连续作答时最多隔 3 秒保存一次，写作 30 秒，快到点时更频繁。
- 倒计时按服务器时间。交卷失败可以再试。

**老师**
- 缺录音、缺题图或题目不完整的试卷，不能用来新建考试。重新启用旧考试时，缺什么也会提示。
- 还没有发布的旧写作批改，发布前要先核对题目并勾选。
- 部署前已经开考、还没有交的听力或阅读，交卷后不会自动出分，要由老师在场次页核对试卷后判分。

**旧成绩**
- 查看成绩不再改动成绩。旧版会在打开成绩时自动更正 NOT GIVEN 的旧误判，现在只提示是第几题，由老师核对。
- 复盘会注明题目取自现行题库。和现行题库对不上的，只显示作答和结果。

**平时练习**
- 阅读机经 92-58 第 30 题的答案由 C 改为 NOT GIVEN，网页和小程序都一样。其他题的判分不变，旧记录不变。

## 上线

全程在服务器上用同一个终端，第 4 步除外。部署会重启网站，全站短暂不可用。

### 1. 提前检查

上线前几天做一次，当天再做一次。

```sh
cd /root/apps/studytracker
RELEASE=审阅通过的提交号
git fetch -q origin claude/web-mock-exam-release
CHECK=$(mktemp -d /root/mock-exam-release.XXXXXX)
git archive "$RELEASE" scripts services data/cambridge_content_corrections models.py practice_tables.py | tar -x -C "$CHECK"
look() {
    .venv/bin/python "$CHECK/scripts/check_mock_exam_release.py" --app /root/apps/studytracker \
        --base 675e9426 --release "$RELEASE" \
        --pid "$(systemctl show studytracker -p MainPID --value)" "$@"
}
look
```

- 新代码放在单独的目录，不碰正在运行的网站。脚本只读，不打印姓名、口令和答案。数据库如果是 WAL 模式，SQLite 自己可能在旁边建 `-wal`、`-shm` 文件。
- 试卷按上线后的样子检查：这次会换的文件取自新版本，服务器上组的卷和录音按现在的查。写着“上线后就好”的不用处理，不要让老师删卷重建。
- 标 `？` 的，系统核对不了。请在浏览器里打开括号里的地址，确认能播放或显示。`/` 开头的，前面加上网站域名。
- 脚本只看录音和题图在不在、是不是空文件，不解码。启用中的听力卷，请老师打开 `/listening/test/试卷编号`，每个部分都听一下开头和结尾。
- “旧场次”里列出的 NOT GIVEN 疑点，请转给老师核对。页面是 `/admin/mock-exams/考试编号/sessions/场次编号`。

标 `✗` 的要先处理。第一次应当只有“两张新表还没有建”，以及当时有人在考的场次。

| 提示 | 处理 |
|---|---|
| 读不到代码版本 | 提交号写错了，或者没有取到新代码 |
| 服务器上不是上线前的版本；有文件被改过；有同名文件挡住部署 | 先弄清是谁改的，不要覆盖 |
| 检查用的代码不是这次的 | 重新执行上面的命令，另取一份 |
| 读不到正在运行的网站；网站的目录或数据库不是这一个 | 停下，先弄清网站从哪里运行 |
| 某科还剩 N 分钟、还没有开始、时间已到还没有收卷；入学测试或托福模考有人在做 | 等考完再来。时间已到的，学生重新打开考试页就会收卷 |
| 考试 N 正在启用，但不能开考 | 按提示补录音或题图，或者停用后另建一场 |
| 场次 N 的复盘打不开；新表结构不一致；磁盘空间不够 | 停下，把整段输出发给开发 |

### 2. 停考

1. 提前告诉老师时间。这段时间不考试，包括入学测试和托福模考；不新建、不改考试；不导入、不改试卷。
2. 到时间后运行 `look`，确认没有人在考，记下“正在启用的考试”后面的编号。“旧的没有考完”的场次，请老师确认没有人还开着页面，脚本看不出来。
3. 老师在“模考配卷”页把这些考试全部停用。停用后学生进不了场。
4. 再运行一次，应当只剩“两张新表还没有建”：

```sh
look --window
```

### 3. 备份，建两张表

```sh
BACKUP=/root/backups/web-mock-exam-$(date +%Y%m%d-%H%M%S)
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" make --database app.db --to "$BACKUP" &&
    .venv/bin/python "$CHECK/scripts/create_mock_exam_paper_tables.py" --database app.db &&
    look --window
```

- 备份后会读一遍，完整才显示 `ok` 和校验值，请记下。显示“备份不可用”时，后面两步不会执行。
- 最后应当是“没有发现要先处理的问题”。还在运行的旧版不受新表影响。

### 4. 部署（有写权限的电脑）

```sh
git fetch origin main claude/web-mock-exam-release
git push origin 审阅通过的提交号:main
```

- 推送到 `main` 会自动部署。
- 被拒绝说明主线有了新提交。停下，先把主线合进本分支，重新测试和审阅，再从第 1 步开始，`--base` 也换成新的主线提交号。
- 最后一个提交的说明里不能有 `[skip ci]`，否则不会部署。

### 5. 检查和试考

等 GitHub 上的 Deploy to Alibaba Cloud 成功以后：

```sh
git rev-parse HEAD    # 应当是刚推送的提交号
systemctl show studytracker -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp
look --window
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" compare --database app.db --with "$BACKUP/app.db"
journalctl -u studytracker --since '10 min ago' -p warning --no-pager | tail -20
```

应当是“没有发现要先处理的问题”和“成绩都没有变”。检查只看新表的结构，网站能不能写进去要靠试考确认。老师新建一场试考，用测试学生走一遍：

1. 听力：录音能听到，倒计时在走；填几题，显示 Saved；刷新页面，答案还在；交卷。
2. 阅读：不停地改答案，Saved 会消失，几秒内再出现；交卷后有分数。
3. 写作：打字时显示 Not saved，约半分钟后变成 Saved；交卷。
4. 老师：场次页能看到分数和作文，批改后能发布，学生能看到。
5. 停用这场试考。

### 6. 恢复考试

老师把第 2 步记下的考试逐一启用。提示“还不能开考”的，按提示处理后再用。全部正常以后删掉检查用的目录，备份留着，什么时候删由负责人决定。

```sh
rm -rf -- "${CHECK:?}"
```

## 出了问题

### 先向前修，还是退回

| 情况 | 做法 |
|---|---|
| 已经有学生用新版考过，或者正在考 | 不退回。停用考试，在新版上改好，审阅后再部署一次。新版固定了每一场的试卷，查看成绩也不改成绩，这两条要保留 |
| 试考没有通过，还没有恢复考试 | 可以退回 |
| 网站打不开，短时间修不好 | 由负责人决定。先记下正在考的场次，事后逐场核对分数 |

### 退回会带来什么

不能保证退回后成绩不变：

1. **交卷可能判错。** 旧版按交卷那一刻的题库判分，不认开考时固定的试卷。例如阅读机经 92-58 第 30 题，学生答 NOT GIVEN，新版判对，旧版判错。
2. **旧成绩会被改动。** 有人打开成绩列表、场次页或学生结果页时，旧版会把有 NOT GIVEN 疑点的场次按现行题库重判整科阅读，直接保存，不留记录。会被改的就是 `look` 列出的那些场次。
3. **等老师核对的场次出不了分。** 旧版没有核对的入口。学生的作答都还在。
4. 这次修好的保存和交卷问题会回来。

### 退回步骤

1. 按第 2 步停考。检查用的目录已经删掉的，先按第 1 步重新取一份。
2. 运行 `look --window`，逐项处理：
   - 正在考、待收卷的场次，先在新版上交完。
   - 等老师核对的场次，先在新版上核对完。
   - 有 NOT GIVEN 疑点的场次，由负责人确认能不能接受旧版改动。不能接受就不退回，改为向前修。
3. 再做一份备份，显示 `ok` 才能继续：

```sh
BEFORE=/root/backups/web-mock-exam-back-$(date +%Y%m%d-%H%M%S)
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" make --database app.db --to "$BEFORE"
```

4. 在有写权限的电脑上：

```sh
git fetch origin main
git switch -c rollback-web-mock-exam origin/main
git revert --no-edit 675e9426..审阅通过的提交号
git diff --stat 675e9426    # 主线没有别的新提交时，应当没有输出
git push origin HEAD:main
```

5. 部署成功后，列出和退回前不同的成绩，交给负责人。旧成绩要有人打开才会被改，所以过几天再运行一次：

```sh
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" compare --database app.db --with "$BEFORE/app.db"
```

两张新表留着，旧版用不到，再次上线还要用。

### 恢复备份

只在数据库损坏时用，由负责人决定。备份以后全站的记录都会丢掉，包括作业、词汇和考试。

```sh
systemctl stop studytracker
REPLACED=$(mktemp -d /root/backups/replaced.XXXXXX)
for name in app.db app.db-wal app.db-shm app.db-journal; do
    [ ! -e "$name" ] || mv "$name" "$REPLACED/"
done
cp "$BACKUP/app.db" app.db
chmod --reference="$REPLACED/app.db" app.db
chown --reference="$REPLACED/app.db" app.db
sha256sum app.db    # 应当和备份时显示的校验值一样
systemctl start studytracker
```

换下来的文件在 `$REPLACED`，不要删。

## 已知限制

- **到点规则没有变。** 截止时间以后才到服务器的听力、阅读答案不收。最后约半秒改的答案，加上网络上的时间，可能来不及。
- **换电脑。** 先等原来的页面显示 Saved 并关掉，再在新电脑上登录。两台电脑同时开着时，后到的那一份整份覆盖先到的。
- **先后顺序从网站收到请求时算起。** 6 个线程都忙时，在外面排队的时间没有记录。网站重启时，因为数据库忙还没有写进去的答案会丢。所以上线和退回都要停考。
- **平时练习**的保存不分先后，以最后到的为准，和以前一样。

## 要负责人决定

1. **写作截止后要不要冻结正文。** 现在截止后到达的保存和提交仍然会收下，以最后一次为准，标为到时自动交。主线一直是这样，这次没有动。建议：截止后再收 60 秒，留给正在路上的正文，之后只认服务器已有的内容。这会改变考试规则。
2. **NOT GIVEN 旧误判要不要更正。** 建议老师先按清单核对。需要更正的另行授权，并记下原分数、新分数、操作人和时间。
