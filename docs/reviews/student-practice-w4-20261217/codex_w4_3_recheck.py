"""Six W4.3 regression checks, using only a disposable archive of a trusted commit.

Run from the repository root with project Python, Node and Playwright. The test
server accepts loopback traffic only. The phone is simulated and all accounts are
synthetic. Exit 0 for success, 1 for a regression, 2 for an incomplete run.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

H = Path("docs/reviews/student-practice-w4-20261217")
SUITE = "docs/reviews/practice-web-batch1-20261126/run_tests.py"
FLOW = r"""import json
import re
import secrets
from html import unescape
from urllib.parse import urlsplit
from tests import test_staff_task_preview_app as p
from tests import test_practice_qr_login_app as q
from models import db, Task, StudentProfile, PracticeSubmissionAttempt, ListeningTestSubmission
from services.task_date_gate import beijing_today


def record(name, **checks):
    print("W43_CASE", json.dumps([name, checks]))


class Flow(p.StaffTaskPreviewTest):
    def test_assigned_and_report(self):
        papers = {}
        guardian = secrets.token_urlsafe(16)
        with self.app.app_context():
            db.session.get(StudentProfile, self.profile_id).guardian_view_token = guardian
            for k in ("reading", "listening"):
                for scope in (None, 2):
                    marker = secrets.token_urlsafe(16)
                    rid = "ielts10_test1" + ("_reading" if k == "reading" else "")
                    fields = (
                        dict(
                            listening_resource_type="cambridge_test",
                            listening_exercise_id=rid,
                            listening_access_token=marker,
                            question_ids=json.dumps(dict(listening_section_number=scope))
                            if scope
                            else None,
                        )
                        if k == "listening"
                        else dict(
                            reading_test_id=rid,
                            reading_access_token=marker,
                            reading_passage_number=scope,
                        )
                    )
                    row = Task(
                        date=beijing_today().isoformat(),
                        category=k,
                        detail="test assignment",
                        student_name=self.student_name,
                        created_by=self.ids["teacher"],
                        status="pending",
                        practice_student_id=self.profile_id,
                        **fields,
                    )
                    db.session.add(row)
                    db.session.flush()
                    self.task_ids[k + str(scope)] = row.id
                    papers[row.id] = (k, scope, rid)
            db.session.commit()

        def report(label):
            # The existing web report must remain useful without student action links.
            before = self.state()
            response = self.client().get("/parent/report/" + guardian)
            html = unescape(response.get_data(as_text=True))
            with self.app.app_context():
                jobs = Task.query.filter_by(student_name=self.student_name).all()
                leaked = any(
                    value and value in html
                    for task in jobs
                    for value in (task.listening_access_token, task.reading_access_token)
                )
            urls = re.findall(r"href\s*=\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]", html, re.I)
            actions = sum(
                bool(
                    re.match(
                        r"^/(?:listening/|reading/test/|practice/question-types/task/)",
                        urlsplit(href).path,
                    )
                )
                for href in urls
            )
            record(
                "report_" + label,
                visible=response.status_code == 200
                and self.student_name in html
                and "学习周报" in html,
                no_credentials=not leaked,
                no_answer_links=actions == 0,
                unchanged=before == self.state(),
            )

        report("before")
        student = self.client("student")
        assignment_state = self.state()
        for tid, (kind, scope, rid) in papers.items():
            route = "/" + kind + "/test/" + rid
            field = "passage" if kind == "reading" else "section"
            params = {field: scope} if scope else {}
            page = student.get(route, query_string=params)
            body = dict(
                answers={"1": "QA ONLY"}, round_id=secrets.token_hex(12), duration_seconds=31
            )
            if scope:
                body[field + "_number"] = scope
            dest = "/api" + route + "/submit"
            res = student.post(dest, json=body)
            data = res.get_json(silent=True) or {}
            duplicate = student.post(dest, json=body)
            receipt = duplicate.get_json(silent=True) or {}
            new_id = (data.get("task") or {}).get("id")
            with self.app.app_context():
                job = db.session.get(Task, tid)
                own = db.session.get(Task, new_id) if new_id else None
                attempts = PracticeSubmissionAttempt.query.filter_by(task_id=new_id).all()
                record(
                    kind + ("_part" if scope else "_whole"),
                    submitted=page.status_code == 200
                    and res.status_code == 200
                    and data.get("synced") is True,
                    untouched=job.status == "pending"
                    and not job.actual_seconds
                    and PracticeSubmissionAttempt.query.filter_by(task_id=tid).count() == 0,
                    independent=bool(
                        own
                        and new_id not in papers
                        and own.homework_role == "self"
                        and own.practice_student_id == self.profile_id
                    ),
                    scope=len(attempts) == 1 and attempts[0].scope_number == scope,
                    deduplicated=duplicate.status_code == 200
                    and data.get("attempt_id") is not None
                    and receipt.get("attempt_id") == data["attempt_id"]
                    and len(attempts) == 1,
                )
        # Check first that no teacher assignment moved. Only now use valid student
        # task links, so disabling legitimate homework can never turn this green.
        unchanged = self.state() == assignment_state
        linked = []
        for tid, (kind, scope, rid) in papers.items():
            with self.app.app_context():
                task = db.session.get(Task, tid)
                credential = (
                    task.reading_access_token if kind == "reading" else task.listening_access_token
                )
            body = dict(
                task_id=tid,
                token=credential,
                round_id=secrets.token_hex(12),
                answers={"1": "ASSIGNED"},
                duration_seconds=42,
            )
            if scope:
                body["passage_number" if kind == "reading" else "section_number"] = scope
            reply = student.post("/api/" + kind + "/test/" + rid + "/submit", json=body)
            data = reply.get_json(silent=True) or {}
            with self.app.app_context():
                linked.append(
                    reply.status_code == 200
                    and data.get("synced") is True
                    and (data.get("task") or {}).get("id") == tid
                    and db.session.get(Task, tid).status == "done"
                )
        record("all_assignments", unchanged=unchanged, linked_ok=len(linked) == 4 and all(linked))
        report("after")


class Check(q.PracticeQrLoginTest):
    def test_repeat(self):
        client, ticket, code, phone = self.ready()
        signed = self.post(client, "/consume", {"ticket": ticket})
        again = self.phone_post(phone, "confirm", code)
        record(
            "consumed",
            signed_in=signed.status_code == 200 and self.signed_in(client) == str(self.a),
            used=again.status_code == 410
            and (again.get_json(silent=True) or {}).get("error") == "used",
        )


class History(p.StaffTaskPreviewTest):
    def test_repeat_free(self):
        student = self.client("student")
        tids = []

        def send(value, rnd, seconds):
            reply = student.post(
                "/api/listening/jijing/" + p.PART + "/submit",
                json={"answers": {"1": value}, "round_id": rnd, "duration_seconds": seconds},
            )
            data = reply.get_json(silent=True) or {}
            if reply.status_code != 200 or not data.get("synced"):
                return False
            tids.append(data["task"]["id"])
            return True

        def snapshots():
            # Adapter for the current append-only attempt model. Keep the answer, grade,
            # timing, stable identity and replay checks if the implementation uses another store.
            with self.app.app_context():
                rows = (
                    PracticeSubmissionAttempt.query.filter(
                        PracticeSubmissionAttempt.task_id.in_(tids)
                    )
                    .order_by(PracticeSubmissionAttempt.id)
                    .all()
                )
                return [
                    (
                        row.id,
                        (json.loads(row.answers_json or "{}") or {}).get("1"),
                        row.duration_seconds,
                        row.results_json,
                        row.submitted_at,
                        row.accuracy,
                    )
                    for row in rows
                ]

        rounds = [secrets.token_hex(12) for _ in range(3)]
        sent = send("one", rounds[0], 11)
        first = snapshots()
        sent &= send("two", rounds[1], 22)
        second = snapshots()
        sent &= send("two", rounds[1], 22)  # same submission delivered twice
        retried = snapshots()
        sent &= send("two", rounds[2], 33)  # same answers, intentionally new attempt
        final = snapshots()
        record(
            "history",
            submitted=sent,
            distinct=len(first) == 1 and len(second) == 2 and len(final) == 3,
            stable=bool(first) and first == second[:1] and second == final[:2],
            retry_once=len(second) == 2 and retried == second,
            answers=[r[1] for r in final] == ["one", "two", "two"],
            timing=[r[2] for r in final] == [11, 22, 33],
            graded=bool(final) and all(r[3] and r[4] and r[5] is not None for r in final),
        )
"""
PHONE = r"""test('lost confirmation response, desktop already signed in', async () => {
  const page = await confirmScreen();
  try {
    reply = () => 'offline';
    await page.confirm();
    const before = calls.request.length;
    if (page.data.phase === 'unknown') {
      reply = () => ({statusCode: 200, data: {ok: true, state: 'used'}});
      await page.retryCancel();
    } else {
      reply = () => ({statusCode: 410, data: {ok: false, error: 'used', message: '二维码已经用过'}});
      await page.confirm();
    }
    console.log('W43_RETRY', JSON.stringify({
      sent: calls.request.length > before, used: page.data.phase === 'used'
    }));
  } finally { page.onUnload(); }
});

test('gateway timeout when confirming', async () => {
  const page = await confirmScreen();
  try {
    reply = () => ({statusCode: 504, data: {}});
    await page.confirm();
    const uncertain = page.data.phase === 'unknown' && Boolean(page.code);
    reply = () => ({statusCode: 200, data: {ok: true, state: 'used'}});
    const before = calls.request.length;
    await page.retryCancel();
    console.log('W43_GATEWAY', JSON.stringify({
      uncertain, sent: calls.request.length > before, used: page.data.phase === 'used'
    }));
  } finally { page.onUnload(); }
})"""
DRAFT = r"""async function draftEdges() {
  const path = new URL(boot.stale, boot.origin).pathname;
  const answer = p => p.locator('input.answer-unit[data-kind=text]').first();
  const inStorage = (p, marker) => p.evaluate(value =>
    Object.values(localStorage).some(blob => blob.includes(value)), marker);
  async function open(p) {
    const load = p.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submission'));
    if (p.url().startsWith(boot.origin + path)) await p.reload();
    else await p.goto(path);
    const response = await load;
    assert.equal(response.status(), 200);
    await answer(p).waitFor();
    await sleep(650);
    return response.json();
  }
  async function fill(p, value) {
    await answer(p).fill(value);
    await answer(p).blur();
    await sleep(700);
    assert.equal(await answer(p).inputValue(), value);
  }
  async function submit(p, value) {
    await fill(p, value);
    const post = p.waitForResponse(r => new URL(r.url()).pathname.endsWith('/submit'));
    await p.locator('#submitBtn').click();
    const response = await post;
    assert.equal(response.status(), 200);
    const saved = await response.json();
    assert.ok(saved.synced);
    await p.locator('#resultBox').getByText(/已同步后台记录/).first().waitFor();
    return saved;
  }
  const b = await context();
  await login(b, 'w4_b');
  const p = await b.newPage();
  await open(p);
  await submit(p, 'initial');
  const redo = p.getByRole('button', {name: /重新练习|再练一次|重新作答|开始重练/}).first();
  if (await redo.isVisible()) {
    await redo.click();
    await answer(p).waitFor();
    await sleep(650);
  }
  const editable = await answer(p).isEditable();
  if (editable) {
    await fill(p, 'followup');
    const saved = await inStorage(p, 'followup');
    const success = (await p.locator('[data-practice-save-status]').first().innerText()).includes('已保存');
    await open(p);
    result.continueHere = {editable, saved, success, restored: await answer(p).inputValue()==='followup',
                           previous: await answer(p).inputValue()==='initial'};
  } else result.continueHere = {editable};
  await b.close();

  const a = await context();
  await login(a, 'w4_a');
  const free = await a.newPage();
  await open(free);
  await fill(free, 'freeanswer');
  await open(free);
  const before = await answer(free).inputValue()==='freeanswer';
  assert.ok(before);
  const assignment = await a.newPage();
  await assignment.goto(boot.stale);
  await assignment.locator('[data-current-task]').click();
  await assignment.waitForURL(url => url.pathname === path && !url.search.includes('token=stale'));
  await assignment.waitForFunction(() => !document.querySelector('#taskCheckBanner').classList.contains('visible'));
  const submitted = await submit(assignment, 'homeanswer');
  assert.equal(submitted.task.id, boot.task);
  const data = await open(free);
  result.parallel = {before, stored: await inStorage(free,'freeanswer'),
    freeRestored: await answer(free).inputValue()==='freeanswer',
    showsHomework: await answer(free).inputValue()==='homeanswer',
    readsHomework: Boolean(data.task && data.task.id===boot.task)};
  await a.close();
}"""


def observe(root, work, browser):
    env = {
        k: os.environ[k]
        for k in ("PATH", "HOME", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH")
        if k in os.environ
    }
    env.setdefault("NODE_PATH", str(Path.cwd() / "node_modules"))
    env.update(LANG="en_US.UTF-8", TZ="Asia/Shanghai", TMPDIR=str(work))

    def run(*args):
        result = subprocess.run(
            args, cwd=root, env=env, text=True, capture_output=True, timeout=110
        )
        if result.returncode:
            raise RuntimeError("Fixture did not finish. Check dependencies and selectors.")
        return result.stdout

    tests = root / "tests"
    (tests / "local_edges.py").write_text(FLOW)
    out = run(
        sys.executable,
        "-B",
        SUITE,
        "tests.local_edges.Flow.test_assigned_and_report",
        "tests.local_edges.Check.test_repeat",
        "tests.local_edges.History.test_repeat_free",
    )
    if "PRIVATE_CONFIG_OK:" not in out:
        raise RuntimeError("Incomplete API fixture")
    values = {}
    for line in out.splitlines():
        if line.startswith("W43_CASE "):
            name, facts = json.loads(line[len("W43_CASE ") :])
            if name in values:
                raise RuntimeError("Duplicate fixture result")
            values[name] = facts
    (tests / "local_edges.js").write_text(
        (tests / "test_practice_qr_login_client.js").read_text() + "\n" + PHONE + "\n"
    )
    output = run("node", "--test", "tests/local_edges.js")
    for label in ("RETRY", "GATEWAY"):
        token = "W43_" + label + " "
        if output.count(token) != 1:
            raise RuntimeError("Incomplete phone fixture")
        values[label] = json.loads(output.split(token, 1)[1].splitlines()[0])

    h = root / H
    driver = (h / "qr_e2e.py").read_text().replace('"qr_e2e.cjs"', '"edges.cjs"')
    (h / "edges.py").write_text(driver)
    source = (h / "qr_e2e.cjs").read_text()
    pos = source.index("(async () => {\n  boot =")
    source = source[:pos] + DRAFT + "\n" + source[pos:]
    source = (
        source[: source.index("    await teacherPreview();")]
        + "    await draftEdges();\n"
        + source[source.index("  } finally {\n    await browser.close();") :]
    )
    launch = (
        "require('playwright').webkit.launch()"
        if browser == "webkit"
        else """chromium.launch({channel: process.env.W4_BROWSER_CHANNEL || undefined,
              args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']})"""
    )
    if browser == "chrome":
        env["W4_BROWSER_CHANNEL"] = "chrome"
    (h / "edges.cjs").write_text(source.replace("chromium.launch()", launch))
    out = run(sys.executable, "-B", str(H / "edges.py"))
    if "W4_BROWSER_OK:" not in out:
        raise RuntimeError("Missing browser completion")
    data = json.JSONDecoder().raw_decode(out[out.index("{") :])[0]
    saved = data["continueHere"]
    values["same_page"] = dict(
        editable=saved["editable"],
        resumed=saved.get("restored", False),
        no_old_answer=not saved.get("previous", True),
    )
    parallel = data["parallel"]
    values["parallel"] = dict(
        before=parallel["before"],
        resumed=parallel["freeRestored"],
        display_isolated=not parallel["showsHomework"],
        read_isolated=not parallel["readsHomework"],
    )
    return values


GROUPS = [
    ("REPORT", ("report_before", "report_after")),
    ("REDO", ("same_page",)),
    ("PARALLEL", ("parallel",)),
    ("QR", ("consumed", "RETRY", "GATEWAY")),
    (
        "CAMBRIDGE",
        ("reading_whole", "reading_part", "listening_whole", "listening_part", "all_assignments"),
    ),
    ("HISTORY", ("history",)),
]


def evaluate(values):
    failed = []
    for number, (name, keys) in enumerate(GROUPS, 1):
        errors = []
        for key in keys:
            facts = values[key]
            if not facts or any(type(v) is not bool for v in facts.values()):
                raise RuntimeError("Incomplete check")
            errors.extend(key + "." + prop for prop, passed in facts.items() if not passed)
        if errors:
            failed.append(number)
        print(f"{number} {name}", "FAIL" if errors else "PASS", ", ".join(errors))
    print(f"W43_COMPLETE {6 - len(failed)}/6 passed, {len(failed)}/6 failed")
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("--browser", choices=["chromium", "chrome", "webkit"], default="chromium")
    args = parser.parse_args()
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.commit + "^{commit}"], text=True
    ).strip()
    print("Checking", sha[:10], args.browser, flush=True)
    with tempfile.TemporaryDirectory(prefix="w43-recheck-") as tmp:
        work = Path(tmp)
        root = work / "archive"
        root.mkdir()
        with subprocess.Popen(["git", "archive", sha], stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar", "-xf", "-", "-C", str(root)], stdin=archive.stdout, check=True)
            if archive.wait() or (root / ".env").exists() or (root / "app.db").exists():
                raise RuntimeError("Archive refused")
        return evaluate(observe(root, work, args.browser))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("INCOMPLETE", detail, file=sys.stderr)
        raise SystemExit(2) from None
