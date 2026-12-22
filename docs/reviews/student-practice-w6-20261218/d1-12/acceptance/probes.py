"""Review probe for R3. Prints what the server recorded."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from models import MockExamSession, db
from services import exam_integrity as service
from tests import test_practice_desktop_exam_app as src


class Probe(src.Exam):
    def ready(self):
        with self.app.app_context():
            service.set_policy(self.exam, "enforce", max_leaves=3)
        self.reading()
        with self.app.app_context():  # the subject began a while ago; events may predate now
            db.session.get(MockExamSession, self.sid).reading_started_at -= timedelta(seconds=900)
            db.session.commit()

    def test_d112_d_paper_edited_during_the_exam(self):
        """Fails closed, but does the student ever get a result?"""
        self.ready()
        self.post("save", answers={"q1": "kept"})
        path = Path(self.app.static_folder) / "reading_tests" / (self.r["id"] + ".json")
        paper = json.loads(path.read_text())
        paper["edited"] = 1
        path.write_text(json.dumps(paper))
        blocked = self.client.post(
            f"{self.path}/reading/save",
            base_url=src.LAB,
            headers=self.headers,
            json={"page": "b" * 32, "answers": {"q1": "later"}},
        )
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            row.reading_deadline_at = datetime.utcnow() - timedelta(seconds=1)
            db.session.commit()
        late = self.client.post(
            f"{self.path}/reading/expire",
            base_url=src.LAB,
            headers=self.headers,
            json={"page": "b" * 32},
        )
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            print(
                "\nPAPER_EDITED save",
                blocked.status_code,
                "expire",
                late.status_code,
                late.json.get("error"),
                row.status,
                row.reading_answers_json,
            )


def load_tests(loader, tests, pattern):
    return loader.suiteClass(Probe(n) for n in dir(Probe) if n.startswith("test_d112_"))
