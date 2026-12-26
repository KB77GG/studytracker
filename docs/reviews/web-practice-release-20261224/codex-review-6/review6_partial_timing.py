"""Synthetic regression. Run in an isolated export with the private test runner.

Only the input fixture is changed. The real importer, recording check and both
consumers must not use the first line as proof of an untimed final line.
"""

import json
from unittest.mock import patch

from tests import test_mock_exam_imported_recordings as cases


def incomplete_timing(test):
    original = cases.weekly.part

    def source(number, raw, end):
        exam, answers = original(number, raw, end)
        if number == 3:
            part = exam["data"]["parts"][0]
            article = json.loads(part["articleJson"])
            article["segments"].append({"text": "Untimed synthetic final line."})
            part["articleJson"] = json.dumps(article)
        return exam, answers

    with patch.object(cases.weekly, "part", source):
        # 60 s before the cut, 30 s delivered, no encoder count, only the
        # first line has a time (10 s). No approved recording is on file.
        test.choose(cases.half(cases.WHOLE), 10)


class Replacement(cases.ReplacementTest):
    def test_incomplete_timing_preserves_original(self):
        incomplete_timing(self)
        response = self.teacher.post(self.base + "/replace", json=self.order())
        self.assertEqual((response.status_code, self.old()["status"]), (409, "in_progress"))


class Desktop(cases.DesktopTest):
    def test_incomplete_timing_does_not_start(self):
        incomplete_timing(self)
        if self.prepare_unproven():
            self.fail("A 30 s section from an unverified 60 s source started the clock")
        self.assertEqual(self.clock(), (None, None))

    def prepare_unproven(self):
        def request(action, **fields):
            return self.client.post(
                f"{self.path}/{self.section}/{action}",
                json={"page": "b" * 32, **fields},
                base_url=cases.desktop.LAB,
                headers=self.headers,
            )

        reply = request("prepare", pledge=True, sound=True)
        if reply.status_code == 200:
            reply = request("start", proof=reply.get_json()["proof"])
            if reply.status_code == 200:
                self.assertEqual(round(reply.get_json()["durations"][2]), 30)
                return self.clock()[0] is not None
        self.assertEqual(reply.status_code, 409)
        self.assertEqual(reply.get_json()["error"], "material_unavailable")
        return False
