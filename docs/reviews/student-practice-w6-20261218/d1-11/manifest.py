"""Verify this local handoff. Only --write refreshes the two generated indexes."""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PREFIX = HERE.relative_to(ROOT).as_posix() + "/"
FULL, DELTA, INHERITED = (PREFIX + name + ".json" for name in ("files", "delta", "inherited"))
PIN = "8b0f6f1a1359af7e7acb81a58a5bd64f2eaa52351ea8ae190417c0346bf47b3e"


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=ROOT).decode()


def sha(path):
    assert path.resolve() == path and path.is_file(), path
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline():
    assert sha(ROOT / INHERITED) == PIN
    origin = json.loads((ROOT / INHERITED).read_bytes())
    source = Path(origin["desktop"])
    index = source / HERE.parent.relative_to(ROOT) / "d1-10/files.json"
    assert sha(index) == origin["sourceManifest"]
    old = json.loads(index.read_bytes())
    assert old["base"] == origin["base"] == git("rev-parse", "HEAD").strip()
    assert len(old["files"]) == 225 and len(origin["sourceFiles"]) == 152
    for name, entry in old["files"].items():
        assert sha(source / name) == entry["sha256"], name
    for name, value in origin["sourceFiles"].items():
        assert value == old["files"][name]["sha256"], name
    assert all(not (ROOT / name).exists() for name in origin["temporaryUiAssets"])
    return origin["base"], {**origin["sourceFiles"], INHERITED: PIN}


def role(name):
    if name.startswith(PREFIX):
        if name.endswith((".png", ".jpg", ".webp")):
            return "synthetic-ui"
        return "handoff" if name.endswith((".md", ".json")) else "acceptance"
    if name == "app.py":
        return "server"
    return {
        "api": "server",
        "services": "server",
        "config.py": "server",
        "desktop": "desktop",
        "tests": "regression",
        "docs": "design-or-handoff",
        "static": "web-ui",
        "templates": "web-ui",
    }[name.split("/")[0]]


def index(name, data, write):
    path = ROOT / name
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    assert not path.is_symlink()
    if write:
        path.write_bytes(raw)
    elif not path.is_file() or path.read_bytes() != raw:
        raise SystemExit("Check path list and digests in " + name)
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    write = parser.parse_args().write
    branch = git("branch", "--show-current").strip()
    assert __debug__ and Path.cwd() == ROOT and branch == "codex/sage-d111-desk-20261221"
    base, inherited = baseline()
    common = dict(worktree=str(ROOT), branch=branch, base=base)
    rows = git("status", "--porcelain=v1", "-z", "-uall").split("\0")[:-1]
    status = {row[3:]: row[:2] for row in rows}
    assert inherited.keys() <= status.keys()
    assert set(status.values()) == {" M", "??"}
    for path in (FULL, DELTA):
        if write:
            status.setdefault(path, "??")
        assert status[path] == "??"

    def record(path, digest):
        origin = "D1.10" if inherited.get(path) == digest else "D1.11"
        return dict(status=status[path], origin=origin, role=role(path), sha256=digest)

    files = {p: record(p, sha(ROOT / p)) for p in sorted(status.keys() - {FULL, DELTA})}
    delta = {
        p: dict(**entry, before=inherited.get(p))
        for p, entry in files.items()
        if entry["origin"] == "D1.11"
    }
    changes = dict(**common, baseline=INHERITED, excluded=[DELTA, FULL], files=delta)
    files[DELTA] = record(DELTA, index(DELTA, changes, write))
    full = dict(**common, selfExcluded=FULL, files=dict(sorted(files.items())))
    index(FULL, full, write)
    print("D111_INDEX_OK", len(status), dict(Counter(status.values())), "delta", len(delta))


if __name__ == "__main__":
    main()
