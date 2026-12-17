"""W4.2 checks 1-7 for a trusted Git revision. Run from repo root.

Uses the private test runner, disposable git archive and loopback browser harness.
Only synthetic users and a mocked phone are used. Never print tokens or raw logs.
The hooks are specific to this revision. Keep permanent tests in the owning suites.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REVIEW = "docs/reviews/student-practice-w4-20261217"
API = r'''"""Follow-up checks, private-config runner and synthetic fixtures only."""
import json
import re
import secrets
from html import unescape
from urllib.parse import urlsplit, parse_qs
from models import Task, db, ListeningTestSubmission
from services.task_date_gate import beijing_today
from tests import test_staff_task_preview_app as preview

class Additional(preview.StaffTaskPreviewTest):
    def test_cambridge(self):
        prefs={}
        with self.app.app_context():
            for kind in ('listening','reading'):
                for scope in (None,2):
                    marker = secrets.token_urlsafe(16)
                    settings = dict(listening_resource_type='cambridge_test',
                        listening_exercise_id='ielts10_test1', listening_access_token=marker,
                        question_ids=json.dumps(dict(listening_section_number=scope)) if scope else None) if kind=='listening' else dict(
                        reading_test_id='ielts10_test1_reading',reading_access_token=marker,reading_passage_number=scope)
                    item=Task(date=beijing_today().isoformat(),category='听力' if kind=='listening' else '阅读',
                        student_name=self.student_name,detail='synthetic QA',status='pending',
                        created_by=self.ids['teacher'],practice_student_id=self.profile_id, **settings)
                    db.session.add(item)
                    db.session.flush()
                    self.task_ids[kind+str(scope)]=item.id
                    prefs[str(item.id)] = kind,scope,marker
            db.session.commit()
        before=self.state()
        page=self.teacher.get('/tasks?student='+self.student_name)
        self.assertEqual(page.status_code,200)
        links = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>(打开整套|打开阅读)</a>',page.get_data(as_text=True))
        self.assertEqual(len(links),4)
        seen=set()
        markers=[value[2] for value in prefs.values()]
        def contains_credential(text):
            return any(value in text for value in markers)
        leaked=contains_credential(page.get_data(as_text=True))
        for href,label in links:
            href=unescape(href)
            fields=parse_qs(urlsplit(href).query)
            ids=fields.get('task_id') or re.findall(r'/tasks/(\d+)(?:/|$)',urlsplit(href).path)
            self.assertEqual(len(ids),1,'Adapt fixture to the new preview URL and verify task scope')
            self.assertIn(ids[0],prefs.keys())
            seen.add(ids[0])
            kind,scope,_=prefs[ids[0]]
            is_student_credential=contains_credential(href)
            leaked |= is_student_credential
            expected_scope=fields.get('section' if kind=='listening' else 'passage',[None])[0]
            if 'token' in fields:
                self.assertEqual(str(scope),str(expected_scope))
            route=self.teacher.get(href,follow_redirects=True)
            for response in (*route.history,route):
                leaked |= contains_credential(response.headers.get('Location',''))
                leaked |= contains_credential(response.get_data(as_text=True))
            obj=re.search(r'const practiceContext = (.+?);',route.get_data(as_text=True))
            ctx=json.loads(obj.group(1)) if obj else None
            other=self.client('other').get(href)
            print('PAPER',label,kind,scope,'credential',is_student_credential,'own',route.status_code,'readonly',ctx and ctx.get('read_only'),'write',ctx and ctx.get('can_write'),'other',other.status_code)
            self.assertEqual(route.status_code,200)
            self.assertEqual(other.status_code,403)
            self.assertIsInstance(ctx,dict)
            self.assertIs(ctx.get('read_only'),True)
            self.assertIs(ctx.get('can_write'),False)
        self.assertEqual(seen,set(prefs))
        print('UNCHANGED',self.state()==before)
        self.assertEqual(self.state(),before)
        self.assertFalse(leaked,'Student credential in task list, link, redirect or preview')

    def test_free_does_not_mark_assigned(self):
        student=self.client("student")
        base="/api/listening/jijing/"+preview.PART
        tid=self.task_ids["jijing"]
        with self.app.app_context():
            self.assertEqual(db.session.get(Task,tid).status,'pending')
            self.assertIsNone(db.session.get(Task,tid).listening_test_submission)
        check=student.get(base+'/submission')
        self.assertEqual(check.status_code,200)
        result=student.post(base+'/submit',json={"answers": {"1":"QA ONLY"}, "duration_seconds":35})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json.get('synced'))
        with self.app.app_context():
            teacher_task=db.session.get(Task,tid)
            n=ListeningTestSubmission.query.filter_by(task_id=tid).count()
            print('FREE',check.status_code, result.status_code, 'sync', (result.json or {}).get('synced'), 'assigned_status', teacher_task.status,'assigned_rows',n,'teacher_retained',teacher_task.created_by==self.ids['teacher'])
            self.assertEqual(teacher_task.status,'pending')
            self.assertEqual(n,0)
'''
PHONE = r"""test('expiry while confirmation is in flight, followed by network error',async () => {
    const set=global.setInterval, transport=global.wx.request
    let tick, fail
    global.setInterval=fn=>{ tick=fn;return 1 }
    try {
        const page=await confirmScreen({expires_in:1})
        global.wx.request=options=>{fail=()=>options.fail({errMsg:'request:fail'})}
        const pending=page.confirm()
        tick()
        const timed=page.data.phase
        fail()
        await pending
        const after=page.data.phase
        global.wx.request=transport
        reply=()=>({statusCode:200,data:{ok:true,state:'used'}})
        const count=calls.request.length
        await page.retryCancel()
        console.log("EXPIRY_ORDER",timed,after,"retry_sent",calls.request.length>count,"end",page.data.phase)
        assert.ok(calls.request.length>count)
        assert.equal(page.data.phase,'used')
    } finally {
        global.wx.request=transport
        global.setInterval=set
    }
})"""
BROWSER = r"""async function freeCheck(student) {
  const result={};
  const ctx=await context();
  const page=await ctx.newPage();
  await login(ctx,student);
  const free = new URL(boot.stale,boot.origin).pathname;
  async function openAndWait() {
    const returned=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
    await page.goto(free);
    const resp=await returned;
    assert.equal(resp.status(),200);
    await page.waitForTimeout(250);
    return page.locator('input.answer-unit[data-kind=text]').first();
  }
  const marker='initial', changed='again';
  let input=await openAndWait();
  await input.fill(marker);
  const synced=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submit'));
  await page.locator('#submitBtn').click();
  const reply=await synced;
  const submitted=await reply.json();
  result.free_task_request=!('task_id' in reply.request().postDataJSON());
  result.committed_to_teacher_task=Boolean(submitted.task&&submitted.task.id===boot.task);
  result.synced=Boolean(submitted.synced);
  await page.waitForTimeout(400);
  input=await openAndWait();
  result.previous_visible=await input.inputValue()===marker;
  result.editable=await input.isEditable();
  if(result.editable){
    await input.fill(changed);
    await input.blur();
    await sleep(550);
    result.draft_written=await page.evaluate(value=>Object.values(localStorage).some(x=>x.includes(value)),changed);
    const waited=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
    await page.reload();
    await waited;
    await sleep(550);
    result.restored_new=await input.inputValue()===changed;
    result.restored_old=await input.inputValue()===marker;
  }
  await ctx.close();
  return result;
}

// The old site keyed answers by part and a name (or "guest"). A class and a
// signed-in student must both leave those entries untouched and never load them.
async function draftChecks(room) {
  const ctx = await context();
  const page = await ctx.newPage();
  if (room) {
    const res = await ctx.request.post('/classroom', {form: {passcode: boot.room}, maxRedirects: 0});
    assert.equal(res.status(), 302);
  } else {
    await login(ctx, 'w4_b');
  }
  await page.goto('/practice');
  const free = new URL(boot.stale, boot.origin).pathname;
  const part = free.split('/').pop();
  const old = {
    ['listening_jijing_answers_' + part + '_guest']: JSON.stringify({1: 'legacyguest'}),
    ['listening_jijing_answers_' + part + '_other']: JSON.stringify({1: 'legacyother'}),
    listening_jijing_answers_jijing_10_test_22_part_3_1665_other: JSON.stringify({21: 'legacythird'})
  };
  const controls = {['listening_jijing_draft_v2_' + 'a'.repeat(32)]: '{"1":"control"}', qa_other: 'unchanged'};
  const intact = items => page.evaluate(entries =>
    Object.entries(entries).every(([k, v]) => localStorage.getItem(k) === v), items);
  await page.evaluate(entries => {
    for (const [key, value] of Object.entries(entries)) localStorage.setItem(key, value);
  }, {...old, ...controls});
  // The shared device may still have a different user's previous name field.
  if (!room) await page.evaluate(() => localStorage.setItem('listening_student', 'other'));
  assert.ok(await intact(old) && await intact(controls));
  const input = page.locator('input.answer-unit[data-kind=text]').first();
  const status = page.locator('[data-practice-save-status]').first();
  const legacy = {preserved: true, controls: true, isolated: true};
  const classroom = {notice: true, false_success: false, stored: false, restored: false};
  const marker = room ? 'classroomprobe' : 'studentprobe';
  async function observe() {
    legacy.preserved &&= await intact(old);
    legacy.controls &&= await intact(controls);
    legacy.isolated &&= await page.evaluate(() => {
      const exposed = Array.from(document.querySelectorAll('.answer-unit'), el => el.value);
      return !/legacyguest|legacyother|legacythird/.test(exposed.join(' ') + document.body.innerText);
    });
    if (!room) return;
    const label = await status.isVisible() ? await status.innerText() : '';
    classroom.notice &&= /(?:不|不会|无法|不支持)(?:自动|在本机|为你|在此设备上)?保存.{0,8}(?:进度|草稿|答案)/.test(
      await page.locator('body').innerText());
    classroom.false_success ||= /已保存|已同步|保存成功|已恢复/.test(label);
    classroom.stored ||= await page.evaluate(value =>
      [localStorage, sessionStorage].some(store => Object.values(store).some(v => v.includes(value))), marker);
  }
  assert.equal((await page.goto(free)).status(), 200);
  await input.waitFor();
  await sleep(600);
  await observe();
  await input.fill(marker);
  await input.blur();
  await sleep(950); // Wait past the practice shell's 450 ms save debounce.
  assert.equal(await input.inputValue(), marker);
  await observe();
  assert.equal((await page.reload()).status(), 200);
  await input.waitFor();
  await sleep(600);
  await observe();
  if (room) classroom.restored = await input.inputValue() === marker;
  else legacy.own_restored = await input.inputValue() === marker;
  await ctx.close();
  return {legacy, classroom};
}

async function restartCheck() {
  const ctx = await context();
  const page = await ctx.newPage();
  const phone = action => call({cmd: 'phone', user: 'a', action});
  const waitForEnd = () => page.locator('#qrLoginCode.is-stale').waitFor({state: 'attached'});
  await openQr(page);
  assert.equal((await phone('scan')).status, 200);
  assert.ok((await call({cmd: 'startup'})).ok);
  await waitForEnd();
  const notice = await statusText(page);
  const refused = (await phone('confirm')).status === 410;
  await page.locator('#qrLoginRefresh').click();
  await page.waitForFunction(() => document.getElementById('qrLoginStatus').textContent === '等待扫码…');
  const refreshed = (await phone('scan')).status === 200;
  assert.equal((await phone('cancel')).status, 200);
  await waitForEnd();
  const actualCancel = await statusText(page);
  await ctx.close();
  return {
    neutral: /失效|过期|已撤销|已结束/.test(notice) && /刷新|重新扫码/.test(notice),
    blamed_phone: /手机(?:上|端)?(?:已|主动)?取消|主动取消/.test(notice),
    refused, refreshed, phone_cancel: /已在手机上取消/.test(actualCancel)
  };
}
"""


def browser_fixture(h):
    """Reuse the W4 fixture. A has a teacher assignment. B has no assignment."""
    driver = (h / "qr_e2e.py").read_text()
    # Only the disposable harness receives a random classroom passcode, via stdin.
    driver = driver.replace('"qr_e2e.cjs"', '"free_local.cjs"').replace(
        '"scratch": temporary,', '"scratch": temporary, "room": app.config["CLASSROOM_PASSCODE"],'
    )
    startup = """        if cmd == "startup":
            with self.app.app_context():
                qr.ensure_schema(db.engine)
            return {"ok": True}
"""
    pos = driver.index('        if cmd == "expire":')
    (h / "free_local.py").write_text(driver[:pos] + startup + driver[pos:])
    source = (h / "qr_e2e.cjs").read_text()
    pos = source.index("(async () => {\n  boot =")
    source = source[:pos] + BROWSER + source[pos:]
    source = source.replace(
        "await chromium.launch()",
        """await chromium.launch({
        channel: process.env.W4_BROWSER_CHANNEL || undefined,
        args: ['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']})""",
    )
    source = (
        source[: source.index("    await teacherPreview();")]
        + """
    result.restart = await restartCheck();
    await call({cmd: 'flag', on: false});
    const room = await draftChecks(true);
    result.room = room.legacy;
    result.student = (await draftChecks(false)).legacy;
    result.classroom = room.classroom;
    await call({cmd: 'flag', on: true});
    result.assigned=await freeCheck('w4_a');
    result.unassigned=await freeCheck('w4_b');
"""
        + source[source.index("  } finally {\n    await browser.close();") :]
    )
    (h / "free_local.cjs").write_text(source)


def check(root, scratch):
    env = dict(
        PATH=os.environ["PATH"],
        HOME=os.environ["HOME"],
        TMPDIR=str(scratch),
        LANG="en_US.UTF-8",
        TZ="Asia/Shanghai",
        NODE_PATH=os.environ.get("NODE_PATH") or str(Path.cwd() / "node_modules"),
    )
    for name in ("PLAYWRIGHT_BROWSERS_PATH", "W4_BROWSER_CHANNEL"):
        if name in os.environ:
            env[name] = os.environ[name]

    def run(*args):
        return subprocess.run(
            args,
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=110,
        )

    tests = root / "tests"
    (tests / "local_extra_notes.py").write_text(API)
    phone = tests / "local_late.js"
    phone.write_text((tests / "test_practice_qr_login_client.js").read_text() + "\n" + PHONE + "\n")
    browser_fixture(root / REVIEW)
    api = run(
        sys.executable,
        "-B",
        "docs/reviews/practice-web-batch1-20261126/run_tests.py",
        "tests.local_extra_notes.Additional.test_cambridge",
        "tests.local_extra_notes.Additional.test_free_does_not_mark_assigned",
    )
    client = run("node", "--test", "tests/local_late.js")
    for line in (api.stdout + "\n" + client.stdout).splitlines():
        if line.startswith(
            ("PAPER ", "UNCHANGED ", "FREE ", "PRIVATE_CONFIG_OK", "FAIL: test_", "ERROR: test_")
        ):
            print(line[:150])
        if "EXPIRY_ORDER " in line:
            print(line[line.index("EXPIRY_ORDER ") :][:120])
    if "PRIVATE_CONFIG_OK:" not in api.stdout or "EXPIRY_ORDER " not in client.stdout:
        raise RuntimeError("Isolated API or client fixture did not finish")
    run_web = run(sys.executable, "-B", REVIEW + "/free_local.py")
    if run_web.returncode or "W4_BROWSER_OK:" not in run_web.stdout:
        raise RuntimeError("Browser check incomplete. Verify Playwright, Chromium and fixtures")
    data = json.JSONDecoder().raw_decode(run_web.stdout[run_web.stdout.index("{") :])[0]
    failed = browser_failures(data) or bool(api.returncode or client.returncode)
    return int(failed)


def browser_failures(data):
    """Check each scenario even when the API or a previous browser check failed."""

    def report(label, values, **expected):
        print(label, " ".join(f"{key} {values[key]}" for key in expected))
        return any(values[key] is not wanted for key, wanted in expected.items())

    failed = False
    for key in ("assigned", "unassigned"):
        result = data[key]
        print(key, {k: v for k, v in result.items() if type(v) is bool})
        if not result["free_task_request"] or not result["synced"]:
            raise RuntimeError("Expected a synced free-practice control submission")
        failed |= (
            result["committed_to_teacher_task"]
            or not result.get("restored_new")
            or result.get("restored_old", False)
        )
    for key in ("room", "student"):
        expected = {"preserved": True, "controls": True, "isolated": True}
        if key == "student":
            expected["own_restored"] = True
        failed |= report(f"LEGACY {key}", data[key], **expected)
    failed |= report(
        "CLASSROOM",
        data["classroom"],
        notice=True,
        false_success=False,
        stored=False,
        restored=False,
    )
    failed |= report(
        "RESTART",
        data["restart"],
        neutral=True,
        blamed_phone=False,
        refused=True,
        refreshed=True,
        phone_cancel=True,
    )
    return failed


def main(ref):
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], text=True
    ).strip()
    print("Checking", sha[:10])
    with tempfile.TemporaryDirectory(prefix="w42-recheck-") as tmp:
        root = Path(tmp) / "archive"
        root.mkdir()
        with subprocess.Popen(["git", "archive", sha], stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar", "-xf", "-", "-C", str(root)], stdin=archive.stdout, check=True)
            if archive.wait():
                raise RuntimeError("archive failed")
        if (root / ".env").exists() or (root / "app.db").exists():
            raise RuntimeError("Local config or data unexpectedly packaged")
        return check(root, Path(tmp))


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "be92800"))
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("INCOMPLETE:", detail, file=sys.stderr)
        raise SystemExit(2) from None
