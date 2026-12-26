"""Check the recordings of the listening papers and list those which are whole.

Desktop exams and replacements accept a recording only when it is on data/listening_recordings.json,
byte for byte. Run this where the checked originals are, look at the report, then use --write and
commit the list. On the server run it without --write: it tells which files differ.

    python scripts/check_listening_recordings.py [--static DIR] [--state DIR] [--write]
                                                 [--accept NAME ...]

A recording is whole when it decodes from end to end without an error, and something besides its
sound says that nothing is missing: the last sentence of its transcript has a time, which lies
inside, or its header counts no more frames than there are. --accept is for one which somebody has
heard to its end, whatever is said against it here.

A list made by earlier rules is no use to the exams. The script checks its recordings again and
keeps what somebody has heard.

--state is the folder with the weekly parts. The exams check these themselves, by the same rules,
so they are not listed. The report tells which of them no exam will take. Only what somebody has
heard and names with --accept is added to the list.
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

from services import recording_proof as proof  # noqa: E402
from services.exam_sprint_intensive import mp3_measure  # noqa: E402

LIST = "data/listening_recordings.json"
WEEKLY = "/practice/sprint/assets/"
HEAR = "。听到结尾确认完整后，可以用 --accept 加入"


class Doubt(ValueError):
    """Why a recording is not listed."""


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def named(static):
    """{name below static/: what its transcript tells}"""
    found = {}
    for path in sorted((static / "listening_tests").glob("*.json")):
        paper = _json(path)
        for part in (paper.get("sections") or []) if isinstance(paper, dict) else []:
            if isinstance(audio := part.get("audio"), str) and "/" not in audio:
                script = (static / "listening" / audio).with_suffix(".json")
                rows = _json(script).get("parts") or [] if script.exists() else []
                spoken = [s for row in rows for s in row.get("segments") or []]
                found["listening/" + audio] = proof.transcript(spoken, "start", "end", 1)
    for path in sorted((static / "listening_jijing/parts").glob("*.json")):
        part = _json(path)
        if name := (part.get("audio") or {}).get("local_path"):
            found["listening_jijing/" + name] = _spoken(part)
    return found


def _spoken(part):
    return proof.transcript(part.get("content") or [])


def weekly(state):
    """The same for the weekly parts, {name below state/: …}"""
    found = {}
    for path in sorted((state / "content/listening").glob("*_p[1-4].json")):
        part = _json(path)
        name = str((part.get("audio") or {}).get("local_path") or "")
        if name.startswith(WEEKLY):
            found.setdefault("assets/" + name.removeprefix(WEEKLY), []).append(_spoken(part))
    return {name: proof.together(told) for name, told in found.items()}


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


def check(path, told, accepted=False):
    """The entry for the list. Doubt when the recording cannot be shown to be whole."""
    if not path.is_file() or not path.stat().st_size:
        raise Doubt("文件缺失")
    raw = path.read_bytes()
    try:
        seconds, error = _decoded(path)
    except (EOFError, KeyError, OSError, subprocess.SubprocessError, wave.Error) as problem:
        raise Doubt(f"不能解码（{type(problem).__name__}）") from problem
    counted = proof.counted(raw) if path.suffix.lower() == ".mp3" else None
    against = "解码出错：" + error if error else proof.against(seconds, counted, told)
    if against and not accepted:
        raise Doubt(against + HEAR)
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "seconds": round(seconds, 3),
        "proof": "heard" if against else "transcript" if told.whole else "header",
    }


def check_weekly(path, told, accepted=False):
    """The entry for one which an exam would refuse. None for one which it takes."""
    if not path.is_file():
        raise Doubt("文件缺失")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != path.stem:
        raise Doubt("导入以后变了，请重新下载")
    try:
        seconds, lost = mp3_measure(raw)
    except ValueError as problem:
        raise Doubt("没有可以播放的声音") from problem
    against = proof.against(seconds, proof.counted(raw), told, lost)
    if against and not accepted:
        raise Doubt(against + HEAR)
    return check(path, told, accepted) if against else None


def review(places, known, accepted=(), jobs=2):
    """({name: new entry}, {name: why not}, how many need none), for {name: (path, told, check)}"""
    fresh, doubts, kept = {}, {}, 0

    def look(name, place):
        path, told, verdict = place
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if any(row["sha256"] == digest for row in known.get(name, [])):
                return name, None
        try:
            return name, verdict(path, told, name in accepted)
        except Doubt as doubt:
            return name, str(doubt)

    with ThreadPoolExecutor(jobs) as pool:
        for name, result in pool.map(look, places, places.values()):
            if result is None:
                kept += 1
            elif isinstance(result, str):
                doubts[name] = result
            else:
                fresh[name] = result
    return fresh, doubts, kept


def listed(path):
    """(the entries of the list, whether earlier rules made it). Of those only the heard ones."""
    content = _json(path) if path.exists() else {"recordings": {}}
    known, earlier = content["recordings"], content.get("schema_version") != proof.LIST_VERSION
    if earlier:
        known = {
            name: [r for r in rows if r.get("proof") == "heard"] for name, rows in known.items()
        }
    return {name: rows for name, rows in known.items() if rows}, earlier and path.exists()


def add(known, fresh):
    """Another version of a recording joins the earlier ones: servers may keep a remuxed copy."""
    merged = {name: list(rows) for name, rows in known.items()}
    for name, row in fresh.items():
        merged.setdefault(name, []).append(row)
    return {"schema_version": proof.LIST_VERSION, "recordings": dict(sorted(merged.items()))}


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
    parser.add_argument("--state", type=Path)
    parser.add_argument("--list", type=Path, default=ROOT / LIST)
    parser.add_argument("--accept", action="append", default=[], metavar="NAME")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args(arguments)
    known, earlier = listed(options.list)
    places = {k: (options.static / k, told, check) for k, told in named(options.static).items()}
    if state := options.state:
        places |= {k: (state / k, told, check_weekly) for k, told in weekly(state).items()}
    fresh, doubts, kept = review(places, known, options.accept, options.jobs)
    say = partial(print, sep="")
    if earlier:
        say("清单是按以前的规则生成的，考试不会采用。已全部重新检查，只保留有人听过的")
    for name, doubt in sorted(doubts.items()):
        say("待核  ", name, "：", doubt)
    for name in sorted(fresh):
        say("清单里没有这一版  " if name in known else "可以加入  ", name)
    say(f"清单已有或不用加入 {kept}，可以加入 {len(fresh)}，待核 {len(doubts)}")
    if options.write and (fresh or earlier):
        write(options.list, add(known, fresh))
        say("已写入 ", options.list)
    return 1 if doubts or ((fresh or earlier) and not options.write) else 0


if __name__ == "__main__":
    sys.exit(main())
