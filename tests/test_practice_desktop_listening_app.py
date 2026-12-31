"""Private runner only. Synthetic assignments, an isolated static folder and temporary SQLite."""

import json
import re
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event

from tests.desktop_listening_fixture import AUDIO, TEST, paper, tone
from tests.desktop_receipt_cases import ReceiptCases
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB, _DesktopCase


class DesktopListeningTest(ReceiptCases, _DesktopCase):
    kind = "listening"

    def setUp(self):
        super().setUp()
        from models import Task, db

        self.enterContext(patch.dict(self.app.config, self.config("desktop_only")))
        self.file = Path(self.app.static_folder) / "listening_tests" / (TEST + ".json")
        self.file.write_text(json.dumps(paper()))
        self.audio = Path(self.app.static_folder) / "listening" / AUDIO
        self.audio.parent.mkdir()
        self.audio.write_bytes(tone())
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
                item.listening_resource_type = "cambridge_test"
                item.category = "雅思-听力-整套"
                item.listening_exercise_id = TEST
                item.question_ids = json.dumps({"listening_section_number": 2})
            db.session.commit()
        self.addCleanup(self.clean_results)
        self.path = self.route(self.task)
        self.owner = self.read(self.client, "/api/practice/identity").json["owner_key"]
        self.page = self.read(self.client, self.path).get_data(as_text=True)
        self.version = re.search(r'"material_version":\s*"([a-f0-9]{64})"', self.page)[1]
        self.media = self.path + "/audio/" + self.version
        self.body = dict(
            task_id=self.task,
            section_number=2,
            owner_key=self.owner,
            round_id=uuid4().hex,
            material_version=self.version,
            redo=False,
            answers={"q11": "Monday", "q12": "museum", "q13,q14": "A,C"},
            duration_seconds=26,
        )

    def clean_results(self):
        from models import (
            ListeningTestSubmission,
            PracticeRound,
            PracticeSubmissionAttempt,
            ScoreRecord,
            db,
        )

        with self.app.app_context():
            PracticeRound.query.filter(PracticeRound.student_id.in_(self.profile_ids)).delete()
            PracticeSubmissionAttempt.query.filter(
                PracticeSubmissionAttempt.task_id.in_(self.task_ids)
            ).delete()
            ListeningTestSubmission.query.filter(
                ListeningTestSubmission.task_id.in_(self.task_ids)
            ).delete()
            ScoreRecord.query.filter(ScoreRecord.student_id.in_(self.profile_ids)).delete()
            db.session.commit()

    @staticmethod
    def route(task):
        return f"/practice/desktop/listening/{task}/{TEST}/2"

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
        self.assertNotIn("/listening/", json.dumps(data))
        return {row["id"]: row for group in data["groups"].values() for row in group}

    def reject(self, path=None, client=None, headers=DESKTOP_MARKERS, status=403):
        path, client = path or self.path, client or self.client
        for suffix in ["", "/submission", "/audio/" + self.version]:
            response = client.get(path + suffix, base_url=LAB, headers=headers)
            self.assertIn(response.status_code, [status] if suffix else [status, 302])
            self.assertTrue(response.cache_control.no_store)
            if response.status_code == 302:
                self.assertEqual(response.location, "/practice/desktop/")
            self.assertNotIn(b"free shuttle", response.data)
        self.send(status, path=path, client=client, headers=headers)

    def test_read_only_page_scoped_material_and_no_credentials(self):
        from models import Task, db

        with self.readonly():
            for _ in range(2):
                row = self.summary()[self.task]
                self.assertEqual(
                    row["desktop_listening"], dict(material=TEST, scope=2, version=self.version)
                )
                page = self.read(self.client, self.path)
                csp = page.headers["Content-Security-Policy"]
                self.assertIn("nonce-", csp)
                self.assertNotIn("unsafe-inline", csp)
                self.assertIn(b"free shuttle", page.data)
                for text in (
                    b"aliyuncs",
                    b"Hidden topic",
                    b"harbour",
                    b"Board the",
                    b"Catch and board",
                    b"Monday",
                    b"review_words.js",
                    b"selection-translate.js",
                    b"review_listening.js",
                    b"listening_access_token",
                    b"listeningTaskToken",
                    b"/api/listening/test/",
                    b"PracticeScoring.gradeAnswer",
                    b"/static/listening/",
                    AUDIO.encode(),
                    b'href="/listening/',
                    b"other.png",
                    b"other-3.wav",
                ):
                    self.assertNotIn(text, page.data)
                for key in (
                    self.media,
                    "data-desktop-listening",
                    "review_pairs.js",
                    "review_pair_data.js",
                    "listening_v2.js",
                ):
                    self.assertIn(key.encode(), page.data)
                self.assertFalse(self.read(self.client, self.path + "/submission").json["received"])
            with self.app.app_context():
                self.assertFalse(db.session.get(Task, self.task).listening_access_token)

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
        self.reject(self.path.replace("test3", "test2"))
        self.reject(self.path.replace("ielts", "%69elts"))
        for values in [
            dict(date=None),
            dict(date=(beijing_today() + timedelta(days=1)).isoformat()),
            dict(date=(beijing_today() - timedelta(days=7)).isoformat()),
            dict(status="submitted"),
            dict(status="done"),
            dict(status="cancelled"),
            dict(grading_mode="reading_test"),
            dict(reading_test_id="other"),
            dict(listening_resource_type="intensive"),
            dict(question_ids=None),
            dict(homework_role="self"),
            dict(student_submitted=True),
        ]:
            with self.subTest(keys=list(values)):
                self.change(**values)
                with self.readonly():
                    self.reject()
                    self.assertNotIn("desktop_listening", self.summary().get(self.task, {}))
                self.change(
                    date=beijing_today().isoformat(),
                    status="pending",
                    grading_mode="image",
                    question_ids='{"listening_section_number":2}',
                    listening_resource_type="cambridge_test",
                    reading_test_id=None,
                    homework_role=None,
                    student_submitted=False,
                )
        self.file.write_text(json.dumps(dict(paper(), source="idictation_listening_jijing")))
        self.reject()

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
            dict(section_number=True),
            dict(section_number=1),
            dict(answers={"q5": "April"}),
            dict(answers={"q11": 1}),
            dict(answers={"q11,q12": "A,C"}),
            dict(answers={"q13": "A"}),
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
            "/listening/test/" + TEST,
            "/api/listening/test/" + TEST + "/submission",
            "/static/listening/" + AUDIO,
        ):
            self.read(self.client, route, 404)
        self.assertEqual(
            self.client.post(
                "/api/listening/test/" + TEST + "/submit",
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
            ListeningTestSubmission,
            PracticeRound,
            PracticeSubmissionAttempt,
            ScoreRecord,
            Task,
            db,
        )

        data = self.send()
        self.assertEqual((data["result"]["correct"], data["result"]["total"]), (3, 4))
        self.assertEqual([int(i) for i in data["result"]["wrong_numbers"]], [12])
        self.assertEqual([p["section"] for p in data["review"]["sections"]], [2])
        self.assertIn("Board the free shuttle", json.dumps(data["review"]))
        self.assertEqual(data["review"]["sections"][0]["audio"], self.media)
        self.assertEqual(data["material_version"], self.version)
        self.assertNotIn("Hidden topic", json.dumps(data))
        self.assertNotIn(AUDIO, json.dumps(data))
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
            info = self.summary()[self.task]["desktop_listening"]
            self.assertEqual((info["correct"], info["attempt"]), (3, data["attempt_id"]))
            self.assertNotIn("score_only", info)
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
            self.assertFalse(task.listening_access_token)
            self.assertEqual((task.status, task.accuracy), ("done", 75))
            self.assertEqual(
                ListeningTestSubmission.query.filter_by(task_id=self.task).one().attempt_count, 1
            )
            attempt = PracticeSubmissionAttempt.query.filter_by(task_id=self.task).one()
            self.assertEqual(
                PracticeRound.query.filter_by(attempt_id=attempt.id).one().student_id,
                task.practice_student_id,
            )
            self.assertEqual(
                ScoreRecord.query.filter_by(student_id=task.practice_student_id).count(), 2
            )
        self.file.write_text(json.dumps(dict(paper(), title="A revised paper")))
        with self.readonly():
            changed = self.read(self.client, self.path + receipt).json
            self.assertEqual(changed["review_unavailable"], "material_changed")
            self.assertIsNone(changed["review"])

    def test_web_keeps_credential_requirement_and_identical_scoring(self):
        web = self.signed_in("desktop", base="http://localhost")
        self.assertEqual(web.get(self.path, headers=DESKTOP_MARKERS).status_code, 404)
        post = "/api/listening/test/" + TEST + "/submit"
        body = dict(self.body, task_id=self.sibling)
        self.assertEqual(web.post(post, json=body, headers=DESKTOP_MARKERS).status_code, 403)
        group = web.get("/api/practice/tasks").json["groups"]["teacher"]
        self.assertNotIn("desktop_listening", json.dumps(group))
        self.assertTrue(all("token=" in row["url"] for row in group))
        from models import Task, db

        with self.app.app_context():
            body["token"] = db.session.get(Task, self.sibling).listening_access_token
        result = web.post(post, json=body, headers=DESKTOP_MARKERS)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["result"], self.send()["result"])

    def test_reject_noncanonical_raw_section(self):
        for raw in [
            "true",
            "2.0",
            "2.8",
            '"2"',
            '"02"',
            "0",
            "5",
            "null",
            "[]",
            "1",
            '1,"listening_section_number":2',
        ]:
            with self.subTest(raw=raw):
                self.change(question_ids='{"listening_section_number":' + raw + "}")
                self.reject()
                self.assertNotIn("desktop_listening", self.summary().get(self.task, {}))
        for raw in ("[]", "{", "null"):
            self.change(question_ids=raw)
            self.reject()
        for value in (True, 2.0, "2", "02", 0, 5):
            data = paper()
            data["sections"][1]["section"] = value
            self.file.write_text(json.dumps(data))
            self.change(question_ids='{"listening_section_number":2}')
            self.reject()

    def test_only_selected_audio_range_no_other_assets(self):
        with self.readonly():
            raw = self.audio.read_bytes()
            self.assertEqual(self.read(self.client, self.media).data, raw)
            head = self.client.head(self.media, base_url=LAB, headers=DESKTOP_MARKERS)
            self.assertEqual(
                (head.status_code, head.content_length, head.data), (200, len(raw), b"")
            )
            self.assertEqual(head.headers["Accept-Ranges"], "bytes")
            for span, expected in (("17-63", raw[17:64]), ("200-", raw[200:]), ("-11", raw[-11:])):
                data = self.read(
                    self.client, self.media, 206, {**DESKTOP_MARKERS, "Range": "bytes=" + span}
                )
                self.assertEqual(data.data, expected)
                self.assertIn("/" + str(len(raw)), data.headers["Content-Range"])
            for span in ("9999999-", "17-3", "0-1,5-6"):
                self.read(
                    self.client, self.media, 416, {**DESKTOP_MARKERS, "Range": "bytes=" + span}
                )
            for path in (
                self.media + "?play=x",
                self.media + "0",
                self.media.replace(self.version, "b" * 64),
                self.media.replace(self.version, AUDIO),
                self.media.replace("/2/audio", "/3/audio"),
                self.media.replace("/2/audio", "/02/audio"),
            ):
                self.read(self.client, path, 403)
            for path in ["/static/listening/" + AUDIO, "/static/listening_tests/" + TEST + ".json"]:
                self.read(self.client, path, 404)
            for path, method in [
                (self.media, "POST"),
                (self.media, "OPTIONS"),
                (self.path, "HEAD"),
                (self.path + "/submission", "HEAD"),
            ]:
                self.assertIn(
                    self.client.open(
                        path, method=method, base_url=LAB, headers=DESKTOP_MARKERS
                    ).status_code,
                    (404, 405),
                )

    def test_missing_unsafe_media_and_image_dependent_question(self):
        for field, value in [
            ("audio", "../" + AUDIO),
            ("audio", "https://example.invalid/a.wav"),
            ("audio", "not-found.wav"),
            ("audio", "other.json"),
            ("img_local", "images/map.png"),
            ("img_url", "https://example.invalid/map.jpg"),
        ]:
            data = paper()
            section = data["sections"][1]
            (section if field == "audio" else section["groups"][0])[field] = value
            self.file.write_text(json.dumps(data))
            self.reject()
            self.assertNotIn("desktop_listening", self.summary()[self.task])
        self.file.write_text(json.dumps(paper()))
        self.audio.unlink()
        self.audio.symlink_to(self.file)
        self.reject()

    def test_audio_change_stops_reuse_of_paper_and_review(self):
        self.audio.write_bytes(tone(440))
        self.read(self.client, self.media, 403)
        self.send(409)
        self.audio.write_bytes(tone())
        self.send()
        self.read(self.client, self.media)
        self.assertNotIn("score_only", self.summary()[self.task]["desktop_listening"])
        self.audio.write_bytes(tone(440))
        self.assertIs(self.summary()[self.task]["desktop_listening"]["score_only"], True)
        self.read(self.client, self.media, 403)
        data = self.read(self.client, self.path + "/submission").json
        self.assertEqual(data["review_unavailable"], "material_changed")
        self.assertIsNone(data["review"])
        self.assertNotIn(b"<audio", self.read(self.client, self.path).data)

    def test_bad_transcript_with_a_live_timeline_only_closes_its_section(self):
        from models import Task, db
        from services import practice_versions

        # With no sidecar, the alignment code never reads a frozen transcript row.
        segment = dict(text="Monday", start=0, end=1, original_start=0, original_end=1)
        timeline = dict(id=self.audio.stem, audio=AUDIO, parts=[dict(segments=[segment])])
        self.audio.with_suffix(".json").write_text(json.dumps(timeline))
        (self.audio.parent / "other-3.wav").write_bytes(tone(440))
        with self.app.app_context():
            sibling = db.session.get(Task, self.sibling)
            sibling.question_ids = json.dumps({"listening_section_number": 3})
            db.session.commit()
        sibling_url = self.route(self.sibling)[:-1] + "3"
        before = self.summary()
        version = before[self.task][self.info]["version"]
        self.assertNotEqual(version, self.version)
        other = before[self.sibling][self.info]
        with self.app.app_context():
            full = practice_versions.prepared(paper(), "listening")
            self.assertEqual(version, practice_versions.version(full, "listening", 2))
            self.assertEqual(other["version"], practice_versions.version(full, "listening", 3))
        broken = paper()
        broken["sections"][1]["transcript"] = [None]
        self.file.write_text(json.dumps(broken))
        with self.readonly():
            rows = self.summary()
            self.assertNotIn(self.info, rows[self.task])
            self.assertEqual(rows[self.sibling][self.info], other)
            self.assertIn(other["version"].encode(), self.read(self.client, sibling_url).data)
            self.reject()
            self.read(self.client, self.path + "/audio/" + version, 403)
        sibling_body = dict(
            self.body,
            task_id=self.sibling,
            section_number=3,
            material_version=other["version"],
            answers={"outside3": "private"},
            round_id=uuid4().hex,
        )
        submitted = self.send(path=sibling_url, body=sibling_body)
        self.assertEqual(submitted["result"]["correct"], 1)
        with self.readonly():
            kept = self.read(self.client, sibling_url + "/submission").json
            self.assertEqual(kept["attempt_id"], submitted["attempt_id"])
            self.assertEqual(kept["material_version"], other["version"])
            self.assertEqual([unit["section"] for unit in kept["review"]["sections"]], [3])
        self.file.write_text(json.dumps(paper()))
        self.assertEqual(self.summary()[self.task][self.info]["version"], version)
        original = self.send(body=dict(self.body, material_version=version))
        receipt = self.read(self.client, self.path + "/submission").json
        self.file.write_text(json.dumps(broken))
        with self.readonly():
            info = self.summary()[self.task][self.info]
            self.assertTrue(info["score_only"])
            self.assertEqual(
                (info["attempt"], info["correct"], info["total"]), (original["attempt_id"], 3, 4)
            )
            self.assertNotIn(b"<audio", self.read(self.client, self.path).data)
            response = self.read(self.client, self.path + "/submission").json
            self.assertEqual(response["attempt_id"], original["attempt_id"])
            self.assertEqual(response["result"], receipt["result"])
            self.assertIsNone(response["review"])
            self.assertEqual(response["review_unavailable"], "material_changed")
            self.read(self.client, self.path + "/audio/" + version, 403)

    def test_unreadable_version_preserves_the_receipt_and_hides_pending_papers(self):
        original = self.send()
        with patch("services.practice_versions.version", side_effect=TypeError), self.readonly():
            rows = self.summary()
            self.assertNotIn(self.info, rows[self.sibling])
            self.assertTrue(rows[self.task][self.info]["score_only"])
            self.assertNotIn(b"<audio", self.read(self.client, self.path).data)
            self.read(self.client, self.media, 403)
            kept = self.read(self.client, self.path + "/submission").json
            self.assertEqual(kept["attempt_id"], original["attempt_id"])
            self.assertIsNone(kept["review"])
            self.reject(self.route(self.sibling))

    def test_alignment_failure_during_submission_releases_the_round_for_retry(self):
        from services import practice_versions

        with self.app.app_context():
            aligned = practice_versions.prepared(paper(), "listening")
            aligned["sections"] = [aligned["sections"][1]]
        # The file can change between entry checks and the grader's fresh load.
        with patch.object(practice_versions, "prepared", side_effect=[aligned, AttributeError]):
            self.assertEqual(self.send(409)["error"], "material_changed")
        self.assertFalse(self.read(self.client, self.path + "/submission").json["received"])
        original = self.send()
        self.assertEqual(original["submission"]["attempt_count"], 1)
        self.assertEqual(self.send()["attempt_id"], original["attempt_id"])

    def test_audio_replaced_during_version_check_is_never_served_under_the_old_url(self):
        from services import practice_versions

        calculate = practice_versions.version
        replacement = self.audio.with_suffix(".new")
        replacement.write_bytes(tone(440))

        def replace_after_version(*args):
            version = calculate(*args)
            replacement.replace(self.audio)
            return version

        with patch.object(practice_versions, "version", replace_after_version), self.readonly():
            self.read(self.client, self.media, 403)

    def test_missing_asset_keeps_original_score_and_receipt_only(self):
        original = self.send()
        for asset in (self.audio, self.file):
            asset.unlink()
            with self.readonly():
                info = self.summary()[self.task]["desktop_listening"]
                self.assertEqual(info["correct"], 3)
                self.assertTrue(info["score_only"])
                response = self.read(
                    self.client, self.path + "/submission?round_id=" + self.body["round_id"]
                ).json
                self.assertEqual(response["attempt_id"], original["attempt_id"])
                self.assertIsNone(response["review"])
                self.assertEqual(response["result"]["correct"], 3)
                self.assertNotIn("Board the", json.dumps(response))
                page = self.read(self.client, self.path).data
                self.assertNotIn(b"<audio", page)
                self.assertNotIn(b"review_pairs", page)
                self.assertIn(("#" + str(original["attempt_id"])).encode(), page)
                self.read(self.client, self.media, 403)
                with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS=""):
                    self.reject()

    def test_partial_credit_stays_grouped_and_same_as_web(self):
        answers = {"q11": "Monday", "q12": "museum", "q13,q14": "A,B"}
        data = self.send(body=dict(self.body, answers=answers))
        self.assertEqual((data["result"]["correct"], data["result"]["total"]), (2, 4))
        group = data["result"]["results"][-1]
        self.assertEqual((group["status"], group["awarded"], group["marks"]), ("partial", 1, 2))
        web = self.signed_in("desktop", base="http://localhost")
        web.get("/api/practice/tasks")
        from models import Task, db

        with self.app.app_context():
            link = db.session.get(Task, self.sibling).listening_access_token
        result = web.post(
            "/api/listening/test/" + TEST + "/submit",
            json=dict(self.body, answers=answers, task_id=self.sibling, token=link),
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["result"], data["result"])
