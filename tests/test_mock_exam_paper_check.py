"""A paper which cannot be shown whole or marked starts no clock and replaces nothing."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from models import MockExamBinding, db
from practice_tables import normalize_practice_tables
from services import mock_exam_paper_check as check
from services import mock_exam_paper_copy as papers
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_copy import STEM, WebPaperTest

STATIC = Path(__file__).resolve().parents[1] / "static"
# Defects of the material itself, for the teachers to correct. Any other paper must pass.
KNOWN = {"reading_jijing_92_test_58": "阅读第 30 题的标准答案不在选项里"}


def unit(paper):
    return (paper.get("sections") or paper.get("passages"))[0]


def group(paper):
    return unit(paper)["groups"][0]


def question(paper):
    return group(paper)["questions"][0]


def twice(paper):
    group(paper)["questions"].append(deepcopy(question(paper)))


OBJECTIVE = {
    "no groups": lambda p: unit(p).update(groups=[]),
    "groups are null": lambda p: unit(p).update(groups=None),
    "no questions": lambda p: group(p).update(questions=[]),
    "no answer": lambda p: question(p).pop("answer"),
    "blank answer": lambda p: question(p).update(answer=" . "),
    "answer is not offered": lambda p: question(p).update(answer="MAYBE"),
    "no stem": lambda p: question(p).update(title=""),
    "no options left": lambda p: question(p).update(options=[{"key": ""}]),
    "nowhere to answer": lambda p: group(p).update(collect="Notes without a gap"),
    "same number twice": twice,
    "missing image": lambda p: group(p).update(img_local="reading_tests/images/gone.png"),
    "not a question": lambda p: group(p).update(questions=["1"]),
}
DAMAGE = {
    "listening": OBJECTIVE
    | {
        "no sections": lambda p: p.update(sections=[]),
        "sections are null": lambda p: p.update(sections=None),
        "no recording": lambda p: unit(p).pop("audio"),
    },
    "reading": OBJECTIVE
    | {
        "no passages": lambda p: p.update(passages=[]),
        "passages are null": lambda p: p.update(passages=None),
        "no text": lambda p: unit(p)["content"].update(paragraphs=[]),
    },
    "writing": {
        "tasks are null": lambda p: p.update(tasks=None),
        "no tasks": lambda p: p.update(tasks=[]),
        "one task": lambda p: p["tasks"].pop(),
        "no prompt": lambda p: p["tasks"][1].update(prompt=" "),
        "missing image": lambda p: p["tasks"][0].update(image="images/gone.png"),
    },
}
CASES = [(section, name) for section, names in DAMAGE.items() for name in names]


def damaged(section, name):
    paper = exam_payload(section)
    DAMAGE[section][name](paper)
    return paper


class ClockTest(WebPaperTest):
    """P1-1, on the web: every section, whether its paper is fixed already or not."""

    def damage(self, section, name):
        self.s.paper(section).write_text(json.dumps(damaged(section, name)))

    def upto(self, section):
        self.fresh_sitting()
        if section != "listening":
            self.begin("listening")
            self.submit("listening")
        if section == "writing":
            self.page("reading")
            self.submit("reading")

    def test_listening_starts_with_a_whole_set_only(self):
        """The papers of all sections are fixed with it."""
        for section, name in CASES:
            with self.subTest(section=section, damage=name):
                self.fresh_sitting()
                url = self.s.listening_context()["start_url"]
                self.damage(section, name)
                self.assertEqual(self.start(url, 404)["code"], "paper_unavailable")
                self.assertEqual(self.clock(), (None, None))
                page = self.page("listening", 404)
                self.assertIn("还没有开始计时", page)
                self.assertNotIn(STEM, page)
                with self.s.app.app_context():
                    self.assertEqual(papers.versions(self.row()), {})

    def test_paper_fixed_before_this_check_existed(self):
        for section, name in CASES:
            if section == "listening":
                continue  # its clock starts together with its record
            with self.subTest(section=section, damage=name):
                self.upto(section)
                self.swap(section, name)
                self.assertIn("还没有开始计时", self.page(section, 503))
                self.assertEqual(self.clock(section), (None, None))

    def test_running_section_stays_open(self):
        """Its clock cannot be taken back, so only a page which cannot be built is refused."""
        for section, name in (("reading", "no answer"), ("reading", "missing image")):
            with self.subTest(section=section, damage=name):
                self.upto(section)
                self.page(section)
                self.swap(section, name)
                self.assertIn(STEM, self.page(section))
        self.upto("writing")
        self.page("writing")
        self.swap("writing", "tasks are null")
        self.assertIn("已保存的答案和截止时间不变", self.page("writing", 503))
        self.upto("reading")
        self.page("reading")
        self.swap("reading", "passages are null")
        self.assertIn("已保存的答案和截止时间不变", self.page("reading", 503))

    def swap(self, section, name):
        with self.s.app.app_context():
            version = papers.keep(section, damaged(section, name))
            setattr(db.session.get(MockExamBinding, self.row().id), section + "_version", version)
            db.session.commit()

    def test_teacher_cannot_mark_with_a_paper_without_answers(self):
        self.begin("reading")
        self.lose_record()
        self.submit("reading")
        self.damage("reading", "no answer")
        teacher = self.s.teacher_client()
        detail = f"/admin/mock-exams/{self.s.exam_id}/sessions/{self.s.session_id}"
        self.assertNotIn("js-confirm-paper", teacher.get(detail).get_data(as_text=True))
        with self.s.app.app_context():
            version = papers.digest(damaged("reading", "no answer"))
        reply = teacher.post(detail + "/papers/reading/confirm", json={"version": version})
        self.assertEqual(reply.status_code, 409)
        self.assertEqual(self.score("reading"), (None, None))
        self.restore("reading")
        self.assertIn("js-confirm-paper", teacher.get(detail).get_data(as_text=True))


class RuleTest(unittest.TestCase):
    def accepts(self, section, **data):
        paper = exam_payload(section)
        group(paper).update(data)
        self.assertIsNone(check.problem(section, paper))

    def refuses(self, reason, section, **data):
        paper = exam_payload(section)
        group(paper).update(data)
        self.assertIn(reason, check.problem(section, paper) or "")

    def choice(self, number, answer, options=(), **data):
        return {
            "id": str(number),
            "number": number,
            "title": f"Statement {number}",
            "answer": answer,
            "options": [{"key": key, "title": key} for key in options],
            **data,
        }

    def test_each_damage_is_named_and_an_intact_paper_passes(self):
        for section, names in DAMAGE.items():
            self.assertIsNone(check.problem(section, exam_payload(section)))
            for name in set(names) - {"missing image"}:  # files are looked at elsewhere
                with self.subTest(section=section, damage=name):
                    self.assertTrue(check.problem(section, damaged(section, name)))
            for nothing in (None, [], "paper", {}):
                self.assertTrue(check.problem(section, nothing))

    def test_published_papers_are_full_tests(self):
        paper = exam_payload("reading")
        self.assertIsNone(check.problem("reading", paper, "synthetic-reading"))
        self.assertIn("应有 3 个", check.problem("reading", paper, "ielts10_test1_reading"))

    def test_a_correct_answer_can_be_given(self):
        letters = [{"title": key, "content": key} for key in "ABCDE"]
        bank = {"list": letters}
        two = [self.choice(n, "A,C") for n in (1, 2)]
        for section in ("listening", "reading"):
            self.accepts(section, type=2, questions=two, collect_option=bank)
            self.refuses(
                "不在选项里",
                section,
                type=2,
                questions=[self.choice(n, "A,F") for n in (1, 2)],
                collect_option=bank,
            )
            self.accepts(section, type=8, questions=[self.choice(1, "C")], collect_option=bank)
            self.refuses(
                "不在选项里",
                section,
                type=8,
                questions=[self.choice(1, "F")],
                collect_option=bank,
            )
            self.accepts(section, type=9, questions=[self.choice(1, "A,B", "ABC")])
            self.refuses("不在选项里", section, type=9, questions=[self.choice(1, "A,D", "ABC")])
            for typed in ("garden / the garden", "7.30", "NOT GIVEN", "B"):
                self.accepts(section, type=3, questions=[self.choice(1, typed)])
            self.refuses("没有标准答案", section, type=3, questions=[self.choice(1, " / ")])

    def test_gaps_in_notes_and_tables(self):
        blank = self.choice(1, "garden", title="")
        for section in ("listening", "reading"):
            self.accepts(section, type=4, questions=[blank], collect="They met in the $1$.")
            self.accepts(
                section, type=3, questions=[blank], table={"content": [["Place", "the $1$"]]}
            )
            self.refuses("作答位置", section, type=4, questions=[blank], collect="They met.")
            self.refuses("题目文字", section, type=4, questions=[blank])
        self.accepts("listening", type=7, questions=[blank], img_local="listening_tests/map.png")
        nowhere = "https://example.aliyuncs.com"  # what the source puts where there is no image
        self.refuses("题目文字", "listening", type=7, questions=[blank], img_url=nowhere)


@unittest.skipUnless((STATIC / "reading_tests/catalog.json").exists(), "needs the library")
class LibraryTest(unittest.TestCase):
    """The check must not keep an existing paper from being used."""

    def test_every_full_paper_passes(self):
        found, count = {}, 0
        for folder, section in {
            "listening_tests": "listening",
            "reading_tests": "reading",
            "reading_jijing": "reading",
            "writing_tests": "writing",
        }.items():
            for path in sorted((STATIC / folder).glob("*.json")):
                paper = json.loads(path.read_text(encoding="utf-8"))
                if not paper.keys() & {"sections", "passages", "tasks"}:
                    continue
                paper = papers.freeze(section, normalize_practice_tables(paper))
                count += 1
                if reason := check.problem(section, paper, path.stem):
                    found[path.stem] = reason
        self.assertGreater(count, 200)
        self.assertLessEqual(found.items(), KNOWN.items())


if __name__ == "__main__":
    unittest.main()
