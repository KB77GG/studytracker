"""A paper which cannot be shown whole or marked starts no clock and replaces nothing."""

import html
import json
import os
import shutil
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from models import MockExam, MockExamBinding, db
from practice_tables import normalize_practice_tables
from services import desktop_exam_paper as desktop
from services import mock_exam_paper_check as check
from services import mock_exam_paper_controls as page
from services import mock_exam_paper_copy as papers
from services.ielts_exam_payload import build_simulation_payload
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_copy import STEM, WebPaperTest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


def unit(paper):
    return (paper.get("sections") or paper.get("passages"))[0]


def group(paper):
    return unit(paper)["groups"][0]


def question(paper):
    return group(paper)["questions"][0]


def twice(paper):
    group(paper)["questions"].append(deepcopy(question(paper)))


def next_unit(paper, **data):
    """One more passage, or part, with a question of its own."""
    units = paper.get("sections") or paper["passages"]
    number = len(units) + 1
    units.append(deepcopy(units[0]) | {"id": f"part{number}", "passage": number, "section": number})
    units[-1].update(data)
    units[-1]["groups"][0]["questions"][0].update(id=str(number), number=number)


def full(section):
    """As the published ones: every part, questions 1 to 40."""
    paper = exam_payload(section)
    for _ in range(check.FULL[section] - 1):
        next_unit(paper)
    units = paper.get("sections") or paper["passages"]
    size = -(-40 // len(units))
    for index, part in enumerate(units):
        stem = part["groups"][0]["questions"][0]
        part["groups"][0]["questions"] = [
            stem | {"id": f"q{number}", "number": number}
            for number in range(index * size + 1, min(index * size + size, 40) + 1)
        ]
    return paper


def options_of(section, *keys, words=None):
    """As this page reads them. The two pages use different names for the same thing."""
    value, text = ("title", "content") if section == "listening" else ("key", "text")
    return [{value: key, text: words or "Choice " + key} for key in keys]


def other_page(section):
    return "reading" if section == "listening" else "listening"


def lone_paragraph(paper):
    """The list of paragraphs to choose from is made from their letters."""
    group(paper).update(desc="Which paragraph contains the following information?")
    question(paper).update(options=[], answer="B")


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
    "id with a comma": lambda p: question(p).update(id="1,2"),  # joins the ids of a group
    "id is no text": lambda p: question(p).update(id={"n": 1}),
    "no number": lambda p: question(p).pop("number"),
    "number is a word": lambda p: question(p).update(number="one"),
    "fewer questions than stated": lambda p: p.update(question_count=2),
    "image is an object": lambda p: group(p).update(img_local={"source": "map.png"}),
    "image address leads nowhere": lambda p: group(p).update(img_url="https://example.com/"),
    "nothing to label": lambda p: group(p).update(desc="Label the map below. Write A-C."),
    "letters without words": lambda p: question(p).update(
        answer="A", options=[{"key": k, "title": k} for k in "ABC"]
    ),
}
DAMAGE = {
    "listening": OBJECTIVE
    | {
        "no sections": lambda p: p.update(sections=[]),
        "sections are null": lambda p: p.update(sections=None),
        "no recording": lambda p: unit(p).pop("audio"),
        "map without its image": lambda p: group(p).update(type=7),
        "options of a reading paper": lambda p: question(p).update(
            answer="A", options=options_of("reading", *"ABC")
        ),
    },
    "reading": OBJECTIVE
    | {
        "no passages": lambda p: p.update(passages=[]),
        "passages are null": lambda p: p.update(passages=None),
        "no text": lambda p: unit(p)["content"].update(paragraphs=[]),
        "no id": lambda p: question(p).pop("id"),  # the page sends "undefined" then
        "passage without an id": lambda p: unit(p).pop("id"),
        "passage id is a number": lambda p: unit(p).update(id=1),
        "same passage id twice": lambda p: next_unit(p, id=unit(p)["id"]),
        "figure is an object": lambda p: unit(p)["content"].update(images=[{"url": {"n": 1}}]),
        "answer is not among the paragraphs": lone_paragraph,
        "options of a listening paper": lambda p: question(p).update(
            answer="A", options=options_of("listening", *"ABC")
        ),
    },
    "writing": {
        "tasks are null": lambda p: p.update(tasks=None),
        "no tasks": lambda p: p.update(tasks=[]),
        "one task": lambda p: p["tasks"].pop(),
        "no prompt": lambda p: p["tasks"][1].update(prompt=" "),
        "missing image": lambda p: p["tasks"][0].update(image="images/gone.png"),
        "image is an object": lambda p: p["tasks"][0].update(image={"source": "gone.png"}),
        "chart is not there": lambda p: p["tasks"][0].update(prompt="The chart below shows rain."),
        "same task twice": lambda p: p["tasks"][1].update(task=1),
        "a third task": lambda p: p["tasks"].append(deepcopy(p["tasks"][1])),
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
        for name in (
            "no answer",
            "missing image",
            "no id",
            "no number",
            "same passage id twice",
            "options of a listening paper",
        ):
            with self.subTest(section="reading", damage=name):
                self.upto("reading")
                self.page("reading")
                self.swap("reading", name)
                self.assertIn(STEM, self.page("reading"))
        for name in ("image is an object", "chart is not there"):
            with self.subTest(section="writing", damage=name):
                self.upto("writing")
                self.assertIn('id="essayTask1"', self.page("writing"))
                self.swap("writing", name)
                page = self.page("writing")
                self.assertIn('id="essayTask1"', page)
                self.assertNotIn("<img", page)
        self.swap("writing", "tasks are null")
        self.assertIn("已保存的答案和截止时间不变", self.page("writing", 503))
        self.upto("reading")
        self.page("reading")
        self.swap("reading", "passages are null")
        self.assertIn("已保存的答案和截止时间不变", self.page("reading", 503))

    def test_teacher_cannot_create_an_exam_with_it(self):
        # The route imports its loaders from "app", which must be the isolated one here.
        self.enterContext(patch.dict(sys.modules, {"app": self.s.module}))
        teacher = self.s.teacher_client()
        form = {"name": "Damaged", **{f"{k}_test_id": f"synthetic-{k}" for k in DAMAGE}}
        with self.s.app.app_context():
            before = MockExam.query.count()
        for section, name in CASES:
            with self.subTest(section=section, damage=name):
                paper = damaged(section, name)
                self.s.paper(section).write_text(json.dumps(paper))
                reply = teacher.post("/admin/mock-exams/create", data=form)
                self.restore(section)
                self.assertEqual(reply.status_code, 200)
                page = reply.get_data(as_text=True)
                self.assertIn("所选试卷不能使用", page)
                self.assertIn(html.escape(check.problem(section, paper) or "的题图缺失"), page)
        with self.s.app.app_context():
            self.assertEqual(MockExam.query.count(), before)
        self.assertEqual(teacher.post("/admin/mock-exams/create", data=form).status_code, 302)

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
            "options": [
                {"key": k, "title": k, "text": "Choice " + k, "content": "Choice " + k}
                for k in options
            ],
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
        for section, test_id in {
            "listening": "ielts10_test1",
            "reading": "ielts10_test1_reading",
        }.items():
            with self.subTest(section=section):
                units = check.UNITS[section]
                short = exam_payload(section)
                self.assertIsNone(check.problem(section, short, "synthetic-" + section))
                self.assertIn("应有 ", check.problem(section, short, test_id))
                self.assertIsNone(check.problem(section, full(section), test_id))

                lost = full(section)
                for part in lost[units]:
                    rows = part["groups"][0]["questions"]
                    rows[:] = [row for row in rows if row["number"] != 30]
                self.assertIn("缺少第 30 题", check.problem(section, lost, test_id))
                self.assertIsNone(check.problem(section, lost), "not known to be a full test")
                self.assertIn("现有 39 题", check.problem(section, lost | {"question_count": 40}))

                more = full(section)
                rows = more[units][-1]["groups"][0]["questions"]
                rows.append(rows[-1] | {"id": "q41", "number": 41})
                self.assertIn("多出第 41 题", check.problem(section, more, test_id))

                double = full(section)
                double[units][1]["groups"][0]["questions"][0]["number"] = 1
                self.assertIn("题号", check.problem(section, double, test_id))

    def test_short_papers_stay_usable(self):
        """One part of a test keeps the numbers it had there, as text or as a number."""
        for section in ("listening", "reading"):
            paper = full(section)
            units = check.UNITS[section]
            last = paper[units][-1] | {"passage": 1, "section": 1}
            for number in (int, str):
                for row in last["groups"][0]["questions"]:
                    row["number"] = number(row["number"])
                self.assertIsNone(check.problem(section, paper | {units: [last]}, "one-part"))

    def test_a_listening_question_may_go_by_its_number(self):
        """Its page sends the number then, while the reading page only knows the id."""
        paper = exam_payload("listening")
        question(paper).pop("id")
        self.assertIsNone(check.problem("listening", paper))

    def test_options_are_those_which_this_page_can_send(self):
        for section in ("listening", "reading"):
            own = options_of(section, *"ABC")
            foreign = options_of(other_page(section), *"ABC")
            for rows, reason in ((own, None), (foreign, "选项不完整")):
                one = self.choice(1, "B") | {"options": rows}
                bank = {"list": rows}
                shared = [self.choice(n, "B") for n in (1, 2, 3)]
                pair = [self.choice(n, "A,C") for n in (1, 2)]
                for data in (
                    {"type": 1, "questions": [one]},
                    {"type": 9, "questions": [one | {"answer": "A,C"}]},
                    {"type": 8, "questions": shared, "collect_option": bank},
                    {"type": 2, "questions": pair, "collect_option": bank},
                ):
                    with self.subTest(section=section, type=data["type"], foreign=bool(reason)):
                        if reason:
                            self.refuses(reason, section, **data)
                        else:
                            self.accepts(section, **data)

    def test_paragraphs_to_choose_from(self):
        asks = "Which paragraph contains the following information?"
        rows = [self.choice(1, "B")]
        paper = exam_payload("reading")
        group(paper).update(desc=asks, questions=rows)
        self.assertIn("不在选项里", check.problem("reading", paper))
        unit(paper)["content"]["paragraphs"].append({"label": "B", "text": "Another paragraph."})
        self.assertIsNone(check.problem("reading", paper))

    def test_as_many_choices_as_the_answer_needs(self):
        """The page stops a student who has ticked as many boxes as the question allows."""
        letters = {"list": options_of("listening", *"ABCDE")}
        rows = [self.choice(n, "A,C") for n in (1, 2, 3)]
        self.refuses("不在选项里", "listening", type=2, questions=rows, collect_option=letters)

    NOWHERE = "https://img.oss-cn-beijing.aliyuncs.com/"  # how the source says "no image"

    def test_images(self):
        picture = "listening_tests/map.png"
        for section in ("listening", "reading"):
            labels = {"desc": "Label the plan below.", "questions": [self.choice(1, "garden")]}
            self.refuses("缺少题图", section, **labels)
            self.accepts(section, **labels, img_local=picture)
            self.accepts(section, **labels, img_url="https://example.com/maps/plan.png")
            self.refuses("题图无法识别", section, **labels, img_local=[picture])
            drawn = {"content": [["Product", "$1$"], ["Place", "Promotion"]]}
            self.accepts(section, **labels, table=drawn)
        self.accepts("listening", img_url=self.NOWHERE)  # the page leaves it out
        self.refuses("缺少题图", "listening", **labels, img_url=self.NOWHERE)
        self.refuses("题图无法识别", "reading", img_url=self.NOWHERE)
        self.refuses("题图无法识别", "listening", img_url="maps/map.png")  # the page shows none
        letters = {"list": [{"title": k} for k in "ABC"]}
        rows = [self.choice(n, "B") for n in (1, 2, 3)]
        self.accepts(  # on a map a letter needs no words
            "listening", type=6, questions=rows, collect_option=letters, img_local=picture
        )
        for prompt, needed in {
            "The two maps below show an island.": True,
            "The bar chart illustrates rainfall.": True,
            "Write a letter to a friend about your plan.": False,
        }.items():
            paper = exam_payload("writing")
            paper["tasks"][0]["prompt"] = prompt
            reason = check.problem("writing", paper)
            self.assertEqual(reason, "写作 Task 1 缺少题图" if needed else None, prompt)
            paper["tasks"][0]["image"] = "images/chart.png"
            self.assertIsNone(check.problem("writing", paper))
        self.assertIn(
            "缺少题图", check.problem("writing", exam_payload("writing"), "ielts10_test1_writing")
        )

    def test_a_correct_answer_can_be_given(self):
        letters = [{"key": key, "title": key, "text": key, "content": key} for key in "ABCDE"]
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
        self.refuses("题目文字", "listening", type=3, questions=[blank], img_url=nowhere)
        self.refuses("缺少题图", "listening", type=7, questions=[blank], img_url=nowhere)


NODE = shutil.which("node")


@unittest.skipUnless(NODE or os.environ.get("CI"), "needs Node")
class SavedAnswersTest(unittest.TestCase):
    """Kept answers fit a paper only if its page can have sent each of them."""

    def fits(self, section, answers, **asked):
        questions = asked.pop("questions", [{}])
        paper = exam_payload(section)
        PageTest.ask(section, paper, questions, **asked)
        return check.differences(section, paper, answers)

    def test_what_the_page_can_send(self):
        pair = {"title": "From 【 】 to 【 】", "answer": "one to two"}
        two = [{"answer": "A,C"}, {"answer": "A,C"}]
        together = {"questions": two, "bank": "ABCD", "response_layout": "combined_multi"}
        many = {"options": "ABCD", "response_kind": "multiple_choice_multiple", "answer": "A,C"}
        many["max_selections"] = 2
        for section in ("listening", "reading"):
            for name, answers, asked in (
                ("text", {"1": "any words"}, {}),
                ("nothing", {}, {}),
                ("left out", {"1": ""}, {}),
                ("cleared", {"1": None}, {}),
                ("letter", {"1": "B"}, {"questions": [{"options": "ABC", "answer": "B"}]}),
                ("letters", {"1": "A,D"}, {"questions": [many]}),
                ("letter of a bank", {"1": "D", "2": "D"}, {"questions": two, "bank": "ABCD"}),
                (
                    "two gaps",
                    {"1": "one to two"},
                    {"questions": [pair], "type": 5, "collect": "$1$"},
                ),
            ):
                with self.subTest(section=section, name=name):
                    self.assertEqual(self.fits(section, answers, **asked)[0], [])
        self.assertEqual(self.fits("listening", {"1,2": "A,C"}, **together), ([], ""))

    def test_what_it_cannot_send(self):
        letters = {"questions": [{"options": "ABC", "answer": "B"}]}
        two = [{"answer": "A,C"}, {"answer": "A,C"}]
        together = {"questions": two, "bank": "ABCD", "response_layout": "combined_multi"}
        gone = "作答「%s」存在题目标识「%s」下，现行试卷没有这个标识"
        other = "第 %s 题的作答「%s」不在现行试卷的选项里"
        for section in ("listening", "reading"):
            for name, answers, asked, expected in (
                ("another id", {"q1": "TRUE"}, {}, ([gone % ("TRUE", "q1")], "第 1 题")),
                (
                    "not answered under another id",
                    {"q1": ""},
                    {},
                    (["题目标识「q1」（未作答）在现行试卷里没有"], "第 1 题"),
                ),
                (
                    "one more question",
                    {"1": "B", "2": "x"},
                    letters,
                    ([gone % ("x", "2")], ""),
                ),
                ("a word for a letter", {"1": "TRUE"}, letters, ([other % ("1", "TRUE")], "")),
                ("another letter", {"1": "D"}, letters, ([other % ("1", "D")], "")),
                ("two letters for one", {"1": "A,B"}, letters, ([other % ("1", "A,B")], "")),
            ):
                with self.subTest(section=section, name=name):
                    self.assertEqual(self.fits(section, answers, **asked), expected)
        for name, answers, asked, expected in (
            (
                "two questions made one",
                {"1": "A", "2": "C"},
                together,
                ([gone % ("A", "1"), gone % ("C", "2")], "第 1、2 题"),
            ),
            (
                "one question made two",
                {"1,2": "A,C"},
                {"questions": two, "bank": "ABCD"},
                ([gone % ("A,C", "1,2")], "第 1、2 题"),
            ),
            ("more than allowed", {"1,2": "A,B,C"}, together, ([other % ("1、2", "A,B,C")], "")),
        ):
            with self.subTest(name):
                self.assertEqual(self.fits("listening", answers, **asked), expected)


class PageTest(unittest.TestCase):
    """The check expects the very controls which the pages show, with what they can send."""

    def compare(self, shown, controls=page.controls):
        """``shown``: rows of name, section and unit, each unit as the page receives it."""
        rows = [{"section": section, "unit": part} for _name, section, part in shown]
        run = subprocess.run(
            [NODE or "node", str(ROOT / "tests/helpers/exam_page_controls.js")],
            input=json.dumps(rows),
            capture_output=True,
            text=True,
            check=True,
        )
        count = 0
        for (name, section, part), groups in zip(shown, json.loads(run.stdout), strict=True):
            for number, (asked, real) in enumerate(zip(part["groups"], groups, strict=True)):
                expected = {
                    key: {
                        "kind": control.kind,
                        "values": control.values,
                        "limit": control.limit,
                        "joiner": control.joiner,
                    }
                    for key, control in controls(section, part, asked).items()
                }
                with self.subTest(paper=name, group=number):
                    self.assertEqual(expected, real)
                count += len(real)
        return count

    def test_every_kind_of_question(self):
        gap, two = "She met $1$ in the garden.", "She met $1$ and $1$."
        same = "They sold 【 】 and 【 】 there."
        judge = {"desc": "Do the following statements agree with the text?"}
        kinds = {
            "text": {"type": 3},
            "gap in the notes": {"type": 4, "collect": gap},
            "gap in the table": {"type": 3, "table": {"content": [["Who", gap]]}},
            "no gap": {"type": 4, "collect": "She met nobody."},
            "empty table": {"type": 4, "table": {"content": []}},
            "two gaps for one answer": {"type": 4, "collect": two},
            "form": {"type": 5, "collect": "Name: $1$"},
            "form with two gaps": {"type": 5, "collect": two},
            "form without its gap": {"type": 5, "collect": "Name:"},
            "form with a pair in the question": {
                "type": 5,
                "collect": "Sold: $1$",
                "questions": [{"title": same}],
            },
            "form with one sentence for two questions": {
                "type": 5,
                "collect": "They sold $1$ and $2$ there.",
                "questions": [{"title": same}, {"title": same}],
            },
            "map": {"type": 7, "img_local": "listening_tests/map.png"},
            "map without its image": {"type": 6, "collect": gap},
            "paragraphs": {"type": 8, "desc": "Which paragraph contains this information?"},
            "paragraphs, with options": {
                "type": 8,
                "desc": "Which section contains this?",
                "questions": [{"answer": "A", "options": "ABC"}],
            },
            "statements": judge | {"questions": [{"options": ["TRUE", "FALSE", "NOT GIVEN"]}]},
            "judgments without the instruction": {
                "type": 1,
                "desc": "Answer the questions.",
                "questions": [{"options": ["YES", "NO", "NOT GIVEN"]}],
            },
            "one of three": {"type": 1, "questions": [{"answer": "B", "options": "ABC"}]},
            "two of five": {"type": 9, "questions": [{"answer": "B,D", "options": "ABCDE"}]},
            "bank": {"type": 8, "bank": "ABCD", "questions": [{"answer": "B"}] * 3},
            "bank in the notes": {"type": 4, "bank": "ABCD", "collect": gap},
            "small bank": {"type": 3, "bank": "AB", "questions": [{"answer": "B"}] * 2},
            "bank for one row": {"type": 2, "bank": "ABC", "questions": [{"answer": "B"}]},
            "two together": {"type": 2, "bank": "ABCDE", "questions": [{"answer": "A,E"}] * 2},
            "statements and a bank": judge
            | {
                "bank": ["TRUE", "FALSE", "NOT GIVEN"],
                "questions": [{"answer": "TRUE", "options": ["TRUE", "FALSE", "NOT GIVEN"]}],
            },
        }
        shown = []
        for section in ("listening", "reading"):
            for name, data in kinds.items():
                shown.append((name, section, *self.unit(section, **data)))
        self.assertGreater(self.compare([row[:3] for row in shown]), len(shown))
        self.assertGreater(self.on_the_desktop(shown), len(shown))

    def on_the_desktop(self, shown):
        """The same units, with their originals, as the page of the desktop app receives them."""
        rows = []
        for name, section, part, original in shown:
            lines = part["content"]["paragraphs"] if section == "reading" else []
            groups = [
                desktop._asked(section, asked, source, lines, [], str)
                for asked, source in zip(part["groups"], original["groups"], strict=True)
            ]
            rows.append((name, "desktop", {"groups": groups}))
        return self.compare(rows, lambda _section, _part, asked: desktop.controls(asked))

    @staticmethod
    def ask(section, paper, questions=({},), bank=(), **data):
        """Replace the questions of the paper's first group."""
        asked = group(paper)
        asked.update({"title": "Questions", "desc": "Answer.", "collect": ""} | data)
        asked["questions"] = [
            {"id": str(n), "number": n, "title": f"Question {n}", "answer": "word"}
            | row
            | {"options": options_of(section, *row.get("options", ()))}
            for n, row in enumerate(questions, 1)
        ]
        if bank:
            asked["collect_option"] = {"list": options_of(section, *bank)}

    def unit(self, section, *args, **data):
        paper = exam_payload(section)
        self.ask(section, paper, *args, **data)
        shown = build_simulation_payload(paper, section)[check.UNITS[section]][0]
        return shown, unit(paper)


@unittest.skipUnless((STATIC / "reading_tests/catalog.json").exists(), "needs the library")
class LibraryTest(PageTest):
    """The check must not keep an existing paper from being used."""

    test_every_kind_of_question = None

    def setUp(self):
        self.papers = {}
        gone = json.loads((STATIC / "reading_jijing/offline_tests.json").read_text())
        gone = {row["id"] for row in gone["tests"]}  # nobody can choose these
        for folder, section in {
            "listening_tests": "listening",
            "reading_tests": "reading",
            "reading_jijing": "reading",
            "writing_tests": "writing",
        }.items():
            for path in sorted((STATIC / folder).glob("*.json")):
                paper = json.loads(path.read_text(encoding="utf-8"))
                if paper.keys() & {"sections", "passages", "tasks"} and path.stem not in gone:
                    paper = papers.freeze(section, normalize_practice_tables(paper))
                    self.papers[path.stem] = section, paper
        self.assertGreater(len(self.papers), 200)

    def test_every_full_paper_passes(self):
        found = {name: check.problem(*row, name) for name, row in self.papers.items()}
        self.assertEqual({name: reason for name, reason in found.items() if reason}, {})

    def test_every_control_is_the_one_of_the_page(self):
        shown = []
        for name, (section, paper) in self.papers.items():
            if section in check.UNITS:
                units = check.UNITS[section]
                safe = build_simulation_payload(paper, section)
                rows = zip(safe[units], paper[units], strict=True)
                shown += [(name, section, part, original) for part, original in rows]
        self.assertGreater(self.compare([row[:3] for row in shown]), 8000)
        self.assertGreater(self.on_the_desktop(shown), 8000)


if __name__ == "__main__":
    unittest.main()
