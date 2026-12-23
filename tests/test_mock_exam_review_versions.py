"""Reviews of web mock exams after the library was edited: real pages, synthetic papers."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from models import MockExamBinding, MockExamPaperCopy, MockExamReview, db
from scripts.create_mock_exam_paper_tables import create_tables, report
from services import mock_exam_library as library
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_copy import STEM, WebPaperTest

PROMPT = "Write about learning in a quiet room."


class ReviewTest(WebPaperTest):
    def setUp(self):
        super().setUp()
        self.teacher = self.s.teacher_client()
        self.detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"

    def finish(self):
        self.begin("reading")
        self.submit("reading")
        self.page("writing")
        self.post("submit-writing", essay_task1="First essay.", essay_task2="Second essay.")
        with self.s.app.app_context():
            self.review_id = MockExamReview.query.one().id

    def edit_all(self):
        for section in ("listening", "reading", "writing"):
            self.edit(section)

    def read(self, url, client=None, status=200):
        response = (client or self.s.client).get(url, follow_redirects=True)
        self.assertEqual(response.status_code, status, url)
        return response.get_data(as_text=True)

    def views(self):
        url = self.s.process_url
        return {
            "result": self.read(url + "/result"),
            "review": self.read(url + "/review"),
            "listening": self.read(url + "/review/listening?embed=1"),
            "reading": self.read(url + "/review/reading?embed=1"),
            "admin": self.read(self.detail, self.teacher),
            "editor": self.read(self.detail + "/review/open", self.teacher),
        }

    def publish(self, status=200, **data):
        self.read(self.detail + "/review/open", self.teacher)
        return self.send(status, **data)

    def send(self, status, **data):
        fields = {"reviewer_name": "Synthetic teacher", "overall_feedback": "Good."}
        fields |= {f"task1_{k}": "6" for k in ("ta", "cc", "lr", "gra")}
        fields |= {f"task2_{k}": "6" for k in ("tr", "cc", "lr", "gra")}
        response = self.teacher.post(
            f"/mock-review/{self.review_id}/publish", json={"version": 1, "fields": fields, **data}
        )
        self.assertEqual(response.status_code, status, response.data)
        return response.get_json()

    def scores(self):
        return self.score("listening"), self.score("reading")

    def essays(self, page):
        """What a page says in the order in which it says it, each thing once."""
        words = ("PROMPT 1", "PROMPT 2", "First essay.", "Second essay.")
        gaps = ("没有找到 Task 1 的题目", "没有找到 Task 2 的题目")
        return sorted((w for w in (*words, *gaps) if w in page), key=page.index)

    def write_tasks(self, *numbers):
        paper = exam_payload("writing")
        tasks = [dict(paper["tasks"][n - 1], prompt=f"PROMPT {n}") for n in numbers]
        self.s.paper("writing").write_text(json.dumps(paper | {"tasks": tasks}))


class RecordedReviewTest(ReviewTest):
    def test_every_view_shows_the_papers_of_the_sitting(self):
        self.finish()
        before = self.views()
        self.edit_all()
        after = self.views()
        for name in before:
            with self.subTest(name):
                self.assertNotIn("EDITED", after[name])
                self.assertNotIn("没有开考时", after[name])
        for name in ("listening", "reading", "admin"):
            self.assertIn(STEM, after[name])
        for name in ("result", "review", "admin", "editor"):
            self.assertIn(PROMPT, after[name])
        for section in ("listening", "reading", "writing"):
            self.s.paper(section).unlink()
        for name, page in self.views().items():
            with self.subTest(name, deleted=True):
                self.assertTrue(STEM in page or PROMPT in page)
        self.assertEqual(self.scores(), ((1, 1), (1, 1)))

    def test_essays_go_with_the_number_of_their_task(self):
        """Task 2 stands first in the paper. Each essay still belongs to the task it was written for."""
        self.write_tasks(2, 1)
        self.finish()
        self.write_tasks(1, 2)
        order = ["PROMPT 1", "First essay.", "PROMPT 2", "Second essay."]
        reply = self.publish()["review"]["original"]
        self.assertEqual((reply["task1"], reply["task1_prompt"]), ("First essay.", "PROMPT 1"))
        self.assertEqual((reply["task2"], reply["task2_prompt"]), ("Second essay.", "PROMPT 2"))
        views = self.views()
        for name in ("result", "review", "admin", "editor"):
            self.assertEqual(self.essays(views[name]), order, name)

    def test_the_exam_page_asks_task_1_first(self):
        self.write_tasks(2, 1)
        self.begin("writing")
        page = self.page("writing")
        self.assertEqual(self.essays(page), ["PROMPT 1", "PROMPT 2"])
        self.assertLess(page.index('id="essayTask1"'), page.index("PROMPT 2"))

    def test_publishing_needs_no_extra_step(self):
        self.finish()
        self.edit_all()
        self.assertNotIn('id="promptConfirmed"', self.views()["editor"])
        self.assertIn(PROMPT, json.dumps(self.publish()))
        published = self.views()["review"]
        self.assertIn("Good.", published)
        self.assertNotIn("EDITED", published)

    def test_unreadable_papers_leave_the_saved_results(self):
        self.finish()
        for section in ("listening", "reading", "writing"):
            self.damage_copy(section)
        self.assertNotIn("暂时无法读取", self.views()["admin"])  # the library has the same revision
        self.edit_all()
        for name in ("result", "review", "admin", "editor"):
            with self.subTest(name):
                page = self.views_without_papers()[name]
                self.assertNotIn("EDITED", page)
                if name != "editor":
                    self.assertIn("开考时的试卷暂时无法读取", page)
        self.assertEqual(self.scores(), ((1, 1), (1, 1)))
        self.assertEqual(self.publish(409)["error"], "prompt_unverified")

    def views_without_papers(self):
        url = self.s.process_url
        self.read(url + "/review/reading", status=404)
        return {
            "result": self.read(url + "/result"),
            "review": self.read(url + "/review"),
            "admin": self.read(self.detail, self.teacher),
            "editor": self.read(self.detail + "/review/open", self.teacher),
        }


class OlderReviewTest(ReviewTest):
    """Sittings from before papers were recorded."""

    def setUp(self):
        super().setUp()
        self.finish()
        self.lose_record()

    def test_unchanged_library_is_shown_with_a_note(self):
        views = self.views()
        self.assertIn("现行题库，与已保存的结果相符", views["admin"])
        self.assertIn("现行题库，与已保存的结果相符", views["review"])
        self.assertIn(STEM, views["reading"])

    def test_changed_library_is_not_shown(self):
        self.edit_all()
        url = self.s.process_url
        for page in (self.read(url + "/review"), self.read(self.detail, self.teacher)):
            self.assertIn("现行题库也和已保存的结果不符", page)
            self.assertIn("可能和考试时不同", page)
            self.assertIn("TRUE", page)  # the saved answer
        for section in ("listening", "reading"):
            self.read(f"{url}/review/{section}", status=404)
        self.assertEqual(self.scores(), ((1, 1), (1, 1)))

    def test_teacher_checks_the_prompts_before_publishing(self):
        self.edit("writing")
        editor = self.views()["editor"]
        version = editor.split('id="promptConfirmed" value="')[1].split('"')[0]
        self.assertEqual(self.publish(409)["prompt_version"], version)
        self.edit("writing", "EDITED AGAIN")
        self.assertEqual(self.publish(409, prompt_confirmed=version)["error"], "prompt_unverified")
        with self.s.app.app_context():
            self.assertEqual(MockExamReview.query.one().status, MockExamReview.STATUS_DRAFT)
        self.edit("writing")
        self.publish(prompt_confirmed=version)
        self.edit("writing", "EDITED AGAIN")  # the confirmed prompts are kept from now on
        self.assertNotIn("EDITED AGAIN", self.read(self.s.process_url + "/review"))

    def test_confirmed_prompts_are_the_published_ones(self):
        """The library changes between the check and the save, or while the page is built."""

        def task(prompt):
            tasks = [{"task": number, "prompt": prompt} for number in (1, 2)]
            return {"id": "synthetic-writing", "title": "", "tasks": tasks}

        def changing():
            """The paper changes after the check, which used to read it twice."""
            found = iter([task("PROMPT A")] * 2)

            def load(section, test_id):
                if section != "writing":
                    return library.load(section, test_id)
                return next(found, None) or task("PROMPT B")

            return patch("api.mock_exam_review._load_payload", load)

        with changing():
            editor = self.read(self.detail + "/review/open", self.teacher)
        version = editor.split('id="promptConfirmed" value="')[1].split('"')[0]
        shown = [prompt for prompt in ("PROMPT A", "PROMPT B") if prompt in editor]
        self.assertEqual([papers.digest(task(prompt)) for prompt in shown], [version])

        confirmed = papers.digest(task("PROMPT A"))
        with changing():
            self.send(200, prompt_confirmed=confirmed)
        with self.s.app.app_context():
            self.assertEqual(papers.versions(self.row()), {"writing": confirmed})
            self.assertEqual(papers.read(confirmed), task("PROMPT A"))
        self.assertIn("PROMPT A", self.read(self.s.process_url + "/review"))

    def test_prompts_which_appear_later_are_not_bound(self):
        """Confirmed without a paper: whatever the library then finds was not looked at."""
        self.s.paper("writing").unlink()
        self.read(self.detail + "/review/open", self.teacher)
        answers = iter([None, None])
        with patch(
            "api.mock_exam_review._load_payload",
            lambda section, _id: next(answers, {"id": "late", "tasks": [{"prompt": "LATE"}]}),
        ):
            self.send(200, prompt_confirmed="missing")
        with self.s.app.app_context():
            self.assertEqual(papers.versions(self.row()), {})
            self.assertTrue(papers.confirmed(self.row(), "writing"))

    def test_only_the_missing_task_is_marked(self):
        """Tasks are found by their number: one which is alone is not taken for the first one."""
        first, second = ["PROMPT 1", "First essay."], ["PROMPT 2", "Second essay."]
        no_first = ["没有找到 Task 1 的题目", "First essay."]
        no_second = ["没有找到 Task 2 的题目", "Second essay."]
        for numbers, expected in {
            (1, 2): first + second,
            (2, 1): first + second,
            (2,): no_first + second,
            (1,): first + no_second,
            (2, 1, 1): no_first + second,  # which of the two was asked?
            (2, 2): ["First essay.", "Second essay."],
            (): ["First essay.", "Second essay."],
        }.items():
            with self.subTest(numbers):
                self.write_tasks(*numbers)
                views = self.views()
                for name in ("result", "review", "admin", "editor"):
                    self.assertEqual(self.essays(views[name]), expected, name)
                    whole = sorted(numbers) == [1, 2]
                    self.assertEqual(
                        "取自现行题库，可能和" in views[name], bool(expected[2:]), name
                    )
                version = self.publish(409)["prompt_version"]
                self.assertEqual(version == "missing", not whole)

    def incomplete(self, tasks):
        path = self.s.paper("writing")
        path.write_text(json.dumps(json.loads(path.read_text()) | {"tasks": tasks}))

    def test_paper_without_its_prompts_is_not_taken_for_one(self):
        """The page used to say "the prompts below" with none below, and then kept that paper."""
        whole = json.loads(self.s.paper("writing").read_text())["tasks"]
        for name, tasks in {
            "null": None,
            "number": 5,
            "empty": [],
            "blank": [{**task, "prompt": " "} for task in whole],
            "second is gone": [whole[0]],
            "second has no prompt": [whole[0], {**whole[1], "prompt": None}],
        }.items():
            with self.subTest(name):
                self.incomplete(tasks)
                views = self.views()
                self.assertIn('id="promptConfirmed" value="missing"', views["editor"])
                self.assertIn("找不到本场完整的写作题目", views["editor"])
                self.assertNotIn("下面的题目取自现行题库，可能", views["editor"] + views["review"])
                self.assertEqual(whole[0]["prompt"] in views["editor"], name.startswith("second"))
                reply = self.publish(409)
                self.assertEqual(reply["prompt_version"], "missing")
                self.assertIn("向学生核实题目", reply["message"])
        self.publish(prompt_confirmed="missing")
        with self.s.app.app_context():
            self.assertEqual(papers.versions(self.row()), {})

    def test_publishing_hint_says_what_to_do(self):
        version = self.views()["editor"].split('id="promptConfirmed" value="')[1].split('"')[0]
        self.assertIn("请先核对学生考试时的写作题目", self.publish(409)["message"])
        self.edit("writing")
        changed = "写作题目刚刚有变化。请刷新页面"
        self.assertIn(changed, self.publish(409, prompt_confirmed=version)["message"])
        self.s.paper("writing").unlink()
        self.assertIn(changed, self.publish(409, prompt_confirmed=version)["message"])
        self.assertIn("向学生核实题目", self.publish(409)["message"])

    def test_published_without_prompts_stays_without_them(self):
        """What the library finds later was not what the teacher marked."""
        path = self.s.paper("writing")
        text = path.read_text()
        path.unlink()
        self.publish(prompt_confirmed="missing")
        path.write_text(text)
        self.edit("writing", "ANOTHER ESSAY")
        views = self.views()
        self.assertNotIn("ANOTHER ESSAY", "".join(views.values()))
        for name in ("review", "admin"):
            self.assertIn("老师已核实题目后批改", views[name])
            self.assertIn("First essay.", views[name])

    def test_reading_a_result_never_changes_it(self):
        """An answer NOT used to be marked wrong against NOT GIVEN. Nobody is regraded by looking."""
        paper = json.loads(self.s.paper("reading").read_text())
        questions = paper["passages"][0]["groups"][0]["questions"]
        questions[0]["answer"] = "NOT GIVEN"
        questions.append({**questions[0], "id": "2", "number": 2, "answer": "REVISED ANSWER"})
        self.s.paper("reading").write_text(json.dumps(paper))

        def misgraded(row):
            first = json.loads(row.reading_results_json)[0]
            first.update(answer="NOT GIVEN", value="NOT", awarded=0, correct=False)
            second = {**first, "ids": ["2"], "numbers": [2], "q": "2"}
            second.update(answer="ORIGINAL ANSWER", value="wrong")
            row.reading_answers_json = json.dumps({"1": "NOT", "2": "wrong"})
            row.reading_results_json = json.dumps([first, second])
            row.reading_wrong_numbers_json = "[1, 2]"
            row.reading_correct, row.reading_total = 0, 2

        def stored():
            with self.s.app.app_context():
                row = self.row()
                return {c.name: getattr(row, c.name) for c in row.__table__.columns}

        self.change(misgraded)
        before = stored()
        sessions = f"/admin/mock-exams/{self.s.exam_id}/sessions"
        pages = {**self.views_of_results(), "list": self.read(sessions, self.teacher)}
        self.assertEqual(stored(), before)
        self.assertIn("ORIGINAL ANSWER", pages["admin"])
        for page in pages.values():
            self.assertNotIn("REVISED ANSWER", page)
        self.assertIn("阅读第 1 题疑似 NOT GIVEN 旧误判", pages["admin"])
        self.assertIn("1 题疑似 NOT GIVEN 旧误判", pages["list"])
        self.assertNotIn("NOT GIVEN 旧误判", pages["review"])

    def views_of_results(self):
        return {
            "review": self.read(self.s.process_url + "/review"),
            "result": self.read(self.s.process_url + "/result"),
            "admin": self.read(self.detail, self.teacher),
        }


class WaitingReviewTest(ReviewTest):
    def test_unmarked_sections_are_not_called_unsubmitted(self):
        self.begin("reading")
        self.lose_record()
        self.submit("reading")
        self.page("writing")
        self.post("submit-writing", essay_task1="First.", essay_task2="Second.")
        sessions = f"/admin/mock-exams/{self.s.exam_id}/sessions"
        self.assertIn("待核对判分", self.read(sessions, self.teacher))
        self.assertIn("待核对判分", self.read(self.detail + "/review/open", self.teacher))
        self.assertIn("开考时的试卷需要老师核对", self.read(self.s.process_url + "/result"))
        review = self.read(self.s.process_url + "/review")
        self.assertIn("等老师核对后判分", review)
        self.assertNotIn("尚未提交", review)


class MediaTest(ReviewTest):
    """Files are not copied with a paper. A teacher is told when one is replaced or missing."""

    def test_replaced_and_missing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            static = Path(folder)
            names = ("listening/part.wav", "charts/map.png", "writing_tests/images/task.png")
            for name in names:
                (static / name).parent.mkdir(parents=True, exist_ok=True)
                (static / name).write_bytes(b"original")
            for section, change in (
                ("listening", lambda p: p["sections"][0].update(audio="part.wav")),
                (
                    "reading",
                    lambda p: p["passages"][0]["groups"][0].update(img_local="charts/map.png"),
                ),
                ("writing", lambda p: p["tasks"][0].update(image="images/task.png")),
            ):
                paper = json.loads(self.s.paper(section).read_text())
                change(paper)
                self.s.paper(section).write_text(json.dumps(paper))
            with patch.object(self.s.app, "_static_folder", folder):
                self.begin("reading")
                self.draft("reading", {"1": "TRUE"})
                self.assertNotIn("本场的媒体文件", self.read(self.detail, self.teacher))
                (static / names[0]).write_bytes(b"replaced")  # same length, same path
                (static / names[1]).unlink()
                self.submit("reading")  # the answers are safe whatever happens to the files
                with self.s.app.app_context():
                    known = db.session.get(MockExamBinding, self.s.session_id).media_json
                    self.assertEqual(len(json.loads(known)), 3)
                    changed = media.differences(known)
                self.assertEqual(
                    changed, (["/static/listening/part.wav"], ["/static/charts/map.png"])
                )
                detail = self.read(self.detail, self.teacher)
                self.assertIn("同一路径换成了别的文件", detail)
                self.assertIn("文件缺失", detail)
        self.assertEqual(self.scores(), ((1, 1), (1, 1)))


class PaperTableTest(ReviewTest):
    def database(self):
        return self.s.root / "synthetic.db"

    def test_script_creates_the_model_tables_and_leaves_others_alone(self):
        path = Path(self.s.directory) / "older.db"
        self.assertTrue(create_tables(path, dry_run=True))
        self.assertFalse(path.exists())
        with self.assertRaises(ValueError):
            create_tables(path)
        with closing(sqlite3.connect(path)) as old, old:
            old.execute("CREATE TABLE mock_exam_session (id INTEGER)")
        create_tables(path)
        create_tables(path)
        with (
            closing(sqlite3.connect(path)) as scripted,
            closing(sqlite3.connect(self.database())) as modeled,
        ):
            for model in (MockExamBinding, MockExamPaperCopy):
                query = f"PRAGMA table_info({model.__tablename__})"
                self.assertEqual(
                    scripted.execute(query).fetchall(), modeled.execute(query).fetchall()
                )
            count = "SELECT count(*) FROM sqlite_master WHERE type = 'table'"
            self.assertEqual(scripted.execute(count).fetchone(), (3,))

    def test_report_counts_what_is_still_needed(self):
        self.finish()
        rows = report(self.database())
        self.assertEqual(
            {row[1]: row[3:] for row in rows},
            dict.fromkeys(("listening", "reading", "writing"), (1, 1)),
        )
        self.assertTrue(all(row[2] > 10 for row in rows))
        self.publish()
        self.assertEqual({row[3:] for row in report(self.database())}, {(1, 0)})


if __name__ == "__main__":
    unittest.main()
