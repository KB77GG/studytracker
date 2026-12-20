"""``pwa1.py selfcheck``: prove isolation before any PWA-1 test relies on it."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

import pwa1_env as E
import pwa1_https

HERE = Path(__file__).resolve().parent


class Http:
    """A browser-like loopback client (cookies, no automatic redirects)."""

    def __init__(self, origin: str):
        self.origin = origin
        self.jar = CookieJar()

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        self.opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method, path, data=None, headers=None, json_body=None):
        headers = dict(headers or {})
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        elif data is not None:
            body = urllib.parse.urlencode(data).encode()
        request = urllib.request.Request(self.origin + path, data=body, method=method, headers=headers)
        try:
            with self.opener.open(request, timeout=20) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()


def _identity(run: E.Run) -> str:
    password = (run.seed_manifest or {}).get("password", "")
    return hashlib.sha256((run.secret + password + str(run.root)).encode()).hexdigest()[:16]


def http_checks(server: E.Server, manifest: dict) -> dict:
    web, phone = Http(server.origin), Http(server.origin)
    users = manifest["pwa1"]["users"]
    out = {}
    out["login_page"] = web.call("GET", "/login")[0]
    status, headers, _ = web.call(
        "POST", "/login", {"username": users["a"]["username"], "password": manifest["password"], "next": "/practice/app/"}
    )
    out["password_login"] = (status, urllib.parse.urlsplit(headers.get("Location", "")).path)
    status, headers, body = web.call("GET", "/practice/app/")
    out["app_entry"] = (status, b"data-app-window" in body, "no-store" in headers.get("Cache-Control", ""))
    status, headers, body = web.call("GET", "/practice/app/manifest.webmanifest")
    data = json.loads(body or b"{}") if status == 200 else {}
    out["manifest"] = (status, headers.get("Content-Type", ""), data.get("id"), data.get("scope"))
    status, _, body = phone.call("POST", "/api/wechat/login", json_body={"code": "synthetic-pwa1_a"})
    token = (json.loads(body or b"{}").get("data") or {}).get("token") or json.loads(body or b"{}").get("token")
    out["wechat_mock_login"] = (status, bool(token))
    status, _, body = phone.call(
        "GET", "/api/miniprogram/student/tasks/today", headers={"Authorization": f"Bearer {token}"}
    )
    payload = json.loads(body or b"{}")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    out["mp_today"] = (status, len(data.get("tasks") or []), data.get("practice_qr_login"))
    out["wechat_real_code_refused"] = phone.call("POST", "/api/wechat/login", json_body={"code": "0a1b2c3d"})[0]
    return out


def drills(out: Path) -> dict:
    """Stops in every way a session can end, in a separate run."""
    result = {}
    run = E.Run(worktree=True)
    try:
        run.seed()
        server = E.Server(run)
        server.start("F0")
        result["sigterm_exit"] = server.stop(signal.SIGTERM)
        result["sigterm_port_closed"] = E.wait_port_closed(server.port)
        server.start("F0")
        pid = server.child.pid
        server.child.kill()  # abnormal exit: no clean shutdown, no outbound report
        server.child.wait(timeout=10)
        result["kill_port_closed"] = E.wait_port_closed(server.port)
        result["kill_process_gone"] = pid not in E.leftover(str(run.root))
        server.stop()
        timed = E.Server(run)
        timed.start("F0", duration=3)
        started = time.monotonic()
        timed.child.wait(timeout=30)
        result["timed_exit_code"] = timed.child.returncode
        result["timed_exit_seconds_ok"] = 2 <= time.monotonic() - started + 0.5 <= 20
        timed.stop()
        half = E.Server(run)
        run.flags = []
        child = run.spawn("serve", "--abort-after-load", port=half.port)
        lines = child.stdout.read()
        child.wait(timeout=60)
        run.collect(child.returncode, child.stderr.read())
        result["half_start_exit"] = child.returncode
        result["half_start_no_ready"] = "READY" not in lines
        result["half_start_port_closed"] = E.wait_port_closed(half.port)
    finally:
        residue = run.close()
    # The killed child cannot write its outbound report; everything else must be clean.
    result["drill_residue"] = {
        k: residue[k] for k in ("temp_root_removed", "ports_closed", "leftover_processes", "repo_state_changed", "non_loopback_attempts")
    }
    result["drill_missing_reports"] = residue["children_with_missing_report"]
    return result


def serve_ctrl_c(out: Path) -> dict:
    """``pwa1.py serve`` in a real subprocess, stopped with SIGINT as Ctrl-C would."""
    target = out / "serve-drill"
    cmd = [sys.executable, "-B", str(HERE / "pwa1.py"), "serve", "--profile", "install", "--duration", "120", "--out", str(target)]
    child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=E.ordinary_env())
    status = {}
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        path = target / "status.json"
        if path.exists():
            try:
                status = json.loads(path.read_text())
            except ValueError:
                status = {}
            if status.get("state") == "ready":
                break
        if child.poll() is not None:
            break
        time.sleep(0.3)
    ready = status.get("state") == "ready"
    child.send_signal(signal.SIGINT)
    try:
        output = child.communicate(timeout=60)[0]
    except subprocess.TimeoutExpired:
        child.kill()
        output = child.communicate()[0]
    final = json.loads((target / "status.json").read_text()) if (target / "status.json").exists() else {}
    sheet = (target / "OPERATOR.md").read_text() if (target / "OPERATOR.md").exists() else ""
    return {
        "ready_before_signal": ready,
        "exit_code": child.returncode,
        "final_state": final.get("state"),
        "residue_ok": (final.get("residue") or {}).get("ok"),
        "operator_sheet_written": "停止" in sheet,
        "credentials_not_in_stdout": "password:" not in output,
        "identity_digest": status.get("identity_digest"),
    }


def _read_status(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _parent_of(pid: int) -> int | None:
    done = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, env=E.ordinary_env())
    text = done.stdout.strip()
    return int(text) if text.isdigit() else None


def serve_interrupt(out: Path, name: str, wanted, *, before=None, grace: float | None = None) -> dict:
    """``pwa1.py serve`` in a real subprocess, stopped with SIGINT at one exact phase.

    ``wanted(status)`` says when the phase is reached (polled every 5 ms); ``before(status, target,
    supervisor)`` may act first (write a switch request, freeze the backend) and return a second
    condition to wait for. Only this drill's own supervisor gets the signal; the backend of a
    supervisor that does not finish within 120 s stops by itself (it watches its parent)."""
    target = out / name
    cmd = [sys.executable, "-B", str(HERE / "pwa1.py"), "serve", "--profile", "off", "--duration", "120",
           "--out", str(target)]
    if grace:
        cmd += ["--stop-grace", str(grace)]
    started = time.monotonic()
    child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             start_new_session=True, env=E.ordinary_env())
    seen, sent, finished = {}, None, True
    try:
        deadline = time.monotonic() + 120
        condition = wanted
        while time.monotonic() < deadline and child.poll() is None:
            status = _read_status(target / "status.json")
            if condition(status):
                if before is not None and condition is wanted:
                    condition = before(status, target, child) or wanted
                    if condition is not wanted:
                        continue
                seen = {k: status.get(k) for k in ("state", "step")}
                child.send_signal(signal.SIGINT)
                sent = round(time.monotonic() - started, 2)
                break
            time.sleep(0.005)
        try:
            child.wait(timeout=120)
        except subprocess.TimeoutExpired:
            finished = False
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=30)
    final = _read_status(target / "status.json")
    residue = final.get("residue") or {}
    stops = final.get("stops") or []
    return {
        "signal_at": seen,
        "sent_after_s": sent,
        "supervisor_finished": finished,
        "process_exit": child.returncode,
        "status_exit": final.get("exit"),
        "state": final.get("state"),
        "outcome": final.get("outcome"),
        "phase": final.get("phase"),
        "signal_recorded": final.get("signal"),
        "children": residue.get("children"),
        "missing_reports": residue.get("children_with_missing_report"),
        "residue_ok": residue.get("ok"),
        "leftover_processes": len(residue.get("leftover_processes") or []),
        "ports_closed": residue.get("ports_closed"),
        "temp_root_removed": residue.get("temp_root_removed"),
        "stops": [{k: s.get(k) for k in ("why", "exit", "forced", "report")} for s in stops],
        "reasons": final.get("reasons"),
        "switch": final.get("switch"),
        "seconds": round(time.monotonic() - started, 2),
    }


def serve_interrupts(out: Path) -> dict:
    """Ctrl-C at each phase before READY, during a switch, and with a backend that stopped answering."""
    result = {}
    result["preparing"] = serve_interrupt(out, "serve-cancel-preparing",
                                          lambda s: s.get("state") == "preparing" and s.get("step") == "export")
    result["seeding"] = serve_interrupt(out, "serve-cancel-seeding", lambda s: s.get("step") == "seed")
    result["starting"] = serve_interrupt(out, "serve-cancel-starting",
                                         lambda s: s.get("state") == "starting" and s.get("step") == "backend")

    def ask_switch(_status, target, _supervisor):
        import pwa1_serve

        pwa1_serve.write_request(target, "desk " + os.urandom(6).hex())  # as `pwa1.py switch` does
        return lambda s: s.get("state") == "switching" and s.get("step") == "backend"

    result["switching"] = serve_interrupt(out, "serve-cancel-switching", lambda s: s.get("state") == "ready",
                                          before=ask_switch)
    frozen = {}

    def freeze_backend(status, _target, supervisor):
        pid = status.get("backend_pid")
        # Only this drill's own backend, checked by its parent, is frozen (it can no longer answer
        # SIGTERM or write its report, as a hung backend would).
        if isinstance(pid, int) and _parent_of(pid) == supervisor.pid:
            os.kill(pid, signal.SIGSTOP)
            frozen["pid"] = pid
        return None

    result["unresponsive"] = serve_interrupt(out, "serve-forced-stop", lambda s: s.get("state") == "ready",
                                             before=freeze_backend, grace=2)
    result["unresponsive"]["backend_frozen"] = bool(frozen)
    if frozen and frozen["pid"] in E.leftover(str(out)):
        with contextlib.suppress(OSError):
            os.kill(frozen["pid"], signal.SIGKILL)
    return result


def _clean_cancel(drill: dict, children: int) -> bool:
    return (drill["supervisor_finished"] and drill["process_exit"] == 0 and drill["status_exit"] == 0
            and drill["state"] == "stopped" and drill["outcome"] == "cancelled" and drill["signal_recorded"] == "SIGINT"
            and drill["children"] == children and drill["missing_reports"] == 0 and drill["residue_ok"] is True
            and drill["leftover_processes"] == 0 and drill["ports_closed"] is True and drill["temp_root_removed"] is True
            and all(s["report"] and not s["forced"] for s in drill["stops"]) and drill["reasons"] == [])


def _forced_failure(drill: dict) -> bool:
    """A backend that cannot answer is killed after the grace: the run fails, and says why, in the
    exit code and in status.json alike; nothing is left behind."""
    reasons = " ".join(drill["reasons"] or [])
    return (drill.get("backend_frozen") is True and drill["supervisor_finished"] and drill["process_exit"] == 1
            and drill["status_exit"] == 1 and drill["state"] == "stopped" and drill["outcome"] == "failed"
            and (drill["missing_reports"] or 0) >= 1 and any(s["forced"] for s in drill["stops"])
            and "report(s) missing" in reasons and "killed after" in reasons and drill["leftover_processes"] == 0
            and drill["ports_closed"] is True and drill["temp_root_removed"] is True)


def serve_supervisor_killed(out: Path) -> dict:
    """``pwa1.py serve`` killed with SIGKILL (no cleanup runs): its backend must stop by itself."""
    target = out / "serve-kill-drill"
    scratch = Path(tempfile.mkdtemp(prefix="pwa1-kill-drill-")).resolve()
    cmd = [sys.executable, "-B", str(HERE / "pwa1.py"), "serve", "--profile", "off", "--duration", "120",
           "--out", str(target)]
    child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=E.ordinary_env(TMPDIR=scratch))
    status, port = {}, None
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and child.poll() is None:
            try:
                status = json.loads((target / "status.json").read_text())
            except (OSError, ValueError):
                status = {}
            if status.get("state") == "ready":
                port = status.get("port")
                break
            time.sleep(0.3)
        ready = status.get("state") == "ready" and bool(port)
        child.kill()  # the supervisor dies without running any finally block
        child.wait(timeout=30)
        closed = E.wait_port_closed(port, 15) if port else False
        gone = time.monotonic() + 15
        while E.leftover(str(scratch)) and time.monotonic() < gone:
            time.sleep(0.3)
        left = E.leftover(str(scratch))
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=30)
        for pid in E.leftover(str(scratch)):
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
        removed = E.remove_tree(scratch)
    return {"ready_before_kill": ready, "backend_port_closed": closed, "no_backend_left": not left,
            "scratch_removed": removed}


def https_refusals(out: Path) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="pwa1-https-"))
    try:
        missing = pwa1_https.preflight(None)
        prod = scratch / "prod.json"
        prod.write_text(json.dumps({
            "purpose": "pwa1-isolated-test", "origin": "https://studytracker.xin", "test_hosts": ["studytracker.xin"],
            "certificate": "/nonexistent.pem", "private_key": "/nonexistent.key", "trust_anchor": "/nonexistent-ca.pem",
            "isolated_backend": True,
        }))
        production = pwa1_https.preflight(prod)
        other = scratch / "other.json"
        other.write_text(json.dumps({
            "purpose": "production", "origin": "http://pwa1.test.invalid/app", "test_hosts": [],
            "certificate": "/nonexistent.pem", "private_key": "/nonexistent.key", "trust_anchor": "/nonexistent-ca.pem",
            "isolated_backend": False,
        }))
        non_test = pwa1_https.preflight(other)
    finally:
        E.remove_tree(scratch)
    return {
        "missing_config_refused": missing["verdict"] == "REFUSED" and not missing["checks"]["config_present"],
        "production_origin_refused": production["verdict"] == "REFUSED" and not production["checks"]["not_production"],
        "non_test_origin_refused": non_test["verdict"] == "REFUSED"
        and not non_test["checks"]["purpose"]
        and not non_test["checks"]["https_origin"]
        and not non_test["checks"]["listed_test_host"],
        "local_service_never_marks_devices": set(pwa1_https.device_status().values()) == {"待验（未测）"},
    }


def run(out_arg: Path, ref: str | None = None) -> int:
    E.claim_https_environment()  # the self-check never needs the HTTPS inputs; nothing it starts inherits them
    out = E.fresh_output(out_arg)
    before = E.snapshot()
    result = {"temp_outside_checkout": str(E.temp_outside()) != ""}
    run_ = E.Run(ref=ref or "HEAD", worktree=ref is None)
    result["snapshot"] = run_.label
    server = None
    try:
        manifest = run_.seed()
        result["seed_users"] = sorted(manifest["pwa1"]["users"])
        result["seed_ids_resolved"] = all(isinstance(v, int) for v in run_.ids().values())
        server = E.Server(run_)
        ready = server.start("F5")
        result["ready_database_is_temporary"] = E.inside(ready["database"], run_.data)
        result["ready_line_has_no_credentials"] = set(ready) == {"port", "database", "users"}
        result["http"] = http_checks(server, manifest)
        result["sigterm_exit"] = server.stop()
        result["port_closed_after_stop"] = E.wait_port_closed(server.port)
        server = None
        identity = _identity(run_)
    finally:
        if server is not None:
            server.stop()
        residue = run_.close()
    result["residue"] = residue
    result["drills"] = drills(out)
    result["serve_ctrl_c"] = serve_ctrl_c(out)
    result["serve_supervisor_killed"] = serve_supervisor_killed(out)
    result["serve_interrupts"] = serve_interrupts(out)
    result["fresh_identity_per_run"] = bool(identity) and identity != result["serve_ctrl_c"]["identity_digest"]
    result["https"] = https_refusals(out)
    after = E.snapshot()
    result["checkout_unchanged"] = E.compare(before, after)
    http = result["http"]
    d, s = result["drills"], result["serve_ctrl_c"]
    checks = {
        "seed_ids_resolved": result["seed_ids_resolved"],
        "ready_database_is_temporary": result["ready_database_is_temporary"],
        "ready_line_has_no_credentials": result["ready_line_has_no_credentials"],
        "login_page_200": http["login_page"] == 200,
        "password_login_returns_to_app": http["password_login"] == (302, "/practice/app/"),
        "app_entry_private_desk": http["app_entry"] == (200, True, True),
        "manifest_scope": http["manifest"][0] == 200 and "manifest+json" in http["manifest"][1]
        and http["manifest"][2:] == ("/practice/app/", "/practice/app/"),
        "wechat_mock_login": http["wechat_mock_login"] == (200, True),
        "mp_today_sees_tasks_and_capability": http["mp_today"][0] == 200 and http["mp_today"][1] >= 5
        and http["mp_today"][2] is True,
        "wechat_real_code_refused": http["wechat_real_code_refused"] == 400,
        "normal_stop": result["sigterm_exit"] == 0 and result["port_closed_after_stop"],
        "residue_ok": residue["ok"],
        "drill_sigterm": d["sigterm_exit"] == 0 and d["sigterm_port_closed"],
        "drill_kill": d["kill_port_closed"] and d["kill_process_gone"],
        "drill_timed_exit": d["timed_exit_code"] == 0 and d["timed_exit_seconds_ok"],
        "drill_half_start": d["half_start_exit"] == 70 and d["half_start_no_ready"] and d["half_start_port_closed"],
        "drill_residue": d["drill_residue"]["temp_root_removed"] and d["drill_residue"]["ports_closed"]
        and not d["drill_residue"]["leftover_processes"] and not d["drill_residue"]["repo_state_changed"]
        and d["drill_residue"]["non_loopback_attempts"] == 0 and d["drill_missing_reports"] == 1,
        "serve_ctrl_c": s["ready_before_signal"] and s["exit_code"] == 0 and s["final_state"] == "stopped"
        and s["residue_ok"] is True and s["operator_sheet_written"] and s["credentials_not_in_stdout"],
        "serve_supervisor_killed": all(result["serve_supervisor_killed"].values()),
        # PWA-1.2: Ctrl-C at each phase; the exit code, status.json and the residue agree.
        "serve_cancel_preparing_no_child": _clean_cancel(result["serve_interrupts"]["preparing"], 0)
        and result["serve_interrupts"]["preparing"]["signal_at"] == {"state": "preparing", "step": "export"},
        "serve_cancel_seeding": _clean_cancel(result["serve_interrupts"]["seeding"], 1)
        and result["serve_interrupts"]["seeding"]["signal_at"].get("step") == "seed",
        "serve_cancel_starting": _clean_cancel(result["serve_interrupts"]["starting"], 2)
        and result["serve_interrupts"]["starting"]["signal_at"] == {"state": "starting", "step": "backend"},
        "serve_cancel_switching": _clean_cancel(result["serve_interrupts"]["switching"], 3)
        and result["serve_interrupts"]["switching"]["signal_at"] == {"state": "switching", "step": "backend"}
        and (result["serve_interrupts"]["switching"]["switch"] or {}).get("reason") == "cancelled",
        "serve_unresponsive_backend_fails_loudly": _forced_failure(result["serve_interrupts"]["unresponsive"]),
        "fresh_identity_per_run": result["fresh_identity_per_run"],
        **{f"https_{k}": v for k, v in result["https"].items()},
        "checkout_unchanged": not result["checkout_unchanged"],
    }
    result["checks"] = checks
    report = out / "selfcheck.json"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    findings = E.scan_evidence(out, run_.secrets())
    checks["evidence_has_no_login_material"] = not findings
    result["evidence_findings"] = len(findings)
    # The final file holds every check the terminal prints, the evidence scan included.
    report.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    findings += E.scan_evidence(out, run_.secrets())
    if findings and checks["evidence_has_no_login_material"]:
        checks["evidence_has_no_login_material"] = False
        result["evidence_findings"] = len(findings)
        report.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    for name, ok in checks.items():
        print(("PASS " if ok else "FAIL ") + name)
    if findings:
        print("evidence findings: " + "; ".join(findings))
    ok = all(checks.values())
    print(f"selfcheck: {sum(checks.values())}/{len(checks)} checks, evidence {out}")
    print("PWA1_SELFCHECK_OK" if ok else "PWA1_SELFCHECK_FAILED")
    return 0 if ok else 1
