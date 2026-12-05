"""Run the relevant CI suites and preserve exact commands and exit codes."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
workflow = (ROOT / ".github/workflows/ci.yml").read_text()
planner = workflow.split("  task-planner:", 1)[1].split("  lint:", 1)[0]
commands = [
    shlex.split(line.strip()[5:])
    for line in planner.splitlines()
    if line.strip().startswith("run: python -m unittest")
]
commands.append(
    [
        "python",
        "-m",
        "unittest",
        "tests.test_task_planner_recovery_e2e",
        "tests.test_task_planner_recovery_student_contract_e2e",
        "-v",
    ]
)
summary = []
for label, command in zip(("python-planner", "python-recovery"), commands, strict=True):
    command[0] = sys.executable
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=dict(os.environ, TZ="UTC", PYTHONDONTWRITEBYTECODE="1"),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (OUT / (label + ".log")).write_text(result.stdout)
    summary.append({"label": label, "command": command, "exit_code": result.returncode})
    print(label, "exit", result.returncode, flush=True)
    print(result.stdout[-1200:], flush=True)
(OUT / "validation-commands.json").write_text(json.dumps(summary, indent=2) + "\n")
raise SystemExit(any(row["exit_code"] for row in summary))
