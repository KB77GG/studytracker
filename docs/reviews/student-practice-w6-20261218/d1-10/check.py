"""Run one Mac lab at a time. Only the service child loads the exported application."""

import fcntl
import json
import os
import re
import signal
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
    print("D110_PROGRESS", json.dumps(result))


def expected(section, changed=False):
    n = 30 if section == "listening" else 35
    result = {str(i): "orchard" if i <= n else "wrong" for i in range(1, 41)}
    if changed:
        result["1"] = "changed"
    return result


def audit(db, report):
    row, state, events, leaves, reviews = read(db)
    mode = report["mode"]
    assert (row["current_section"], row["status"], reviews) == ("finished", "submitted", 1)
    report.update(events=events, leavesSeconds=leaves, reviews=reviews)
    for key in ("listening", "reading"):

        def col(k, key=key):
            return row[key + "_" + k]

        changed = mode == "long" and key == "reading"
        auto = mode in ("deadline", "cutoff") or (mode == "locked" and key == "reading")
        n = 30 if key == "listening" else 34 if changed else 35
        assert (col("correct"), col("total"), col("auto_submitted")) == (
            n,
            40,
            int(auto),
        )
        assert json.loads(col("answers_json")) == expected(key, changed)
        limit = elapsed(col("deadline_at"), col("started_at"))
        late = elapsed(col("submitted_at"), col("deadline_at"))
        assert limit == report[key + "Limit"] and (late > 0) == auto
        report[key] = dict(
            limit=limit,
            delay=late,
            duration=col("duration_seconds"),
            correct=n,
            total=40,
            band=col("ielts_score"),
            auto=bool(col("auto_submitted")),
        )
    assert row["reading_started_at"] >= row["listening_submitted_at"]
    assert not state["hidden_at"] and bool(state["is_locked"]) == (mode in ("locked", "cutoff"))
    assert not state["device_conflict_count"]
    count = {"wake": 4, "cutoff": 2, "crash": 3, "deadline": 2, "locked": 4}.get(mode, 0)
    assert state["leave_count"] == len(leaves) == events.get("leave", 0) == count
    for kind in ("hidden", "visible", "blur"):
        assert events.get(kind, 0) == (
            0 if mode == "cutoff" and kind == "visible" else count + int(mode == "wake")
        )
    assert events["desktop_start"] == events["ack"] == 2
    assert state["unlock_count"] == report["unlocks"] == int(mode in ("crash", "locked", "wake"))
    assert events.get("locked", 0) == {"cutoff": 1, "wake": 1, "crash": 1, "locked": 2}.get(mode, 0)
    assert events.get("heartbeat_gap", 0) == int(mode in ("long", "deadline", "cutoff"))
    if mode == "long":
        assert report["outages"][0] > 60
    if mode == "wake":
        assert 7 <= leaves[0] <= 16 and all(2 <= x <= 4 for x in leaves[1:])
    elif mode == "cutoff":
        assert state["locked_section"] == "reading"
        assert state["locked_at"] == row["reading_deadline_at"] < row["reading_submitted_at"]
        assert state["hidden_seconds"] >= 60 and abs(sum(leaves) - state["hidden_seconds"]) < 0.002
        expected_seconds = []
        for subject, stamp, duration in zip(
            ("listening", "reading"), report["clients"][0].pop("edges"), leaves, strict=True
        ):
            deadline = datetime.fromisoformat(row[subject + "_deadline_at"]).replace(tzinfo=UTC)
            seconds = round(deadline.timestamp() - stamp / 1000, 3)
            assert 30 < seconds < 60 and abs(duration - seconds) < 0.75
            expected_seconds.append(seconds)
        report["cutoff"] = dict(
            expectedSeconds=expected_seconds,
            totalSeconds=state["hidden_seconds"],
            lockAtReadingDeadline=True,
            onlyConfirmedDraft=True,
        )
    else:
        assert all(2 <= x <= 5 for x in leaves)
    assert sum(r["manualRequests"] for r in report["clients"]) == {
        "cutoff": 0,
        "deadline": 0,
        "locked": 1,
    }.get(mode, 2)
    assert sum(r["lockedWritesDenied"] for r in report["clients"]) == {
        "wake": 1,
        "crash": 2,
        "locked": 2,
    }.get(mode, 0)
    assert sum(r.get("freezes", 0) for r in report["clients"]) == {
        "cutoff": 2,
        "deadline": 2,
        "locked": 1,
    }.get(mode, 0)
    assert not list((HOME / "profile").glob("exam-*-*"))
    assert len(report["clients"]) == (4 if mode == "crash" else 1)
    assert report["clients"][-1]["receipt"]["count"] == 80


def drive(case, server, report, path, env):
    seed = case.seed_manifest
    started = time.monotonic()
    request = LAB / "request"
    mode = report["mode"]
    steps = {
        "crash": [
            "listening",
            "offline",
            "crash",
            "resumed",
            "reading",
            "offline",
            "crash",
            "locked",
            "crash",
            "locked",
            "unlock",
        ],
        "long": ["listening", "reading", "offline", "restart", "changed"],
        "deadline": ["listening", "offline", "restart", "reading", "offline", "restart"],
        "wake": ["listening", "offline", "restart", "reading", "locked", "unlock"],
        "cutoff": ["listening", "offline", "restart", "reading", "offline", "restart"],
        "online": ["listening", "reading"],
        "locked": [
            "listening",
            "reading",
            "offline",
            "restart",
            "locked",
            "unlock",
            "relocked",
            "offline",
            "restart",
        ],
    }[mode]
    initial = {}
    closed = None
    device = None

    def restart():
        assert server.child is None
        report["outages"].append(round(time.monotonic() - closed, 3))
        server.start("F6", duration=report["serviceLimit"])

    for phase in range(4 if mode == "crash" else 1):
        data = json.dumps(
            dict(
                origin=server.origin,
                username=seed["pwa1"]["users"]["b"]["username"],
                password=seed["password"],
                mode=mode,
                visual=report["visual"],
                seconds=report["trackSeconds"],
                phase=phase,
            )
        )
        crash = False
        with process(HERE / "driver.cjs") as child:
            while True:
                try:
                    out, err = child.communicate(data, timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    data = None
                    assert time.monotonic() - started < report["serviceLimit"] - 30
                if not request.exists():
                    continue
                step = request.read_text()
                request.unlink()
                print("D110_STEP", phase, step, round(time.monotonic() - started, 2))
                assert steps.pop(0) == step
                row, state, events, leaves, reviews = read(path)
                assert not reviews and not state["device_conflict_count"]
                for k in ("listening", "reading"):
                    if row[k + "_started_at"]:
                        clocks = (row[k + "_started_at"], row[k + "_deadline_at"])
                        assert initial.setdefault(k, clocks) == clocks
                if step == "offline":
                    assert server.stop() == 0 and not case.stops[-1]["forced"]
                    assert env.wait_port_closed(server.port)
                    closed = time.monotonic()
                elif step == "restart":
                    restart()
                elif step == "crash":
                    key = row["current_section"]
                    assert json.loads(row[key + "_answers_json"]) == expected(key)
                    assert state["leave_count"] == phase + 1
                    assert child.poll() is None and os.getpgid(child.pid) == child.pid
                    crash = True
                    os.killpg(child.pid, signal.SIGKILL)
                    out, err = child.communicate(timeout=10)
                    assert child.returncode == -signal.SIGKILL
                    report["kills"] += 1
                    break
                elif step == "unlock":
                    assert (
                        state["is_locked"] and events["locked"] == 1 and not state["unlock_count"]
                    )
                    output = case.data / "unlock.json"
                    case.run(
                        "probe", "--probe", str(OLD / "exam.py"), "--out", str(output), timeout=45
                    )
                    assert json.loads(output.read_text())["exam"]["unlocked"]
                    report["unlocks"] += 1
                else:
                    key = row["current_section"]
                    assert json.loads(row[key + "_answers_json"]) == expected(
                        key, step == "changed"
                    )
                    if step == "locked":
                        assert (
                            state["is_locked"]
                            and events["locked"] == 1
                            and state["leave_count"] == (4 if mode == "wake" else 3)
                        )
                    elif step == "relocked":
                        assert (
                            state["is_locked"]
                            and events["locked"] == 2
                            and state["leave_count"] == 4
                        )
                    elif step == "resumed":
                        assert not state["is_locked"] and state["leave_count"] == 2
                    elif step == "changed":
                        assert not state["leave_count"] and events["heartbeat_gap"] == 1
                    else:
                        assert step == key
                (LAB / "ack").touch()
            if not crash and (child.returncode or "D110_CLIENT_PASS" not in out.splitlines()):
                for line in out.splitlines():
                    if re.fullmatch(r"CHECK [a-zA-Z0-9_-]+", line):
                        print(line)
                print("D110_FAILURE", child.returncode, "denied", "LAB_START_DENIED" in err)
                raise AssertionError("client")
            client = json.loads((LAB / "result").read_bytes())
            (LAB / "result").unlink()
            report["clients"].append(client)
            assert not client["errors"] and not client["focus"] and client["windows"] == 1
            identity = (HOME / "profile/exam-device").stat().st_ino
            if not device:
                device = identity
            assert device == identity
            if phase:
                assert client["reauthenticated"]
            if crash:
                (journal,) = (HOME / "profile").glob("exam-*-*")
                record = json.loads(journal.read_bytes())
                assert record.keys() == {"pending", "dirty", "events", "page"}
                assert not any(w in journal.read_text() for w in ("orchard", "changed", "wrong"))
                if phase < 2:
                    assert record["dirty"] and [e["type"] for e in record["events"]] == [
                        "blur",
                        "hidden",
                        "visible",
                    ]
                    assert client["offlineFailures"] > 0
                else:
                    assert not record["events"]
                if not phase:
                    time.sleep(3)
                if server.child is None:
                    restart()
            for _ in range(40):
                if not env.leftover(str(HOME / "profile")):
                    break
                time.sleep(0.1)
            assert not env.leftover(str(HOME / "profile"))
    assert not steps
    report["wallSeconds"] = round(time.monotonic() - started, 3)
    if mode == "crash":
        a, b = report["clients"][:2]

        def position(row):
            assert row["rate"] == 1 and row["paused"] == (row == a["beforeKill"])
            return (row["part"] - 1) * report["trackSeconds"] + row["offset"]

        assert position(b["restarted"]) > position(a["beforeKill"]) + 0.5
        assert min(b["ranges"]) == b["restarted"]["part"] == 2


def main():
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode
    assert re.fullmatch(r"/private/tmp/spd17\.[a-zA-Z0-9]+", str(LAB))
    assert HOME == LAB / "home" and Path(os.environ["TMPDIR"]) == LAB / "temp"
    assert not os.path.lexists(TICKET) and LAB.resolve() == LAB
    assert ELECTRON.is_file() and (DESKTOP / "dist/main/index.js").is_file()
    assert (len(sys.argv) == 2 or sys.argv[2:] == ["--visual"]) and sys.argv[1] in (
        "--online",
        "--wake",
        "--cutoff",
        "--deadline",
        "--locked",
        "--crash",
        "--long",
    )
    mode = sys.argv[1][2:]
    report = dict(
        mode=mode,
        visual=len(sys.argv) == 3,
        base=BASE,
        cleanup={},
        policy=["enforce", 3, 60],
        clients=[],
        outages=[],
        kills=0,
        unlocks=0,
        trackSeconds=10 if mode == "crash" else 7 if mode == "wake" else 4,
        listeningLimit=60,
        readingLimit=120 if mode == "long" else 60,
        serviceLimit=330,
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
            print("D110_PRIVATE_DB", path)
            TICKET.write_text(json.dumps({"parent": os.getpid(), "origin": server.origin}))
            started = time.monotonic()
            try:
                drive(case, server, report, path, env)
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
    if report["visual"]:
        folder = HERE / "screens" / mode
        assert folder.resolve() == folder
        folder.mkdir(parents=True, exist_ok=True)
        for pic in LAB.glob("*.png"):
            assert re.fullmatch(
                r"(desk|check|ready|reading-check|reading-ready|listening|reading|offline|locked|recovering|expired|receipt)-(1024|1280)[.]png",
                pic.name,
            )
            dest = folder / pic.name
            assert dest.resolve() == dest and pic.resolve() == pic
            dest.write_bytes(pic.read_bytes())
    print("D110_PASS", json.dumps(report))


if __name__ == "__main__":
    main()
