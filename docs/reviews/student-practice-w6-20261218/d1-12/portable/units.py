"""Export the isolated server and run selected tests against synthetic data only."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from isolated import D as ROOT  # noqa: E402
from isolated import checked, inputs, sha


def export(tree):
    assert tree.resolve().is_relative_to(Path(os.environ["TMPDIR"])) and not tree.exists()
    digests = inputs(ROOT)
    # Selected tests inspect the tracked defaults in a fresh directory only.
    # Never copy a local config or load it as the running application config.
    for n, h in digests.items():
        dst = tree / n
        dst.parent.mkdir(exist_ok=True, parents=True)
        contents = checked(ROOT / n)
        assert sha(contents) == h
        dst.write_bytes(contents)
    defaults = subprocess.check_output(["git", "show", "HEAD:config.py"], cwd=ROOT)
    (tree / "config.py").write_bytes(defaults)
    digests["config.py"] = sha(defaults)
    print("SYNTHETIC_EXPORT", len(digests), sha(json.dumps(digests, sort_keys=True).encode()))


def main():
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode
    runner = "docs/reviews/practice-web-batch1-20261126/run_tests.py"
    tmp = Path(os.environ["TMPDIR"]).resolve()
    assert tmp.parent.parent == Path("/tmp").resolve() and tmp.parent.name.startswith("sage-qa.")
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        tree = Path(folder) / "candidate"
        export(tree)
        for n in [
            runner,
            "scripts/create_exam_integrity_tables.py",
            "scripts/create_mock_exam_paper_tables.py",
            "scripts/create_mock_exam_replacement_table.py",
            "scripts/check_listening_recordings.py",
            *[
                f
                for f in subprocess.check_output(
                    ["git", "ls-files", "-z", "tests"], cwd=ROOT, text=True
                ).split("\0")
                if Path(f).match("tests/*.py") or Path(f).match("tests/helpers/*.js")
            ],
        ]:
            assert (ROOT / n).resolve() == ROOT / n
            (tree / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / n, tree / n)
        import runpy

        runpy.run_path(str(tree / "tests/desktop_exam_fixture.py"))["corrections"](tree)
        assert not any((tree / k).exists() for k in (".env", "app.db", "instance"))
        shutil.copyfile(HERE / "boundaries.py", tree / "tests/test_d111_boundaries.py")
        selected = [
            "tests.test_" + name
            for name in (
                "d111_boundaries",
                "practice_desktop_exam_app",
                "mock_exam_replacement_desktop",
                "practice_desktop_reading_app",
                "practice_desktop_listening_app",
                "practice_desktop_words_app",
                "practice_reading_v2",
                "practice_listening_v2",
                "word_study_v2_app",
                "exam_integrity_service",
                "exam_integrity_routes",
                "mock_exam_runtime",
                "mock_exam_runtime_routes",
                "mock_exam_paper_check",
                "mock_exam_arrivals",
                "mock_exam_duplicates",
                "mock_exam_review_workflow",
                "mock_exam_student_review",
                "mock_exam_template_isolation",
                "practice_desk_v2",
                "practice_history",
                "study_desk_recent",
                "practice_review_v2",
                "practice_channel_isolation_app",
                "practice_desktop_readonly_app",
            )
        ]
        import ast

        daily = ast.parse((tree / "tests/test_task_daily_desk.py").read_text())
        skip = "test_intensive_zero_based_sentences_and_writing_roundtrip"
        (group,) = [
            k for k in daily.body if isinstance(k, ast.ClassDef) and k.name == "DailyDeskTest"
        ]
        names = [
            m.name
            for m in group.body
            if isinstance(m, ast.FunctionDef) and m.name.startswith("test_")
        ]
        assert skip in names
        print("EXCLUDED_REQUIRES_WRITING_LIBRARY", skip)
        selected.extend("tests.test_task_daily_desk.DailyDeskTest." + k for k in names if k != skip)
        # Each part has its own process, database and tree. All at once they keep the wait short.
        apps = [n for n in selected if n.endswith(("_app", "boundaries"))]
        exams = [n for n in selected if "_exam_" in n and n not in apps]
        rest = [n for n in selected if n not in apps + exams]

        def run(names):
            own = tempfile.mkdtemp(dir=folder)
            shutil.copytree(tree, own, dirs_exist_ok=True)
            return subprocess.run(
                [sys.executable, "-IB", runner, *names],
                cwd=own,
                text=True,
                capture_output=True,
                timeout=240,
            )

        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(run, (rest, exams, apps)))
        for line in "\n".join(r.stdout + "\n" + r.stderr for r in results).splitlines():
            if "... skipped " in line:
                print(line[:155])
            if line.startswith(
                (
                    "Ran ",
                    "OK",
                    "FAIL",
                    "ERROR",
                    "PRIVATE_CONFIG_OK",
                    "  File ",
                    "AssertionError",
                    "TypeError",
                    "ImportError",
                    "ModuleNotFoundError",
                    "NameError",
                    "AttributeError",
                    "KeyError",
                    "ValueError",
                    "FileNotFoundError",
                )
            ):
                print(line[:170])
        for result in results:
            assert "network calls=0" in result.stdout and "Ran 0 tests" not in result.stderr
            assert not result.returncode
    assert not tree.exists()


if __name__ == "__main__":
    main()
