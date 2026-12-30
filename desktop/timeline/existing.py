"""Run selected source definitions on invented inputs. No application imports."""

import ast
import copy
import hashlib
import io
import json
import math
import os
import re
import stat
import subprocess
import sys
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
WEB = "2263d2c6f4c7e9084d7442440e4c76d4b5a8a434"


def website(file):
    return subprocess.check_output(["git", "-C", os.environ["H"], "show", f"{WEB}:{file}"])


class MemoryPath(type(Path())):
    """Synthetic JSON documents and opaque media markers live only in memory."""

    files = {}

    def open(self, mode="r", **kwargs):
        if mode not in ("r", "rb"):
            raise AssertionError("read only")
        if str(self) not in self.files:
            raise FileNotFoundError(2, "synthetic path absent")
        value = self.files[str(self)]
        return io.BytesIO(value) if mode == "rb" else io.StringIO(value.decode())

    def stat(self, **kwargs):
        with self.open("rb") as stream:
            raw = stream.read()
        return SimpleNamespace(st_mode=stat.S_IFREG, st_size=len(raw), st_mtime_ns=1)

    def resolve(self, **kwargs):
        return self


def selected(file, names, *, web=False, same=False, **dependencies):
    """Execute only named definitions/constants, never module initialization."""
    source = website(file) if web else (ROOT / file).read_bytes()
    if same and source != website(file):
        raise AssertionError(f"Re-audit different website and desk files: {file}")
    wanted = set(names.split())
    tree = ast.parse(source, filename=file)
    keep = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            name = node.name
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        if name in wanted:
            keep.append(node)
            wanted.remove(name)
    if wanted:
        raise AssertionError((file, wanted))
    tree.body = keep
    namespace = dict(
        copy=copy,
        deepcopy=copy.deepcopy,
        Any=Any,
        hashlib=hashlib,
        json=json,
        math=math,
        re=re,
        unicodedata=unicodedata,
        SequenceMatcher=SequenceMatcher,
        lru_cache=lru_cache,
        Path=MemoryPath,
        **dependencies,
    )
    exec(compile(tree, file, "exec"), namespace)
    return SimpleNamespace(**namespace)


timeline = selected(
    "services/question_type_review.py",
    """
    AUDIO_GUIDANCE_VERSION QUESTION_CONTEXT_BEFORE_SECONDS QUESTION_CONTEXT_AFTER_SECONDS
    GROUP_CONTEXT_BEFORE_SECONDS GROUP_CONTEXT_AFTER_SECONDS _SPEAKER_PREFIX_RE
    _FROZEN_EVIDENCE_MIN_COVERAGE _finite_number _safe_asset_name _load_json
    _versioned_file_sha256 _timeline_overrides _override_media_version _segments
    _normalized_text _normalized_spoken_text _word_tokens _matching_frozen_positions
    _frozen_coverage _covering_segment_indexes _candidate_order _closest_candidate
    _frozen_segment_map _valid_range _segment_source_range _segment_target_range
    _timeline_contract _question_audio_review _group_practice_audio derive_listening_payload
    """,
    same=True,
)
builder = selected(
    "scripts/build_listening_test_practice.py",
    """
    ms_to_seconds analysis_text audio_location default_start_time parse_location_sentence
    location_span_from_content analyze_location_question_ids build_question
    """,
    web=True,
)
mock_evidence = selected(
    "services/mock_exam_review.py", "_listening_evidence", web=True
)._listening_evidence
redact = selected("services/question_type_practice.py", "_redact_payload", web=True)._redact_payload
lcs = selected("scripts/lcs_align.py", "_norm _lcs_match align_sentences", web=True)
payloads = selected(
    "services/ielts_exam_payload.py",
    """
    _FORBIDDEN_KEYS _option_key _option_text _answer_letters _judgment_value
    _annotate_group _strip_forbidden build_review_payload build_simulation_payload
    """,
    same=True,
)
desk = selected("services/desktop_listening.py", "TEST AUDIO section_number scope project")
keys = selected(
    "api/desktop_listening.py", "_keys", build_simulation_payload=payloads.build_simulation_payload
)._keys
valid_body = selected(
    "services/desktop_paper.py",
    "ROUND SUBMIT_FIELDS _valid_body",
    access=SimpleNamespace(owner_key=lambda: "synthetic"),
)._valid_body
versions = selected(
    "services/practice_versions.py",
    "_audio_digest _audio_id version prepared",
    current_app=SimpleNamespace(
        static_folder="mem",
        extensions={"practice_loaders": {"audio": timeline.derive_listening_payload}},
    ),
)
materials = selected(
    "services/practice_materials.py",
    "paper",
    staff=lambda: False,
    room_active=lambda: False,
    _attach_waveform=lambda section: None,
)
grading = """
    normalize_answer clean_answer split_alternatives split_letters is_letter_answer
    _option_key _option_states _status _status_label _result_feedback _grade_selection
    grade_answer _group_options _group_questions _is_combined_multi _listening_units
    _answer_for_unit _public_result _grade_units
    """
scorers = [
    selected("services/ielts_practice_scoring.py", grading, web=True),
    selected("services/ielts_practice_scoring.py", grading + " is_blank_answer"),
]


def paper(data, task, scope, version, *, review=False):
    # The actual paper() has function-local imports. Supply only the selected objects.
    with patch.dict(
        sys.modules,
        {"services.ielts_exam_payload": payloads, "services.practice_versions": versions},
    ):
        result = materials.paper(data, "listening", scope=scope, review=review)
    return desk.project(result, task, scope, version)
