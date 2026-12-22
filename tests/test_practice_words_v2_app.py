"""PWA-2F.1. Use the practice-web-batch1 private SQLite runner and synthetic users."""

import os
import runpy
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from models import StudentSavedWord, db
from tests import test_practice_channel_isolation_app as channel

API = "/api/practice/app/words"
LEGACY = "/api/practice/saved-words"
FLAG = "PRACTICE_APP_WORDS_V2_ENABLED"
GATES = (FLAG, "PRACTICE_APP_UI_V2_ENABLED", "PRACTICE_APP_LIBRARY_V2_ENABLED")


class WordsConfigTest(unittest.TestCase):
    def test_only_literal_one_enables_it(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.py"
            config.write_bytes((channel.ROOT / "config.py").read_bytes())
            for raw in (None, "", "0", "true", "1 ", "1"):
                with patch.dict(os.environ, {} if raw is None else {FLAG: raw}, clear=True):
                    self.assertIs(getattr(runpy.run_path(str(config))["Config"], FLAG), raw == "1")


class WordsAppTest(channel._AppCase):
    def setUp(self):
        super().setUp()
        settings = self.config("w5_on")
        settings.update(dict.fromkeys(GATES, True))
        settings.update(PRACTICE_VOCABULARY_WEB_ENABLED=False, PRACTICE_APP_REVIEW_V2_ENABLED=False)
        overrides = patch.dict(self.app.config, settings)
        overrides.start()
        self.addCleanup(overrides.stop)
        self.addCleanup(self.clear_words)
        self.client = self.app.test_client()
        self.login("w5")

    def clear_words(self):
        with self.app.app_context():
            StudentSavedWord.query.filter(StudentSavedWord.student_id.in_(self.user_ids)).delete()
            db.session.commit()

    def login(self, key):
        with self.client.session_transaction() as session:
            session.clear()
            session["_user_id"] = str(self.ids[key])
            session["_fresh"] = True

    def save(self, *entries, owner="w5", archived=False):
        # Identical timestamps exercise the pagination tie-break.
        stamp = datetime(2026, 12, 20)
        with self.app.app_context():
            for word, translation, source in entries:
                db.session.add(
                    StudentSavedWord(
                        student_id=self.ids[owner],
                        word_display=word,
                        word_norm=word.lower(),
                        translation=translation,
                        source_kind=source,
                        source_ref="internal-material-reference",
                        note="internal-note",
                        archived_at=stamp if archived else None,
                        updated_at=stamp,
                    )
                )
            db.session.commit()

    def words(self, **params):
        response = self.client.get(API, query_string=params)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        return response.get_json()

    def test_each_gate_is_required_and_only_app_entry_gets_assets(self):
        marker = b"desk_v2_words.js"
        self.assertIn(marker, self.client.get("/practice/app/").data)
        for url in ("/practice", "/practice?layout=classic", "/listening/tests", "/reading/tests"):
            self.assertNotIn(marker, self.client.get(url).data)
        for gate in (*GATES, "PRACTICE_INSTALL_ENABLED", "PRACTICE_DESK_ENABLED"):
            for value in (False, None, "1", 1):
                with (
                    self.subTest(gate=gate, value=value),
                    patch.dict(self.app.config, {gate: value}),
                ):
                    self.assertEqual(self.client.get(API).status_code, 403)
                    self.assertNotIn(marker, self.client.get("/practice/app/").data)
        with patch.dict(self.app.config):
            del self.app.config[FLAG]
            self.assertEqual(self.client.get(API).status_code, 403)
            self.assertNotIn(marker, self.client.get("/practice/app/").data)

    def test_excludes_classroom_classic_native_ua_and_ineligible_accounts(self):
        self.assertEqual(self.client.get(API + "?layout=classic").status_code, 403)
        with patch.dict(self.app.config, PRACTICE_CLASSROOM_CHECK=lambda: True):
            self.assertEqual(self.client.get(API).status_code, 403)
        mini = {"User-Agent": "MicroMessenger miniProgram"}
        self.assertNotIn(b"desk_v2_words.js", self.client.get("/practice/app/", headers=mini).data)
        for headers in (mini, self.bearer("w5")):
            self.assertEqual(self.client.get(API, headers=headers).status_code, 403)
        for name in ("plain", "teacher"):
            self.login(name)
            self.assertEqual(self.client.get(API).status_code, 403)
        self.assertEqual(self.app.test_client().get(API).status_code, 403)

    def test_only_own_current_words_and_public_source_labels(self):
        self.save(("Echo", None, "listening_test"))
        self.save(("Old", None, "manual"), archived=True)
        self.save(("Other", "别的", "reading_test"), owner="both")
        owner = self.client.get("/api/practice/identity").get_json()["owner_key"]
        self.assertTrue(owner)
        self.assertEqual(
            self.words(),
            {
                "total": 1,
                "filtered": 1,
                "page": 1,
                "pages": 1,
                "review_enabled": False,
                "owner_key": owner,
                "words": [{"word": "Echo", "meaning": None, "source": "listening"}],
            },
        )
        self.login("both")
        result = self.words()
        self.assertNotEqual(result["owner_key"], owner)
        self.assertEqual(result["total"], 1)
        self.assertEqual(
            result["words"], [{"word": "Other", "meaning": "别的", "source": "reading"}]
        )

    def test_search_is_literal_and_both_kinds_of_material_have_the_same_labels(self):
        self.save(
            ("Echo", "回声", "listening_test"),
            ("Heard", "听到", "listening_jijing"),
            ("Above", "上面", "reading_test"),
            ("Below", "下面", "reading_jijing"),
            ("Manual", None, "manual"),
            ("Older", "下划线_", None),
            ("Percent", "50%", "unmapped"),
        )
        for source, expected in (
            ("listening", ["Heard", "Echo"]),
            ("reading", ["Below", "Above"]),
            ("other", ["Percent", "Older", "Manual"]),
        ):
            data = self.words(source=source)
            self.assertEqual((data["total"], data["filtered"]), (7, len(expected)))
            self.assertEqual([item["word"] for item in data["words"]], expected)
            self.assertTrue(all(item["source"] == source for item in data["words"]))
        for q, word in (("  eCH  ", "Echo"), ("上面", "Above"), ("%", "Percent"), ("_", "Older")):
            self.assertEqual([item["word"] for item in self.words(q=q)["words"]], [word])
        self.assertEqual(self.words(source="reading", q="下")["filtered"], 1)
        self.assertEqual(self.words(source="listening", q="下")["words"], [])

    def test_page_boundaries_and_filter_before_paging(self):
        empty = self.words(page=2)
        self.assertEqual(
            (empty["page"], empty["pages"], empty["total"], empty["words"]), (1, 1, 0, [])
        )
        names = [f"item{i:02}" for i in range(21)]
        self.save(*[(name, None, "reading_test") for name in names], ("Other", None, "manual"))
        first = self.words(source="reading")
        self.assertEqual((first["total"], first["filtered"], first["pages"]), (22, 21, 2))
        self.assertEqual(len(first["words"]), 20)
        second = self.words(source="reading", page=2)
        self.assertEqual(second, self.words(source="reading", page=999))
        self.assertEqual([w["word"] for w in first["words"] + second["words"]], names[::-1])
        self.assertEqual(self.words(q="item00")["words"], second["words"])
        missing = self.words(q="absent", page=3)
        self.assertEqual((missing["total"], missing["filtered"], missing["pages"]), (22, 0, 1))

    def test_invalid_params_are_rejected(self):
        for value in ("-1", "0", "1.0", "x", "9" * 40):
            self.assertEqual(self.client.get(API, query_string={"page": value}).status_code, 400)
        for args in (
            {"source": "reading_test"},
            {"q": "a" * 81},
            {"q": "a\x00b"},
            {"q": ["one", "two"]},
            {"student_id": self.ids["both"]},
        ):
            response = self.client.get(API, query_string=args)
            self.assertEqual(response.status_code, 400)
            self.assertTrue(response.cache_control.no_store)

    def test_legacy_endpoint_and_review_flag_unchanged(self):
        self.save(("Alpha", "开端", "reading_test"))
        for enabled in (True, False):
            with patch.dict(self.app.config, PRACTICE_VOCABULARY_WEB_ENABLED=enabled):
                self.assertIs(self.words()["review_enabled"], enabled)
                for active in (True, False):
                    with patch.dict(self.app.config, {FLAG: active}):
                        self.assertEqual(
                            self.client.get(LEGACY).get_json(),
                            {
                                "words": [{"word": "Alpha", "meaning": "开端"}],
                                "review_enabled": enabled,
                                "more": False,
                            },
                        )

    def test_review_return_only_for_explicit_words_entry_and_current_pilot(self):
        page = "/practice/vocabulary/review"
        words = "/practice/app/#words"
        entry = page + "?return_to=%2Fpractice%2Fapp%2F%23words"
        fallback = "/practice#practiceAssignedTasks"

        def check(response, target=fallback, status=200):
            self.assertEqual(response.status_code, status)
            html = response.get_data(as_text=True)
            self.assertIn(f'href="{target}" data-practice-back', html)
            self.assertEqual("返回词汇中心" in html, target == words)

        check(self.client.get(entry), status=403)
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
        check(self.client.get(entry), words)
        check(self.client.get(page))
        check(self.client.get(page, query_string={"return_to": "/practice"}), "/practice")
        for supplied in (words + "-2", words + "?q=a", [words, words], [words, "/practice"]):
            check(self.client.get(page, query_string={"return_to": supplied}))
        check(self.client.get(entry + "&layout=classic"))
        check(self.client.get(entry, headers={"User-Agent": "MicroMessenger miniProgram"}))
        check(self.client.get(entry, headers=self.bearer("w5")))
        for gate in (*GATES, "PRACTICE_INSTALL_ENABLED", "PRACTICE_DESK_ENABLED"):
            with self.subTest(gate=gate), patch.dict(self.app.config, {gate: False}):
                check(self.client.get(entry))
        self.login("plain")
        check(self.client.get(entry))
