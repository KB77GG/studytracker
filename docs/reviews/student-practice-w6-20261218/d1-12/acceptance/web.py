"""One student of a web mock exam gets another paper, in real Chromium windows.

Usage: NODE_PATH=... D112_CHROMIUM=/abs/chromium D112_OUT=/abs/dir run.sh web [PART]
PART is one of PARTS. Without it all of them run one after the other, each with its own server,
database and time limit, and with its pictures in a folder of its own.
Synthetic people, papers and sound on a random loopback port. Everything else is refused.
"""

import json
import os
import runpy
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = ("replacement", "saving", "moving", "duplicates", "clock")


def serve(port):
    """Runs inside the export: the application, two students and a prepared spare paper."""
    sys.path.insert(0, str(Path.cwd()))
    import io
    import logging
    import threading
    import wave
    from collections import defaultdict

    from flask import g, jsonify, redirect, request, session
    from sqlalchemy import event

    from models import MockExam, MockExamReplacement, MockExamSession, StudentProfile, User, db
    from services import exam_integrity
    from tests.desktop_exam_fixture import checked, complete
    from tests.exam_integrity_e2e_support import IntegritySandbox, exam_payload

    box = IntegritySandbox(library=True)
    app, queries = box.app, defaultdict(list)
    app.config["MOCK_EXAM_REPLACEMENT_ENABLED"] = True
    sound = io.BytesIO()
    with wave.open(sound, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(b"\x00\x01" * 8000 * 120)
    # A new paper needs its recording as a file, not only an address which answers.
    (Path.cwd() / "static/listening").mkdir(exist_ok=True)  # of the export
    recording = Path.cwd() / "static/listening/web-acceptance.wav"
    recording.write_bytes(sound.getvalue())
    checked(Path.cwd() / "static", recording.name)
    for kind in ("listening", "reading"):
        paper = complete(exam_payload(kind))
        box.paper(kind).write_text(json.dumps(paper))
        paper.update(id="other-" + kind, title="Spare " + kind)
        unit = paper["sections" if kind == "listening" else "passages"][0]
        unit["audio"] = "web-acceptance.wav"
        unit["groups"][0]["questions"][0].update(title="The other room has a window.")
        box.paper(kind).with_name(f"other-{kind}.json").write_text(json.dumps(paper))
    app.extensions["mock_exam_catalog"] = {
        kind: lambda kind=kind: [
            {"id": path.stem, "label": json.loads(path.read_text())["title"]}
            for path in sorted(box.paper(kind).parent.glob("*.json"))
        ]
        for kind in ("listening", "reading", "writing")
    }
    with app.app_context():
        for name in (
            "Neighbour",
            "Offline",
            "Account",
            "Writer",
            "Mover",
            "Twice",
            "Early",
            "Late",
        ):
            db.session.add(StudentProfile(full_name="Synthetic " + name))
        user = User(username="synthetic-account", role="student", password_hash="unused")
        db.session.add(user)
        db.session.flush()
        StudentProfile.query.filter_by(full_name="Synthetic Account").one().user_id = user.id
        db.session.add(
            MockExam(
                name="备用卷 Synthetic spare",
                pincode="SPARE",
                listening_test_id="other-listening",
                reading_test_id="other-reading",
                writing_test_id="synthetic-writing",
            )
        )
        db.session.commit()
        exam_integrity.set_policy(box.exam_id, "monitor")
        account = user.id

        @event.listens_for(db.engine, "before_cursor_execute")
        def count(*_args):
            if g:
                g.queries = g.get("queries", 0) + 1

    @app.after_request
    def note(response):
        if request.endpoint:
            queries[request.endpoint].append(g.get("queries", 0))
        return response

    @app.get("/__t/login/<who>")
    def lab_login(who):
        session.update(_user_id=str(box.teacher_id if who == "teacher" else account), _fresh=True)
        return redirect(request.args["next"])

    @app.get("/__t/state")
    def lab_state():
        columns = [c.name for c in MockExamSession.__table__.columns]
        rows = MockExamSession.query.order_by(MockExamSession.id).all()
        links = MockExamReplacement.query.order_by(MockExamReplacement.id).all()
        return jsonify(
            rows=[{name: str(getattr(row, name)) for name in columns} for row in rows],
            links=[[link.old_session_id, link.new_session_id, link.sent_count] for link in links],
        )

    @app.get("/__t/twin")
    def lab_twin():
        """A second sitting, as entering under a new name made one before profiles counted."""
        profile = StudentProfile.query.filter_by(full_name="Synthetic Twice").one()
        profile.full_name = "Synthetic Twice (moved)"
        row = MockExamSession(
            exam_id=box.exam_id,
            student_name=profile.full_name,
            student_profile_id=profile.id,
            access_token="twin",
        )
        db.session.add(row)
        db.session.commit()
        return jsonify(id=row.id)

    @app.get("/__t/recording/<state>")
    def lab_recording(state):
        away = recording.with_suffix(".away")
        recording.rename(away) if state == "gone" else away.rename(recording)
        return jsonify(ok=True)

    @app.get("/__t/queries")
    def lab_queries():
        return jsonify({k: [len(v), min(v), max(v)] for k, v in queries.items()})

    @app.get("/static/__integrity_fixture/audio.wav")
    @app.get("/__integrity_fixture/audio.wav")
    def lab_sound():
        return app.response_class(sound.getvalue(), mimetype="audio/wav")

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    threading.excepthook = lambda *_args: None
    app.run(host="127.0.0.1", port=port, use_reloader=False, threaded=True)


def drive(tree, out, part):
    out.mkdir(parents=True, exist_ok=True)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with open(out / "server.log", "w") as log:
        server = subprocess.Popen(
            [sys.executable, "-IB", str(Path(__file__).resolve()), "--serve", str(port)],
            cwd=tree,
            stdout=log,
            stderr=log,
        )
        try:
            return subprocess.run(
                ["node", str(HERE / "web.cjs"), str(port), str(out), part],
                env=os.environ | {"NODE_PATH": os.environ["D112_NODE_PATH"]},
                timeout=150,
            ).returncode
        finally:
            server.terminate()
            server.wait(10)


def main():
    export = runpy.run_path(str(HERE / "units.py"))["tree_with_tests"]
    out = Path(os.environ["D112_OUT"] or tempfile.gettempdir())
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        tree = export(folder)
        return int(any([drive(tree, out / part, part) for part in sys.argv[1:2] or PARTS]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(int(sys.argv[2]))
    else:
        raise SystemExit(main())
