"""One assignment, one student, three ways in: the website, the phone and the desktop app.

Every request here is the one which that channel really sends, to the host it really uses. Private
runner only (docs/reviews/practice-web-batch1-20261126/run_tests.py): synthetic data, temporary SQLite.
"""

import unittest
from threading import Barrier, Thread
from unittest.mock import patch
from uuid import uuid4

from tests.desktop_receipt_cases import CLOSED
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB
from tests.test_practice_desktop_listening_app import DesktopListeningTest as _Listening
from tests.test_practice_desktop_reading_app import DesktopReadingTest as _Reading
from tests.test_practice_desktop_words_app import TASK, WEB, fields
from tests.test_practice_desktop_words_app import DesktopWordsTest as _Words

# "published": the mini program which students have now. It knows no rounds.
CHANNELS = ("web", "phone", "published", "desktop")


class Channels:
    unit = ""

    def setUp(self):
        super().setUp()
        from api.auth_utils import issue_token
        from models import Task, User, db

        self.web = self.signed_in("desktop", base="http://localhost")
        with self.app.app_context():
            teacher = db.session.get(Task, self.task).creator
            student = db.session.get(User, self.ids["desktop"])
            self.phone = {"Authorization": "Bearer " + issue_token(student)[1]}
            self.teacher = {"Authorization": "Bearer " + issue_token(teacher)[1]}
        self.right = self.body["answers"]
        self.wrong = {key: "nonsense" for key in self.right}

    def mobile(self, path, headers=None):
        response = self.app.test_client().get(
            "/api/miniprogram" + path, headers=headers or self.phone
        )
        self.assertEqual(response.status_code, 200, path)
        return response.get_json()

    def token(self, task):
        rows = self.mobile("/student/tasks/today")["tasks"]
        return next(row for row in rows if row["id"] == task)[self.kind + "_token"]

    def hand_in(self, channel, answers, task=None, round_id=None, token=None, **redo):
        """The answer of the server to one channel: status and body."""
        task = task or self.task
        if channel == "desktop":
            body = dict(self.body, task_id=task, round_id=round_id or uuid4().hex, answers=answers)
            client = self.signed_in("desktop")
            response = client.post(
                self.route(task) + "/submit", base_url=LAB, headers=DESKTOP_MARKERS, json=body
            )
            return response.status_code, response.get_json()
        body = {
            "task_id": task,
            "token": token or self.token(task),
            "answers": answers,
            "duration_seconds": 26,
            self.unit + "_number": 2,
        }
        if channel != "published":
            body.update(dict(round_id=round_id or uuid4().hex, redo=False), **redo)
        if channel == "web":
            body.update(owner_key=self.owner, material_version=self.version)
            client, headers = self.signed_in("desktop", base="http://localhost"), {}
        else:
            client, headers = self.app.test_client(), self.phone
        path = f"/api/{self.kind}/test/{self.material}/submit"
        response = client.post(path, json=body, headers=headers)
        return response.status_code, response.get_json()

    def kept(self, task=None):
        """What is stored: rounds and scores, and what the student and the teacher see of it."""
        from models import PracticeSubmissionAttempt, ScoreRecord, Task, db

        task = task or self.task
        with self.app.app_context():
            row = db.session.get(Task, task)
            attempts = PracticeSubmissionAttempt.query.filter_by(task_id=task).count()
            scores = ScoreRecord.query.filter_by(student_id=row.practice_student_id).count()
            state = (row.status, float(row.accuracy or 0))
        seen = self.mobile(f"/teacher/homework/{task}/result", self.teacher)["practice_result"]
        self.assertEqual(seen["attempt_count"], attempts)
        self.assertEqual(float(seen["accuracy"]), state[1])
        return state, attempts, scores

    def test_the_first_one_counts_whichever_it_is(self):
        for first in CHANNELS:
            with self.subTest(first=first):
                self.reset()
                status, data = self.hand_in(first, self.right)
                self.assertEqual(status, 200, data)
                counted = self.kept()
                self.assertEqual(counted, (("done", data["result"]["accuracy"]), 1, 1))
                self.assertGreater(counted[0][1], 0)
                for other in ("web", "phone", "desktop"):
                    status, data = self.hand_in(other, self.wrong)
                    self.assertEqual((status, data["error"]), (409, "stale_round"), other)
                    self.assertEqual(self.kept(), counted, other)

    def test_a_repeated_request_is_answered_from_the_receipt(self):
        for channel in CHANNELS:
            with self.subTest(channel):
                self.reset()
                mine = uuid4().hex
                status, data = self.hand_in(channel, self.right, round_id=mine)
                self.assertEqual((status, data.get("replayed")), (200, None))
                counted = self.kept()
                status, again = self.hand_in(channel, self.right, round_id=mine)
                self.assertEqual((status, again["replayed"]), (200, True))
                self.assertEqual(again["attempt_id"], data["attempt_id"])
                # The published phone repeats the answers of another channel: the same result.
                status, again = self.hand_in("published", self.right)
                self.assertEqual((status, again["attempt_id"]), (200, data["attempt_id"]))
                self.assertEqual(self.kept(), counted)

    def test_every_channel_shows_the_result_of_the_others(self):
        for first in CHANNELS:
            with self.subTest(first=first):
                self.reset()
                data = self.hand_in(first, self.right)[1]
                page = self.read(self.client, self.path).get_data(as_text=True)
                self.assertIn('"read_only": true', page)
                receipt = self.read(self.client, self.path + "/submission").get_json()
                self.assertEqual(receipt["attempt_id"], data["attempt_id"])
                self.assertEqual(receipt["submission"]["answers"], self.right)
                card = self.summary()[self.task]["desktop_" + self.kind]
                self.assertEqual(card["attempt"], data["attempt_id"])
                path = f"/student/{self.kind}/cambridge/{self.task}?token={self.token(self.task)}"
                self.assertEqual(self.mobile(path)["submission"]["answers"], self.right)

    def test_an_open_page_reads_the_result_of_another_while_nothing_new_begins(self):
        """The app is paused, or has to be updated: its page would not open a second time."""
        for settings, reason, _ in CLOSED:
            with self.subTest(reason):
                self.reset()
                data = self.hand_in("published", self.right)[1]
                counted = self.kept()
                with patch.dict(self.app.config, settings):
                    status, refused = self.hand_in("desktop", self.wrong)
                    self.assertEqual((status, refused["error"]), (409, "stale_round"))
                    page = self.read(self.client, self.path, 302)
                    self.assertEqual(page.location, "/practice/desktop/")
                    receipt = self.read(self.client, self.path + "/submission").get_json()
                self.assertEqual(receipt["attempt_id"], data["attempt_id"])
                self.assertEqual(receipt["submission"]["answers"], self.right)
                self.assertEqual(receipt["material_version"], self.version)
                self.assertTrue(receipt["review"])
                self.assertEqual(self.kept(), counted)

    def test_a_redo_elsewhere_is_a_second_round_and_the_app_follows(self):
        for channel in ("web", "phone"):
            with self.subTest(channel):
                self.reset()
                mine = uuid4().hex
                self.assertEqual(self.hand_in("desktop", self.wrong, round_id=mine)[0], 200)
                redo = dict(redo=True, base_attempt=1, base_task_id=self.task)
                status, second = self.hand_in(channel, self.right, **redo)
                self.assertEqual(status, 200, second)
                counted = self.kept()
                self.assertEqual(counted[1], 2)
                self.assertGreater(counted[0][1], 0)
                receipt = self.read(self.client, self.path + "/submission").get_json()
                self.assertEqual(receipt["attempt_id"], second["attempt_id"])
                # A late repetition of the first round neither counts again nor takes over.
                status, data = self.hand_in("desktop", self.wrong, round_id=mine)
                self.assertEqual((status, data["error"]), (409, "stale_round"))
                status, data = self.hand_in(channel, self.wrong, **redo)
                self.assertEqual((status, data["error"]), (409, "stale_round"))
                self.assertEqual(self.kept(), counted)

    def at_once(self, answers, task=None):
        """What each channel is told, and which ones were counted. All hand in at one moment."""
        token, together, replies = self.token(task or self.task), Barrier(len(answers)), {}

        def send(channel):
            together.wait(10)
            replies[channel] = self.hand_in(channel, answers[channel], task, token=token)

        threads = [Thread(target=send, args=(channel,)) for channel in answers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(replies.keys(), answers.keys())
        for channel, (status, data) in replies.items():
            if status != 200:
                self.assertEqual((status, data["error"]), (409, "stale_round"), channel)
        new = [c for c, (s, data) in replies.items() if s == 200 and not data.get("replayed")]
        return replies, new

    def test_all_at_the_same_moment_count_once(self):
        for task in (self.task, self.sibling):
            replies, new = self.at_once(dict.fromkeys(CHANNELS, self.right), task)
            self.assertEqual(len(new), 1, replies)
            self.assertEqual(self.kept(task)[1], 1)

    def test_other_answers_at_the_same_moment(self):
        """The first one counts. Only the published phone, which knows no rounds, adds another."""
        key = min(self.right)
        for channels in (("web", "phone", "desktop"), CHANNELS):
            for _ in range(2):
                self.reset()
                answers = {channel: {**self.right, key: channel} for channel in channels}
                replies, new = self.at_once(answers)
                known = [channel for channel in new if channel != "published"]
                self.assertLessEqual(len(known), 1, replies)
                self.assertEqual(self.kept()[1], len(new))
                self.assertEqual(len(new) - len(known), "published" in channels)
                refused = {c for c, (status, _) in replies.items() if status == 409}
                self.assertEqual(refused, set(channels) - set(new))
                receipt = self.read(self.client, self.path + "/submission").get_json()
                last = receipt["submission"]["answers"][key]
                self.assertIn(last, new)
                self.assertEqual(replies[last][1]["attempt_id"], receipt["attempt_id"])

    def reset(self):
        """The assignment as before the first round."""
        from models import Task, db

        self.clean_results()
        with self.app.app_context():
            task = db.session.get(Task, self.task)
            task.status, task.student_submitted, task.submitted_at = "pending", False, None
            task.accuracy = task.completion_rate = task.student_note = None
            task.actual_seconds = 0
            if task.plan_item:
                db.session.delete(task.plan_item)
                task.plan_item_id = None
            db.session.commit()


class ReadingAcrossChannels(Channels, _Reading):
    unit = "passage"
    from tests.desktop_reading_fixture import TEST as material

    def test_teacher_phone_assignment_can_be_answered_on_the_desktop(self):
        from models import StudentProfile, Task, db
        from services.task_date_gate import beijing_today

        with self.app.app_context():
            profile = StudentProfile.query.filter_by(user_id=self.ids["desktop"]).one()
            name, owner = profile.full_name, profile.id
        payload = dict(
            student_name=name,
            date=beijing_today().isoformat(),
            source_type="cambridge_reading",
            practice_test_id=self.material,
            practice_scope=self.unit,
            practice_passage_number=2,
        )
        path = "/api/miniprogram/teacher/homework"
        client = self.app.test_client()
        result = client.post(path, headers=self.teacher, json=payload)
        self.assertEqual(result.status_code, 200)
        task_id = result.json["task"]["id"]
        self.task_ids.append(task_id)

        def check_mode(expected):
            with self.app.app_context():
                task = db.session.get(Task, task_id)
                self.assertEqual((task.practice_student_id, task.grading_mode), (owner, expected))

        check_mode("reading_test")
        self.assertIn("desktop_reading", self.summary()[task_id])
        edit = f"{path}/{task_id}"
        custom = dict(
            payload, source_type="custom", detail="handwritten", grading_mode="reading_test"
        )
        self.assertEqual(client.patch(edit, headers=self.teacher, json=custom).status_code, 200)
        check_mode("image")
        self.assertNotIn("desktop_reading", self.summary().get(task_id, {}))
        self.assertEqual(client.patch(edit, headers=self.teacher, json=payload).status_code, 200)
        check_mode("reading_test")
        self.assertEqual(self.read(self.client, self.route(task_id)).status_code, 200)
        status, data = self.hand_in("desktop", self.right, task_id)
        self.assertEqual(status, 200)
        self.assertEqual(self.kept(task_id), (("done", data["result"]["accuracy"]), 1, 1))


class ListeningAcrossChannels(Channels, _Listening):
    unit = "section"
    from tests.desktop_listening_fixture import TEST as material


QUESTION = "question_id word_id sense_id dimension learning_question_id queue_item_id"


class WordsAcrossChannels(_Words):
    """A word assignment has one state on the server. The student changes the device in the middle."""

    def setUp(self):
        super().setUp()
        both = dict(self.config("desktop_keys"), PRACTICE_VOCABULARY_WEB_ENABLED=True)
        self.enterContext(patch.dict(self.app.config, both))
        self.uid, self.id = self.ids["both"], self.tasks["both"]
        self.page = TASK + str(self.id)
        self.client = self.signed_in("both")
        self.auth = self.headers(self.client, self.page)
        self.web = self.signed_in("both", base="http://localhost")
        self.web_auth = self.headers(self.web, WEB + str(self.id), web=True)
        self.answers = {"月球的": "lunar", "晴朗的": "sunny", "lunar": "月球的", "sunny": "晴朗的"}

    def send(self, channel, action, body):
        """Status and JSON of the request which this channel sends for the action."""
        if channel == "phone":
            client, home = self.app.test_client(), f"/api/miniprogram/student/tasks/{self.id}/"
            headers = self.bearer("both")
            if action == "sync":
                response = client.get(home + "vocabulary-queue", headers=headers)
            else:
                path = {
                    "familiarity": home + "vocabulary-learning/familiarity",
                    "answers": "/api/dictation/submit",
                    "settle": home + "submit",
                }[action]
                if action == "answers":
                    body = dict(body, task_id=self.id, input_mode="native")
                response = client.post(path, headers=headers, json=body)
            data = response.get_json()
            if action == "sync":
                data = {"flow": data}
        else:
            base = {} if channel == "web" else {"base_url": LAB}
            client, path, headers = (
                (self.web, "/api" + WEB + str(self.id), self.web_auth)
                if channel == "web"
                else (self.client, self.page, self.auth)
            )
            response = client.post(path + "/" + action, headers=headers, json=body, **base)
            data = response.get_json()
        return response.status_code, data

    def look(self, channel):
        status, data = self.send(channel, "sync", {})
        self.assertEqual(status, 200, (channel, data))
        return data["flow"]

    def reply(self, channel, flow, answer=None):
        """The channel answers the question which it has on the screen."""
        item = flow["current_question"]
        prompt = item["question"]["prompt"]
        return self.send(
            channel,
            "answers",
            dict(
                fields(item, QUESTION),
                answer=answer or self.answers[prompt.get("word") or prompt["meaning"]],
                queue_token=flow["queue_token"],
                response_kind="answer",
                attempt_id=f"{channel}-{uuid4().hex[:8]}",
                retry=flow["phase"] == "retry",
            ),
        )

    def see_all(self, *channels):
        for i, item in enumerate(self.look("phone")["familiarity"]):
            flow = self.look(channels[i % len(channels)])
            self.assertEqual([w["viewed"] for w in flow["familiarity"]], [j < i for j in (0, 1)])
            body = dict(queue_token=flow["queue_token"], word_id=item["word_id"])
            status, data = self.send(channels[i % len(channels)], "familiarity", body)
            self.assertEqual(status, 200, data)

    def records(self):
        from models import DictationRecord

        with self.app.app_context():
            rows = DictationRecord.query.filter_by(student_id=self.uid, task_id=self.id)
            return [(row.is_first_attempt, row.is_correct) for row in rows.order_by("id")]

    def test_the_words_go_from_one_device_to_the_next(self):
        self.see_all("phone", "desktop")
        self.assertEqual(self.reply("desktop", self.look("desktop"))[0], 200)
        # Wrong on the website, which asks for a correction. The published phone cannot do that.
        first = self.look("web")
        self.assertEqual(self.reply("web", first, "wrong")[0], 200)
        shown = self.look("desktop")
        self.assertTrue(shown["correction_required"])
        phone = self.look("phone")
        self.assertEqual((phone["phase"], phone["correction_required"]), ("retry", False))
        fix = dict(
            attempt_id="fix",
            queue_token=shown["queue_token"],
            learning_question_id=first["current_question"]["learning_question_id"],
            answer="lunar",
        )
        status, data = self.send("desktop", "corrections", fix)
        self.assertEqual((status, data["error"]), (409, "correction_not_current"))
        self.assertEqual(self.reply("phone", phone)[0], 200)
        self.assertEqual(self.records(), [(True, True), (True, False), (False, True)])
        for channel in ("web", "phone", "desktop"):
            self.assertTrue(self.look(channel)["completed"], channel)

        results = []
        for seconds, channel in enumerate(("phone", "desktop", "web"), 7):
            body = dict(queue_token=phone["queue_token"], duration_seconds=seconds)
            status, data = self.send(channel, "settle", body)
            self.assertEqual(status, 200, (channel, data))
            data = data.get("settlement", data)
            self.assertEqual(data.get("already_settled", False), channel != "phone")
            results.append(fields(data, "accuracy correct_count total_count retry_count"))
        self.assertEqual(results[1:], results[:1] * 2)
        self.assertEqual(results[0]["accuracy"], 50)
        self.assertEqual(self.settled(), (1, 7))

    def test_a_question_on_two_screens_is_graded_once(self):
        self.see_all("desktop")
        screens = {channel: self.look(channel) for channel in ("phone", "web", "desktop")}
        self.assertEqual(self.reply("phone", screens["phone"])[0], 200)
        for channel in ("web", "desktop"):
            status, data = self.reply(channel, screens[channel], "wrong")
            self.assertEqual((status, data["error"]), (409, "question_not_current"), channel)
        self.assertEqual(self.records(), [(True, True)])

    def test_an_answer_and_the_end_at_the_same_moment_count_once(self):
        self.see_all("web")
        for _ in range(2):
            flow = self.look("desktop")
            replies = self.together(lambda channel, flow=flow: self.reply(channel, flow))
            self.assertEqual(sorted(status for status, _ in replies.values()), [200, 409, 409])
        self.assertEqual(self.records(), [(True, True)] * 2)
        body = dict(queue_token=self.look("web")["queue_token"], duration_seconds=9)
        for _ in range(2):
            replies = self.together(lambda channel: self.send(channel, "settle", body))
            late = {data["error"] for status, data in replies.values() if status != 200}
            # Either way the page reads the state again and shows the result.
            self.assertLessEqual(late, {"state_conflict", "task_completed_read_only"})
        self.assertEqual({status for status, _ in replies.values()}, {200})
        self.assertEqual(self.settled(), (1, 9))

    def together(self, act):
        channels, replies = ("phone", "web", "desktop"), {}
        start = Barrier(len(channels))

        def run(channel):
            start.wait(10)
            replies[channel] = act(channel)

        threads = [Thread(target=run, args=(channel,)) for channel in channels]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(replies.keys(), set(channels))
        return replies

    def settled(self):
        from models import Task, VocabularyTaskSettlement, db

        with self.app.app_context():
            rows = VocabularyTaskSettlement.query.filter_by(student_id=self.uid).count()
            return rows, db.session.get(Task, self.id).actual_seconds


def load_tests(loader, tests, pattern):
    """The tests of the suites which lend their setup run in their own modules."""
    suite = unittest.TestSuite()
    for case, own in (
        (ReadingAcrossChannels, Channels),
        (ListeningAcrossChannels, Channels),
        (WordsAcrossChannels, WordsAcrossChannels),
    ):
        suite.addTests(case(name) for name in vars(own) if name.startswith("test_"))
    return suite
