"""Run named test files from this folder (or tests/) in the portable synthetic export.

Unlike portable/units.py this also exports product files which Git does not track yet.
Usage: run.sh units probes.py [more.py ...] | run.sh units tests.test_name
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


def main():
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        tree = Path(folder) / "candidate"
        portable.export(tree)
        for path in [
            ROOT / RUNNER,
            ROOT / "scripts/create_exam_integrity_tables.py",
            *(ROOT / "tests").glob("*.py"),
        ]:
            target = tree / path.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        runpy.run_path(str(tree / "tests/desktop_exam_fixture.py"))["corrections"](tree)
        modules = []
        for name in sys.argv[1:]:
            if name.endswith(".py"):
                shutil.copyfile(HERE / name, tree / "tests" / ("test_d112_" + name))
                name = "tests.test_d112_" + name[:-3]
            modules.append(name)
        return subprocess.run(
            [sys.executable, "-IB", RUNNER, *modules], cwd=tree, timeout=170
        ).returncode


raise SystemExit(main())
