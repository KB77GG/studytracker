"""A listening paper out of four weekly parts, brought in as the weekly run does it."""

import json
import zlib
from pathlib import Path
from unittest.mock import Mock

from services.exam_sprint import state_directory
from services.exam_sprint_papers import compose_sprint_paper, save_sprint_paper
from services.exam_sprint_store import save_converted_documents
from services.ninefen_assets import cache_unit_media
from tests import test_ninefen_content as source

SMALL, LARGE = (
    b"\xff\xfb" + bytes([rate]) + bytes(size) for rate, size in ((0x50, 205), (0x90, 414))
)
SECONDS = 1152 / 44100  # of either frame, 64 and 128 kbit/s


def song(seconds, count=False, variable=False):
    """An MP3 without a sound. ``count`` notes the number of its frames at the start."""
    number = round(seconds / SECONDS)
    small = number // 2 if variable else 0
    frames = SMALL * small + LARGE * (number - small)
    if not count:
        return frames
    return LARGE[:36] + b"Xing\0\0\0\1" + number.to_bytes(4, "big") + LARGE[48:] + frames


def sentences(ends):
    """The transcript of the source: one sentence for each end, None for one without a time."""
    rows = []
    for end in ends if isinstance(ends, list) else [ends]:
        start, end = end if isinstance(end, tuple) else (0.4, end)
        times = {} if end is None else {"start_time": start, "end_time": end}
        rows.append({"text": "Synthetic audio transcript.", **times})
    return rows


def part(number, raw, end):
    """(the exam of the source, its answers): one part with ten questions."""
    exam, answers = source.paper("listening", multiple=True)
    exam["data"]["id"] = f"{number}{zlib.crc32(raw + str(end).encode())}"
    [unit] = exam["data"]["parts"]
    unit.update(partNum=f"Part {number}", total=10)
    rest = [source.question(i, "fill-in-the-blank", "103") for i in range(3, 11)]
    answers |= {question["id"]: "orchard" for question in rest}
    group = {"id": "103", "partId": unit["id"], "type": "fill-in-the-blank", "questions": rest}
    unit["groups"].append(group | {"description": "Write ONE WORD ONLY."})
    unit["articleJson"] = json.dumps({"segments": sentences(end)})
    return exam, answers


def install(root, *recordings):
    """The id of a paper whose parts have these recordings, [(bytes, end of the last sentence)].

    A list of ends stands for several sentences, a pair for the start and the end of one.
    ``root`` is the folder of the app. The state directory is the one of the environment.
    """
    state, groups, selections = Path(state_directory(root)), [], []
    for number, (raw, end) in enumerate(recordings, 1):
        exam, answers = part(number, raw, end)
        sent = Mock(return_value=(raw, "audio/mpeg"))
        manifest, _new = cache_unit_media(exam, state / "assets", state / "media", fetcher=sent)
        converted = source.convert(exam, answers, media_map=manifest["media_map"])
        [mapping] = save_converted_documents(root, converted)
        assets = [
            {k: a[k] for k in ("filename", "sha256", "byte_count")} for a in manifest["assets"]
        ]
        mapping |= {"subject": "listening", "assets": assets}
        item = {"mapping": mapping, "selection_id": mapping["target_id"]}
        item |= {"source_id": mapping["source_id"], "title": f"Synthetic part {number}"}
        groups.append({"part": number, "items": [item]})
        selections.append(mapping["target_id"])
    paper = compose_sprint_paper(root, "listening", selections, catalog={"groups": groups})
    assert paper["question_count"] == 40
    return save_sprint_paper(root, paper)
