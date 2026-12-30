"""Run named tests in the portable synthetic export.

Unlike portable/units.py this also exports product files which Git does not track yet.
Usage: run.sh units tests.test_name [tests.test_other ...]
"""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "portable"))
import isolated  # noqa: E402
import units as portable  # noqa: E402

ROOT = isolated.D
RUNNER = "docs/reviews/practice-web-batch1-20261126/run_tests.py"


def untracked():
    names = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT, text=True
    ).split("\0")
    return [n for n in names if isolated.SOURCES.fullmatch(n)]


def inputs(root):
    files = tracked(root)
    files.update((n, isolated.sha(isolated.checked(root / n))) for n in untracked())
    return files


tracked = isolated.inputs
portable.inputs = inputs


def tree_with_tests(folder):
    """The export of the product with the test modules and the scripts they import."""
    tree = Path(folder) / "candidate"
    portable.export(tree)
    for path in [
        ROOT / RUNNER,
        ROOT / "desktop/src/main/session.ts",
        ROOT / "scripts/create_exam_integrity_tables.py",
        ROOT / "scripts/create_mock_exam_paper_tables.py",
        ROOT / "scripts/create_mock_exam_replacement_table.py",
        ROOT / "scripts/check_listening_recordings.py",
        *(ROOT / "tests").glob("*.py"),
        *(ROOT / "tests/helpers").glob("*.js"),
    ]:
        target = tree / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    runpy.run_path(str(tree / "tests/desktop_exam_fixture.py"))["corrections"](tree)
    return tree


def main():
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        tree = tree_with_tests(folder)
        return subprocess.run(
            [sys.executable, "-IB", RUNNER, *sys.argv[1:]], cwd=tree, timeout=170
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
