"""Study layout boundaries on the isolated practice runner and synthetic accounts."""

import json
import os
import re
import runpy
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from models import DictationBook, Task, VocabularyLearningFlow, db
from services.task_date_gate import beijing_today
from tests import test_practice_channel_isolation_app as channel

FLAG = "PRACTICE_APP_WORD_STUDY_V2_ENABLED"
GATES = (
    FLAG,
    "PRACTICE_APP_WORDS_V2_ENABLED",
    "PRACTICE_APP_LIBRARY_V2_ENABLED",
    "PRACTICE_APP_UI_V2_ENABLED",
)
HUB = "/practice/app/#words"
REVIEW = "/practice/vocabulary/review"
ENTRY = {"practice_return": HUB, "practice_source": "practice_library"}
DAILY = {"return_to": HUB}
ASSETS = ("data-word-study-v2", "word_study_v2.js", "word_study_v2.css")


class WordStudyConfigTest(unittest.TestCase):
    def test_only_literal_one_enables_the_new_view(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.py"
            config.write_bytes((channel.ROOT / "config.py").read_bytes())
            for raw in (None, "", "0", "true", "1 ", "1"):
                with patch.dict(os.environ, {} if raw is None else {FLAG: raw}, clear=True):
                    self.assertIs(getattr(runpy.run_path(str(config))["Config"], FLAG), raw == "1")


class WordStudyAppTest(channel._AppCase):
    def setUp(self):
        super().setUp()
        settings = self.config("w5_on")
        settings.update(dict.fromkeys(GATES, True))
        settings.update(PRACTICE_VOCABULARY_WEB_ENABLED=True, PRACTICE_APP_REVIEW_V2_ENABLED=False)
        overrides = patch.dict(self.app.config, settings)
        overrides.start()
        self.addCleanup(overrides.stop)
        with self.app.app_context():
            book = DictationBook(title="合成词汇", word_count=4, created_by=self.ids["teacher"])
            db.session.add(book)
            db.session.flush()
            self.book_id = book.id
            for key in ("w5", "plain", "both"):
                task = db.session.get(Task, self.tasks[key])
                task.category = "词汇"
                task.dictation_book_id = book.id
                task.vocabulary_goal = "reading"
                task.dictation_word_start = 1
                task.dictation_word_end = 4
            db.session.commit()
        self.addCleanup(self.clear_book)
        self.client = self.app.test_client()
        self.login("w5")
        self.path = f"/practice/vocabulary/tasks/{self.tasks['w5']}"

    def clear_book(self):
        with self.app.app_context():
            Task.query.filter(Task.id.in_(self.task_ids)).update({"dictation_book_id": None})
            DictationBook.query.filter_by(id=self.book_id).delete()
            db.session.commit()

    def login(self, key):
        with self.client.session_transaction() as session:
            session.clear()
            session["_user_id"] = str(self.ids[key])
            session["_fresh"] = True

    def change_task(self, **kwargs):
        with self.app.app_context():
            task = db.session.get(Task, self.tasks["w5"])
            for name, value in kwargs.items():
                setattr(task, name, value)
            db.session.commit()

    def page(self, path, args, *, new=False, headers=None, status=200):
        response = self.client.get(path, query_string=args, headers=headers or {})
        self.assertEqual(response.status_code, status)
        # The app-wide HTML policy is applied after the blueprint's API header.
        self.assertEqual(response.headers["Cache-Control"], "no-cache, no-store, must-revalidate")
        self.assertEqual(response.headers["Pragma"], "no-cache")
        self.assertEqual(response.headers["Expires"], "0")
        html = response.get_data(as_text=True)
        for asset in ASSETS:
            self.assertEqual(asset in html, new, asset)
        match = re.search(r'<script id="pv-boot"[^>]*>(.*?)</script>', html, re.DOTALL)
        self.assertIsNotNone(match)
        boot = json.loads(match[1])
        if new:
            self.assertIs(boot["study_v2"], True)
            self.assertEqual(boot["return_label"], "返回词汇中心")
        else:
            self.assertFalse("study_v2" in boot)
        return boot

    def test_eligible_task_retains_page_and_review_returns_to_hub(self):
        for suffix in ("", "-2", "-999999999"):
            target = HUB + suffix
            data = self.page(self.path, dict(ENTRY, practice_return=target), new=True)
            self.assertEqual(data["return_url"], target)
            self.assertEqual(data["task_id"], self.tasks["w5"])
        review = self.page(REVIEW, DAILY, new=True)
        self.assertIs(review["review_only"], True)
        self.assertEqual(review["return_url"], HUB)
        with self.app.app_context():
            self.assertFalse(
                VocabularyLearningFlow.query.filter_by(task_id=self.tasks["w5"]).count()
            )

    def test_off_preserves_2f1_return_and_task_data(self):
        active = self.page(self.path, ENTRY, new=True)
        review = self.page(REVIEW, DAILY, new=True)
        del self.app.config[FLAG]
        baseline = self.page(self.path, ENTRY)
        old_review = self.page(REVIEW, DAILY)
        self.assertEqual(old_review["return_url"], HUB)
        self.assertEqual(old_review["return_label"], "返回词汇中心")
        for key in ("study_v2", "return_url", "return_label"):
            active.pop(key)
        review.pop("study_v2")
        self.assertTrue(active == baseline)
        self.assertTrue(review == old_review)

    def test_requires_each_existing_pilot_switch(self):
        for key in (*GATES, "PRACTICE_DESK_ENABLED", "PRACTICE_INSTALL_ENABLED"):
            for value in (False, None, 1, "1"):
                with self.subTest(key=key, value=value), patch.dict(self.app.config, {key: value}):
                    self.page(self.path, ENTRY)
                    self.page(REVIEW, DAILY)
        with patch.dict(self.app.config, PRACTICE_VOCABULARY_WEB_ENABLED=False):
            self.page(self.path, ENTRY, status=403)
            self.page(REVIEW, DAILY, status=403)

    def test_old_entry_points_unchanged(self):
        self.page(self.path, {})
        self.page(self.path, dict(ENTRY, practice_return="/practice/app/#tasks"))
        self.page(self.path, dict(ENTRY, practice_return="/practice"))
        self.page(REVIEW, {})
        own_task = self.page(REVIEW, {"return_to": self.path})
        self.assertEqual(own_task["return_url"], self.path)
        self.assertEqual(own_task["return_label"], "返回原任务")

    def test_only_single_unambiguous_hub_coordinates(self):
        for suffix in ("-", "-0", "-02", "-1234567890", "-2?x=1", "/other", "more"):
            self.page(self.path, dict(ENTRY, practice_return=HUB + suffix))
        self.page(self.path, {"practice_return": HUB})
        self.page(self.path, {"practice_source": "practice_library"})
        self.page(self.path, dict(ENTRY, practice_source="other"))
        self.page(self.path, dict(ENTRY, practice_source=["practice_library"] * 2))
        self.page(self.path, dict(ENTRY, practice_return=[HUB, HUB]))
        self.page(REVIEW, {"return_to": [HUB, HUB]})
        self.page(REVIEW, {"return_to": HUB + "-2"})
        for extra in ({"layout": "classic"}, {"embed": "1"}, {"practice_exit": "/practice"}):
            self.page(self.path, dict(ENTRY, **extra))
            self.page(REVIEW, dict(DAILY, **extra))

    def test_non_trial_and_other_channels_do_not_receive_study_assets(self):
        for headers in ({"User-Agent": "MicroMessenger/8 miniProgram"}, self.bearer("w5")):
            self.page(self.path, ENTRY, headers=headers)
            self.page(REVIEW, DAILY, headers=headers)
        with patch.dict(self.app.config, PRACTICE_CLASSROOM_CHECK=lambda: True):
            self.page(self.path, ENTRY)
            self.page(REVIEW, DAILY)
        self.login("plain")
        self.page(f"/practice/vocabulary/tasks/{self.tasks['plain']}", ENTRY)
        self.page(REVIEW, DAILY)
        self.login("teacher")
        self.page(self.path, ENTRY, status=403)
        self.page(REVIEW, DAILY, status=403)

    def test_owned_task_rules_still_decide_visibility(self):
        self.page(f"/practice/vocabulary/tasks/{self.tasks['both']}", ENTRY, status=404)
        self.page(f"/practice/vocabulary/tasks/{self.tasks['desktop']}", ENTRY, status=404)
        self.change_task(practice_student_id=self.profile_ids[0])
        self.page(self.path, ENTRY)
        self.change_task(vocabulary_goal=None)
        self.page(self.path, ENTRY, status=409)

    def test_date_limits_and_completed_receipt(self):
        for days in (-14, 7):
            self.change_task(date=(beijing_today() + timedelta(days=days)).isoformat())
            self.assertIs(self.page(self.path, ENTRY)["access"]["read_only"], True)
        self.change_task(date=beijing_today().isoformat(), status="in_progress")
        self.page(self.path, ENTRY, new=True)
        self.change_task(status="done")
        receipt = self.page(self.path, ENTRY, new=True)
        self.assertEqual(receipt["access"]["task_date_state"], "completed")
        self.assertIs(receipt["access"]["can_write"], False)
