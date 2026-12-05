"""Read-only code, HTTP and service verification; run via SSH stdin."""

import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

root = Path("/root/apps/studytracker")
expected = sys.argv[1]


def run(*args):
    return subprocess.check_output(args, cwd=root, text=True).strip()


files = (
    "api/task_planner.py",
    "services/task_planner_retire.py",
    "scripts/retire_task_planner.py",
    "scripts/run_task_planner.py",
    "templates/base.html",
    "templates/tasks.html",
    "services/followup_assign.py",
    "services/task_daily_desk.py",
    "static/js/followup_assign.js",
)
head = run("git", "rev-parse", "HEAD")
assert head == expected, "Unexpected deployed revision"
assert (
    run("git", "status", "--porcelain", "--untracked-files=no") == ""
), "Tracked production modifications"
result = {
    "head": head,
    "tracked_clean": True,
    "file_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files},
    "service": run(
        "systemctl",
        "show",
        "studytracker",
        "-p",
        "ActiveState",
        "-p",
        "SubState",
        "-p",
        "NRestarts",
    ),
    "timer": run(
        "systemctl",
        "show",
        "studytracker-task-planner.timer",
        "-p",
        "ActiveState",
        "-p",
        "SubState",
        "-p",
        "UnitFileState",
    ),
    "runner": json.loads(
        run(str(root / ".venv/bin/python"), "scripts/run_task_planner.py", "--dry-run")
    ),
}
assert result["runner"]["retired"] is True and result["runner"]["published"] == 0
assert "ActiveState=active" in result["service"] and "SubState=running" in result["service"]
config = (root / "gunicorn.conf.py").read_text()
result["runtime_config"] = {
    key: next(line.strip() for line in config.splitlines() if line.startswith(key + " ="))
    for key in ("bind", "workers", "worker_class", "threads")
}
assert result["runtime_config"] == {
    "bind": 'bind = "127.0.0.1:5002"',
    "workers": "workers = 1",
    "worker_class": 'worker_class = "gthread"',
    "threads": "threads = 6",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect)
result["http"] = []
for base in ("http://127.0.0.1:5002", "https://studytracker.xin"):
    for path, code in (
        ("/login", 200),
        ("/followup", 302),
        ("/task-planner", 302),
        ("/api/task-planner/bootstrap", 401),
        ("/api/task-planner/catalog?kind=reading_passage", 401),
        ("/api/followup/board", 401),
        ("/static/js/followup_assign.js", 200),
    ):
        try:
            response = opener.open(base + path, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            row = {"base": base, "path": path, "status": response.code}
            assert response.code == code, row
            if path.endswith(".js"):
                row["sha256"] = hashlib.sha256(response.read()).hexdigest()
                assert row["sha256"] == result["file_sha256"]["static/js/followup_assign.js"]
            result["http"].append(row)
print(json.dumps(result, indent=2, sort_keys=True))
