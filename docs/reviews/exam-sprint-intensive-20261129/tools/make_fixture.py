"""Mirror the live 80 listening items into a local state dir (no production writes)."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, ".")
from services.exam_sprint_store import _json_bytes, _receipt

REAL = Path(sys.argv[1])
STATE = Path(sys.argv[2])
RANKED = json.load(open(sys.argv[3]))
REPO = Path(".")
for d in ("assets", "content/listening", "content/reading", "exams"):
    (STATE / d).mkdir(parents=True, exist_ok=True)
legacy_maps = {
    m["target_id"]: m for m in json.load(open("data/exam_sprint/mappings.json"))["mappings"]
}
seed = json.load(open("data/exam_sprint/latest.json"))
groups = {p: [] for p in range(1, 5)}
for row in RANKED:
    pid = row["url"].rsplit("/", 1)[1]
    part = json.loads((REAL / "parts" / f"{pid}.json").read_text())
    audio = (REAL / "audio" / f"{pid}.mp3").read_bytes()
    asha = hashlib.sha256(audio).hexdigest()
    if pid.startswith("ninefen_"):
        (STATE / "assets" / f"{asha}.mp3").write_bytes(audio)
        assert part["audio"]["local_path"] == f"/practice/sprint/assets/{asha}.mp3", pid
        raw = _json_bytes(part)
        doc = STATE / "content" / "listening" / f"{pid}.json"
        doc.write_bytes(raw)
        doc.with_suffix(".meta.json").write_bytes(
            _json_bytes(_receipt("listening", pid, part, raw))
        )
        source_id = part["source_id"]
        mapping = {
            "subject": "listening",
            "source_id": source_id,
            "source_title": part["source_version_title"],
            "target_id": pid,
            "target_kind": "ninefen",
            "target_sha256": hashlib.sha256(raw).hexdigest(),
            "source_content_sha256": part["source_content_sha256"],
            "source_part_id": part["source_part_id"],
            "part_number": part["part_number"],
            "relative_path": f"listening/{pid}.json",
            "assets": [{"filename": f"{asha}.mp3", "sha256": asha, "byte_count": len(audio)}],
        }
        title = part["source_version_title"]
    else:
        mapping = legacy_maps[pid]
        repo_file = REPO / "static/listening_jijing/parts" / f"{pid}.json"
        assert hashlib.sha256(repo_file.read_bytes()).hexdigest() == mapping["target_sha256"], pid
        assert json.loads(repo_file.read_text())["content"] == part["content"], pid
        target_audio = REPO / "static/listening_jijing" / part["audio"]["local_path"]
        target_audio.parent.mkdir(parents=True, exist_ok=True)
        target_audio.write_bytes(audio)
        source_id = mapping["source_id"]
        title = mapping["source_title"]
    shutil.copy(REAL / "exams" / f"{source_id}.json", STATE / "exams" / f"{source_id}.json")
    groups[row["part"]].append(
        {
            "source_id": source_id,
            "source_part_id": mapping["source_part_id"],
            "source_part_code": f"P{row['part']}",
            "source_version_title": title,
            "entry_mode": "exam",
            "source_available": True,
            "title": title,
            "title_zh": "",
            "rank": row["rank"],
            "heat_label": "近7天上报 1 次",
            "unavailable_reason": "",
            "mapping": mapping,
        }
    )
reading = [
    {
        "part": g["part"],
        "items": [{k: v for k, v in r.items() if k != "mapping"} for r in g["items"]],
    }
    for g in seed["subjects"]["reading"]
]
snapshot = {
    "schema_version": 1,
    "source": "ninefen",
    "fetched_at": "2026-11-26T12:27:01.394201+00:00",
    "source_updated_at": None,
    "subjects": {
        "reading": reading,
        "listening": [
            {"part": p, "items": sorted(groups[p], key=lambda r: r["rank"])} for p in range(1, 5)
        ],
    },
}
(STATE / "current.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
print("ok", sum(len(v) for v in groups.values()))
