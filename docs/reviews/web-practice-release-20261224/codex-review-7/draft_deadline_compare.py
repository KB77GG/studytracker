"""Run in the synthetic f1160de9 export or a candidate root. File-backed SQLite, no app.py."""

import json
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from flask import has_request_context, request
from sqlalchemy import event
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path.cwd()))
from api import question_type_practice as routes
from models import QuestionTypePracticeAttempt, db
from tests import test_question_type_drafts as base


class Deadline(base.BusyTest):
    def test_writing_when_time_runs_out(self):
        def save(number, value):
            body = {"answers": {"1": value}, "browser": "synthetic", "save": number}
            client = self.app.test_client()
            data = client.get(self.draft).get_json()
            if "version" in data:
                body.update(page="a", base=data["version"])
            return client.put(self.draft, json=body)

        self.assertEqual(save(1, "FALSE").status_code, 200)
        with self.app.app_context():
            until = datetime.utcnow() + timedelta(seconds=0.55)
            QuestionTypePracticeAttempt.query.one().deadline_at = until
            db.session.commit()
        ready, release, grading = (threading.Event() for _ in range(3))
        grade = routes._grade

        def pause_after_update(session, context):
            if has_request_context() and request.method == "PUT":
                ready.set()
                if not release.wait(4):
                    raise AssertionError("timeout waiting to release the save")

        def watch_grade(*args):
            grading.set()
            return grade(*args)

        answers = {"1": "TRUE"}
        url = self.draft.replace("/draft?", "/submit?")
        event.listen(Session, "after_flush", pause_after_update)
        self.addCleanup(event.remove, Session, "after_flush", pause_after_update)
        with patch.object(routes, "_grade", watch_grade), ThreadPoolExecutor(2) as pool:
            saving = pool.submit(save, 2, "TRUE")
            self.assertTrue(ready.wait(2))
            self.assertLess(datetime.utcnow(), until)
            time.sleep(max(0.0, (until - datetime.utcnow()).total_seconds()) + 0.03)
            submit = pool.submit(self.app.test_client().post, url, json={"answers": answers})
            overlapped = grading.wait(0.4)
            release.set()
            saved, final = saving.result(), submit.result()
        with self.app.app_context():
            row = QuestionTypePracticeAttempt.query.one()
            seen = (
                saved.status_code,
                final.status_code,
                json.loads(row.answers_json),
                row.correct_count,
            )
            print("graded before final save committed:", overlapped, "PUT, POST, stored, correct:", seen)
            self.assertEqual(seen, (200, 200, answers, 1))


for name in dir(base.BusyTest):
    if name.startswith("test_"):
        setattr(Deadline, name, None)

if __name__ == "__main__":
    unittest.main()
