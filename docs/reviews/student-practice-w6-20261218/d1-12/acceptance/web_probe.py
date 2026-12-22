"""The five web findings as observations. Runs on code before and after the fix alike.

Copy it to tests/test_d112_web_probe.py of the tree to observe, then
``bash acceptance/run.sh units tests.test_d112_web_probe``. Synthetic papers and accounts only.
"""

import json
import re
import unittest
from unittest.mock import patch

from models import MockExamReview, MockExamSession, db
from services import cambridge_answer_corrections as corrections
from services import mock_exam_paper_copy as papers
from tests.exam_integrity_e2e_support import IntegritySandbox

OLD = hasattr(papers, "_record")  # files before, database rows after


class Probe(unittest.TestCase):
    def setUp(self):
        self.s = IntegritySandbox(library=True)
        self.addCleanup(self.s.close)
        self.s.login()

    def seen(self, expected, value, what):
        print(f"PROBE {'ok ' if value in expected else 'BAD'} {what}: {value}")
        self.assertIn(value, expected)

    def page(self, section, client=None):
        response = (client or self.s.client).get(f"{self.s.process_url}/{section}")
        found = re.search(r"const examContext = (.+);", response.get_data(as_text=True))
        return response, json.loads(found[1])["start_url"] if found else None

    def start(self, url):
        return self.s.client.post(url, json={}).status_code

    def submit(self, section):
        url = f"{self.s.api_url}/submit-{section}"
        return self.s.client.post(url, json={"answers": {"1": "TRUE"}}).status_code

    def edit(self, section, title="EDITED"):
        paper = json.loads(self.s.paper(section).read_text())
        if section == "writing":
            paper["tasks"][0]["prompt"] = title
        else:
            unit = paper["sections" if section == "listening" else "passages"][0]
            unit["groups"][0]["questions"][0].update(title=title, answer="FALSE")
        self.s.paper(section).write_text(json.dumps(paper))

    def row(self):
        return db.session.get(MockExamSession, self.s.session_id)

    def score(self, section):
        with self.s.app.app_context():
            row = self.row()
            return f"{getattr(row, section + '_correct')}/{getattr(row, section + '_total')}"

    def reading(self):
        self.start(self.page("listening")[1])
        self.submit("listening")
        self.page("reading")

    def unwritable(self):
        if OLD:
            return patch.object(papers, "_write", side_effect=OSError("disk full"))
        return patch.object(papers, "bind", side_effect=OSError("disk full"))

    def test_w1_lost_record(self):
        self.reading()
        with self.s.app.app_context():
            if OLD:
                papers._record(self.row()).unlink()
            else:
                db.session.delete(papers.binding(self.row()))
                db.session.commit()
        self.edit("reading")
        self.submit("reading")
        self.seen(["1/1", "None/None"], self.score("reading"), "W1 record lost, then edited")

    def test_w1_first_write_failed(self):
        with self.unwritable(), patch.object(self.s.app.logger, "exception"):
            started = self.start(self.page("listening")[1])
        if started != 200:
            return self.seen([503], started, "W1 papers not kept, start refused")
        self.edit("listening")
        self.submit("listening")
        self.seen(["1/1"], self.score("listening"), "W1 papers not kept, then edited")

    def test_w2_older_page_starts(self):
        url = self.page("listening")[1]
        self.edit("listening")
        self.page("listening")
        started = self.start(url)
        self.submit("listening")
        self.seen(["409 None/None"], f"{started} {self.score('listening')}", "W2 older page")

    def test_w2_late_preview(self):
        load, done = self.s.module._load_listening_test_payload, []

        def slow(test_id):
            paper = load(test_id)
            if not done:
                done.append(True)
                self.edit("listening")
                self.start(self.page("listening")[1])
            return paper

        with patch.object(self.s.module, "_load_listening_test_payload", side_effect=slow):
            self.page("listening", self.s.app.test_client())
        url = f"{self.s.api_url}/submit-listening"
        self.s.client.post(url, json={"answers": {"1": "FALSE"}})
        self.seen(["1/1"], self.score("listening"), "W2 right answer to the newer paper")

    def test_w3_corrections(self):
        rules = {"synthetic-listening": {"questions": {"1": {"answer": "FALSE"}}}}
        self.start(self.page("listening")[1])
        with patch.object(corrections, "_load_answer_corrections", return_value=rules):
            self.submit("listening")
        self.seen(["1/1"], self.score("listening"), "W3 answers corrected during the exam")

    def test_w4_reviews(self):
        self.reading()
        self.submit("reading")
        self.page("writing")
        essays = {"essay_task1": "One.", "essay_task2": "Two."}
        self.s.client.post(self.s.api_url + "/submit-writing", json=essays)
        for section in ("listening", "reading", "writing"):
            self.edit(section)
        teacher = self.s.app.test_client()
        with teacher.session_transaction() as session:
            session.update(_user_id=str(self.s.teacher_id), _fresh=True)
        detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
        shown = {}
        for name, client, url in (
            ("student result", self.s.client, self.s.process_url + "/result"),
            ("student review", self.s.client, self.s.process_url + "/review"),
            ("student paper", self.s.client, self.s.process_url + "/review/reading"),
            ("teacher detail", teacher, detail),
            ("teacher editor", teacher, detail + "/review/open"),
        ):
            page = client.get(url, follow_redirects=True).get_data(as_text=True)
            shown[name] = "edited" if "EDITED" in page else "original"
        with self.s.app.app_context():
            assert MockExamReview.query.count() == 1
        for name, value in shown.items():
            print(f"PROBE     W4 {name}: {value}")
        self.seen([["original"] * 5], list(shown.values()), "W4 all reviews")

    def test_w5_withdrawn_paper(self):
        self.page("listening")
        self.s.paper("listening").unlink()
        self.seen([404], self.page("listening")[0].status_code, "W5 withdrawn before the start")


if __name__ == "__main__":
    unittest.main()
