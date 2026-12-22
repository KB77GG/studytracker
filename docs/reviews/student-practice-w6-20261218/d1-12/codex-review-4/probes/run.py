"""Observation harness for the D1.12 source checkout. No product or test files are changed."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROBES = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
HERE = ROOT / "docs/reviews/student-practice-w6-20261218/d1-12/acceptance"


def inside():
    import runpy

    env = runpy.run_path(str(HERE / "units.py"))
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        tree = env["tree_with_tests"](folder)
        for name in ["web_probe4.py", "race4.py", "audio4.py"]:
            shutil.copyfile(PROBES / name, tree / "tests" / name)
        cmd = [
            sys.executable,
            "-IB",
            env["RUNNER"],
            "tests.web_probe4.Probe",
            "tests.web_probe4.Publish",
            "tests.web_probe4.Busy",
            "tests.race4.Web",
            "tests.audio4.Audio4",
        ]
        subprocess.run(cmd, cwd=tree, check=True, timeout=120)
        subprocess.run(
            ["node", str(PROBES / "save.cjs"), str(tree / "static/js/practice_shell.js")],
            cwd=tree,
            check=True,
            timeout=15,
        )


def main():
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        sys.exit("Use the repository's virtualenv interpreter with -IB.")
    if not (HERE / "units.py").is_file() or any(
        os.path.lexists(ROOT / name) for name in (".env", "instance", "app.db")
    ):
        sys.exit("Use a fresh D1.12 detached checkout only.")
    if len(sys.argv) != 1:
        sys.exit("No arguments expected.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="sage-qa.", dir=str(Path("/tmp").resolve())) as td:
        root = Path(td)
        for name in ["home", "temp"]:
            (root / name).mkdir()
        env = dict(
            HOME=str(root / "home"),
            TMPDIR=str(root / "temp"),
            PATH=os.environ["PATH"],
            LC_ALL="C",
            PYTHONUTF8="1",
            GIT_OPTIONAL_LOCKS="0",
            PYTHONDONTWRITEBYTECODE="1",
        )
        step = "import runpy,sys; runpy.run_path(sys.argv[1])['inside']()"
        subprocess.run(
            [sys.executable, "-IBu", "-c", step, str(PROBES / "run.py")],
            env=env,
            cwd=ROOT,
            check=True,
            timeout=160,
        )
    print("OBSERVATIONS_COMPLETE. Read the values. An OK here is not a release verdict.")


if __name__ == "__main__":
    main()
