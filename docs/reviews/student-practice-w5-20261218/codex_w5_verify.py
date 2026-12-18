"""Independent W5 browser and regression checks. Compare the committed W4.3 repair with HEAD in temporary archives."""

import argparse
import hashlib
import json
import os
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
W5 = Path("docs/reviews/student-practice-w5-20261218")
W4 = Path("docs/reviews/student-practice-w4-20261217")
ROOT = HERE.parents[2]
BASE = "4b5721677c85373f16ae954b629399d0414e4033"
MOCK = (
    "exam_integrity_service",
    "exam_integrity_routes",
    "exam_integrity_adversarial",
    "exam_integrity_e2e",
    "mock_exam_runtime",
    "mock_exam_runtime_routes",
)


def snapshot(ref, dest):
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", ref + "^{commit}"], cwd=ROOT, text=True
    ).strip()
    dest.mkdir()
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "archive", sha], cwd=ROOT, stdout=archive, check=True)
        archive.seek(0)
        subprocess.run(["tar", "-xf", "-", "-C", str(dest)], stdin=archive, check=True)
    if (dest / ".env").exists() or (dest / "app.db").exists() or not (dest / "app.py").is_file():
        raise RuntimeError("Refusing a non-isolated snapshot")
    print(dest.name, sha, flush=True)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []

    def handle_starttag(self, tag, attrs):
        record = dict(attrs)
        # Ignore runtime-dependent text and values. Compare paths but never store user URLs.
        target = record.get("src") or record.get("href") or record.get("action") or ""
        self.elements.append(
            (
                tag,
                record.get("id"),
                record.get("name"),
                record.get("method"),
                record.get("type"),
                target.split("?")[0].split("#")[0],
            )
        )


def keys(obj):
    if isinstance(obj, dict):
        return {key: keys(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [keys(row) for row in obj]
    return type(obj).__name__


def shape(response):
    if response.is_json:
        schema = keys(response.get_json())
    else:
        parser = Links()
        parser.feed(response.get_data(as_text=True))
        schema = parser.elements
    digest = hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()
    return [response.status_code, response.mimetype, bool(response.cache_control.no_store), digest]


def check(app, ids, fixture):
    control = fixture["Controller"](app, ids, [])
    ordinary = [
        "/practice",
        "/practice?layout=classic",
        "/reading/tests",
        "/listening/tests",
        "/reading/test/ielts10_test1_reading?passage=1",
        "/listening/test/ielts10_test1?section=1",
        "/api/practice/tasks",
        "/api/practice/recent",
        "/api/practice/mock-exams",
        "/api/practice/history?limit=10",
        "/api/practice/identity",
        "/student/today",
    ]
    cases = {}
    for flag in (False, True):
        app.config.update(PRACTICE_INSTALL_ENABLED=flag, PRACTICE_DESK_USER_IDS=str(ids["a"]))
        rows = {}
        guest = app.test_client()
        for i, url in enumerate(["/login", "/practice", "/reading/tests", "/listening/tests"]):
            rows[f"guest{i}"] = shape(guest.get(url))
        for who in ("a", "b", "teacher"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["_user_id"] = str(ids[who])
                session["_fresh"] = True
            urls = (
                ordinary
                if who != "teacher"
                else ["/practice", "/tasks", "/reading/tests", "/listening/tests"]
            )
            for i, url in enumerate(urls):
                # Only the pilot's desk and the ordinary reading/listening papers opt in.
                if flag and who == "a" and i in (0, 4, 5):
                    continue
                response = client.get(url)
                assert (
                    b"practice_install.js" not in response.data
                    and b"paper_connection.js" not in response.data
                )
                rows[f"{who}{i}"] = shape(response)
        for who in ("a", "b"):
            response = app.test_client().get(
                "/api/miniprogram/student/tasks/today", headers=control.bearer(who)
            )
            assert response.status_code == 200
            rows[f"mini_{who}"] = shape(response)
        cases["on" if flag else "off"] = rows
    print("RESULT", json.dumps(cases, sort_keys=True))


def contract():
    root = Path.cwd()
    assert not (root / ".git").exists() and not (root / ".env").exists()
    sys.path.insert(0, str(root))
    fixture = runpy.run_path(str(W4 / "qr_e2e.py"))
    with (
        tempfile.TemporaryDirectory(prefix="w5-compare-") as tmp,
        patch.object(socket.socket, "connect", fixture["loopback_only"](socket.socket.connect)),
    ):
        app = fixture["private_app"](tmp)
        ids = fixture["seed"](app, secrets.token_urlsafe(16))["ids"]
        check(app, ids, fixture)


def verify(old, new, modes):
    env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "NODE_PATH") if k in os.environ}
    env.update(LANG="en_US.UTF-8", TZ="Asia/Shanghai")
    env.setdefault("NODE_PATH", str(ROOT / "node_modules"))
    if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
        env["PLAYWRIGHT_BROWSERS_PATH"] = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    py = [sys.executable, "-B"]
    results = []
    if "compat" in modes:
        for tree in (old, new):
            out = subprocess.check_output(
                py + [str(Path(__file__).resolve()), "--contract"], cwd=tree, env=env, text=True
            )
            results.append(
                json.loads(
                    next(line[7:] for line in out.splitlines() if line.startswith("RESULT "))
                )
            )
        for flag, rows in results[0].items():
            changed = [k for k, v in rows.items() if results[1][flag].get(k) != v]
            print(flag, len(rows), "differences", changed, flush=True)
        assert results[0] == results[1]

    errors = []
    if "mock" in modes:
        runner = "docs/reviews/practice-web-batch1-20261126/run_tests.py"
        for tree in (old, new):
            job = subprocess.run(
                py + [runner] + ["tests.test_" + m for m in MOCK], cwd=tree, env=env
            )
            if job.returncode:
                errors.append("mock-" + tree.name)
    if {"chrome", "webkit", "window"} & modes:
        folder = new / W5
        s = (folder / "browser.cjs").read_text()
        assert s.count("else await useDesk();") == 1
        s = s.replace("else await useDesk();", "else await reviewInstall();")
        if "window" in modes:
            marker = "log('PASS Chrome --app independent standalone window');"
            assert s.count(marker) == 1 and s.count("await realInstall();") == 1
            s = s.replace("await realInstall();", "").replace(
                marker, marker + " await reviewWindow(page);"
            )
        (folder / "review.cjs").write_text(s + "\n" + (HERE / "codex_w5_browser.cjs").read_text())
        runner = (folder / "run.py").read_text()
        assert runner.count('"browser.cjs"') == 1
        (folder / "review.py").write_text(runner.replace('"browser.cjs"', '"review.cjs"'))
        for browser in ("chrome", "webkit"):
            if browser in modes:
                job = subprocess.run(
                    py + [str(W5 / "review.py"), "w5", "--browser", browser],
                    cwd=new,
                    env=env,
                    timeout=100,
                )
                if job.returncode:
                    errors.append(browser)
        if "window" in modes:
            assert sys.platform == "darwin" and "/usr/bin/sandbox-exec" in runner
            job = subprocess.run(
                py + [str(W5 / "review.py"), "install"], cwd=new, env=env, timeout=100
            )
            if job.returncode:
                errors.append("window")
    if errors:
        raise SystemExit("Failed: " + ", ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--mode", action="append", choices=["chrome", "webkit", "compat", "mock", "window"]
    )
    args = parser.parse_args()
    if args.contract:
        contract()
    else:
        modes = set(args.mode or ["chrome", "webkit", "compat", "mock"])
        with tempfile.TemporaryDirectory(prefix="codex-w5-review-") as tmp:
            a, b = Path(tmp).resolve() / "baseline", Path(tmp).resolve() / "candidate"
            snapshot(BASE, a)
            snapshot("HEAD", b)
            verify(a, b, modes)
