"""Read-only post-smoke status and exact synthetic-root absence; SSH stdin."""

import json
import sqlite3
import stat
import subprocess
import urllib.request
from pathlib import Path

root = Path("/root/apps/studytracker")
backup = Path("/root/backups/studytracker/followup-catalog-20261205-98e94f7e")
journal = json.loads((backup / "journal.json").read_text())
connection = sqlite3.connect("file:/root/apps/studytracker/app.db?mode=ro", uri=True)
connection.execute("PRAGMA query_only=ON")
users, profiles = list(journal["users"]), list(journal["profiles"])
counts = {}
for table, column, values in (
    ("user", "username", users),
    ("student_profile", "full_name", profiles),
    ("task", "student_name", profiles),
):
    placeholders = ",".join("?" for _ in values)
    counts[table] = connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {column} IN ({placeholders})", values
    ).fetchone()[0]
connection.close()


def run(*args):
    return subprocess.check_output(args, cwd=root, text=True).strip()


result = {
    "head": run("git", "rev-parse", "HEAD"),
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
        "UnitFileState",
        "-p",
        "ActiveState",
    ),
    "backup_bytes": (backup / "before.db").stat().st_size,
    "backup_mode": oct(stat.S_IMODE((backup / "before.db").stat().st_mode)),
    "backup_directory_mode": oct(stat.S_IMODE(backup.stat().st_mode)),
    "synthetic_remaining": counts,
    "public_login_http": urllib.request.urlopen(
        "https://studytracker.xin/login", timeout=20
    ).status,
}
assert not any(counts.values())
assert result["head"] == "98e94f7ee7ce9aee84742c04a8b66cd3ce0a1a7a"
assert "ActiveState=active" in result["service"] and "SubState=running" in result["service"]
assert "UnitFileState=disabled" in result["timer"] and "ActiveState=inactive" in result["timer"]
assert result["backup_mode"] == "0o600" and result["backup_directory_mode"] == "0o700"
assert result["public_login_http"] == 200
print(json.dumps(result, indent=2))
