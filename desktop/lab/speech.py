"""Render the three fixture sentences locally. No speaker, download or tone fallback."""

import json
import subprocess
import wave
from array import array


def installed(folder):
    # The query has no text or stdin. Keep an explicit file destination even here.
    voices = subprocess.check_output(
        ["/usr/bin/say", "-v", "?", "-o", folder / "voices.wav"],
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=folder,
        timeout=6,
    )
    return any(line.startswith(b"Daniel ") and b"en_GB" in line for line in voices.splitlines())


def validate(source):
    with wave.open(source) as wav:
        frames = wav.getnframes()
        if wav.getparams()[:3] != (1, 2, 16000) or not 4 * 16000 < frames < 25 * 16000:
            raise RuntimeError
        samples = array("h", wav.readframes(frames))
    if len(samples) != frames or max(samples) < 500 or min(samples) > -500:
        raise RuntimeError


def speak(dest, sentences, job):
    folder = dest.parent
    if len(sentences) != 3 or not all(sentences) or not installed(folder):
        raise RuntimeError
    raw = folder / "utterance.wav"
    job(
        [
            "/usr/bin/say",
            "-v",
            "Daniel",
            "-r",
            "145",
            "-o",
            raw,
            "--file-format=WAVE",
            "--data-format=LEI16@22050",
            " ".join(sentences),
        ],
        cwd=folder,
    )
    job(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", raw, dest], cwd=folder)
    raw.unlink()
    with dest.open("rb") as stream:
        validate(stream)


def render(tree, job):
    static = tree / "static"
    paper = json.loads((static / "listening_tests/ielts17_test1.json").read_bytes())
    section = paper["sections"][1]
    if section["audio"] != "desktop-synthetic.wav" or section["section"] != 2:
        raise RuntimeError
    dest = static / "listening" / section["audio"]
    dest.unlink()  # discard the test tone before starting any listener
    speak(dest, [part["en"] for part in section["transcript"]], job)
