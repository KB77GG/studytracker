import copy
import json
import re

from services import mock_exam_paper_check as check
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_check import question
from tests.test_mock_exam_paper_copy import WebPaperTest


class Probe(WebPaperTest):
    def test_short_published_reading(self):
        paper = exam_payload("reading")
        source = paper["passages"][0]
        paper["passages"] = []
        paper["id"] = "ielts10_test1_reading"
        paper["question_count"] = 40
        answers = {}
        for i, numbers in enumerate([range(1, 14), range(14, 27), range(27, 41)], 1):
            unit = copy.deepcopy(source)
            unit.update(passage=i, id=f"passage-{i}")
            questions = unit["groups"][0]["questions"] = []
            for n in numbers:
                if n != 30:
                    questions.append(dict(question(exam_payload("reading")), id=str(n), number=n))
                    answers[str(n)] = "TRUE"
            paper["passages"].append(unit)
        print("PUBLISHED SHORT", check.problem("reading", paper, paper["id"]))
        self.s.paper("reading").write_text(json.dumps(paper))
        self.begin("reading")
        self.post("submit-reading", answers=answers)
        print("SHORT SCORE", self.score("reading"))

    def test_qid(self):
        p = exam_payload("reading")
        question(p).pop("id")
        self.s.paper("reading").write_text(json.dumps(p))
        self.begin("reading")
        page = self.page("reading")
        data = re.search(r"const rawTestData = (.+);", page)
        print(
            "RQID",
            check.problem("reading", p),
            self.clock("reading")[0] is not None,
            question(json.loads(data[1])) if data else "?",
        )
        res = self.post("submit-reading", answers={"undefined": "TRUE"})
        print("RQID actual", self.score("reading"), res.get("result", {}).get("results"))

    def test_pid(self):
        p = exam_payload("reading")
        u = p["passages"][0]
        for i in (2, 3):
            u2 = copy.deepcopy(u)
            u2["passage"] = i
            u2["title"] = "Other article " + str(i)
            u2["groups"][0]["questions"][0].update(number=i, id=str(i))
            p["passages"].append(u2)
        self.s.paper("reading").write_text(json.dumps(p))
        self.begin("reading")
        page = self.page("reading")
        data = re.search(r"const rawTestData = (.+);", page)
        print(
            "RPID",
            check.problem("reading", p, "ielts10_test1_reading"),
            self.clock("reading")[0] is not None,
            [u["id"] for u in json.loads(data[1])["passages"]] if data else "?",
        )

    def test_bad_image(self):
        p = exam_payload("writing")
        p["tasks"][0]["image"] = {"source": "missing.png"}
        self.s.paper("writing").write_text(json.dumps(p))
        self.begin("reading")
        self.submit("reading")
        try:
            self.page("writing")
        except Exception as e:
            print("WRITING", type(e).__name__, str(e)[:140])
        print("WIMG", check.problem("writing", p), self.clock("writing")[0] is not None)

    def test_wrong_prompt_order(self):
        p = exam_payload("writing")
        p["tasks"][0]["prompt"] = "Prompt ONE"
        p["tasks"][1]["prompt"] = "Prompt TWO"
        p["tasks"].reverse()
        self.s.paper("writing").write_text(json.dumps(p))
        self.begin("reading")
        self.submit("reading")
        page = self.page("writing")
        self.post("submit-writing", essay_task1="First essay.", essay_task2="Second essay.")
        result = self.s.client.get(self.s.process_url + "/result").get_data(as_text=True)
        print("ORDER", check.problem("writing", p), self.clock("writing")[0] is not None)
        for name, content in [("writing", page), ("result", result)]:
            print(
                name,
                [
                    x.strip()
                    for x in content.splitlines()
                    if any(
                        y in x
                        for y in (
                            "Prompt ONE",
                            "Prompt TWO",
                            "First essay.",
                            "Second essay.",
                            "Task 1",
                            "Task 2",
                        )
                    )
                ][:15],
            )


from tests.test_mock_exam_review_versions import ReviewTest


class Publish(ReviewTest):
    def test_reverse(self):
        p = exam_payload("writing")
        p["tasks"][0]["prompt"] = "Prompt ONE"
        p["tasks"][1]["prompt"] = "Prompt TWO"
        p["tasks"].reverse()
        self.s.paper("writing").write_text(json.dumps(p))
        self.finish()
        payload = self.publish()["review"]
        print(
            "PUBLISHED ORDER",
            payload["status"],
            payload["original"]["task1"],
            payload["original"]["task1_prompt"],
        )

    def test_old_task2(self):
        self.finish()
        self.lose_record()
        p = exam_payload("writing")
        p["tasks"] = [dict(p["tasks"][1], prompt="Second task only")]
        self.s.paper("writing").write_text(json.dumps(p))
        for name, html in self.views().items():
            if name not in ("editor", "result"):
                continue
            print(
                name,
                "LEGACY TASK2",
                [
                    line.strip()[:110]
                    for line in html.splitlines()
                    if any(
                        t in line
                        for t in (
                            "Second task only",
                            "First essay.",
                            "Second essay.",
                            "Task 1",
                            "Task 2",
                            "promptConfirmed",
                        )
                    )
                ][:11],
            )

    def test_changed_only_qid(self):
        self.begin("reading")
        self.lose_record()
        p = exam_payload("reading")
        question(p).update(id="q1")
        self.s.paper("reading").write_text(json.dumps(p))
        self.submit("reading")
        print("LEGACY QID before", self.score("reading"))
        html = self.read(self.detail, self.teacher)
        version = re.search(r'class="[^"]*js-confirm-paper" data-version="(.+?)"', html)[1]
        result = self.teacher.post(
            self.detail + "/papers/reading/confirm", json={"version": version}
        )
        print("LEGACY QID after", self.score("reading"), result.status_code, result.get_json())
        with self.s.app.app_context():
            print(
                "LEGACY QID",
                self.row().reading_answers_json,
                json.loads(self.row().reading_results_json)[0]["value"],
            )


class Busy(WebPaperTest):
    def test_timeout(self):
        self.begin("reading")
        self.assertEqual(self.draft("reading", {"1": "FALSE"}), 200)

        def post():
            return self.s.client.post(
                f"{self.s.api_url}/submit-reading", json={"answers": {"1": "TRUE"}}
            )

        import sqlite3
        import threading
        import time

        from models import db

        with self.s.app.app_context():
            path = db.engine.url.database
        other = sqlite3.connect(path, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            data = []
            thread = threading.Thread(target=lambda: data.append(post()))
            thread.start()
            time.sleep(5.6)
            other.execute("ROLLBACK")
            thread.join()
        finally:
            other.close()
        print(
            "TIMEOUT",
            data[0].status_code,
            data[0].get_json().get("code"),
            self.clock("reading")[0] is not None,
        )
        self.s.expire("reading")
        print(
            "TIMEOUT reload",
            self.s.client.get(self.s.process_url + "/reading").status_code,
            self.score("reading"),
        )
