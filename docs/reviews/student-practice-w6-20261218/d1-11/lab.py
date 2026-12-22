"""Use only the pinned D1.7 isolation code. Rebuild the private export from this tree."""

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import manifest

HERE, ROOT = manifest.HERE, manifest.ROOT
BASE, ORIGINAL = manifest.baseline()
REFERENCE = json.loads((HERE / "inherited.json").read_text())
D110 = Path(REFERENCE["desktop"]) / HERE.parent.relative_to(ROOT) / "d1-10"
source = json.loads((D110 / "inherited.json").read_text())
D19 = Path(source["desktop"]) / HERE.parent.relative_to(ROOT) / "d1-9"
assert manifest.sha(D19 / "files.json") == source["sourceManifest"]
assert (
    manifest.sha(D19 / "inherited.json")
    == json.loads((D19 / "files.json").read_bytes())["files"][
        str((D19 / "inherited.json").relative_to(D19.parents[3]))
    ]["sha256"]
)
source = json.loads((D19 / "inherited.json").read_text())
D18 = Path(source["desktop"]) / HERE.parent.relative_to(ROOT) / "d1-8"
assert manifest.sha(D18 / "files.json") == source["sourceManifest"]
assert (
    manifest.sha(D18 / "inherited.json")
    == json.loads((D18 / "files.json").read_text())["files"][
        str((D18 / "inherited.json").relative_to(D18.parents[3]))
    ]["sha256"]
)
OLD = (
    Path(json.loads((D18 / "inherited.json").read_text())["desktop"])
    / HERE.parent.relative_to(ROOT)
    / "d1-7"
)
assert (
    manifest.sha(OLD / "files.json")
    == json.loads((D18 / "inherited.json").read_text())["sourceManifest"]
)
for name, entry in json.loads((OLD / "files.json").read_bytes())["files"].items():
    assert manifest.sha(OLD.parents[3] / name) == entry["sha256"]
sys.path.append(str(OLD))
import candidate as prev  # noqa: E402

PATCHES = json.loads((HERE / "pins.json").read_text())
DESKTOP_PATCH = PATCHES.get("changes", {})


def sources():
    assert ROOT == Path("/ORIGINAL_TREE/d1-11")
    assert manifest.git("branch", "--show-current").strip() == "codex/sage-d111-desk-20261221"
    assert not any(os.path.lexists(ROOT / name) for name in (".env", "instance", "app.db"))
    compiled = {p.name: manifest.sha(p) for p in (ROOT / "desktop/dist/main").glob("*.js")}
    assert prev.digest(json.dumps(compiled, sort_keys=True).encode()) == PATCHES["compiled"]
    pins = {**ORIGINAL, **DESKTOP_PATCH}
    assert all(manifest.sha(ROOT / k) == v for k, v in pins.items())
    names = manifest.git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")
    files = {n: manifest.sha(ROOT / n) for n in names if prev.SOURCES.fullmatch(n)}
    ui = REFERENCE["temporaryUiAssets"]
    assert not files.keys() & ui.keys()
    files.update(ui)
    assert len(files) == PATCHES["count"] and len(ui) == 5
    assert prev.digest(json.dumps(files, sort_keys=True).encode()) == PATCHES["export"]
    return files, ui


def export(dest, ref, worktree):
    assert ref == BASE and not worktree and dest.is_relative_to(Path(os.environ["TMPDIR"]))
    dest.mkdir(mode=0o700)
    files, ui = sources()
    for name, value in files.items():
        raw = ((prev.PWA if name in ui else ROOT) / name).read_bytes()
        assert prev.digest(raw) == value
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return "D1.11 worktree@" + BASE[:8]


@contextmanager
def candidate(report):
    frozen = prev.verify()
    files, ui = sources()
    assert all(frozen[name] == sha for name, sha in ui.items())
    report["desktopPatch"] = DESKTOP_PATCH
    report["productFiles"] = len(files)
    report["worktreeDigest"] = prev.digest(json.dumps(files, sort_keys=True).encode())
    sys.path.insert(0, str(prev.PWA / prev.SUITE / "2g"))
    from journey_check import FLAGS, AppOnly, desk, env, shelf, study

    env.claim_https_environment()
    env.interrupt_on_signals()
    assert env.ROOT == prev.PWA and desk.BASE == BASE

    class DesktopLab(AppOnly):
        def spawn(self, mode, *extra, db=None, port=None):
            if mode == "serve":
                assert port and 1024 <= port <= 65535
                # Only B may use the desktop. A has PWA membership only.
                ids = self.ids()
                assert ids["a"] != ids["b"] and ids["b"] > 1
                self.flags.extend(
                    [
                        "PRACTICE_DESKTOP_ENABLED=1",
                        f"PRACTICE_DESKTOP_HOSTS=127.0.0.1:{port}",
                        f"PRACTICE_DESKTOP_USER_IDS={ids['b']}",
                    ]
                )
            return super().spawn(mode, *extra, db=db, port=port)

    with (
        patch.object(env.isolated_env, "export_tree", export),
        patch.dict(env.PRESETS, F6=(True, ("a",), True, False)),
        shelf.candidate(None, report, DesktopLab, "lab") as case,
    ):
        assert all(prev.digest((case.tree / n).read_bytes()) == h for n, h in files.items())
        assert not any(item.is_symlink() for item in case.tree.rglob("*"))
        case.seed(timeout=100)
        if report["mode"] in ("reading", "listening", "words"):
            import seed_practice

            seed_practice.seed(case, env, report["mode"], ROOT, OLD)
        else:
            import pair

            pair.materials(case.tree, report["trackSeconds"], report["mode"] == "bulk")
            (case.data / "mode").write_text(report["mode"])
            output = case.data / "pair.json"
            case.run("probe", "--probe", str(HERE / "pair.py"), "--out", str(output), timeout=60)
            assert json.loads(output.read_text())["pair"]["created"]
        case.history = case.study = 1
        study.preset(case)
        assert all(f"PRACTICE_APP_{key}_V2_ENABLED=1" in case.flags for key in FLAGS)
        assert "PRACTICE_DESK_USER_IDS=" in case.flags
        assert "PRACTICE_QR_LOGIN_ENABLED=0" in case.flags
        assert f"PRACTICE_PWA_USER_IDS={case.ids()['a']}" in case.flags
        report["disjointDesktopAndPwaStudents"] = True
        assert not any("DESKTOP" in f for f in case.flags)
        server = env.Server(case)
        try:
            server.start("F6", duration=report["serviceLimit"])
            yield case, server, env
        finally:
            if server.child:
                desk.stop(server)
        assert (
            len(case.reports)
            == (2 if report["mode"] in ("reading", "listening") else 3)
            + len(report["outages"])
            + report["unlocks"]
        )
        assert all(
            r["exit"] == 0 and not r.get("wechat_mock_calls") and not r.get("wechat_token_requests")
            for r in case.reports
        )
    assert sources() == (files, ui)
