"""Run each suite in its own disposable process. No fixture-control web routes."""

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "student-practice-w0-20261216"))
sys.path.append(str(HERE.parent / "student-practice-fixes-20261216"))
import fixture
import roles
from run import Quiet


def browser(site, password, tmp, mode):
    from models import PracticeSubmissionAttempt, ScoreRecord, User, db

    login, _ = roles.session(site, password, "a")
    _, links = roles.tasks(login)
    with site.app.app_context():
        staff = User(role="assistant", username="w0_staff", display_name="合成助教")
        staff.set_password(password)
        db.session.add(staff)
        db.session.commit()
    config = site.app.config
    config["PRACTICE_DESK_USER_IDS"] = "1,6"
    with make_server("127.0.0.1", 0, site.app, threaded=True, request_handler=Quiet) as server:
        host = "127.0.0.1:" + str(server.server_port)
        config["W0_HOST"] = host
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with subprocess.Popen(
                ["node", str(HERE / "browser.cjs")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                env=dict(os.environ, TMPDIR=str(tmp)),
            ) as child:
                data = dict(
                    origin="http://" + host,
                    password=password,
                    mode=mode,
                    links={k: links[k] for k in (1, 2)},
                )
                print(json.dumps(data), file=child.stdin, flush=True)
                result = None
                for line in child.stdout:
                    if line.startswith("{"):
                        result = json.loads(line)
                        continue
                    cmd = line.strip()
                    if cmd in ("classic", "trial"):
                        config["PRACTICE_DESK_ENABLED"] = cmd == "trial"
                    elif cmd in ("revoke", "activate"):
                        with site.app.app_context():
                            User.query.filter_by(username="w0_a").one().is_active = (
                                cmd == "activate"
                            )
                            db.session.commit()
                    else:
                        raise ValueError("unexpected control command")
                    print("done", file=child.stdin, flush=True)
                assert child.wait() == 0 and result
            if mode == "browser":
                with site.app.app_context():
                    for row in result["flows"]:
                        attempts = PracticeSubmissionAttempt.query.filter_by(
                            task_id=row["task"]
                        ).all()
                        assert len(attempts) == 1 and attempts[0].id == row["attempt"]
                        assert attempts[0].scope_number == 1
                        assert attempts[0].total_count == row["total"]
                        assert json.loads(attempts[0].answers_json)[row["question"]] == "w3trial"
                        score = ScoreRecord.query.filter(
                            ScoreRecord.assessment_name.endswith(f"（任务 #{row['task']}）")
                        ).one()
                        assert score.student_id == attempts[0].task.practice_student_id
                result["database"] = "four attempts matched four task scores and profiles"
            return result
        finally:
            server.shutdown()
            thread.join()


def run(mode, tmp):
    site = fixture.isolate(tmp, False)
    password = secrets.token_urlsafe(12)
    fixture.configure(site, password, False)
    if mode == "contracts":
        import checks_w3

        return checks_w3.check(site, password, tmp)
    if mode == "coverage":
        import sqlite3
        from contextlib import closing

        from sqlalchemy import text

        from scripts.practice_account_coverage import sample, summary

        with site.app.app_context(), site.db.engine.connect() as conn:
            conn.execute(text("PRAGMA query_only=ON"))
            fixtures = summary(conn.connection.driver_connection)
        assert fixtures["active_bindings"] == 4 and fixtures["inactive"] == 1
        with closing(sqlite3.connect(":memory:")) as conn:
            sample(conn)
            conn.execute("PRAGMA query_only=ON")
            edge = summary(conn)
            assert edge["live_profiles"] == 6 and edge["active_bindings"] == 2
            assert edge["web_password_present"] == 1 and edge["no_web_password_na"] == 1
            assert all(
                edge[k] == 1 for k in ("wrong_role", "inactive", "unbound", "missing_account")
            )
            assert (
                edge["duplicate_name_profiles"] == 2
                and edge["active_students_without_live_profile"] == 1
            )
        return {"w0": fixtures, "synthetic_edges": edge}
    return browser(site, password, tmp, mode)


if __name__ == "__main__":
    modes = ["coverage", "contracts", "browser", "devices"]
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["check", *modes], default="check", nargs="?")
    opts = parser.parse_args()
    if opts.mode == "check":
        report = {}
        for mode in modes:
            print("Checking " + mode, file=sys.stderr, flush=True)
            result = subprocess.check_output([sys.executable, "-B", __file__, mode], text=True)
            report.update(json.loads(result))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        with tempfile.TemporaryDirectory(prefix="sage-w3-") as folder:
            outcome = run(opts.mode, Path(folder).resolve())
            print(json.dumps({opts.mode: outcome}, ensure_ascii=False, indent=2))
