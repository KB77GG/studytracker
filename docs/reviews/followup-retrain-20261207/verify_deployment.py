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
    "services/task_daily_desk.py",
    "services/task_daily_history.py",
    "services/task_daily_conflicts.py",
    "services/followup_assign.py",
    "static/js/followup_assign.js",
    "api/followup.py",
    "services/vocabulary_error_queue.py",
    "services/vocabulary_error_review.py",
    "services/vocabulary_policy_planning.py",
    "services/vocabulary_mastery.py",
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
assert "UnitFileState=disabled" in result["timer"] and "ActiveState=inactive" in result["timer"]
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
        ("/api/task-planner/catalog?kind=listening_test", 401),
        ("/api/task-planner/catalog?kind=exam_sprint_reading", 401),
        ("/api/task-planner/catalog?kind=exam_sprint_listening", 401),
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
                body = response.read()
                row["sha256"] = hashlib.sha256(body).hexdigest()
                text = body.decode("utf-8")
                assert all(
                    term in text
                    for term in (
                        "九分达人",
                        "exam_sprint_reading",
                        "exam_sprint_listening",
                        "下一页",
                        "offset: offset",
                        "can_repeat",
                        "确认补做这份内容",
                        "if (state.busy) return; markRepeat(pick);",
                    )
                )
                assert row["sha256"] == result["file_sha256"]["static/js/followup_assign.js"]
            result["http"].append(row)
print(json.dumps(result, indent=2, sort_keys=True))
