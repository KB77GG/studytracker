"""What a paper of a web mock exam sends until its last second, and which of it counts.

The pages run in tests/test_exam_last_seconds.js. Here the real routes get what they send.
"""

import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from services import mock_exam_arrivals as arrivals
from services import mock_exam_sitting as sitting
from services.mock_exam_writing import MAX_ESSAY_CHARS
from tests import test_mock_exam_arrivals as base

SENDS = Path(__file__).parent / "helpers" / "exam_last_seconds.js"
IN_TIME, OLD, OLDEST = base.IN_TIME, base.OLD, {"1": "NOT GIVEN"}
FIRST, SECOND = ("browser-alpha", 1), ("browser-alpha", 2)


class LastSecondsTest(base.Race, base.WebPaperTest):
    """``sent``: (browser, number), as the pages of a browser count what they send."""

    gate = (sitting, "begin_write")
    begun, end, kept = (vars(base.ArrivalTest)[name] for name in ("begun", "end", "kept"))
    send, busy = (vars(base.ArrivalTest)[name] for name in ("send", "busy"))

    def save(self, section, answers, sent, status=200):
        data = dict(zip(("browser", "save"), sent, strict=True))
        if section == "writing":
            how, url = "post", f"{self.s.api_url}/save-writing-draft"
            data |= {"essay_task1": answers["1"], "essay_task2": ""}
        else:
            how, url = "put", f"{self.s.api_url}/draft/{section}"
            data["answers"] = answers
        reply = getattr(self.s.app.test_client(), how)(url, json=data)
        self.assertEqual(reply.status_code, status, reply.data)
        return reply.get_json()

    def busy_save(self, section, answers, sent):
        with patch.object(sitting, "begin_write", side_effect=base.BUSY):
            self.save(section, answers, sent, 503)

    def stored(self, section):
        with self.s.app.app_context():
            row = self.row()
            if section == "writing":
                return {"1": row.writing_essay_task1}
            return json.loads(getattr(row, section + "_answers_json") or "{}")

    def restored(self, section="reading"):
        """(answers, whether they are stored) as another browser gets them."""
        reply = self.s.app.test_client().get(f"{self.s.api_url}/draft/{section}")
        self.assertEqual(reply.status_code, 200)
        return reply.get_json()["answers"], reply.get_json()["confirmed"]

    def second_question(self, section):
        path = self.s.paper(section)
        paper = json.loads(path.read_text())
        [part] = paper["sections" if section == "listening" else "passages"]
        question = {"id": "2", "number": 2, "answer": "learning matters"}
        question["title"] = "This means ______."
        part["groups"].append(
            {"group_id": "g2", "type": 3, "desc": "Write two words.", "questions": [question]}
        )
        path.write_text(json.dumps(paper))

    def test_what_a_page_sends_until_the_end_counts_as_far_as_it_was_in_time(self):
        for section in ("listening", "reading"):
            with self.subTest(section):
                self.fresh_sitting()
                self.second_question(section)
                self.begin(section)
                sent = subprocess.check_output(["node", str(SENDS), section], text=True)
                requests, newest = json.loads(sent), {}
                self.assertEqual(requests[-1]["url"], "/submit")
                for one in requests:
                    self.s.expire(section, one["left"] / 1000)
                    if one["url"] == "/submit":
                        self.post("submit-" + section, **one["body"])
                        continue
                    late = one["left"] <= 0
                    url = f"{self.s.api_url}/draft/{section}"
                    reply = self.s.client.put(url, json=one["body"])
                    self.assertEqual(reply.status_code, 409 if late else 200)
                    newest = newest if late else one["body"]["answers"]
                kept, late = self.kept(section)
                self.assertEqual((kept, late), (newest, True))
                self.assertEqual(kept["1"], "TRUE")
                self.assertTrue("learning matters".startswith(kept["2"]) and len(kept["2"]) >= 14)
                self.assertEqual(self.score(section), (1 + (kept["2"] == "learning matters"), 2))

    def test_an_older_save_does_not_replace_a_newer_one(self):
        """The two went out side by side, and the network held up the first one."""
        for section in ("listening", "reading", "writing"):
            with self.subTest(section):
                self.fresh_sitting()
                self.begin(section)
                self.save(section, IN_TIME, SECOND)
                self.assertTrue(self.save(section, OLDEST, FIRST)["ok"])
                self.assertEqual(self.stored(section), IN_TIME)
                self.save(section, OLD, ("browser-beta", 1))
                self.assertEqual(self.stored(section), OLD, "another browser counts for itself")
                self.save(section, OLDEST, ("browser-alpha", 3))
                self.assertEqual(self.stored(section), OLDEST)

    def test_an_older_save_is_late_like_any_other(self):
        self.begun("reading")
        self.save("reading", IN_TIME, SECOND)
        self.end()
        self.assertEqual(self.save("reading", OLDEST, FIRST, 409)["error"], "time_expired")
        self.assertEqual(self.kept("reading"), (IN_TIME, True))

    def test_an_older_save_never_stands_in_for_one_which_met_a_busy_database(self):
        for section in ("listening", "reading"):
            with self.subTest(section):
                self.begun(section)
                self.busy_save(section, IN_TIME, SECOND)
                self.busy_save(section, OLDEST, FIRST)
                self.assertEqual(self.restored(section), (IN_TIME, False))
                self.save(section, OLDEST, FIRST)  # stores what is known to be newer
                self.assertEqual(self.restored(section), (IN_TIME, True))
                self.assertEqual(self.stored(section), IN_TIME)
        self.fresh_sitting()
        self.begin("writing")
        self.busy_save("writing", IN_TIME, SECOND)
        self.busy_save("writing", OLDEST, FIRST)
        self.save("writing", OLDEST, FIRST)
        self.assertEqual(self.stored("writing"), IN_TIME)

    def test_an_essay_takes_no_more_room_than_in_the_database(self):
        self.fresh_sitting()
        self.begin("writing")
        self.busy_save("writing", {"1": "a" * 3 * MAX_ESSAY_CHARS}, FIRST)
        with self.s.app.app_context():
            essays = arrivals.unsaved(self.row(), "writing")
        self.assertEqual([len(essay) for essay in essays], [MAX_ESSAY_CHARS, 0])

    def test_an_older_save_never_stands_in_for_a_hand_in(self):
        self.begun("reading")
        data = {"answers": IN_TIME, "browser": SECOND[0], "save": SECOND[1]}
        with patch.object(sitting, "begin_write", side_effect=base.BUSY):
            self.post("submit-reading", 503, **data)
        self.save("reading", OLDEST, FIRST)
        self.end()
        self.page("reading", 302)
        self.assertEqual(self.kept("reading"), (IN_TIME, True))

    def test_another_browser_gets_the_answers_which_count(self):
        """After a busy database: read, handed in from there, or collected at the deadline."""
        for section in ("listening", "reading"):
            for then in ("submit", "late submit", "page"):
                with self.subTest(section, then=then):
                    self.begun(section)
                    self.assertEqual(self.restored(section), (OLD, True))
                    self.busy(section, "draft", IN_TIME)
                    answers, stored = self.restored(section)
                    self.assertEqual((answers, stored), (IN_TIME, False))
                    self.assertEqual(self.restored(section)[1], False, "reading stores nothing")
                    if then != "submit":
                        self.end(section)
                    self.send(section, then.removeprefix("late "), answers)
                    self.assertEqual(self.score(section), (1, 1))
                    self.assertEqual(self.kept(section), (IN_TIME, then != "submit"))

    def test_what_was_changed_there_counts_from_then_on(self):
        self.begun("reading")
        self.busy("reading", "draft", OLDEST)
        self.assertEqual(self.send("reading", "draft", IN_TIME)[0], 200)
        self.assertEqual(self.restored(), (IN_TIME, True))
        self.end()
        self.page("reading", 302)
        self.assertEqual(self.kept("reading"), (IN_TIME, True))

    def test_answers_are_read_after_everything_which_arrived_before(self):
        """A page which is loaded again must not go on from less than the last one had sent."""
        self.begun("reading")
        saved, read = self.race(
            lambda: self.send("reading", "draft", IN_TIME), lambda: self.restored(), True
        )
        self.assertEqual((saved[0], read), (200, (IN_TIME, True)))

    def test_numbers_are_optional_and_checked(self):
        self.begun("reading")
        for sent in ((None, 1), (7, 1), ("b" * 41, 1), ("", 1), (FIRST[0], "1"), (FIRST[0], 0)):
            with self.subTest(sent):
                self.save("reading", IN_TIME, (FIRST[0], 9))
                self.save("reading", OLD, sent)
                self.assertEqual(self.stored("reading"), OLD, "counts as it comes")

    def test_memory_stays_small(self):
        with patch.object(arrivals, "_newest", {}), patch.object(arrivals, "MOST", 3):
            for i in range(50):
                arrivals.written("token", "reading", None, (f"browser-{i}", 1))
            for i in range(50):
                arrivals.written(f"token-{i}", "reading", None, FIRST)
            self.assertEqual(len(arrivals._newest), 3)
            arrivals.written("token-49", "reading", None, ("browser-beta", 1))
            for i in range(50):
                arrivals.written("token-49", "reading", None, (f"browser-{i}", 1))
            self.assertEqual(len(arrivals._newest["token-49", "reading"]), 8)
            arrivals.forget("token-49", "reading")
            self.assertEqual(len(arrivals._newest), 2)


if __name__ == "__main__":
    unittest.main()
