> **D1.2 历史记录** · 对应交接提交 39b476ed0b9d。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path 学生桌面 D1.2 主对话验收

**2026-12-21，Mac arm64 本机隔离验收通过。** 使用真实 Electron 45.8.2 隐藏窗口、合成账号和临时数据库。学生通过桌面专属账号入口查看本人任务、近期记录与复盘摘要，退出后重访需重新登录。客户端只提供查看功能。未测试正式安装和分发。

[自验和专项命令](README.md) · [匿名结果](evidence.json) · [全部文件](files.json) · [继承与临时资源](inherited.json)

## 审阅结论

- 入口 `/practice/desktop/` 默认关闭。测试只绑定批准的 `127.0.0.1` 随机端口。Electron 标记用于识别客户端。服务端逐次检查有效学生、本人身份和独立名单。仅有 PWA 资格的学生被拒绝，拒绝页允许退出。撤销资格后的首页和全部七个读取地址均为 403。普通主机维持原有资格。
- 核对旧规格后改用有科目的阅读和听力目录，测试断言包含具体单元、题量。桌面窗口仅请求五项摘要接口，未开放目录或作答。手机端 scan、confirm、cancel 依旧执行原有鉴权。桌面扫码创建入口关闭，未连接真实微信。
- 主审在合成库复现了两个读接口的副作用。任务列表补了听力、阅读各一条访问凭据，模考列表新增一份草稿。修后同一用例两轮已授权读取和一轮撤权读取，共 8 个地址 × 3 轮，写入、补发和草稿均为 0。授权时仍可读到两项任务和模考。另用同一账号对照，普通站仍能生成两条练习链接和一份复盘草稿。
- 主对话在独立临时目录复跑 [README](README.md) 的 Ruff、语法、差异、`bash "$T/backend.sh"`、`bash "$T/node.sh"` 和离线 `npm run test:mac`。真实 Electron 的 `D12_PASS` 与执行对话两轮的 `electronAcceptance` 逐项一致，收到 `D12_CLEAN_EXIT`。含本人任务、单窗口、关窗重开、退出、匿名重访、拒绝页、断网重试及越界拦截。未抢占焦点。4 份子进程报告齐全，非回环尝试、微信请求、扫码行、交卷、模考会话、下载、未关端口和残留进程均为 0。
- 离线 `npm ls --depth=0` 核对直接依赖。锁文件内 154 份包均有完整性字段。临时目录执行 `node_modules/.bin/tsc --project tsconfig.json --outDir "$tmp/compare"`，5 个 JS 与实际运行版逐字节相同。

| 主对话独立复跑 | 结果 |
| --- | --- |
| 旧网页与小程序兼容检查 D0 | 63/63，`W6_D0_COMPAT_OK`、`W6_D0_ALL_PASS`。故意注入的四种错误均检出，预期退出 1 的反例均命中 |
| 服务端专项 | 152 项通过，5 项按计划跳过。旧桌面 9 项中的 4 项已通过 |
| 网页脚本与桌面策略 | 73/73 和 7/7 |
| 2H 模拟小程序 | 13 种配置 × 4 类账号 × 4 个接口，208 次读取通过。隔离专项 40 项通过、5 项跳过 |
| 2G 跨模块回归 | Node 633/633，Python 470 项通过、5 项跳过，补充 22/22 |

各组覆盖有重叠，未合计。五个预留用例涉及暂停、最低版本、扫码两项及双名单。未验真实账号、可见界面、系统安装、Windows 或 iPad 真机。小程序扫码仍未上线。下一阶段建议从桌面打开一篇合成阅读，复用现有作答、交卷、回执和精读复盘流程，另行启动。

## 可复查的本机输入

- 在 `/ORIGINAL_TREE/d1-2` 验收 `codex/sage-d12-entry-20261221@a7c7c85cb1694abe76dfc997925aad37da07b1cd` 的工作区。执行交接时 116 项，主审另增本报告，补充两份交接与自验报告状态后刷新清单，共 117 项。只取 HEAD 会遗漏未提交成果。
- 兼容快照有 104 份工作区改动，包含服务端、模板、脚本、桌面工程、测试和渠道说明，摘要 `3052d381a9ac23fc0769039146a147523f55aafe28da51e3942ca7e6e7f796e3`。另有 5 份界面资源按固定摘要临时引入。真实窗口验收的服务端输入 444 份，摘要 `d899ecd3a0c6abd377c1d594f4f886db6a0d4e61aa6d64443ccf51d7b99195b2`。
- 只读来源 PWA-2H 的 377 个改动路径、56 份产品摘要与 12 份导航记录复核通过。验前验后所有 377 份内容的汇总摘要均为 `6100814be9f0269df0b29870f4143897c4bab6d9ed3d44d329b38f33d2bbd7d5`。D1.1 桌面与验收源码摘要仍为 `32585f3baabed4d51d9763b01e31a0143f16d27bc4a5c37c712674932d5ce600`。日用树仅在交接文件内增加本次审阅索引。
- 本阶段未提交、推送、合并、部署或发布，未改生产服务、生产库、小程序或网站部署。所有代码和证据仅此 Mac 可见。

<details>
<summary>主对话补充复跑命令（在上述工作树用 Bash 运行）</summary>

以下为主审三次执行的复跑脚本，合并了相同的临时目录准备步骤。每轮使用新的本地临时副本，按摘要核实工作区文件。sql 仅向临时副本添加一份测试。baseline 执行原 D0 套件，broad 复用 2H、2G 原脚本及其本地参考模板。保留原 PWA 树和日用树中的虚拟环境。先按 README 核对文件清单。

```bash
set -eu
for REPLAY in sql baseline broad; do
export REPLAY
cd /ORIGINAL_TREE/d1-2
set -eu
/ORIGINAL_TREE/daily/.venv/bin/python -B - <<'PY'
import tempfile, os, pathlib, sys, subprocess, json, re, shutil, hashlib
from pathlib import Path
os.umask(0o077)
mode = os.environ["REPLAY"]
assert mode in {"baseline", "broad", "sql"}
source = Path.cwd()
with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='spd12.') as temp:
    t=Path(temp)
    (t/'home').mkdir()
    (t/'tmp').mkdir()
    env=dict(HOME=str(t/'home'),TMPDIR=str(t/'tmp'),PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',LC_ALL='en_US.UTF-8',GIT_OPTIONAL_LOCKS='0',PRACTICE_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE='1',NODE_PATH='/ORIGINAL_MAC/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules',PLAYWRIGHT_BROWSERS_PATH='/ORIGINAL_MAC/Library/Caches/ms-playwright',PRACTICE_BROWSER_CHANNEL='chrome')
    assert source==Path('/ORIGINAL_TREE/d1-2')
    origin=Path('/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker')
    inv=json.loads((source/'docs/reviews/student-practice-w6-20261218/d1-2/inherited.json').read_bytes())
    work=t/'candidate'
    def git(*args,root=source):
        return subprocess.check_output(['git',*args],cwd=root,env=env).decode()
    assert git('rev-parse','HEAD').strip()==inv['base']=='a7c7c85cb1694abe76dfc997925aad37da07b1cd'
    assert git('branch','--show-current').strip()=='codex/sage-d12-entry-20261221'
    git('clone','--quiet','--shared','--single-branch','--no-tags','--branch','codex/sage-d12-entry-20261221',str(source),str(work))
    sourceHash=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    orig={}
    for raw in git('status','--porcelain=v1','-zuall').split('\0'):
        if not raw:continue
        assert raw[:3] in (' M ','?? '),raw[:3]
        name=raw[3:]
        if name.startswith('docs/') and name!='docs/reviews/student-practice-w6-20261218/d0/CHANNEL_ISOLATION.md':continue
        assert name in ['app.py','config.py','docs/reviews/student-practice-w6-20261218/d0/CHANNEL_ISOLATION.md'] or name.startswith(('api/','services/','templates/','static/js/','static/css/','tests/','desktop/'))
        path=source/name
        assert path.is_file() and path.resolve()==path and not path.is_symlink()
        assert path.suffix in ('.py','.html','.css','.js','.json','.ts','.cjs','.md') or name=='desktop/.gitignore'
        orig[name]=sourceHash(path)
        (work/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,work/name)
        assert sourceHash(work/name)==orig[name]
    for name,digest in inv['temporaryUiAssets'].items():
        assert name.startswith('static/brand/') and (origin/name).resolve()==origin/name and digest==sourceHash(origin/name)
        (work/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(origin/name,work/name)
        assert sourceHash(work/name)==digest
    assert not any((work/x).exists() for x in ['.env','app.db','instance','desktop/node_modules'])
    assert (work/'services/practice_channel.py').exists()
    print('D12 SNAPSHOT',len(orig),hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest(),flush=True)
    assert len(orig)==104
    assert hashlib.sha256(json.dumps(orig,sort_keys=True).encode()).hexdigest()=='3052d381a9ac23fc0769039146a147523f55aafe28da51e3942ca7e6e7f796e3'
    if mode=="baseline":
        out=t/'evidence'
        with subprocess.Popen(['bash','docs/reviews/student-practice-w6-20261218/d0/run_d0.sh',out],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as run:
            count=0
            for line in run.stdout:
                if line.startswith('PASS '):count+=1
                if line.startswith(('FAIL ','W6_D0','Ran ','OK','PRIVATE_CONFIG_OK','PASS compat_main','PASS isolated_env','PASS d0_new_tests','PASS checkout_unchanged','PASS counterexample_web_submit_500 ','PASS counterexample_teacher_total_plus_one ')):print(line.strip()[:185],flush=True)
        print('D0_PASS_COUNT',count,'rc',run.returncode)
        assert count == 63
        rc=run.returncode
    elif mode=="broad":
        channels=Path('docs/reviews/student-practice-pwa2-20261219/2h/channels')
        units=Path('docs/reviews/student-practice-pwa2-20261219/2g')
        (work/channels).mkdir(parents=True,exist_ok=True)
        (work/units).mkdir(parents=True,exist_ok=True)
        for name in [channels/'check.py',channels/'run.py',units/'exam_render.py',units/'unit_checks.zsh']:
            shutil.copyfile(origin/name,work/name)
        def run(args,wd=work,settings=env):
            r=subprocess.run(args,cwd=wd,env=settings,text=True,capture_output=True,timeout=500)
            for line in (r.stdout+'\n'+r.stderr).splitlines():
                if line.startswith(('FAIL','Ran ','OK','CHANNELS_OK','PRIVATE_CONFIG_OK','TEMP_REMOVED','MINI_BASE_URLS_FIXED','AssertionError:','ModuleNotFoundError:','ERROR:','RuntimeError:')): print(line[:140],flush=True)
            return r.returncode
        codes=[run([sys.executable,'-B',channels/'run.py'])]
        action=[sys.executable,'-B','docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py','export','--source',work,'--worktree','--dest',t/'snapshot']
        codes.append(run(action))
        tests=['tests.test_practice_standalone_scope_app','tests.test_practice_install_app','tests.test_practice_channel_isolation_app','tests.test_pwa2g_isolation_app']
        codes.append(run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py',*tests],wd=t/'snapshot'))
        codes.append(run(['/bin/zsh',units/'unit_checks.zsh',t/'units'],settings={**env,'HOME':'/ORIGINAL_MAC','U':str(work),'B':'/ORIGINAL_TREE/daily'}))
        for group in ['node','py','extra']:
            path=t/('units/'+group+'.log')
            if path.exists():
                print(group, [line[:126] for line in path.read_text(errors='replace').splitlines() if re.match(r'^(?:Ran |OK|FAIL|ERROR:|PRIVATE_CONFIG_OK|AssertionError:|TypeError:|ImportError:|✖|[ℹ#] (?:tests|pass|fail|skipped))',line)][:16],flush=True)
        print('GROUP RESULTS',codes)
        rc=any(codes)
    else:
        probe=work/'tests/test_d12_main_readonly.py'
        assert not probe.exists()
        import textwrap
        probe.write_text(textwrap.dedent('''
    from unittest.mock import patch
    from sqlalchemy import event
    from tests import test_practice_channel_isolation_app as ch
    from models import db,MockExam,MockExamSession,MockExamReview,StudentProfile,Task
    from services.task_date_gate import beijing_today
    import uuid

    class ReadOnly(ch._AppCase):
        def test_two_reads(self):
            account = self.ids['desktop']
            client = self.app.test_client()
            with client.session_transaction(base_url=ch.LAB) as state:
                state['_user_id']=str(account)
                state['_fresh']=True
            with self.app.app_context():
                profile=StudentProfile.query.filter_by(user_id=account).one()
                def assignment(**kw):
                    return Task(student_name=profile.full_name,category='合成测试',detail='桌面只读检查',
                       date=beijing_today().isoformat(),status='pending',created_by=self.ids['teacher'],
                       practice_student_id=profile.id,**kw)
                listening=assignment(listening_resource_type='cambridge_test', listening_exercise_id='ielts10_test1')
                reading=assignment(reading_test_id='ielts10_test1_reading',grading_mode='reading_test')
                exam=MockExam(name='合成模考',listening_test_id='ielts10_test1',reading_test_id='ielts10_test1_reading',pincode=uuid.uuid4().hex[:8])
                db.session.add_all([reading,listening,exam])
                db.session.flush()
                finished=MockExamSession(exam_id=exam.id,student_name=profile.full_name,student_profile_id=profile.id,
                    access_token=uuid.uuid4().hex,status='submitted',current_section='finished')
                db.session.add(finished)
                db.session.commit()
                ids={listening.id,reading.id}
                sid=finished.id
                self.assertFalse(listening.listening_access_token or reading.reading_access_token or finished.review)
                engine=db.engine
                self.assertIn('practice-batch1-tests-',engine.url.database)
            writes=[]
            def count(conn,cursor,stmt,params,ctx,many):
                op=stmt.lstrip().split(' ',1)[0].upper()
                if op in {'UPDATE','INSERT','DELETE','REPLACE'}:writes.append(op)
            event.listen(engine,'before_cursor_execute',count)
            try:
                with patch.dict(self.app.config,self.config('desktop_only')):
                    for k in range(2):
                        for path in [ch.DESKTOP_ENTRY,*ch.DESK_READS]:
                            response=client.get(path,base_url=ch.LAB,headers=ch.DESKTOP_MARKERS)
                            self.assertEqual(response.status_code,200,path)
                            if path=='/api/practice/tasks':
                                self.assertTrue(ids <= {item['id'] for group in response.json['groups'].values() for item in group})
                            if path=='/api/practice/mock-exams':
                                self.assertIn(sid,[row['id'] for row in response.json['sessions']])
                    with patch.dict(self.app.config,PRACTICE_DESKTOP_USER_IDS=''):
                        for path in [ch.DESKTOP_ENTRY,*ch.DESK_READS]:
                            self.assertEqual(client.get(path,base_url=ch.LAB,headers=ch.DESKTOP_MARKERS).status_code,403,path)
            finally:
                event.remove(engine,'before_cursor_execute',count)
            with self.app.app_context():
                generated=sum(bool(row.reading_access_token or row.listening_access_token) for row in Task.query.filter(Task.id.in_(ids)).all())
                drafts=MockExamReview.query.filter_by(session_id=sid).count()
            print('REVIEW_READ_ONLY',len(ch.DESK_READS)+1,'paths x 3','writes',len(writes),'generated',generated,'drafts',drafts)
            self.assertEqual((len(writes),generated,drafts),(0,0,0))
    '''))
        result=subprocess.run([sys.executable,'-B','docs/reviews/practice-web-batch1-20261126/run_tests.py','tests.test_d12_main_readonly'],cwd=work,env=env,capture_output=True,text=True,timeout=90)
        for line in (result.stdout+'\n'+result.stderr).splitlines():
            if line.startswith(('REVIEW_READ_ONLY','PRIVATE_CONFIG_OK','Ran ','OK','FAIL','ERROR:','AssertionError','TypeError','KeyError','NameError','AttributeError','ModuleNotFoundError')):print(line[:160])
        rc=result.returncode
assert not t.exists()
print('TEMP_REMOVED')
sys.exit(int(rc))
PY
done
```

</details>
