"""A paused-page check must never be usable as a reading authorization."""

import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)]
from retain.test_retain import rows
from shelf.test_shelf import binding
from taskcare import test_taskcare as old
from taskcare.service import create_app

PROBE = {"sessionOnly": True}


class PauseTest(unittest.TestCase):
    base = old.CareTest
    setUp, tearDown, start = base.setUp, base.tearDown, base.start
    ok, denied, reject = base.ok, base.denied, base.reject
    login, catalog, post, choose = base.login, base.catalog, base.post, base.choose
    study, write = base.study, base.write

    def probe(self):
        return self.client.post("/check", json=PROBE)

    def test_explicit_host_session_and_exact_input(self):
        self.assertFalse(list(create_app(self.lab, "zh").url_map.iter_rules()))
        self.denied(self.probe())
        self.login()
        self.assertEqual(self.ok(self.probe()), {"signedIn": True})
        for value in (False, 1, "true", None):
            self.reject(self.client.post("/check", json={"sessionOnly": value}))
        for route in ("/change", "/retain", "/review", "/study"):
            self.reject(self.client.post(route, json=PROBE))
        self.ok(self.client.post("/logout", json={}))
        self.denied(self.probe())

    def test_no_selection_rotation_receipt_or_progress_change(self):
        self.login()
        self.choose("keep")
        book = self.study()
        self.write(book, "select", id="s16")
        before = rows(self.path)
        receipt = self.post("/check", book, revision=0)
        self.assertIn("receipt", receipt)
        self.assertEqual(self.ok(self.probe()), {"signedIn": True})
        self.assertEqual(self.post("/check", book, revision=0), receipt)
        home = self.catalog()
        self.reject(self.client.post("/check", json=binding(home) | PROBE))
        self.assertEqual(self.ok(self.probe()), {"signedIn": True})
        again = self.post("/study", home, passage=book["passage"])
        self.assertEqual(again["state"], book["state"])
        self.assertEqual(rows(self.path), before)

    def test_identity_still_checked_while_storage_is_down(self):
        for lang in ("zh", "en"):
            with self.subTest(lang=lang):
                self.login(lang=lang)
                self.lab.fault(lang, "read")
                self.assertEqual(self.probe().status_code, 503)
                if lang == "zh":
                    self.lab.expire(lang)
                else:
                    self.lab.exam("a", True)
                self.denied(self.probe())
                self.lab.fault(lang, "restore")
                self.denied(self.probe())
