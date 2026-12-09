#!/usr/bin/env python3
"""Read-only source validation; tests and generated output stay outside source."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    report = Path(__file__).resolve().parent
    compiler = Path(
        "/Applications/wechatwebdevtools.app/Contents/Resources/"
        "app.asar.unpacked/node_modules/wcc-exec"
    )
    results = []

    def run(command, cwd):
        completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
        results.append(
            {
                "command": command,
                "cwd": str(cwd),
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )

    with tempfile.TemporaryDirectory(prefix="reading-study-client-check-") as temp:
        verification = Path(temp)
        (verification / "miniprogram").symlink_to(source / "miniprogram", target_is_directory=True)
        shutil.copytree(report / "tests", verification / "tests")
        tests = sorted(
            str(p.relative_to(verification)) for p in (verification / "tests").glob("*.js")
        )
        run(["node", "--test", *tests], verification)

    targets = [
        "miniprogram/pages/parent/task-detail/index.js",
        "miniprogram/pages/student/home/index.js",
        "miniprogram/pages/student/task/index.js",
    ]
    for target in targets:
        run(["node", "--check", target], source)
    wxml = sorted(str(p.relative_to(source)) for p in (source / "miniprogram").rglob("*.wxml"))
    wxss = sorted(str(p.relative_to(source)) for p in (source / "miniprogram").rglob("*.wxss"))
    for file in wxml:
        run([str(compiler / "wcc"), "-o", "/dev/null", file], source)
    run([str(compiler / "wcsc"), "-lc", "-o", "/dev/null", *wxss], source)
    failed = sum(result["returncode"] != 0 for result in results)
    output = {
        "source": str(source),
        "javascript": len(targets),
        "wxml": len(wxml),
        "wxss": len(wxss),
        "failed_commands": failed,
        "results": results,
    }
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in output.items() if key != "results"}))
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    main()
