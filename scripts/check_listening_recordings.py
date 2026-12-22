"""Check the recordings of the listening papers and list those which are whole.

Desktop exams and replacements accept a recording only when it is on data/listening_recordings.json,
byte for byte. Run this where the checked originals are, look at the report, then use --write and
commit the list. On the server run it without --write: it tells which files differ.

    python scripts/check_listening_recordings.py [--static DIR] [--write] [--accept NAME ...]

A recording is whole when it decodes from end to end without an error, and something besides its
sound says that nothing is missing: the last sentence of its transcript lies inside, or its header
counts no more frames than there are. --accept is for one which somebody has heard to its end,
whatever is said against it here.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.exam_sprint_intensive import _frame_header, _skip_id3  # noqa: E402

LIST = "data/listening_recordings.json"
SLACK = 1.0  # seconds: the last sentence of a transcript may end a little after the sound
PADDING = 3000  # samples: an encoder adds and counts them at the ends, a decoder leaves them out


class Doubt(ValueError):
    """Why a recording is not listed."""


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def named(static):
    """{name below static/: the end of its last sentence in seconds, or None}"""
    found = {}
    for path in sorted((static / "listening_tests").glob("*.json")):
        paper = _json(path)
        for part in (paper.get("sections") or []) if isinstance(paper, dict) else []:
            if isinstance(audio := part.get("audio"), str) and "/" not in audio:
                script = (static / "listening" / audio).with_suffix(".json")
                rows = _json(script).get("parts") or [] if script.exists() else []
                ends = [s.get("end") for row in rows for s in row.get("segments") or []]
                found["listening/" + audio] = _last(ends)
    for path in sorted((static / "listening_jijing/parts").glob("*.json")):
        part = _json(path)
        if name := (part.get("audio") or {}).get("local_path"):
            ends = [row.get("end_time") for row in part.get("content") or []]
            end = _last(ends)
            found["listening_jijing/" + name] = end and end / 1000
    return found


def _last(ends):
    return max((end for end in ends if isinstance(end, int | float)), default=None)


def _decoded(path):
    """(how long the sound lasts, decoded from end to end, the first error on the way or "")"""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as sound:
            width = sound.getnchannels() * sound.getsampwidth()
            if sound.getnframes() * width > path.stat().st_size:
                raise Doubt("文件比文件头写的短")
            return sound.getnframes() / sound.getframerate(), ""
    command = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "a:0"]
    entries = ["-show_entries", "stream=sample_rate:frame=nb_samples", "-of", "json", str(path)]
    done = subprocess.run(command + entries, capture_output=True, text=True, timeout=300)
    found = json.loads(done.stdout or "{}")
    samples = sum(frame.get("nb_samples", 0) for frame in found.get("frames") or [])
    if done.returncode or not samples:
        raise Doubt("没有可以解码的声音")
    error = next(iter(done.stderr.strip().splitlines()), "")
    return samples / int(found["streams"][0]["sample_rate"]), error[:160]


def _counted(raw):
    """The least which the frame count in the header of an MP3 stands for, in seconds, or None."""
    at = _skip_id3(raw)
    header = _frame_header(raw, at)
    if not header:
        return None
    _length, samples, rate = header
    mark = max(raw.find(b"Xing", at, at + 64), raw.find(b"Info", at, at + 64))
    if mark < 0 or not raw[mark + 7] & 1:
        return None
    return (int.from_bytes(raw[mark + 8 : mark + 12], "big") * samples - PADDING) / rate


def check(path, end, accepted=False):
    """The entry for the list. Doubt when the recording cannot be shown to be whole."""
    if not path.is_file() or not path.stat().st_size:
        raise Doubt("文件缺失")
    raw = path.read_bytes()
    try:
        seconds, error = _decoded(path)
    except (EOFError, KeyError, OSError, subprocess.SubprocessError, wave.Error) as problem:
        raise Doubt(f"不能解码（{type(problem).__name__}）") from problem
    counted = _counted(raw) if path.suffix.lower() == ".mp3" else None
    against = None
    if error:
        against = "解码出错：" + error
    elif counted and seconds < counted:
        against = f"只有 {seconds:.1f} 秒，文件头记录的是 {counted:.1f} 秒"
    elif end and seconds < end - SLACK:
        against = f"只有 {seconds:.1f} 秒，最后一句在 {end:.1f} 秒"
    elif not (end or counted):
        against = "没有原文时间轴，文件头也没有帧数"
    if against and not accepted:
        raise Doubt(against + "。听到结尾确认完整后，可以用 --accept 加入")
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "seconds": round(seconds, 3),
        "proof": "heard" if against else "transcript" if end else "header",
    }


def review(static, known, accepted=(), jobs=2):
    """({name: new entry}, {name: why not}, how many were on the list already)"""
    fresh, doubts, kept = {}, {}, 0

    def look(name, end):
        path = static / name
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if any(row["sha256"] == digest for row in known.get(name, [])):
                return name, None
        try:
            return name, check(path, end, name in accepted)
        except Doubt as doubt:
            return name, str(doubt)

    names = named(static)
    with ThreadPoolExecutor(jobs) as pool:
        for name, result in pool.map(look, names, names.values()):
            if result is None:
                kept += 1
            elif isinstance(result, str):
                doubts[name] = result
            else:
                fresh[name] = result
    return fresh, doubts, kept


def add(known, fresh):
    """Another version of a recording joins the earlier ones: servers may keep a remuxed copy."""
    merged = {name: list(rows) for name, rows in known.items()}
    for name, row in fresh.items():
        merged.setdefault(name, []).append(row)
    return {"schema_version": 1, "recordings": dict(sorted(merged.items()))}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".recordings-")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(json.dumps(content, ensure_ascii=False, indent=1) + "\n")
    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--static", type=Path, default=ROOT / "static")
    parser.add_argument("--list", type=Path, default=ROOT / LIST)
    parser.add_argument("--accept", action="append", default=[], metavar="NAME")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args(arguments)
    known = _json(options.list)["recordings"] if options.list.exists() else {}
    fresh, doubts, kept = review(options.static, known, options.accept, options.jobs)
    say = partial(print, sep="")
    for name, doubt in sorted(doubts.items()):
        say("待核  ", name, "：", doubt)
    for name in sorted(fresh):
        say("清单里没有这一版  " if name in known else "可以加入  ", name)
    say(f"清单已有 {kept}，可以加入 {len(fresh)}，待核 {len(doubts)}")
    if options.write and fresh:
        write(options.list, add(known, fresh))
        say("已写入 ", options.list)
    return 1 if doubts or (fresh and not options.write) else 0


if __name__ == "__main__":
    sys.exit(main())
