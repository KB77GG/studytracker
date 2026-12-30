"""Developer-only grading tests. A new, disposable HTTPS session, no Electron."""

import http.client
import json
import os
import re
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import chdir, closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(sys.executable).parents[2]
if Path(sys.prefix) != ROOT / "python" or not (ROOT / "manifest.json").is_file():
    raise SystemExit("请使用已校验目录的 python/bin/python3.12 -IB 运行交卷回归。")
sys.path.insert(0, str(ROOT / "desktop/lab"))

import guard
import prepare
from probe import ENTRY


class Submissions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old = os.umask(0o077)
        cls.addClassCleanup(os.umask, old)
        folder = cls.enterClassContext(tempfile.TemporaryDirectory(dir="/private/tmp"))
        cls.enterClassContext(chdir(ROOT))
        cls.enterClassContext(
            patch.dict(
                os.environ,
                dict(PATH="/usr/bin:/bin", HOME=folder, TMPDIR=folder, LC_ALL="en_US.UTF-8"),
                clear=True,
            )
        )
        run = guard.Run(Path(folder), "--check")
        run.tick = lambda delay=0: time.sleep(delay)
        cls.addClassCleanup(run.close)
        run.prepare_service(prepare.preflight())
        cls.run_lab = run
        cls.service, cls.probe = run.service, run.probe
        cls.probe.login(cls.service.data)
        cls.owner = json.loads(cls.probe.request("/api/practice/identity"))["owner_key"]

    @classmethod
    def tearDownClass(cls):
        cls.probe.request(ENTRY + "logout", status=302)
        cls.run_lab.close()
        cls.service.audit()

    def request(self, path, body=None, auth=None):
        probe = self.probe
        headers = {
            "X-StudyTracker-Client": f"desktop/{probe.version}",
            "Origin": self.service.origin,
            "Content-Type": "application/json",
            "Cookie": "; ".join(
                f"{m.key}={m.coded_value}" for m in probe.cookies.values() if m.value
            ),
            **(auth or {}),
        }
        with closing(
            http.client.HTTPSConnection(prepare.HOST, probe.port, context=probe.context, timeout=6)
        ) as conn:
            conn.connect()
            self.assertTrue(conn.sock.getpeercert(binary_form=True) == probe.leaf)
            if body is None:
                conn.request("GET", path, headers=headers)
            else:
                conn.request("POST", path, json.dumps(body), headers)
            reply = conn.getresponse()
            self.assertEqual(reply.status, 200, path)
            self.assertEqual(reply.getheader("X-StudyTracker-Desktop"), "1")
            for cookie in reply.headers.get_all("Set-Cookie", []):
                probe.cookies.load(cookie)
            data = json.loads(reply.read())
            self.assertTrue(data["ok"])
            return data

    def task(self, kind):
        groups = json.loads(self.probe.request("/api/practice/tasks"))["groups"]
        return next(
            item for group in groups.values() for item in group if item.get("desktop_" + kind)
        )

    def count(self, sql, task):
        with closing(sqlite3.connect(f"file:{self.service.db}?mode=ro", uri=True)) as con:
            self.assertEqual(con.execute(sql, (task,)).fetchone(), (1,))

    def grade(self, kind, answers, score, wrong):
        task = self.task(kind)
        details = task["desktop_" + kind]
        path = f"{ENTRY}{kind}/{task['id']}/{details['material']}/{details['scope']}"
        self.assertIn(b'"read_only": false', self.probe.request(path))
        field = "section" if kind == "listening" else "passage"
        body = dict(
            task_id=task["id"],
            material_version=details["version"],
            owner_key=self.owner,
            round_id=secrets.token_hex(10),
            duration_seconds=26,
            answers=answers,
            redo=False,
        )
        body[field + "_number"] = details["scope"]
        result = self.request(path + "/submit", body)
        self.assertEqual((result["result"]["correct"], result["result"]["total"]), score)
        self.assertEqual(list(map(int, result["result"]["wrong_numbers"])), [wrong])
        self.assertEqual([p[field] for p in result["review"][field + "s"]], [2])
        self.assertIn(b'"read_only": true', self.probe.request(path))
        receipt = self.request(path + "/submission?round_id=" + body["round_id"])
        self.assertEqual(receipt["attempt_id"], result["attempt_id"])
        self.assertEqual(receipt["review"], result["review"])
        scorecard = self.task(kind)["desktop_" + kind]
        self.assertEqual((scorecard["correct"], scorecard["total"]), score)
        self.count("SELECT count(*) FROM practice_submission_attempt WHERE task_id=?", task["id"])

    def test_listening_grades_and_reopens_synthetic_section(self):
        self.grade("listening", {"q11": "Monday", "q12": "river", "q13,q14": "A,C"}, (3, 4), 12)

    def test_reading_grades_and_reopens_synthetic_passage(self):
        self.grade("reading", {"q3": "April", "q4": "silver"}, (1, 2), 4)

    def test_words_settle_and_reopen_score(self):
        task = self.task("words")
        path = f"{ENTRY}words/tasks/{task['id']}"

        def boot():
            page = self.probe.request(path)
            data = json.loads(re.search(rb'<script id="pv-boot"[^>]*>(.*?)</script>', page)[1])
            return {"X-CSRF-Token": data["csrf_token"], "X-Practice-Identity": data["identity_key"]}

        auth = boot()

        def send(op, **body):
            return self.request(path + "/" + op, body, auth)

        flow = send("sync")["flow"]
        for word in flow["familiarity"]:
            flow = send("familiarity", queue_token=flow["queue_token"], word_id=word["word_id"])[
                "flow"
            ]
        answers = {"月球的": "lunar", "晴朗的": "sunny", "lunar": "月球的", "sunny": "晴朗的"}
        for _ in range(2):
            item = flow["current_question"]
            prompt = item["question"]["prompt"]
            fields = (
                "question_id word_id sense_id dimension learning_question_id queue_item_id retry"
            )
            feedback = send(
                "answers",
                **{k: item[k] for k in fields.split()},
                answer=answers[prompt.get("word") or prompt["meaning"]],
                response_kind="answer",
                queue_token=flow["queue_token"],
                attempt_id=secrets.token_hex(10),
            )["feedback"]
            self.assertTrue(feedback["is_correct"])
            flow = send("sync")["flow"]
        self.assertTrue(flow["completed"])
        receipt = send("settle", queue_token=flow["queue_token"], duration_seconds=21)["settlement"]
        self.assertEqual(self.request(path + "/state", auth=boot())["settlement"], receipt)
        self.assertEqual(self.task("words")["desktop_word_score"], dict(correct=2, total=2))
        self.count("SELECT count(*) FROM vocabulary_task_settlement WHERE task_id=?", task["id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
