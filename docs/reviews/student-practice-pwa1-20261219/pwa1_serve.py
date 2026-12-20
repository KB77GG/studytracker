"""``pwa1.py serve`` / ``switch``: one isolated backend for manual re-verification.

The operator sheet (OPERATOR.md) and status.json in --out never hold a password, token or
code. Synthetic credentials go to the interactive terminal only; without a terminal they are
written to a 0600 file inside the run's temporary root, which is deleted when the run stops.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pwa1_env as E

STATUS = "status.json"
CONTROL = "switch.request"
MAX_SECONDS = 4 * 3600  # one manual session; longer runs start a fresh serve
GRACE = 60  # the backend child outlives a planned stop by at most this much
SWITCH_WAIT = 150  # seconds `switch` waits for the serve loop to confirm
PREPARE_LIMIT = 600  # seconds for the temporary database (one seed child)
START_LIMIT = 90  # seconds from spawning a backend to its READY line


def _write_status(out: Path, **fields) -> bool:
    """Merge ``fields`` into status.json (atomic replace). False when it could not be written."""
    path = out / STATUS
    try:
        current = json.loads(path.read_text()) if path.exists() else {}
    except (OSError, ValueError):
        current = {}
    current.update(fields, updated=datetime.now(UTC).isoformat(timespec="seconds"))
    tmp = out / (STATUS + ".tmp")
    try:
        tmp.write_text(json.dumps(current, ensure_ascii=False, indent=1, sort_keys=True))
        tmp.replace(path)
    except OSError as error:
        print(f"status.json not written: {type(error).__name__}", file=sys.stderr, flush=True)
        return False
    return True


def write_request(out: Path, text: str) -> None:
    """Write switch.request whole (temporary file, then an atomic rename). The serve loop polls for
    the file; one written in place can be read empty between truncate and write, which the loop then
    answers as an unknown preset (PWA-1.2: once in 24 switching drills)."""
    tmp = out / (CONTROL + ".tmp")
    tmp.write_text(text)
    tmp.replace(out / CONTROL)


def _operator_sheet(out: Path, server: E.Server, profile: str, until: datetime, pid: int) -> None:
    preset = E.PROFILES.get(profile, profile)
    (out / "OPERATOR.md").write_text(
        f"""# PWA-1 隔离后端操作单（自动生成，不含任何口令或身份材料）

- 地址：{server.origin}/practice/app/ （仅本机回环）
- 预设：{E.describe(preset)}
- 测试库：本次临时目录内的 SQLite，停止后连同目录删除
- 自动停止：{until.isoformat(timespec='seconds')}（UTC）
- 进程：supervisor pid {pid}；状态见同目录 status.json

## 停止

1. 在运行 serve 的终端按 Ctrl-C；或在另一终端执行 `kill -INT {pid}`。
2. 等待终端打印 residue 结果，status.json 的 state 变为 stopped，且 residue.ok 为 true。
3. 浏览器里仍打开的页面会变为无法连接，这不代表账号退出。

## 切换预设（同一端口、同一临时库、同一密钥，相当于一次服务重启）

`$P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py switch --out {out} --profile off|desk|install|qr|F6-revoke-a|F6-no-list|F6-all-off`

## 合成账号

只在启动 serve 的交互终端显示，不写入本文件或任何日志、截图、报告。
"""
    )


def _residue_problems(residue: dict) -> list[str]:
    problems = []
    if not residue.get("temp_root_removed", True):
        problems.append("temporary root left")
    if not residue.get("ports_closed", True):
        problems.append("port still open")
    if residue.get("leftover_processes"):
        problems.append(f"{len(residue['leftover_processes'])} process(es) left")
    if residue.get("repo_state_changed"):
        problems.append("checkout changed")
    if residue.get("non_loopback_attempts"):
        problems.append(f"{residue['non_loopback_attempts']} non-loopback attempt(s)")
    if residue.get("children_with_missing_report"):
        problems.append(f"{residue['children_with_missing_report']} child report(s) missing")
    return problems


def serve(args) -> int:
    """One isolated backend in the foreground. Every phase has a monotonic time limit (preparation
    PREPARE_LIMIT, start START_LIMIT, each stop the stop grace, and all of it --duration), and every
    phase can be cancelled with Ctrl-C or SIGTERM: a child that exists is asked to stop and its report
    collected (``pwa1_env.stop_child``); none is created after the request. The exit code is decided
    once, after the residue check, written to status.json as ``exit`` and returned: 0 only for a
    clean stop or a clean cancellation, otherwise 1 with ``reasons``; status.json that cannot be
    written is also 1. Never installs anything on the system."""
    E.claim_https_environment()  # serve never needs the HTTPS inputs; nothing it starts inherits them
    stop_request = {"signal": None}

    def request_stop(signum, _frame):  # an assignment only: no lock, no I/O, no exception
        if stop_request["signal"] is None:
            stop_request["signal"] = signum

    if not 0 < args.duration <= MAX_SECONDS:
        print(f"--duration must be between 1 and {MAX_SECONDS} seconds", file=sys.stderr)
        return 2
    grace = getattr(args, "stop_grace", None) or E.STOP_GRACE
    if not 1 <= grace <= 60:
        print("--stop-grace must be between 1 and 60 seconds", file=sys.stderr)
        return 2
    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    out = E.fresh_output(args.out)
    if args.port and E.port_taken(args.port):
        print(f"port {args.port} is in use: nothing was stopped; choose another --port", file=sys.stderr)
        return 3
    preset = E.PROFILES[args.profile]
    deadline = time.monotonic() + args.duration

    def lifetime() -> float:
        # The child stops by itself shortly after this supervisor should have, and also as
        # soon as this supervisor disappears (pwa1_child watches its parent).
        return max(1.0, deadline - time.monotonic()) + GRACE

    def left(limit: float) -> float:
        return max(0.1, min(limit, deadline - time.monotonic()))

    def cancelled() -> bool:
        return stop_request["signal"] is not None or time.monotonic() >= deadline

    outcome = {"result": "failed", "phase": "preparing", "reasons": []}
    run = server = None
    _write_status(out, state="preparing", step="export", profile=args.profile, preset=preset, stop_grace=grace)
    try:
        if not cancelled():
            run = E.Run(ref=args.ref or "HEAD", worktree=args.ref is None)
        if cancelled():
            raise E.Cancelled("cancelled before the seed child was started")
        manifest = run.seed(cancel=cancelled, timeout=left(PREPARE_LIMIT),
                            on_spawn=lambda child: _write_status(out, step="seed", seed_pid=child.pid))
        server = E.Server(run, port=args.port)
        outcome["phase"] = "starting"
        server.start(preset, duration=lifetime(), timeout=left(START_LIMIT), cancel=cancelled,
                     on_spawn=lambda child: _write_status(out, state="starting", step="backend", port=server.port,
                                                          backend_pid=child.pid))
        outcome["phase"] = "ready"
        until = datetime.now(UTC) + timedelta(seconds=max(0.0, deadline - time.monotonic()))
        identity = hashlib.sha256((run.secret + manifest["password"] + str(run.root)).encode()).hexdigest()[:16]
        _write_status(
            out,
            state="ready",
            step="serving",
            url=server.origin + "/practice/app/",
            pid=os.getpid(),
            snapshot=run.label,
            expires=until.isoformat(timespec="seconds"),
            identity_digest=identity,
        )
        _operator_sheet(out, server, args.profile, until, os.getpid())
        users = manifest["pwa1"]["users"]
        lines = [
            "synthetic accounts (this run only):",
            *(f"  {key}: {users[key]['username']}" for key in ("a", "b", "c", "unbound", "disabled")),
            f"  password: {manifest['password']}",
            f"  classroom passcode: {manifest['classroom_passcode']}",
        ]
        print(f"PWA1 serve ready: {server.origin}/practice/app/ ({E.describe(preset)})", flush=True)
        if sys.stdout.isatty():
            print("\n".join(lines), flush=True)
        else:
            private = run.root / "operator" / "credentials.txt"
            E.write_private(private, "\n".join(lines) + "\n")
            print(f"credentials (not shown without a terminal): {private}", flush=True)
        print("Ctrl-C stops the backend and runs the residue check.", flush=True)
        _serve_loop(out, run, server, outcome, cancelled, lifetime, left, grace, stop_request)
    except E.Cancelled as error:
        if stop_request["signal"] is not None:
            outcome.update(result="cancelled", detail=str(error).splitlines()[0])
        else:
            outcome["reasons"].append(f"--duration ended before the backend was ready ({outcome['phase']})")
    except (E.IsolationError, SystemExit) as error:
        outcome["reasons"].append(f"backend not started: {str(error).splitlines()[0] if str(error) else type(error).__name__}")
        print(outcome["reasons"][-1], file=sys.stderr)
    finally:
        if server is not None and server.child is not None:
            code = server.stop(timeout=grace)
            if code != 0 and outcome["result"] in ("stopped", "cancelled"):
                outcome["reasons"].append(f"backend exit {code} on stop")
        if run is not None:
            residue = run.close()
            stops = list(run.stops)
        else:
            residue = {"children": 0, "children_with_missing_report": 0, "ok": True, "temp_root_removed": True,
                       "ports_closed": True, "leftover_processes": [], "non_loopback_attempts": 0}
            stops = []
        forced = [s for s in stops if s.get("forced")]
        reasons = outcome["reasons"] + _residue_problems(residue)
        if forced:
            reasons.append(f"{len(forced)} child(ren) killed after the {grace:.0f} s stop grace")
        code = 0 if outcome["result"] in ("stopped", "cancelled") and not reasons and residue.get("ok") else 1
        if outcome["result"] in ("stopped", "cancelled") and code:
            outcome["result"] = "failed"
        written = _write_status(out, state="stopped", step="done", residue=residue, exit=code, outcome=outcome["result"],
                                phase=outcome["phase"], reasons=reasons, stops=stops,
                                signal=signal.Signals(stop_request["signal"]).name if stop_request["signal"] else None)
        print(json.dumps({"residue": residue, "outcome": outcome["result"], "exit": code, "reasons": reasons},
                         indent=1, sort_keys=True), flush=True)
        if not written:
            code = 1
    return code


def _serve_loop(out, run, server, outcome, cancelled, lifetime, left, grace, stop_request) -> None:
    """Ready: answer switch requests until a stop request or the end of --duration."""
    while not cancelled():
        request = out / CONTROL
        if request.exists():
            wanted, _, nonce = request.read_text().strip().partition(" ")
            request.unlink()
            target = E.PROFILES.get(wanted, wanted)
            if target not in E.PRESETS:
                _write_status(out, switch={"nonce": nonce, "ok": False, "reason": "unknown preset"})
                print(f"ignored unknown preset {wanted!r}", flush=True)
                continue
            outcome["phase"] = "switching"
            _write_status(out, state="switching", step="stop", switch={"nonce": nonce, "ok": None})
            code = server.stop(timeout=grace)
            if code != 0:
                outcome["reasons"].append(f"backend exit {code} when stopped for the switch")
            try:
                server.start(target, duration=lifetime(), timeout=left(START_LIMIT), cancel=cancelled,
                             on_spawn=lambda child: _write_status(out, step="backend", backend_pid=child.pid))
            except E.Cancelled:
                _write_status(out, switch={"nonce": nonce, "ok": False, "reason": "cancelled"})
                raise
            except E.IsolationError as error:
                _write_status(out, switch={"nonce": nonce, "ok": False, "reason": "backend not ready"})
                outcome["reasons"].append(f"switch failed: {str(error).splitlines()[0]}")
                print(outcome["reasons"][-1], file=sys.stderr)
                return
            outcome["phase"] = "ready"
            _write_status(out, state="ready", step="serving", preset=target, profile=wanted, restarts_at=time.time(),
                          switch={"nonce": nonce, "ok": True})
            print(f"switched: {E.describe(target)}", flush=True)
        if server.child is not None and server.child.poll() is not None:
            outcome["reasons"].append(f"backend exited unexpectedly ({server.child.returncode})")
            print("backend exited unexpectedly", file=sys.stderr)
            return
        time.sleep(0.5)
    outcome["phase"] = "stopping"
    _write_status(out, state="stopping", step="stop")
    code = server.stop(timeout=grace)
    if code != 0:
        outcome["reasons"].append(f"backend exit {code} on stop")
    if stop_request["signal"] is not None or not outcome["reasons"]:
        outcome["result"] = "stopped"


def switch(args) -> int:
    out = Path(args.out).resolve()
    status = json.loads((out / STATUS).read_text())
    if status.get("state") != "ready":
        print("no running serve in that directory", file=sys.stderr)
        return 1
    wanted = E.PROFILES.get(args.profile, args.profile)
    if wanted not in E.PRESETS:
        print(f"unknown preset {args.profile!r}", file=sys.stderr)
        return 1
    nonce = os.urandom(6).hex()
    write_request(out, f"{args.profile} {nonce}")
    print(f"requested {E.describe(wanted)}; waiting for the serve loop", flush=True)
    end = time.monotonic() + SWITCH_WAIT
    while time.monotonic() < end:
        time.sleep(0.5)
        try:
            status = json.loads((out / STATUS).read_text())
        except (OSError, ValueError):
            continue
        answer = status.get("switch") or {}
        if status.get("state") == "stopped":
            print("serve stopped before the switch was confirmed", file=sys.stderr)
            return 1
        if answer.get("nonce") == nonce and answer.get("ok") is not None:
            if answer["ok"]:
                print(f"switched: {E.describe(wanted)}")
                return 0
            print(f"switch refused: {answer.get('reason')}", file=sys.stderr)
            return 1
    (out / CONTROL).unlink(missing_ok=True)
    print(f"no confirmation within {SWITCH_WAIT} s; the request was withdrawn", file=sys.stderr)
    return 2
