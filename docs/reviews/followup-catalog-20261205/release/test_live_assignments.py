"""Run the release smoke tool against a disposable real Flask HTTP server."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import requests
from werkzeug.serving import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
REAL_REQUEST = requests.sessions.Session.request

from models import db  # noqa: E402
from tests.recovery_e2e_support import RecoverySandbox  # noqa: E402
from tests.test_exam_sprint_catalog import SprintCatalogFixture  # noqa: E402
from tests.test_ninefen_assets import mp3_bytes  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "live_tool", Path(__file__).with_name("verify_live_assignments.py")
)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
sandbox = RecoverySandbox()
original_cwd = Path.cwd()
original_umask = os.umask(0o077)
server = None
try:
    sandbox.app.root_path = str(sandbox.root)
    sandbox.app.static_folder = str(sandbox.root / "static")
    (sandbox.root / "app.db").symlink_to(sandbox.root / "synthetic.db")
    state = sandbox.root / "instance/exam_sprint"
    SprintCatalogFixture(sandbox.root)
    audio = sandbox.root / "static/listening/synthetic.mp3"
    audio.write_bytes(mp3_bytes())
    sections = [
        {
            "section": number,
            "audio": audio.name,
            "groups": [
                {
                    "group_id": f"g{number}",
                    "type": 4,
                    "desc": "Complete the sentences.",
                    "questions": [
                        {
                            "id": f"q{index}",
                            "number": index,
                            "title": "Name: ____",
                            "answer": "Alex",
                            "start": 0,
                        }
                        for index in range((number - 1) * 10 + 1, number * 10 + 1)
                    ],
                }
            ],
        }
        for number in range(1, 5)
    ]
    (sandbox.root / "static/listening_tests/jfdr6_test1.json").write_text(
        json.dumps({"id": "jfdr6_test1", "title": "9分达人听力6 Test 1", "sections": sections})
    )
    (sandbox.root / "static/listening/jfdr6_test1_s1.json").write_text(
        json.dumps(
            {
                "id": "jfdr6_test1_s1",
                "title": "9分达人听力6 Part 1",
                "audio": audio.name,
                "parts": [{"segments": [{"id": 1, "start": 0, "end": 2, "text": "Hello"}]}],
            }
        )
    )
    backup_root = sandbox.root / "backups"
    backup_root.mkdir()
    destination = backup_root / "run"
    tool.APP, tool.BACKUPS = sandbox.root.resolve(), backup_root.resolve()
    real_run = subprocess.run

    class QuietHandler(WSGIRequestHandler):
        def log_request(self, code="-", size="-"):
            pass

    def run_command(command, **kwargs):
        if command[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(command, 0)
        return real_run(command, **kwargs)

    def run_tool(*flags):
        output = io.StringIO()
        with (
            patch.object(
                sys,
                "argv",
                ["smoke", "--expected-head", "a" * 40, "--backup-dir", str(destination), *flags],
            ),
            contextlib.redirect_stdout(output),
        ):
            code = tool.main()
        return code, json.loads(output.getvalue())

    with (
        patch.dict(os.environ, {"EXAM_SPRINT_STATE_DIR": str(state)}),
        patch.object(sandbox.module, "_listening_root", lambda: sandbox.root / "static/listening"),
        patch.object(
            sandbox.module, "_listening_test_root", lambda: sandbox.root / "static/listening_tests"
        ),
        patch.object(
            sandbox.module,
            "_listening_jijing_root",
            lambda: sandbox.root / "static/listening_jijing",
        ),
        patch.object(tool, "lightweight_app", lambda: (sandbox.app, db)),
        patch.object(tool.subprocess, "check_output", lambda *args, **kwargs: "a" * 40),
        patch.object(tool.subprocess, "run", run_command),
        patch.object(requests.sessions.Session, "request", REAL_REQUEST),
    ):
        server = make_server(
            "127.0.0.1", 0, sandbox.app, threaded=True, request_handler=QuietHandler
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        tool.BASE_URL = f"http://127.0.0.1:{server.server_port}"
        os.chdir(sandbox.root)
        code, preview = run_tool()
        assert code == 0 and preview["ok"] and not destination.exists(), preview
        code, result = run_tool("--apply")
        assert code == 0 and result["ok"] and result["cleanup"]["ok"], result
        assert [row["quantity"] for row in result["cases"]] == [40, 10, 1, 4, 4]
        assert result["cleanup"]["remaining_roots"] == 0
        code, repeated = run_tool("--cleanup-only")
        assert code == 0 and repeated["ok"] and repeated["remaining_roots"] == 0
        assert (destination / "before.db").stat().st_mode & 0o777 == 0o600
        print(
            json.dumps(
                {
                    "synthetic_only": True,
                    "real_loopback_http": True,
                    "cases": result["cases"],
                    "preflight_readonly": True,
                    "cleanup": result["cleanup"],
                    "repeat_cleanup": True,
                },
                indent=2,
            )
        )
finally:
    if server:
        server.shutdown()
        server.server_close()
    os.chdir(original_cwd)
    os.umask(original_umask)
    sandbox.close()
