"""W5 only. Exercise this worktree, including both uncommitted layers, on loopback."""

import argparse
import json
import os
import runpy
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from werkzeug.serving import make_server

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
W4 = HERE.with_name("student-practice-w4-20261217")
OVERLAY = (
    "config.py",
    "api/__init__.py",
    "api/study_desk.py",
    "api/practice_install.py",
    "templates/login.html",
    "templates/practice/_account.html",
    "templates/practice/desk.html",
    "templates/practice/_install.html",
    "static/js/desk.js",
    "static/js/practice_install.js",
    "templates/practice/_install.css",
    "static/brand/practice-180.png",
    "static/brand/practice-192.png",
    "static/brand/practice-512.png",
    "templates/reading/test_practice.html",
    "templates/listening/test_practice.html",
    "static/js/practice_account.js",
    "static/js/paper_connection.js",
    "tests/test_practice_install_app.py",
)


def previous(work, name, browser):
    # Do not edit or relax W4's checks. Its snapshot already includes the W4.3 patch.
    prior = runpy.run_path(str(W4 / "w43_local.py"))
    root = prior["snapshot"](work)
    for rel in OVERLAY:
        assert (ROOT / rel).resolve() == ROOT / rel and (root / rel).resolve() == root / rel
        shutil.copyfile(ROOT / rel, root / rel)
    if name == "compat":
        return prior["compatibility"](root, browser)
    if name == "upgrade":
        return prior["upgrade"](root, work)
    if name == "w43":
        suite = runpy.run_path(str(W4 / "codex_w4_3_recheck.py"))
        return suite["evaluate"](suite["observe"](root, work, browser))
    assert browser == "chrome"
    os.environ["W4_BROWSER_CHANNEL"] = browser
    script = "codex_w4_recheck.py" if name == "w41" else "codex_w4_2_recheck.py"
    return runpy.run_path(str(W4 / script))["check"](root, work)


def exercise(work, browser, shots, install):
    fixture = runpy.run_path(str(W4 / "qr_e2e.py"))
    with ExitStack() as stack:
        stack.enter_context(
            patch.object(socket.socket, "connect", fixture["loopback_only"](socket.socket.connect))
        )
        app = fixture["private_app"](str(work))
        password = secrets.token_urlsafe(16)
        ids = fixture["seed"](app, password)["ids"]
        from services import practice_qr_login as qr

        nonces, real_nonce = [], qr._new_nonce

        def remember():
            nonces.append(real_nonce())
            return nonces[-1]

        stack.enter_context(patch.object(qr, "_new_nonce", remember))
        phone = fixture["Controller"](app, ids, nonces)
        # Server-side HTML revision for a real close/reopen check, never served by the app.
        revision = "one"

        @app.after_request
        def stamp(response):
            if response.mimetype == "text/html" and response.status_code == 200:
                response.set_data(
                    response.get_data().replace(
                        b"</head>",
                        (f'<meta name="fixture-build" content="{revision}"></head>').encode(),
                        1,
                    )
                )
            return response

        server = stack.enter_context(
            make_server("127.0.0.1", 0, app, threaded=True, request_handler=fixture["Quiet"])
        )
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        command = ["node", str(HERE / "browser.cjs")]
        if install:
            # Only enable CDP installation under a write-confined temporary macOS home.
            assert sys.platform == "darwin" and browser == "chrome"
            darwin_tmp = Path(
                subprocess.check_output(["getconf", "DARWIN_USER_TEMP_DIR"], text=True).strip()
            ).resolve()
            # Chrome creates its own random SingletonSocket outside TMPDIR on macOS.
            profile = f"""(version 1)
(allow default)
(deny file-write* (require-all (require-not (subpath "{work}")) (require-not (literal "/dev/null"))
    (require-not (regex #"^{darwin_tmp}/com[.]google[.]Chrome[.][a-zA-Z0-9]+(/Singleton(Socket|Cookie))?$"))))
(deny mach-lookup (global-name "com.apple.dock.server"))
"""
            command = ["/usr/bin/sandbox-exec", "-p", profile, *command]
        child = stack.enter_context(
            subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                env=dict(os.environ, TMPDIR=str(work)),
            )
        )
        boot = dict(
            browser=browser,
            install=install,
            origin=f"http://127.0.0.1:{server.server_port}",
            password=password,
            scratch=str(work),
            shots=shots,
        )
        print(json.dumps(boot), file=child.stdin, flush=True)
        finished = False
        for line in child.stdout:
            message = json.loads(line)
            cmd = message["cmd"]
            if cmd == "finished":
                finished = True
                continue
            if cmd == "state":
                app.config.update(
                    PRACTICE_INSTALL_ENABLED=message.get("enabled", True),
                    PRACTICE_DESK_ENABLED=message.get("desk", True),
                    PRACTICE_DESK_USER_IDS=",".join(
                        str(ids[k]) for k in message.get("users", "ab")
                    ),
                )
                revision = message.get("revision", revision)
                response = {"ok": True}
            else:
                assert cmd == "phone"
                response = phone.handle(message)
            print(json.dumps(response), file=child.stdin, flush=True)
        return 0 if child.wait() == 0 and finished else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "suite", choices=("w5", "install", "w41", "w42", "w43", "compat", "upgrade")
    )
    parser.add_argument("--browser", choices=("chrome", "webkit"), default="chrome")
    parser.add_argument("--shots", default="", help="temporary directory for synthetic UI only")
    args = parser.parse_args()
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory(
        # The W4.3 database guard checks this exact parent prefix and its archive/old children.
        prefix="w43-local-" if args.suite == "upgrade" else "w5-",
        dir="/tmp" if args.suite == "install" else None,
    ) as temporary:
        work = Path(temporary).resolve()
        if args.suite in ("w5", "install"):
            return exercise(work, args.browser, args.shots, args.suite == "install")
        return previous(work, args.suite, args.browser)


if __name__ == "__main__":
    raise SystemExit(main())
