# 网页模考修复：上线手册

第一批基于 `claude/web-mock-exam-release@45a0571d`，原主线 `675e9426`。本页包含后续修正的步骤，旧提交没有这些保护。只有在修正已提交并推送、最终提交通过复审和负责人明确批准后才可执行。先确认发布分支、完整提交号及实际主线。若先上了独立的微信修复，须在保留该修复的新基线上重测，同步替换下文上线和回退基线。第二批的预检、代码与回退基线也要据此更新。

首批不改变学生登录方式，不需要批量设置密码。两批手册使用同名的 `RELEASE`、`CHECK` 和 `look`，请分开终端。只分享脱敏汇总，原始日志、口令、会话链接和学生资料留在受控环境。原修复细节见[修复说明](FIXES.md)。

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
- 升级前留下的未交听读草稿缺少同步记录时，同一道题有不同答案，默认显示服务器版本。点开差异可恢复本机旧答案，已继续修改的题目不回填。浏览器允许本地存储时，未处理的差异可在本机重开后继续核对，交卷前请完成选择。未发生冲突的本机答案继续保存。

## 上线

第 4 步在有写权限的电脑上进行，其他步骤用同一服务器终端。网站和小程序共用后端，重启会短暂中断两端的保存与提交。事先通知老师和学生避开提交高峰，等保存成功后退出旧页面，能交完的先交完。请勿清除浏览器数据。

### 1. 提前检查

上线前几天做一次，当天再做一次。以下命令使用 Bash。前置步骤失败立即停下，不要沿用上一次的检查目录。

```sh
BRANCH=第一批最终审阅分支
RELEASE=审阅通过的完整提交号
CHECK=
prepare_mock_check() {
    local folder
    cd /root/apps/studytracker || return 1
    git fetch -q origin "$BRANCH" || return 1
    test "$(git rev-parse FETCH_HEAD)" = "$RELEASE" || return 1
    folder=$(mktemp -d /root/mock-exam-release.XXXXXX) || return 1
    (set -o pipefail
     git archive "$RELEASE" scripts services data/cambridge_content_corrections models.py practice_tables.py | tar -x -C "$folder"
    ) || return 1
    CHECK=$folder
}
look() {
    test -n "$CHECK" || return 1
    .venv/bin/python "$CHECK/scripts/check_mock_exam_release.py" --app /root/apps/studytracker \
        --base 675e9426 --release "$RELEASE" \
        --pid "$(systemctl show studytracker -p MainPID --value)" "$@"
}
prepare_mock_check && look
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
| 无法确认运行网站、工作进程或数据库 | 停下。只接受 1 个工作进程，且它唯一明确打开目标库。刚重启可先通过正常只读页面访问数据库再重查。仍无法确认时不备份、不建表、不切换 |
| 某科还剩 N 分钟、还没有开始、时间已到还没有收卷；入学测试或托福模考有人在做 | 等考完再来。时间已到的，学生重新打开考试页就会收卷 |
| 考试 N 正在启用，但不能开考 | 按提示补录音或题图，或者停用后另建一场 |
| 场次 N 的复盘打不开；新表结构不一致；磁盘空间不够 | 停下，把整段输出发给开发 |

### 2. 停考

1. 安排三种考试都空闲的时段，包括入学测试和托福模考。期间不新建或修改考试，不导入或修改试卷。让在考学生先完成所有科目，保留保存、交卷和收卷通道。
2. 运行 `look`。核对在考、待收卷、科目间等待和“旧的没有考完”的场次，向老师确认旧页面无人继续作答。记录原来启用的考试编号。逐项完成人工标记的录音和题图检查。
3. 在“模考配卷”页停用这些考试。**第一次切换时旧服务仍能让已登录的学生从旧链接开始计时。** 在确认无人考试后，由获授权的运维在入口临时限制外部考试访问，涵盖旧会话、新开科、入学测试和托福入口，保留管理员检查通道。确认外部无法新开考，等待在途请求结束。若无法隔离或发现仍有人作答，暂停上线并优先保证学生完成考试。新版停用后也允许已开科继续保存和交卷。
4. 维持隔离至试考通过。再次检查，首次建表前只允许“两张新表还没有建”这一项。预检是当时的快照，无法替代入口隔离。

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

先在服务器终端最后执行一次 `look --window`。必须返回成功，确认没有新的考试、在途请求或未处理的人工检查。任一步失败立即停下。部署和推送需另行明确授权。

```sh
BRANCH=第一批最终审阅分支
RELEASE=审阅通过的完整提交号
git fetch origin main "$BRANCH" &&
    test "$(git rev-parse origin/main)" = "$(git rev-parse 675e9426)" &&
    test "$(git rev-parse "origin/$BRANCH")" = "$RELEASE" &&
    git merge-base --is-ancestor origin/main "$RELEASE" &&
    git push origin "$RELEASE:refs/heads/main"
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
journalctl -u studytracker --since '10 min ago' -p warning --no-pager --quiet | wc -l
```

应当是“没有发现要先处理的问题”和“成绩都没有变”。检查只看新表的结构，网站能不能写进去要靠试考确认。老师新建一场试考，用测试学生走一遍：

1. 听力：录音能听到，倒计时在走；填几题，显示 Saved；刷新页面，答案还在；交卷。
2. 阅读：不停地改答案，Saved 会消失，几秒内再出现；交卷后有分数。
3. 写作：打字时显示 Not saved，约半分钟后变成 Saved；交卷。
4. 老师：场次页能看到分数和作文，批改后能发布，学生能看到。
5. 停用这场试考。

在允许的测试身份和设备上再确认以下项目。任一步失败先保持考试入口受限并排查。

- 原来有浏览缓存的设备重开听力、阅读、精听和写作页。确认获取了带 `?v=20261226` 的新版脚本，题目能作答。已打开的旧标签页不会自动更新。若代理忽略查询参数，先处理该脚本缓存。
- 普通阅读和听力保存后重开，专项作业续答、交卷和回看，精听保存。跨设备用测试草稿确认旧端重开不会覆盖另一设备的答案。
- 使用已发布的小程序检查登录、一次作业提交和记录回读。对照脚本只比较指定的模考听读成绩，不能代替这些检查。

### 6. 恢复考试

老师只把第 2 步记下的考试逐一启用。提示“还不能开考”的，按提示处理后再用。核验通过再由运维解除临时入口限制。全部正常以后删掉本次检查目录，备份留着，什么时候删由负责人决定。

```sh
case "$CHECK" in
    /root/mock-exam-release.??????) rm -rf -- "$CHECK" && CHECK= ;;
    *) echo '检查目录与本手册不符，停止清理' ;;
esac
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

4. 在有写权限的电脑的独立干净工作树上，确认没有新提交、基线正确，且已单独批准回退。若主线有后续提交、包含合并提交或出现冲突，停下重新审阅回退方案。

```sh
RELEASE=审阅通过的完整提交号
git fetch origin main &&
    test "$(git rev-parse origin/main)" = "$RELEASE" &&
    test -z "$(git status --porcelain)" &&
    git merge-base --is-ancestor 675e9426 "$RELEASE" &&
    test -z "$(git rev-list --merges "675e9426..$RELEASE")" &&
    git switch -c rollback-web-mock-exam origin/main &&
    git revert --no-edit "675e9426..$RELEASE" &&
    git diff --exit-code --stat 675e9426 &&
    git push origin HEAD:refs/heads/main
```

5. 部署成功后，列出和退回前不同的成绩，交给负责人。旧成绩要有人打开才会被改，所以过几天再运行一次：

```sh
.venv/bin/python "$CHECK/scripts/mock_exam_release_backup.py" compare --database app.db --with "$BEFORE/app.db"
```

两张新表留着，旧版用不到，再次上线还要用。回退也要复验普通练习和小程序，确认正常后按第 6 步恢复入口。不得为了回退代码而恢复整库。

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
