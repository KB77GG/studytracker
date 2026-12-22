"""Editing the library during a web mock exam: real routes and loaders, synthetic papers."""

import json
import unittest
from unittest.mock import patch

from models import MockExam, MockExamSession, StudentProfile, db
from services import mock_exam_paper_copy as papers
from tests.exam_integrity_e2e_support import IntegritySandbox

STEM = "A quiet room helps students."


class WebPaperCopyTest(unittest.TestCase):
    def setUp(self):
        self.s = IntegritySandbox(library=True)
        self.addCleanup(self.s.close)
        self.s.login()

    def page(self, section, status=200):
        response = self.s.client.get(f"{self.s.process_url}/{section}")
        self.assertEqual(response.status_code, status)
        return response.get_data(as_text=True)

    def post(self, path, status=200, **data):
        response = self.s.client.post(f"{self.s.api_url}/{path}", json=data)
        self.assertEqual(response.status_code, status, response.data)
        return response.get_json()

    def submit(self, section, status=200):
        return self.post("submit-" + section, status, answers={"1": "TRUE"})

    def begin(self, section):
        self.assertIn(STEM, self.page("listening"))
        self.post("start-listening")
        if section == "reading":
            self.submit("listening")
            self.assertIn(STEM, self.page("reading"))

    def draft(self, section, answers):
        url = f"{self.s.api_url}/draft/{section}"
        return self.s.client.put(url, json={"answers": answers}).status_code

    def edit(self, section):
        """Another question and another answer."""
        path = self.s.paper(section)
        paper = json.loads(path.read_text())
        if section == "writing":
            paper["tasks"][0]["prompt"] = "EDITED"
        else:
            unit = paper["sections" if section == "listening" else "passages"][0]
            unit["groups"][0]["questions"][0].update(title="EDITED", answer="FALSE")
        path.write_text(json.dumps(paper))

    def row(self):
        db.session.expire_all()
        return db.session.get(MockExamSession, self.s.session_id)

    def score(self, section):
        with self.s.app.app_context():
            row = self.row()
            self.assertIsNotNone(getattr(row, section + "_submitted_at"))
            return getattr(row, section + "_correct"), getattr(row, section + "_total")

    def record(self):
        with self.s.app.app_context():
            return papers._record(self.row())

    def test_edited_or_deleted_paper_is_marked_with_the_original_answers(self):
        for section in ("listening", "reading"):
            for deleted in (False, True):
                for how in ("manual", "late submit", "late page", "late draft"):
                    with self.subTest(section=section, deleted=deleted, how=how):
                        self.collect(section, deleted, how)

    def collect(self, section, deleted, how):
        with self.s.app.app_context():
            MockExamSession.query.delete()
            db.session.commit()
        for kind in ("listening", "reading"):
            self.s.paper(kind).write_text(json.dumps(self.original(kind)))
        self.s.login()
        self.begin(section)
        self.assertEqual(self.draft(section, {"1": "TRUE"}), 200)
        self.edit(section)
        if deleted:
            self.s.paper(section).unlink()
        reloaded = self.page(section)
        self.assertIn(STEM, reloaded)
        self.assertNotIn("EDITED", reloaded)
        if how != "manual":
            self.s.expire(section)
        if how == "late page":
            self.page(section, 302)
        elif how == "late draft":
            self.assertEqual(self.draft(section, {"1": "FALSE"}), 409)
        else:
            self.submit(section)
        self.assertEqual(self.score(section), (1, 1))

    @staticmethod
    def original(kind):
        from tests.exam_integrity_e2e_support import exam_payload

        return exam_payload(kind)

    def test_all_papers_stay_once_listening_begins(self):
        self.begin("listening")
        self.edit("reading")
        self.edit("writing")
        self.submit("listening")
        self.assertIn(STEM, self.page("reading"))
        self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))
        self.assertNotIn("EDITED", self.page("writing"))
        self.s.paper("writing").unlink()
        self.assertIn("quiet room", self.page("writing"))

    def test_edit_before_listening_begins_is_used(self):
        self.page("listening")
        self.edit("listening")
        self.edit("reading")
        self.assertIn("EDITED", self.page("listening"))
        self.post("start-listening")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (0, 1))
        self.assertIn("EDITED", self.page("reading"))

    def test_next_student_gets_the_edited_paper(self):
        self.begin("listening")
        self.edit("listening")
        with self.s.app.app_context():
            db.session.add(StudentProfile(full_name="Second Student"))
            exam = db.session.get(MockExam, self.s.exam_id)
            login = {"name": "Second Student", "pincode": exam.pincode}
            db.session.commit()
        url = self.s.client.post(f"/api/exam/{self.s.exam_id}/start", json=login).get_json()
        page = self.s.client.get(url["session_url"] + "/listening").get_data(as_text=True)
        self.assertIn("EDITED", page)
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_sitting_which_began_before_copies_existed(self):
        self.begin("listening")
        self.record().unlink()
        self.assertIn(STEM, self.page("listening"))
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))
        self.assertIn(STEM, self.page("reading"))  # the next section is bound as it opens
        self.edit("reading")
        self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))

    def test_lost_copy_is_never_replaced_by_an_edited_paper(self):
        self.begin("listening")
        with self.s.app.app_context():
            copy = papers._copy(papers.versions(self.row())["listening"])
        for damage in (copy.unlink, lambda: copy.write_text("{}")):
            damage()
            self.assertIn(STEM, self.page("listening"))  # still the same revision
        self.edit("listening")
        self.page("listening", 404)
        self.submit("listening", 404)
        with self.s.app.app_context():
            self.assertIsNone(self.row().listening_submitted_at)

    def test_damaged_copy_is_replaced_by_the_next_opening(self):
        self.page("listening")
        with self.s.app.app_context():
            copy = papers._copy(papers.versions(self.row())["listening"])
        copy.write_text("{}")
        self.page("listening")
        self.post("start-listening")
        self.edit("listening")
        self.submit("listening")
        self.assertEqual(self.score("listening"), (1, 1))

    def test_live_exam_goes_on_when_nothing_can_be_stored(self):
        with patch.object(papers, "_write", side_effect=OSError), self.assertLogs(level="ERROR"):
            self.begin("reading")
            self.assertEqual(self.draft("reading", {"1": "TRUE"}), 200)
            self.submit("reading")
        self.assertEqual(self.score("reading"), (1, 1))
        self.assertFalse(self.record().exists())

    def test_files_name_no_student_or_token(self):
        self.begin("listening")
        folder = self.s.root / "state/started"
        names = " ".join(str(path.relative_to(folder)) for path in folder.rglob("*"))
        self.assertNotIn(self.s.token, names + self.record().read_text())
        self.assertEqual(set(json.loads(self.record().read_text())), set(papers.SECTIONS))


if __name__ == "__main__":
    unittest.main()
