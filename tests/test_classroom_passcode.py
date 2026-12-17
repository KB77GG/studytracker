"""Classroom passcode guessing is slowed per client address; Flask only, no app import."""

import unittest
from unittest.mock import patch

from flask import Flask

from services import classroom_passcode as gate


class ClassroomPasscodeTest(unittest.TestCase):
    def setUp(self):
        gate.reset()
        self.addCleanup(gate.reset)
        self.app = Flask(__name__)

    def request(self, remote="127.0.0.1", forwarded=None):
        headers = {"X-Forwarded-For": forwarded} if forwarded else {}
        return self.app.test_request_context(
            "/classroom", method="POST", headers=headers, environ_base={"REMOTE_ADDR": remote}
        )

    def fail(self, times, now, **client):
        with self.request(**client), self.assertLogs(self.app.logger, "WARNING") as logs:
            for _ in range(times):
                gate.record_failure(now)
        self.assertEqual(len(logs.records), times)

    def is_locked(self, now, **client):
        with self.request(**client):
            return gate.locked(now)

    def test_proxy_appended_address_is_the_key(self):
        with self.request(forwarded="198.51.100.7, 203.0.113.9"):
            self.assertEqual(gate.client_key(), "203.0.113.9")
        with self.request(remote="192.0.2.4", forwarded="203.0.113.9"):
            self.assertEqual(gate.client_key(), "192.0.2.4")
        with self.request():
            self.assertEqual(gate.client_key(), "127.0.0.1")

    def test_limit_applies_per_client_and_expires(self):
        client = {"forwarded": "203.0.113.9"}
        self.fail(gate.FAILURE_LIMIT - 1, 100.0, **client)
        self.assertFalse(self.is_locked(100.0, **client))
        self.fail(1, 100.0, **client)
        self.assertTrue(self.is_locked(100.0, **client))
        # A spoofed first entry does not buy a fresh budget.
        self.assertTrue(self.is_locked(100.0, forwarded="10.9.9.9, 203.0.113.9"))
        self.assertFalse(self.is_locked(100.0, forwarded="203.0.113.10"))
        self.assertFalse(self.is_locked(100.0 + gate.WINDOW_SECONDS, **client))

    def test_success_forgets_the_client(self):
        self.fail(gate.FAILURE_LIMIT, 50.0)
        with self.request():
            gate.forget()
            self.assertFalse(gate.locked(50.0))

    def test_stale_clients_are_pruned(self):
        with patch.object(gate, "_PRUNE_AT", 3):
            for index in range(3):
                self.fail(1, 0.0, forwarded=f"203.0.113.{index}")
            self.fail(1, gate.WINDOW_SECONDS + 1.0, forwarded="203.0.113.99")
        self.assertEqual(set(gate._failures), {"203.0.113.99"})

    def test_matching_and_weak_codes(self):
        self.assertTrue(gate.matches("abc12345", "abc12345"))
        self.assertFalse(gate.matches("abc1234", "abc12345"))
        self.assertFalse(gate.matches("", ""))
        self.assertTrue(gate.weak("1234"))
        self.assertFalse(gate.weak("long-enough-code"))

    def test_startup_notice_names_a_missing_or_short_code(self):
        for code, words in (("", "not set"), ("1234", "shorter than 8")):
            self.app.config["CLASSROOM_PASSCODE"] = code
            with self.assertLogs(self.app.logger, "WARNING") as logs:
                gate.warn_if_weak(self.app)
            self.assertIn(words, logs.output[0])
        self.app.config["CLASSROOM_PASSCODE"] = "long-enough-code"
        with self.assertNoLogs(self.app.logger, "WARNING"):
            gate.warn_if_weak(self.app)


if __name__ == "__main__":
    unittest.main()
