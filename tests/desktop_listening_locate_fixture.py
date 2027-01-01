"""An invented workshop. Render real desktop pages and grade only the submitted answers."""

import base64
import hashlib
import io
import json
import runpy
import sys
import wave
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.modules["app"] = None
VIEW = runpy.run_path(str(HERE / "test_desktop_listening_gallery.py"))
FIXTURE = runpy.run_path(str(HERE / "desktop_listening_fixture.py"))
from services.desktop_listening_clips import candidates  # noqa: E402
from services.desktop_listening_images import Figure  # noqa: E402
from services.ielts_practice_scoring import grade_listening_test_answers  # noqa: E402

# A synthetic 32 × 16 PNG of two colour swatches, lawn and water.
FIGURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAQCAIAAAD4YuoOAAAAIklEQVR4nGOYur+G"
    "JJS+4iBJiGHUglELRi0YtWDUgqFgAQBp46AuY35dWwAAAABJRU5ErkJggg=="
)
DURATION = 54
LINES = [
    ("Welcome to our community garden workshop.", "欢迎参加社区花园工作坊。"),
    ("We'll meet inside the greenhouse at nine.", "九点我们在温室里集合。"),
    ("On a dry morning we start by digging the vegetable beds.", "天晴时，我们先给菜地松土。"),
    ("Tomorrow's forecast is for rain, though.", "不过，天气预报说明天有雨。"),
    ("If it rains, we'll sow seeds indoors instead.", "如果下雨，我们就先在室内播种。"),
    ("The garden will supply all the seeds.", "种子全部由花园提供。"),
    ("Please bring your own boots.", "请自备靴子。"),
    ("You can borrow a pair of gloves from us.", "手套可以向我们借。"),
    ("After lunch, meet by the pond at two.", "午饭后两点在池塘边集合。"),
    ("We'll look for dragonflies near the water.", "我们会在水边寻找蜻蜓。"),
    ("Then we'll count the frogs together.", "接着一起数青蛙。"),
    ("The café closes early, so bring a snack.", "咖啡馆关门早，请带点零食。"),
    ("The final activity is making a flower pot.", "最后一项活动是制作花盆。"),
    ("Before you leave, choose a seedling to take home.", "离开前，请挑一株幼苗带回家。"),
]


def options(*words):
    return [dict(title=key, content=word) for key, word in zip("ABC", words, strict=True)]


def question(number, title, answer, analysis, **extra):
    return dict(
        id=f"q{number}", number=number, title=title, answer=answer, analysis=analysis, **extra
    )


def source():
    paper = FIXTURE["paper"]()
    # Pre-frozen invented paper. The scorer must never consult a library key.
    paper.update(answer_rules="fixture", title="Community garden workshop")
    section = paper["sections"][1]
    section.update(
        question_name=paper["title"],
        transcript=[dict(en=en, cn=cn) for en, cn in LINES],
        groups=[
            dict(
                type=1,
                title="Write ONE WORD.",
                questions=[
                    question(11, "Meeting point at 9 am", "greenhouse", "注意 inside 后面的地点。"),
                ],
            ),
            dict(
                type=2,
                title="Choose ONE letter.",
                questions=[
                    question(
                        12,
                        "What will the group do first if it rains?",
                        "C",
                        "前两句说的是晴天安排和天气预报，最后一句才给出雨天的活动。",
                        options=options("Dig the beds", "Visit the café", "Sow seeds indoors"),
                    ),
                ],
            ),
            dict(
                type=2,
                title="Choose TWO letters.",
                collect_option=dict(list=options("Seeds", "Boots", "Gloves")),
                questions=[
                    question(
                        n,
                        "Which TWO items will the garden provide?",
                        "A,C",
                        "种子由花园提供，手套可以借用，靴子要自备。",
                    )
                    for n in (13, 14)
                ],
            ),
            dict(
                type=1,
                title="Write ONE WORD for each answer.",
                questions=[
                    question(15, "Meeting place after lunch", "pond", "by the pond 指在池塘边。"),
                    question(
                        16,
                        "The afternoon session starts at ___ o'clock.",
                        "two",
                        "at two 指下午两点。",
                    ),
                ],
            ),
            dict(
                type=2,
                title="Choose TWO letters.",
                questions=[
                    question(
                        17,
                        "Which TWO animals will the group observe?",
                        "A,C",
                        "先找蜻蜓，再数青蛙。",
                        options=options("Dragonflies", "Ducks", "Frogs"),
                    ),
                ],
            ),
            dict(
                type=2,
                title="Choose ONE letter.",
                questions=[
                    question(
                        18,
                        "Why should visitors bring a snack?",
                        "B",
                        "咖啡馆会提前关门。",
                        options=options(
                            "Lunch is cancelled", "The café closes early", "There is no café"
                        ),
                    ),
                ],
            ),
            dict(
                type=1,
                title="Write ONE WORD for each answer.",
                questions=[
                    question(19, "Visitors will make a flower ___.", "pot", "flower pot 指花盆。"),
                    question(
                        20, "Each visitor may take home a ___.", "seedling", "可带走的是一株幼苗。"
                    ),
                ],
            ),
        ],
    )
    return paper


def recording():
    # A constant synthetic test signal for native seeking and playback, not speech.
    buf = io.BytesIO()
    with wave.open(io.BytesIO(FIXTURE["tone"]()), "rb") as track, wave.open(buf, "wb") as out:
        out.setparams(track.getparams())
        out.writeframes(track.readframes(track.getframerate()) * DURATION)
    return buf.getvalue()


def workshop_clips(section, projected, submission):
    # Model the upstream web alignment. Only the actual desktop locator chooses
    # a sentence, keeps a span or omits the question from the receipt.
    rows = section["transcript"]
    for i, row in enumerate(rows):
        row.update(order=i, start=i * 3.5, end=i * 3.5 + 3)
    digest = hashlib.sha256(recording()).hexdigest()
    timeline = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    section["audio_timeline"] = dict(
        version=1, available=True, fingerprint=timeline, basis="source_original"
    )
    inventory = {section["audio"]: dict(duration=DURATION, sha256=digest, timeline=timeline)}
    spans = {
        11: (0, 1),
        12: (2, 4),
        13: (5, 7),
        14: (5, 7),
        15: (8, 9),
        16: (8, 9),
        17: (9, 10),
        18: (11, 11),
        19: (12, 13),
    }
    for group in section["groups"]:
        for item in group["questions"]:
            if item["number"] in spans:
                first, last = spans[item["number"]]
                item["audio_review"] = dict(
                    available=True,
                    timeline_fingerprint=timeline,
                    basis="source_original",
                    start=rows[first]["start"],
                    answer_start=rows[first]["start"],
                    end=rows[last]["end"],
                    answer_end=rows[last]["end"],
                    evidence=[
                        dict(text=r["en"], translation=r["cn"]) for r in rows[first : last + 1]
                    ],
                )
    return candidates(section, projected, submission, digest, inventory)


def grade(data, paper):
    assert data["task_id"] == 8 and data["section_number"] == 2
    result = grade_listening_test_answers(paper, data["answers"], section_number=2)
    section = dict(paper, sections=[paper["sections"][1]])
    review = VIEW["payload"](section, True)
    submission = dict(
        task_id=8,
        test_id=paper["id"],
        attempt_count=1,
        answers=data["answers"],
        results=result["results"],
        correct_count=result["correct"],
        total_count=result["total"],
        wrong_numbers=result["wrong_numbers"],
    )
    return dict(
        ok=True,
        synced=True,
        received=True,
        attempt_id=27,
        material_version=VIEW["VERSION"],
        review=review,
        answer_clips=workshop_clips(section["sections"][0], review["sections"][0], submission),
        result=result,
        submission=submission,
    )


def pages(paper):
    desk = runpy.run_path(str(HERE / "test_desktop_gallery.py"))["DesktopGalleryTest"]()
    desk.setUp()
    section = dict(paper, sections=[paper["sections"][1]])
    render = VIEW["render"]
    project = VIEW["payload"]

    def with_figure(source):
        data = project(source)
        # Simulate an approved figure only in the original HTML, never in review JSON.
        Figure(3, "png", FIGURE).embed(data)
        return data

    with patch.dict(render.__globals__, payload=with_figure):
        task, receipt = render(section), render(section, 27)
    return dict(
        path=VIEW["PATH"],
        nonce=VIEW["NONCE"],
        version=VIEW["VERSION"],
        test_id=paper["id"],
        task=task,
        receipt=receipt,
        home=desk.desk(),
        recording=base64.b64encode(recording()).decode(),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            grade(json.load(sys.stdin), source()) if sys.argv[1:] == ["grade"] else pages(source())
        )
    )
