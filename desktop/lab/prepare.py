"""Export code and templates only. The lab never imports the application or its config."""

import hashlib
import json
import os
import platform
import secrets
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

LAB = Path(__file__).resolve().parent
DESKTOP = LAB.parent
ROOT = DESKTOP.parent
REVIEWS = ROOT / "docs/reviews"
FIXTURES = REVIEWS / "student-practice-w6-20261218/d1-12"
CHILD = REVIEWS / "student-practice-pwa1-20261219/pwa1_child.py"
ELECTRON = ROOT / "electron/Electron.app/Contents/MacOS/Electron"
PYTHON = ROOT / "python"
SANDBOX = "w6-d0-env-lab"
HOST = "127.0.0.1"
DISPLAY = "体验同学"


def check_private(root):
    if any(os.path.lexists(root / name) for name in (".env", "instance", "app.db")):
        raise RuntimeError


def checked(path):
    if path.resolve() != path or not path.is_file():
        raise RuntimeError
    return path.read_bytes()


def preflight():
    check_private(ROOT)
    if not (
        __debug__
        and sys.platform == "darwin"
        and platform.machine() == "arm64"
        and sys.flags.isolated
        and sys.dont_write_bytecode
        and Path.cwd() == ROOT
        and Path(sys.executable) == PYTHON / "bin/python3.12"
        and Path(sys.prefix) == Path(sys.exec_prefix) == PYTHON
        and sys.version_info[:3] == (3, 12, 13)
        and all(Path(p).resolve().is_relative_to(ROOT) for p in sys.path)
        and os.access(ELECTRON, os.X_OK)
        and checked(ROOT / "electron/version").strip() == b"45.8.2"
    ):
        raise RuntimeError
    package = json.loads(checked(DESKTOP / "package.json"))
    if not package["private"] or package["main"] != "dist/main/index.js":
        raise RuntimeError
    return package["version"]


def copy_verified(prefix, dest):
    # Use only the listed files, including on a later copy into a run tree.
    # A new local file or link must never become a Flask module or app asset.
    manifest = checked(ROOT / "manifest.json")
    pin = hashlib.sha256(manifest).hexdigest()
    if f"\npin={pin}\n".encode() not in checked(ROOT / "Sage Path.command"):
        raise RuntimeError
    for name, entry in json.loads(manifest)["entries"].items():
        if not name.startswith(prefix) or entry["type"] != "file":
            continue
        relative = Path(name.removeprefix(prefix))
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError
        data = checked(ROOT / name)
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise RuntimeError
        output = dest / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            stream.write(data)


def build(root):
    app = root / "app"
    copy_verified("desktop/dist/", app / "dist")
    with (app / "package.json").open("xb") as stream:
        stream.write(checked(DESKTOP / "package.json"))
    for name in ("index", "preload", "secure"):
        checked(app / f"dist/main/{name}.js")


def export(tree):
    # Only the pre-verified, pinned service subset. Neither cloud TTS blueprint
    # is needed. Register empty placeholders in this disposable tree only.
    copy_verified("export/", tree)
    for module in ("tts", "azure_tts"):
        with (tree / "api" / f"{module}.py").open("x") as stream:
            stream.write(
                f'from flask import Blueprint\n{module}_bp = Blueprint("{module}", __name__)\n'
            )
    for folder in ("reading_tests", "listening_tests", "listening"):
        (tree / "static" / folder).mkdir()


def synthetic_rules(tree):
    # The unchanged listening grader validates its four correction slots
    # before looking up the current section. No real keys ever enter the lab.
    targets = {"ielts4_test1": ("11",), "ielts6_test1": ("7", "19", "32")}
    paper = json.loads(checked(tree / "static/listening_tests/ielts17_test1.json"))
    if paper["id"] != "ielts17_test1" or any(
        section.get("source_test_id")
        or any(group.get("source_meta") for group in section["groups"])
        for section in paper["sections"]
    ):
        raise RuntimeError
    rules = {
        key: {"questions": {n: {"answer": "synthetic-unused"} for n in numbers}}
        for key, numbers in targets.items()
    }
    folder = tree / "data/cambridge_content_corrections"
    folder.mkdir(parents=True)
    with (folder / "listening_answers.json").open("x") as stream:
        json.dump({"tests": rules}, stream)


class Service:
    def __init__(self, root, port):
        self.lab = root / SANDBOX
        self.tree = self.lab / "tree"
        self.data = self.lab / "data"
        self.db = self.data / "app.sqlite"
        self.port = port
        self.origin = f"https://{HOST}:{port}"
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.lab / "home"),
            "TMPDIR": str(self.lab / "tmp"),
            "EXAM_SPRINT_STATE_DIR": str(self.data / "exam_sprint"),
            "W6_D0_SECRET": secrets.token_urlsafe(32),
        }

    def command(self, mode):
        return [
            sys.executable,
            "-IB",
            CHILD,
            mode,
            "--tree",
            self.tree,
            "--data",
            self.data,
            "--db",
            self.db,
        ]

    def seed(self, job):
        for folder in (self.data, self.lab / "home", self.lab / "tmp"):
            folder.mkdir(parents=True)
        export(self.tree)
        job(self.command("seed"), env=self.env, cwd=self.tree)
        self.audit()
        self.materials()
        self.identity = self.db.lstat()

    def audit(self):
        log = self.data / "outbound.json"
        if json.loads(checked(log)) != {
            "blocked": [],
            "wechat_mock_calls": 0,
            "wechat_token_requests": 0,
        }:
            raise RuntimeError
        log.unlink()

    def materials(self):
        from werkzeug.security import generate_password_hash

        sys.path.insert(0, str(FIXTURES / "acceptance"))
        import scenarios

        manifest = self.data / "seed.json"
        seed = json.loads(manifest.read_bytes())
        user = seed["pwa1"]["users"]["b"]
        self.uid = user["id"]
        if self.uid <= 1 or self.uid == seed["pwa1"]["users"]["a"]["id"]:
            raise RuntimeError
        case = SimpleNamespace(seed_manifest=seed, tree=self.tree, data=self.data)
        # D0 starts with a shared fixture password. Issue a separate password
        # for the only admitted student and discard the original one.
        seed["password"] = secrets.token_urlsafe(12)
        with closing(sqlite3.connect(f"file:{self.db}?mode=rw", uri=True)) as con:
            con.row_factory = sqlite3.Row
            ids = scenarios.words_seed(con, case, ROOT)
            synthetic_rules(self.tree)
            updated = con.execute(
                "UPDATE user SET password_hash=?,display_name=? WHERE id=? AND username=? AND role='student'",
                (generate_password_hash(seed["password"]), DISPLAY, self.uid, user["username"]),
            )
            if updated.rowcount != 1:
                raise RuntimeError
            # Drop deliberately unavailable/duplicate QA assignments and the old result.
            con.execute(
                "DELETE FROM practice_submission_attempt WHERE student_name=?", (user["name"],)
            )
            con.execute(
                "DELETE FROM task WHERE student_name=? AND id NOT IN (?,?,?)",
                (user["name"], ids["twinA"], ids["listen"], ids["words"]),
            )
            profile = con.execute(
                "UPDATE student_profile SET full_name=?,nickname=? WHERE id=? AND user_id=? AND full_name=?",
                (DISPLAY, DISPLAY, user["profile"], self.uid, user["name"]),
            )
            owned = con.execute(
                "UPDATE task SET student_name=? WHERE student_name=?", (DISPLAY, user["name"])
            )
            if profile.rowcount != 1 or owned.rowcount != 3:
                raise RuntimeError
            user["name"] = DISPLAY
            con.commit()
        manifest.write_text(
            json.dumps({"pwa1": {"users": {"b": user}}, "password": seed["password"]})
        )

    def serve(self):
        if not os.path.samestat(self.identity, self.db.lstat()):
            raise RuntimeError
        args = self.command("serve")
        # Only the isolated child sees these values. No other channels are opted in.
        for flag in (
            "PRACTICE_DESKTOP_ENABLED=1",
            f"PRACTICE_DESKTOP_HOSTS={self.origin}",
            f"PRACTICE_DESKTOP_USER_IDS={self.uid}",
            "PRACTICE_QR_LOGIN_ENABLED=0",
            "SESSION_COOKIE_SECURE=1",
        ):
            args.extend(["--flag", flag])
        return [
            *args,
            "--port",
            str(self.port),
            "--duration",
            "3600",
            "--mutation",
            self.lab.parent,
            "--mutation-module",
            LAB / "transport.py",
        ]
