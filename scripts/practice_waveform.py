"""Offline only. Write a compact envelope beside the existing licensed audio directory."""

import argparse
import array
import json
import math
import subprocess
from pathlib import Path


def generate(source, output):
    # Never decode in a Flask worker. Downsample to mono only in this offline command.
    process = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-protocol_whitelist",
            "file",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "s16le",
            "-",
        ],
        check=True,
        stdout=subprocess.PIPE,
        timeout=60,
    )
    samples = array.array("h", process.stdout)
    size = max(1, len(samples) // 118)
    levels = [
        math.sqrt(sum(x * x for x in samples[i : i + size]) / size)
        for i in range(0, len(samples) - size + 1, size)
    ]
    maximum = max(levels) or 1
    heights = [round(6 + 32 * level / maximum) for level in levels]
    output.mkdir(exist_ok=True, parents=True)
    (output / (source.name + ".json")).write_text(
        json.dumps(dict(size=source.stat().st_size, heights=heights)) + "\n"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("audio", type=Path)
    args = cli.parse_args()
    generate(args.audio, args.audio.parent / "waveforms")
