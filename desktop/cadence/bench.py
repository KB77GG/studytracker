"""D5.23. Run independently against D5.22 or this tree, using synthetic inputs only."""

import base64
import hashlib
import json
import os
import re
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
TREE = Path(os.environ["TREE"]).resolve(strict=True)
sys.path.insert(0, str(TREE / "desktop/vbr"))
import lab

from services import desktop_listening, desktop_mp3
from services.ielts_exam_payload import build_review_payload

run = os.environ.get("CADENCE_RUN", "cadence-fixtures")
assert re.fullmatch(r"[a-zA-Z0-9_-]+", run)
FIX = lab.WORK / run
assert FIX.resolve() == FIX


def prepare():
    FIX.mkdir()
    lab.synthetic(FIX)
    raw = lab.ffmpeg(
        FIX,
        "-protocol_whitelist",
        "file",
        "-i",
        str(FIX / "tracks/seek.mp3"),
        "-c:a",
        "copy",
        "-map",
        "0:a:0",
        "-f",
        "data",
        "pipe:1",
    )
    pos = 0
    for _ in range(24700):
        pos += desktop_mp3._frame(raw, pos, len(raw)).size
    # Untagged VBR: three 592.8s prefixes then the complete marker track.
    with (FIX / "long.mp3").open("xb") as dest:
        for _ in range(3):
            dest.write(raw[:pos])
        dest.write(raw)
    sample = lab.noise(FIX, 44100, 44100 * 6 + 197, "sample.mp3", channels=2, xing=False)
    data = sample.read_bytes()
    start, end = desktop_mp3._bounds(data)
    pos, count = start, 0
    while pos < end:
        pos += desktop_mp3._frame(data, pos, end).size
        count += 1
    copies = min(99_900 // count, desktop_mp3.MAX_BYTES // (end - start))
    with (FIX / "memory.mp3").open("xb") as dest:
        for _ in range(copies):
            dest.write(data[start:end])
    print("memory frames", copies * count)
    for file in (FIX / "memory.mp3", FIX / "long.mp3", FIX / "tracks/seek.mp3"):
        with file.open("rb") as src:
            print(file.name, file.stat().st_size, hashlib.file_digest(src, "sha256").hexdigest())


def install(desk, file):
    desk.section["audio"] = file.name
    with file.open("rb") as src, (desk.audio / file.name).open("xb") as dest:
        shutil.copyfileobj(src, dest, 131072)
    with desk.get(lab.PAGE) as page:
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        version = re.search(r'"material_version":\s*"([a-f0-9]{64})"', html)[1]
        return html, version, page.headers["Content-Security-Policy"]


def memory(folder):
    desk = lab.Desk(folder)
    begin = time.perf_counter

    def rss():
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1 << 20), 2)

    before, start = rss(), begin()
    _, version, _ = install(desk, FIX / "memory.mp3")
    print(TREE.name, "baseline MiB", before, "page ms", round(1000 * (begin() - start), 2))
    url = lab.PAGE + "/audio/" + version
    for mode, span, count in [("HEAD", "", 1), ("GET", "bytes=-4096", 5), ("GET", "", 2)]:
        times = []
        for _ in range(count):
            checksum, size = hashlib.sha256(), 0
            start = begin()
            with desk.get(url, {"Range": span} if span else {}, method=mode) as r:
                assert r.status_code == (206 if span else 200)
                assert r.headers["X-StudyTracker-Audio"] == "indexed-mp4"
                for chunk in r.response:
                    size += len(chunk)
                    checksum.update(chunk)
                assert size == (0 if mode == "HEAD" else int(r.headers["Content-Length"]))
            times.append(round(1000 * (begin() - start), 2))
        print(mode, span, "bytes", size, checksum.hexdigest(), "ms", times, "peak MiB", rss())


def receipt(desk, version):
    test = {**desk.paper, "sections": [desk.section]}
    task = SimpleNamespace(id=8, listening_exercise_id=test["id"])
    review = desktop_listening.project(build_review_payload(test, "listening"), task, 2, version)
    row = dict(id="q12", value="pier", answer="harbour", status="incorrect", marks=1, awarded=0)
    return dict(
        ok=True,
        received=True,
        synced=True,
        attempt_id=27,
        material_version=version,
        review=review,
        submission=dict(
            task_id=8,
            answers={"q12": "pier"},
            results=[row],
            correct_count=0,
            total_count=4,
            attempt_count=1,
        ),
    )


def job(folder, file):
    desk = lab.Desk(folder)
    html, version, csp = install(desk, file)
    versions = [version]
    if "desktop_listening_cadence.js" in html:
        versions = desktop_mp3_versions(version)
    media = {}
    for v in versions:
        url = lab.PAGE + "/audio/" + v
        with desk.get(url, {"Range": "bytes=0-"}) as r:
            assert r.status_code == 206 and r.headers["X-StudyTracker-Audio"] == "indexed-mp4"
            assert r.cache_control.private and r.cache_control.no_store
            with (folder / v).open("xb") as dest:
                dest.writelines(r.response)
            media[url] = dict(
                file=v,
                headers={
                    k: v
                    for k, v in r.headers
                    if k.lower()
                    in {
                        "content-type",
                        "accept-ranges",
                        "cache-control",
                        "etag",
                        "x-studytracker-desktop",
                        "x-content-type-options",
                        "x-studytracker-audio",
                    }
                },
            )
    return dict(
        html=html,
        csp=csp,
        media=media,
        page=lab.PAGE,
        tree=str(TREE),
        receipt=receipt(desk, version),
        fast=len(versions) > 1,
    )


def desktop_mp3_versions(version):
    return [version] + [
        hashlib.sha256(f"desktop-preroll-v1:{i}:{version}".encode()).hexdigest() for i in (1, 2)
    ]


def browser(folder, task):
    env = dict(
        lab.environment(folder), CHROME=os.environ["CHROME"], NODE_PATH=os.environ["NODE_PATH"]
    )
    return json.loads(
        subprocess.run(
            [shutil.which("node"), HERE / "driver.cjs"],
            input=json.dumps(task),
            text=True,
            stdout=subprocess.PIPE,
            cwd=folder,
            env=env,
            check=True,
            timeout=100,
        ).stdout
    )


def playback(folder, long):
    test = job(folder, FIX / ("long.mp3" if long else "tracks/seek.mp3"))
    data = browser(folder, dict(test, target=2378.5 if long else 600.1))
    print(TREE.name, json.dumps(data), flush=True)
    for name in ("jumps", "cycles", "silence"):
        print(name, "median ms", round(statistics.median(data[name]), 2))
    assert len(data["cycles"]) >= 3 and len(data["silence"]) >= 3
    assert all(abs(hz - 1723) < 20 for hz in data["hz"])
    if test["fast"]:
        assert statistics.median(data["jumps"]) < 120
        assert statistics.median(data["cycles"]) < 120
        assert statistics.median(data["silence"]) < 150


def tail(row, reference, rate):
    """Additional 52s fixtures, including a known above-threshold D5.22 residual."""
    import numpy as np

    assert row["ended"] and abs(row["clock"] - row["duration"]) < 0.003
    assert abs(row["duration"] - len(reference) / rate) < 2 / rate
    pcm = np.frombuffer(base64.b64decode(row["pcm"]), dtype="<f4")
    active = np.flatnonzero(abs(pcm) > 0.0001)
    signal = pcm[active[0] : active[-1] + 1]
    start = round(row["target"] * rate)
    width = int(0.05 * rate)
    left = start - rate // 4
    offset = left + int(np.argmax(np.correlate(reference[left:], signal[:width], "valid")))
    valid = len(reference) - offset
    assert width <= valid <= len(signal) <= valid + (1152 if rate >= 32000 else 576)
    onset = 1000 * (offset - start) / rate
    corr = float(np.corrcoef(signal[:valid], reference[offset:])[0, 1])
    assert abs(onset) < 2 and corr > 0.98
    extra = signal[valid:] if len(signal) > valid else np.zeros(1)
    rms = float(np.sqrt(np.mean(extra**2)))
    # Below the activity floor the final crossing varies with decoder dither.
    # Compare the entire following frame over the same physical time span,
    # alongside the original, unpadded residual RMS and matching final 25 ms.
    frame = 1152 if rate >= 32000 else 576
    stop = active[0] + valid
    post = pcm[stop : stop + frame]
    last = round(0.025 * rate)
    final_corr = float(np.corrcoef(pcm[stop - last : stop], reference[-last:])[0, 1])
    assert len(post) == frame and final_corr > 0.98
    metrics = dict(
        rate=rate,
        onsetMs=onset,
        correlation=corr,
        last25ms=final_corr,
        extra=len(signal) - valid,
        peak=float(np.max(abs(extra))),
        rms=rms,
        frameRms=float(np.sqrt(np.mean(post**2))),
    )
    print("TAIL", metrics, "within D5.22 limits", rms < 0.015 and metrics["peak"] < 0.1, flush=True)
    assert metrics["peak"] < 0.1
    return metrics


def waveforms(folder):
    import numpy as np
    from measure import RATES, compare

    old = TREE == Path(os.environ["E"])
    baseline = FIX / "tails.json"
    results = []
    for rate in RATES:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            root = Path(tmp)
            path = lab.noise(root, rate, rate * 52 + 197, "wave.mp3")
            pcm = lab.ffmpeg(
                root, "-protocol_whitelist", "file", "-i", str(path), "-f", "f32le", "pipe:1"
            )
            reference = np.frombuffer(pcm, dtype="<f4")
            test = job(root, path)
            assert test["fast"] != old
            points = [0, 14.749, 14.75, 15, 29.75, 30.03, 18.001, 45, 33.001, 51.93]
            result = browser(root, dict(test, rate=rate, points=points))
            rows = result["rows"]
            assert [r["target"] for r in rows] == points
            assert [r["target"] for r in rows if r["changed"]] == (
                [] if old else [14.75, 29.75, 45]
            )
            for row in rows[:-1]:
                compare(row, reference, rate)
            results.append(tail(rows[-1], reference, rate))
    if old:
        baseline.write_text(json.dumps(results))
        return
    for a, b in zip(results, json.loads(baseline.read_text()), strict=True):
        assert a["rate"] == b["rate"] and abs(a["extra"] - b["extra"]) <= 0.001 * a["rate"]
        for key in ("frameRms", "peak", "last25ms", "correlation"):
            assert abs(a[key] - b[key]) < 0.0001
        if a["rms"] >= 0.015:
            assert b["rms"] >= 0.015 and abs(a["rms"] - b["rms"]) < 0.0001
            print("UNRESOLVED residual above 0.015 in BOTH tracks", a["rate"], b["rms"], a["rms"])
    print("60 desktop seeks, six rates. Tails match D5.22 including reported residuals.")


if __name__ == "__main__":
    mode = sys.argv[1]
    assert FIX.parent == lab.WORK and TREE in (HERE.parents[1], Path(os.environ["E"]))
    if mode == "prepare":
        prepare()
    else:
        assert mode in (
            "memory",
            "short",
            "long",
            "wave",
            "faults",
            "hang",
            "study",
            "study9",
            "studyError",
            "studyError9",
        )
        with tempfile.TemporaryDirectory(dir=lab.WORK) as tmp:
            if mode in ("hang", "study", "study9", "studyError", "studyError9"):
                test = job(Path(tmp), FIX / "tracks/seek.mp3")
                print(browser(Path(tmp), dict(test, hang=mode)))
            elif mode == "faults":
                test = job(Path(tmp), FIX / "tracks/seek.mp3")
                print(browser(Path(tmp), dict(test, faults=True)))
            elif mode == "wave":
                waveforms(Path(tmp))
            elif mode == "memory":
                memory(Path(tmp))
            else:
                playback(Path(tmp), mode == "long")
