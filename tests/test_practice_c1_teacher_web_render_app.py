"""W6 D1-0 C1: the teacher web page's attempt history, rendered in a real browser.

The app is served on 127.0.0.1 (temporary SQLite, synthetic accounts) and the real task page
is opened in Chromium (Playwright, driven by tests/practice_c1_teacher_render.cjs) with a
teacher session. For every case of tests/test_practice_c1_legacy_contract_app.py, with the W5
pilot flags off and on, the test clicks the real "查看学习轨迹" button and checks what the
modal shows: "错 N 题" counts answered-wrong marks only, "未答 M 题" the unanswered ones, and
every question that did not score in full appears exactly once, in question order, unanswered
ones marked "未答 ·" with 未作答 as the answer. The expected values come from the answer key
and the submitted answers (the contract test's oracle), not from the code under test.

Needs node with the playwright module. Without it the test is skipped, unless
PRACTICE_REQUIRE_BROWSER=1 (run_d0.sh and CI), where a missing browser is an error.
Set PRACTICE_RENDER_SHOTS=<dir> to keep a screenshot of every modal.
"""

from __future__ import annotations

import json
import os
import shutil
import socketserver
import subprocess
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

import tests.test_practice_c1_legacy_contract_app as contract

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "practice_c1_teacher_render.cjs"


def browser_node():
    """(node path, reason) - node only when it can load playwright."""
    node = os.environ.get("PRACTICE_NODE") or shutil.which("node")
    if not node:
        return None, "node not found"
    probe = subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True, text=True, timeout=60
    )
    if probe.returncode:
        return None, "the playwright module is not available to node"
    return node, ""


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):  # keep the unittest output readable
        pass


class _LoopbackServer(socketserver.ThreadingMixIn, WSGIServer):
    """Threaded WSGI server bound to the numeric loopback address only.

    run_tests.py forbids outbound connects and name lookups (and asserts none happened);
    binding to ("127.0.0.1", 0) needs neither, unlike werkzeug.make_server, which resolves
    the host, or HTTPServer.server_bind, which looks up the host name.
    """

    daemon_threads = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]
        self.setup_environ()


def display(value, empty="未作答"):
    """tasks.html formatAttemptHistoryAnswer for the string values the grader stores."""
    return empty if value in (None, "") else str(value)


def expected_modal(case):
    kind, rounds = contract.CASES[case]
    entries = []
    for number, answers in enumerate(rounds, 1):
        a = contract.attempt_oracle(kind, answers)
        if a["answered_wrong"] > 0:
            wrong = f"错 {a['answered_wrong']} 题"
        elif a["correct"] == a["total"]:
            wrong = "全部答对"
        else:
            wrong = "没有错答"
        cards = [
            {
                "question": ("未答 · " if r["state"] == "blank" else "") + r["label"],
                "points": f"{r['awarded']} / {r['marks']} 分",
                "student": "未作答" if r["state"] == "blank" else display(r["value"]),
                "correct": display(r["key"], "暂无参考答案"),
                "visible": True,
            }
            for r in a["not_correct"]
        ]
        entries.append(
            {
                "title_prefix": f"第 {number} 次",
                "score_prefix": f"{a['correct']}/{a['total']} · ",
                "wrong": wrong,
                "wrongHighlighted": a["answered_wrong"] > 0,
                "blanks": f"未答 {a['blank']} 题" if a["blank"] else None,
                "none": None if cards else "本次没有错题",
                "cards": cards,
            }
        )
    return entries


class C1TeacherWebRenderTest(contract.C1Fixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        node, reason = browser_node()
        if not node:
            if os.environ.get("PRACTICE_REQUIRE_BROWSER") == "1":
                raise RuntimeError(f"PRACTICE_REQUIRE_BROWSER=1 but {reason}")
            raise unittest.SkipTest(reason)
        cls.node = node
        cls.server = _LoopbackServer(("127.0.0.1", 0), _QuietHandler)
        cls.server.set_app(cls.app)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=10)
        cls.server.server_close()
        super().tearDownClass()

    def teacher_cookie(self):
        serializer = self.app.session_interface.get_signing_serializer(self.app)
        value = serializer.dumps({"_user_id": str(self.teacher_id), "_fresh": True})
        return {"name": self.app.config.get("SESSION_COOKIE_NAME") or "session", "value": value}

    def render(self, state):
        """Submit every case, then open each task's history on the real page."""
        with self.flags(state):
            tasks = {case: self.submit_case(case) for case in contract.CASES}
            # A saved result is sufficient evidence even without a note or a photo.
            with self.app.app_context():
                from models import Task, db

                db.session.get(Task, tasks["all_wrong"]).student_note = ""
                db.session.get(Task, tasks["mixed"]).evidence_photos = json.dumps(
                    [self.base + "/static/brand/practice-180.png"]
                )
                db.session.commit()
            shots = os.environ.get("PRACTICE_RENDER_SHOTS")
            if shots:
                shots = str(Path(shots) / state)
                Path(shots).mkdir(parents=True, exist_ok=True)
            query = urlencode(
                {"student_name": self.student_name, "page_size": 50, "period": "week"}
            )
            payload = {
                "base": self.base,
                "path": f"/tasks?{query}",
                "cookie": self.teacher_cookie(),
                "tasks": list(tasks.values()),
                "shots": shots,
            }
            done = subprocess.run(
                [self.node, str(SCRIPT)],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=300,
                cwd=str(ROOT),
            )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        line = next((x for x in done.stdout.splitlines() if x.startswith("C1_RENDER ")), None)
        self.assertIsNotNone(line, done.stdout[-2000:])
        out = json.loads(line[len("C1_RENDER ") :])
        if shots:  # name the screenshots by case, not by task id
            for case, task_id in tasks.items():
                shot = Path(shots) / f"task-{task_id}.png"
                if shot.exists():
                    shot.replace(Path(shots) / f"{case}.png")
        return tasks, out

    def check_state(self, state):
        tasks, out = self.render(state)
        self.assertEqual((out["status"], out["url"]), (200, "/tasks"), "the real task page opened")
        self.assertEqual(out["problems"], [], "no script error and no failed request on the page")
        # The page links CDN assets (as on main); the browser aborts every non-loopback request
        # and the driver lists the hosts, so nothing leaves the machine.
        self.external_hosts = out["externalHosts"]
        for case, task_id in tasks.items():
            with self.subTest(case=case, state=state):
                seen = out["tasks"][str(task_id)]
                self.assertNotIn("missingButton", seen, "the 查看学习轨迹 button is on the page")
                self.assertNotIn(
                    "hiddenButton", seen, "the inspector offers 查看学习轨迹 for the selected row"
                )
                self.assertNotIn(
                    "wrongRowSelected", seen, "the clicked row is the one the inspector shows"
                )
                self.assertTrue(seen["modalVisible"])
                self.assertNotIn("等待学生提交", seen["evidence"])
                if case == "all_wrong":
                    self.assertIn("学生已提交", seen["evidence"])
                elif case == "mixed":
                    self.assertIn("1 张图片", seen["evidence"])
                else:
                    self.assertIn("自动判分", seen["evidence"])
                self.assertIsNone(seen["state"], "history loaded, no error message")
                want = expected_modal(case)
                self.assertEqual(len(seen["entries"]), len(want))
                for got, exp in zip(seen["entries"], want, strict=True):
                    self.assertTrue(got["title"].startswith(exp["title_prefix"]), got["title"])
                    self.assertTrue(got["score"].startswith(exp["score_prefix"]), got["score"])
                    shown = {
                        k: got[k] for k in ("wrong", "wrongHighlighted", "blanks", "none", "cards")
                    }
                    self.assertEqual(shown, {k: exp[k] for k in shown})
                    # No question twice (the old page concatenated wrong_details and blank_details).
                    labels = [card["question"].replace("未答 · ", "") for card in got["cards"]]
                    self.assertEqual(len(labels), len(set(labels)))

    def test_w5_off(self):
        self.check_state("w5_off")

    def test_w5_on(self):
        self.check_state("w5_on")


class ExpectedModalTest(unittest.TestCase):
    """The expected modal for the cases the D0.1 acceptance list names (no browser needed)."""

    def test_named_cases(self):
        blank = expected_modal("all_blank")[0]
        self.assertEqual(
            (blank["wrong"], blank["blanks"], len(blank["cards"])), ("没有错答", "未答 13 题", 13)
        )
        mixed = expected_modal("mixed")[0]
        self.assertEqual(
            (mixed["wrong"], mixed["blanks"], len(mixed["cards"])), ("错 4 题", "未答 4 题", 8)
        )
        self.assertEqual(expected_modal("all_correct")[0]["none"], "本次没有错题")
        self.assertEqual(expected_modal("all_correct")[0]["wrong"], "全部答对")
        partial = expected_modal("listening_partial")[0]
        self.assertEqual(partial["cards"][0], {
            "question": "Q11、Q12", "points": "1 / 2 分", "student": "A", "correct": "A,C", "visible": True,
        })  # fmt: skip
        typed = expected_modal("typed_placeholder_is_answered")[0]
        self.assertEqual(typed["cards"][0]["question"], "Q15")  # answered: no 未答 prefix
        self.assertEqual(typed["cards"][0]["student"], contract.PLACEHOLDER)


if __name__ == "__main__":
    unittest.main()
