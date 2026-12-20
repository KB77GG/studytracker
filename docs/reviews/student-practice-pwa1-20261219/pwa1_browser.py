"""Browser cases (``pwa1_browser.cjs``) against one isolated backend, and their supervisor.

The Node driver gets the loopback origin and the synthetic accounts over a pipe, never on
its command line or in a file. It asks this supervisor, line by line on stdout, to:

* ``preset``     restart the backend with another flag preset (same port, database and
                 secret: what a production restart does; open QR requests end, sessions stay);
* ``decode``     read the QR code drawn on the login page (the simulated phone's camera);
* ``db``         run one of the named read-only queries on the temporary SQLite;
* ``paper_ids`` / ``paper_key``  question ids, or numbers with keyed answers, of a synthetic paper;
* ``expire_qr``  move the open QR requests past their expiry (time passing; no login state);
* ``result``     record one case (status, duration, redacted observations).

The driver's stderr is redacted with the run's secrets before it is written to evidence.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pwa1_env as E
import pwa1_mutations
import pwa1_qr

HERE = Path(__file__).resolve().parent
DRIVER = HERE / "pwa1_browser.cjs"

QUERIES = {
    "attempts": (
        "SELECT kind, scope_number, attempt_number, correct_count, total_count FROM practice_submission_attempt"
        " WHERE task_id = :task ORDER BY id"
    ),
    "attempts_by_material": (
        "SELECT a.task_id, t.student_name = :name AS mine, a.kind, a.scope_number, a.attempt_number,"
        " a.correct_count, a.total_count FROM practice_submission_attempt a JOIN task t ON t.id = a.task_id"
        " WHERE a.test_id = :material ORDER BY a.id"
    ),
    "task": "SELECT id, status FROM task WHERE id = :task",
    "reading_submission": "SELECT correct_count, total_count, attempt_count FROM reading_test_submission WHERE task_id = :task",
    "listening_submission": "SELECT correct_count, total_count, attempt_count FROM listening_test_submission WHERE task_id = :task",
    "reading_detail": (
        "SELECT correct_count, total_count, attempt_count, wrong_numbers_json FROM reading_test_submission WHERE task_id = :task"
    ),
    "listening_detail": (
        "SELECT correct_count, total_count, attempt_count, wrong_numbers_json FROM listening_test_submission WHERE task_id = :task"
    ),
    "mock_sessions": "SELECT status, current_section FROM mock_exam_session WHERE exam_id = :exam ORDER BY id",
    "mock_scores": (
        "SELECT status, listening_correct, listening_total, listening_wrong_numbers_json, listening_auto_submitted,"
        " reading_correct, reading_total, reading_wrong_numbers_json, reading_auto_submitted, reading_answers_json"
        " FROM mock_exam_session WHERE exam_id = :exam ORDER BY id"
    ),
    "self_attempts": (
        "SELECT a.scope_number, a.attempt_number FROM practice_submission_attempt a JOIN task t ON t.id = a.task_id"
        " WHERE t.student_name = :name AND a.test_id = :material AND t.homework_role = 'self' ORDER BY a.id"
    ),
    "integrity_events": (
        "SELECT e.type, e.section FROM exam_integrity_event e WHERE e.exam_ref = :exam ORDER BY e.id"
    ),
    "integrity_state": (
        "SELECT leave_count, blur_count, is_locked, current_section FROM exam_integrity_state WHERE exam_ref = :exam ORDER BY id"
    ),
    "qr_states": "SELECT status, ended_by IS NOT NULL AS ended FROM practice_qr_login ORDER BY id",
    "counts": (
        "SELECT (SELECT COUNT(*) FROM practice_submission_attempt) AS attempts,"
        " (SELECT COUNT(*) FROM reading_test_submission) AS reading,"
        " (SELECT COUNT(*) FROM listening_test_submission) AS listening"
    ),
}


def browsers_path() -> str | None:
    value = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if value:
        return str(Path(value).expanduser().resolve())
    home = Path.home()
    default = home / ("Library/Caches/ms-playwright" if sys.platform == "darwin" else ".cache/ms-playwright")
    return str(default) if default.exists() else None


def environment_ready(engine: str) -> tuple[bool, str]:
    """Node, the playwright module and a launchable browser of this engine, or why not."""
    node = os.environ.get("PRACTICE_NODE", "node")
    if not shutil.which(node):
        return False, "node not found (set PRACTICE_NODE)"
    home = short_home(engine)
    env = _node_env(home)
    try:
        probe = _launch_probe(node, engine, env)
    finally:
        E.remove_tree(home)
    if probe.returncode != 0:
        text = (probe.stderr or probe.stdout or "").strip()
        return False, text.splitlines()[0][:200] if text else "launch failed"
    return True, "ok"


def _launch_probe(node: str, engine: str, env: dict):
    return subprocess.run(
        [node, "-e", f"const p=require('playwright');p.{engine}.launch({{headless:true"
         + (",channel:process.env.PRACTICE_BROWSER_CHANNEL||'chromium'" if engine == "chromium" else "")
         + "}).then(b=>b.close()).then(()=>console.log('ok'),e=>{console.error(String(e).split('\\n')[0]);process.exit(3)})"],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def short_home(engine: str) -> Path:
    """Browser HOME and TMPDIR. Kept short: Chromium's singleton socket path must fit the
    ~104-108 byte Unix socket limit, which a nested temporary root (macOS $TMPDIR) exceeds.
    Removed and checked for leftover processes after the run."""
    import tempfile

    base = "/tmp" if Path("/tmp").is_dir() else tempfile.gettempdir()
    home = Path(tempfile.mkdtemp(prefix=f"pwa1{engine[0]}-", dir=base)).resolve()
    if E.inside(home, E.ROOT):
        raise E.IsolationError("browser home inside the checkout")
    return home


def _node_env(home: Path) -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "TMPDIR": str(home),
        "NODE_PATH": os.environ.get("NODE_PATH", ""),
    }
    path = browsers_path()
    if path:
        env["PLAYWRIGHT_BROWSERS_PATH"] = path
    for key in ("PRACTICE_BROWSER_CHANNEL", "PRACTICE_CASE_LIMIT_MS"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def _kill_group(child: subprocess.Popen) -> None:
    """The driver and its own process group; the browser exits when the driver's pipe closes."""
    import signal

    try:
        os.killpg(child.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        child.kill()
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


class Redactor:
    # Mock exam session links carry a bearer-like token that is created during the run; it
    # also travels percent-encoded inside practice_return.
    PATTERNS = (re.compile(r"/session/[^/?#\s\"']+"), "/session/<redacted>")
    ENCODED = (re.compile(r"%2Fsession%2F[^%&?#\s\"']+", re.IGNORECASE), "%2Fsession%2F<redacted>")

    def __init__(self, secrets_: list[str]):
        self.secrets = sorted(set(secrets_), key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for secret in self.secrets:
            text = text.replace(secret, "<redacted>")
        text = self.PATTERNS[0].sub(self.PATTERNS[1], text)
        return self.ENCODED[0].sub(self.ENCODED[1], text)


def _query(db: Path, name: str, args: dict) -> list[dict]:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(QUERIES[name], args)]


def _expire_qr(db: Path) -> int:
    past = (datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M:%S.%f")
    with sqlite3.connect(str(db), timeout=10) as connection:
        cursor = connection.execute(
            "UPDATE practice_qr_login SET expires_at = ? WHERE status IN ('waiting', 'scanned', 'confirmed')", (past,)
        )
        return cursor.rowcount


def paper_ids(tree: Path, kind: str, test: str, number: int) -> list[str]:
    """Question ids of one passage/section, read from the exported material file."""
    folder, units, key = {
        "reading": ("reading_tests", "passages", "passage"),
        "listening": ("listening_tests", "sections", "section"),
    }[kind]
    if not test.replace("_", "").isalnum():
        raise ValueError("bad material id")
    data = json.loads((tree / "static" / folder / f"{test}.json").read_text(encoding="utf-8"))
    return sorted(
        str(question["id"])
        for unit in data.get(units, [])
        if int(unit.get(key) or 0) == number
        for group in unit.get("groups", [])
        for question in group.get("questions", [])
    )


def paper_key(tree: Path, kind: str, test: str, number: int = 0) -> list[dict]:
    """Number, id and keyed answer of each question of one passage/section (0: all), from the
    exported synthetic material file. Lets a case answer a paper with a known result."""
    folder, units, key = {
        "reading": ("reading_tests", "passages", "passage"),
        "listening": ("listening_tests", "sections", "section"),
    }[kind]
    if not test.replace("_", "").isalnum():
        raise ValueError("bad material id")
    data = json.loads((tree / "static" / folder / f"{test}.json").read_text(encoding="utf-8"))
    return [
        {"unit": int(unit.get(key) or 0), "id": str(q["id"]), "number": int(q.get("number") or 0), "answer": q.get("answer")}
        for unit in data.get(units, [])
        if not number or int(unit.get(key) or 0) == number
        for group in unit.get("groups", [])
        for q in group.get("questions", [])
    ]


def boot_message(run: E.Run, server: E.Server, engine: str) -> dict:
    m = run.seed_manifest
    pwa = m["pwa1"]
    return {
        "origin": server.origin,
        "engine": engine,
        "password": m["password"],
        "users": pwa["users"],
        "tasks": pwa["tasks"],
        "staff": {k: m["users"][k]["username"] for k in ("teacher", "admin", "parent")},
        "classroom": m["classroom_passcode"],
        "exam": m["mock_exam"],
        "jijing_part": E.isolated_env.JIJING_PART,
        "secrets": run.secrets(),
    }


def run_suite(run: E.Run, out: Path, engine: str = "chromium", only: str = "") -> dict:
    """Run the driver; returns {"cases": [...], "exit": code, "complete": bool}."""
    redact = Redactor(run.secrets())
    server = E.Server(run)
    server.start("F5")
    home = short_home(engine)
    env = _node_env(home)
    node = os.environ.get("PRACTICE_NODE", "node")
    child = subprocess.Popen(
        [node, str(DRIVER)],
        cwd=str(home),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    errors: list[str] = []
    reader = threading.Thread(target=lambda: errors.extend(child.stderr), daemon=True)
    reader.start()
    boot = boot_message(run, server, engine)
    boot["only"] = [p for p in only.split(",") if p]
    child.stdin.write(json.dumps(boot) + "\n")
    child.stdin.flush()
    cases, finished, started, legacy_cdn = [], False, time.monotonic(), []
    progress = out / f"browser-{engine}.progress.jsonl"
    db = run.data / "app.sqlite"
    try:
        for line in child.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                errors.append("driver stdout (not JSON): " + line[:200])
                continue
            cmd = message.get("cmd")
            reply: dict = {"ok": True}
            try:
                if cmd == "preset":
                    server.restart(message["name"])
                    reply["preset"] = message["name"]
                elif cmd == "decode":
                    rows = pwa1_qr.rows_from_path(message["d"])
                    reply["text"] = pwa1_qr.decode(rows, run.tree / "services" / "vendor" / "qrcodegen.py")
                elif cmd == "db":
                    reply["rows"] = _query(db, message["q"], message.get("args") or {})
                elif cmd == "paper_ids":
                    reply["ids"] = paper_ids(run.tree, message["kind"], message["test"], int(message["number"]))
                elif cmd == "paper_key":
                    reply["key"] = paper_key(run.tree, message["kind"], message["test"], int(message.get("number") or 0))
                elif cmd == "expire_qr":
                    reply["changed"] = _expire_qr(db)
                elif cmd == "result":
                    case = {k: message.get(k) for k in ("id", "group", "title", "status", "ms", "detail", "observed")}
                    case = json.loads(redact(json.dumps(case, ensure_ascii=False)))
                    cases.append(case)
                    with progress.open("a") as handle:
                        handle.write(json.dumps(case, ensure_ascii=False) + "\n")
                    print(f"{case['status'].upper():7} {case['id']} {case['title']}", flush=True)
                    if case["status"] != "pass" and case.get("detail"):
                        print("        " + case["detail"].splitlines()[0][:300], flush=True)
                elif cmd == "finished":
                    finished = True
                    legacy_cdn = message.get("legacy_cdn") or []
                    continue
                else:
                    reply = {"ok": False, "error": f"unknown command {cmd}"}
            except Exception as error:  # noqa: BLE001 - reported back to the case
                reply = {"ok": False, "error": redact(f"{type(error).__name__}: {error}")[:400]}
            child.stdin.write(json.dumps(reply) + "\n")
            child.stdin.flush()
    finally:
        try:
            child.stdin.close()
        except OSError:
            pass
        try:
            child.wait(timeout=60)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            _kill_group(child)
        reader.join(timeout=10)
        server.stop()
        leftover = E.leftover(str(home))
        removed = E.remove_tree(home)
    log = redact("".join(errors))
    (out / f"browser-{engine}.log").write_text(log)
    summary = {
        "engine": engine,
        "cases": cases,
        "exit": child.returncode,
        "complete": finished,
        "seconds": round(time.monotonic() - started, 1),
        "passed": sum(c["status"] == "pass" for c in cases),
        "failed": [c["id"] for c in cases if c["status"] == "fail"],
        "blocked": [c["id"] for c in cases if c["status"] == "blocked"],
        "legacy_cdn_aborted": legacy_cdn,
        "browser_home_removed": removed,
        "browser_leftover_processes": leftover,
    }
    (out / f"browser-{engine}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


def counterexample_verdict(name: str, summary: dict) -> tuple[int, str]:
    """Like ``pwa1_compare.judge``: 1 and CAUGHT when every case the counterexample names failed
    with its assertion and every other case run passed; 3 when it was missed or caught elsewhere."""
    _only, expected = pwa1_mutations.BROWSER_EXPECT[name]
    cases = {c["id"]: c for c in summary["cases"]}
    first = {i: ((cases.get(i) or {}).get("detail") or "").splitlines()[:1] for i in cases}
    missing = [i for i in expected if i not in cases]
    passed = [i for i in expected if i in cases and cases[i]["status"] == "pass"]
    wrong = [i for i, pattern in expected.items() if i in cases and cases[i]["status"] != "pass"
             and not re.search(pattern, (cases[i].get("detail") or "").split("\n")[0])]
    elsewhere = [i for i, c in cases.items() if i not in expected and c["status"] != "pass"]
    if not summary["complete"] or missing:
        return 3, f"PWA1_BROWSER_COUNTEREXAMPLE_INCOMPLETE {name}: not run {missing}"
    if passed:
        return 3, f"PWA1_BROWSER_COUNTEREXAMPLE_MISSED {name}: {passed} passed"
    if wrong or elsewhere:
        detail = {i: first[i] for i in wrong + elsewhere}
        return 3, f"PWA1_BROWSER_COUNTEREXAMPLE_WRONG_REASON {name}: {json.dumps(detail, ensure_ascii=False)[:600]}"
    caught = ", ".join(f"{i}: {first[i][0][:160] if first[i] else ''}" for i in expected)
    return 1, f"PWA1_BROWSER_COUNTEREXAMPLE_CAUGHT {name} in {caught}"


def standalone(args) -> int:
    """``pwa1.py browser``: development loop on the working tree.

    With ``--mutation NAME`` (pwa1_mutations.BROWSER_EXPECT) the serving backend carries that
    counterexample and the run must be caught as the table says (exit 1, CAUGHT); a clean run
    exits 0. Exit 3 when a counterexample was missed or caught for another reason."""
    mutation = getattr(args, "mutation", None)
    only = args.only or (pwa1_mutations.BROWSER_EXPECT[mutation][0] if mutation else "")
    out = E.fresh_output(args.out)
    E.interrupt_on_signals()
    ready, why = environment_ready(args.engine)
    if not ready:
        print(f"PWA1_BROWSER_BLOCKED {args.engine}: {why}")
        return 2
    run = E.Run(worktree=True)
    run.serve_mutation = mutation
    try:
        run.seed()
        summary = run_suite(run, out, args.engine, only)
    finally:
        residue = run.close()
    findings = E.scan_evidence(out, run.secrets())
    clean = (
        summary["complete"]
        and summary["exit"] == 0
        and residue["ok"]
        and not findings
        and summary["browser_home_removed"]
        and not summary["browser_leftover_processes"]
    )
    ok = clean and not summary["failed"]
    print(json.dumps({k: summary[k] for k in ("engine", "passed", "failed", "blocked", "complete", "exit", "seconds")}))
    print(f"residue ok={residue['ok']} evidence findings={findings}")
    if not residue["ok"]:
        print("residue detail: " + json.dumps({k: v for k, v in residue.items() if k != "snapshot"}, ensure_ascii=False)[:600])
    if mutation:
        code, verdict = counterexample_verdict(mutation, summary)
        if not clean:
            code, verdict = 1, "PWA1_BROWSER_FAILED (run not clean) | " + verdict
        print(verdict)
        return code
    print("PWA1_BROWSER_OK" if ok else "PWA1_BROWSER_FAILED")
    return 0 if ok else 1
