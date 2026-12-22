"""Run all eight lab journeys serially and retain only anonymous checks."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SIGNATURE = "33380f3f1b86f812022c3a3e809b47f116d1374d7b5833ea00d085ab48c4e6ff"
CASES = (
    "--exam --online",
    "--exam",
    "--sound --online",
    "--sound",
    "--online",
    "",
    "--reading",
    "--listening",
)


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
        if "/d1-7/" not in row and row[3:] not in {"docs/CODEX_HANDOFF.md", "docs/WORKLOG.md"}
    ]
    files = {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in names}
    assert len(files) == 146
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
        assert lines[-1] == "D17_CLEAN_EXIT"
        (data,) = [
            json.loads(s.removeprefix("D17_PASS ")) for s in lines if s.startswith("D17_PASS ")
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
    print("D17_ALL_CLEAN", len(reports))


if __name__ == "__main__":
    main()
