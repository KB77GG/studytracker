"""Build a pair exclusively from synthetic content, before either clock starts."""

import json
import math
import runpy
import wave
from array import array
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[5]
LISTENING = "ielts18_test3"
READING = "ielts10_test1_reading"


def large_tone(path, index, seconds):
    rate = 96000
    samples = array(
        "h", (round(8000 * math.sin(math.tau * (300 + 80 * index) * i / rate)) for i in range(rate))
    )
    with wave.open(str(path), "wb") as wav:
        wav.setparams((2, 2, rate, 0, "NONE", ""))
        stereo = array("h", (x for v in samples for x in (v, v)))
        wav.writeframes(stereo.tobytes() * seconds)


def materials(tree, seconds, bulk=False):
    fixture = runpy.run_path(str(ROOT / "tests/desktop_exam_fixture.py"))
    fixture["corrections"](tree)
    audio = tree / "static/listening"
    audio.mkdir(exist_ok=True)
    for key, ref, bounds in (
        ("sections", LISTENING, [0, 10, 20, 30, 40]),
        ("passages", READING, [0, 13, 26, 40]),
    ):
        listening = key == "sections"
        paper = dict(
            id=ref,
            title="Synthetic",
            source="idictation_xyy" if listening else "idictation_reading",
            book=18 if listening else 10,
            test=3 if listening else 1,
        )
        units = paper[key] = []
        for i, (a, b) in enumerate(zip(bounds, bounds[1:], strict=False), 1):
            qs = [
                dict(
                    id=str(n),
                    number=n,
                    question=f"One word {n}",
                    title=f"Question {n}",
                    answer="orchard",
                )
                for n in range(a + 1, b + 1)
            ]
            unit = dict(title=f"Unit {i}", groups=[dict(type=1, title="One word", questions=qs)])
            if listening:
                unit.update(section=i, audio=f"tone-{i}.wav")
                if bulk:
                    large_tone(audio / unit["audio"], i, seconds)
                else:
                    (audio / unit["audio"]).write_bytes(fixture["tone"](i, seconds))
                fixture["checked"](tree / "static", unit["audio"])
            else:
                unit.update(
                    id=f"passage{i}",
                    passage=i,
                    content=dict(
                        title=unit["title"],
                        paragraphs=[dict(label="A", text=f"Synthetic passage {i}.")],
                    ),
                )
            units.append(unit)
        folder = tree / "static" / ("listening_tests" if listening else "reading_tests")
        folder.mkdir(exist_ok=True)
        (folder / (ref + ".json")).write_text(json.dumps(paper))


def run(app, manifest):
    from models import MockExam, MockExamSession, db
    from services import exam_integrity

    with app.app_context():
        path = Path(db.engine.url.database)
        assert path.name == "app.sqlite" and "w6-d0-env-" in str(path)
        mode = (path.parent / "mode").read_text()
        assert mode in ("desk", "wake", "cutoff", "online", "deadline", "long", "crash", "locked")
        assert not MockExamSession.query.count()
        exam = MockExam(
            name="Synthetic 80",
            listening_test_id=LISTENING,
            reading_test_id=READING,
            listening_minutes=1,
            reading_minutes=2 if mode == "long" else 1,
            pincode=uuid4().hex[:6],
        )
        db.session.add(exam)
        db.session.flush()
        db.session.add(
            MockExamSession(
                exam_id=exam.id,
                student_name="Synthetic",
                student_profile_id=manifest["pwa1"]["users"]["b"]["profile"],
                access_token=uuid4().hex,
            )
        )
        db.session.commit()
        exam_integrity.set_policy(exam.id, "enforce")
        return {"created": True}
