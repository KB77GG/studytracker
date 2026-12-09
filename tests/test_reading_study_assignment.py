"""Staff-only answer-free Reading Study choices on synthetic local SQLite."""

import json

from flask import g

from api.reading_study_assignment import reading_study_assignment_bp
from models import ReadingPassageAnalysis, db
from tests.task_progress_support import ProgressFixture


class ReadingStudyAssignmentTest(ProgressFixture):
    def setUp(self):
        super().setUp()
        self.app.register_blueprint(reading_study_assignment_bp)
        for number, status in ((1, "ready"), (2, "ready"), (3, "draft")):
            db.session.add(
                ReadingPassageAnalysis(
                    passage_id=f"synthetic_p{number}",
                    test_id="synthetic_reading",
                    source_kind="reading_test",
                    passage_title=f"Synthetic article {number}",
                    status=status,
                    difficulty="simple",
                    sentence_count=1,
                    content_hash="synthetic",
                    payload_json=json.dumps(
                        {
                            "sentences": [
                                {
                                    "id": "A-01",
                                    "sentence": "The tree grows.",
                                    "translation": "PRIVATE_REFERENCE",
                                }
                            ]
                        }
                    ),
                )
            )
        db.session.commit()

    def login(self, user_id=None):
        g.pop("_login_user", None)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id or self.staff_id)
            session["_fresh"] = True

    def test_catalog_requires_active_staff_and_is_private(self):
        path = "/api/reading-study/assignment/catalog"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 401)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.login(self.student_user_id)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.login()
        self.assertEqual(self.client.get(path).status_code, 200)

    def test_only_ready_articles_are_returned_with_bounded_search(self):
        self.login()
        path = "/api/reading-study/assignment/catalog"
        response = self.client.get(path + "?limit=1&offset=1")
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["total"], 2)
        self.assertEqual(len(response.json["items"]), 1)
        choice = response.json["items"][0]
        self.assertEqual(choice["id"], "synthetic_p2")
        self.assertEqual(choice["sentence_count"], 1)
        self.assertEqual(
            choice["selection"]["form"],
            {"source": "reading_study", "passage_id": "synthetic_p2"},
        )
        self.assertNotIn("PRIVATE_REFERENCE", response.get_data(as_text=True))
        searched = self.client.get(path + "?query=article+1").json
        self.assertEqual([item["id"] for item in searched["items"]], ["synthetic_p1"])
        for invalid in ("limit=101", "offset=-1"):
            self.assertEqual(self.client.get(path + "?" + invalid).status_code, 400)
