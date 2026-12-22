"""Export the isolated server and run selected tests against synthetic data only."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lab import BASE, ROOT, export, prev  # noqa: E402


def main():
    prev.verify()
    runner = "docs/reviews/practice-web-batch1-20261126/run_tests.py"
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        tree = Path(folder) / "candidate"
        export(tree, BASE, False)
        for n in [
            runner,
            "scripts/create_exam_integrity_tables.py",
            *[str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("*.py")],
        ]:
            assert (ROOT / n).resolve() == ROOT / n
            (tree / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / n, tree / n)
        import runpy

        runpy.run_path(str(tree / "tests/desktop_exam_fixture.py"))["corrections"](tree)
        assert not any((tree / k).exists() for k in (".env", "app.db", "instance"))
        shutil.copyfile(HERE / "boundaries.py", tree / "tests/test_d110_boundaries.py")
        selected = [
            "tests.test_" + name
            for name in (
                "d110_boundaries",
                "practice_desktop_exam_app",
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
                "mock_exam_review_workflow",
                "mock_exam_student_review",
                "mock_exam_template_isolation",
                "practice_desk_v2",
                "practice_channel_isolation_app",
                "practice_desktop_readonly_app",
            )
        ]
        result = subprocess.run(
            [sys.executable, "-IB", runner, *selected],
            cwd=tree,
            text=True,
            capture_output=True,
            timeout=120,
        )
        for line in (result.stdout + "\n" + result.stderr).splitlines():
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
        assert "network calls=0" in result.stdout and "Ran 0 tests" not in result.stderr
        assert not result.returncode
    assert not tree.exists()


if __name__ == "__main__":
    main()
