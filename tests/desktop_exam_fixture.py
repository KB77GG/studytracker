"""Synthetic Cambridge-shaped IELTS pair for isolated desktop checks."""

import hashlib
import io
import json
import math
import wave
from pathlib import Path
from runpy import run_path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
L = run_path(str(ROOT / "desktop_listening_fixture.py"))
R = run_path(str(ROOT / "desktop_reading_fixture.py"))


def tone(index, seconds):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 1, 8000, 0, "NONE", ""))
        wav.writeframes(
            bytes(
                128 + round(30 * math.sin(math.tau * (300 + index * 80) * i / 8000))
                for i in range(8000)
            )
            * seconds
        )
    return buf.getvalue()


def complete(paper):
    """A published paper has the questions 1 to 40: add those which the tests have no use for."""
    units = paper.get("sections") or paper["passages"]
    used = {q["number"] for unit in units for group in unit["groups"] for q in group["questions"]}
    rest = [
        dict(id=f"more{n}", number=n, title=f"Word {n}", answer="orchard")
        for n in range(1, 41)
        if n not in used
    ]
    units[-1]["groups"].append(dict(type=1, title="Write ONE WORD.", questions=rest))
    return paper


def checked(static, *names):
    """Put the synthetic WAV files on the list of checked recordings, as whole ones."""
    path = static.parent / "data/listening_recordings.json"
    known = json.loads(path.read_text())["recordings"] if path.exists() else {}
    for name in names:
        raw = (static / "listening" / name).read_bytes()
        with wave.open(io.BytesIO(raw)) as sound:
            seconds = sound.getnframes() / sound.getframerate()
        row = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "seconds": seconds}
        known.setdefault("listening/" + name, []).append(row)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"schema_version": 2, "recordings": known}))


def papers(static, seconds=12):
    listening, reading = complete(L["paper"]()), complete(R["paper"]())
    folder = static / "listening"
    folder.mkdir(exist_ok=True)
    for index, unit in enumerate(listening["sections"], 1):
        unit["audio"] = f"synth-{index}.wav"
        unit["groups"][0].pop("img_local", None)
        unit["groups"][0].pop("img_url", None)
        (folder / unit["audio"]).write_bytes(tone(index, seconds))
        checked(static, unit["audio"])
    for kind, data in (("listening", listening), ("reading", reading)):
        folder = static / (kind + "_tests")
        folder.mkdir(exist_ok=True)
        (folder / (data["id"] + ".json")).write_text(json.dumps(data))
    return listening, reading


def corrections(tree):
    path = tree / "data/cambridge_content_corrections/listening_answers.json"
    assert not path.exists() and path.resolve().is_relative_to(tree.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    counts = {"ielts4_test1": ["11"], "ielts6_test1": ["7", "19", "32"]}
    assert L["TEST"] not in counts
    path.write_text(
        json.dumps(
            {
                "tests": {
                    k: {"questions": {i: {"answer": "unrelated"} for i in ids}}
                    for k, ids in counts.items()
                }
            }
        )
    )


def seed(profile_id, mode="enforce"):
    from models import MockExam, MockExamSession, db
    from services import exam_integrity

    exam = MockExam(
        name="冬季听读测评",
        listening_test_id=L["TEST"],
        reading_test_id=R["TEST"],
        pincode=uuid4().hex[:6],
    )
    db.session.add(exam)
    db.session.flush()
    run = MockExamSession(
        exam_id=exam.id,
        student_name="Synthetic",
        student_profile_id=profile_id,
        access_token=uuid4().hex,
    )
    db.session.add(run)
    db.session.flush()
    pair = exam.id, run.id
    db.session.commit()
    exam_integrity.set_policy(pair[0], mode, max_leaves=1)
    return pair
