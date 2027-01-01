"""Validate an assigned section before deriving a desktop-only media reference."""

import json
import re
from pathlib import Path

from flask import current_app

TEST = re.compile(r"ielts[1-9][0-9]?_test[1-4]|(?P<extra>ielts12_test[5-8])")
AUDIO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:mp3|wav|m4a|ogg)")


def section_number(task):
    # task_scope deliberately coerces legacy values on the web. Do not accept
    # booleans, fractional numbers, duplicate fields or numeric strings here.
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError
        return obj

    try:
        fields = json.loads(task.question_ids or "{}", object_pairs_hook=unique)
    except (ValueError, TypeError):
        return None
    value = fields.get("listening_section_number") if isinstance(fields, dict) else None
    if type(value) is int and 1 <= value <= 4:
        return value
    return None


def scope(task):
    if (
        task
        and task.listening_resource_type == "cambridge_test"
        and TEST.fullmatch(task.listening_exercise_id or "")
        and task.grading_mode in {"image", "listening_test"}
        and not task.reading_test_id
        and not task.reading_passage_number
        and not task.material_id
    ):
        return section_number(task)
    return None


def audio_path(section):
    name = section.get("audio")
    if not isinstance(name, str) or not AUDIO.fullmatch(name):
        return None
    path = Path(current_app.static_folder) / "listening" / name
    if path.resolve() == path and path.is_file() and path.stat().st_size:
        return path
    return None


def project(data, task, number, version):
    """Rewrite only the outgoing copy, after computing the ordinary paper version."""
    for key in data.keys() - {"id", "title", "source", "sections", "material_version"}:
        data.pop(key)
    (section,) = data["sections"]
    section["audio"] = (
        f"/practice/desktop/listening/{task.id}/{task.listening_exercise_id}/{number}/audio/{version}"
    )

    # No timeline, arbitrary paper assets, or absolute web links in either view.
    def clean(value):
        if isinstance(value, dict):
            for key in list(value):
                if key in {
                    "answer_sentences",
                    "answer_clips",
                    "audio_timeline",
                    "audio_review",
                    "practice_audio",
                    "start",
                    "end",
                    "img_local",
                    "img_url",
                    "image_url",
                    "image_src",
                    "url",
                }:
                    value.pop(key)
                else:
                    clean(value[key])
        elif isinstance(value, list):
            for child in value:
                clean(child)

    clean(data)
    return data
