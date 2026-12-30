"""Local D5.22 tests only. In-memory SQLite, synthetic tracks, no business app."""

import hashlib
import json
import os
import re
import runpy
import secrets
import stat
import subprocess
import sys
from pathlib import Path

from flask import Flask
from flask_login import LoginManager

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.modules["app"] = None

from api.practice_desktop import desktop
from models import StudentProfile, Task, User, db
from services import practice_materials
from services.question_type_review import derive_listening_payload
from services.task_date_gate import beijing_today

FIXTURE = runpy.run_path(str(ROOT / "tests/desktop_listening_fixture.py"))
PAGE = "/practice/desktop/listening/8/ielts18_test3/2"
BASE = "https://127.0.0.1:19472"
CLIENT = {"X-StudyTracker-Client": "desktop/0.5.11"}
WORK = Path(os.environ["U"]) / "work"
assert WORK.resolve(strict=True) == WORK and stat.S_IMODE(WORK.stat().st_mode) == 0o700
assert Path.home().parent == WORK and Path(os.environ["TMPDIR"]) == WORK
assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
PINS = {
    "seek.mp3": "cf51cba7b9e30c3438b2dc68e76daa725df7977456eb014a42c8b8a1431b7d5d",
    "control.mp3": "d495211e97c0de31ce96e9253b937fa7d849ac43a64544b91042a8c1747542ca",
}


def environment(folder):
    return dict(
        HOME=str(folder),
        CFFIXED_USER_HOME=str(folder),
        TMPDIR=str(folder),
        LANG="en_US.UTF-8",
        PATH="/usr/bin:/bin:/usr/sbin:/sbin",
    )


def synthetic(folder):
    fixtures = runpy.run_path(str(ROOT / "desktop/playback/fixtures.py"))
    tracks = folder / "tracks"
    tracks.mkdir()
    fixtures["synthesize"](tracks, environment(folder))
    for name, pin in PINS.items():
        assert hashlib.sha256((tracks / name).read_bytes()).hexdigest() == pin
    return tracks


def ffmpeg(folder, *args, pcm=None):
    return subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-v", "error", "-nostdin", "-n", *args],
        input=pcm,
        stdin=subprocess.DEVNULL if pcm is None else None,
        env=environment(folder),
        capture_output=True,
        check=True,
        timeout=20,
        cwd=folder,
    ).stdout


def noise(folder, rate, samples, name, *, channels=1, xing=True, cbr=False):
    import numpy as np

    # Independent broadband detail makes adjacent samples distinguishable.
    rng = np.random.default_rng(rate)
    t = np.arange(samples) / rate
    chirp = np.sin(2 * np.pi * (530 * t + 55 * t**2))
    signal = chirp[:, None] + 0.35 * rng.normal(size=(samples, channels))
    dest = folder / name
    ffmpeg(
        folder,
        "-protocol_whitelist",
        "pipe",
        "-f",
        "s16le",
        "-ar",
        str(rate),
        "-ac",
        str(channels),
        "-i",
        "pipe:0",
        "-c:a",
        "libmp3lame",
        *(["-b:a", "128k"] if cbr else ["-q:a", "5"]),
        "-write_xing",
        str(int(xing)),
        str(dest),
        pcm=(signal * 7000).astype("<i2").tobytes(),
    )
    return dest


class Desk:
    def __init__(self, folder):
        self.folder = folder
        self.audio = folder / "static/listening"
        self.audio.mkdir(parents=True)
        self.paper = FIXTURE["paper"]()
        self.section = self.paper["sections"][1]
        app = self.app = Flask(
            __name__,
            static_folder=str(self.audio.parent),
            template_folder=str(ROOT / "templates"),
            instance_path=str(folder / "instance"),
        )
        app.config.update(
            TESTING=True,
            SECRET_KEY=secrets.token_bytes(32),
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            PRACTICE_DESKTOP_HOSTS=BASE,
            PRACTICE_DESKTOP_ENABLED=True,
            PRACTICE_DESKTOP_USER_IDS="1,2",
        )
        app.extensions["practice_loaders"] = {
            "audio": derive_listening_payload,
            "listening": lambda key: [self.paper],
        }
        db.init_app(app)
        LoginManager(app).user_loader(lambda uid: db.session.get(User, int(uid)))
        app.register_blueprint(desktop)
        app.after_request(practice_materials.private)
        with app.app_context():
            assert db.engine.url.database == ":memory:"
            db.create_all()
            for i in (1, 2):
                db.session.add(
                    User(id=i, username=f"synthetic{i}", role="student", password_hash="!")
                )
                db.session.add(StudentProfile(id=i, user_id=i, full_name=f"fixture{i}"))
            db.session.add(
                Task(
                    id=8,
                    practice_student_id=1,
                    student_name="fixture1",
                    homework_role="teacher",
                    date=beijing_today().isoformat(),
                    listening_exercise_id=self.paper["id"],
                    listening_resource_type="cambridge_test",
                    grading_mode="listening_test",
                    question_ids=json.dumps({"listening_section_number": 2}),
                )
            )
            db.session.commit()
        self.client = self.login(1)

    def login(self, uid):
        client = self.app.test_client()
        with client.session_transaction(base_url=BASE) as session:
            session["_user_id"] = str(uid)
        return client

    def get(self, url, headers=None, *, client=None, method="GET", marker=True):
        return (client or self.client).open(
            url,
            base_url=BASE,
            method=method,
            headers={**(CLIENT if marker else {}), **(headers or {})},
        )

    def load(self, path):
        self.section["audio"] = path.name
        self.source = self.audio / path.name
        self.source.write_bytes(path.read_bytes())
        with self.get(PAGE) as page:
            assert page.status_code == 200 and b"data-desktop-listening" in page.data
            assert (
                b"Board the free shuttle" not in page.data
                and b"/static/listening/" not in page.data
            )
            version = re.search(rb'"material_version":\s*"([a-f0-9]{64})"', page.data)[1].decode()
            url = PAGE + "/audio/" + version
            assert url.encode() in page.data
            return url
