"""Verify initial, submitted and cross-channel assigned papers on synthetic files."""

import base64
import hashlib
import re
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import session

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_lab
from clip_lab import MISSES, PAGE, RECEIPT, Bench, lab

from api import desktop_listening
from models import PracticeRound, Task, db
from services import desktop_listening_images as images

PNG = runpy.run_path(str(lab.ROOT / "tests/desktop_listening_locate_fixture.py"))["FIGURE"]
URI = b"data:image/png;base64," + base64.b64encode(PNG)


class Intake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=lab.WORK)
        self.addCleanup(tmp.cleanup)
        self.d = Bench(Path(tmp.name))
        self.group = self.d.section["groups"][0]

    def add_map(self):
        key = self.d.paper["id"] + "_s2"
        self.d.section["id"] = key
        self.local = "listening_tests/images/" + key + "_1.png"
        self.group.update(type=7, group_id=101, img_local=self.local)
        path = self.d.audio.parent / self.local
        path.parent.mkdir(parents=True)
        path.write_bytes(PNG)
        pin = (101, hashlib.sha256(PNG).hexdigest())
        self.enterContext(patch.dict(images.APPROVED, {key: pin}))
        return path

    def summary(self, supported=True):
        headers = {"X-StudyTracker-Listening": "1"} if supported else {}
        with self.d.app.test_request_context("/api/practice/tasks", headers=headers):
            session["_user_id"] = "1"
            return desktop_listening.summary(db.session.get(Task, 8)).get("desktop_listening")

    def version(self, page):
        response = self.d.get(page)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        self.assertEqual(response.data.count(URI), 1)
        for value in (b"Monday", b"harbour", b"aliyuncs.com", self.local.encode(), b"other.png"):
            self.assertNotIn(value, response.data)
        return re.search(rb'"material_version":\s*"([a-f0-9]{64})"', response.data)[1].decode()

    def test_added_paths_and_versioned_personal_receipt(self):
        d = self.d
        name = "ielts12_test8"
        page = PAGE.replace(d.paper["id"], name)
        d.paper["id"] = name
        with d.app.app_context():
            db.session.get(Task, 8).listening_exercise_id = name
            db.session.commit()
        self.add_map()
        self.assertIsNone(self.summary(False))
        version = self.version(page)
        self.assertEqual(self.summary(), dict(material=name, scope=2, version=version))
        with patch.object(clip_lab, "PAGE", page):
            first = d.post(material_version=version)
        again = d.get(page + "/submission")
        for response in first, again:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json["review"])
            self.assertEqual(set(response.json["answer_clips"]), {"q11", "q12", "q13", "q14"})
            self.assertEqual(response.json["submission"]["answers"], MISSES)
            self.assertEqual(response.json["material_version"], version)
            self.assertNotIn(URI, response.data)
            self.assertNotIn(self.local.encode(), response.data)
        self.assertEqual(self.version(page), version)
        self.assertEqual(again.json["attempt_id"], first.json["attempt_id"])
        self.assertEqual(d.get(page, client=d.login(2)).status_code, 403)
        self.assertEqual(d.get(PAGE).status_code, 403)
        self.assertNotIn(URI, d.get(page, marker=False).data)

    def test_sibling_channel_can_reopen_the_same_round_but_never_a_replacement_image(self):
        d = self.d
        path = self.add_map()
        version = self.version(PAGE)
        # The existing ordinary submission handler uses its own synthetic assignment link.
        with d.app.app_context():
            db.session.get(Task, 8).listening_access_token = "fixture"
            db.session.commit()
        body = dict(task_id=8, token="fixture", answers=MISSES, duration_seconds=5, round_id="web")
        with d.app.test_request_context("/", method="POST", json=body):
            session["_user_id"] = "1"
            attempt = clip_lab.submit(d.paper["id"]).json["attempt_id"]
        data = d.get(RECEIPT).json
        self.assertEqual(self.version(PAGE), version)
        self.assertEqual(data["attempt_id"], attempt)
        self.assertEqual(data["material_version"], version)
        self.assertTrue(data["review"])
        self.assertIn("q11", data["answer_clips"])
        self.assertNotIn("score_only", self.summary())
        path.write_bytes(PNG + b"changed")
        self.assertTrue(self.summary()["score_only"])
        self.assertNotIn(URI, d.get(PAGE).data)
        self.assertIsNone(d.get(RECEIPT).json["review"])
        self.assertEqual(d.get(PAGE + "/audio/" + version).status_code, 403)
        with d.app.app_context():
            self.assertEqual(PracticeRound.query.one().attempt_id, attempt)

    def test_missing_unapproved_or_redirected_image_never_opens_or_submits(self):
        d = self.d
        path = self.add_map()
        version = self.version(PAGE)
        for fields in (
            dict(img_local=""),
            dict(img_local="https://example.invalid/p.png"),
            dict(img_local="listening_tests/images/ielts18_test3_s1_1.png"),
            dict(img_url="https://example.invalid/p.png"),
            dict(image_src="data:image/png;base64,AA=="),
            dict(group_id=99),
        ):
            with self.subTest(fields=fields), patch.dict(self.group, fields):
                self.assertIsNone(self.summary())
                self.assertEqual(d.get(PAGE).status_code, 403)
        path.unlink()
        self.assertEqual(d.get(PAGE).status_code, 403)
        self.assertEqual(d.post(material_version=version).status_code, 403)
        other = path.with_name("other.png")
        other.write_bytes(PNG)
        path.symlink_to(other)
        self.assertIsNone(self.summary())
        self.assertEqual(d.get(PAGE).status_code, 403)
        with d.app.app_context():
            self.assertEqual(PracticeRound.query.count(), 0)
