"""W6 D0.1 checkout guard: portable (Linux + macOS) snapshot, sandbox export, process check.

    python -B checkout_guard.py snapshot --root DIR --out FILE [--fast]
    python -B checkout_guard.py compare BEFORE AFTER          # exit 1 on any difference
    python -B checkout_guard.py export --dest DIR (--worktree | --ref REF)
    python -B checkout_guard.py sandbox-report --before FILE --root DIR   # report only
    python -B checkout_guard.py processes --marker TEXT        # exit 1 if any process matches
    python -B checkout_guard.py portability FILE...            # exit 1 on Linux-only constructs

Standard library only. No ``/proc``, GNU ``stat``/``sha256sum``/``readlink -f``/``timeout``.

A snapshot lists EVERY path under the root except the top-level ``.git`` (files, directories
including empty ones, symlinks): type, permission bits, size, mtime in ns and, unless
``--fast``, a SHA-256 of each file. ``git status`` cannot see an empty directory, a changed
mtime or a file under an ignored directory; this can. The Git side (HEAD, status with ignored
files, stash, worktrees) is recorded too. ``--fast`` skips content hashes except for the
private files (``app.db``, ``.env``, ``instance/``), which are always hashed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

PRIVATE = ("app.db", ".env", "instance")
FORBIDDEN_IN_EXPORT = (".env",)
FORBIDDEN_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".sqlite-journal", ".sqlite-wal", ".sqlite-shm")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode != 0:
        return f"<git {' '.join(args)} failed: {result.returncode}>"
    return result.stdout.decode("utf-8", "surrogateescape")


def tree_entries(root: Path, *, hash_files: bool) -> dict[str, list]:
    root = Path(root)
    entries: dict[str, list] = {}

    def visit(path: Path, rel: str):
        info = os.lstat(path)
        mode = info.st_mode
        private = rel.split("/", 1)[0] in PRIVATE
        if stat.S_ISLNK(mode):
            entries[rel] = ["l", stat.S_IMODE(mode), os.readlink(path)]
        elif stat.S_ISDIR(mode):
            entries[rel] = ["d", stat.S_IMODE(mode), info.st_mtime_ns]
            with os.scandir(path) as listing:
                names = sorted(entry.name for entry in listing)
            for name in names:
                if rel == "." and name == ".git":
                    continue
                visit(path / name, name if rel == "." else f"{rel}/{name}")
        elif stat.S_ISREG(mode):
            digest = _sha256(path) if (hash_files or private) else None
            entries[rel] = ["f", stat.S_IMODE(mode), info.st_size, info.st_mtime_ns, digest]
        else:
            entries[rel] = ["o", stat.S_IMODE(mode), info.st_mtime_ns]

    visit(root, ".")
    return entries


def checkout_state(root: Path, *, hash_files: bool) -> dict:
    root = Path(root)
    return {
        "git": {
            "head": _git(root, "rev-parse", "HEAD").strip(),
            "status": _git(
                root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching"
            ),
            "stash": _git(root, "stash", "list"),
            "worktrees": _git(root, "worktree", "list", "--porcelain"),
        },
        "tree": tree_entries(root, hash_files=hash_files),
    }


def compare_states(before: dict, after: dict, limit: int = 40) -> list[str]:
    """Human-readable differences; empty list means byte-for-byte identical."""
    changes = []
    for key in sorted(set(before.get("git", {})) | set(after.get("git", {}))):
        if before.get("git", {}).get(key) != after.get("git", {}).get(key):
            changes.append(f"git {key} changed")
    a, b = before.get("tree", {}), after.get("tree", {})
    for rel in sorted(set(a) | set(b)):
        if rel not in a:
            kind = "dir" if b[rel][0] == "d" else "path"
            changes.append(f"added {kind} {rel}")
        elif rel not in b:
            changes.append(f"removed {rel}")
        elif a[rel] != b[rel]:
            changes.append(f"changed {rel}: {a[rel]} -> {b[rel]}")
    if len(changes) > limit:
        changes = changes[:limit] + [f"... {len(changes) - limit} more"]
    return changes


def processes_matching(marker: str, exclude=()) -> list[int]:
    """PIDs whose command line contains ``marker``. ``ps -A -ww -o pid= -o command=`` is POSIX
    enough for procps (Linux) and BSD ps (macOS)."""
    result = subprocess.run(
        ["ps", "-A", "-ww", "-o", "pid=", "-o", "command="], capture_output=True, check=True
    )
    skip = {os.getpid(), *exclude}
    found = []
    for raw in result.stdout.decode("utf-8", "replace").splitlines():
        pid_text, _, command = raw.strip().partition(" ")
        if pid_text.isdigit() and int(pid_text) not in skip and marker in command:
            found.append(int(pid_text))
    return found


def export_tree(source: Path, dest: Path, ref: str | None, worktree: bool) -> str:
    """Copy tracked (+ untracked, not ignored, with ``worktree``) files, or ``git archive REF``.
    Refuses any ``.env`` or SQLite file. Returns a label such as ``worktree@70ee921``."""
    source = Path(source)
    dest.mkdir(parents=True)
    if worktree:
        listed = subprocess.run(
            ["git", "-C", str(source), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            check=True,
        ).stdout.split(b"\0")
        for raw in filter(None, listed):
            rel = os.fsdecode(raw)
            origin = source / rel
            if origin.is_symlink() or not origin.is_file():
                continue  # deleted in the working tree (symlinks are not exported)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origin, target)
        label = "worktree@" + _git(source, "rev-parse", "--short", "HEAD").strip()
    else:
        archive = dest.parent / f".{dest.name}.tar"
        with archive.open("wb") as handle:
            subprocess.run(["git", "-C", str(source), "archive", "--format=tar", ref], stdout=handle, check=True)
        with tarfile.open(archive) as bundle:
            bundle.extractall(dest, filter="data")
        archive.unlink()
        label = _git(source, "rev-parse", "--short", ref).strip()
    forbidden = sorted(
        str(p.relative_to(dest))
        for p in dest.rglob("*")
        if p.name in FORBIDDEN_IN_EXPORT or p.name.endswith(FORBIDDEN_SUFFIXES)
    )
    if forbidden:
        shutil.rmtree(dest)
        raise SystemExit(f"refusing snapshot with private files: {forbidden}")
    return label


# Linux-only constructs that broke the D0 scripts on macOS (reported by Codex on 70ee9212).
PORTABILITY = (
    (r"/proc\b", "Linux /proc (use ps -A -o pid=,command=)"),
    (r"\bsha256sum\b|\bmd5sum\b", "GNU coreutils hash (use python hashlib / shasum)"),
    (r"\bstat\s+-c\b|\bstat\s+--format", "GNU stat -c (BSD stat uses -f)"),
    (r"\breadlink\s+-f\b", "GNU readlink -f"),
    (r"(^|[\s;|&(])timeout\s+\d", "GNU timeout (absent on macOS)"),
    (r"\bsed\s+-i\b", "sed -i differs between GNU and BSD"),
    (r"\bcp\s+--parents\b", "GNU cp --parents"),
    (r"date\s+\+%[sN]*N", "GNU date %N"),
    (r"\bmapfile\b|\breadarray\b|\bdeclare\s+-A\b|\$\{\w+,,\}|\$\{\w+\^\^\}", "bash >= 4 (macOS ships 3.2)"),
    (r"C\.UTF-8", "C.UTF-8 locale (not on every macOS); set PYTHONUTF8=1"),
)


def portability_issues(paths: list[Path]) -> list[str]:
    issues = []
    for path in paths:
        for number, line in enumerate(Path(path).read_text().splitlines(), 1):
            if "portability: allow" in line:
                continue
            for pattern, why in PORTABILITY:
                if re.search(pattern, line):
                    issues.append(f"{path}:{number}: {why}: {line.strip()[:100]}")
    return issues


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--root", type=Path, required=True)
    snap.add_argument("--out", type=Path, required=True)
    snap.add_argument("--fast", action="store_true")
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("before", type=Path)
    cmp_.add_argument("after", type=Path)
    exp = sub.add_parser("export")
    exp.add_argument("--dest", type=Path, required=True)
    exp.add_argument("--source", type=Path, default=Path.cwd())
    exp.add_argument("--ref")
    exp.add_argument("--worktree", action="store_true")
    rep = sub.add_parser("sandbox-report")
    rep.add_argument("--before", type=Path, required=True)
    rep.add_argument("--root", type=Path, required=True)
    proc = sub.add_parser("processes")
    proc.add_argument("--marker", required=True)
    port = sub.add_parser("portability")
    port.add_argument("files", nargs="+", type=Path)
    inside = sub.add_parser("outside")
    inside.add_argument("--root", type=Path, required=True)
    inside.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    if args.command == "snapshot":
        state = checkout_state(args.root, hash_files=not args.fast)
        args.out.write_text(json.dumps(state, sort_keys=True))
        print(f"snapshot {args.root}: {len(state['tree'])} paths, head {state['git']['head'][:9]}")
        return 0
    if args.command == "compare":
        changes = compare_states(json.loads(args.before.read_text()), json.loads(args.after.read_text()))
        print("\n".join(changes) if changes else "identical (every path, empty directories included)")
        return 1 if changes else 0
    if args.command == "export":
        if bool(args.ref) == bool(args.worktree):
            parser.error("export needs exactly one of --ref / --worktree")
        print(export_tree(args.source, args.dest, args.ref, args.worktree))
        return 0
    if args.command == "sandbox-report":
        before = json.loads(args.before.read_text())["tree"]
        after = tree_entries(args.root, hash_files=False)
        rows = []
        for rel in sorted(set(before) | set(after)):
            a, b = before.get(rel), after.get(rel)
            if a is None:
                rows.append(f"added {'dir' if b[0] == 'd' else 'file'} {rel}")
            elif b is None:
                rows.append(f"removed {rel}")
            elif a[0] != "d" and a[:4] != b[:4]:
                rows.append(f"modified {rel}")
        print("\n".join(rows) if rows else "no side effects")
        return 0
    if args.command == "processes":
        found = processes_matching(args.marker)
        print(f"processes matching marker: {found}")
        return 1 if found else 0
    if args.command == "portability":
        issues = portability_issues(args.files)
        print("\n".join(issues) if issues else f"portable: {len(args.files)} files")
        return 1 if issues else 0
    if args.command == "outside":
        root, path = args.root.resolve(), args.path.resolve()
        if path == root or root in path.parents:
            print(f"refusing a path inside the checkout: {path}")
            return 1
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
