"""W3.1 / W4 browser check with synthetic data only.

    PRACTICE_PYTHON=.venv/bin/python NODE_PATH=/path/to/node_modules \
      .venv/bin/python -B docs/reviews/student-practice-w4-20261217/qr_e2e.py [--shots DIR] [--decoder PY]

The app is imported with an injected private config (temporary SQLite, synthetic secret),
never the repository .env or app.db. Seeded accounts are synthetic, the "phone" is an
in-process test client holding a Bearer token for a student whose WeChat binding is a made-up
value, and no WeChat or other outside service is called. Chromium (Playwright) talks only to
the local server; every other origin is aborted. The QR code is masked in every screenshot.

--decoder names a Python that has ``zxingcpp`` and Pillow; with it, the unmasked QR element is
decoded once from a temporary file (deleted afterwards) to prove the drawn code scans.
"""

import argparse
import importlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import types
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from werkzeug.serving import WSGIRequestHandler, make_server

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PART = "jijing_10_test_22_part_1_1663"
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class Quiet(WSGIRequestHandler):
    def log(self, *args):  # no access log: request lines are never written anywhere
        pass


def loopback_only(real):
    def connect(sock, address, *args):
        host = address[0] if isinstance(address, tuple) else address
        if host not in LOOPBACK:
            raise AssertionError("network forbidden in the W4 browser check")
        return real(sock, address, *args)

    return connect


def private_app(temporary):
    config = types.ModuleType("config")
    config.Config = type(
        "W4BrowserConfig",
        (),
        {
            "TESTING": True,
            "SECRET_KEY": secrets.token_urlsafe(32),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{temporary}/w4.db",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "UPLOAD_FOLDER": temporary,
            "SESSION_COOKIE_SECURE": False,
            "CLASSROOM_PASSCODE": secrets.token_urlsafe(12),
            "PRACTICE_QR_LOGIN_ENABLED": True,
            "PRACTICE_DESK_ENABLED": True,
            "PRACTICE_DESK_USER_IDS": "",
        },
    )
    sys.modules["config"] = config
    module = importlib.import_module("app")
    from models import db

    with module.app.app_context():
        assert Path(db.engine.url.database).is_relative_to(temporary)
        db.create_all()
    return module.app


def seed(app, password):
    from models import StudentProfile, Task, User, db
    from services.task_date_gate import beijing_today

    with app.app_context():
        people = {}
        for key, role, name in (
            ("teacher", User.ROLE_TEACHER, "合成老师"),
            ("a", User.ROLE_STUDENT, "合成学生甲"),
            ("b", User.ROLE_STUDENT, "合成学生乙"),
        ):
            user = User(
                username="w4_" + key,
                display_name=name,
                role=role,
                is_active=True,
                password_hash="x",
                wechat_openid=f"synthetic-openid-{key}" if role == User.ROLE_STUDENT else None,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            if role == User.ROLE_STUDENT:
                db.session.add(StudentProfile(full_name=name, user_id=user.id))
            people[key] = user
        db.session.flush()
        profile = StudentProfile.query.filter_by(user_id=people["a"].id).one()
        token = secrets.token_urlsafe(16)
        task = Task(
            student_name=profile.full_name,
            category="听力",
            detail="机经听力（合成任务）",
            date=beijing_today().isoformat(),
            status="pending",
            listening_resource_type="jijing",
            listening_exercise_id=PART,
            listening_access_token=token,
            practice_student_id=profile.id,
            created_by=people["teacher"].id,
        )
        db.session.add(task)
        db.session.commit()
        app.config["PRACTICE_DESK_USER_IDS"] = f"{people['a'].id},{people['b'].id}"
        return {
            "ids": {key: user.id for key, user in people.items()},
            "task": task.id,
            "stale": f"/listening/jijing/{PART}?task_id={task.id}&token=stale",
        }


class Controller:
    """Answers the browser script's requests: the fake phone and server-side switches."""

    def __init__(self, app, ids, nonces):
        self.app, self.ids, self.nonces = app, ids, nonces
        self.tokens = {}

    def bearer(self, key):
        from api.auth_utils import issue_token
        from models import User, db

        if key not in self.tokens:
            with self.app.app_context():
                _, self.tokens[key] = issue_token(db.session.get(User, self.ids[key]))
        return {"Authorization": "Bearer " + self.tokens[key]}

    def handle(self, message):
        from models import PracticeQrLogin, db, utcnow_naive
        from services import practice_qr_login as qr

        cmd = message["cmd"]
        if cmd == "phone":
            nonce = self.nonces[message.get("index", -1)]
            response = self.app.test_client().post(
                f"/api/practice/qr-login/{message['action']}",
                json={"code": qr.PREFIX + nonce},
                headers=self.bearer(message["user"]),
            )
            return {"status": response.status_code, "body": response.get_json()}
        if cmd == "expire":
            with self.app.app_context():
                for row in PracticeQrLogin.query.filter(PracticeQrLogin.status.in_(qr.OPEN)):
                    row.expires_at = utcnow_naive() - timedelta(seconds=1)
                db.session.commit()
            return {"ok": True}
        if cmd == "flag":
            self.app.config["PRACTICE_QR_LOGIN_ENABLED"] = bool(message["on"])
            return {"ok": True}
        if cmd == "rows":
            with self.app.app_context():
                return {
                    "statuses": sorted(row.status for row in PracticeQrLogin.query.all()),
                }
        if cmd == "expected":
            return {"payload": qr.PREFIX + self.nonces[-1]}
        raise ValueError("unexpected command")


def decode(decoder, image, expected):
    script = (
        "import sys, zxingcpp; from PIL import Image\n"
        "found = [r.text for r in zxingcpp.read_barcodes(Image.open(sys.argv[1]))]\n"
        "print('MATCH' if sys.argv[2] in found else 'NO_MATCH', len(found))\n"
    )
    result = subprocess.run(
        [decoder, "-I", "-c", script, str(image), expected],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() or result.stderr.strip().splitlines()[-1:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", default="", help="directory for the five redacted screenshots")
    parser.add_argument("--decoder", default="", help="python with zxingcpp + Pillow")
    args = parser.parse_args()
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory(prefix="w4-browser-") as temporary, ExitStack() as stack:
        stack.enter_context(
            patch.object(socket.socket, "connect", loopback_only(socket.socket.connect))
        )
        app = private_app(temporary)
        password = secrets.token_urlsafe(12)
        data = seed(app, password)
        from services import practice_qr_login as qr

        nonces = []
        real = qr._new_nonce

        def remember():
            nonces.append(real())
            return nonces[-1]

        stack.enter_context(patch.object(qr, "_new_nonce", remember))
        controller = Controller(app, data["ids"], nonces)
        with make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            origin = f"http://127.0.0.1:{server.server_port}"
            child = subprocess.Popen(
                ["node", str(HERE / "qr_e2e.cjs")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                env=dict(os.environ, TMPDIR=temporary),
            )
            boot = {
                "origin": origin,
                "password": password,
                "task": data["task"],
                "stale": data["stale"],
                "shots": str(Path(args.shots).resolve()) if args.shots else "",
                "scratch": temporary,
                "root": str(ROOT),
            }
            print(json.dumps(boot), file=child.stdin, flush=True)
            result = None
            for line in child.stdout:
                message = json.loads(line)
                if "result" in message:
                    result = message["result"]
                    continue
                print(json.dumps(controller.handle(message)), file=child.stdin, flush=True)
            code = child.wait()
            server.shutdown()
        if code != 0 or result is None:
            print("W4_BROWSER_FAILED")
            return 1
        if args.decoder:
            image = Path(temporary) / "qr-unmasked.png"
            result["qr_decode"] = decode(args.decoder, image, result.pop("expected_payload"))
            image.unlink(missing_ok=True)
        else:
            result.pop("expected_payload", None)
        print(json.dumps(result, ensure_ascii=False, indent=1))
        print("W4_BROWSER_OK: temporary SQLite, synthetic accounts, loopback only")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
