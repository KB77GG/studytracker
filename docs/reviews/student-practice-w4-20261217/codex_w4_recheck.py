"""Run from a trusted StudyTracker checkout with the project venv, Node/Playwright,
Chromium or Google Chrome and ffmpeg. Pass a trusted local revision. All mutations are made
in a disposable git archive, never in the checkout. Never print raw server logs.

The checks exercise product behaviour using the original branch's private SQLite
runner, synthetic students, local media and simulated mini-program transport.
Exit 1 at the reviewed revision is expected. A failed harness is not a pass.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REVIEW = "docs/reviews/student-practice-w4-20261217"
PYTHON_CASES = '''"""Use only with private-config run_tests.py on a disposable export."""
import secrets
from tests import test_practice_qr_login_app as login, test_staff_task_preview_app as preview
from models import db, Task, User

class LoginChecks(login.PracticeQrLoginTest):
    def test_switch(self):
        client, ticket, _, _ = self.ready()
        password = secrets.token_urlsafe(20)
        with self.app.app_context():
            second = db.session.get(User, self.b)
            name = second.username
            second.set_password(password)
            db.session.commit()
        self.assertEqual(client.post('/login', data=dict(username=name,password=password)).status_code,302)
        self.assertEqual(self.signed_in(client),str(self.b))
        self.assertEqual(client.get('/logout').status_code,302)
        self.assertIsNone(self.signed_in(client))
        status = self.status(client, ticket)
        result = self.post(client,"/consume",dict(ticket=ticket))
        print('SWITCH',status.json.get('state'),result.status_code,'signed_as_first',self.signed_in(client)==str(self.a))
        self.assertIsNone(self.signed_in(client))

    def test_toggle(self):
        client, ticket, _, _ = self.ready()
        self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=False)
        with self.app.app_context():
            self.qr.ensure_schema(db.engine)
        off = self.status(client,ticket)
        self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=True)
        with self.app.app_context():
            self.qr.ensure_schema(db.engine)
        on = self.status(client,ticket)
        result = self.post(client,"/consume",dict(ticket=ticket))
        print("TOGGLE",off.json.get("state"),on.json.get("state"),result.status_code,'signed_after_toggle',self.signed_in(client)==str(self.a))
        self.assertIsNone(self.signed_in(client))

    def test_ack(self):
        client, ticket, code, phone = self.ready()
        self.assertEqual(self.post(client,"/consume",dict(ticket=ticket)).status_code,200)
        cancel = self.phone_post(phone,"cancel",code)
        print("CANCEL_AFTER_CONSUME",cancel.status_code,cancel.json.get('state'),self.signed_in(client)==str(self.a))
        self.assertNotEqual(cancel.json.get("state"),"cancelled")

class TeacherChecks(preview.StaffTaskPreviewTest):
    def test_detail(self):
        t = self.task_ids['intensive']
        detail = '/tasks/%s/listening' % t
        record = '/tasks/question-types/%s/result' % self.task_ids['question_type']
        with self.app.app_context():
            db.session.get(Task,t).listening_access_token = None
            db.session.commit()
        start = self.teacher.get('/tasks/%s/preview' % t)
        self.assertIn('href="'+detail+'"',start.get_data(as_text=True))
        next_page = self.teacher.get(detail)
        with self.app.app_context():
            issued = db.session.get(Task,t).listening_access_token
        other = self.client("other")
        denied = [other.get(url).status_code for url in ('/tasks/%s/preview' % t,detail,record)]
        print("DETAIL",start.status_code,next_page.status_code, "generated", bool(issued),
               "shown",bool(issued and issued in next_page.get_data(as_text=True)),
               "different_teacher",*denied)
        self.assertEqual([start.status_code, next_page.status_code], [200, 200])
        self.assertFalse(bool(issued), "opening staff detail must not create an answering credential")
        for status in denied:
            self.assertIn(status, (403,404))

    def test_materials(self):
        import json, re, shutil, pathlib, os
        f='jijing_10_test_22_part_3_1665'
        root=pathlib.Path(self.app.root_path)/'static/listening_jijing'
        file=root/'parts'/(f+'.json')
        data=json.loads(file.read_text())
        data['groups'][0]['table']['title']='SYNTHETIC_TABLE'
        bank=data['groups'][1]['collect_options']['list']
        for i,x in enumerate(bank):
            x['content']='SYNTHETIC_OPTION_'+str(i)
            x['title']='SYNTHETIC_TITLE_'+str(i)
        data['audio']['local_path']='audio/synthetic_qa.mp3'
        file.write_text(json.dumps(data))
        audio=root/'audio/synthetic_qa.mp3'
        audio.parent.mkdir(exist_ok=True)
        shutil.copyfile(os.environ['PRACTICE_AUDIO_DIR']+'/ielts10_test1_s1.mp3',audio)
        t=self.task_ids['jijing']
        with self.app.app_context():
            db.session.get(Task,t).listening_exercise_id=f
            db.session.commit()
        page=self.teacher.get('/tasks/%s/preview' % t)
        body=page.get_data(as_text=True)
        src=re.search(r'<audio [^>]*src="([^"]+)"',body).group(1)
        self.assertEqual(src,'/static/listening_jijing/audio/synthetic_qa.mp3')
        fetched=self.teacher.get(src,headers={'Range':'bytes=0-99'})
        anonymous = self.client().get(src).status_code
        print("CONTENT",page.status_code,'table', 'SYNTHETIC_TABLE' in body,'options',body.count('SYNTHETIC_OPTION_'),'of',len(bank),'audio',fetched.status_code,len(fetched.data),'anon',anonymous)
        self.assertEqual((page.status_code, fetched.status_code, len(fetched.data), anonymous), (200, 206, 100, 403))
        self.assertEqual(len(bank),5)
        self.assertTrue('SYNTHETIC_TABLE' in body)
        self.assertEqual(body.count('SYNTHETIC_OPTION_'),len(bank))'''
PHONE_CASE = """test('cancel reports the outcome received from the server', async () => {
    reset()
    reply = () => ({ statusCode: 200, data: { ok: true, short_code: 'ABCD', account:'synthetic', expires_in:120 } })
    const page = makePage(confirmPage)
    page.onLoad()
    await settle()
    reply = () => 'offline'
    await page.confirm()
    assert.equal(page.data.phase,'confirm')
    reply = () => ({ statusCode: 200, data: { ok: true, state:'used' } })
    await page.cancel()
    console.log('CANCEL_CLIENT',page.data.phase, page.data.message.includes('不会登录'))
    page.onUnload()
    assert.notEqual(page.data.phase,'cancelled')
})"""
CASES = [
    "LoginChecks.test_switch",
    "LoginChecks.test_toggle",
    "LoginChecks.test_ack",
    "TeacherChecks.test_detail",
    "TeacherChecks.test_materials",
]


def build_draft_test(h):
    src = (h / "qr_e2e.py").read_text().replace('"qr_e2e.cjs"', '"draft_local.cjs"')
    src = src.replace(
        "        db.session.add(task)\n        db.session.commit()",
        """        db.session.add(task)
        extras={}
        for who, label in [('a','repeat'),('b','other')]:
            owner=StudentProfile.query.filter_by(user_id=people[who].id).one()
            item=Task(student_name=owner.full_name,category='听力',detail='合成',date=beijing_today().isoformat(),status='pending',listening_resource_type='jijing',listening_exercise_id=PART,listening_access_token=secrets.token_urlsafe(16),practice_student_id=owner.id,created_by=people['teacher'].id)
            db.session.add(item)
            db.session.flush()
            extras[label]=f"/listening/jijing/{PART}?task_id={item.id}&token=stale"
        db.session.commit()""",
    )
    src = src.replace('"task": task.id,', '"task": task.id, **extras,').replace(
        '"stale": data["stale"],',
        '"stale": data["stale"], "other": data["other"], "repeat": data["repeat"],',
    )
    compile(src, "draft_local.py", "exec")
    (h / "draft_local.py").write_text(src)
    src = (
        (h / "qr_e2e.cjs")
        .read_text()
        .replace(
            "await chromium.launch()",
            """await chromium.launch({
    channel: process.env.W4_BROWSER_CHANNEL || undefined,
    args: ["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
  })""",
        )
    )
    pos = src.index("(async () => {\n  boot =")
    src = (
        src[:pos]
        + """async function draftCheck() {
  const ctx=await context();
  const page=await ctx.newPage();
  const marker='SYNTHETIC-DRAFT-EXAMPLE';
  async function enter(which) {
    await page.goto(boot[which]);
    await page.locator('[data-current-task]').click({timeout:5500});
    await page.waitForURL(url=>url.pathname.startsWith('/listening/jijing/') && !url.search.includes('token=stale'));
    await page.waitForFunction(()=>!document.getElementById('submitBtn').disabled);
    const input=page.locator("input.answer-unit[data-kind=text]").first();
    await input.waitFor({timeout:5000});
    return input;
  }
  await login(ctx,'w4_a');
  let field=await enter('stale');
  await field.fill(marker);
  await field.blur();
  await sleep(400);
  await page.reload();
  await page.waitForFunction(()=>!document.getElementById('submitBtn').disabled);
  const persisted=await field.inputValue()===marker;
  const again=await enter('repeat');
  const sameUser=await again.inputValue()===marker;
  await page.goto('/logout');
  await login(ctx,'w4_b');
  await page.goto('/practice');
  await page.getByText('合成学生乙').first().waitFor({timeout:6000});
  field=await enter('other');
  const shared=await field.inputValue()===marker;
  result.persisted=persisted;
  result.same_user_second_task_loaded_first_draft=sameUser;
  result.second_user_different_task_loaded_first_draft=shared;
  await ctx.close();
}
"""
        + src[pos:]
    )
    src = (
        src[: src.index("    await teacherPreview();")]
        + """    await draftCheck();
    """
        + src[src.index("  } finally {\n    await browser.close();") :]
    )
    (h / "draft_local.cjs").write_text(src)


def check(root, scratch):
    env = dict(
        PATH=os.environ["PATH"],
        HOME=os.environ["HOME"],
        TMPDIR=str(scratch),
        LANG="en_US.UTF-8",
        TZ="Asia/Shanghai",
        NODE_PATH=os.environ.get("NODE_PATH") or str(Path.cwd() / "node_modules"),
        PRACTICE_AUDIO_DIR=str(scratch),
    )

    for key in ("PLAYWRIGHT_BROWSERS_PATH", "W4_BROWSER_CHANNEL"):
        if key in os.environ:
            env[key] = os.environ[key]

    def run(args):
        return subprocess.run(
            args,
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=90,
        )

    prefix = [sys.executable, "-B"]
    tone = run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=2",
            "-af",
            "volume=0.02",
            str(scratch / "ielts10_test1_s1.mp3"),
        ]
    )
    if tone.returncode:
        raise RuntimeError("Synthetic audio failed")
    (root / "tests/local_acceptance.py").write_text(PYTHON_CASES)
    with (root / "tests/test_practice_qr_login_client.js").open("a") as stream:
        stream.write("\n" + PHONE_CASE + "\n")
    build_draft_test(root / REVIEW)
    api = run(
        [
            *prefix,
            "docs/reviews/practice-web-batch1-20261126/run_tests.py",
            *["tests.local_acceptance." + c for c in CASES],
        ]
    )
    phone = run(["node", "--test", "tests/test_practice_qr_login_client.js"])
    for line in (api.stdout + "\n" + phone.stdout).splitlines():
        if line.startswith(
            (
                "SWITCH ",
                "TOGGLE ",
                "DETAIL ",
                "CONTENT ",
                "CANCEL_AFTER_CONSUME ",
                "CANCEL_CLIENT ",
                "PRIVATE_CONFIG_OK",
                "Ran ",
                "FAILED (",
                "FAIL: test_",
                "ERROR: test_",
                "ℹ pass ",
                "ℹ fail ",
            )
        ):
            print(line[:140])
    if "PRIVATE_CONFIG_OK:" not in api.stdout or "CANCEL_CLIENT" not in phone.stdout:
        raise RuntimeError("Private runner or mocked phone did not finish")
    browser = run([*prefix, REVIEW + "/draft_local.py"])
    if browser.returncode or "W4_BROWSER_OK:" not in browser.stdout:
        raise RuntimeError(
            "Browser check incomplete. Verify NODE_PATH, Playwright Chromium or "
            "W4_BROWSER_CHANNEL=chrome, and review any fixture changes."
        )
    result = json.JSONDecoder().raw_decode(browser.stdout[browser.stdout.index("{") :])[0]
    if result.get("persisted") is not True:
        raise RuntimeError("The same assignment failed to restore its draft after reload")
    shared = bool(result["second_user_different_task_loaded_first_draft"])
    reused = bool(result["same_user_second_task_loaded_first_draft"])
    print("DRAFT shared with another student:", shared, "reused for another task:", reused)
    return int(bool(api.returncode or phone.returncode or shared or reused))


def main(ref):
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], text=True
    ).strip()
    print("Checking", sha[:10])
    with tempfile.TemporaryDirectory(prefix="practice-w4-review-") as tmp:
        scratch = Path(tmp)
        root = scratch / "archive"
        root.mkdir()
        with subprocess.Popen(["git", "archive", sha], stdout=subprocess.PIPE) as archive:
            subprocess.run(
                ["tar", "-xf", "-", "-C", tmp + "/archive"], stdin=archive.stdout, check=True
            )
            if archive.wait():
                raise RuntimeError("archive failed")
        if (root / ".env").exists() or (root / "app.db").exists():
            raise RuntimeError("Archive has local configuration or database")
        return check(root, scratch)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "bcbe5e1"))
