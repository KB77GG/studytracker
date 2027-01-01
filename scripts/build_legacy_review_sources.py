"""Rebuild only the local, pre-upgrade source index, including in sparse checkouts.

Run from the repository root with the project's Python, e.g.
python -IB scripts/build_legacy_review_sources.py | cmp - services/practice_legacy_sources.json

Each position is [UTC lower bound, SHA-256]. Index zero binds the full paper or
single listening part. Later positions each bind a single numbered unit.
"""

import copy
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from practice_tables import normalize_practice_tables  # noqa: E402
from services.practice_legacy_sources import fingerprint  # noqa: E402

BASE = "a02c31f420090e35a8d5eb77c3bed9b00985f789"
SOURCES = {
    "static/listening_tests": ("listening", r"(?:ielts|jfdr)\d+_test\d+"),
    "static/reading_tests": ("reading", r"ielts\d+_test\d+_reading"),
    "static/reading_jijing": ("reading", r"reading_jijing_\d+_test_\d+"),
    "static/listening_jijing/parts": (
        "listening_jijing",
        r"(?:jijing_\d+_test_\d+_part_\d+_\d+|xiahuar_\d+_p\d+)",
    ),
}

# An introduction has no previous edition to confuse with a saved result.
# A later edit needs a known rollout, not the Git author's timestamp.
# 4ee4eefb:docs/WORKLOG.md confirms d890cfa4 live by 17:36:05 Beijing.
# a02c31f4:docs/CODEX_HANDOFF.md confirms 0f51632c live at 19:16:57.
# 717485f9:docs/CODEX_HANDOFF.md confirms f1160de9 in the 10:05 minute.
JULY = "2026-07-24T09:36:05"
REVISIONS = {
    "abcaa5b6": JULY,
    "bbce03e8": JULY,
    "5099ac41": "2026-11-07T11:16:57",
    "d109c907": "2026-12-26T02:06:00",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def identify(path):
    folder, _, name = path.rpartition("/")
    if folder in SOURCES and name.endswith(".json"):
        kind, pattern = SOURCES[folder]
        if re.fullmatch(pattern, name[:-5]):
            return kind, name[:-5]
    return None


def digests(kind, test_id, payload):
    if kind == "listening_jijing":
        return [fingerprint(kind, test_id, 0, payload)]
    document = normalize_practice_tables(payload)
    units = document["sections" if kind == "listening" else "passages"]
    return [fingerprint(kind, test_id, n, document) for n in range(len(units) + 1)]


def question_paper(payload):
    """Compare editions for dating only. At runtime even these fields are pinned.

    These reviewed metadata edits affect explanations and locators. Keep all
    instructions, question wording, options, answers, diagrams and passages,
    including any timing or translation inside the original transcript.
    """
    document = copy.deepcopy(payload)
    for unit in document.get("sections") or document.get("passages") or []:
        for group in unit["groups"]:
            for question in group["questions"]:
                for key in ("analysis", "central_sentences", "locating_words", "start", "end"):
                    question.pop(key, None)
                reference = question.get("answer_sentences")
                if isinstance(reference, dict):
                    for key in ("start_time", "end_time", "lyc_index"):
                        reference.pop(key, None)
    return document


def build():
    history = git("log", "--first-parent", "--reverse", "--format=%H %ct", BASE, "--", *SOURCES)
    index = {kind: {} for kind, _ in SOURCES.values()}
    papers = {}
    for line in history.decode().splitlines():
        commit, timestamp = line.split()
        introduced = datetime(1970, 1, 1) + timedelta(seconds=int(timestamp))
        changed = git("diff", "--name-only", commit + "^", commit, "--", *SOURCES)
        for path in changed.decode().splitlines():
            identity = identify(path)
            if not identity:
                continue
            kind, test_id = identity
            raw = json.loads(git("cat-file", "blob", f"{commit}:{path}"))
            previous = index[kind].get(test_id)
            prompts = digests(kind, test_id, question_paper(raw))
            entries = []
            for scope, digest in enumerate(digests(kind, test_id, raw)):
                since = introduced.isoformat()
                # 73d0d6ee completed the initial import, before submission support
                # was first added in 7b5e3c3b. No saved earlier grades exist.
                if previous and not commit.startswith("73d0d6ee"):
                    since = (
                        previous[scope][0]
                        if prompts[scope] == papers[path][scope]
                        else REVISIONS[commit[:8]]
                    )
                entries.append([since, digest])
            papers[path] = prompts
            index[kind][test_id] = entries
    if {k: len(v) for k, v in index.items()} != {
        "listening": 84,
        "reading": 129,
        "listening_jijing": 345,
    }:
        raise ValueError("incomplete legacy source history")
    return index


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True, indent=2))
