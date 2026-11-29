#!/usr/bin/env python3
"""Assemble the 80-item coverage table from the cloud build and acceptance JSON.

python3 make_coverage.py <state_dir> <review_dir>
"""

import collections
import json
import sys
from pathlib import Path


def main():
    state, review = Path(sys.argv[1]), Path(sys.argv[2])
    snapshot = json.loads((state / "current.json").read_text())
    manifest = json.loads((state / "intensive" / "candidate.json").read_text())["items"]
    browser = {
        r["id"]: r
        for r in json.loads((review / "browser-duration-survey.json").read_text())["rows"]
    }
    signal = {
        r["target_id"]: r
        for r in json.loads((review / "audio-alignment-check.json").read_text())["items"]
    }
    sampled = {}
    for item in json.loads((review / "browser-playback-sampling.json").read_text())["items"]:
        sampled[item["id"]] = item["plays"]
    rows, expected = [], {}
    for group in snapshot["subjects"]["listening"]:
        for row in group["items"]:
            target = row["mapping"]["target_id"]
            entry = manifest[target]
            doc = json.loads(
                (state / "intensive" / "listening" / f"{entry['document_sha256']}.json").read_text()
            )
            reasons = collections.Counter(a["reason"] for a in doc["adjustments"])
            flags = signal[target]
            flagged = sorted(
                set(
                    flags["near_silent_windows"]
                    + flags["leading_silence_over_3s"]
                    + flags["trailing_silence_over_3s"]
                )
            )
            plays = sampled.get(target, [])
            rows.append(
                {
                    "part": group["part"],
                    "rank": row["rank"],
                    "title": row["title"],
                    "target_id": target,
                    "kind": "native" if target.startswith("ninefen_") else "legacy_mapped",
                    "timing_source": doc["timing"]["source"],
                    "sentences": doc["stats"]["sentence_count"],
                    "chinese": doc["stats"]["chinese_count"],
                    "audio_sha256": doc["audio"]["sha256"],
                    "duration_frames": doc["audio"]["duration_seconds"],
                    "duration_browser": round(browser[target]["browser"], 3),
                    "transcript_sha256": doc["transcript_sha256"],
                    "document_sha256": entry["document_sha256"],
                    "max_sentence_seconds": doc["stats"]["max_sentence_seconds"],
                    "adjustments": dict(reasons),
                    "signal_flagged_sentences": flagged,
                    "median_voiced_ratio": flags["median_voiced_ratio"],
                    "browser_sampled": [p["index"] for p in plays],
                    "browser_sample_ok": (
                        all(
                            -0.06 <= p["stop_error_vs_window"] <= 0.06 and "播放完毕" in p["status"]
                            for p in plays
                        )
                        if plays
                        else None
                    ),
                }
            )
            expected[target] = {
                k: entry[k]
                for k in ("document_sha256", "target_sha256", "audio_sha256", "transcript_sha256")
            }
    (review / "coverage-80.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    (review / "expected-documents.json").write_text(json.dumps(expected, indent=1, sort_keys=True))
    lines = [
        "| Part | # | 题目 | 类型 | 时间轴 | 句数 | 中文 | 音频SHA | 时长(帧/浏览器) | 修正 | 信号标记句 | 抽放 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        fixes = ", ".join(f"{k}×{v}" for k, v in r["adjustments"].items()) or "—"
        sample = (
            "—"
            if r["browser_sample_ok"] is None
            else (
                f"✓ {r['browser_sampled']}"
                if r["browser_sample_ok"]
                else f"✗ {r['browser_sampled']}"
            )
        )
        lines.append(
            f"| {r['part']} | {r['rank']} | {r['title']} | {'原生' if r['kind'] == 'native' else '旧映射'} | "
            f"{'官方逐句' if r['timing_source'] == 'official_sentences' else '原题逐句'} | {r['sentences']} | {r['chinese']} | "
            f"`{r['audio_sha256'][:12]}` | {r['duration_frames']}/{r['duration_browser']} | {fixes} | "
            f"{r['signal_flagged_sentences'] or '—'} | {sample} |"
        )
    (review / "coverage-80.md").write_text("\n".join(lines) + "\n")
    totals = collections.Counter(r["timing_source"] for r in rows)
    print(len(rows), dict(totals), sum(r["sentences"] for r in rows))


if __name__ == "__main__":
    main()
