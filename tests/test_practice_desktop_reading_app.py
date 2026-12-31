"""Private runner only. Synthetic assignments, an isolated static folder and temporary SQLite."""

import json
import re
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event

from tests.desktop_reading_fixture import TEST, paper
from tests.desktop_receipt_cases import ReceiptCases
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB, _DesktopCase


class DesktopReadingTest(ReceiptCases, _DesktopCase):
    kind = "reading"

    def setUp(self):
        super().setUp()
        from models import Task, db

        self.enterContext(patch.dict(self.app.config, self.config("desktop_only")))
        self.file = Path(self.app.static_folder) / "reading_tests" / (TEST + ".json")
        self.file.write_text(json.dumps(paper()))
        self.client = self.signed_in("desktop")
        self.task = self.tasks["desktop"]
        self.sibling = self.tasks["w5"]
        with self.app.app_context():
            self.engine = db.engine
            self.assertIn("practice-batch1-tests-", self.engine.url.database)
            primary = db.session.get(Task, self.task)
            sibling = db.session.get(Task, self.sibling)
            sibling.practice_student_id = primary.practice_student_id
            sibling.student_name = primary.student_name
            for item in [primary, sibling, db.session.get(Task, self.tasks["plain"])]:
                item.grading_mode = "reading_test"
                item.category = "雅思-阅读-整套"
                item.reading_test_id = TEST
                item.reading_passage_number = 2
            db.session.commit()
        self.addCleanup(self.clean_results)
        self.path = self.route(self.task)
        self.owner = self.read(self.client, "/api/practice/identity").json["owner_key"]
        self.page = self.read(self.client, self.path).get_data(as_text=True)
        self.version = re.search(r'"material_version":\s*"([a-f0-9]{64})"', self.page)[1]
        self.body = dict(
            task_id=self.task,
            passage_number=2,
            owner_key=self.owner,
            round_id=uuid4().hex,
            material_version=self.version,
            redo=False,
            answers={"q3": "April", "q4": "steel"},
            duration_seconds=26,
        )

    def clean_results(self):
        from models import (
            PracticeRound,
            PracticeSubmissionAttempt,
            ReadingTestSubmission,
            ScoreRecord,
            db,
        )

        with self.app.app_context():
            PracticeRound.query.filter(PracticeRound.student_id.in_(self.profile_ids)).delete()
            PracticeSubmissionAttempt.query.filter(
                PracticeSubmissionAttempt.task_id.in_(self.task_ids)
            ).delete()
            ReadingTestSubmission.query.filter(
                ReadingTestSubmission.task_id.in_(self.task_ids)
            ).delete()
            ScoreRecord.query.filter(ScoreRecord.student_id.in_(self.profile_ids)).delete()
            db.session.commit()

    @staticmethod
    def route(task):
        return f"/practice/desktop/reading/{task}/{TEST}/2"

    def change(self, **fields):
        from models import Task, db

        with self.app.app_context():
            task = db.session.get(Task, self.task)
            for key, value in fields.items():
                setattr(task, key, value)
            db.session.commit()

    @contextmanager
    def readonly(self):
        writes = []

        def record(conn, cursor, statement, *args):
            op = statement.lstrip().split()[0].upper()
            if op in {"UPDATE", "INSERT", "DELETE", "REPLACE"}:
                writes.append(op)

        event.listen(self.engine, "before_cursor_execute", record)
        try:
            yield
        finally:
            event.remove(self.engine, "before_cursor_execute", record)
        self.assertEqual(writes, [])

    def send(self, status=200, *, path=None, client=None, headers=DESKTOP_MARKERS, body=None):
        response = (client or self.client).post(
            (path or self.path) + "/submit",
            base_url=LAB,
            headers=headers,
            json=self.body if body is None else body,
        )
        self.assertEqual(response.status_code, status)
        self.assertTrue(response.cache_control.no_store)
        return response.json

    def summary(self):
        data = self.read(self.client, "/api/practice/tasks").json
        self.assertNotIn("token", json.dumps(data))
        self.assertNotIn("/reading/", json.dumps(data))
        return {row["id"]: row for group in data["groups"].values() for row in group}

    def reject(self, path=None, client=None, headers=DESKTOP_MARKERS, status=403):
        path, client = path or self.path, client or self.client
        for suffix in ["", "/submission"]:
            response = client.get(path + suffix, base_url=LAB, headers=headers)
            self.assertIn(response.status_code, [status] if suffix else [status, 302])
            self.assertTrue(response.cache_control.no_store)
            if response.status_code == 302:
                self.assertEqual(response.location, "/practice/desktop/")
            self.assertNotIn(b"station 2", response.data)
        self.send(status, path=path, client=client, headers=headers)

    def test_read_only_page_scoped_material_and_no_credentials(self):
        from models import Task, db

        with self.readonly():
            for _ in range(2):
                row = self.summary()[self.task]
                self.assertEqual(
                    row["desktop_reading"], dict(material=TEST, scope=2, version=self.version)
                )
                page = self.read(self.client, self.path)
                csp = page.headers["Content-Security-Policy"]
                self.assertIn("nonce-", csp)
                self.assertNotIn("unsafe-inline", csp)
                self.assertIn(b"station 2", page.data)
                for text in (
                    b"station 1",
                    b"station 3",
                    b"central_sentences",
                    b"Copper describes",
                    b"review_words.js",
                    b"selection-translate.js",
                    b"reading_access_token",
                    b"readingTaskToken",
                    b"/api/reading/test/",
                    b"PracticeScoring.gradeReadingTestAnswers",
                    b'href="/reading/',
                ):
                    self.assertNotIn(text, page.data)
                self.assertFalse(self.read(self.client, self.path + "/submission").json["received"])
            with self.app.app_context():
                self.assertFalse(db.session.get(Task, self.task).reading_access_token)

    def test_channel_eligibility_and_revocation(self):
        with self.readonly():
            self.reject(client=self.app.test_client(), status=401)
            for key in ("teacher", "w5", "both"):
                self.reject(client=self.signed_in(key))
            self.reject(headers={}, status=404)
            self.reject(headers={**DESKTOP_MARKERS, "Authorization": "not-a-login"})
            self.reject(headers={**DESKTOP_MARKERS, "X-Practice-Owner": "different"})
            with patch.dict(self.app.config, PRACTICE_DESKTOP_ENABLED=False):
                self.reject(status=404)
        self.send()
        with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS=""), self.readonly():
            self.reject()
        with self.readonly():
            self.reject(client=self.signed_in("both"))

    def test_wrong_subject_assignment_date_status_and_scope(self):
        from services.task_date_gate import beijing_today

        self.reject(self.route(self.tasks["plain"]))
        self.reject(self.path[:-1] + "3")
        self.reject(self.path.replace("test1", "test2"))
        for values in [
            dict(date=None),
            dict(date=(beijing_today() + timedelta(days=1)).isoformat()),
            dict(date=(beijing_today() - timedelta(days=7)).isoformat()),
            dict(status="submitted"),
            dict(status="done"),
            dict(status="cancelled"),
            dict(grading_mode="image"),
            dict(listening_exercise_id="other"),
            dict(reading_passage_number=None),
            dict(homework_role="self"),
            dict(student_submitted=True),
        ]:
            with self.subTest(keys=list(values)):
                self.change(**values)
                with self.readonly():
                    self.reject()
                    self.assertNotIn("desktop_reading", self.summary().get(self.task, {}))
                self.change(
                    date=beijing_today().isoformat(),
                    status="pending",
                    grading_mode="reading_test",
                    reading_passage_number=2,
                    listening_exercise_id=None,
                    homework_role=None,
                    student_submitted=False,
                )
        self.file.write_text(json.dumps(dict(paper(), source="idictation_reading_jijing")))
        self.reject()

    def test_earlier_teacher_phone_paper_needs_the_original_assignment_fields(self):
        from models import Task, db

        # Before the teacher form set the mode, these were saved as image tasks.
        with self.app.app_context():
            owner = db.session.get(Task, self.task).practice_student_id
            other = db.session.get(Task, self.tasks["plain"]).practice_student_id
        self.change(grading_mode="image", homework_role="teacher", reading_access_token="sample")
        with self.readonly():
            self.assertIn("desktop_reading", self.summary()[self.task])
            self.assertEqual(self.read(self.client, self.path).status_code, 200)
        for changes in (
            dict(reading_access_token=None),
            dict(homework_role="self"),
            dict(practice_student_id=other),
            dict(evidence_photos='["submitted.jpg"]'),
            dict(grading_mode="material"),
        ):
            with self.subTest(changes=changes):
                self.change(**changes)
                self.reject()
                self.change(
                    grading_mode="image",
                    homework_role="teacher",
                    reading_access_token="sample",
                    practice_student_id=owner,
                    evidence_photos=None,
                )
        self.send()

    def test_closed_methods_and_secondary_desk_parameters(self):
        with self.readonly():
            for suffix, method in (
                ("", "POST"),
                ("/submission", "POST"),
                ("/submit", "GET"),
                ("/submit", "PUT"),
                ("", "OPTIONS"),
            ):
                response = self.client.open(
                    self.path + suffix, base_url=LAB, method=method, headers=DESKTOP_MARKERS
                )
                self.assertIn(response.status_code, (404, 405))
            for path in (
                "tasks?task_id=1",
                "recent?limit=10",
                "history?limit=10&limit=10",
                "identity?owner_key=other",
                "history?limit=11",
            ):
                self.read(self.client, "/api/practice/" + path, 400)
            self.read(self.client, "/api/practice/history?limit=10")
            self.read(self.client, "/api/practice/save-word", 404)

    def test_completed_or_changed_task_cannot_be_reopened_after_reassignment(self):
        self.send()
        self.change(practice_student_id=self.profile_ids[-1])
        with self.readonly():
            self.reject()
            self.reject(client=self.signed_in("both"))
            self.assertNotIn(self.task, self.summary())

    def test_exact_parameters_no_free_or_forged_score(self):
        for fields in (
            dict(task_id=self.sibling),
            dict(passage_number=True),
            dict(passage_number=1),
            dict(answers={"q5": "April"}),
            dict(answers={"q3": 1}),
            dict(redo=True),
            dict(round_id=""),
            dict(owner_key="other"),
            dict(token="invalid"),
            dict(score=100),
            dict(accuracy=100),
            dict(history_attempt=1),
        ):
            self.send(400, body={**self.body, **fields})
        for field in self.body:
            self.send(400, body={k: v for k, v in self.body.items() if k != field})
        for query in (
            "?token=x",
            "?task_id=1",
            "?round_id=a&round_id=b",
            "?round_id=",
            "?round_id=%2f",
        ):
            self.read(self.client, self.path + query, 403)
            self.read(self.client, self.path + "/submission" + query, 400)
            self.assertEqual(
                self.client.post(
                    self.path + "/submit" + query,
                    base_url=LAB,
                    headers=DESKTOP_MARKERS,
                    json=self.body,
                ).status_code,
                400,
            )
        for route in (
            "/reading/test/" + TEST,
            "/api/reading/test/" + TEST + "/submission",
            "/reading/study/" + TEST,
        ):
            self.read(self.client, route, 404)
        self.assertEqual(
            self.client.post(
                "/api/reading/test/" + TEST + "/submit",
                base_url=LAB,
                headers=DESKTOP_MARKERS,
                json=self.body,
            ).status_code,
            404,
        )
        self.send(409, body=dict(self.body, material_version="0" * 64))
        self.assertFalse(self.read(self.client, self.path + "/submission").json["received"])

    def test_real_score_same_round_replay_sibling_no_leak_and_changed_material(self):
        from models import (
            PracticeRound,
            PracticeSubmissionAttempt,
            ReadingTestSubmission,
            ScoreRecord,
            Task,
            db,
        )

        data = self.send()
        self.assertEqual((data["result"]["correct"], data["result"]["total"]), (1, 2))
        self.assertEqual([int(i) for i in data["result"]["wrong_numbers"]], [4])
        self.assertEqual([p["passage"] for p in data["review"]["passages"]], [2])
        self.assertIn("central_sentences", json.dumps(data["review"]))
        receipt = "/submission?round_id=" + self.body["round_id"]
        with self.readonly():
            self.assertFalse(
                self.read(self.client, self.route(self.sibling) + receipt).json["received"]
            )
            self.assertTrue(self.send()["replayed"])
            self.assertEqual(
                self.send(body=dict(self.body, duration_seconds=30))["attempt_id"],
                data["attempt_id"],
            )
            self.assertEqual(
                self.send(409, body=dict(self.body, answers={}))["error"], "round_conflict"
            )
            self.assertEqual(
                self.send(409, body=dict(self.body, round_id=uuid4().hex))["error"], "stale_round"
            )
            for url in (self.path + receipt, self.path + "/submission"):
                self.assertEqual(self.read(self.client, url).json["attempt_id"], data["attempt_id"])
            self.assertIn(b'"read_only": true', self.read(self.client, self.path).data)
            self.assertEqual(
                self.summary()[self.task]["desktop_reading"],
                dict(material=TEST, scope=2, attempt=data["attempt_id"], correct=1, total=2),
            )
        second = self.send(
            path=self.route(self.sibling), body=dict(self.body, task_id=self.sibling, answers={})
        )
        self.assertNotEqual(data["attempt_id"], second["attempt_id"])
        with self.readonly():
            self.assertEqual(
                self.read(self.client, self.route(self.sibling) + receipt).json["attempt_id"],
                second["attempt_id"],
            )
            self.assertEqual(
                self.read(self.client, self.path + receipt).json["attempt_id"], data["attempt_id"]
            )
        with self.app.app_context():
            task = db.session.get(Task, self.task)
            self.assertFalse(task.reading_access_token)
            self.assertEqual((task.status, task.accuracy), ("done", 50))
            self.assertEqual(
                ReadingTestSubmission.query.filter_by(task_id=self.task).one().attempt_count, 1
            )
            attempt = PracticeSubmissionAttempt.query.filter_by(task_id=self.task).one()
            self.assertEqual(
                PracticeRound.query.filter_by(attempt_id=attempt.id).one().student_id,
                task.practice_student_id,
            )
            self.assertEqual(
                ScoreRecord.query.filter_by(student_id=task.practice_student_id).count(), 2
            )
        rows = self.summary()
        self.assertEqual(rows[self.sibling]["desktop_reading"]["attempt"], second["attempt_id"])
        self.assertNotIn("score_only", rows[self.sibling]["desktop_reading"])
        self.file.write_text(json.dumps(dict(paper(), title="A revised paper")))
        with self.readonly():
            for task in (self.task, self.sibling):
                self.assertIs(self.summary()[task]["desktop_reading"]["score_only"], True)
            changed = self.read(self.client, self.path + receipt).json
            self.assertEqual(changed["review_unavailable"], "material_changed")
            self.assertIsNone(changed["review"])

    def test_changed_material_sends_only_the_receipt(self):
        original = self.send()
        first = json.loads(self.file.read_text())
        revised = json.loads(self.file.read_text().replace("station 2", "REVISED ARTICLE"))
        self.assertNotEqual(first, revised)
        shorter = dict(first, passages=first["passages"][:1])
        for change in (revised, shorter, dict(first, id="ielts99_test1_reading"), None):
            if change is None:
                self.file.unlink()
            else:
                self.file.write_text(json.dumps(change))
            with self.readonly():
                page = self.read(self.client, self.path).get_data(as_text=True)
                self.assertIn("#" + str(original["attempt_id"]), page)
                self.assertIn("1 / 2", page)
                for hidden in ("REVISED ARTICLE", "passagePanel", "testData", "station", "q3"):
                    self.assertNotIn(hidden, page)
                self.assertIs(self.summary()[self.task]["desktop_reading"]["score_only"], True)
                data = self.read(self.client, self.path + "/submission").json
                self.assertEqual(data["attempt_id"], original["attempt_id"])
                self.assertEqual(data["review_unavailable"], "material_changed")
                self.assertIsNone(data["review"])
                self.assertNotIn("REVISED ARTICLE", json.dumps(data))
        # The open twin has no receipt to fall back on, so a missing paper stays closed.
        self.reject(self.route(self.sibling))
        self.file.write_text(json.dumps(first))
        self.assertIn("station 2", self.read(self.client, self.path).get_data(as_text=True))

    def test_web_keeps_credential_requirement_and_identical_scoring(self):
        web = self.signed_in("desktop", base="http://localhost")
        self.assertEqual(web.get(self.path, headers=DESKTOP_MARKERS).status_code, 404)
        post = "/api/reading/test/" + TEST + "/submit"
        body = dict(self.body, task_id=self.sibling)
        self.assertEqual(web.post(post, json=body, headers=DESKTOP_MARKERS).status_code, 403)
        group = web.get("/api/practice/tasks").json["groups"]["teacher"]
        self.assertNotIn("desktop_reading", json.dumps(group))
        self.assertTrue(all("token=" in row["url"] for row in group))
        from models import Task, db

        with self.app.app_context():
            body["token"] = db.session.get(Task, self.sibling).reading_access_token
        result = web.post(post, json=body, headers=DESKTOP_MARKERS)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["result"], self.send()["result"])
