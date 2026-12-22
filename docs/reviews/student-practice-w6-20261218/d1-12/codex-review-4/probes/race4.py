import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime
from unittest.mock import patch

from models import db
from services import mock_exam_sitting as sitting
from tests import test_mock_exam_paper_copy as web


class Web(web.WebPaperTest):
    def test_web(self):
        self.begin("reading")
        self.assertEqual(self.draft("reading", {"1": "FALSE"}), 200)
        self.s.expire("reading", 0.5)
        with self.s.app.app_context():
            path, expires, replies = db.engine.url.database, self.row().reading_deadline_at, []

        def ms():
            return round((datetime.utcnow() - expires).total_seconds() * 1000)

        def call(how):
            if how == "submit":
                r = self.submit("reading")
                code = r.get("auto_submitted")
            else:
                code = self.draft("reading", {"1": "TRUE"})
            replies.append((how, "result", code))

        original = sitting.begin_write

        def observer():
            who = threading.current_thread().name
            replies.append((who, "wait", ms()))
            original()
            replies.append((who, "held", ms()))

        with patch.object(sitting, "begin_write", observer):
            with closing(sqlite3.connect(path, isolation_level=None)) as other:
                other.execute("BEGIN IMMEDIATE")
                t1 = threading.Thread(name="draft", target=call, args=("draft",))
                t2 = threading.Thread(name="submit", target=call, args=("submit",))
                t1.start()
                time.sleep(0.55)
                t2.start()
                time.sleep(0.02)
                other.execute("ROLLBACK")
            t1.join()
            t2.join()
        with self.s.app.app_context():
            r = self.row()
            print(
                "WEB", replies, r.reading_auto_submitted, r.reading_answers_json, r.reading_correct
            )
