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


def _write_status(out: Path, **fields) -> None:
    path = out / STATUS
    current = json.loads(path.read_text()) if path.exists() else {}
    current.update(fields, updated=datetime.now(UTC).isoformat(timespec="seconds"))
    tmp = out / (STATUS + ".tmp")
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=1, sort_keys=True))
    tmp.replace(path)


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


def serve(args) -> int:
    if not 0 < args.duration <= MAX_SECONDS:
        print(f"--duration must be between 1 and {MAX_SECONDS} seconds", file=sys.stderr)
        return 2
    out = E.fresh_output(args.out)
    if args.port and E.port_taken(args.port):
        print(f"port {args.port} is in use: nothing was stopped; choose another --port", file=sys.stderr)
        return 3
    preset = E.PROFILES[args.profile]
    run = E.Run(ref=args.ref or "HEAD", worktree=args.ref is None)
    server = None
    code = 1
    stopping = {"flag": False}

    def request_stop(*_):
        stopping["flag"] = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    deadline = time.monotonic() + args.duration

    def lifetime() -> float:
        # The child stops by itself shortly after this supervisor should have, and also as
        # soon as this supervisor disappears (pwa1_child watches its parent).
        return max(1.0, deadline - time.monotonic()) + GRACE

    def cancelled() -> bool:
        return stopping["flag"] or time.monotonic() >= deadline

    try:
        manifest = run.seed()
        server = E.Server(run, port=args.port)
        _write_status(out, state="starting", profile=args.profile, preset=preset, port=server.port)
        started = True
        try:
            server.start(preset, duration=lifetime(), cancel=cancelled)
        except E.IsolationError as error:
            # Ctrl-C while starting is a normal stop; a backend that never became ready is not.
            print(f"backend not started: {str(error).splitlines()[0]}", file=sys.stderr)
            started, code = False, (0 if stopping["flag"] else 1)
        if started:
            until = datetime.now(UTC) + timedelta(seconds=max(0.0, deadline - time.monotonic()))
            identity = hashlib.sha256((run.secret + manifest["password"] + str(run.root)).encode()).hexdigest()[:16]
            _write_status(
                out,
                state="ready",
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
            failed = False
            while not stopping["flag"] and time.monotonic() < deadline:
                request = out / CONTROL
                if request.exists():
                    wanted, _, nonce = request.read_text().strip().partition(" ")
                    request.unlink()
                    target = E.PROFILES.get(wanted, wanted)
                    if target not in E.PRESETS:
                        _write_status(out, switch={"nonce": nonce, "ok": False, "reason": "unknown preset"})
                        print(f"ignored unknown preset {wanted!r}", flush=True)
                        continue
                    _write_status(out, state="switching", switch={"nonce": nonce, "ok": None})
                    server.stop()
                    try:
                        server.start(target, duration=lifetime(), cancel=cancelled)
                    except E.IsolationError as error:
                        _write_status(out, switch={"nonce": nonce, "ok": False, "reason": "backend not ready"})
                        print(f"switch failed: {str(error).splitlines()[0]}", file=sys.stderr)
                        failed = True
                        break
                    _write_status(out, state="ready", preset=target, profile=wanted, restarts_at=time.time(),
                                  switch={"nonce": nonce, "ok": True})
                    print(f"switched: {E.describe(target)}", flush=True)
                if server.child is not None and server.child.poll() is not None:
                    print("backend exited unexpectedly", file=sys.stderr)
                    failed = True
                    break
                time.sleep(0.5)
            code = server.stop()
            code = code or (1 if failed else 0)
            server = None
    finally:
        if server is not None:
            server.stop()
        residue = run.close()
        _write_status(out, state="stopped", residue=residue, exit=code)
        print(json.dumps({"residue": residue}, indent=1, sort_keys=True), flush=True)
    return 0 if residue["ok"] and code == 0 else 1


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
    (out / CONTROL).write_text(f"{args.profile} {nonce}")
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
