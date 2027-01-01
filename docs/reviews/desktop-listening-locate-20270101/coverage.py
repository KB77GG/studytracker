"""Offline Cambridge regression. Run from the project root, with no account or audio access."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from practice_tables import normalize_practice_tables
from services import desktop_listening, question_type_review
from services.desktop_listening_clips import candidates
from services.ielts_exam_payload import build_review_payload, build_simulation_payload
from services.ielts_practice_scoring import grade_listening_test_answers

HERE = Path(__file__).parent
LONGEST = 60

SMALL = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBERS = {word: str(number) for number, word in enumerate(SMALL)}


def plain(text):
    text = re.sub(r"(?<=\d),(?=\d)", "", str(text).lower().replace("’", "'"))
    return " ".join(NUMBERS.get(word, word) for word in re.findall(r"[a-z0-9']+", text))


def answers(question):
    raw = [*(question.get("answers") or []), *re.split(r"\s*/\s*", str(question["answer"]))]
    spelled = {plain(re.sub(r"\([^)]*\)", "", str(a))) for a in raw}
    return (spelled | {plain(re.sub(r"[()]", "", str(a))) for a in raw}) - {""}


def is_choice(question):
    letters = re.fullmatch(r"[A-Z]([,/ ]+[A-Z])*", str(question["answer"]).strip())
    return bool(question.get("options") or letters)


def locate(question, rows):
    """("单句", 行号)、("片段", 行号列表) 或 ("手动", None)。"""
    review = question.get("audio_review") or {}
    if not review.get("available"):
        return "手动", None
    start, end = review["answer_start"], review["answer_end"]
    inside = [
        i for i, r in enumerate(rows) if r["start"] >= start - 0.002 and r["end"] <= end + 0.002
    ]
    if len(inside) == 1:
        return "单句", inside[0]
    if inside and not is_choice(question):
        wanted = answers(question)
        said = [i for i in inside if any(f" {a} " in f" {plain(rows[i]['en'])} " for a in wanted)]
        if len(said) == 1:
            return "单句", said[0]
    return ("片段", inside) if inside and end - start <= LONGEST else ("手动", None)


def checked_section(doc, section, index, report, browser):
    scope = section["section"]
    name = section["audio"]
    entry = index[name]
    duration = entry["duration"]
    task = SimpleNamespace(id=1, listening_exercise_id=doc["id"])
    assert desktop_listening.TEST.fullmatch(doc["id"])
    assert name == f"{doc['id']}_s{scope}.mp3"
    scoped = {**doc, "sections": [section]}

    def project(builder):
        page = builder(scoped, "listening")
        page["material_version"] = "a" * 64
        return desktop_listening.project(page, task, scope, "a" * 64)

    safe, review = project(build_simulation_payload), project(build_review_payload)
    assert all(
        f'"{key}":' not in json.dumps(safe)
        for key in (
            "answer_clips",
            "transcript",
            "audio_review",
            "audio_timeline",
            "answer_sentences",
            "answer",
            "start",
            "end",
        )
    )
    shown = review["sections"][0]
    rows = section["transcript"]
    assert all(0 <= row["start"] < row["end"] <= duration for row in rows), name

    def score(answers):
        grade = grade_listening_test_answers(doc, answers, section_number=scope)
        return dict(results=grade["results"], answers=answers, task_id=1, test_id=doc["id"])

    def clips(submission):
        return candidates(section, shown, submission, entry["sha256"], index)

    blank = score({})
    links = clips(blank)
    for answers in [
        {r["answer_key"]: "unmatched response" for r in blank["results"]},
        {r["answer_key"]: r["answer"].split("/")[0] for r in blank["results"]},
    ]:
        assert clips(score(answers)) == links, name
    assert not candidates(section, shown, blank, "0" * 64, index)
    assert len(links) <= 10
    for group in section["groups"]:
        for q in group["questions"]:
            guide = q["audio_review"]
            if guide["available"]:
                assert 0 <= guide["answer_start"] < guide["answer_end"] <= duration, (
                    name,
                    q["number"],
                )
            state, ids = locate(q, rows)
            actual = links.get(str(q["id"]))
            if state == "手动":
                assert actual is None
                print(f"manual {name[:-4]} Q{q['number']}")
            else:
                first, last = (ids, ids) if state == "单句" else (ids[0], ids[-1])
                assert actual and actual["kind"] == ("sentence" if first == last else "passage"), (
                    name,
                    q["number"],
                )
                field = "row_index" if first == last else "start_row_index"
                assert (actual[field], actual["end_row_index"]) == (first, last)
                assert (
                    0
                    <= actual["start"]
                    <= rows[first]["start"]
                    < rows[last]["end"]
                    <= actual["end"]
                    <= duration
                )
                assert actual["end"] - actual["start"] <= LONGEST + 1e-9
            report[state, is_choice(q)] += 1
    case = dict(safe=safe, review=review, links=links, duration=duration, submission=blank)
    browser.stdin.write(json.dumps(case) + "\n")


def run(inventory):
    index = json.loads((ROOT / "data/desktop_listening_media.json").read_bytes())

    # No deployment media in Git. Use the verified digest when the web resolver
    # selects between two known versions of a recording with the same name.
    def select(override, path):
        entry = index[override["sidecar"][:-5] + ".mp3"]
        (match,) = [v for v in override["media_versions"] if v["media_sha256"] == entry["sha256"]]
        return match

    report = Counter()
    names = set()
    with (
        patch.object(question_type_review, "_override_media_version", select),
        subprocess.Popen(
            ["node", str(HERE / "receipt.cjs")], text=True, stdin=subprocess.PIPE
        ) as browser,
    ):
        papers = {audio.rsplit("_s", 1)[0] for audio in index}
        for test in sorted(papers):
            raw = (ROOT / "static/listening_tests" / (test + ".json")).read_bytes()
            doc = normalize_practice_tables(json.loads(raw))
            assert doc["id"] == test and doc["source"] == "idictation_xyy"
            aligned = question_type_review.derive_listening_payload(
                doc, static_root=ROOT / "static"
            )
            for section in aligned["sections"]:
                name = section["audio"]
                assert (
                    name not in names
                    and section["audio_timeline"]["fingerprint"] == index[name]["timeline"]
                )
                names.add(name)
                if inventory:
                    row = inventory[name]
                    assert row["paper"] == hashlib.sha256(raw).hexdigest()
                    assert all(row[key] == value for key, value in index[name].items())
                checked_section(aligned, section, index, report, browser)
        browser.stdin.close()
        assert browser.wait() == 0
    assert names == index.keys() and len(papers) == 72 and len(names) == 288
    assert sum(report.values()) == 2880
    assert sum(report["单句", c] for c in (False, True)) >= 1835
    assert sum(report["手动", c] for c in (False, True)) <= 19
    print(f"{len(papers)} papers, {len(names)} sections, {sum(report.values())} questions")
    for state in ("单句", "片段", "手动"):
        print(state, "填空", report[state, False], "选择", report[state, True])


def git_data(inventory):
    """Read the tracked JSON in memory on a sparse checkout. Do not export paper contents."""
    read_bytes, read_text = Path.read_bytes, Path.read_text

    @lru_cache(maxsize=512)
    def asset(path):
        relative = str(path.relative_to(ROOT))
        if relative == "data/desktop_listening_media.json":
            return read_bytes(path)
        if not relative.endswith(".json") or not relative.startswith(("static/listening", "data/")):
            raise ValueError("unexpected asset")
        return subprocess.check_output(["git", "show", f"HEAD:{relative}"])

    with (
        patch.object(Path, "read_bytes", lambda p: asset(p) if not p.exists() else read_bytes(p)),
        patch.object(
            Path,
            "read_text",
            lambda p, *a, **kw: asset(p).decode() if not p.exists() else read_text(p, *a, **kw),
        ),
    ):
        run(inventory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true", help="read missing JSON from local Git")
    parser.add_argument(
        "--inventory", type=Path, help="require matching read-only JSONL measurements"
    )
    args = parser.parse_args()
    evidence = None
    if args.inventory:
        evidence = {r["audio"]: r for r in map(json.loads, args.inventory.read_text().splitlines())}
        assert len(evidence) == 288
    (git_data if args.git else run)(evidence)
