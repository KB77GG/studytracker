"""Manual picker → daily preview/commit contracts, using isolated resources/SQLite."""

import copy
import json
import os
from datetime import timedelta
from unittest.mock import patch

from flask import g

from models import PlanItem, Task, db
from services import task_daily_desk as desk
from services import task_daily_resources as adapters
from services import task_planner_resources as resources
from services.exam_sprint import publish_snapshot
from services.exam_sprint_store import load_ninefen_document
from tests.task_progress_support import NOW, ProgressFixture
from tests.test_exam_sprint_catalog import SprintCatalogFixture


class DailyCatalogTest(ProgressFixture):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("EXAM_SPRINT_STATE_DIR", None)
        self.sprint = SprintCatalogFixture(self.root)
        g.pop("_login_user", None)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.staff_id)
            session["_fresh"] = True

    def catalog(self, kind, **filters):
        response = self.client.get(
            "/api/task-planner/catalog", query_string={"kind": kind, **filters}
        )
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def row(self, form, key="new_catalog_001", profile=None):
        return {
            "id": key,
            "action": "new",
            "student_id": (profile or self.alpha).id,
            "date": "2026-12-01",
            "minutes": 20,
            "form": form,
        }

    def publish(self, rows, checked=None, now=NOW):
        checked = checked or desk.preview(rows, self.staff_id, now=now)
        self.assertEqual([r["status"] for r in checked], ["ok"] * len(rows), checked)
        return desk.commit(
            rows, {r["id"]: r["_fingerprint"] for r in checked}, self.staff_id, now=now
        )

    def test_sprint_catalog_to_commit_binds_exact_versions_and_preserves_old_tasks(self):
        rows, originals = [], {}
        for subject in ("reading", "listening"):
            catalog = self.catalog("exam_sprint_" + subject)
            self.assertEqual(catalog["total"], 1)
            serialized = json.dumps(catalog)
            self.assertNotIn('"answer"', serialized)
            self.assertNotIn("drum", serialized)
            self.assertNotIn(str(self.root), serialized)
            item = catalog["items"][0]
            self.assertEqual(item["question_count"], 4)
            self.assertEqual(item["planned_minutes"], 20 if subject == "reading" else 10)
            rows.append(self.row(item["selection"]["form"], "catalog_" + subject))
            version = self.sprint.item(subject)["target_id"]
            originals[subject] = (version, load_ninefen_document(self.root, subject, version))
        result = self.publish(rows)
        self.assertEqual([r["status"] for r in result], ["published", "published"], result)
        reading, listening = [db.session.get(Task, r["task_id"]) for r in result]
        self.assertEqual(reading.reading_test_id, originals["reading"][0])
        self.assertEqual(reading.reading_passage_number, 1)
        self.assertEqual(reading.grading_mode, "reading_test")
        self.assertEqual(reading.category, "雅思-阅读-7天热榜")
        self.assertTrue(reading.reading_access_token)
        self.assertEqual(listening.listening_exercise_id, originals["listening"][0])
        self.assertEqual(listening.listening_resource_type, "jijing")
        self.assertEqual(listening.category, "雅思-听力-7天热榜")
        self.assertTrue(listening.listening_access_token)
        for task in (reading, listening):
            plan = db.session.get(PlanItem, task.plan_item_id)
            self.assertEqual(plan.resource_id, task.reading_test_id or task.listening_exercise_id)
        newer = copy.deepcopy(self.sprint.snapshot)
        for groups in newer["subjects"].values():
            groups[1]["items"][0]["source_available"] = False
        publish_snapshot(self.sprint.state, newer)
        for subject, (version, payload) in originals.items():
            self.assertEqual(self.catalog("exam_sprint_" + subject)["total"], 0)
            self.assertEqual(load_ninefen_document(self.root, subject, version), payload)
        # An existing reading task retains its immutable version even after a refresh.
        repeated = adapters.prepare_form(adapters.form_from_task(reading))
        self.assertEqual(repeated["selection"]["test_id"], reading.reading_test_id)
        self.assertEqual(repeated["selection"]["passage_number"], 1)
        repeated = adapters.prepare_form(adapters.form_from_task(listening))
        self.assertEqual(
            repeated["fields"]["listening_exercise_id"], listening.listening_exercise_id
        )
        makeup = []
        for subject, task in (("reading", reading), ("listening", listening)):
            makeup.append(
                {
                    "id": "makeup_sprint_" + subject,
                    "action": "makeup",
                    "student_id": self.alpha.id,
                    "source_task_id": task.id,
                    "date": "2026-12-02",
                    "minutes": 20,
                }
            )
        result = self.publish(makeup, now=NOW + timedelta(days=1))
        self.assertEqual([r["status"] for r in result], ["published", "published"], result)
        fresh = [db.session.get(Task, r["task_id"]) for r in result]
        self.assertEqual(fresh[0].reading_test_id, reading.reading_test_id)
        self.assertEqual(fresh[1].listening_exercise_id, listening.listening_exercise_id)
        self.assertNotEqual(fresh[0].reading_access_token, reading.reading_access_token)
        self.assertNotEqual(fresh[1].listening_access_token, listening.listening_access_token)

    def test_sprint_revalidates_media_between_preview_and_commit(self):
        form = self.catalog("exam_sprint_listening")["items"][0]["selection"]["form"]
        row = self.row(form)
        checked = desk.preview([row], self.staff_id, now=NOW)
        self.assertEqual(checked[0]["status"], "ok", checked)
        item = self.sprint.item("listening")
        audio = next(a for a in item["mapping"]["assets"] if a["filename"].endswith(".mp3"))
        (self.sprint.state / "assets" / audio["filename"]).unlink()
        result = desk.commit([row], {row["id"]: checked[0]["_fingerprint"]}, self.staff_id, now=NOW)
        self.assertEqual(result[0]["status"], "error", result)
        self.assertEqual(Task.query.count(), 0)
        self.assertEqual(self.catalog("exam_sprint_listening")["total"], 0)
        form["listening_exercise_id"] = item["target_id"]
        with self.assertRaises(ValueError):
            adapters.prepare_form(form)

    def test_sprint_reading_tamper_rejected_and_duplicate_scope_preserved(self):
        item = self.catalog("exam_sprint_reading")["items"][0]
        row = self.row(item["selection"]["form"])
        self.assertEqual(self.publish([row])[0]["status"], "published")
        another = self.row(item["selection"]["form"], "another_catalog_002")
        self.assertEqual(desk.preview([another], self.staff_id, now=NOW)[0]["status"], "error")
        version = self.sprint.item("reading")["target_id"]
        path = self.sprint.state / "content/reading" / (version + ".json")
        path.write_bytes(path.read_bytes() + b" ")
        self.assertEqual(self.catalog("exam_sprint_reading")["total"], 0)
        row = self.row(item["selection"]["form"], profile=self.beta)
        self.assertEqual(desk.preview([row], self.staff_id, now=NOW)[0]["status"], "error")

    def test_jfdr_test_section_and_intensive_are_searchable_and_assignable(self):
        audio = self.root / "static/listening/sample.mp3"
        audio.write_bytes(b"synthetic-audio")
        sections = [
            {
                "section": s,
                "audio": audio.name,
                "groups": [
                    {
                        "group_id": "g" + str(s),
                        "type": 4,
                        "desc": "Complete the sentences.",
                        "questions": [
                            {
                                "id": "q" + str(n),
                                "number": n,
                                "title": "Name: ____",
                                "answer": "Alex",
                                "start": 0,
                            }
                            for n in range((s - 1) * 10 + 1, s * 10 + 1)
                        ],
                    }
                ],
            }
            for s in range(1, 5)
        ]
        path = self.root / "static/listening_tests/jfdr6_test1.json"
        path.write_text(
            json.dumps({"id": "jfdr6_test1", "title": "9分达人听力6 Test 1", "sections": sections})
        )
        intensive = self.root / "static/listening/jfdr6_test1_s1.json"
        intensive.write_text(
            json.dumps(
                {
                    "id": intensive.stem,
                    "title": "9分达人听力6 Part 1",
                    "audio": audio.name,
                    "parts": [{"segments": [{"id": 1, "start": 0, "end": 2, "text": "Hello"}]}],
                }
            )
        )
        catalog = self.catalog("listening_test", query="九分达人")
        self.assertEqual(catalog["total"], 5)
        test = next(i for i in catalog["items"] if i["section_number"] is None)
        section = next(i for i in catalog["items"] if i["section_number"] == 2)
        for key, item, profile in (
            ("whole_jfdr_001", test, self.alpha),
            ("section_jfdr_001", section, self.beta),
        ):
            form = {
                "source": "listening",
                "listening_resource_type": "cambridge_test",
                "listening_exercise_id": item["selection"]["test_id"],
                "listening_section_number": item["selection"]["section_number"],
            }
            result = self.publish([self.row(form, key, profile)])
            self.assertEqual(result[0]["status"], "published", result)
        catalog = self.catalog("intensive", query="九分达人")
        self.assertEqual(catalog["total"], 1)
        form = {
            "source": "listening",
            "listening_resource_type": "intensive",
            "listening_exercise_id": catalog["items"][0]["selection"]["exercise_id"],
        }
        self.assertEqual(
            self.publish([self.row(form, "intensive_jfdr_001")])[0]["status"], "published"
        )
        audio.unlink()
        self.assertEqual(self.catalog("listening_test", query="九分达人")["total"], 0)
        self.assertEqual(self.catalog("intensive", query="九分达人")["total"], 0)

    def test_new_catalog_kinds_do_not_enable_planner_writes(self):
        for kind in ("exam_sprint_reading", "exam_sprint_listening"):
            self.assertNotIn(kind, resources.KINDS)
            with self.assertRaises(ValueError):
                resources.prepare_resource(kind, {})
