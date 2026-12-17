"""Compare teacher actions and a stale student link using the private SQLite runner.

Run with the repository venv from the root of this checkout. With no arguments
the three reviewed revisions are compared. Pass a trusted local commit to check
a new revision. The output reports observations, including expected denials.
The checks require functional controls and never accept a stale token.
"""

import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urlsplit


def compare(ref):
    git = ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"]
    commit = subprocess.check_output(git, text=True).strip()
    print("Comparing", commit[:10], flush=True)
    with tempfile.TemporaryDirectory(prefix="review-links-") as tmp:
        root = Path(tmp)
        with subprocess.Popen(["git", "archive", commit], stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar", "-xf", "-", "-C", tmp], stdin=archive.stdout, check=True)
            if archive.wait():
                raise RuntimeError("git archive failed")
        runner = root / "docs/reviews/practice-web-batch1-20261126/run_tests.py"
        shutil.copyfile(__file__, root / "tests/check_local_links.py")
        env = dict(
            PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, TZ="Asia/Shanghai", LANG="en_US.UTF-8"
        )
        run = subprocess.run(
            [sys.executable, "-B", str(runner), "tests.check_local_links"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
        )
        # Only print the synthetic status report, never raw app logs or URLs.
        for line in run.stdout.splitlines():
            if line.startswith(("STAFF ", "STUDENT ", "PRIVATE_CONFIG_OK:")):
                print(line)
        if run.returncode or "PRIVATE_CONFIG_OK:" not in run.stdout:
            raise RuntimeError(f"Control case or isolated runner failed for {commit[:10]}")


if __name__ == "__main__":
    for revision in sys.argv[1:] or ["675e9426", "0e16007e", "c62bf01"]:
        compare(revision)
    raise SystemExit(0)


class Compatibility(unittest.TestCase):
    def setUp(self):
        from models import StudentProfile, Task, User, db
        from services.task_date_gate import beijing_today

        self.app = app = sys.modules["app"].app
        self.part = part = "jijing_10_test_22_part_1_1663"
        password = secrets.token_urlsafe(16)
        with app.app_context():
            self.assertTrue(app.testing)
            self.assertEqual(db.engine.url.drivername, "sqlite")
            self.assertTrue(
                Path(db.engine.url.database).parent.name.startswith("practice-batch1-tests-")
            )
            teacher = User(
                username="qa_teacher",
                role=User.ROLE_TEACHER,
                password_hash="unused",
                is_active=True,
            )
            student = User(username="qa_student", role=User.ROLE_STUDENT, is_active=True)
            student.set_password(password)
            db.session.add_all([teacher, student])
            db.session.flush()
            owner = StudentProfile(full_name="合成验收", user_id=student.id)
            db.session.add(owner)
            db.session.flush()
            tasks = []
            for details in [
                dict(listening_resource_type="jijing", listening_exercise_id=part),
                dict(listening_resource_type="intensive", listening_exercise_id="ielts10_test1_s1"),
            ]:
                task = Task(
                    date=beijing_today().isoformat(),
                    category="听力",
                    detail="sample",
                    student_name=owner.full_name,
                    created_by=teacher.id,
                    status="pending",
                    listening_access_token=secrets.token_urlsafe(16),
                    **details,
                )
                if hasattr(Task, "practice_student_id"):
                    task.practice_student_id = owner.id
                db.session.add(task)
                tasks.append(task)
            db.session.commit()
            self.tid, self.uid, self.active = (
                tasks[0].id,
                teacher.id,
                tasks[0].listening_access_token,
            )
            self.password = password

    def test_follow_links(self):
        self.teacher_actions()
        self.student_links()

    def teacher_actions(self):
        from services.task_date_gate import beijing_today

        staff = self.app.test_client()
        with staff.session_transaction() as session:
            session["_user_id"] = str(self.uid)
            session["_fresh"] = True
        selection = dict(
            student_names=["合成验收"],
            subject="reading",
            standard_type="judgment",
            scope="all",
            count=1,
            pace="training",
            planned_minutes=12,
            due_date=beijing_today().isoformat(),
        )
        api = "/api/question-type-practice/"
        preview = staff.post(api + "preview", json=selection)
        self.assertEqual(preview.status_code, 200)
        selection["group_ids"] = [row["question_group_id"] for row in preview.get_json()["groups"]]
        assign = staff.post(api + "assign", json=selection)
        self.assertEqual(assign.status_code, 200)
        page = staff.get("/tasks")
        self.assertEqual(page.status_code, 200)
        links = re.findall(
            r'<a [^>]*href="([^"]+)"[^>]*>(打开听力题目|精听明细|打开专项|专项记录)</a>',
            page.get_data(as_text=True),
        )
        actions = {label: staff.get(unescape(url)).status_code for url, label in links}
        print("STAFF", actions)
        self.assertEqual(set(actions), {"打开听力题目", "精听明细", "打开专项", "专项记录"})

    def student_links(self):
        part, tid = self.part, self.tid
        browser = self.app.test_client()
        query = dict(task_id=tid, token="stale")
        link = f"/listening/jijing/{part}?" + urlencode(query)
        start = browser.get(link)
        login_links = dict(
            re.findall(r'href="/(login|classroom)\?([^"]+)"', start.get_data(as_text=True))
        )
        login = browser.post(
            "/login?" + unescape(login_links.get("login", urlencode({"next": link}))),
            data={"username": "qa_student", "password": self.password},
        )
        self.assertEqual(login.status_code, 302)
        target = urlsplit(login.headers["Location"])
        returned = f"{target.path}?{target.query}" == link
        page = browser.get(link)
        base = f"/api/listening/jijing/{part}"
        check = browser.get(base + "/submission", query_string=query)
        submit = browser.post(
            base + "/submit", json={"answers": {}, "duration_seconds": 30, **query}
        )
        fresh = browser.get(base + "/submission", query_string=dict(task_id=tid, token=self.active))
        valid = browser.post(
            base + "/submit",
            json={"answers": {}, "duration_seconds": 30, "task_id": tid, "token": self.active},
        )
        print(
            "STUDENT before",
            start.status_code,
            "login_link",
            "login" in login_links,
            "back_to_stale",
            returned,
            "page",
            page.status_code,
            "read",
            check.status_code,
            (check.get_json(silent=True) or {}).get("error"),
            "submit",
            submit.status_code,
            (submit.get_json(silent=True) or {}).get("error"),
            "current",
            fresh.status_code,
            valid.status_code,
        )
        self.assertEqual([fresh.status_code, valid.status_code], [200, 200])
        self.assertEqual([check.status_code, submit.status_code], [403, 403])
