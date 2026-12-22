"""Run all six lab journeys serially and retain only anonymous checks."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SIGNATURE = "8d0300bab9bf5650353a1c482695843bd41f5b685bc2497cb3b29ea99eed37ac"
CASES = ("--sound --online", "--sound", "--online", "", "--reading", "--listening")


def product():
    rows = (
        subprocess.check_output(
            ["git", "--no-optional-locks", "status", "--porcelain=v1", "-uall", "-z"]
        )
        .decode()
        .split("\0")[:-1]
    )
    names = [
        row[3:]
        for row in rows
        if "/d1-6/" not in row and row[3:] not in {"docs/CODEX_HANDOFF.md", "docs/WORKLOG.md"}
    ]
    files = {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in names}
    assert len(files) == 131
    assert hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == SIGNATURE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    record = parser.parse_args().record
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode and Path.cwd() == ROOT
    reports = []
    for flags in CASES:
        product()
        print("START", flags or "words", flush=True)
        proc = subprocess.run(
            ["bash", HERE / "run.sh", *flags.split()], text=True, stdout=subprocess.PIPE
        )
        if proc.returncode:
            print([s for s in proc.stdout.splitlines() if s.startswith("Last checks")])
            raise SystemExit(proc.returncode)
        lines = proc.stdout.splitlines()
        assert lines[-1] == "D16_CLEAN_EXIT"
        (data,) = [
            json.loads(s.removeprefix("D16_PASS ")) for s in lines if s.startswith("D16_PASS ")
        ]
        assert data["cleanup"]["lab"]["ok"]
        reports.append(dict(flags=flags, cleanExit=True, **data))
        print("PASS", flags or "words", data["worktreeDigest"], flush=True)
    assert len({row["worktreeDigest"] for row in reports}) == 1
    product()
    if record:
        path = HERE / "evidence.json"
        assert not path.is_symlink()
        path.write_text(
            json.dumps(dict(signature=SIGNATURE, journeys=reports), ensure_ascii=False, indent=2)
            + "\n"
        )
    print("D16_ALL_CLEAN", len(reports))


if __name__ == "__main__":
    main()
