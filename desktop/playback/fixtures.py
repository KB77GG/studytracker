"""Deterministic, synthetic test pulses. No input media or device capture."""

import array
import hashlib
import json
import math
import subprocess
import wave
from pathlib import Path

RATE = 48000
# Three-second measurement bands. The long track also has distinct filler pulses.
TRACKS = {
    "pulse.wav": (9, "pcm_s16le"),
    "seek.mp3": (603, "mp3"),
    "control.mp3": (603, "mp3"),
    "pulse.m4a": (9, "aac"),
    "first.wav": (2, "pcm_s16le"),
    "next.wav": (3, "pcm_s16le"),
}


def burst(hz):
    samples = array.array("h")
    for i in range(RATE):
        # 10 ms ramps, 150 ms gap each second. Host is little-endian arm64.
        level = max(0, min(1, i / 480, (40800 - i) / 480))
        samples.append(round(9600 * level * math.sin(2 * math.pi * hz * i / RATE)))
    return samples.tobytes()


def write_wave(path, seconds, tones):
    middle = (seconds - 3) // 2
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        for t in range(seconds):
            if seconds <= 3:
                hz = 431 if seconds == 2 else 1723
            elif t < 3:
                hz = 431
            elif middle <= t < middle + 3:
                hz = 997
            elif t >= seconds - 3:
                hz = 1723
            else:
                hz = 233
            wav.writeframesraw(tones[hz])


def tool(name, args, env, *, binary=False):
    result = subprocess.run(
        ["/opt/homebrew/bin/" + name, *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=25,
        check=True,
        cwd=env["HOME"],
        env=env,
    )
    return result.stdout if binary else result.stdout.decode()


def linear_markers(path, env):
    # Output-side -ss discards samples after decoding from the beginning, without an input seek.
    peaks = []
    for offset, expected in [(0, 431), (300, 997), (600, 1723)]:
        data = tool(
            "ffmpeg",
            [
                "-v",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file",
                "-i",
                str(path),
                "-ss",
                str(offset + 0.15),
                "-t",
                "0.20",
                "-f",
                "s16le",
                "pipe:1",
            ],
            env,
            binary=True,
        )
        samples = array.array("h", data)
        rising = sum(a < 0 <= b for a, b in zip(samples, samples[1:], strict=False))
        hz = rising * 5
        if len(samples) != RATE // 5 or abs(hz - expected) > 10:
            raise ValueError("linear marker mismatch")
        peaks.append(hz)
    return peaks


def describe(path, env):
    name = path.name
    seconds, codec = TRACKS[name]
    data = json.loads(
        tool(
            "ffprobe",
            [
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-of",
                "json",
                "-show_entries",
                "stream=codec_name,sample_rate,duration,channels:format=format_name",
                str(path),
            ],
            env,
        )
    )
    (stream,) = data["streams"]
    duration = float(stream["duration"])
    if not (
        stream["codec_name"] == codec
        and int(stream["sample_rate"]) == RATE
        and stream["channels"] == 1
        and abs(duration - seconds) < 0.08
    ):
        raise ValueError("bad fixture metadata")
    info = dict(
        codec=codec,
        duration=duration,
        rate=RATE,
        channels=1,
        container=data["format"]["format_name"],
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    if codec == "mp3":
        sizes = tool(
            "ffprobe",
            [
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_entries",
                "packet=size",
                "-of",
                "csv=p=0",
                str(path),
            ],
            env,
        )
        frames = {int(line.split(",")[0]) for line in sizes.splitlines() if line}
        # Fixed 48 kHz, fixed samples per frame. One byte of padding is not VBR.
        if name == "seek.mp3" and (len(frames) < 3 or max(frames) - min(frames) <= 1):
            raise ValueError("no VBR evidence")
        if name == "control.mp3" and frames != {384}:
            raise ValueError("not 128 kbps CBR")
        info["frameBytes"] = sorted(frames)
        info["linearHz"] = linear_markers(path, env)
    return info


def synthesize(page: Path, env):
    tones = {hz: burst(hz) for hz in (431, 997, 1723, 233)}
    tools = {n: tool(n, ["-version"], env).splitlines()[0] for n in ("ffmpeg", "ffprobe")}
    for name, (seconds, codec) in TRACKS.items():
        if codec == "pcm_s16le":
            write_wave(page / name, seconds, tones)
    long_source = page.parent / "long.wav"
    write_wave(long_source, TRACKS["seek.mp3"][0], tones)
    for src, dest, encoder in (
        (long_source, "seek.mp3", ["libmp3lame", "-q:a", "4", "-write_xing", "1"]),
        (long_source, "control.mp3", ["libmp3lame", "-b:a", "128k", "-write_xing", "1"]),
        (page / "pulse.wav", "pulse.m4a", ["aac", "-b:a", "96k"]),
    ):
        tool(
            "ffmpeg",
            [
                "-v",
                "error",
                "-nostdin",
                "-n",
                "-protocol_whitelist",
                "file",
                "-i",
                str(src),
                "-map_metadata",
                "-1",
                "-c:a",
                *encoder,
                str(page / dest),
            ],
            env,
        )
    long_source.unlink()
    (page / "bad.mp3").write_bytes((page / "seek.mp3").read_bytes()[:12])
    return {"tools": tools, "tracks": {name: describe(page / name, env) for name in TRACKS}}
