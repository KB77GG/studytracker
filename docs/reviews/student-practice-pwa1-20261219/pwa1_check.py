"""``pwa1.py check``: everything the local machine must pass for PWA-1, in one command.

    $P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py check --worktree --out <new dir>
    $P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py check --ref <commit> --out <new dir>

``--worktree`` checks the working tree as it is (tracked, changed and new files); every step
only reads the checkout and exports its own copy. ``--ref`` makes a shared clone of the commit
in a temporary directory outside the checkout and runs ``check --worktree`` of that commit's
own tooling inside it, so nothing is ever checked out in this repository.

Steps (each logs to ``<out>/<step>.log``, runs in its own process group with a private HOME and
TMPDIR outside the checkout, and has a time limit). No step passes on its exit code or a keyword
alone: each one also reads its own evidence (selfcheck.json, the D0 step logs and counts, the
browser summary against the cases the driver declares, compare.json and how much the probes saw).

  pwa1_selfcheck       isolation proof, shutdown drills, HTTPS refusals  (PWA1_SELFCHECK_OK)
  d0_acceptance        the unchanged D0/D1-0 run_d0.sh: 63 PASS, W6_D0_ALL_PASS, 24 tests
                       (9 skipped), C1 49, W0-W5 119, JS 60, compat rc 0, its 4 counterexamples
  pwa1_server_tests    tests.test_practice_pwa1_app in an exported tree (5 tests)
  browser_chromium     the F/I/L/S browser cases                          (PWA1_BROWSER_OK)
  browser_webkit       the same cases in WebKit when it can launch; otherwise 待验 with how to
                       prepare it (``--require-webkit`` turns that into an environment block)
  compare_clean        2f3b106 -> candidate, F0 vs F0 and F5 vs F5, no allow-list
  counterexample_*     the four PWA-1 faults, each alone: rc 1 and caught in its scenario
  legacy_cdn_hosts     every outside host the browser guard tolerates is already on 2f3b106
  https_contract       the pre-start check with a throwaway test CA: READY when right, REFUSED
                       for each wrong item, and device rows still 待验 after READY
  https_site           PRACTICE_PWA1_HTTPS_CONFIG pre-start check, else 待验 (no test site)
  devices              Mac Chrome, Windows Chrome/Edge, iPad Safari, WeChat test build: 待验

Then cleanup: the temporary root is removed, no process or browser home of this run is left,
the checkout is byte-for-byte unchanged (every path hashed before and after), and the evidence
holds no login material.

Exit codes and the last line:
  0  PWA1_LOCAL_PASS               every executable local step passed; 待验 items are listed
  1  PWA1_TEST_FAILED <steps>      a test, comparison, counterexample or required file failed
  2  PWA1_ENV_BLOCKED <steps>      a prerequisite is missing, a step could not run, the run was
                                   interrupted, or ``--skip`` left steps out (PWA1_LOCAL_PARTIAL)
  3  PWA1_CLEANUP_FAILED <items>   checkout changed, something left behind, or evidence leak
When several apply, 1 wins over 3, and 3 over 2.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import pwa1_browser
import pwa1_env as E
import pwa1_https
import pwa1_mutations

HERE = Path(__file__).resolve().parent
ROOT = E.ROOT
D0 = E.D0
PWA = HERE.relative_to(ROOT).as_posix()
D0_REL = D0.relative_to(ROOT).as_posix()
RUN_TESTS = "docs/reviews/practice-web-batch1-20261126/run_tests.py"
BASE = "2f3b106e"

REQUIRED = [
    *(f"{PWA}/{name}" for name in (
        "pwa1.py", "pwa1_env.py", "pwa1_child.py", "pwa1_browser.py", "pwa1_browser.cjs",
        "pwa1_compare.py", "pwa1_probe.py", "pwa1_mutations.py", "pwa1_qr.py", "pwa1_https.py",
        "pwa1_serve.py", "pwa1_selfcheck.py", "pwa1_check.py", "pwa1_unit.py",
    )),
    "tests/test_practice_pwa1_app.py",
    *(f"{D0_REL}/{name}" for name in (
        "run_d0.sh", "isolated_env.py", "checkout_guard.py", "compat_baseline.py", "compat_probe.py",
        "compat_rules.py",
    )),
    RUN_TESTS,
    "api/practice_install.py",
    "services/practice_qr_login.py",
    "services/task_link_recovery.py",
    "static/js/practice_account.js",
    "static/js/practice_install.js",
    "static/js/practice_qr_login.js",
    "static/js/desk.js",
    "static/js/practice_delivery.js",
    "templates/practice/desk.html",
]

D0_COUNTEREXAMPLES = (
    "web_submit_500", "mp_today_drops_tasks", "teacher_total_plus_one", "reading_submission_plus_one",
)
WEBKIT_HOWTO = (
    "WebKit is not installed for this Playwright. To prepare it outside the checkout: "
    "`npx playwright@<the installed version> install webkit` (Linux also needs "
    "`npx playwright install-deps webkit`, root), then point PLAYWRIGHT_BROWSERS_PATH at that "
    "browser directory and rerun. A Playwright WebKit pass is still not an iPad Safari pass: "
    "that row stays 待验 until DEVICE_CHECK.md is done on a real iPad."
)
LIMITS = {  # seconds per step; a step that runs longer is killed and fails
    "pwa1_unit": 600, "pwa1_selfcheck": 900, "d0_acceptance": 3600, "pwa1_server_tests": 900,
    "browser_chromium": 2400, "browser_webkit": 2400, "compare_clean": 1500, "counterexample": 1500,
}


SELFCHECK_MIN = 31  # checks pwa1_selfcheck records: PWA-1.1's 26 plus the five PWA-1.2 serve-interrupt drills
# Every step that starts a process through the runner (the app, a backend, a browser or a test
# stand-in) runs only after pwa1_selfcheck passed in this same run: a failed, timed-out or
# skipped isolation check stops them all (fail closed). Only these three never start anything.
UNIT_MIN = 20  # tests in pwa1_unit.py; fewer means the file was cut down
STATIC_STEPS = ("https_contract", "https_site", "devices")
MIN_VOLUME = {"responses": 200, "db": 150, "c1_cases": 6, "pwa1_values": 80}  # a probe that saw less is broken


class Interrupted(Exception):
    pass


# --------------------------------------------------------------------------- step runner


class Runner:
    def __init__(self, out: Path, work: Path, env: dict):
        self.out, self.work, self.env = out, work, env
        self.steps: list[dict] = []
        self.current: subprocess.Popen | None = None

    def record(self, name: str, status: str, detail: str = "", **extra) -> dict:
        row = {"name": name, "status": status, "detail": detail, **extra}
        self.steps.append(row)
        print(f"{status.upper():8} {name}" + (f"  {detail}" if detail else ""), flush=True)
        return row

    def run(self, name: str, cmd: list[str], *, cwd: Path, limit: int, env: dict | None = None) -> tuple[int | None, str, float]:
        """Run one command in its own session; returns (rc or None on timeout, log text, seconds)."""
        log_path = self.out / f"{name}.log"
        started = time.monotonic()
        home = self.work / "home" / name
        tmp = self.work / "tmp" / name
        home.mkdir(parents=True)
        tmp.mkdir(parents=True)
        step_env = {**self.env, **(env or {}), "HOME": str(home), "TMPDIR": str(tmp)}
        with open(log_path, "wb") as log:
            self.current = subprocess.Popen(
                cmd, cwd=str(cwd), env=step_env, stdout=log, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, start_new_session=True,
            )
            try:
                rc = self.current.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                stop_group(self.current)
                rc = None
            except KeyboardInterrupt:
                stop_group(self.current)
                raise Interrupted(name) from None
            finally:
                self.current = None
        return rc, log_path.read_text(errors="replace"), round(time.monotonic() - started, 1)


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop_group(proc: subprocess.Popen) -> None:
    """SIGTERM the whole group (every PWA-1 and D0 script unwinds its backend, browser and
    temporary root on it) and wait until no member is left; SIGKILL what remains after 45 s."""
    for sig, wait in ((signal.SIGTERM, 45), (signal.SIGKILL, 10)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if proc.poll() is None:
                try:
                    proc.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    pass
            if proc.poll() is not None and not group_alive(proc.pid):
                return
            time.sleep(0.2)
    if proc.poll() is None:
        proc.wait(timeout=10)


def has(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.M) is not None


def last_line(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:240] if lines else ""


def timeout_detail(seconds: float) -> str:
    return f"timed out after {seconds:.0f}s (killed)"


# --------------------------------------------------------------------------- steps


def step_unit(r: Runner, root: Path, py: str) -> None:
    """Runner, comparator, parser and preflight tests with synthetic stand-ins only (no app)."""
    rc, log, secs = r.run("pwa1_unit", [py, "-B", str(root / PWA / "pwa1_unit.py")], cwd=root,
                          limit=LIMITS["pwa1_unit"])
    ran = re.findall(r"^Ran (\d+) tests? in ", log, re.M)
    summary = re.findall(r"^pwa1_unit: (\d+)/(\d+) passed, skipped (\d+)$", log, re.M)
    good = (rc == 0 and len(ran) == 1 and has(log, r"^OK$") and has(log, r"^PWA1_UNIT_OK$") and len(summary) == 1
            and summary[0][0] == summary[0][1] == ran[0] and summary[0][2] == "0" and int(ran[0]) >= UNIT_MIN)
    if rc is None:
        r.record("pwa1_unit", "fail", timeout_detail(secs), seconds=secs)
    elif good:
        r.record("pwa1_unit", "pass", f"{ran[0]} tests OK, none skipped", seconds=secs)
    else:
        r.record("pwa1_unit", "fail", f"rc={rc} ran={ran} summary={summary} {last_line(log)}", seconds=secs)


def step_selfcheck(r: Runner, root: Path, py: str) -> None:
    rc, log, secs = r.run("pwa1_selfcheck", [py, "-B", str(root / PWA / "pwa1.py"), "selfcheck", "--out",
                                            str(r.out / "selfcheck")], cwd=root, limit=LIMITS["pwa1_selfcheck"])
    report = r.out / "selfcheck" / "selfcheck.json"
    checks = json.loads(report.read_text()).get("checks", {}) if report.is_file() else {}
    wrong = sorted(k for k, v in checks.items() if v is not True)
    # The terminal summary and the JSON must describe the same checks.
    printed = re.findall(r"^selfcheck: (\d+)/(\d+) checks", log, re.M)
    lines = re.findall(r"^(?:PASS|FAIL) (\S+)$", log, re.M)
    same = (len(printed) == 1 and int(printed[0][0]) == int(printed[0][1]) == len(checks)
            and sorted(lines) == sorted(checks))
    if rc is None:
        r.record("pwa1_selfcheck", "fail", timeout_detail(secs), seconds=secs)
    elif rc == 0 and has(log, r"^PWA1_SELFCHECK_OK$") and len(checks) >= SELFCHECK_MIN and not wrong and same:
        r.record("pwa1_selfcheck", "pass", f"PWA1_SELFCHECK_OK, {len(checks)}/{len(checks)} checks true "
                 "(terminal and selfcheck.json agree)", seconds=secs)
    else:
        r.record("pwa1_selfcheck", "fail", f"rc={rc} {len(checks)} checks in JSON, printed {printed}, "
                 f"terminal and JSON agree: {same}, not true: {wrong[:6]} {last_line(log)}", seconds=secs)


NODE_SUMMARY_KEYS = ("tests", "pass", "fail", "cancelled", "skipped", "todo")


def node_test_problems(text: str, expected: int) -> list[str]:
    """Judge a ``node --test`` log by its summary block, in TAP (``# pass 60``, Node 22's default
    without a terminal) or spec form (``ℹ pass 60``, the default from Node 23 on). Every counter
    must appear exactly once: ``expected`` tests, all passed, none failed, cancelled, skipped or todo."""
    if not text.strip():
        return ["no node test log"]
    problems = []
    found = {}
    for key in NODE_SUMMARY_KEYS:
        values = re.findall(rf"^(?:#|\u2139)\s+{key}\s+(\d+)\s*$", text, re.M)
        if len(values) != 1:
            problems.append(f"'{key}' summary line found {len(values)} times")
        else:
            found[key] = int(values[0])
    if problems:
        return problems
    if found["tests"] != expected or found["pass"] != expected:
        problems.append(f"{found['pass']}/{found['tests']} passed, expected {expected}/{expected}")
    for key in ("fail", "cancelled", "skipped", "todo"):
        if found[key]:
            problems.append(f"{key} {found[key]}")
    return problems


def d0_problems(log: str, evidence: Path) -> list[str]:
    """The D0 baseline numbers the task book fixes, read from run_d0.sh and its step logs."""
    problems = []
    passes = len(re.findall(r"^PASS ", log, re.M))
    fails = re.findall(r"^FAIL .*", log, re.M)
    if passes != 63:
        problems.append(f"{passes} PASS lines, expected 63")
    if fails:
        problems.append(f"FAIL lines: {fails[:3]}")
    if not has(log, r"^W6_D0_ALL_PASS$"):
        problems.append("no W6_D0_ALL_PASS")
    if not has(log, r"^PASS compat_main_vs_candidate \(rc=0\)$"):
        problems.append("compat not rc 0")
    for cx in D0_COUNTEREXAMPLES:
        if not has(log, rf"^PASS counterexample_{cx} \(rc=1\)$"):
            problems.append(f"D0 counterexample {cx} not rc 1")

    def read(name):
        path = evidence / f"{name}.log"
        return path.read_text(errors="replace") if path.is_file() else ""

    counts = (
        ("d0_new_tests", r"^Ran 24 tests in ", r"^OK \(skipped=9\)$", "channel/cross-device/install 24 (9 skipped)"),
        ("c1_contract_and_render_tests", r"^Ran 49 tests in ", r"^OK$", "C1 49"),
        ("w0_w5_related_tests", r"^Ran 119 tests in ", r"^OK$", "W0-W5 119"),
    )
    for name, ran, ok, label in counts:
        text = read(name)
        if not (has(text, ran) and has(text, ok)):
            problems.append(f"{label} not as in D0 ({name}.log)")
    problems += [f"client JS: {p} (client_js_tests.log)" for p in node_test_problems(read("client_js_tests"), 60)]
    return problems


def step_d0(r: Runner, root: Path, py: str) -> None:
    evidence = r.out / "d0"
    rc, log, secs = r.run("d0_acceptance", ["bash", str(root / D0_REL / "run_d0.sh"), str(evidence)], cwd=root,
                          limit=LIMITS["d0_acceptance"], env={"PRACTICE_PYTHON": py})
    if rc is None:
        r.record("d0_acceptance", "fail", timeout_detail(secs), seconds=secs)
        return
    problems = d0_problems(log, evidence)
    if rc == 0 and not problems:
        r.record("d0_acceptance", "pass", "63 PASS, W6_D0_ALL_PASS, 24(9 skipped)/49/119/JS 60, compat rc 0, "
                 "4 D0 counterexamples rc 1", seconds=secs)
    else:
        r.record("d0_acceptance", "fail", f"rc={rc}; " + "; ".join(problems[:6]), seconds=secs)


def step_server_tests(r: Runner, root: Path, py: str) -> None:
    tree = r.work / "server-tests-tree"
    export = subprocess.run([py, "-B", str(root / D0_REL / "checkout_guard.py"), "export", "--worktree",
                             "--source", str(root), "--dest", str(tree)], capture_output=True, text=True,
                            env=E.ordinary_env())
    if export.returncode != 0:
        r.record("pwa1_server_tests", "blocked", f"export failed: {last_line(export.stderr or export.stdout)}")
        return
    rc, log, secs = r.run("pwa1_server_tests", [py, "-B", RUN_TESTS, "tests.test_practice_pwa1_app"], cwd=tree,
                          limit=LIMITS["pwa1_server_tests"])
    E.remove_tree(tree)
    if rc is None:
        r.record("pwa1_server_tests", "fail", timeout_detail(secs), seconds=secs)
    elif rc == 0 and has(log, r"^Ran 5 tests in ") and has(log, r"^OK$") and "PRIVATE_CONFIG_OK" in log:
        r.record("pwa1_server_tests", "pass", "Ran 5 tests, OK, PRIVATE_CONFIG_OK", seconds=secs)
    else:
        r.record("pwa1_server_tests", "fail", f"rc={rc} {last_line(log)}", seconds=secs)


def step_browser(r: Runner, root: Path, py: str, engine: str, *, require: bool) -> dict | None:
    name = f"browser_{engine}"
    ready, why = pwa1_browser.environment_ready(engine)
    if not ready:
        if engine == "webkit" and not require:
            r.record(name, "pending", f"待验: WebKit cannot launch here ({why}). {WEBKIT_HOWTO}")
        else:
            r.record(name, "blocked", f"{engine} cannot launch: {why}")
        return None
    out = r.out / name
    rc, log, secs = r.run(name, [py, "-B", str(root / PWA / "pwa1.py"), "browser", "--engine", engine, "--out",
                                 str(out)], cwd=root, limit=LIMITS[name])
    summary_path = out / f"browser-{engine}.json"
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else None
    declared = declared_cases(root / PWA / "pwa1_browser.cjs", r.env)
    if not declared:
        r.record(name, "fail", "could not list the cases pwa1_browser.cjs declares", seconds=secs)
        return summary
    counts, problems = "", ["no browser summary"]
    dropped = sorted(set(ORIGINAL_CASES) - set(declared))
    if summary:
        ran = [c["id"] for c in summary["cases"]]
        counts = f"{summary['passed']}/{len(declared)} declared cases passed, {summary['seconds']}s"
        problems = []
        if sorted(ran) != sorted(declared):
            problems.append(f"ran {len(ran)} cases, declared {len(declared)}: missing "
                            f"{sorted(set(declared) - set(ran))[:5]}, extra {sorted(set(ran) - set(declared))[:5]}")
        if any(c["status"] != "pass" for c in summary["cases"]) or summary["passed"] != len(declared):
            problems.append("not every case passed")
        if not summary.get("complete") or not summary.get("browser_home_removed"):
            problems.append("driver incomplete or browser home left")
    if dropped:
        problems.append(f"original PWA-1 cases no longer declared: {dropped[:8]}")
    if rc is None:
        r.record(name, "fail", timeout_detail(secs), seconds=secs)
    elif rc == 0 and has(log, r"^PWA1_BROWSER_OK$") and not problems:
        r.record(name, "pass", f"PWA1_BROWSER_OK, {counts}", seconds=secs)
    elif rc == 2:
        r.record(name, "blocked", last_line(log), seconds=secs)
    else:
        failed = summary["failed"] if summary else []
        r.record(name, "fail", f"rc={rc} {counts} failed={failed[:8]} {'; '.join(problems)} {last_line(log)}",
                 seconds=secs)
    return summary


def step_compare(r: Runner, root: Path, py: str, mutation: str | None) -> None:
    name = f"counterexample_{mutation}" if mutation else "compare_clean"
    cmd = [py, "-B", str(root / PWA / "pwa1_compare.py"), "--worktree", "--out", str(r.out / name)]
    if mutation:
        cmd += ["--mutation", mutation]
    rc, log, secs = r.run(name, cmd, cwd=root, limit=LIMITS["counterexample" if mutation else "compare_clean"])
    verdict = last_line(log)
    evidence = r.out / name
    report = json.loads((evidence / "compare.json").read_text()) if (evidence / "compare.json").is_file() else {}
    volume = probe_volume(evidence)
    thin = [f"{k}={v} (< {MIN_VOLUME[k]})" for k, v in volume.items() if v < MIN_VOLUME[k]]
    if rc is None:
        r.record(name, "fail", timeout_detail(secs), seconds=secs)
    elif "PWA1_COMPARE_BLOCKED" in verdict:
        # An environment failure is never counted as a caught counterexample or a clean result.
        r.record(name, "blocked", verdict, seconds=secs)
    elif not mutation:
        ok = (rc == 0 and verdict == "PWA1_COMPARE_CLEAN" and report.get("verdict") == verdict
              and report.get("unexpected") == 0 and report.get("residue_ok") is True
              and sorted(report.get("presets", {})) == ["F0", "F5"] and not thin)
        detail = f"{verdict}: F0 vs F0 and F5 vs F5, 0 differences over {volume}" if ok else \
            f"rc={rc} {verdict} unexpected={report.get('unexpected')} thin={thin}"
        r.record(name, "pass" if ok else "fail", detail, seconds=secs, volume=volume)
    else:
        preset, pattern = pwa1_mutations.EXPECT[mutation]
        caught = re.fullmatch(rf"PWA1_COUNTEREXAMPLE_CAUGHT {re.escape(mutation)} in {preset}: (\S+)", verdict)
        scenarios = report.get("presets", {}).get(preset, {}).get("scenarios", {})
        ok = (rc == 1 and caught is not None and re.search(pattern, caught.group(1)) is not None
              and caught.group(1) in scenarios and report.get("residue_ok") is True and not thin)
        r.record(name, "pass" if ok else "fail", verdict if ok else f"rc={rc} {verdict} thin={thin}",
                 seconds=secs, differing_scenarios={p: sorted(d["scenarios"]) for p, d in
                                                    report.get("presets", {}).items()})


# The 53 cases PWA-1 delivered (201afbdd). Later rounds add cases; none of these may go.
ORIGINAL_CASES = (
    "F0 F1-desk-off F1-empty-list F1-malformed-list F2 F3 F4 F5 F6 "
    "I1 I2 I3 I4 I5 I6 I7 I8 I9 I10 I11 I12 I13 "
    "L1a L1b L1c L1d L1e L2 L2b L2c L3 L3b L4a L4b L4c L4d L4e L4f L4g L4h L5a L5b L5c L6 "
    "S1 S2 S3 S4 S5 S6 S7 S8 S9"
).split()


def declared_cases(cjs: Path, env: dict | None = None) -> list[str]:
    """Case ids the driver itself declares (``node pwa1_browser.cjs --list``)."""
    env = E.ordinary_env(env)
    node = env.get("PRACTICE_NODE", "node")
    listed = subprocess.run([node, str(cjs), "--list"], capture_output=True, text=True, env=env, timeout=120,
                            stdin=subprocess.DEVNULL)
    try:
        ids = json.loads(listed.stdout.strip().splitlines()[-1]) if listed.returncode == 0 else []
    except (ValueError, IndexError):
        ids = []
    return [str(i) for i in ids]


def probe_volume(evidence: Path) -> dict:
    """How much each candidate probe actually observed (smallest over F0 and F5)."""
    volume = {}
    for preset in ("F0", "F5"):
        path = evidence / f"candidate-{preset}.json"
        data = json.loads(path.read_text()) if path.is_file() else {}
        compat = data.get("compat_probe", {})
        counts = {"responses": len(compat.get("responses", {})), "db": len(compat.get("db", {})),
                  "c1_cases": len(compat.get("c1", {})), "pwa1_values": len(data.get("pwa1_probe", {}))}
        for key, value in counts.items():
            volume[key] = min(volume.get(key, value), value)
    return volume


def legacy_hosts(cjs: Path) -> list[str]:
    match = re.search(r"const LEGACY_CDN = new Set\(\[([^\]]*)\]\)", cjs.read_text())
    return re.findall(r"'([^']+)'", match.group(1)) if match else []


def step_legacy_cdn(r: Runner, root: Path, browser_summaries: list[dict]) -> None:
    hosts = legacy_hosts(root / PWA / "pwa1_browser.cjs")
    missing = []
    for host in hosts:
        found = subprocess.run(["git", "-C", str(root), "grep", "-l", "-F", host, BASE, "--", "templates", "static"],
                               env=E.ordinary_env(),
                               capture_output=True, text=True)
        if found.returncode != 0 or not found.stdout.strip():
            missing.append(host)
    # Entries read "<host> <resource kind>", e.g. "cdn.jsdelivr.net script".
    seen = sorted({h.split()[0] for s in browser_summaries for h in (s.get("legacy_cdn_aborted") or [])})
    stray = [h for h in seen if h not in hosts]
    if not hosts:
        r.record("legacy_cdn_hosts", "fail", "LEGACY_CDN list not found in pwa1_browser.cjs")
    elif missing or stray:
        r.record("legacy_cdn_hosts", "fail", f"not on {BASE}: {missing}; aborted but not listed: {stray}")
    else:
        r.record("legacy_cdn_hosts", "pass", f"{len(hosts)} hosts all referenced on {BASE} (templates/static); "
                 f"aborted in this run: {seen}", hosts=hosts, aborted=seen)


def _openssl(*args, cwd: Path) -> None:
    subprocess.run(["openssl", *args], cwd=str(cwd), check=True, capture_output=True, timeout=60, env=E.ordinary_env())


def _make_ca(folder: Path, name: str) -> None:
    _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{name}.key", "-out", f"{name}.pem",
             "-days", "2", "-subj", f"/CN=PWA-1 throwaway {name}", "-addext", "basicConstraints=critical,CA:TRUE",
             "-addext", "keyUsage=critical,keyCertSign,cRLSign", cwd=folder)


def _make_leaf(folder: Path, name: str, ca: str, host: str) -> None:
    (folder / f"{name}.ext").write_text(f"subjectAltName=DNS:{host}\nbasicConstraints=CA:FALSE\n"
                                        "extendedKeyUsage=serverAuth\n")
    _openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{name}.key", "-out", f"{name}.csr",
             "-subj", f"/CN={host}", cwd=folder)
    _openssl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{ca}.pem", "-CAkey", f"{ca}.key",
             "-CAcreateserial", "-out", f"{name}.pem", "-days", "1", "-extfile", f"{name}.ext", cwd=folder)
    os.chmod(folder / f"{name}.key", 0o600)


def https_contract_cases(folder: Path) -> dict:
    """The pre-start check on throwaway material: right config READY, each wrong item REFUSED."""
    host = "pwa1-device.test"
    _make_ca(folder, "ca")
    _make_ca(folder, "other_ca")
    _make_leaf(folder, "leaf", "ca", host)
    _make_leaf(folder, "wrong_host", "ca", "elsewhere.test")

    def config(name, **change):
        body = {"purpose": pwa1_https.PURPOSE, "origin": f"https://{host}:8443", "test_hosts": [host],
                "certificate": str(folder / "leaf.pem"), "private_key": str(folder / "leaf.key"),
                "trust_anchor": str(folder / "ca.pem"), "isolated_backend": True, **change}
        path = folder / f"{name}.json"
        path.write_text(json.dumps(body))
        return pwa1_https.preflight(path, checkout=ROOT)

    ready = config("ready")
    cases = {
        "ready": (ready, None),
        "wrong_host_certificate": (config("wrong_host", certificate=str(folder / "wrong_host.pem"),
                                          private_key=str(folder / "wrong_host.key")), "certificate_covers_host"),
        "other_trust_anchor": (config("other_anchor", trust_anchor=str(folder / "other_ca.pem")),
                               "chain_and_host_verify"),
        "mismatched_key": (config("mismatched_key", private_key=str(folder / "wrong_host.key")),
                           "chain_and_host_verify"),
        "production_origin": (config("production", origin="https://www.studytracker.xin",
                                     test_hosts=["www.studytracker.xin"]), "not_production"),
        "unlisted_host": (config("unlisted", test_hosts=["other.test"]), "listed_test_host"),
        "plain_http": (config("plain_http", origin=f"http://{host}:8443"), "https_origin"),
        "not_isolated": (config("not_isolated", isolated_backend=False), "isolated_backend"),
        "missing_config": (pwa1_https.preflight(None), "config_present"),
    }
    os.chmod(folder / "leaf.key", 0o644)
    cases["world_readable_key"] = (config("world_readable"), "key_not_world_readable")
    os.chmod(folder / "leaf.key", 0o600)
    results = {}
    for name, (result, check) in cases.items():
        if check is None:
            results[name] = result["verdict"] == "READY"
        else:
            results[name] = result["verdict"] == "REFUSED" and result["checks"].get(check) is False
    results["devices_still_pending_after_ready"] = set(pwa1_https.device_status().values()) == {"待验（未测）"}
    return results


def step_https_contract(r: Runner) -> None:
    if not shutil.which("openssl"):
        r.record("https_contract", "pending", "待验: openssl not found, the positive pre-start case was not built "
                 "(the refusals are covered by pwa1_selfcheck)")
        return
    folder = r.work / "https-contract"
    folder.mkdir()
    try:
        results = https_contract_cases(folder)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        # Only the extra positive case is lost; the refusals are still proven by pwa1_selfcheck.
        r.record("https_contract", "pending", f"待验: this openssl could not build throwaway test certificates "
                 f"({type(error).__name__}); install OpenSSL 1.1.1+ to run the positive pre-start case")
        return
    finally:
        E.remove_tree(folder)
    bad = [k for k, v in results.items() if not v]
    r.record("https_contract", "fail" if bad else "pass",
             f"wrong: {bad}" if bad else f"READY for a correct test config, REFUSED for {len(results) - 2} wrong "
             "configs, devices still 待验", cases=results)


HTTPS_RESULT_ENV = E.HTTPS_RESULT_ENV  # set only by run_ref, for its own inner check
HTTPS_STATUSES = ("pending", "pass", "blocked")


def https_site_outcome(path: Path | None, checkout: Path = ROOT) -> dict:
    """The one judgement of an HTTPS test-site config, used by --worktree directly and by --ref in
    the outer process. No config: 待验. Any refusal (an empty object, ``null``, a number, a wrong
    field type, an unreadable file included): blocked, so the device run cannot start. READY only says
    the pre-start check passed: nothing is contacted. The detail never carries the path or content."""
    if path is None:
        return {"status": "pending", "detail": "待验: no independent HTTPS test site configured "
                "(PRACTICE_PWA1_HTTPS_CONFIG unset); the HTTPS device run does not start"}
    try:
        result = pwa1_https.preflight(path, checkout=checkout)
    except Exception as error:  # noqa: BLE001 - fail closed; only the type is reported
        return {"status": "blocked", "detail": "HTTPS test site refused, the device run does not start: the pre-start "
                f"check could not judge the configuration ({type(error).__name__})"}
    if result["verdict"] == "READY":
        return {"status": "pass", "detail": "pre-start check READY only: no site was contacted and no device row "
                "changes; DEVICE_CHECK.md still decides", "checks": result["checks"]}
    return {"status": "blocked", "detail": "HTTPS test site refused, the device run does not start: "
            + "; ".join(result["reasons"]), "checks": result["checks"]}


def handed_https_outcome(file: str) -> dict:
    """What the outer --ref process decided. Only the status, reasons and booleans are handed over;
    anything else in the file (not an object, a wrong type, unreadable) blocks the HTTPS row."""
    try:
        outcome = json.loads(Path(file).read_text(encoding="utf-8"))
        if not isinstance(outcome, dict):
            raise ValueError("not an object")
        if outcome.get("status") not in HTTPS_STATUSES or not isinstance(outcome.get("detail"), str):
            raise ValueError("malformed")
        checks = outcome.get("checks")
        if checks is not None and not (isinstance(checks, dict) and all(
                isinstance(k, str) and isinstance(v, (bool, str)) for k, v in checks.items())):
            raise ValueError("malformed checks")
    except (OSError, ValueError, RecursionError) as error:
        return {"status": "blocked", "detail": f"the outer HTTPS pre-start result is unreadable ({type(error).__name__})"}
    return {k: outcome[k] for k in ("status", "detail", "checks") if k in outcome}


def step_https_site(r: Runner, claimed: dict | None = None) -> None:
    """``claimed``: the HTTPS inputs taken out of the environment at the entry point
    (pwa1_env.claim_https_environment). Without it (a direct call), the environment is read, not changed."""
    if claimed is None:
        claimed = {key: os.environ.get(key) or None for key in E.HTTPS_ENV}
    handed = claimed.get(HTTPS_RESULT_ENV)
    config = claimed.get(E.HTTPS_CONFIG_ENV)
    outcome = handed_https_outcome(handed) if handed else https_site_outcome(Path(config) if config else None)
    extra = {"checks": outcome["checks"]} if "checks" in outcome else {}
    r.record("https_site", outcome["status"], outcome["detail"], judged_by="outer --ref process" if handed else "this run",
             **extra)


def step_devices(r: Runner) -> None:
    rows = pwa1_https.device_status()
    r.record("devices", "pending", "待验: " + ", ".join(rows), rows=rows)


# --------------------------------------------------------------------------- whole run


def preflight_env(py: str) -> list[str]:
    problems = []
    if not shutil.which("git"):
        problems.append("git not found")
    if not shutil.which("bash"):
        problems.append("bash not found")
    # An ordinary process: never the HTTPS config path or the handed result (PWA-1.2, B).
    probe = subprocess.run([py, "-c", "import flask, flask_sqlalchemy, sqlalchemy, werkzeug"],
                           capture_output=True, text=True, env=E.ordinary_env())
    if probe.returncode != 0:
        problems.append(f"python modules missing for {py}: {last_line(probe.stderr)}")
    ready, why = pwa1_browser.environment_ready("chromium")
    if not ready:
        problems.append(f"node/playwright/Chromium not ready: {why} (see PRACTICE_NODE, NODE_PATH, "
                        "PLAYWRIGHT_BROWSERS_PATH in run_d0.sh)")
    return problems


def step_env(work: Path, py: str) -> dict:
    env = E.ordinary_env()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PRACTICE_PYTHON"] = py
    browsers = pwa1_browser.browsers_path()  # resolved before HOME moves into the temporary root
    if browsers:
        env["PLAYWRIGHT_BROWSERS_PATH"] = browsers
    env.pop(E.HTTPS_CONFIG_ENV, None)  # only this process reads it (ordinary_env drops it already)
    env.pop(HTTPS_RESULT_ENV, None)  # nor does any child of this process read the handed result
    return env


def browser_homes() -> set[str]:
    base = Path("/tmp") if Path("/tmp").is_dir() else Path(tempfile.gettempdir())
    return {str(p) for p in base.glob("pwa1[cw]-*")}


def ancestors() -> set[int]:
    """This process and its parents: their command lines name --out and must not count."""
    table = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid="], capture_output=True, text=True,
                           env=E.ordinary_env()).stdout
    parent = {}
    for line in table.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            parent[int(parts[0])] = int(parts[1])
    chain, pid = set(), os.getpid()
    while pid and pid not in chain:
        chain.add(pid)
        pid = parent.get(pid, 0)
    return chain


def leftover_processes(work: Path, out: Path, settle: float = 20) -> list[int]:
    """Processes of this run still alive ``settle`` seconds after the last step ended (a
    backend or browser that is still unwinding its own cleanup gets that long)."""
    skip = ancestors()
    deadline = time.monotonic() + settle
    while True:
        found = set()
        # With the trailing separator a sibling such as "<out>.log" in some unrelated command
        # line does not count; every step names "<out>/<step>" and its temporary root "<work>/".
        for marker in (f"{work}{os.sep}", f"{out}{os.sep}"):
            found.update(E.checkout_guard.processes_matching(marker, exclude=skip))
        if not found or time.monotonic() >= deadline:
            return sorted(found)
        time.sleep(0.5)


def scan_out(out: Path) -> list[str]:
    patterns = [("qr-content", b"sp-qr-login:1:"), ("bearer", b"Bearer ey")]
    session = re.compile(rb"/session/(?!<redacted>)[A-Za-z0-9_\-]{16,}")
    findings = []
    for path in sorted(out.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            findings += [f"{path.relative_to(out)}: {kind}" for kind, needle in patterns if needle in data]
            if session.search(data):
                findings.append(f"{path.relative_to(out)}: exam-session-token")
    return findings


def verdict_of(steps: list[dict], cleanup: list[str], skipped: list[str], interrupted: bool) -> tuple[int, str]:
    failed = [s["name"] for s in steps if s["status"] == "fail"]
    blocked = [s["name"] for s in steps if s["status"] == "blocked"]
    if failed:
        return 1, "PWA1_TEST_FAILED " + ",".join(failed)
    if cleanup:
        return 3, "PWA1_CLEANUP_FAILED " + "; ".join(cleanup[:6])
    if interrupted:
        return 2, "PWA1_ENV_BLOCKED interrupted"
    if blocked:
        return 2, "PWA1_ENV_BLOCKED " + ",".join(blocked)
    if skipped:
        return 2, "PWA1_LOCAL_PARTIAL skipped " + ",".join(skipped)
    return 0, "PWA1_LOCAL_PASS"


def write_summary(out: Path, summary: dict) -> None:
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    lines = [f"# PWA-1 local check: {summary['verdict']}", "",
             f"- mode: {summary['mode']}, head {summary['input'].get('head', '')[:12]}"
             + (f", commit {summary['input'].get('commit', '')[:12]}" if summary["input"].get("commit") else ""),
             f"- started {summary['started']}, {summary['seconds']} s, exit {summary['exit']}", "",
             "| step | status | seconds | detail |", "|---|---|---|---|"]
    for s in summary["steps"]:
        detail = str(s["detail"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {s['name']} | {s['status']} | {s.get('seconds', '')} | {detail} |")
    lines += ["", "## Cleanup", ""]
    lines += [f"- {k}: {v}" for k, v in summary["cleanup"].items()]
    pending = [s["name"] for s in summary["steps"] if s["status"] == "pending"]
    lines += ["", "## 待验 (never counted as passed)", ""] + [f"- {p}" for p in pending]
    (out / "summary.md").write_text("\n".join(lines) + "\n")


def run(args, claimed: dict | None = None) -> int:
    # Configuration ownership: the HTTPS inputs leave the environment before any process starts
    # (pwa1.py already did this; a direct caller gets the same). Only the https_site step and the
    # --ref hand-over use what was claimed.
    if claimed is None:
        claimed = E.claim_https_environment()
    else:
        E.claim_https_environment()  # anything set since is dropped as well
    E.interrupt_on_signals()
    try:
        out = E.fresh_output(args.out)
    except E.IsolationError as error:
        print(f"PWA1_ENV_BLOCKED {error}")
        return 2
    if args.ref:
        return run_ref(args, out, claimed=claimed)
    return run_worktree(args, out, claimed=claimed)


def run_worktree(args, out: Path, *, root: Path = ROOT, claimed: dict | None = None) -> int:
    started, clock = datetime.now(UTC).isoformat(timespec="seconds"), time.monotonic()
    py = os.environ.get("PRACTICE_PYTHON") or sys.executable
    skip = set(args.skip or [])
    summary = {"mode": "worktree", "started": started, "python": py, "skipped": sorted(skip)}
    manifest = E.input_manifest(root, ref=None, worktree=True, required=REQUIRED)
    summary["input"] = manifest
    (out / "input_manifest.json").write_text(json.dumps(manifest, indent=1))
    if manifest["missing"]:
        summary.update(steps=[{"name": "required_files", "status": "fail", "detail": f"missing {manifest['missing']}"}],
                       cleanup={}, verdict="PWA1_TEST_FAILED required_files", exit=1, seconds=0)
        write_summary(out, summary)
        print(f"FAIL     required_files  missing {manifest['missing']}")
        print("PWA1_REQUIRED_MISSING " + ",".join(manifest["missing"]))
        print("PWA1_TEST_FAILED required_files")
        return 1
    problems = preflight_env(py)
    if problems:
        summary.update(steps=[{"name": "environment", "status": "blocked", "detail": "; ".join(problems)}],
                       cleanup={}, verdict="PWA1_ENV_BLOCKED environment", exit=2, seconds=0)
        write_summary(out, summary)
        print("BLOCKED  environment  " + "; ".join(problems))
        print("PWA1_ENV_BLOCKED environment")
        return 2
    before = E.checkout_guard.checkout_state(root, hash_files=True)
    (out / "checkout_before.json").write_text(json.dumps(before, sort_keys=True))
    homes_before = browser_homes()
    work = Path(tempfile.mkdtemp(prefix="pwa1-check-", dir=E.temp_outside(root))).resolve()
    runner = Runner(out, work, step_env(work, py))
    print(f"head {manifest['head'][:9]}, {len(manifest['changed_files'])} changed/new files, evidence {out}", flush=True)
    interrupted = False
    summaries: list[dict | None] = []
    plan = [
        ("pwa1_selfcheck", lambda: step_selfcheck(runner, root, py)),
        ("pwa1_unit", lambda: step_unit(runner, root, py)),
        ("d0_acceptance", lambda: step_d0(runner, root, py)),
        ("pwa1_server_tests", lambda: step_server_tests(runner, root, py)),
        ("browser_chromium", lambda: summaries.append(step_browser(runner, root, py, "chromium", require=True))),
        ("browser_webkit", lambda: summaries.append(step_browser(runner, root, py, "webkit",
                                                                 require=args.require_webkit))),
        ("compare_clean", lambda: step_compare(runner, root, py, None)),
        *((f"counterexample_{m}", (lambda m=m: step_compare(runner, root, py, m))) for m in pwa1_mutations.EXPECT),
        ("legacy_cdn_hosts", lambda: step_legacy_cdn(runner, root, [s for s in summaries if s])),
        ("https_contract", lambda: step_https_contract(runner)),
        ("https_site", lambda: step_https_site(runner, claimed or {})),
        ("devices", lambda: step_devices(runner)),
    ]
    try:
        for name, action in plan:
            if name in skip:
                runner.record(name, "skipped", "--skip (debug only)")
                continue
            isolation = next((s for s in runner.steps if s["name"] == "pwa1_selfcheck"), None)
            if name not in ("pwa1_selfcheck", *STATIC_STEPS) and (isolation or {}).get("status") != "pass":
                why = "skipped" if isolation is None or isolation["status"] == "skipped" else isolation["status"]
                runner.record(name, "blocked", f"not run: isolation self-check {why}, nothing was started",
                              not_run=True)
                continue
            try:
                action()
            except (Interrupted, KeyboardInterrupt):
                raise
            except Exception as error:  # noqa: BLE001 - a tool error still ends in a readable summary.json
                runner.record(name, "fail", f"tool error {type(error).__name__}: the step could not finish")
    except (Interrupted, KeyboardInterrupt) as error:
        interrupted = True
        runner.record(str(error) or "run", "blocked", "interrupted")
    finally:
        cleanup = {}
        cleanup["temporary_root_removed"] = E.remove_tree(work)
        leftovers = leftover_processes(work, out)
        cleanup["no_leftover_processes"] = not leftovers
        new_homes = sorted(browser_homes() - homes_before)
        cleanup["no_leftover_browser_homes"] = not new_homes
        after = E.checkout_guard.checkout_state(root, hash_files=True)
        (out / "checkout_after.json").write_text(json.dumps(after, sort_keys=True))
        changes = E.compare(before, after)
        cleanup["checkout_unchanged"] = not changes
        findings = scan_out(out)
        cleanup["evidence_clean"] = not findings
    problems = []
    if not cleanup["temporary_root_removed"]:
        problems.append(f"temporary root left: {work}")
    if leftovers:
        problems.append(f"processes left: {leftovers}")
    if new_homes:
        problems.append(f"browser homes left: {new_homes}")
    if changes:
        problems.append("checkout changed: " + ", ".join(changes[:5]))
    if findings:
        problems.append(f"evidence findings: {findings[:5]}")
    code, verdict = verdict_of(runner.steps, problems, sorted(skip), interrupted)
    summary.update(steps=runner.steps, cleanup={**cleanup, "problems": problems}, verdict=verdict, exit=code,
                   seconds=round(time.monotonic() - clock, 1))
    write_summary(out, summary)
    for key, value in cleanup.items():
        print(f"{'PASS' if value else 'FAIL':8} cleanup.{key}")
    for row in runner.steps:
        if row["status"] == "pending":
            print(f"待验     {row['name']}")
    print(verdict)
    return code


def run_ref(args, out: Path, *, claimed: dict | None = None) -> int:
    """Check a commit with its own tooling, in a shared clone outside the checkout."""
    py = os.environ.get("PRACTICE_PYTHON") or sys.executable
    resolved = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", f"{args.ref}^{{commit}}"],
                              capture_output=True, text=True, env=E.ordinary_env())
    if resolved.returncode != 0:
        print(f"FAIL     ref  {args.ref!r} is not a commit here")
        print("PWA1_TEST_FAILED ref")
        return 1
    commit = resolved.stdout.strip()
    manifest = E.input_manifest(ROOT, ref=commit, worktree=False, required=REQUIRED)
    (out / "input_manifest.json").write_text(json.dumps(manifest, indent=1))
    if manifest["missing"]:
        print(f"FAIL     required_files  missing at {commit[:9]}: {manifest['missing']}")
        print("PWA1_REQUIRED_MISSING " + ",".join(manifest["missing"]))
        print("PWA1_TEST_FAILED required_files")
        return 1
    before = E.checkout_guard.checkout_state(ROOT, hash_files=True)
    (out / "checkout_before.json").write_text(json.dumps(before, sort_keys=True))
    work = Path(tempfile.mkdtemp(prefix="pwa1-ref-", dir=E.temp_outside(ROOT))).resolve()
    clone = work / "src"
    code, verdict = 2, "PWA1_ENV_BLOCKED clone"
    try:
        for cmd in (["git", "clone", "--quiet", "--shared", "--no-checkout", str(ROOT), str(clone)],
                    ["git", "-C", str(clone), "checkout", "--quiet", "--detach", commit]):
            done = subprocess.run(cmd, capture_output=True, text=True, env=E.ordinary_env())
            if done.returncode != 0:
                raise RuntimeError(last_line(done.stderr))
        (work / "home").mkdir()
        (work / "tmp").mkdir()
        inner = [py, "-B", str(clone / PWA / "pwa1.py"), "check", "--worktree", "--out", str(out / "ref-run")]
        inner += [f"--skip={name}" for name in args.skip or []]
        if args.require_webkit:
            inner.append("--require-webkit")
        env = step_env(work, py)
        env.update(HOME=str(work / "home"), TMPDIR=str(work / "tmp"))
        # The HTTPS config stays in this process: the inner check gets only the judgement, the same
        # one --worktree makes, so the two modes cannot disagree about a missing or wrong config.
        handed = work / "https-preflight.json"
        config = (claimed or {}).get(E.HTTPS_CONFIG_ENV)
        handed.write_text(json.dumps(https_site_outcome(Path(config) if config else None)))
        os.chmod(handed, 0o600)
        env[HTTPS_RESULT_ENV] = str(handed)
        print(f"commit {commit[:9]} cloned (shared, outside the checkout); running its own check", flush=True)
        proc = subprocess.Popen(inner, cwd=str(clone), env=env, start_new_session=True)
        try:
            code = proc.wait()
        except KeyboardInterrupt:
            stop_group(proc)
            code = 2
        report = out / "ref-run" / "summary.json"
        verdict = json.loads(report.read_text())["verdict"] if report.is_file() else f"PWA1_ENV_BLOCKED inner rc={code}"
    except RuntimeError as error:
        print(f"BLOCKED  clone  {error}")
    except KeyboardInterrupt:
        verdict = "PWA1_ENV_BLOCKED interrupted"
    finally:
        removed = E.remove_tree(work)
        leftovers = leftover_processes(work, out)
        changes = E.compare(before, E.checkout_guard.checkout_state(ROOT, hash_files=True))
    problems = ([] if removed else [f"clone left: {work}"]) + ([f"processes left: {leftovers}"] if leftovers else [])
    problems += ["checkout changed: " + ", ".join(changes[:5])] if changes else []
    if problems and code != 1:
        code, verdict = 3, "PWA1_CLEANUP_FAILED " + "; ".join(problems)
    (out / "ref_summary.json").write_text(json.dumps({"commit": commit, "exit": code, "verdict": verdict,
                                                      "cleanup_problems": problems}, indent=1))
    print(f"ref {commit[:9]} checked with its own tooling")
    print(verdict)
    return code
