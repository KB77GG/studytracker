"""Silent sandboxed Chromium. Compare live output against linear synthetic decodes."""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lab import HERE, PINS, WORK, Desk, environment, ffmpeg, noise, synthetic

MARKERS = [
    (0, 431),
    (300, 997),
    (600, 1723),
    (301.127, 997),
    (500.01, 233),
    (1.08, 431),
    (601.31, 1723),
    (300.23, 997),
    (0.04, 431),
]
RATES = [16000, 22050, 24000, 32000, 44100, 48000]


def fixture(desk, path, rate, name, *, points=None, raw=False):
    url = desk.load(path)
    with desk.get(url, {"Range": "bytes=0-"}) as r:
        assert r.status_code == 206 and r.cache_control.no_store
        assert r.headers.getlist("X-StudyTracker-Desktop") == ["1"]
        body = r.data
        headers = {
            k: v
            for k, v in r.headers
            if k.lower()
            in {
                "content-type",
                "content-range",
                "accept-ranges",
                "content-length",
                "cache-control",
                "x-studytracker-desktop",
                "x-studytracker-audio",
                "x-content-type-options",
                "etag",
            }
        }
    mode = "original-cbr" if name == "CBR" else "indexed-mp4"
    assert headers["X-StudyTracker-Audio"] == mode
    assert desk.source.read_bytes() == path.read_bytes()
    if raw:
        # Deliberate negative control, never wired into the product.
        body = path.read_bytes()
        headers = {
            "Content-Type": "audio/mpeg",
            "Accept-Ranges": "bytes",
            "Content-Length": str(len(body)),
            "Content-Range": f"bytes 0-{len(body) - 1}/{len(body)}",
        }
    target = desk.folder / (name + ".bin")
    target.write_bytes(body)
    return dict(
        name=name,
        url=url,
        headers=headers,
        rate=rate,
        file=target.name,
        points=points or [t for t, _ in MARKERS],
        noise=points is not None,
    )


def compare(row, reference, rate):
    captured = np.frombuffer(base64.b64decode(row.pop("pcm")), dtype="<f4")
    active = np.flatnonzero(abs(captured) > 0.0001)
    first, last = int(active[0]), int(active[-1]) + 1
    start = round(row["target"] * rate)
    width = min(last - first, int(rate * 0.055), len(reference) - start - 2)
    assert width >= rate * 0.025
    # Find the best match using the whole observed leading window, including a
    # synthesis ramp if present. Count missing leading signal separately from clock drift.
    left = max(0, start - rate // 4)
    window = reference[left : start + rate // 4 + width]
    signal = captured[first : first + width]
    offset = left + int(np.argmax(np.correlate(window, signal, mode="valid")))
    corr = np.corrcoef(signal, reference[offset : offset + width])[0, 1]
    lag = (offset - start) * 1000 / rate
    drift = (offset + last - first) / rate - row["clock"]
    row.update(
        onsetMs=round(lag, 4), clockMs=round(drift * 1000, 4), correlation=round(float(corr), 6)
    )
    if row["ended"]:
        stop = first + len(reference) - offset
        assert first + width <= stop <= len(captured)
        frame = 1152 if rate >= 32000 else 576
        # Distinguish the matched end of the reference from the last residual
        # above the activity floor. Include only the observed overhang in RMS.
        assert 0 <= last - stop <= frame
        residue = captured[stop:last] if last > stop else np.zeros(1)
        row["overhangMs"] = round((last - stop) * 1000 / rate, 4)
        end_signal = captured[stop - width : stop]
        row["tailCorr"] = float(np.corrcoef(end_signal, reference[-width:])[0, 1])
        row["tailPeak"] = float(np.max(np.abs(residue)))
        row["tailRms"] = float(np.sqrt(np.mean(residue**2)))
    print(rate, row, flush=True)
    assert corr > 0.98 and abs(lag) < 2
    if row["ended"]:
        assert row["tailCorr"] > 0.98 and row["tailPeak"] < 0.1 and row["tailRms"] < 0.015
    else:
        assert abs(drift) < 0.01
    assert abs(row["duration"] - len(reference) / rate) < 2 / rate
    assert row["ended"] == (len(reference) - start < rate * 0.18)
    if row["ended"]:
        assert abs(row["duration"] - row["clock"]) < 0.003


def run(folder):
    tracks = synthetic(folder)
    desk = Desk(folder)
    jobs = [
        fixture(desk, tracks / "seek.mp3", 48000, "raw", raw=True),
        fixture(desk, tracks / "seek.mp3", 48000, "indexed"),
        fixture(desk, tracks / "control.mp3", 48000, "CBR"),
    ]
    references = {}
    for rate in RATES:
        path = noise(folder, rate, 18 * rate + 197, f"wave-{rate}.mp3")
        pcm = ffmpeg(
            folder, "-protocol_whitelist", "file", "-i", str(path), "-f", "f32le", "pipe:1"
        )
        references[str(rate)] = np.frombuffer(pcm, dtype="<f4")
        assert len(references[str(rate)]) == 18 * rate + 197
        jobs.append(
            fixture(
                desk, path, rate, str(rate), points=[0, 7.938, 16.98, 6.123, 0.075, 17.754, 17.93]
            )
        )
    short = noise(folder, 48000, 3173, "wave-short.mp3")
    references["short"] = np.frombuffer(
        ffmpeg(folder, "-protocol_whitelist", "file", "-i", str(short), "-f", "f32le", "pipe:1"),
        dtype="<f4",
    )
    assert len(references["short"]) == 3173
    jobs.append(fixture(desk, short, 48000, "short", points=[0, 0.027]))
    env = dict(environment(folder), CHROME=os.environ["CHROME"], NODE_PATH=os.environ["NODE_PATH"])
    node = shutil.which("node")
    assert node
    result = json.loads(
        subprocess.run(
            [node, HERE / "measure.cjs"],
            input=json.dumps(jobs),
            text=True,
            stdout=subprocess.PIPE,
            cwd=folder,
            env=env,
            check=True,
            timeout=120,
        ).stdout
    )
    print("Chromium", result["version"], "original SHA-256", PINS)
    assert len(result["results"]) == len(jobs)
    for actual, job in zip(result["results"], jobs, strict=True):
        name = actual["name"]
        assert name == job["name"] and actual["ranges"][0] == 0
        print(name, "media range starts", actual["ranges"])
        if name != "raw" and any(actual["ranges"]):
            file = tracks / ("control.mp3" if name == "CBR" else "seek.mp3")
            if name in references:
                file = folder / f"wave-{name}.mp3"
            assert desk.load(file) == job["url"]
            replay = (folder / job["file"]).read_bytes()
            for offset in set(actual["ranges"]):
                with desk.get(job["url"], {"Range": f"bytes={offset}-"}) as r:
                    assert r.status_code == 206 and r.data == replay[offset:]
        rows = actual["rows"]
        assert [row["target"] for row in rows] == job["points"]
        for row in rows:
            assert abs(row["landed"] - row["target"]) < 0.002
            assert row["rms"] > 0.001 and row["ms"] < 4000
        if name in references:
            for row in rows:
                compare(row, references[name], job["rate"])
            continue
        for row, (t, hz) in zip(rows, MARKERS, strict=True):
            print(name, row, flush=True)
            assert 0.16 < row["clock"] - t < 0.42
            # The bare negative control can revise its duration after a late seek.
            # Keep that failure visible without treating it as a product measurement.
            if name != "raw" or t == 0:
                assert abs(row["duration"] - 603) < 0.09
                assert abs(row["hz"] - hz) < 18
            elif abs(row["duration"] - 603) >= 0.09:
                print("raw duration mismatch", row["duration"])
            if name == "raw" and t in (300, 600):
                assert abs(row["hz"] - 233) < 18 and abs(row["hz"] - hz) > 18
    print("PASS: indexed and CBR markers, raw negative control, live versus linear waveforms")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        run(Path(tmp))
