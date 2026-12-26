import base64
import json
import os
import sys
from pathlib import Path

from jinja2 import FileSystemLoader

from services.question_type_assignments import assignment_url, create_assignment
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_question_type_practice_routes import (
    TASK_TYPE,
    QuestionTypePracticeAttempt,
    QuestionTypePracticeRouteTest,
    StudentProfile,
    beijing_today,
    db,
)


def emit(**values):
    print("BRIDGE " + json.dumps(values), flush=True)


class Migration(QuestionTypePracticeRouteTest):
    def test_migration(self):
        kind = os.environ.get("SUBJECT", "reading")
        snapshot = dict(
            task_type=TASK_TYPE,
            subject=kind,
            standard_type="judgment" if kind == "reading" else "completion",
            pace="training",
            snapshot_hash="synthetic",
            group_ids=["g1"],
            question_count=1,
            payload=exam_payload(kind),
        )
        with self.app.app_context():
            profile = StudentProfile.query.first()
            task = create_assignment(
                profile=profile,
                snapshot=snapshot,
                creator_id=self.staff_id,
                due_date=beijing_today().isoformat(),
                planned_minutes=15,
            )
            db.session.commit()
            url = assignment_url(task)
        self._login_student()
        emit(path=url)
        for line in sys.stdin:
            r = json.loads(line)
            if r.get("stop"):
                break
            if "old" in r:
                base = Path.cwd() / "old" if r["old"] else Path.cwd()
                self.app.jinja_env.loader = FileSystemLoader(str(base / "templates"))
                self.app.jinja_env.cache.clear()
                self.app.static_folder = str(base / "static")
                emit(ok=True)
                continue
            if r.get("result"):
                with self.app.app_context():
                    row = QuestionTypePracticeAttempt.query.one()
                    emit(answers=json.loads(row.answers_json))
                continue
            resp = self.client.open(
                r["url"], method=r["method"], data=r.get("body"), content_type=r.get("type")
            )
            emit(
                body=base64.b64encode(resp.get_data()).decode(),
                status=resp.status_code,
                type=resp.content_type,
                location=resp.headers.get("Location"),
            )
