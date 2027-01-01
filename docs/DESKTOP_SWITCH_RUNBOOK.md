# 学习桌正式环境切换与退回（审阅版）

> 本文供离线审阅，请勿执行其中的服务器命令。发布本文不代表批准切换。只有负责人手中的私有副本包含实际配置。

网页基线为 `47fd513d`，安装包基线为 `5884dda5`。准备时桌面域名仍返回 503，三项设置均未写入。应用已在本机安装，Windows 尚未实机验证。

## 审阅范围

本文保留本机手册的 6 步切换、2 步退回和 11 段命令。下表中的示例只用于核对各步是否一致。域名、目录、学生信息、题目标识和日期都已替换。示例截止日期已过。不要将示例值写入任何环境。

| 示例 | 审阅要点 |
| --- | --- |
| `desk.example.invalid`、`web.example.invalid` | 桌面与主站分别使用独立的 HTTPS 域名。实际桌面来源须与 [服务端白名单](../services/practice_channel.py) 和安装包一致。 |
| `review-host.invalid`、`/opt/example/` | 代替 SSH 别名、服务器目录、备份位置和 Mac 的隔离测试目录。 |
| 示例学生甲、900000001 | 只允许唯一在用学生的 `user.id`，不能填学生档案编号或多个账号。 |
| 900000002 | 仅用于构造另一个用户对象，验证拒绝分支。 |
| `sample_test_reading`、`sample_test_listening` | 同一套题的单篇阅读和单节听力，只检查待做状态。 |

两份作业只由负责人在桌面端打开、作答和交卷，再在老师后台核对同一份成绩。审阅时请区分服务就绪、配置准入判断和真实登录，三者须分别验证。

## 操作前提

执行前另行确认本次切换和空闲时段。主站、桌面和小程序共用网站服务，重启可能短暂中断请求。请先确认无课、无人考试、无人在交卷。若不能确认就延期。每次重启前都要复核，检查结果只代表当时。

负责人获批后使用私有手册在 Mac 终端中逐段操作，先确认上一段成功再继续。遇到报错或结果不符立即停止向前操作，不要重复整套命令。若版本、备份或配置不符，保留现场，核实后再处理。

第 03 步已改环境文件但未重启时，直接用 B 的第一段。第 04 步已发起重启而公网仍关闭时，用 B 的两段。第 05 步一旦开始，先用 A 关闭公网，再用 B。若 503 无法确认，先查明原因。禁止覆盖他人改动。

本次不修改数据库、考试启用状态、扫码或单词设置，不改主站 nginx，不发布小程序。切换后普通 look 可能提示桌面开关已打开，只对照本次批准的三项判断，其他异常仍须处理。

## 01　只读预检

先在本机运行 5 项隔离测试，再看服务器上的网页登录条件、作业及考试活动。下方两段依次执行。遇到新问题、正在上课或有人考试就停。

### 本机 · 隔离测试

本机的 `test-channel.sh` 在独立目录中使用临时数据库和隔离配置，调用 [测试入口](reviews/practice-web-batch1-20261126/run_tests.py) 运行以下 5 项。私有启动脚本不随仓库发布。

- `tests.test_desktop_compat.DesktopCompatTest.test_release_uses_only_one_active_student_id`
- `tests.test_desktop_compat.DesktopCompatTest.test_only_local_proxy_can_set_scheme_for_the_exact_desktop_host`
- `tests.test_practice_channel_isolation_app.DesktopIsolationTest.test_desk_origin_only_signs_in_the_selected_student`
- `tests.test_practice_channel_isolation_app.ChannelInvarianceTest.test_desktop_admission_never_changes_ordinary_web_or_mini_program`
- `tests.test_practice_channel_isolation_app.DesktopChannelSpecTest.test_only_listed_students_pass_and_the_list_is_read_on_every_request`

~~~bash
(
set -euo pipefail
cd /opt/example/isolated-checks
/bin/bash ./test-channel.sh
)
~~~

### 服务器 · 只读检查

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
.venv/bin/python -IB - <<'PY'
from datetime import datetime, timedelta, timezone
if datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M') >= '2000-01-08 03:00':
    raise SystemExit('请先重新确认两份作业有效期')
PY
.venv/bin/python -IB - <<'PY'
import sqlite3
from contextlib import closing
with closing(sqlite3.connect("file:app.db?mode=ro", uri=True)) as c:
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    rows = c.execute("""SELECT u.id, u.role, u.is_active, s.is_deleted,
      u.password_hash NOT IN ('', 'N/A')
      FROM student_profile s LEFT JOIN user u ON u.id=s.user_id
      WHERE s.full_name=?""", ("示例学生甲",)).fetchall()
    assert rows == [(900000001, 'student', 1, 0, 1)], '停止，重新核对测试账号'
    assert not c.execute("""SELECT 1 FROM user WHERE username=? AND id<>900000001
            AND role='student' AND is_active=1""", ('示例学生甲',)).fetchone()
    tasks = c.execute("""SELECT t.status,t.started_at,t.submitted_at,i.student_status,
        t.reading_test_id,t.reading_passage_number,t.listening_exercise_id,t.question_ids,
        coalesce(t.student_submitted,0),exists(
          SELECT 1 FROM practice_submission_attempt a WHERE a.task_id=t.id)
        FROM task t JOIN plan_item i ON t.plan_item_id=i.id
        JOIN study_plan p ON p.id=i.plan_id
        JOIN student_profile s ON p.student_id=s.id
        WHERE s.user_id=900000001 AND s.is_deleted=0 AND t.date='2000-01-01'
        AND t.cancelled_at IS NULL AND p.is_deleted=0 AND i.is_deleted=0
        AND (t.reading_test_id='sample_test_reading'
             OR t.listening_exercise_id='sample_test_listening')""").fetchall()
    import json
    assert len(tasks) == 2
    assert all(t[:4]==('pending',None,None,'pending') and t[8:]==(0,0) for t in tasks)
    assert sum(t[4]=='sample_test_reading' and str(t[5])=='1' for t in tasks)==1
    assert sum(t[6]=='sample_test_listening' and not t[4] and
           str(json.loads(t[7] or '{}').get('listening_section_number'))=='1' for t in tasks)==1
print("唯一在用学生账号 900000001，已设置网页密码")
PY
.venv/bin/python -IB - <<'PY'
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3
with closing(sqlite3.connect("file:app.db?mode=ro", uri=True)) as c:
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    since = (datetime.utcnow()-timedelta(hours=2)).isoformat(" ")
    fields = ["started_at"] + [s+"_"+k+"_at"
        for s in ("listening","reading","writing")
        for k in ("started","deadline","submitted")]
    checks = {
        "雅思": "mock_exam_session WHERE status='in_progress' AND ("+
              " OR ".join(f+">?1" for f in fields)+")",
        "托福": """toefl_mock_attempt WHERE status='in_progress'
                  AND is_preview=0 AND updated_at>?1""",
        "入学": """entrance_test_invitation i LEFT JOIN entrance_test_draft d
                  ON d.invitation_id=i.id WHERE i.status='in_progress'
                  AND (i.started_at>?1 OR d.last_seen_at>?1 OR d.last_saved_at>?1)""",
        "监考": "exam_integrity_state WHERE last_seen_at>?1"
    }
    counts={k:c.execute("SELECT COUNT(*) FROM "+q,(since,)).fetchone()[0]
            for k,q in checks.items()}
    print(counts)
    if any(counts.values()):
        raise SystemExit("有考试活动，停止，不能重启")
PY
mark="look-$(date +%s)-$RANDOM"
curl -qfsS --noproxy '*' --max-time 15 -o /dev/null \
  --resolve web.example.invalid:443:127.0.0.1 "https://web.example.invalid/login?$mark"
sleep 1
.venv/bin/python -IB scripts/check_practice_release.py \
  --app /opt/example/site \
  --base a02c31f420090e35a8d5eb77c3bed9b00985f789 \
  --release 47fd513d624da4e07a698367f751c1d21114caae \
  --log /var/log/nginx/access.log* --mark "$mark" \
  --pid "$(systemctl show studytracker -p MainPID --value)"
SERVER
~~~

**核对**　应看到 5 项测试通过，账号 900000001 唯一，考试计数全为 0。普通 look 不能确认无人停留在考试页，需向值班老师确认空闲。切换前不可有未处置的 ✗ 或 ！。

## 02　保存原配置

仅在本次切换获批后运行。备份路径固定且首次创建，重复运行会停止，防止覆盖原件。

### 服务器 · 保存原配置

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
systemctl is-active --quiet studytracker
nginx -t
mkdir -p -m 700 -- "$(dirname "$B")"
test ! -e "$B" && test ! -L "$B" || exit 1
mkdir -m 700 "$B"
cp -a .env "$B/env.before"
cp -a "$N" "$B/desk.before"
cmp -s .env "$B/env.before"
cmp -s "$N" "$B/desk.before"
(cd "$B" && sha256sum env.before desk.before > before.sha256)
echo '主站 200，desk 503，备份核对通过'
SERVER
~~~

**核对**　应看到主站 200、desk 503 和备份核对通过。两份原件只留服务器，不能把环境文件发到群里或复制到仓库。

## 03　只放行账号 900000001

从已备份的环境文件生成副本，追加且只追加三项。文件如已有任一键或与备份不同，命令会停止。此时不改 nginx。

### 服务器 · 只放行账号 900000001

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
(cd "$B" && sha256sum -c before.sha256)
cmp -s .env "$B/env.before"
cmp -s "$N" "$B/desk.before"
test ! -e "$B/env.next"
cp -a "$B/env.before" "$B/env.next"
.venv/bin/python -IB - "$B/env.next" "$(systemctl show studytracker -p MainPID --value)" <<'PY'
from pathlib import Path
import re,sys
dest=Path(sys.argv[1])
old=dest.read_bytes()
proc=(Path('/proc')/sys.argv[2]/'environ').read_bytes().split(b'\0')
keys=('PRACTICE_DESKTOP_ENABLED','PRACTICE_DESKTOP_HOSTS','PRACTICE_DESKTOP_USER_IDS')
for k in keys:
    assert not re.search(rb'(?m)^\s*(?:export\s+)?'+k.encode()+rb'\s*=',old)
    assert not any(line.startswith(k.encode()+b'=') for line in proc)
addition=b'PRACTICE_DESKTOP_ENABLED=1\n'
addition+=b'PRACTICE_DESKTOP_HOSTS=https://desk.example.invalid\n'
addition+=b'PRACTICE_DESKTOP_USER_IDS=900000001\n'
dest.write_bytes(old+(b'' if old.endswith(b'\n') else b'\n')+addition)
PY
tmp=$(mktemp .env.desk.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
cp -a "$B/env.next" "$tmp"
cmp -s .env "$B/env.before"
mv -fT "$tmp" .env
cmp -s .env "$B/env.next"
echo '只写入三项，尚未重启，desk 仍应为 503'
cmp -s .env "$B/env.next"
.venv/bin/python -B - <<'PY'
from config import Config
from flask import Flask
from types import SimpleNamespace
from services import practice_channel as gate
from models import User
app = Flask("desk_admission_check")
app.config.from_object(Config)
assert app.config['PRACTICE_DESKTOP_ENABLED'] is True
assert app.config['PRACTICE_DESKTOP_HOSTS']=='https://desk.example.invalid'
assert app.config['PRACTICE_DESKTOP_USER_IDS']=='900000001'
with app.test_request_context('/login', base_url='https://desk.example.invalid',
        headers={'X-StudyTracker-Client':'desktop/0.1.0-d17.0'}):
    allowed = lambda uid,role,on: gate.password_allowed(
        SimpleNamespace(id=uid, role=role, is_active=on))
    assert allowed(900000001,User.ROLE_STUDENT,True)
    assert not allowed(900000002,User.ROLE_STUDENT,True)
    assert not allowed(900000001,User.ROLE_TEACHER,True)
    assert not allowed(900000001,User.ROLE_STUDENT,False)
    assert not gate.qr_offered()
print("配置中的唯一学生允许，其他编号、老师、停用账号拒绝，扫码未开")
PY
SERVER
~~~

**核对**　允许的编号是 user.id 的单个整数。这里仅模拟准入判断，尚未尝试登录。检查失败时不要重启，按退回 B 恢复文件。

## 04　确认空闲，重启网站

再确认没有课、没有在考或正在保存的作答。主站和小程序共用此进程，重启可能短暂影响请求。时段不安全就停，不自动停用考试。

### 服务器 · 确认空闲，重启网站

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
cmp -s .env "$B/env.next"
.venv/bin/python -B - <<'PY'
from config import Config
from flask import Flask
from types import SimpleNamespace
from services import practice_channel as gate
from models import User
app = Flask("desk_admission_check")
app.config.from_object(Config)
assert app.config['PRACTICE_DESKTOP_ENABLED'] is True
assert app.config['PRACTICE_DESKTOP_HOSTS']=='https://desk.example.invalid'
assert app.config['PRACTICE_DESKTOP_USER_IDS']=='900000001'
with app.test_request_context('/login', base_url='https://desk.example.invalid',
        headers={'X-StudyTracker-Client':'desktop/0.1.0-d17.0'}):
    allowed = lambda uid,role,on: gate.password_allowed(
        SimpleNamespace(id=uid, role=role, is_active=on))
    assert allowed(900000001,User.ROLE_STUDENT,True)
    assert not allowed(900000002,User.ROLE_STUDENT,True)
    assert not allowed(900000001,User.ROLE_TEACHER,True)
    assert not allowed(900000001,User.ROLE_STUDENT,False)
    assert not gate.qr_offered()
print("配置中的唯一学生允许，其他编号、老师、停用账号拒绝，扫码未开")
PY
.venv/bin/python -IB - <<'PY'
from datetime import datetime, timedelta, timezone
if datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M') >= '2000-01-08 03:00':
    raise SystemExit('请先重新确认两份作业有效期')
PY
.venv/bin/python -IB - <<'PY'
import sqlite3
from contextlib import closing
with closing(sqlite3.connect("file:app.db?mode=ro", uri=True)) as c:
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    rows = c.execute("""SELECT u.id, u.role, u.is_active, s.is_deleted,
      u.password_hash NOT IN ('', 'N/A')
      FROM student_profile s LEFT JOIN user u ON u.id=s.user_id
      WHERE s.full_name=?""", ("示例学生甲",)).fetchall()
    assert rows == [(900000001, 'student', 1, 0, 1)], '停止，重新核对测试账号'
    assert not c.execute("""SELECT 1 FROM user WHERE username=? AND id<>900000001
            AND role='student' AND is_active=1""", ('示例学生甲',)).fetchone()
    tasks = c.execute("""SELECT t.status,t.started_at,t.submitted_at,i.student_status,
        t.reading_test_id,t.reading_passage_number,t.listening_exercise_id,t.question_ids,
        coalesce(t.student_submitted,0),exists(
          SELECT 1 FROM practice_submission_attempt a WHERE a.task_id=t.id)
        FROM task t JOIN plan_item i ON t.plan_item_id=i.id
        JOIN study_plan p ON p.id=i.plan_id
        JOIN student_profile s ON p.student_id=s.id
        WHERE s.user_id=900000001 AND s.is_deleted=0 AND t.date='2000-01-01'
        AND t.cancelled_at IS NULL AND p.is_deleted=0 AND i.is_deleted=0
        AND (t.reading_test_id='sample_test_reading'
             OR t.listening_exercise_id='sample_test_listening')""").fetchall()
    import json
    assert len(tasks) == 2
    assert all(t[:4]==('pending',None,None,'pending') and t[8:]==(0,0) for t in tasks)
    assert sum(t[4]=='sample_test_reading' and str(t[5])=='1' for t in tasks)==1
    assert sum(t[6]=='sample_test_listening' and not t[4] and
           str(json.loads(t[7] or '{}').get('listening_section_number'))=='1' for t in tasks)==1
print("唯一在用学生账号 900000001，已设置网页密码")
PY
.venv/bin/python -IB - <<'PY'
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3
with closing(sqlite3.connect("file:app.db?mode=ro", uri=True)) as c:
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    since = (datetime.utcnow()-timedelta(hours=2)).isoformat(" ")
    fields = ["started_at"] + [s+"_"+k+"_at"
        for s in ("listening","reading","writing")
        for k in ("started","deadline","submitted")]
    checks = {
        "雅思": "mock_exam_session WHERE status='in_progress' AND ("+
              " OR ".join(f+">?1" for f in fields)+")",
        "托福": """toefl_mock_attempt WHERE status='in_progress'
                  AND is_preview=0 AND updated_at>?1""",
        "入学": """entrance_test_invitation i LEFT JOIN entrance_test_draft d
                  ON d.invitation_id=i.id WHERE i.status='in_progress'
                  AND (i.started_at>?1 OR d.last_seen_at>?1 OR d.last_saved_at>?1)""",
        "监考": "exam_integrity_state WHERE last_seen_at>?1"
    }
    counts={k:c.execute("SELECT COUNT(*) FROM "+q,(since,)).fetchone()[0]
            for k,q in checks.items()}
    print(counts)
    if any(counts.values()):
        raise SystemExit("有考试活动，停止，不能重启")
PY
systemctl restart studytracker
up=0
for i in $(seq 1 30); do
    if curl -qfsS -H "Host: web.example.invalid" --noproxy '*' --max-time 3 -o /dev/null \
        http://127.0.0.1:5002/login; then up=1; break; fi
    sleep 1
done
test "$up" = 1 || { echo "本机登录入口未就绪，停止并检查服务" >&2; exit 1; }
systemctl is-active --quiet studytracker
systemctl show studytracker -p ActiveState -p SubState -p NRestarts
.venv/bin/python -IB - "$(systemctl show studytracker -p MainPID --value)" <<'PY'
from pathlib import Path
import sys
pid = int(sys.argv[1])
assert pid > 1
values = (Path('/proc')/str(pid)/'environ').read_bytes().split(b'\0')
expected = {b'PRACTICE_DESKTOP_ENABLED':b'1',
            b'PRACTICE_DESKTOP_HOSTS':b'https://desk.example.invalid',
            b'PRACTICE_DESKTOP_USER_IDS':b'900000001'}
for line in values:
    key, _, value = line.partition(b'=')
    if key in expected:
        assert value == expected[key], '服务进程环境与桌面配置冲突'
print('启动环境未覆盖为其他值')
PY
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/practice)" = 200
.venv/bin/python -IB - <<'PY'
import http.client,json
c=http.client.HTTPConnection("127.0.0.1",5002,timeout=12)
c.request('GET','/practice/desktop/compat',headers={
    "Host":"desk.example.invalid",
    "X-Forwarded-Proto":"https",
    "X-StudyTracker-Client":"desktop/0.1.0-d17.0"})
r=c.getresponse()
assert r.status==200 and r.getheader("X-StudyTracker-Desktop")=="1"
assert json.loads(r.read())["status"]=="ready"
c.close()
print("本机兼容检查 ready")
PY
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
echo '主站可用，本机 ready，公网 desk 仍为 503'
SERVER
~~~

**核对**　考试四项必须全为 0。主站应恢复，服务应为 active / running，内部检查 ready，外部仍是 503。失败时保持公网关闭，按退回 B 恢复。

## 05　接通桌面域名

只替换桌面 HTTPS 站点里唯一的维护响应，保留证书、80 端口验证目录及主站。由客户端自己提供桌面标记。

### 服务器 · 接通桌面域名

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
.venv/bin/python -IB - <<'PY'
import http.client,json
c=http.client.HTTPConnection("127.0.0.1",5002,timeout=12)
c.request('GET','/practice/desktop/compat',headers={
    "Host":"desk.example.invalid",
    "X-Forwarded-Proto":"https",
    "X-StudyTracker-Client":"desktop/0.1.0-d17.0"})
r=c.getresponse()
assert r.status==200 and r.getheader("X-StudyTracker-Desktop")=="1"
assert json.loads(r.read())["status"]=="ready"
c.close()
print("本机兼容检查 ready")
PY
(cd "$B" && sha256sum -c before.sha256)
cmp -s .env "$B/env.next"
cmp -s "$N" "$B/desk.before"
test ! -e "$B/desk.next"
cp -a "$N" "$B/desk.next"
.venv/bin/python -IB - "$B/desk.next" <<'PY'
from pathlib import Path
import re,sys
f=Path(sys.argv[1])
s=f.read_text()
assert s.count('server_name desk.example.invalid;')==2
assert 'proxy_pass' not in s
old=r'location\s+/\s*\{\s*default_type\s+text/plain;\s*return\s+503\s+"desk is not open yet\\n";\s*\}'
matches=list(re.finditer(old,s))
assert len(matches)==1 and s.rfind('listen 443 ssl;',0,matches[0].start())>=0
new="""location / {
        proxy_pass http://127.0.0.1:5002;
        proxy_http_version 1.1;
        proxy_set_header Host desk.example.invalid;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
    }"""
f.write_text(re.sub(old,lambda _:new,s,count=1))
PY
tmp=$(mktemp "$N.next.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
cp -a "$B/desk.next" "$tmp"
cmp -s "$N" "$B/desk.before"
mv -fT "$tmp" "$N"
if nginx -t && systemctl reload nginx; then
    echo 'desk 已平滑重载'
else
    cmp -s "$N" "$B/desk.next"
    cp -a "$B/desk.before" "$tmp"
    mv -fT "$tmp" "$N"
    nginx -t && systemctl reload nginx
    exit 1
fi
SERVER
~~~

**核对**　先校验 nginx，再平滑重载。失败时自动尝试恢复桌面配置，仍须核实 503。若有异常，进入退回 A。

## 06　检查入口和账号

先核对服务器实际配置和单账号准入，再从这台 Mac 验证公网。最后一条命令打开已安装的应用。

### 服务器 · 检查配置

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(git rev-parse HEAD)" = 47fd513d624da4e07a698367f751c1d21114caae
test -z "$(git status --porcelain --untracked-files=no)"
.venv/bin/python -IB - "$(systemctl show studytracker -p MainPID --value)" <<'PY'
from pathlib import Path
import sys
pid = int(sys.argv[1])
assert pid > 1
values = (Path('/proc')/str(pid)/'environ').read_bytes().split(b'\0')
expected = {b'PRACTICE_DESKTOP_ENABLED':b'1',
            b'PRACTICE_DESKTOP_HOSTS':b'https://desk.example.invalid',
            b'PRACTICE_DESKTOP_USER_IDS':b'900000001'}
for line in values:
    key, _, value = line.partition(b'=')
    if key in expected:
        assert value == expected[key], '服务进程环境与桌面配置冲突'
print('启动环境未覆盖为其他值')
PY
cmp -s .env "$B/env.next"
.venv/bin/python -B - <<'PY'
from config import Config
from flask import Flask
from types import SimpleNamespace
from services import practice_channel as gate
from models import User
app = Flask("desk_admission_check")
app.config.from_object(Config)
assert app.config['PRACTICE_DESKTOP_ENABLED'] is True
assert app.config['PRACTICE_DESKTOP_HOSTS']=='https://desk.example.invalid'
assert app.config['PRACTICE_DESKTOP_USER_IDS']=='900000001'
with app.test_request_context('/login', base_url='https://desk.example.invalid',
        headers={'X-StudyTracker-Client':'desktop/0.1.0-d17.0'}):
    allowed = lambda uid,role,on: gate.password_allowed(
        SimpleNamespace(id=uid, role=role, is_active=on))
    assert allowed(900000001,User.ROLE_STUDENT,True)
    assert not allowed(900000002,User.ROLE_STUDENT,True)
    assert not allowed(900000001,User.ROLE_TEACHER,True)
    assert not allowed(900000001,User.ROLE_STUDENT,False)
    assert not gate.qr_offered()
print("配置中的唯一学生允许，其他编号、老师、停用账号拒绝，扫码未开")
PY
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/practice)" = 200
SERVER
~~~

### 本机 · 公网检查与打开应用

~~~bash
(
set -euo pipefail
/usr/bin/python3 -IB - <<'PY'
import http.client,json
def get(host,path,headers=None):
    c=http.client.HTTPSConnection(host,timeout=15)
    c.request('GET',path,headers=headers or {})
    r=c.getresponse()
    data=r.read()
    c.close()
    return r,data
desk='desk.example.invalid'
main='web.example.invalid'
r,b=get(desk,'/practice/desktop/compat',
        {'X-StudyTracker-Client':'desktop/0.1.0-d17.0'})
assert r.status==200 and r.getheader('X-StudyTracker-Desktop')=='1'
assert json.loads(b)==dict(status='ready',channel='desktop',
                           protocol=1,version='0.1.0-d17.0')
assert get(desk,'/practice/desktop/')[0].status==404
assert get(main,'/login')[0].status==200
r,b=get(main,'/practice')
assert r.status==200 and '学生账号登录' in b.decode()
assert get(main,'/practice/desktop/')[0].status==404
print('公网 ready，普通浏览器和主站桌面入口 404，主站登录正常')
PY
open '/Applications/Sage Path.app'
)
~~~

**核对**　用示例学生甲在 Mac 登录，由负责人自己验收两份指定作业。确认其他测试学生、测试教师被拒绝时只使用经批准的独立测试身份，不借用真实账号。没有这些身份时，只能记为隔离测试通过。仅 ready 不能证明账号放行。主站另用示例学生甲登录退出，微信端由测试设备核对原有作业列表和家长反馈。任何越权、主站或小程序异常先执行退回 A。

## A　退回第一步，关闭公网入口

先恢复原 desk 维护页。保留独立站点和证书，不删除站点链接。配置有并发改动时停止，避免覆盖。

### 服务器 · 退回第一步，关闭公网入口

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
(cd "$B" && sha256sum -c before.sha256)
if ! cmp -s "$N" "$B/desk.before"; then
    cmp -s "$N" "$B/desk.next"
    tmp=$(mktemp "$N.back.XXXXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    cp -a "$B/desk.before" "$tmp"
    mv -fT "$tmp" "$N"
fi
cmp -s "$N" "$B/desk.before"
nginx -t
systemctl reload nginx
sleep 2
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
echo '已确认公网 desk 503，可以检查主站并进入退回 B'
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
echo '公网 desk 已恢复 503，主站登录 200'
SERVER
~~~

**核对**　先确保桌面入口返回 503。若主站不通，先确认 503，再执行下一步检查和恢复。不要把 503 解除为转发。

## B　退回第二步，恢复环境

如只完成了第 03 步且尚未重启，执行第一段即可。重启过网站时，还要执行第二段。两段均从 Mac 终端运行。

### 服务器 · 恢复原文件

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
(cd "$B" && sha256sum -c before.sha256)
cmp -s "$N" "$B/desk.before"
if ! cmp -s .env "$B/env.before"; then
    cmp -s .env "$B/env.next"
    tmp=$(mktemp .env.back.XXXXXXXX)
    trap 'rm -f -- "$tmp"' EXIT
    cp -a "$B/env.before" "$tmp"
    mv -fT "$tmp" .env
fi
cmp -s .env "$B/env.before"
echo '已逐字节核对原环境文件'
SERVER
~~~

### 服务器 · 仅已重启时执行

~~~bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=12 review-host.invalid 'bash -se' <<'SERVER'
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
export LC_ALL=C.UTF-8
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
cd /opt/example/site
B=/opt/example/private-backups/desk-first
N=/etc/nginx/sites-available/desk.example.invalid
test "$(readlink -f /etc/nginx/sites-enabled/desk.example.invalid)" = "$N"
test -f "$N" && test ! -L "$N" || exit 1
test -f .env && test ! -L .env || exit 1
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
cmp -s .env "$B/env.before"
.venv/bin/python -IB - <<'PY'
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3
with closing(sqlite3.connect("file:app.db?mode=ro", uri=True)) as c:
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    since = (datetime.utcnow()-timedelta(hours=2)).isoformat(" ")
    fields = ["started_at"] + [s+"_"+k+"_at"
        for s in ("listening","reading","writing")
        for k in ("started","deadline","submitted")]
    checks = {
        "雅思": "mock_exam_session WHERE status='in_progress' AND ("+
              " OR ".join(f+">?1" for f in fields)+")",
        "托福": """toefl_mock_attempt WHERE status='in_progress'
                  AND is_preview=0 AND updated_at>?1""",
        "入学": """entrance_test_invitation i LEFT JOIN entrance_test_draft d
                  ON d.invitation_id=i.id WHERE i.status='in_progress'
                  AND (i.started_at>?1 OR d.last_seen_at>?1 OR d.last_saved_at>?1)""",
        "监考": "exam_integrity_state WHERE last_seen_at>?1"
    }
    counts={k:c.execute("SELECT COUNT(*) FROM "+q,(since,)).fetchone()[0]
            for k,q in checks.items()}
    print(counts)
    if any(counts.values()):
        raise SystemExit("有考试活动，停止，不能重启")
PY
systemctl restart studytracker
up=0
for i in $(seq 1 30); do
    if curl -qfsS -H "Host: web.example.invalid" --noproxy '*' --max-time 3 -o /dev/null \
        http://127.0.0.1:5002/login; then up=1; break; fi
    sleep 1
done
test "$up" = 1 || { echo "本机登录入口未就绪，停止并检查服务" >&2; exit 1; }
systemctl is-active --quiet studytracker
systemctl show studytracker -p ActiveState -p SubState -p NRestarts
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/login)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://web.example.invalid/practice)" = 200
test "$(curl -qsS --noproxy '*' --max-time 15 -o /dev/null -w '%{http_code}' \
    https://desk.example.invalid/practice/desktop/)" = 503
cmp -s "$N" "$B/desk.before"
echo '主站 200，桌面 503，已恢复原环境和站点配置'
SERVER
~~~

**核对**　如确认有人考试，保持 503，等空闲再重启。核对主站登录和小程序。保留成绩、答题回执和备份，不恢复数据库，不回退 main。

本机验证包括安装实窗、准入规则隔离测试、命令语法和模拟配置恢复。生产环境尚未执行切换、重启或退回。
