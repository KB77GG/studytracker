"""Only persist the redacted report after cleanup. Run selected scenarios serially."""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
assert __debug__ and Path.cwd() == HERE.parents[3] and sys.flags.isolated
modes = ("desk", "reading", "listening", "words")
variants = set(modes) | {"words-correct"} | {m + "-reduced" for m in modes}
assert sys.argv[1:] and set(sys.argv[1:]) <= variants
for case in sys.argv[1:]:
    mode, _, variant = case.partition("-")
    command = ["/bin/bash", str(HERE / "run.sh"), "--" + mode]
    if variant:
        command.append("--" + variant)
    if variant != "reduced":
        command.append("--visual")
    report = None
    cleanup = False
    root = None
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=Path.cwd()
    ) as process:
        for line in process.stdout:
            if line.startswith("D111_PASS "):
                report = json.loads(line.split(" ", 1)[1])
            elif line.startswith("D111_PRIVATE_DB "):
                root = Path(line.strip().split(" ", 1)[1]).parents[3]
                assert root.name.startswith("spd17.") and root.parent == Path("/private/tmp")
                print("D111_START", case, flush=True)
            elif line.strip() == "D111_CLEAN_EXIT":
                cleanup = True
            else:
                print(line.strip()[:300], flush=True)
    assert root and not root.exists() and cleanup and process.returncode == 0
    assert report and report["mode"] == mode and report["cleanup"]["lab"]["ok"]
    report["variant"] = variant or "normal"
    dest = HERE / ("evidence-" + case + ".json")
    assert dest.resolve() == dest
    dest.write_text(json.dumps(dict(report, removed=True), ensure_ascii=False, indent=2) + "\n")
    print(
        "D111_RECORDED",
        case,
        report["wallSeconds"],
        report["outages"],
        report["events"],
        flush=True,
    )
