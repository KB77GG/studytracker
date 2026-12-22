"""Run one Mac lab at a time. Only the service child loads the exported application."""

import fcntl
import json
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lab import BASE, OLD, ROOT, candidate  # noqa: E402

DESKTOP = ROOT / "desktop"
ELECTRON = DESKTOP / "node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"
HOME = Path(os.environ["HOME"])
LAB = HOME.parent
TICKET = LAB / "approved-origin"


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


def read(path):
    assert path.name == "app.sqlite" and path.is_file() and path.resolve() == path
    assert path.is_relative_to(LAB / "temp") and "w6-d0-env-" in str(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        (session,) = db.execute("SELECT * FROM mock_exam_session")
        state = db.execute("SELECT * FROM exam_integrity_state").fetchone()
        (policy,) = db.execute(
            "SELECT mode,max_leaves,max_hidden_seconds FROM exam_integrity_policy"
        )
        assert tuple(policy) == ("enforce", 3, 60)
        events = dict(db.execute("SELECT type,count(*) FROM exam_integrity_event GROUP BY type"))
        leaves = [
            round(r[0], 3)
            for r in db.execute(
                "SELECT duration_seconds FROM exam_integrity_event WHERE type='leave' ORDER BY id"
            )
        ]
        reviews = db.execute("SELECT COUNT(*) FROM mock_exam_review").fetchone()[0]
        assert not db.execute("SELECT count(*) FROM practice_qr_login").fetchone()[0]
        return session, state, events, leaves, reviews


def elapsed(a, b):
    return round((datetime.fromisoformat(a) - datetime.fromisoformat(b)).total_seconds(), 3)


def progress(db, started, lab, *, compact=False):
    row, state, _, _, reviews = read(db)
    now = datetime.now(UTC).replace(tzinfo=None).isoformat()
    result = dict(
        elapsed=round(time.monotonic() - started, 2),
        section=row["current_section"],
        reviews=reviews,
    )
    if state and state["last_seen_at"]:
        result.update(
            leaves=state["leave_count"],
            locked=bool(state["is_locked"]),
            lastSeenAgo=elapsed(now, state["last_seen_at"]),
        )
    for key in ("listening", "reading"):
        begin = row[key + "_started_at"]
        if begin:
            result[key] = dict(
                limit=elapsed(row[key + "_deadline_at"], begin),
                elapsed=elapsed(row[key + "_submitted_at"] or now, begin),
                saved=len(json.loads(row[key + "_answers_json"] or "{}")),
                auto=bool(row[key + "_auto_submitted"]),
            )
            if row[key + "_submitted_at"]:
                result[key].update(
                    delay=elapsed(row[key + "_submitted_at"], row[key + "_deadline_at"]),
                    correct=row[key + "_correct"],
                    total=row[key + "_total"],
                )
    if lab.exists():
        client = result["client"] = json.loads(lab.read_bytes())
        if compact:
            net = client.pop("network", [])
            client["requestsRetained"] = len(net)
            client["failures"] = [
                {k: v for k, v in r.items() if k != "playback"} for r in net if r["error"]
            ]
            client["tracks"] = [
                {k: t[k] for k in ("part", "last", "updates", "ended") if k in t}
                for t in client.get("tracks", [])
            ]
    print("D18_PROGRESS", json.dumps(result))


def audit(db, report):
    row, state, events, leaves, reviews = read(db)
    assert (row["current_section"], row["status"], reviews) == ("finished", "submitted", 1)
    report.update(events=events, leavesSeconds=leaves, reviews=reviews)
    for key, n, band in (("listening", 30, 7.0), ("reading", 35, 8.0)):

        def col(suffix, key=key):
            return row[key + "_" + suffix]

        assert (col("correct"), col("total"), col("ielts_score"), col("auto_submitted")) == (
            n,
            40,
            band,
            1,
        )
        assert json.loads(col("answers_json")) == {
            str(i): "orchard" if i <= n else "wrong" for i in range(1, 41)
        }
        limit = elapsed(col("deadline_at"), col("started_at"))
        late = elapsed(col("submitted_at"), col("deadline_at"))
        report[key] = dict(
            limit=limit,
            delay=late,
            duration=col("duration_seconds"),
            correct=n,
            total=40,
            band=band,
            auto=True,
        )
        assert limit == report[key + "Limit"] and 0 <= late < 90
        assert limit <= col("duration_seconds") <= limit + late + 0.001
    assert row["reading_started_at"] >= row["listening_submitted_at"]
    assert state["hidden_at"] is None and state["is_locked"] and state["unlock_count"] == 1
    count = 3 if report["mode"] == "seconds" else 4
    assert state["leave_count"] == events["leave"] == len(leaves) == count
    assert events["locked"] == events["desktop_start"] == events["ack"] == 2
    assert events["hidden"] == events["blur"] == events["visible"] == count + 1
    assert all(x >= 2 for x in leaves)
    assert events["unlock"] == 1 and state["locked_reason"] == "离开次数达到上限"
    # Only blur/hidden/visible and heartbeats use /event here. Subtract one
    # more per section in case an event racing the deadline received "next".
    report["heartbeatLowerBound"] = {}
    for section, intervals in (("listening", 1), ("reading", count)):
        lower = report["client"]["acceptedEvents"][section] - intervals * 3 - 1
        report["heartbeatLowerBound"][section] = lower
        assert lower >= report[section + "Limit"] // 15

    assert (sum(leaves[:2]) >= 60) == (count == 3)
    assert not events.get("heartbeat_gap") and not events.get("device_conflict")
    report["lastSeenBeforeReceipt"] = elapsed(row["reading_submitted_at"], state["last_seen_at"])
    assert 0 <= report["lastSeenBeforeReceipt"] < 60


def handle(step, server, report, path):
    case = server.run
    row, state, events, _, reviews = read(path)
    assert reviews == 0
    if step == "unlock":
        assert state["is_locked"] and events["locked"] == 1 and not state["unlock_count"]
        if report["mode"] != "seconds":
            assert events["hidden"] == events["visible"] == events["blur"] == 4
            assert not state["hidden_at"] and state["leave_count"] == 3
            report["afterReconnect"] = dict(leaves=3, closedIntervals=4, locks=1)
        duration = report["mode"] == "seconds"
        assert events["leave"] == state["leave_count"] == (2 if duration else 3)
        assert state["locked_reason"] == (
            "累计离开时间达到上限" if duration else "离开次数达到上限"
        )
        assert (state["hidden_seconds"] >= 60) == duration
        report["firstLock"] = dict(
            leaves=state["leave_count"],
            seconds=round(state["hidden_seconds"], 3),
            reason="duration" if duration else "count",
        )
        output = case.data / "unlock.json"
        case.run("probe", "--probe", str(OLD / "exam.py"), "--out", str(output), timeout=45)
        assert json.loads(output.read_text())["exam"]["unlocked"]
    elif step == "offline":
        assert not state["is_locked"] and state["leave_count"] == 2
        assert server.stop() == 0 and not case.stops[-1]["forced"]
    elif step == "restart":
        assert state["leave_count"] == 2 and not state["is_locked"]
        assert (
            events["hidden"] == events["visible"] == events["blur"] == 3 and not state["hidden_at"]
        )
        report["beforeReconnect"] = dict(leaves=2, closedIntervals=3, locks=0)
        server.start("F6", duration=report["serviceLimit"])
    elif step in ("listening", "reading", "relocked"):
        key = "reading" if step == "relocked" else step
        n = 30 if key == "listening" else 35
        assert json.loads(row[key + "_answers_json"]) == {
            str(i): "orchard" if i <= n else "wrong" for i in range(1, 41)
        }
        assert elapsed(row[key + "_deadline_at"], row[key + "_started_at"]) == report[key + "Limit"]
        assert bool(state["is_locked"]) == (step == "relocked")
        if step == "relocked":
            assert state["unlock_count"] == 1 and events["locked"] == 2
    else:
        raise AssertionError("unexpected step")


def interrupt_once(server):
    # Only --bulk, after stopping our own server. Model a restart in which
    # the listener closes with an outstanding request. Never read its data.
    assert server.child is None
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", server.port))
        listener.settimeout(8)
        listener.listen(1)
        (LAB / "ack").touch()
        connection, _ = listener.accept()
        with connection:
            time.sleep(0.1)


def drive(case, server, report, path):
    steps = (
        ["listening", "reading"]
        + ([] if report["mode"] == "seconds" else ["offline", "restart"])
        + ["unlock", "relocked"]
    )
    seed = case.seed_manifest
    data = json.dumps(
        dict(
            origin=server.origin,
            username=seed["pwa1"]["users"]["b"]["username"],
            password=seed["password"],
            mode=report["mode"],
            seconds=report["trackSeconds"],
        )
    )
    started = time.monotonic()
    deadline = started + report["serviceLimit"] - 60
    next_progress = started + 120 if report["mode"] == "full" else started + 15
    request = LAB / "request"
    with process(HERE / "driver.cjs") as child:
        while True:
            try:
                out, err = child.communicate(data, timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                data = None
                assert time.monotonic() < deadline, "Electron timed out"
            if request.exists():
                step = request.read_text()
                request.unlink()
                assert steps and steps.pop(0) == step
                handle(step, server, report, path)
                if report["mode"] == "bulk" and step == "offline":
                    interrupt_once(server)
                    report["controlledClose"] = True
                else:
                    (LAB / "ack").touch()
                print("D18_STEP", step)
                if report["mode"] in ("full", "bulk"):
                    progress(path, started, LAB / "progress")
            if time.monotonic() >= next_progress:
                progress(path, started, LAB / "progress", compact=True)
                next_progress = time.monotonic() + (120 if report["mode"] == "full" else 20)
        report["wallSeconds"] = round(time.monotonic() - started, 3)
        assert (
            report["wallSeconds"] >= report["listeningLimit"] + report["readingLimit"]
            or child.returncode
        )
        if child.returncode or "D18_CLIENT_PASS" not in out.splitlines():
            print("D18_CLIENT_FAILURE", child.returncode, "denied", "LAB_START_DENIED" in err)
            for line in out.splitlines():
                if re.fullmatch(r"CHECK [a-zA-Z0-9_-]+", line):
                    print(line)
            raise AssertionError("Electron acceptance failed")
        assert not steps
        report["client"] = json.loads((LAB / "result").read_bytes())


def main():
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode
    assert re.fullmatch(r"/private/tmp/spd17\.[a-zA-Z0-9]+", str(LAB))
    assert HOME == LAB / "home" and Path(os.environ["TMPDIR"]) == LAB / "temp"
    assert not os.path.lexists(TICKET) and LAB.resolve() == LAB
    assert ELECTRON.is_file() and (DESKTOP / "dist/main/index.js").is_file()
    assert len(sys.argv) == 2 and sys.argv[1] in (
        "--short",
        "--full",
        "--native",
        "--seconds",
        "--bulk",
    )
    mode = sys.argv[1][2:]
    full = mode == "full"
    report = dict(
        mode=mode,
        base=BASE,
        cleanup={},
        policy=["enforce", 3, 60],
        trackSeconds=450 if full else 10 if mode == "bulk" else 5,
        listeningLimit=1920 if full else 60,
        readingLimit=3600 if full else 120 if mode == "seconds" else 60,
        serviceLimit=6300 if full else 420,
        electron=(DESKTOP / "node_modules/electron/dist/version").read_text().strip(),
    )
    assert (
        report["electron"]
        == json.loads((DESKTOP / "package.json").read_bytes())["devDependencies"]["electron"]
    )
    with Path(__file__).open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with candidate(report) as (case, server, env):
            path = case.data / "app.sqlite"
            read(path)
            print("D18_PRIVATE_DB", path)
            TICKET.write_text(json.dumps({"parent": os.getpid(), "origin": server.origin}))
            started = time.monotonic()
            try:
                drive(case, server, report, path)
                assert server.child.poll() is None
                assert server.stop() == 0 and not case.stops[-1]["forced"]
                assert env.wait_port_closed(server.port)
                assert not env.leftover(str(HOME / "profile"))
                assert not any((HOME / "downloads").iterdir())
                audit(path, report)
            except Exception:
                progress(path, started, LAB / "progress")
                raise
            assert not any(s in json.dumps(report) for s in case.secrets())
    print("D18_PASS", json.dumps(report))


if __name__ == "__main__":
    main()
