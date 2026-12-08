"""Verify a deployed commit without opening the production database.

Run locally: python verify_deployment.py --sha FULL_SHA --server-tests --output deployment.json
The SSH payload checks code/runtime and anonymous HTTP only. Optional tests run
in a separate process with memory-only SQLite, no network, and blocked app/config
and heavy inference imports. No credentials or student records enter the output.
"""

import argparse
import ast
import hashlib
import json
import re
import shlex
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

SERVER_ROOT = Path("/root/apps/studytracker")
FILES = (
    "api/__init__.py",
    "api/practice_vocabulary.py",
    "api/practice_vocabulary_review.py",
    "services/practice_vocabulary_http.py",
    "services/practice_vocabulary_review_web.py",
    "services/practice_vocabulary_recovery.py",
    "services/vocabulary_review_timing.py",
    "services/vocabulary_review_selection.py",
    "services/vocabulary_autonomous_review.py",
    "services/vocabulary_mastery.py",
    "services/vocabulary_error_review.py",
    "services/vocabulary_error_queue.py",
    "templates/practice/index_content.html",
    "templates/practice/vocabulary_task.html",
    "static/css/practice_vocabulary.css",
    "static/js/practice_vocabulary_core.js",
    "static/js/practice_vocabulary_events.js",
    "static/js/practice_vocabulary_page.js",
    "static/js/practice_vocabulary_recovery.js",
    "static/js/practice_vocabulary_render.js",
    "static/js/practice_vocabulary_render_details.js",
    "static/js/practice_vocabulary_review.js",
    "static/js/practice_vocabulary_transport.js",
)

TEST_PAYLOAD = r"""
import importlib.abc
import io
import json
import socket
import sqlite3
import sys
import time
import unittest

class BlockRuntimeImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'app', 'config', 'whisper', 'faster_whisper', 'torch',
            'kokoro', 'kokoro_onnx', 'onnxruntime',
        }:
            raise RuntimeError('Production app/config/inference import is forbidden')
        return None

sys.meta_path.insert(0, BlockRuntimeImports())
blocked = {'file_database': 0, 'network': 0}
connect = sqlite3.connect
def memory_only(database, *args, **kwargs):
    if database != ':memory:':
        blocked['file_database'] += 1
        raise RuntimeError('Only an in-memory synthetic database is permitted')
    return connect(database, *args, **kwargs)
sqlite3.connect = sqlite3.dbapi2.connect = memory_only
def no_network(*args, **kwargs):
    blocked['network'] += 1
    raise RuntimeError('Network is forbidden during isolated acceptance tests')
socket.socket.connect = no_network
socket.socket.connect_ex = no_network
names = ['tests.test_vocabulary_error_calendar', 'tests.test_practice_vocabulary_review_routes']
stream = io.StringIO()
started = time.monotonic()
suite = unittest.defaultTestLoader.loadTestsFromNames(names)
result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
report = {
    'modules': names, 'tests_run': result.testsRun, 'successful': result.wasSuccessful(),
    'failures': [test.id() for test, _ in result.failures],
    'errors': [test.id() for test, _ in result.errors],
    'skipped': len(result.skipped), 'seconds': round(time.monotonic() - started, 3),
    'database': 'memory_only', 'production_app_imported': 'app' in sys.modules,
    'config_imported': 'config' in sys.modules, 'blocked_attempts': blocked,
}
print(json.dumps(report, sort_keys=True))
raise SystemExit(0 if result.wasSuccessful() and result.testsRun == 17 and not any(blocked.values()) else 1)
"""


def run(root, *args):
    return subprocess.check_output(args, cwd=root, text=True, timeout=30).strip()


def properties(root, unit, keys):
    args = ["systemctl", "show", unit]
    for key in keys:
        args.extend(("-p", key))
    return dict(line.split("=", 1) for line in run(root, *args).splitlines())


def runtime_settings(path):
    wanted = {"bind", "workers", "worker_class", "threads"}
    result = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in wanted:
                    result[target.id] = ast.literal_eval(node.value)
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_checks(manifest):
    opener = urllib.request.build_opener(NoRedirect)
    checks = []
    paths = {
        "/login": 200,
        "/practice/vocabulary/review": 401,
        "/api/practice/vocabulary/review/state": 401,
        "/api/practice/vocabulary/review/summary": 401,
    }
    paths.update({"/" + name: 200 for name in FILES if name.startswith("static/")})
    for base in ("http://127.0.0.1:5002", "https://studytracker.xin"):
        for path, expected in paths.items():
            try:
                response = opener.open(base + path, timeout=20)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                row = {"base": base, "path": path, "status": response.code}
                assert response.code == expected, row
                body = response.read(2_000_001)
                assert len(body) <= 2_000_000, "Unexpected HTTP body size"
                if path.startswith("/static/"):
                    row["sha256"] = hashlib.sha256(body).hexdigest()
                    assert row["sha256"] == manifest[path[1:]], "Static asset differs: " + path
                elif path.startswith("/api/"):
                    payload = json.loads(body)
                    assert payload.get("error") == "identity_missing", "Wrong anonymous API guard"
                    row["error"] = "identity_missing"
                    row["private_no_store"] = "no-store" in response.headers.get(
                        "Cache-Control", ""
                    )
                    assert row["private_no_store"], "Private response was cacheable"
                elif path == "/practice/vocabulary/review":
                    text = body.decode("utf-8")
                    assert "identity_missing" in text and "pv-boot" in text
                    assert "practice_vocabulary_review.js" in text
                    row["anonymous_review_boot"] = True
                checks.append(row)
    return checks


def remote_check(args):
    root = SERVER_ROOT
    manifest = json.loads(args.manifest_json)
    assert set(manifest) == set(FILES), "Unexpected file manifest"
    head = run(root, "git", "rev-parse", "HEAD")
    assert head == args.sha, "Unexpected deployed revision"
    assert not run(root, "git", "status", "--porcelain", "--untracked-files=no"), "Tracked changes"
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES}
    assert hashes == manifest, "Deployed file hashes differ from the intended commit"
    service = properties(root, "studytracker", ("ActiveState", "SubState", "NRestarts", "MainPID"))
    assert service["ActiveState"] == "active" and service["SubState"] == "running", "Service down"
    assert int(service["MainPID"]) > 0, "Service main PID is missing"
    proc = Path("/proc") / service["MainPID"]
    assert b"gunicorn" in (proc / "cmdline").read_bytes(), "Unexpected service process"
    children = (proc / "task" / service["MainPID"] / "children").read_text().split()
    worker_count = sum(
        b"gunicorn" in (Path("/proc") / pid / "cmdline").read_bytes() for pid in children
    )
    assert worker_count == 1, "Expected exactly one live gunicorn worker"
    timer = properties(root, "studytracker-task-planner.timer", ("ActiveState", "UnitFileState"))
    assert timer == {
        "ActiveState": "inactive",
        "UnitFileState": "disabled",
    }, "Planner timer enabled"
    runtime = runtime_settings(root / "gunicorn.conf.py")
    assert runtime == {
        "bind": "127.0.0.1:5002",
        "workers": 1,
        "worker_class": "gthread",
        "threads": 6,
    }, "Unexpected gunicorn settings"
    result = {
        "head": head,
        "tracked_clean": True,
        "file_sha256": hashes,
        "service": service,
        "timer": timer,
        "runtime_config": runtime,
        "live_gunicorn_workers": worker_count,
        "http": http_checks(manifest),
        "feature_enabled_verified_by_http_identity_guard": True,
        "production_database_opened": False,
        "production_student_writes": 0,
    }
    if args.server_tests:
        command = [str(root / ".venv/bin/python"), "-B", "-c", TEST_PAYLOAD]
        tested = subprocess.run(command, cwd=root, text=True, capture_output=True, timeout=180)
        # Test output is intentionally limited to counts/test names. Never emit raw stderr.
        try:
            report = json.loads(tested.stdout)
        except ValueError:
            raise RuntimeError(
                "Isolated tests did not emit the expected aggregate report"
            ) from None
        result["isolated_tests"] = report
        assert tested.returncode == 0 and report["successful"], report
    else:
        result["isolated_tests"] = {"run": False}
    assert run(root, "git", "rev-parse", "HEAD") == head, "Deployment changed during verification"
    assert not run(root, "git", "status", "--porcelain", "--untracked-files=no"), "Tracked changes"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--server-tests", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--remote", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--manifest-json", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.sha):
        parser.error("--sha must be a full lowercase commit SHA")
    if args.remote:
        result = remote_check(args)
    else:
        root = Path(__file__).resolve().parents[3]
        manifest = {}
        for name in FILES:
            data = subprocess.check_output(["git", "show", args.sha + ":" + name], cwd=root)
            manifest[name] = hashlib.sha256(data).hexdigest()
        remote_args = [
            str(SERVER_ROOT / ".venv/bin/python"),
            "-B",
            "-",
            "--remote",
            "--sha",
            args.sha,
            "--manifest-json",
            json.dumps(manifest, separators=(",", ":")),
        ]
        if args.server_tests:
            remote_args.append("--server-tests")
        command = [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "aliyun-server",
            shlex.join(remote_args),
        ]
        completed = subprocess.run(
            command,
            input=Path(__file__).read_text(),
            text=True,
            capture_output=True,
            timeout=420,
        )
        if completed.returncode:
            # Our remote exceptions contain only explicit safe checks; SSH errors are operational.
            raise RuntimeError(completed.stderr[-3000:])
        result = json.loads(completed.stdout)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    main()
