"""One address for each file of a paper: the exam page, the review and every check use the same.

The addresses come from the pages themselves, and each is asked for as a browser would.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from html import unescape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin

from models import MockExam
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services import mock_exam_review as review
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_copy import WebPaperTest

SOURCES = Path(__file__).parent / "helpers" / "exam_page_sources.js"
ASSETS = "/practice/sprint/assets/"
KEPT, GONE = "a" * 64, "b" * 64
ELSEWHERE = "https://example.com/files/"


class FilesTest(WebPaperTest):
    def setUp(self):
        super().setUp()
        self.static = self.s.root / "static"
        self.s.app.static_folder = str(self.static)
        for name in (
            "writing_tests/images/chart.png",
            "writing_tests/charts/chart.png",
            "writing_tests/two words 图.png",
            "charts/chart.png",
            "maps/map.png",
            "listening/part1.mp3",
            "listening/Part 2.MP3",
            "listening/ielts20/part.m4a",
            "listening/part.aac",
            "listening/paper.json",  # there, and nobody ever gets it
        ):
            self.file(self.static / name)
        for name in ("writing_tests/images/empty.png", "maps/empty.png", "listening/empty.mp3"):
            self.file(self.static / name, b"")
        for name in (KEPT + ".png", KEPT + ".mp3", "part1.mp3"):  # the last is never served
            self.file(self.s.root / "state/assets" / name)

    def file(self, path, content=b"synthetic"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def change(self, section, change):
        """In the library."""
        path = self.s.paper(section)
        paper = exam_payload(section)
        change(paper)
        path.write_text(json.dumps(paper))
        return paper

    def gets(self, source, client=None):
        """Whether a browser, the student's if no other, gets a file from this address of a page."""
        address = urljoin(f"http://localhost{self.s.process_url}/reading", source)
        reply = (client or self.s.client).get(address, follow_redirects=True)
        return reply.status_code == 200 and bool(reply.data)


class PictureOfAWritingTaskTest(FilesTest):
    """The check passed /static/…, the exam page asked for /static/writing_tests//static/…"""

    SHOWN = (
        "images/chart.png",
        "charts/chart.png",
        "writing_tests/images/chart.png",
        "/writing_tests/images/chart.png",
        "/static/writing_tests/images/chart.png",
        "/static/charts/chart.png",
        "images\\chart.png",
        "two words 图.png",
    )
    LOST = (
        "images/gone.png",
        "images/empty.png",
        "/static/images/chart.png",
        "../charts/chart.png",
        ELSEWHERE + "chart.png",
        "images/",
    )

    def picture(self, value):
        return self.change("writing", lambda paper: paper["tasks"][0].update(image=value))

    def test_the_exam_and_the_review_show_what_the_check_found(self):
        for value in self.SHOWN:
            with self.subTest(value):
                self.fresh_sitting()
                paper = self.picture(value)
                self.begin("writing")
                [source] = re.findall(r'<img class="[^"]*" src="([^"]*)"', self.page("writing"))
                self.assertTrue(self.gets(unescape(source)), source)
                reviewed = review.build_writing_review_tasks(paper)[0]["image_src"]
                self.assertEqual(unescape(source), reviewed)

    def test_no_clock_starts_for_a_picture_which_the_page_cannot_get(self):
        for value in self.LOST:
            with self.subTest(value):
                self.fresh_sitting()
                url = self.s.listening_context()["start_url"]
                self.picture(value)
                self.assertEqual(self.start(url, 404)["code"], "paper_unavailable")
                self.page("listening", 404)
                self.assertEqual(self.clock(), (None, None))

    def test_a_picture_which_is_gone_later_stops_the_clock_of_writing(self):
        self.picture("/static/charts/chart.png")
        self.begin("reading")
        self.submit("reading")
        (self.static / "charts/chart.png").unlink()
        self.assertIn("还没有开始计时", self.page("writing", 503))
        self.assertEqual(self.clock("writing"), (None, None))


@unittest.skipUnless(shutil.which("node") or os.environ.get("CI"), "needs Node")
class ObjectivePagesTest(FilesTest):
    IMAGES = (
        "maps/map.png",
        "maps/gone.png",
        "maps/empty.png",
        "/static/maps/map.png",
        "/maps/map.png",
    )
    IMAGES += (
        ASSETS + KEPT + ".png",
        ASSETS + GONE + ".png",
        ELSEWHERE + "map.png",
        "//example.com/a.png",
        "///static/maps/map.png",
    )
    RECORDINGS = ("part1.mp3", "Part 2.MP3", "ielts20/part.m4a", "part.aac", "part1.mp3?v=2")
    RECORDINGS += ("Part%202.MP3", "../listening/part1.mp3")
    RECORDINGS += ("/static/listening/part1.mp3", ASSETS + KEPT + ".mp3")
    RECORDINGS += (
        "paper.json",
        "absent.aac",
        "/static/listening/absent.flac",
        "empty.mp3",
        "ABSENT.MP3",
    )
    RECORDINGS += (ASSETS + GONE + ".mp3", ASSETS + "part1.mp3", ELSEWHERE + "part1.mp3")
    RECORDINGS += ("//example.com/part1.mp3", "/static/listening/", "/assets/absent.mp3")

    def papers(self):
        labels = {"desc": "Label the plan below. Write NO MORE THAN TWO WORDS."}
        for section in ("listening", "reading"):
            for field in ("img_local", "img_url"):
                for value in self.IMAGES:
                    paper = exam_payload(section)
                    [unit] = paper["sections" if section == "listening" else "passages"]
                    unit["audio"] = "part1.mp3"
                    group = unit["groups"][0]
                    group.update(labels, type=7, **{field: value})
                    group["questions"][0].update(answer="garden", options=[])
                    yield (section, field, value), paper, unit
        for value in self.IMAGES:
            paper = exam_payload("reading")
            paper["passages"][0]["content"]["images"] = [{"url": value}]
            yield ("reading", "figure", value), paper, paper["passages"][0]
        for value in self.RECORDINGS:
            paper = exam_payload("listening")
            paper["sections"][0]["audio"] = value
            yield ("listening", "audio", value), paper, paper["sections"][0]

    def reviewed(self, section, paper):
        """The images which the teacher and the student see when they go through the answers."""
        [meta] = review.build_question_index(paper, section).values()
        figures = [entry["src"] for entry in (meta["source"] or {}).get("images", [])]
        return figures + [source for source in [meta["group_image_src"]] if source]

    def wanted(self):
        """The papers above, with the addresses for which their pages ask."""
        cases = list(self.papers())
        rows = [{"section": name[0], "unit": unit} for name, _paper, unit in cases]
        run = subprocess.run(
            ["node", str(SOURCES)],
            input=json.dumps(rows),
            capture_output=True,
            text=True,
            check=True,
        )
        for (name, paper, _unit), page in zip(cases, json.loads(run.stdout), strict=True):
            yield name, paper, page["images"] if name[1] != "audio" else [page["recording"]]

    def test_every_check_looks_where_the_page_gets_it(self):
        seen = {"shown": 0, "refused": 0, "unknown": 0}
        # What this site does not serve itself. Nobody can look it up here.
        elsewhere = re.compile(f"https?:|/(?!static/|{ASSETS[1:]})")
        teacher = self.s.teacher_client()  # who gets everything which the site serves
        for name, paper, wanted in self.wanted():
            with self.subTest(name), self.s.app.app_context():
                if any(elsewhere.match(source) for source in wanted):
                    expected = "unknown"
                else:
                    shown = bool(wanted) and all(self.gets(source, teacher) for source in wanted)
                    expected = "shown" if shown else "refused"
                refused = papers.obstacle(name[0], paper, "")
                unknown = media.unknown(name[0], paper)
                answer = "refused" if refused else "unknown" if unknown else "shown"
                self.assertEqual(answer, expected, (wanted, refused, unknown))
                if not refused and name[1] != "audio":
                    self.assertEqual(self.reviewed(name[0], paper), wanted)
                seen[answer] += 1
        self.assertEqual(sum(seen.values()), len(list(self.papers())))
        self.assertTrue(all(count >= 5 for count in seen.values()), seen)

    def test_the_student_gets_everything_which_the_page_of_a_started_paper_shows(self):
        """And nobody else does: the library is closed to a browser without a sitting."""
        stranger = self.s.app.test_client()
        behind = 0
        for name, paper, wanted in self.wanted():
            with self.s.app.app_context():
                if papers.obstacle(name[0], paper, "") or media.unknown(name[0], paper):
                    continue
            with self.subTest(name):
                self.fresh_sitting()
                self.s.paper(name[0]).write_text(
                    json.dumps({**paper, "id": f"synthetic-{name[0]}"})
                )
                self.begin(name[0])
                for source in wanted:
                    self.assertTrue(self.gets(source), source)
                    library = source.startswith(("/static/listening/", ASSETS))
                    self.assertEqual(self.gets(source, stranger), not library, source)
                    behind += library
        self.assertGreaterEqual(behind, 5)

    def test_no_clock_starts_for_a_recording_which_the_page_cannot_get(self):
        for value in ("absent.aac", "/static/listening/absent.flac", ELSEWHERE + "part1.mp3"):
            with self.subTest(value):
                self.fresh_sitting()
                self.change("listening", lambda p, v=value: p["sections"][0].update(audio=v))
                url = self.s.listening_context()["start_url"]
                self.assertEqual(self.start(url, 503)["code"], "recording_missing")
                self.assertEqual(self.clock(), (None, None))


class TeacherTest(FilesTest):
    """Whoever makes an exam, or takes it into use again, learns what would stop its students."""

    def setUp(self):
        super().setUp()
        # The routes import their loaders from "app", which must be the isolated one here.
        self.enterContext(patch.dict(sys.modules, {"app": self.s.module}))
        self.teacher = self.s.teacher_client()

    def recording(self, value):
        self.change("listening", lambda paper: paper["sections"][0].update(audio=value))

    def create(self):
        form = {f"{k}_test_id": f"synthetic-{k}" for k in papers.SECTIONS} | {"name": "New"}
        reply = self.teacher.post("/admin/mock-exams/create", data=form)
        if reply.status_code == 302:
            with self.teacher.session_transaction() as session:
                return True, "".join(text for _kind, text in session.pop("_flashes", []))
        return False, reply.get_data(as_text=True)

    def exams(self):
        with self.s.app.app_context():
            return MockExam.query.count()

    def test_an_exam_needs_its_recordings(self):
        before = self.exams()
        for value in ("absent.aac", "gone.mp3", ELSEWHERE + "part1.mp3", "long" * 99 + ".mp3"):
            self.recording(value)
            created, page = self.create()
            self.assertEqual((created, self.exams()), (False, before))
            self.assertIn("所选试卷不能使用：听力第 1 部分的录音缺失", page)
        self.recording("part1.mp3")
        created, said = self.create()
        self.assertTrue(created)
        self.assertNotIn("无法由系统核对", said)

    def test_what_only_a_browser_can_tell_is_named(self):
        self.recording("/assets/part1.mp3")
        created, said = self.create()
        self.assertTrue(created)
        self.assertIn("听力第 1 部分的录音（/assets/part1.mp3）无法由系统核对", said)

    def test_taking_an_exam_into_use_again(self):
        url = f"/admin/mock-exams/{self.s.exam_id}/toggle-active"
        self.recording("part1.mp3")
        self.assertEqual(self.teacher.post(url).get_json(), {"ok": True, "is_active": False})
        self.assertEqual(self.teacher.post(url).get_json(), {"ok": True, "is_active": True})
        self.recording("gone.mp3")
        self.assertEqual(self.teacher.post(url).get_json(), {"ok": True, "is_active": False})
        reply = self.teacher.post(url).get_json()  # those who sit it already have to get back in
        self.assertTrue(reply["is_active"])
        self.assertIn("还不能开考：听力第 1 部分的录音缺失", reply["notice"])
        self.recording("/assets/part1.mp3")
        self.assertNotIn("notice", self.teacher.post(url).get_json())
        reply = self.teacher.post(url).get_json()
        self.assertIn("听力第 1 部分的录音（/assets/part1.mp3）无法由系统核对", reply["notice"])


if __name__ == "__main__":
    unittest.main()
