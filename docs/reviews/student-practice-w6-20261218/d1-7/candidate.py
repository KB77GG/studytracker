"""D1.7 worktree with pinned 2H UI assets and isolation helpers. No import of the application in this process."""

import hashlib
import json
import os
import re
import runpy
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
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
    r"(?:app|config|models(?:_followup|_reading_study_tasks|_task_planner)?|dictation_answers|"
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


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def sources():
    assert ROOT == Path("/ORIGINAL_TREE/d1-7")
    assert git("-C", ROOT, "rev-parse", "HEAD").decode().strip() == BASE
    assert git("-C", ROOT, "branch", "--show-current").strip() == b"codex/sage-d17-exam-20261221"
    assert not any(os.path.lexists(ROOT / name) for name in (".env", "instance", "app.db"))
    names = git("-C", ROOT, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    paths = {name for name in names.decode().split("\0") if SOURCES.fullmatch(name)}
    raw = (HERE / "inherited.json").read_bytes()
    assert digest(raw) == "323edd25138c4db26baf370a0a78cd27b853a03f8deeaae0cfa9387b2035d0ce"
    inherited = json.loads(raw)
    ui = inherited["temporaryUiAssets"]
    assert len(ui) == 5 and not (paths & ui.keys())
    assert not any(os.path.lexists(ROOT / name) for name in ui)
    original = {
        n for n in inherited["sourceFiles"] if not n.startswith(("desktop/", "tests/", "docs/"))
    }
    assert len(original) == 81 and original <= paths
    required = {
        "app.py",
        "models.py",
        "api/__init__.py",
        "api/practice_desktop.py",
        "api/desktop_reading.py",
        "api/desktop_listening.py",
        "api/desktop_words.py",
        "services/desktop_words.py",
        "services/desktop_word_audio.py",
        "services/desktop_word_media.py",
        "static/js/desktop_words.js",
        "services/desktop_listening.py",
        "services/desktop_paper.py",
        "services/desktop_listening_template.py",
        "static/js/desktop_listening.js",
        "services/desktop_reading_template.py",
        "services/practice_channel.py",
        "templates/login.html",
        "templates/practice/desktop_closed.html",
        "static/js/practice_account.js",
    }
    assert required <= paths
    files = {}
    for name in sorted(paths | ui.keys()):
        source = (PWA if name in ui else ROOT) / name
        assert source.resolve() == source and source.is_file()
        files[name] = digest(source.read_bytes())
        if name in ui:
            assert files[name] == ui[name]
    return files, ui


def export(dest, ref, worktree):
    """Read the current D1.7 files, including untracked modules. No HEAD fallback."""
    assert ref == BASE and not worktree and dest.is_relative_to(Path(os.environ["TMPDIR"]))
    files, ui = sources()
    dest.mkdir(mode=0o700)
    for name, expected in files.items():
        raw = ((PWA if name in ui else ROOT) / name).read_bytes()
        assert digest(raw) == expected
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        assert digest(path.read_bytes()) == expected
    return "D1.7 worktree@" + BASE[:8]


@contextmanager
def candidate(report):
    frozen = verify()
    files, ui = sources()
    assert all(frozen[name] == sha for name, sha in ui.items())
    report["productFiles"] = len(files)
    report["worktreeDigest"] = digest(json.dumps(files, sort_keys=True).encode())
    report["temporaryUiAssets"] = len(ui)
    sys.path.insert(0, str(PWA / SUITE / "2g"))
    from journey_check import FLAGS, AppOnly, desk, env, shelf, study

    env.claim_https_environment()
    env.interrupt_on_signals()
    assert env.ROOT == PWA and desk.BASE == BASE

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
        assert all(digest((case.tree / n).read_bytes()) == h for n, h in files.items())
        assert not any(item.is_symlink() for item in case.tree.rglob("*"))
        case.seed(timeout=100)
        # Two open assignments of the same unit and a whole test that must stay closed.
        kind = report["subject"]
        if kind == "exam":
            fixture = runpy.run_path(str(ROOT / "tests/desktop_exam_fixture.py"))
            fixture["corrections"](case.tree)
            fixture["papers"](case.tree / "static", 4)
            output = case.data / "exam.json"
            case.run("probe", "--probe", str(HERE / "exam.py"), "--out", str(output), timeout=60)
            assert json.loads(output.read_text())["exam"]["created"]
        elif kind == "words":
            output = case.data / "due.json"
            name = "sound" if report["sound"] else "due"
            case.run("probe", "--probe", str(HERE / f"{name}.py"), "--out", str(output), timeout=60)
            result = json.loads(output.read_text())[name]
            assert result["due"] == 1
            if report["sound"]:
                assert result["clips"] == 3
                report["syntheticSpeech"] = result
                if not report["online"]:
                    cache = case.data / "uploads/tts_cache"
                    (due,) = cache.glob("*_dict_derive_*.mp3")
                    assert env.inside(due, case.data) and not due.is_symlink()
                    due.rename(due.with_suffix(".held"))

        else:
            fixture = runpy.run_path(str(ROOT / f"tests/desktop_{kind}_fixture.py"))
            target = case.tree / f"static/{kind}_tests" / (fixture["TEST"] + ".json")
            assert env.inside(target, case.tree) and not target.is_symlink()
            target.parent.mkdir(exist_ok=True)
            target.write_text(json.dumps(fixture["paper"]()))
            if kind == "listening":
                # The unchanged grader requires the correction index even for an
                # unrelated paper. Supply schema-only synthetic rows for other IDs.
                corrections = (
                    case.tree / "data/cambridge_content_corrections/listening_answers.json"
                )
                assert env.inside(corrections, case.tree) and not os.path.lexists(corrections)
                corrections.parent.mkdir(parents=True, exist_ok=True)
                counts = {"ielts4_test1": ["11"], "ielts6_test1": ["7", "19", "32"]}
                assert fixture["TEST"] not in counts
                corrections.write_text(
                    json.dumps(
                        {
                            "tests": {
                                k: {"questions": {i: {"answer": "unrelated"} for i in ids}}
                                for k, ids in counts.items()
                            }
                        }
                    )
                )
                audio = case.tree / "static/listening" / fixture["AUDIO"]
                assert env.inside(audio, case.tree) and not os.path.lexists(audio)
                audio.parent.mkdir(exist_ok=True)
                audio.write_bytes(fixture["tone"]())
                report["syntheticTone"] = {
                    "seconds": 18,
                    "nonSilent": True,
                    "muteAudioSwitch": True,
                }
            db = case.data / "app.sqlite"
            assert env.inside(db, case.data) and db.is_file() and not db.is_symlink()
            tasks = case.seed_manifest["pwa1"]["tasks"]["b"]
            with closing(sqlite3.connect(db)) as con:
                assert (
                    con.execute(
                        "UPDATE task SET question_ids=NULL WHERE id=?", (tasks["listening"]["id"],)
                    ).rowcount
                    == 1
                )
                for key, scope in (("reading", 2), ("reading_p1", None), ("reading_p3", 2)):
                    assert (
                        con.execute(
                            "UPDATE task SET reading_access_token=NULL, reading_passage_number=? WHERE id=?",
                            (scope, tasks[key]["id"]),
                        ).rowcount
                        == 1
                    )
                    if kind == "listening":
                        fields = json.dumps({"listening_section_number": scope}) if scope else None
                        assert (
                            con.execute(
                                "UPDATE task SET reading_test_id=NULL, reading_passage_number=NULL, grading_mode='image',"
                                "category='雅思-听力-整套',detail='合成听力作业',listening_resource_type='cambridge_test',"
                                "listening_exercise_id=?, listening_access_token=NULL,question_ids=? WHERE id=?",
                                (fixture["TEST"], fields, tasks[key]["id"]),
                            ).rowcount
                            == 1
                        )
                con.commit()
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
            server.start("F6", duration=180)
            yield case, server, env
        finally:
            if server.child:
                desk.stop(server)
        assert len(case.reports) == (
            (6 if report["online"] else 7)
            if kind == "exam"
            else 5
            if report["sound"]
            else (4 if report["online"] else 5)
            + (1 if report["online"] else 2) * int(kind == "words")
        ) and all(r["exit"] == 0 for r in case.reports)
        assert not any(
            r.get("wechat_mock_calls") or r.get("wechat_token_requests") for r in case.reports
        )
    assert sources() == (files, ui)
