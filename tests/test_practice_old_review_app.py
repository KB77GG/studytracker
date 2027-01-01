"""Web review across the version rollout. Use the private Flask runner and invented papers."""

import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

from models import PracticeRound, PracticeSubmissionAttempt, Task, db
from services import practice_legacy_sources
from tests import desktop_listening_fixture as listening
from tests import desktop_reading_fixture as reading
from tests import test_cambridge_self_practice_app as fixture
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB, LAB_HOST

CUTOVER = datetime(2027, 1, 1, 5, 3)  # UTC in the database, 13:03 Beijing.
BEFORE = CUTOVER - timedelta(seconds=1)
KINDS = ("reading", "listening")
UNITS = {"reading": "passages", "listening": "sections"}
ANSWERS = {
    "reading": {"q3": "April", "q4": "steel"},
    "listening": {"q11": "Monday", "q12": "museum", "q13,q14": "A,B"},
}
HISTORY = "/api/practice/history"


def load_tests(loader, tests, pattern):
    # Reuse the isolated pupils and clean-up, without running the parent's tests twice.
    return unittest.TestSuite(
        OldReviewTest(name) for name in OldReviewTest.__dict__ if name.startswith("test_")
    )


class OldReviewTest(fixture.CambridgeSelfPracticeTest):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.addCleanup(setattr, self.app, "static_folder", self.app.static_folder)
        self.app.static_folder = str(self.root)
        self.papers = {
            "reading": reading.paper(),
            "listening": dict(listening.paper(), answer_rules="invented"),
        }
        for kind in KINDS:
            self.write(kind)
        (self.root / "listening").mkdir()
        (self.root / "listening" / listening.AUDIO).write_bytes(listening.tone())
        # Our invented papers have no entries in the production baseline.
        self.catalog = {kind: {} for kind in KINDS}
        self.enterContext(
            patch.object(practice_legacy_sources, "_catalog", return_value=self.catalog)
        )
        self.web = self.client()

    def write(self, kind):
        folder = self.root / (kind + "_tests")
        folder.mkdir(exist_ok=True)
        paper = self.papers[kind]
        (folder / (paper["id"] + ".json")).write_text(json.dumps(paper))

    def save(self, kind, *, when=BEFORE, summary=False, scope=2, assigned=False):
        """Real submission, then backdate it and retain just the tables that existed then."""
        paper = self.papers[kind]["id"]
        unit = fixture.field(kind)
        with self.app.app_context():
            source = self.app.extensions["practice_loaders"][kind](paper)[0]
            digest = practice_legacy_sources.fingerprint(kind, paper, scope or 0, source)
            self.catalog[kind][paper] = {scope or 0: ["2020-01-01T00:00:00", digest]}
        base = f"/api/{kind}/test/{paper}"
        body = {"answers": ANSWERS[kind], "duration_seconds": 25, "round_id": uuid4().hex}
        query = {}
        if scope:
            body[unit + "_number"] = query[unit] = scope
        if assigned:
            with patch.dict(fixture.PAPERS, {kind: paper}):
                task = self.assignment(kind, scope)
            with self.app.app_context():
                owner = db.session.get(Task, task)
                query.update(
                    task_id=task, token=owner.reading_access_token or owner.listening_access_token
                )
            body.update(task_id=task, token=query["token"])
        saved = self.web.post(base + "/submit", json=body)
        self.assertEqual(saved.status_code, 200, (saved.json or {}).get("error"))
        self.assertTrue(saved.json["review"])
        attempt_id = saved.json["attempt_id"]
        tid = self.archive(kind, attempt_id, when, summary)
        latest = base + "/submission?" + urlencode(query)
        detail = (
            f"{HISTORY}/summary/{tid}/3/{kind}" if summary else f"{HISTORY}/attempt/{attempt_id}"
        )
        return tid, latest, detail

    def archive(self, kind, attempt_id, when, summary):
        with self.app.app_context():
            attempt = db.session.get(PracticeSubmissionAttempt, attempt_id)
            tid = attempt.task_id
            if when is not None:
                db.session.delete(PracticeRound.query.filter_by(attempt_id=attempt_id).one())
                task = db.session.get(Task, tid)
                sub = getattr(task, kind + "_test_submission")
                task.submitted_at = sub.submitted_at = attempt.submitted_at = when
                sub.created_at = attempt.created_at = when
                if summary:
                    db.session.delete(attempt)
                    sub.attempt_count = 3  # Previous two were never retained.
            db.session.commit()
        return tid

    def record(self, kind):
        response = self.web.get(HISTORY + "?limit=10")
        self.assertTrue(response.cache_control.no_store)
        matches = [r for r in response.json["records"] if r["kind"] == kind]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def check_review(self, kind, url, scope=2):
        response = self.web.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        result = response.json
        self.assertTrue(result.get("review"), result.get("review_unavailable"))
        self.assertNotIn("review_unavailable", result)
        self.assertEqual(result["submission"]["answers"], ANSWERS[kind])
        if url.startswith(HISTORY):
            self.assertEqual(result["scope_number"], scope or 0)
        parts = result["review"][UNITS[kind]]
        wanted = self.papers[kind][UNITS[kind]]
        self.assertEqual(
            [p[fixture.field(kind)] for p in parts],
            [scope] if scope else list(range(1, len(wanted) + 1)),
        )
        questions = parts[0 if scope else 1]["groups"][0]["questions"]
        self.assertEqual(questions[1]["answer"], "copper" if kind == "reading" else "harbour")
        self.assertTrue(questions[1]["analysis"])
        return result

    def unavailable(self, path, reason):
        response = self.web.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["submission"]["results"])
        self.assertIsNone(response.json.get("review"))
        self.assertEqual(response.json["review_unavailable"], reason)

    def check_page(self, url):
        page = self.web.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.cache_control.no_store)
        self.assertIn(b'"read_only": true', page.data)
        self.assertNotIn(b"Copper describes the material", page.data)
        self.assertNotIn(b"Catch and board both mean", page.data)

    def test_web_before_versions(self):
        for kind in KINDS:
            tid, latest, detail = self.save(kind)
            saved = self.snapshot(tid)
            paper = self.web.get(latest.replace("/submission?", "?")).json
            for path in (latest, detail):
                with self.subTest(kind=kind, route=path):
                    result = self.check_review(kind, path)
                    self.assertNotIn("material_version", result)
                    self.assertEqual(result["current_review_version"], paper["material_version"])
            record = self.record(kind)
            self.assertIn("history_attempt=" + detail.rsplit("/", 1)[1], record["url"])
            self.check_page(record["url"])
            self.assertEqual(self.snapshot(tid), saved)
            with self.app.app_context():
                self.assertFalse(PracticeRound.query.filter_by(student_id=self.profile).count())

    def test_assigned_without_attempt_uses_exact_summary_and_number(self):
        for kind in KINDS:
            tid, latest, detail = self.save(kind, summary=True, assigned=True)
            saved = self.snapshot(tid)
            self.assertEqual(saved["attempts"], 0)
            record = self.record(kind)
            link = record["url"]
            query = parse_qs(urlsplit(link).query)
            self.assertEqual(query["history_summary"], [str(tid)])
            self.assertEqual(query["history_number"], ["3"])
            self.assertNotIn("token", query)
            self.assertEqual(record["legacy_missing_attempts"], 2)
            self.assertEqual(record["attempts"][0]["url"], link)
            self.check_page(link)
            for path in (latest, detail):
                self.assertEqual(self.check_review(kind, path)["submission"]["attempt_count"], 3)
            self.assertEqual(self.snapshot(tid), saved)

    def test_whole_paper_history_opens_only_the_original_scope(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                _, latest, detail = self.save(kind, scope=None, summary=kind == "listening")
                record = self.record(kind)
                for item in [record, *record["attempts"]]:
                    self.assertNotIn(fixture.field(kind), parse_qs(urlsplit(item["url"]).query))
                    self.check_page(item["url"])
                for path in (latest, detail):
                    self.check_review(kind, path, scope=None)

    def test_old_jfdr_listening(self):
        self.papers["listening"].update(
            id="jfdr6_test1", source="《9分达人雅思听力真题还原及解析6》"
        )
        self.write("listening")
        _, latest, detail = self.save("listening")
        record = self.record("listening")
        self.assertIn("jfdr6_test1", record["url"])
        self.check_page(record["url"])
        for path in (latest, detail):
            self.check_review("listening", path)

    def jijing_history(self, summary):
        key = "listening_jijing"
        item = dict(
            id="method",
            number=1,
            title="How do visitors cross the river?",
            answer="ferry",
            analysis="The boat carries visitors across the river.",
        )
        part = dict(
            id="river_trip",
            part_title="A river trip",
            groups=[dict(type=1, desc="Write ONE WORD.", items=[item])],
        )
        folder = self.root / key / "parts"
        folder.mkdir(parents=True)
        (folder / "river_trip.json").write_text(json.dumps(part))
        base = "/api/listening/jijing/river_trip"
        reply = self.web.post(base + "/submit", json={"answers": {"1": "train"}})
        self.assertEqual(reply.status_code, 200)
        attempt_id = reply.json["attempt_id"]
        tid = self.archive("listening", attempt_id, BEFORE, summary)
        saved = self.snapshot(tid)
        link = self.record("listening")["url"]
        self.assertIn("history_summary=" if summary else "history_attempt=", link)
        self.assertEqual(self.client(self.other).get(link).status_code, 404)
        receipts = [base + "/submission"]
        if not summary:
            receipts.append(f"{HISTORY}/attempt/{attempt_id}")
        for verified in (False, True):
            if verified:
                digest = practice_legacy_sources.fingerprint(key, part["id"], 0, part)
                self.catalog[key] = {part["id"]: {0: ["2020-01-01T00:00:00", digest]}}
            response = self.web.get(link)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.cache_control.no_store)
            html = response.get_data(as_text=True)
            self.assertIn("train", html)
            self.assertNotIn("<form", html)
            for value in (item["title"], item["answer"], item["analysis"]):
                self.assertEqual(value in html, verified)
            for path in receipts:
                if not verified:
                    self.unavailable(path, "legacy_unavailable")
                    continue
                result = self.web.get(path).json
                self.assertEqual(result["submission"]["answers"], {"1": "train"})
                self.assertEqual(result["review"]["groups"][0]["items"], [item])
        self.assertEqual(self.snapshot(tid), saved)

    def test_jijing_static_history_and_receipts(self):
        self.jijing_history(False)

    def test_jijing_static_retained_summary(self):
        self.jijing_history(True)

    def test_same_paper_first_verified_after_submission_does_not_qualify(self):
        for kind in KINDS:
            _, latest, detail = self.save(kind)
            self.catalog[kind][self.papers[kind]["id"]][2][0] = CUTOVER.isoformat()
            for path in (latest, detail):
                self.unavailable(path, "legacy_unavailable")

    def test_current_questions_or_answers_changed(self):
        for kind in KINDS:
            tid, latest, detail = self.save(kind, summary=kind == "listening")
            saved = self.snapshot(tid)
            question = self.papers[kind][UNITS[kind]][1]["groups"][0]["questions"][0]
            for key, value in (
                ("id", "different"),
                ("number", 39),
                ("answer", "changed"),
                ("title", "Another prompt"),
            ):
                with self.subTest(kind=kind, changed=key), patch.dict(question, {key: value}):
                    self.write(kind)
                    for path in (latest, detail):
                        self.unavailable(path, "legacy_unavailable")
            self.assertEqual(self.snapshot(tid), saved)

    def test_history_is_private_and_links_cannot_switch_scope_or_subject(self):
        for kind in KINDS:
            _, _, detail = self.save(kind, summary=kind == "listening")
            page = self.record(kind)["url"]
            for client in (self.client(self.other), self.app.test_client()):
                denied = client.get(detail)
                self.assertIn(denied.status_code, (401, 403, 404))
                self.assertNotIn(b'"submission"', denied.data)
                self.assertNotIn(b'"answers"', denied.data)
                self.assertNotEqual(client.get(page).status_code, 200)
            bad_scope = page.replace(fixture.field(kind) + "=2", fixture.field(kind) + "=1")
            self.assertIn(self.web.get(bad_scope).status_code, (400, 403, 404, 409))
            if kind == "listening":
                for bad in (
                    detail.replace("/3/", "/2/"),
                    detail.replace("/listening", "/reading"),
                    page.replace("history_number=3", "history_number=2"),
                    page + "&history_attempt=1",
                    page + "&history_summary=1",
                    page + "&history_number=3",
                ):
                    self.assertIn(self.web.get(bad).status_code, (400, 403, 404, 409))

    def test_summary_link_cannot_submit_or_follow_a_later_redo(self):
        tid, _, summary = self.save("reading", summary=True)
        old_link = self.record("reading")["url"]
        saved = self.snapshot(tid)
        submit = f"/api/reading/test/{reading.TEST}/submit"
        redo = dict(
            redo=True,
            base_task_id=tid,
            base_attempt=3,
            round_id=uuid4().hex,
            passage_number=2,
            answers={"q3": "May", "q4": "copper"},
        )
        params = dict(history_summary=tid, history_number=3)
        for body, query in ((redo, params), ({**redo, **params}, {})):
            reply = self.web.post(submit, json=body, query_string=query)
            self.assertEqual(reply.status_code, 403)
        self.assertEqual(self.snapshot(tid), saved)
        reply = self.web.post(submit, json=redo)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json["submission"]["attempt_count"], 4)
        self.check_page(old_link)
        self.assertEqual(self.check_review("reading", summary)["submission"]["attempt_count"], 3)
        # The ordinary redo flow has archived the old summary as a real attempt.
        with self.app.app_context():
            original = PracticeSubmissionAttempt.query.filter_by(
                task_id=tid, attempt_number=3
            ).one()
            original_id = original.id
        self.check_review("reading", f"{HISTORY}/attempt/{original_id}")

    def test_legacy_results_must_contain_every_grading_unit_and_mark(self):
        for kind in KINDS:
            tid, _, detail = self.save(kind, summary=kind == "listening")
            with self.app.app_context():
                task = db.session.get(Task, tid)
                row = (
                    PracticeSubmissionAttempt.query.filter_by(task_id=tid).one()
                    if kind == "reading"
                    else task.listening_test_submission
                )
                grades = json.loads(row.results_json)
                for invalid in (
                    grades[:-1],
                    [dict(grades[0], marks=9), *grades[1:]],
                    [dict(grades[0], answer="another"), *grades[1:]],
                    [dict(grades[0], awarded=True), *grades[1:]],
                    [dict(grades[0], awarded=8), *grades[1:]],
                ):
                    row.results_json = json.dumps(invalid)
                    db.session.commit()
                    self.unavailable(detail, "legacy_unavailable")

    def test_missing_labels_follow_retained_marks_even_if_todays_answer_matches(self):
        # The historical result, not present-day grading, decides what students see.
        for kind in KINDS:
            with self.subTest(kind=kind), patch.dict(ANSWERS["listening"], q12="harbour"):
                tid, latest, detail = self.save(kind)
                with self.app.app_context():
                    original = PracticeSubmissionAttempt.query.filter_by(task_id=tid).one()
                    grades = json.loads(original.results_json)
                    self.assertEqual(grades[0]["value"], grades[0]["answer"])
                    grades[0].update(awarded=0, correct=False)
                    for grade in grades:
                        grade.pop("status")
                        grade.pop("status_label")
                        if kind == "listening":
                            grade.pop("answer_key")
                    encoded = json.dumps(grades)
                    score = sum(g["awarded"] for g in grades)
                    for row in (original, getattr(original.task, kind + "_test_submission")):
                        row.results_json = encoded
                        row.correct_count = score
                        row.accuracy = 100 * score / row.total_count
                        row.wrong_numbers_json = json.dumps(
                            [n for g in grades if not g["correct"] for n in g["numbers"]]
                        )
                    db.session.commit()
                expected = (
                    ["incorrect", "correct", "partial"]
                    if kind == "listening"
                    else ["incorrect", "incorrect"]
                )
                for path in (latest, detail):
                    submission = self.check_review(kind, path)["submission"]
                    self.assertEqual(submission["correct_count"], score)
                    rows = submission["results"]
                    self.assertEqual([row["status"] for row in rows], expected)
                    for row in rows:
                        self.assertIn(f"{row['awarded']}/{row['marks']}", row["status_label"])
                    self.assertEqual(
                        [row["awarded"] for row in rows], [g["awarded"] for g in grades]
                    )
                # An unverified paper cannot supply any missing fields.
                self.catalog[kind].clear()
                rejected = self.web.get(detail).json
                self.assertEqual(rejected["review_unavailable"], "legacy_unavailable")
                self.assertEqual(rejected["submission"]["results"], grades)
                with self.app.app_context():
                    attempt = PracticeSubmissionAttempt.query.filter_by(task_id=tid).one()
                    self.assertEqual(attempt.results_json, encoded)
                    self.assertEqual(
                        getattr(attempt.task, kind + "_test_submission").results_json, encoded
                    )

    def test_desktop_channel_still_excludes_web_review(self):
        _, _, first = self.save("reading")
        _, _, second = self.save("listening", summary=True)
        with patch.dict(
            self.app.config,
            PRACTICE_DESKTOP_ENABLED=True,
            PRACTICE_DESKTOP_ADMISSION_PAUSED=False,
            PRACTICE_DESKTOP_HOSTS=LAB_HOST,
            PRACTICE_DESKTOP_USER_IDS=str(self.student),
        ):
            desk = self.app.test_client()
            with desk.session_transaction(base_url=LAB) as session:
                session.update(_user_id=str(self.student), _fresh=True)

            def get(path):
                return desk.get(path, base_url=LAB, headers=DESKTOP_MARKERS)

            records = get(HISTORY + "?limit=10").json["records"]
            self.assertEqual(len(records), 2)
            for row in records:
                self.assertFalse({"url", "attempts", "answers", "review"} & row.keys())
            for url in (first, second):
                self.assertEqual(get(url).status_code, 404)

    def test_review_retention_window_also_applies_to_summary(self):
        old = min(BEFORE, datetime.utcnow() - timedelta(days=10))
        for kind in KINDS:
            _, latest, detail = self.save(kind, when=old, summary=kind == "listening")
            page = self.record(kind)["url"]
            with patch.dict(self.app.config, PRACTICE_REVIEW_DAYS=1):
                self.assertEqual(self.web.get(latest).status_code, 403)
                self.assertIn(self.web.get(detail).status_code, (403, 404))
                self.assertIn(self.web.get(page).status_code, (403, 404))
                self.assertEqual(self.web.get(HISTORY).json["records"], [])

    def test_no_fallback_at_or_after_cutover(self):
        for kind in KINDS:
            _, latest, detail = self.save(kind, when=CUTOVER, summary=kind == "listening")
            self.unavailable(latest, "version_unverified")
            if kind == "listening":
                self.assertEqual(self.web.get(detail).status_code, 404)
            else:
                self.unavailable(detail, "version_unverified")

    def test_even_an_older_date_cannot_bypass_an_existing_round(self):
        tid, latest, detail = self.save("reading", when=None)
        with self.app.app_context():
            attempt = PracticeSubmissionAttempt.query.filter_by(task_id=tid).one()
            attempt.submitted_at = attempt.task.reading_test_submission.submitted_at = BEFORE
            PracticeRound.query.filter_by(attempt_id=attempt.id).one().material_version = None
            db.session.commit()
        for path in (latest, detail):
            self.unavailable(path, "version_unverified")

    def test_versioned_attempt_retains_strict_version_check(self):
        for kind in KINDS:
            _, latest, detail = self.save(kind, when=None)
            for path in (latest, detail):
                self.assertTrue(self.check_review(kind, path)["material_version"])
            self.papers[kind][UNITS[kind]][1]["title"] = "Changed after submit"
            self.write(kind)
            for path in (latest, detail):
                self.unavailable(path, "material_changed")
