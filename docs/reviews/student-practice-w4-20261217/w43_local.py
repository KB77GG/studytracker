"""Run the original W4 gates on a disposable archive overlaid with this local patch."""

import argparse
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILES = (
    "api/practice_history.py",
    "app.py",
    "miniprogram/pages/student/qr-login/index.js",
    "miniprogram/pages/student/qr-login/index.wxml",
    "services/jijing_attempts.py",
    "services/jijing_draft.py",
    "services/practice_feedback.py",
    "services/practice_access.py",
    "services/practice_materials.py",
    "templates/listening/jijing_part.html",
    "templates/listening/jijing_record.html",
    "tests/test_cambridge_self_practice_app.py",
    "tests/test_jijing_attempt_history_app.py",
    "tests/test_jijing_page_drafts.js",
    "tests/test_practice_qr_login_client.js",
)


def snapshot(work, legacy=False):
    ref = "c070463fc7974dcc30d417c51440566bb206361b" if legacy else "HEAD"
    root = work / ("old" if legacy else "archive")
    root.mkdir()
    with subprocess.Popen(["git", "archive", ref], stdout=subprocess.PIPE) as archive:
        subprocess.run(["tar", "-xf", "-", "-C", str(root)], stdin=archive.stdout, check=True)
        if archive.wait() or (root / ".env").exists() or (root / "app.db").exists():
            raise RuntimeError("Archive refused")
    if legacy:
        return root
    for name in FILES:
        source = ROOT / name
        if source.resolve() != source or (root / name).resolve() != root / name:
            raise RuntimeError("Unexpected symlink")
        shutil.copyfile(source, root / name)
    return root


def compatibility(root, browser):
    # Generate a separate driver inside the disposable snapshot. Keep all gates unchanged.
    folder = root / HERE.relative_to(ROOT)
    server = (folder / "qr_e2e.py").read_text().replace('"qr_e2e.cjs"', '"compat.cjs"')
    (folder / "compat.py").write_text(server)
    source = (folder / "qr_e2e.cjs").read_text()
    helpers = source[: source.index("async function shot(")]
    (folder / "compat.cjs").write_text(helpers + (HERE / "w43_compat.cjs").read_text())
    return subprocess.run(
        [sys.executable, "-B", str(folder / "compat.py")],
        cwd=root,
        env=dict(os.environ, W43_BROWSER=browser),
        timeout=90,
    ).returncode


def upgrade(root, work):
    old = snapshot(work, legacy=True)
    for mode, cwd in (("seed", old), ("upgrade", root), ("restart", root), ("rollback", old)):
        subprocess.run(
            [sys.executable, "-B", str(HERE / "w43_legacy.py"), mode], cwd=cwd, check=True
        )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("w41", "w42", "w43", "compat", "upgrade"))
    parser.add_argument("--browser", choices=("chrome", "webkit"), default="chrome")
    args = parser.parse_args()
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix="w43-local-") as tmp:
        work = Path(tmp).resolve()
        root = snapshot(work)
        if args.suite == "upgrade":
            return upgrade(root, work)
        if args.suite == "compat":
            return compatibility(root, args.browser)
        if args.suite == "w43":
            suite = runpy.run_path(str(HERE / "codex_w4_3_recheck.py"))
            return suite["evaluate"](suite["observe"](root, work, args.browser))
        if args.browser != "chrome":
            parser.error("The older gates require Chrome")
        os.environ["W4_BROWSER_CHANNEL"] = "chrome"
        name = "codex_w4_recheck.py" if args.suite == "w41" else "codex_w4_2_recheck.py"
        return runpy.run_path(str(HERE / name))["check"](root, work)


if __name__ == "__main__":
    raise SystemExit(main())
