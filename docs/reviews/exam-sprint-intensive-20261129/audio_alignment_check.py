#!/usr/bin/env python3
"""Signal-level sanity check of every intensive window against the real audio.

For each sentence window: share of voiced 20 ms frames, leading/trailing
silence, and whether the stop point lies in a pause. This is an objective
proxy for alignment errors; it is NOT a substitute for human listening.

  python3 audio_alignment_check.py <state_dir> <repo_legacy_root> <out.json>
(needs ffmpeg and numpy; reads only local files)
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

RATE = 16000
FRAME = RATE // 50  # 20 ms


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-f",
            "s16le",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    frames = samples[: len(samples) // FRAME * FRAME].reshape(-1, FRAME)
    rms = np.sqrt((frames**2).mean(axis=1)) + 1e-6
    return 20 * np.log10(rms / np.percentile(rms, 95))


def frame(t):
    return int(round(t * 50))


def window_metrics(db, start, end, next_start):
    inside = db[frame(start) : max(frame(start) + 1, frame(end))]
    voiced = inside > -30
    first = int(np.argmax(voiced)) if voiced.any() else len(inside)
    last = len(inside) - int(np.argmax(voiced[::-1])) if voiced.any() else 0
    tail = db[frame(end) : frame(end) + 5]  # 100 ms after the stop point
    return {
        "voiced_ratio": round(float(voiced.mean()) if len(inside) else 0.0, 3),
        "leading_silence": round(first / 50, 2),
        "trailing_silence": round((len(inside) - last) / 50, 2),
        "stop_in_pause": bool(len(tail) and float(np.median(tail)) < -30),
        "gap_to_next": None if next_start is None else round(next_start - end, 2),
    }


def main():
    state, legacy_root, output = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    manifest = json.loads((state / "intensive" / "candidate.json").read_text())
    items = []
    for target_id, entry in sorted(manifest["items"].items()):
        doc = json.loads(
            (state / "intensive" / "listening" / f"{entry['document_sha256']}.json").read_text()
        )
        path = doc["audio"]["path"]
        audio = (
            state / "assets" / path.rsplit("/", 1)[1]
            if path.startswith("/practice/")
            else legacy_root / path
        )
        db = decode(audio)
        rows = doc["sentences"]
        metrics = [
            window_metrics(
                db, r["start"], r["end"], rows[i + 1]["start"] if i + 1 < len(rows) else None
            )
            for i, r in enumerate(rows)
        ]
        silent = [i for i, m in enumerate(metrics) if m["voiced_ratio"] < 0.2]
        long_lead = [i for i, m in enumerate(metrics) if m["leading_silence"] > 3]
        long_tail = [i for i, m in enumerate(metrics) if m["trailing_silence"] > 3]
        gapped = [m for m in metrics if m["gap_to_next"] is not None and m["gap_to_next"] >= 0.15]
        items.append(
            {
                "target_id": target_id,
                "timing_source": doc["timing"]["source"],
                "sentences": len(rows),
                "adjustments": len(doc["adjustments"]),
                "median_voiced_ratio": round(
                    float(np.median([m["voiced_ratio"] for m in metrics])), 3
                ),
                "near_silent_windows": silent,
                "leading_silence_over_3s": long_lead,
                "trailing_silence_over_3s": long_tail,
                "stops_in_pause_where_gap": (
                    round(sum(m["stop_in_pause"] for m in gapped) / len(gapped), 3)
                    if gapped
                    else None
                ),
            }
        )
        print(
            target_id,
            items[-1]["median_voiced_ratio"],
            silent,
            long_lead,
            long_tail,
            items[-1]["stops_in_pause_where_gap"],
        )
    flagged = [
        i
        for i in items
        if i["near_silent_windows"] or i["leading_silence_over_3s"] or i["trailing_silence_over_3s"]
    ]
    summary = {
        "items": len(items),
        "sentences": sum(i["sentences"] for i in items),
        "items_with_flags": len(flagged),
        "near_silent_windows": sum(len(i["near_silent_windows"]) for i in items),
        "windows_with_leading_silence_over_3s": sum(
            len(i["leading_silence_over_3s"]) for i in items
        ),
        "windows_with_trailing_silence_over_3s": sum(
            len(i["trailing_silence_over_3s"]) for i in items
        ),
    }
    output.write_text(
        json.dumps({"summary": summary, "items": items}, ensure_ascii=False, indent=1)
    )
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
