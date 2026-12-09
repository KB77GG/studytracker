#!/usr/bin/env python3
"""Read-only Reading Study deployment verification, run from the local checkout.

Usage: python verify_deployment.py --head FULL_SHA --output deployment.json
Optionally pass --database CONFIRMED_REMOTE_SQLITE_PATH for schema/count checks.
No app, Config, model or inference imports; no production writes or student rows.
Anonymous HTTP is GET-only and does not execute page JavaScript. Only hashes,
service state, schema names, aggregate counts and safe HTTP metadata are emitted.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shlex
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SERVER_ROOT = Path("/root/apps/studytracker")
DEFAULT_PUBLIC_BASE = "https://studytracker.xin"
FILES = (
    "api/__init__.py",
    "api/reading_study.py",
    "api/reading_study_practice.py",
    "api/reading_study_scoring.py",
    "models.py",
    "scripts/create_reading_study_attempt_table.py",
    "static/css/reading_study.css",
    "static/js/reading_study.js",
    "static/js/reading_study_marking.js",
    "static/js/reading_study_review.js",
    "templates/base.html",
    "templates/reading/study.html",
    "templates/reading/study_review.html",
)
EXPECTED_RUNTIME = {
    "bind": "127.0.0.1:5002",
    "workers": 1,
    "worker_class": "gthread",
    "threads": 6,
}
ATTEMPT_COLUMNS = {
    "id",
    "student_id",
    "passage_id",
    "test_id",
    "source_kind",
    "sentence_id",
    "sentence_index",
    "status",
    "skipped_before_submit",
    "attempt_count",
    "first_score",
    "first_result_json",
    "score",
    "result_json",
    "created_at",
    "updated_at",
}


class VerificationError(RuntimeError):
    """Only fixed diagnostic messages, never application response bodies."""


def require(condition, message):
    if not condition:
        raise VerificationError(message)


def command(root, *args):
    return subprocess.check_output(args, cwd=root, text=True, timeout=30).strip()


def service_properties(root):
    keys = ("ActiveState", "SubState", "NRestarts", "MainPID", "ExecMainStartTimestamp")
    args = ["systemctl", "show", "studytracker"]
    for key in keys:
        args.extend(("-p", key))
    return dict(line.split("=", 1) for line in command(root, *args).splitlines())


def runtime_settings(path):
    settings = {}
    for node in ast.parse(path.read_text()).body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in EXPECTED_RUNTIME:
                settings[target.id] = ast.literal_eval(node.value)
    return settings


def runtime_checks(root):
    service = service_properties(root)
    require(service.get("ActiveState") == "active", "Service is not active")
    require(service.get("SubState") == "running", "Service is not running")
    require(service.get("NRestarts") == "0", "Service has nonzero restart count")
    pid = service.get("MainPID", "0")
    require(pid.isdigit() and int(pid) > 0, "Service main PID is missing")
    proc = Path("/proc") / pid
    raw_args = (proc / "cmdline").read_bytes()
    require(b"gunicorn" in raw_args, "Unexpected service process")
    children = (proc / "task" / pid / "children").read_text().split()
    workers = sum(
        b"gunicorn" in (Path("/proc") / child / "cmdline").read_bytes() for child in children
    )
    require(workers == 1, "Expected exactly one live gunicorn worker")
    configured = runtime_settings(root / "gunicorn.conf.py")
    require(configured == EXPECTED_RUNTIME, "Gunicorn config differs from required runtime")
    effective = dict(configured)
    options = {
        "-b": "bind",
        "--bind": "bind",
        "-w": "workers",
        "--workers": "workers",
        "-k": "worker_class",
        "--worker-class": "worker_class",
        "--threads": "threads",
    }
    args = raw_args.decode("utf-8", errors="replace").split("\0")
    for index, token in enumerate(args):
        option, equal, inline_value = token.partition("=")
        if option not in options:
            continue
        value = inline_value if equal else args[index + 1]
        key = options[option]
        effective[key] = int(value) if key in {"workers", "threads"} else value
    require(effective == EXPECTED_RUNTIME, "Gunicorn CLI overrides required runtime")
    return {"service": service, "runtime_config": configured, "live_gunicorn_workers": workers}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_http(base, path):
    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(
        base + path, headers={"User-Agent": "ReadingStudyReadOnlyCheck/1"}
    )
    try:
        response = opener.open(request, timeout=20)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read(4_000_001)
        require(len(body) <= 4_000_000, "Unexpected HTTP response size")
        row = {"base": base, "path": path, "status": response.code}
        return row, body, response.headers


def require_private(headers, *, require_private_directive=True):
    cache = {
        directive.strip().split("=", 1)[0].lower()
        for directive in headers.get("Cache-Control", "").split(",")
    }
    require("no-store" in cache, "Private response lacks no-store")
    if require_private_directive:
        require("private" in cache, "Private JSON API lacks private directive")
    vary = {field.strip().lower() for field in headers.get("Vary", "").split(",")}
    require("cookie" in vary, "Private response does not vary on Cookie")


def http_checks(manifest, public_base, test_id, head):
    checks = []
    for base in ("http://127.0.0.1:5002", public_base):
        query = urllib.parse.urlencode({"test_id": test_id})
        row, body, _headers = get_http(base, f"/api/reading-study/catalog?{query}")
        require(row["status"] == 200, "Reading Study catalog unavailable")
        catalog = json.loads(body)
        passages = catalog.get("passages")
        require(isinstance(passages, list) and len(passages) > 0, "Reading Study catalog is empty")
        row["ready_passage_count"] = len(passages)
        checks.append(row)
        passage_id = passages[0].get("passage_id")
        require(isinstance(passage_id, str) and passage_id, "Catalog passage ID missing")
        passage_query = urllib.parse.urlencode({"passage_id": passage_id})

        row, body, _headers = get_http(
            base, "/reading/study/" + urllib.parse.quote(test_id, safe="")
        )
        require(row["status"] == 200, "Reading Study student page unavailable")
        html = body.decode("utf-8")
        require('data-study-mode="practice"' in html, "Student page lacks intensive mode")
        require('data-tool="predicate"' in html, "Student page lacks current marking labels")
        require("reading_study_marking.js" in html, "Student page lacks shared renderer")
        row["intensive_page_verified"] = True
        checks.append(row)

        for path, expected in (
            (f"/api/reading-study/attempts?{passage_query}", 200),
            ("/api/reading-study/review/students", 401),
            ("/api/reading-study/review/students/0", 401),
            (
                "/api/reading-study/review/students/0/passages/" + urllib.parse.quote(passage_id),
                401,
            ),
        ):
            row, body, headers = get_http(base, path)
            require(row["status"] == expected, "Unexpected anonymous API status")
            require_private(headers)
            payload = json.loads(body)
            if expected == 200:
                require(payload.get("student") is None, "Anonymous progress exposed an identity")
                require(payload.get("attempts") == [], "Anonymous progress exposed attempts")
                row["anonymous_empty_progress"] = True
            else:
                require(payload.get("error") == "login_required", "Wrong anonymous teacher guard")
                row["error"] = "login_required"
            row["private_no_store"] = True
            checks.append(row)

        row, _body, headers = get_http(base, "/reading/study/review")
        require(row["status"] in {302, 401}, "Anonymous teacher page was not protected")
        if row["status"] == 302:
            target = urllib.parse.urlsplit(headers.get("Location", ""))
            require(target.path == "/login", "Teacher page redirects outside login")
            row["redirect_path"] = target.path
        # app.py's global HTML handler preserves no-store while replacing the
        # blueprint's redundant private directive on the login redirect.
        require_private(headers, require_private_directive=False)
        row["no_store_vary_cookie"] = True
        row["cache_control"] = headers.get("Cache-Control", "")
        checks.append(row)
        for name in FILES:
            if not name.startswith("static/"):
                continue
            row, body, _headers = get_http(base, f"/{name}?reading-study-head={head}")
            require(row["status"] == 200, "Static asset unavailable")
            digest = hashlib.sha256(body).hexdigest()
            require(digest == manifest[name], "Public static asset differs from expected commit")
            row["sha256"] = digest
            checks.append(row)
    return checks


def database_checks(database):
    if database is None:
        return {"opened": False}
    path = Path(database)
    require(
        path.is_absolute() and path.is_file(), "Confirmed database path must be an existing file"
    )
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as connection:
        connection.execute("PRAGMA query_only=ON")
        query_only = connection.execute("PRAGMA query_only").fetchone()[0]
        require(query_only == 1, "SQLite query-only guard is disabled")
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(reading_study_sentence_attempt)")
        }
        require(columns == ATTEMPT_COLUMNS, "Attempt table columns differ from expected schema")
        unique_sentence_key = False
        for index in connection.execute("PRAGMA index_list(reading_study_sentence_attempt)"):
            if index[2]:
                names = tuple(
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM pragma_index_info(?) ORDER BY seqno", (index[1],)
                    )
                )
                unique_sentence_key |= names == ("student_id", "passage_id", "sentence_id")
        require(unique_sentence_key, "Attempt table lacks the unique sentence key")
        counts = {
            table: connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            for table in (
                "reading_passage_analysis",
                "reading_study_sentence_attempt",
                "student_saved_expression",
            )
        }
        ready = connection.execute(
            "SELECT count(*) FROM reading_passage_analysis WHERE status='ready'"
        ).fetchone()[0]
        require(ready > 0, "No ready analysis passages in confirmed database")
    return {
        "opened": True,
        "read_only": True,
        "query_only": True,
        "attempt_columns": sorted(columns),
        "unique_sentence_key": True,
        "counts": counts,
        "ready_passages": ready,
        "student_rows_read": 0,
    }


def remote_check(args):
    manifest = json.loads(args.manifest_json)
    require(set(manifest) == set(FILES), "Unexpected product manifest")
    root = SERVER_ROOT
    head = command(root, "git", "rev-parse", "HEAD")
    require(head == args.head, "Unexpected deployed HEAD")
    clean = command(
        root, "git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"
    )
    require(not clean, "Production has tracked changes")
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES}
    require(hashes == manifest, "Deployed product hashes differ from expected commit")
    checked_at = datetime.now(timezone.utc).isoformat()  # noqa: UP017 - server Python 3.10
    result = {
        "ok": True,
        "head": head,
        "tracked_clean": True,
        "file_sha256": hashes,
        **runtime_checks(root),
        "http": http_checks(manifest, args.public_base, args.test_id, args.head),
        "database": database_checks(args.database),
        "production_writes": 0,
        "application_or_config_imported": False,
        "verified_at_utc": checked_at,
    }
    require(command(root, "git", "rev-parse", "HEAD") == head, "HEAD changed during verification")
    require(
        not command(
            root, "git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"
        ),
        "Tracked files changed during verification",
    )
    return result


def local_check(args):
    root = Path(__file__).resolve().parents[3]
    manifest = {
        name: hashlib.sha256(
            subprocess.check_output(["git", "show", f"{args.head}:{name}"], cwd=root, timeout=30)
        ).hexdigest()
        for name in FILES
    }
    remote_args = [
        "python3",
        "-B",
        "-",
        "--remote",
        "--head",
        args.head,
        "--public-base",
        args.public_base,
        "--test-id",
        args.test_id,
        "--manifest-json",
        json.dumps(manifest, separators=(",", ":")),
    ]
    if args.database:
        remote_args.extend(("--database", args.database))
    completed = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "aliyun-server",
            shlex.join(remote_args),
        ],
        input=Path(__file__).read_text(),
        capture_output=True,
        text=True,
        timeout=420,
    )
    try:
        result = json.loads(completed.stdout)
    except ValueError:
        raise VerificationError(
            "SSH verification did not return safe JSON; inspect connection separately"
        ) from None
    require(isinstance(result, dict), "SSH verification returned invalid JSON")
    if completed.returncode and result.get("ok"):
        raise VerificationError("SSH verification returned a nonzero exit status")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head", required=True, help="Full expected deployed commit SHA")
    parser.add_argument(
        "--database", help="Confirmed absolute SQLite path on the server (read-only)"
    )
    parser.add_argument("--test-id", default="ielts16_test2_reading")
    parser.add_argument("--public-base", default=DEFAULT_PUBLIC_BASE)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--remote", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--manifest-json", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.head):
        parser.error("--head requires a full lowercase commit SHA")
    public = urllib.parse.urlsplit(args.public_base)
    if not (
        public.scheme == "https"
        and public.netloc
        and not public.username
        and not public.password
        and public.path in {"", "/"}
        and not public.query
        and not public.fragment
    ):
        parser.error("--public-base must be an HTTPS origin without credentials/path/query")
    args.public_base = args.public_base.rstrip("/")
    try:
        result = remote_check(args) if args.remote else local_check(args)
    except VerificationError as error:
        result = {"ok": False, "error": str(error)}
    except Exception as error:
        # Never print SSH stderr, HTML, environment, cookies, or exception payloads.
        result = {"ok": False, "error": f"Operational verification failure: {type(error).__name__}"}
    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
