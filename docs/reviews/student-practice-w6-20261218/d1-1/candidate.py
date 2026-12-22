"""Private 2H navigation candidate. No import of the application in this process."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BASE = "a7c7c85cb1694abe76dfc997925aad37da07b1cd"
PWA = Path("/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker")
SUITE = Path("docs/reviews/student-practice-pwa2-20261219")
DIGESTS = {
    "2g/candidate.json": "345b73160622305c9039b23eed0949a29cac410ab8e951f3d2d7b275f6907907",
    "2h/media/tablet-changes.json": "89ae7b76a91b478af4946d8c6925c26dd8ab0952c9008ddbcd9880d640170fae",
    "2h-nav/navigation.json": "a20f915d669c37bd61c66e6037fc645d25dffdc5e503470af42dd459c05bff42",
}
# Only code, templates and UI assets. Never export the paper, recording, data or upload trees.
SOURCES = re.compile(
    r"(?:app|models(?:_followup|_reading_study_tasks|_task_planner)?|dictation_answers|"
    r"dictation_numeric|practice_tables|toefl_practice|(?:api|services)/[\w/]+)\.py"
    r"|templates/[\w./-]+\.html|templates/practice/_install\.css|static/(?:css|js|brand|vendor)/[\w./-]+\.(?:css|js|svg|png|jpg|woff2)"
)


def git(*args):
    return subprocess.check_output(["git", *args])


def verify():
    assert __debug__ and sys.dont_write_bytecode and sys.flags.isolated
    assert Path.cwd() == PWA and os.environ["GIT_OPTIONAL_LOCKS"] == "0"
    assert not any(os.path.lexists(name) for name in (".env", "instance", "app.db"))
    assert git("rev-parse", "HEAD").decode().strip() == BASE
    assert git("branch", "--show-current").strip() == b"codex/pwa2h-nav-20261221"
    helpers = [
        SUITE / "2g/journey_check.py",
        SUITE.parent / "student-practice-pwa1-20261219/pwa1_child.py",
        *(SUITE / f"pwa2{tag}_check.py" for tag in ("a", "b", "c", "d", "e", "f1", "f2", "f3")),
    ]
    assert all(path.resolve() == PWA / path for path in helpers)
    digest = hashlib.sha256(b"\0".join(path.read_bytes() for path in helpers)).hexdigest()
    assert digest == "908955eb389c237c4d7f848a827005be10cdc581ff8538aa5360ca944285a19f"
    nav = json.loads((SUITE / "2h-nav/files.json").read_bytes())
    prev = json.loads((SUITE / "2h/files.json").read_bytes())
    paths = set(prev["inherited"] + prev["stationFiles"] + [nav["thisFile"]])
    paths.update(item["path"] for item in nav["changes"])
    dirty = git("status", "--porcelain=v1", "-z", "-uall").decode().split("\0")[:-1]
    assert len(paths) == len(dirty) == 377 and paths == {row[3:] for row in dirty}
    assert sum(row.startswith(" M ") for row in dirty) == 30
    assert sum(row.startswith("?? ") for row in dirty) == 347

    def pinned(rel):
        raw = (SUITE / rel).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == DIGESTS[rel]
        return json.loads(raw)

    frozen = pinned("2g/candidate.json")
    assert nav["base"] == frozen["base"] == BASE
    files = frozen["files"]
    files.update(pinned("2h/media/tablet-changes.json"))
    files.update(pinned("2h-nav/navigation.json"))
    assert len(files) == 56
    for name, expected in files.items():
        path = PWA / name
        assert path.resolve() == path and path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    return files


def export(dest, ref, worktree):
    """Narrow D0's archive step only. Keep its private root and checkout/residue checks."""
    assert ref == BASE and not worktree and dest.is_relative_to(Path(os.environ["TMPDIR"]))
    names = git("ls-tree", "-r", "--name-only", "-z", BASE).decode().split("\0")
    allowed = {name for name in names if SOURCES.fullmatch(name)}
    assert {"app.py", "models.py", "templates/login.html"} <= allowed
    data = git("archive", "--format=tar", BASE, "--", *sorted(allowed))
    dest.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if member.isdir():
                continue
            assert member.isfile() and member.name in allowed
            archive.extract(member, dest, filter="data")
            allowed.remove(member.name)
    assert not allowed
    return BASE[:8]


@contextmanager
def candidate(report):
    frozen = verify()
    sys.path.insert(0, str(PWA / SUITE / "2g"))
    from journey_check import FLAGS, AppOnly, desk, env, shelf, study

    env.claim_https_environment()
    env.interrupt_on_signals()
    assert env.ROOT == PWA and desk.BASE == BASE
    # Keep F6's two synthetic students but remove QR even before loading the login template.
    with (
        patch.object(env.isolated_env, "export_tree", export),
        patch.dict(env.PRESETS, F6=(True, ("a", "b"), True, False)),
        shelf.candidate(None, report, AppOnly, "lab") as case,
    ):
        assert desk.overlay(case.tree) == frozen
        assert not any(item.is_symlink() for item in case.tree.rglob("*"))
        case.seed(timeout=100)
        case.history = case.study = 1
        study.preset(case)
        assert all(f"PRACTICE_APP_{key}_V2_ENABLED=1" in case.flags for key in FLAGS)
        assert "PRACTICE_DESK_USER_IDS=" in case.flags
        assert "PRACTICE_QR_LOGIN_ENABLED=0" in case.flags
        assert any(f.startswith("PRACTICE_PWA_USER_IDS=") and "," in f for f in case.flags)
        assert not any("DESKTOP" in f for f in case.flags)
        server = env.Server(case)
        try:
            server.start("F6", duration=180)
            yield case, server, env
        finally:
            if server.child:
                desk.stop(server)
        assert all(r["exit"] == 0 for r in case.reports)
        assert not any(
            r.get("wechat_mock_calls") or r.get("wechat_token_requests") for r in case.reports
        )
