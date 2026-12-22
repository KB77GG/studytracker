"""Hidden Mac acceptance. Only fixed status names cross into the evidence."""

import fcntl
import json
import os
import re
import select
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from candidate import BASE, candidate  # noqa: E402

DESKTOP = HERE.parents[3] / "desktop"
ELECTRON = DESKTOP / "node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"
HOME = Path(os.environ["HOME"])
LAB = HOME.parent
TICKET = LAB / "approved-origin"


@contextmanager
def redirect_only(port, target):
    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", target + "/practice/desktop/")
            self.end_headers()

        def log_message(self, *args):
            pass

    class LocalServer(TCPServer):
        allow_reuse_address = True

    with LocalServer(("127.0.0.1", port), Redirect) as site:
        thread = threading.Thread(target=site.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield
        finally:
            site.shutdown()
            thread.join(5)
            assert not thread.is_alive()


@contextmanager
def process(entry):
    cmd = [
        ELECTRON,
        "--lab-hidden",
        "--no-activate",
        "--use-mock-keychain",
        "--disable-background-networking",
        "--mute-audio",
        f"--user-data-dir={HOME / 'profile'}",
        entry,
    ]
    child = subprocess.Popen(
        cmd,
        cwd=DESKTOP,
        env={k: os.environ[k] for k in ("PATH", "LANG", "HOME", "TMPDIR")},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.communicate(timeout=5)


def standalone(expected):
    with process(DESKTOP) as child:
        _, err = child.communicate(timeout=15)
        assert child.returncode == expected and ("LAB_START_DENIED" in err) == (expected == 2)


def drive(payload, server, steps):
    with process(HERE / "driver.cjs") as child:
        request = LAB / "request"
        deadline = time.monotonic() + 68
        data = json.dumps(payload)
        while True:
            try:
                out, err = child.communicate(data, timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                data = None
                assert time.monotonic() < deadline, "Electron timed out"
            if request.exists():
                step = request.read_text()
                request.unlink()
                assert steps and step == steps.pop(0)
                if step == "unlock":
                    output = server.run.data / "unlock.json"
                    server.run.run(
                        "probe", "--probe", str(HERE / "exam.py"), "--out", str(output), timeout=30
                    )
                    assert json.loads(output.read_text())["exam"]["unlocked"]
                elif step == "expire":
                    path = server.run.data / "app.sqlite"
                    assert path.is_file() and not path.is_symlink() and "w6-d0-env-" in str(path)
                    with closing(sqlite3.connect(path)) as conn:
                        assert (
                            conn.execute(
                                "UPDATE mock_exam_session SET reading_deadline_at=datetime('now','+2 seconds') WHERE current_section='reading'"
                            ).rowcount
                            == 1
                        )
                        conn.commit()
                elif step == "second":
                    standalone(0)
                elif step == "restore":
                    cache = server.run.data / "uploads/tts_cache"
                    (held,) = cache.glob("*_dict_derive_*.held")
                    assert not held.is_symlink() and not held.with_suffix(".mp3").exists()
                    held.rename(held.with_suffix(".mp3"))
                elif step == "offline":
                    server.stop()
                    assert server.run.stops[-1]["exit"] == 0 and not server.run.stops[-1]["forced"]
                elif step == "restart":
                    server.start("F6", duration=180)
                else:
                    raise AssertionError("unexpected command")
                (LAB / "ack").touch()
        if child.returncode or "LAB_PASS" not in out.splitlines():
            safe = [
                line
                for line in out.splitlines()
                if line.startswith("CHECK ") and all(c.isalnum() or c in " -_" for c in line)
            ]
            print("Last checks", safe[-12:], child.returncode, "denied", "LAB_START_DENIED" in err)
            raise AssertionError("Electron acceptance failed")
        assert not steps
        return [line[6:] for line in out.splitlines() if line.startswith("CHECK ")]


def verify(report):
    with candidate(report) as (case, server, env), socket.socket() as trap:
        trap.bind(("127.0.0.1", 0))
        trap.listen()
        other = f"http://127.0.0.1:{trap.getsockname()[1]}"
        print("CANDIDATE_READY", flush=True)
        standalone(2)
        TICKET.write_text(json.dumps({"parent": os.getpid(), "origin": "https://example.invalid"}))
        standalone(2)
        TICKET.write_text(json.dumps({"parent": -1, "origin": other}))
        standalone(2)
        TICKET.write_text(json.dumps({"parent": os.getpid(), "origin": server.origin}))
        report["startupRejected"] = ["missing-approval", "non-loopback", "unrelated-launcher"]
        manifest = case.seed_manifest
        user = manifest["pwa1"]["users"]["b"]
        tasks = manifest["pwa1"]["tasks"]["b"]
        kind = report["subject"]
        read = kind == "reading"
        material = "ielts10_test1_reading" if read else "ielts18_test3"
        correct, total, accuracy, wrong = (1, 2, 50, [4]) if read else (3, 4, 75, [12])
        report["journey"] = drive(
            {
                "origin": server.origin,
                "other": other,
                "mode": "journey",
                "online": report["online"],
                "sound": report["sound"],
                "username": user["username"],
                "password": manifest["password"],
                "name": user["name"],
                "task": tasks["vocabulary"]["id"],
                "subject": kind,
                "material": material,
                "passages": [tasks[k]["id"] for k in ("reading", "reading_p3")]
                if kind != "words"
                else [],
                "otherTask": manifest["pwa1"]["tasks"]["a"]["vocabulary"]["id"],
            },
            server,
            (
                (["unlock"] if report["online"] else ["unlock", "offline", "restart", "expire"])
                if kind == "exam"
                else []
                if report["online"]
                else ["restore"]
                if report["sound"]
                else ["offline", "restart"] * (2 if kind == "words" else 1)
            )
            + ([] if kind == "exam" else ["second", "second"]),
        )
        print("JOURNEY_OK", flush=True)
        report["refused"] = drive(
            {
                "origin": server.origin,
                "mode": "refused",
                "username": manifest["pwa1"]["users"]["a"]["username"],
                "password": manifest["password"],
            },
            server,
            [],
        )
        print("REFUSAL_OK", flush=True)
        assert server.stop() == 0 and not case.stops[-1]["forced"]
        # Same approved port, only an empty 302. No credentials sent to the redirect fixture.
        with redirect_only(server.port, other):
            report["redirect"] = drive(
                {"mode": "redirect", "origin": server.origin, "other": other}, server, []
            )
        print("REDIRECT_OK", flush=True)
        assert env.wait_port_closed(server.port)
        report["coldOffline"] = drive(
            {"mode": "coldOffline", "origin": server.origin}, server, ["restart"]
        )
        report["relaunch"] = drive(
            {"mode": "relaunch", "origin": server.origin}, server, ["offline", "restart"]
        )
        assert not select.select([trap], [], [], 0)[0], "request reached another port"
        assert server.child.poll() is None
        assert server.stop() == 0 and not case.stops[-1]["forced"]
        db = case.data / "app.sqlite"
        assert env.inside(db, case.data) and not db.is_symlink()
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            for table in ("student_saved_word", "practice_qr_login"):
                assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
            if kind == "exam":
                row = conn.execute(
                    "SELECT status,listening_correct,listening_total,reading_correct,reading_total,reading_auto_submitted FROM mock_exam_session"
                ).fetchall()
                assert row == [("submitted", 3, 7, 1, 6, int(not report["online"]))], row
                assert conn.execute("SELECT COUNT(*) FROM mock_exam_review").fetchone() == (1,)
                state = conn.execute(
                    "SELECT leave_count,unlock_count,copy_blocked_count,paste_blocked_count,acked_at IS NOT NULL,last_seen_at IS NOT NULL FROM exam_integrity_state"
                ).fetchone()
                assert state == (2 if report["online"] else 3, 1, 2, 2, 1, 1), state
                counts = dict(
                    conn.execute("SELECT type,count(*) FROM exam_integrity_event GROUP BY type")
                )
                assert (
                    counts["locked"] == state[0] - 1
                    and counts["leave"] == state[0]
                    and counts["desktop_start"] == 2
                )
                assert conn.execute(
                    "SELECT count(*) FROM exam_integrity_event WHERE detail_json LIKE '%private-value%'"
                ).fetchone() == (0,)
                report.update(
                    events=counts,
                    syntheticNativeEvents=True,
                    listening=[3, 7],
                    reading=[1, 6],
                    auto=not report["online"],
                )
            elif kind == "words":
                from audit import audit

                audit(conn, report, tasks["vocabulary"]["id"], user)
            else:
                clicked, receipt = json.loads((LAB / "observed").read_text())
                assert clicked in (tasks["reading"]["id"], tasks["reading_p3"]["id"])
                assert conn.execute(
                    "SELECT count(*) FROM task WHERE (reading_access_token IS NOT NULL OR listening_access_token IS NOT NULL) AND id IN (?,?,?)",
                    tuple(tasks[k]["id"] for k in ("reading", "reading_p1", "reading_p3")),
                ).fetchone() == (0,)
                assert conn.execute(
                    f"SELECT task_id,attempt_count,correct_count,total_count,accuracy FROM {kind}_test_submission"
                ).fetchall() == [(clicked, 1, correct, total, accuracy)]
                assert conn.execute("SELECT count(*) FROM practice_round").fetchone() == (1,)
                assert conn.execute(
                    "SELECT count(*) FROM practice_submission_attempt"
                ).fetchone() == (1,)
                rows = conn.execute(
                    "SELECT a.id,a.task_id,a.kind,a.test_id,a.scope_number,a.attempt_number,a.correct_count,a.total_count,"
                    "t.status,t.practice_student_id,t.accuracy,r.student_id,a.wrong_numbers_json,a.answers_json,"
                    "r.key=r.canonical_key,length(r.material_version) FROM practice_submission_attempt a "
                    "JOIN task t ON t.id=a.task_id JOIN practice_round r ON r.attempt_id=a.id"
                ).fetchall()
                assert len(rows) == 1
                row = rows[0]
                assert row[:12] == (
                    receipt,
                    clicked,
                    kind,
                    material,
                    2,
                    1,
                    correct,
                    total,
                    "done",
                    user["profile"],
                    accuracy,
                    user["profile"],
                )
                assert [int(v) for v in json.loads(row[12])] == wrong
                answers = (
                    {"q3": "April", "q4": "steel"}
                    if read
                    else {"q11": "Monday", "q12": "museum", "q13,q14": "A,C"}
                )
                assert json.loads(row[13]) == answers and row[14:] == (1, 64)
                if not read:
                    observed = json.loads((LAB / "playback").read_text())
                    assert conn.execute(
                        "SELECT material_version FROM practice_round"
                    ).fetchone() == (observed.pop("version"),)
                    assert set(observed) == {
                        "pausedMs",
                        "afterResumeMs",
                        "restoredMs",
                        "afterSwitchMs",
                    }
                    assert all(
                        type(value) is int and 0 < value <= 18000 for value in observed.values()
                    )
                    report["playback"] = observed
                scores = conn.execute(
                    "SELECT component_scores,assessment_name FROM score_record WHERE student_id=?",
                    (user["profile"],),
                ).fetchall()
                assert len(scores) == 1 and scores[0][1].endswith(f"（任务 #{clicked}）")
                score = json.loads(scores[0][0])
                assert [score[k] for k in ("raw_score", "total_questions", "accuracy")] == [
                    correct,
                    total,
                    accuracy,
                ]
                report[kind] = dict(
                    rounds=1,
                    attempts=1,
                    submissions=1,
                    scoreRecords=1,
                    accuracy=accuracy,
                    correct=correct,
                    total=total,
                    wrong=wrong,
                    sameOwnerTaskUnitAndReceipt=True,
                    generatedTokens=0,
                    savedWords=0,
                )
            assert conn.execute("SELECT COUNT(*) FROM mock_exam_session").fetchone() == (
                int(kind == "exam"),
            )
        report["mockSessions"] = int(kind == "exam")
        report["qrRows"] = 0
        report["otherPortConnections"] = 0
        assert not any(value in json.dumps(report) for value in case.secrets())
        assert not env.leftover(str(HOME / "profile"))
        assert not any((HOME / "downloads").iterdir())
        report["downloadFiles"] = 0


def main():
    if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):
        raise SystemExit("Use run.sh with Python -I -B")
    assert re.fullmatch(r"/private/tmp/spd17\.[a-zA-Z0-9]+", str(LAB))
    assert HOME == LAB / "home" and Path(os.environ["TMPDIR"]) == LAB / "temp"
    assert not os.path.lexists(TICKET) and LAB.resolve() == LAB
    assert ELECTRON.is_file() and (DESKTOP / "dist/main/index.js").is_file()
    assert all(
        v in ("--reading", "--online", "--listening", "--sound", "--exam") for v in sys.argv[1:]
    )
    report = {
        "online": "--online" in sys.argv,
        "sound": "--sound" in sys.argv,
        "subject": "exam"
        if "--exam" in sys.argv
        else "reading"
        if "--reading" in sys.argv
        else "listening"
        if "--listening" in sys.argv
        else "words",
        "base": BASE,
        "cleanup": {},
        "architecture": os.uname().machine,
        "electron": (DESKTOP / "node_modules/electron/dist/version").read_text().strip(),
    }
    assert not report["sound"] or report["subject"] == "words"
    pkg = json.loads((DESKTOP / "package.json").read_bytes())
    assert report["electron"] == pkg["devDependencies"]["electron"]
    # Bound independent launches as well as Electron's per-profile native lock.
    with Path(__file__).open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        verify(report)
    print("D17_PASS", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
