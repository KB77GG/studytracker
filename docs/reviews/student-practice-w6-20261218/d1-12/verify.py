"""Verify the eleven product snapshots, or just the current D1.11 baseline."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def git(*args, data=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, input=data)


def check_history(index):
    previous = index["base"]
    files = {}
    objects = {}
    for stage in index["stages"]:
        commit = stage["commit"]
        if git("rev-parse", commit + "^").decode().strip() != previous:
            raise ValueError("Unexpected parent for " + stage["stage"])
        names = git("diff", "--name-only", "-z", previous, commit).decode().split("\0")[:-1]
        changes = stage["changes"]
        if set(names) != set(changes):
            raise ValueError("Unexpected changes at " + stage["stage"])
        files.update(changes)
        for name, digest in changes.items():
            objects[f"{commit}:{name}"] = digest
        print(stage["stage"], commit[:12], len(changes), "changes,", len(files), "paths")
        previous = commit
    if files != index["final"]:
        raise ValueError("Stage totals disagree")
    git("merge-base", "--is-ancestor", previous, "HEAD")
    response = git("cat-file", "--batch", data=("\n".join(objects) + "\n").encode())
    offset = 0
    for key, digest in objects.items():
        end = response.index(b"\n", offset)
        _, kind, length = response[offset:end].split()
        offset = end + 1
        blob = response[offset : offset + int(length)]
        if kind != b"blob" or hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(key)
        offset += len(blob) + 1
    if offset != len(response):
        raise ValueError("Unexpected Git response")
    print("HISTORY_OK", len(index["stages"]), len(objects))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="requires full branch history")
    args = parser.parse_args()
    index = json.loads((HERE / "stages.json").read_bytes())
    if len(index["stages"]) != 11 or len(index["final"]) != 159:
        raise ValueError("Unexpected baseline")
    if args.history:
        check_history(index)
    changed = []
    for name, expected in index["final"].items():
        path = ROOT / name
        if (
            path.resolve() != path
            or not path.is_relative_to(ROOT)
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            changed.append(name)
    if changed:
        raise SystemExit("Differences from D1.11\n" + "\n".join(changed))
    print("D111_BASELINE_OK", len(index["final"]))


if __name__ == "__main__":
    main()
