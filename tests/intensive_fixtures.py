"""Synthetic, offline fixtures for sentence-level intensive listening tests."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

from services.exam_sprint import content_digest
from services.exam_sprint_store import save_converted_documents
from tests.test_ninefen_content import AUDIO, IMAGE, convert, paper

# One MPEG-1 Layer III frame: 128 kbps, 44.1 kHz, no padding -> 417 bytes, 1152 samples.
FRAME = bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(413)
FRAME_SECONDS = 1152 / 44100


def synthetic_mp3(seconds: float, *, salt: bytes = b"") -> bytes:
    frames = max(20, round(seconds / FRAME_SECONDS))
    return b"ID3\x03\x00\x00\x00\x00\x00\x0a" + salt.ljust(10, b"\0")[:10] + FRAME * frames


def mp3_seconds(raw: bytes) -> float:
    return round((len(raw) - 20) // len(FRAME) * FRAME_SECONDS, 3)


SENTENCES = [
    ("Good morning, everyone.", 0.4, 1.6),
    ("Today we visit the old harbour.", 1.9, 3.8),
    ("Please keep your tickets.", 4.1, 5.5),
]


def official_segments(sentences=SENTENCES, *, stretched_first=False):
    rows, words = [], []
    for index, (text, start, end) in enumerate(sentences):
        rows.append({"sentence_index": index, "text": text, "start_time": start, "end_time": end})
        tokens = text.split(" ")
        step = (end - start) / len(tokens)
        for position, token in enumerate(tokens):
            word_start = start + position * step
            words.append(
                {
                    "text": token,
                    "start_time": round(word_start, 3),
                    "end_time": round(word_start + step, 3),
                    "sentence_index": index,
                }
            )
            words.append({"text": " ", "start_time": 0, "end_time": 0, "sentence_index": index})
    if stretched_first:
        words[0]["start_time"] = rows[0]["start_time"]
        words[0]["end_time"] = rows[0]["start_time"] + 5.0
    return [
        {
            "text": " ".join(text for text, _s, _e in sentences) + " ",
            "start_time": sentences[0][1],
            "end_time": sentences[-1][2],
            "sentences": rows,
            "words": words,
        }
    ]


def listening_exam(sentences=SENTENCES, **kwargs):
    raw, answers = paper("listening")
    part = raw["data"]["parts"][0]
    part["articleJson"] = json.dumps({"segments": official_segments(sentences, **kwargs)})
    return raw, answers


class IntensiveState:
    """A runtime-like state tree: imported ninefen part + reviewed legacy part."""

    def __init__(self, root: Path, *, audio_seconds=7.0, sentences=SENTENCES, legacy_rows=None):
        self.root = Path(root)
        self.state = self.root / "state"
        self.legacy_root = self.root / "static" / "listening_jijing"
        self.env = patch.dict(os.environ, {"EXAM_SPRINT_STATE_DIR": str(self.state)})
        self.env.start()
        self.audio = synthetic_mp3(audio_seconds)
        self.audio_sha = hashlib.sha256(self.audio).hexdigest()
        (self.state / "assets").mkdir(parents=True)
        (self.state / "assets" / f"{self.audio_sha}.mp3").write_bytes(self.audio)
        self.exam, answers = listening_exam(sentences)
        self.digest = content_digest(self.exam)
        media = {
            AUDIO: f"/practice/sprint/assets/{self.audio_sha}.mp3",
            IMAGE: f"/practice/sprint/assets/{'a' * 64}.png",
        }
        mapping = save_converted_documents(self.root, convert(self.exam, answers, media_map=media))[
            0
        ]
        self.ninefen = {
            "target_id": mapping["target_id"],
            "target_kind": "ninefen",
            "target_sha256": mapping["target_sha256"],
            "source_id": self.exam["data"]["id"],
            "source_part_id": mapping["source_part_id"],
            "source_content_sha256": self.digest,
        }
        self.mapping = {**mapping, "subject": "listening"}
        (self.state / "exams").mkdir()
        (self.state / "exams" / f"{self.exam['data']['id']}.json").write_text(json.dumps(self.exam))
        self.legacy_audio = synthetic_mp3(9.0, salt=b"legacy")
        self.legacy_rows = legacy_rows or [
            {
                "order": 0,
                "en_text": "Welcome to the museum.",
                "cn_text": "欢迎来到博物馆。",
                "start_time": 0,
                "end_time": 500,
            },
            {
                "order": 1,
                "en_text": "It opens at nine.",
                "cn_text": "",
                "start_time": 500,
                "end_time": 1000,
            },
            {
                "order": 2,
                "en_text": "Tickets cost ten pounds.",
                "cn_text": "门票十英镑。",
                "start_time": 1000,
                "end_time": 1500,
            },
            {
                "order": 3,
                "en_text": "Enjoy your visit.",
                "cn_text": "",
                "start_time": 1500,
                "end_time": 8000,
            },
        ]
        self.write_legacy()

    def write_legacy(self, *, rows=None, audio=None):
        part = {
            "id": "legacy_demo_p1",
            "paper_id": "1",
            "audio": {"local_path": "audio/legacy_demo_p1.mp3"},
            "content": copy.deepcopy(rows or self.legacy_rows),
            "groups": [],
        }
        (self.legacy_root / "parts").mkdir(parents=True, exist_ok=True)
        (self.legacy_root / "audio").mkdir(parents=True, exist_ok=True)
        raw = json.dumps(part, ensure_ascii=False).encode()
        (self.legacy_root / "parts" / "legacy_demo_p1.json").write_bytes(raw)
        (self.legacy_root / "audio" / "legacy_demo_p1.mp3").write_bytes(audio or self.legacy_audio)
        self.legacy = {
            "target_id": "legacy_demo_p1",
            "target_kind": "legacy",
            "target_sha256": hashlib.sha256(raw).hexdigest(),
            "source_id": "2017124496722989058",
            "source_part_id": "2019197669962518529",
            "source_content_sha256": "0" * 64,
        }
        return part

    def snapshot(self, *, include_legacy=True):
        def row(rank, target, kind):
            mapping = {
                "subject": "listening",
                "source_id": target["source_id"],
                "source_part_id": target["source_part_id"],
                "source_content_sha256": target["source_content_sha256"],
                "target_id": target["target_id"],
                "target_sha256": target["target_sha256"],
            }
            if kind == "ninefen":
                mapping["target_kind"] = "ninefen"
            return {
                "source_id": f"{rank}{target['source_id']}"[:24],
                "title": f"Item {rank}",
                "rank": rank,
                "source_available": True,
                "entry_mode": "exam",
                "unavailable_reason": "",
                "mapping": mapping,
            }

        rows = [row(1, self.ninefen, "ninefen")]
        if include_legacy:
            rows.append(row(2, self.legacy, "legacy"))
        return {
            "fetched_at": "2026-11-26T12:27:01+00:00",
            "subjects": {
                "listening": [{"part": 1, "items": rows}]
                + [{"part": p, "items": []} for p in (2, 3, 4)]
            },
        }

    def close(self):
        self.env.stop()
