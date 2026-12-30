"""Offline D5.19 regression. stdout is one JSON result, never raw child logs."""

import argparse
import contextlib
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures
import sources

Q = sources.Q
CASES = (
    "pulse.wav",
    "seek.mp3",
    "control.mp3",
    "pulse.m4a",
    "damaged",
    "clip",
    "wrongVersion",
    "sequence",
    "seekLock",
    "pauseLock",
    "rateLock",
    "resume",
    "expired",
)


def arguments():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--scratch", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--chromium", action="store_true")
    mode.add_argument("--electron", action="store_true", help="on hold, separate approval required")
    return parser.parse_args()


def private(path):
    if (
        path.resolve() != path
        or not path.is_dir()
        or path.stat().st_uid != os.getuid()
        or stat.S_IMODE(path.stat().st_mode) != 0o700
    ):
        raise ValueError("private directory")


@contextlib.contextmanager
def temporary(scratch):
    base = Q / "work" if scratch is None else scratch
    if scratch is not None:
        sources.require(base.parent in (Q / "work", Q / "qa/tmp"), "scratch location")
        private(base.parent)
    private(base)
    if scratch is not None:
        sources.require(not any(base.iterdir()), "scratch not empty")
    with tempfile.TemporaryDirectory(dir=base, prefix="r") as name:
        root = Path(name)
        for d in ("h", "t", "h/profile", "h/logs", "h/crashes"):
            (root / d).mkdir(mode=0o700)
        home = str(root / "h")
        env = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "LANG": "en_US.UTF-8",
            "HOME": home,
            "CFFIXED_USER_HOME": home,
            "TMPDIR": str(root / "t"),
        }
        yield root, env


def reap(group):
    for signum in (0, signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(group, signum)
            for _ in range(20):
                time.sleep(0.05)
                os.killpg(group, 0)
        except ProcessLookupError:
            return
    raise RuntimeError("child group")


def observe(stream, stats, denied_event):
    for line in stream:
        stats["lines"] += 1
        msg = line.lower()
        if b"sandbox" in msg and b"<launching>" not in msg:
            stats["sandboxWarnings"] += 1
        denied = any(
            x in msg
            for x in (
                b"sandbox_extension_issue_file",
                b"operation not permitted",
                b"permission denied",
                b"sandbox deny",
                b"deny(1)",
                b"access denied",
            )
        )
        if denied and not stats["resourceDenied"]:
            stats["resourceDenied"] = True
            # No raw diagnostics, paths, retries or changes to permissions.
            denied_event.set()


def launch(root, env, chromium):
    if chromium:
        command = ["/opt/homebrew/bin/node", root / "chromium.cjs"]
    else:
        executable = root / "dist/Electron.app" / sources.EXE
        command = [
            executable,
            "--mute-audio",
            "--disable-audio-output",
            "--disable-audio-input",
            "--disable-background-networking",
            f"--user-data-dir={root}/h/profile",
            root / "main.cjs",
        ]
    return monitored(command, root, env)


def monitored(command, root, env):
    stats = {"lines": 0, "sandboxWarnings": 0, "resourceDenied": False}
    denial = threading.Event()
    with (
        tempfile.TemporaryFile(dir=root) as output,
        subprocess.Popen(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.PIPE,
            start_new_session=True,
        ) as proc,
    ):
        reader = threading.Thread(target=observe, args=(proc.stderr, stats, denial), daemon=True)
        reader.start()
        try:
            deadline = time.monotonic() + 75
            while proc.poll() is None and not denial.wait(0.05):
                if time.monotonic() > deadline:
                    raise TimeoutError("host deadline")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=3)
            reap(proc.pid)
            reader.join(timeout=2)
        sources.require(not reader.is_alive(), "stderr monitor")
        if stats["resourceDenied"]:
            return {"error": "resource-denied", "diagnostics": stats, "exit": proc.returncode}
        output.seek(0)
        records = [line[5:] for line in output if line.startswith(b"D519 ")]
    result = json.loads(records[0]) if len(records) == 1 else {"error": "host-report"}
    result.update(exit=proc.returncode, diagnostics=stats)
    return result


def verify(host, result, chromium):
    versions = {"platform": "darwin", "arch": "arm64"}
    if chromium:
        sources.require("electron" not in result.get("runtime", {}), "mixed runtime")
        versions.update(playwright="1.62.1", chromium="149.0.7827.55", offline=True)
    else:
        versions.update(
            electron=host["electron"],
            chrome=host["chromium"],
            node=host["node"],
            v8=host["v8"],
            modules=host["abiDeclaration"],
        )
    sources.require(result["exit"] == 0 and "error" not in result, "host")
    sources.require(not result["diagnostics"]["resourceDenied"], "resource denial")
    sources.require(versions.items() <= result["runtime"].items(), "versions")
    for label in ("before", "after"):
        sample = result[label]
        required = (
            ("headless", "chromiumSandbox", "switchesChecked", "executableMapped")
            if chromium
            else ("hidden", "sandboxed")
        )
        sources.require(
            sample["muted"] is True
            and sample["sockets"] == 0
            and all(sample[k] is True for k in required),
            "runtime",
        )
        if not chromium:
            sources.require(sample["mapped"] == [True] * 3, "native mappings")
    assets = {"index.html", "probe.js", *sources.SCRIPTS, *fixtures.TRACKS, "bad.mp3"}
    sources.require(set(result["requests"]) == assets, "asset coverage")
    cases = result["cases"]
    sources.require(tuple(cases) == CASES, "case coverage")
    failed = [key for key in CASES if cases[key]["ok"] is not True]
    for name in CASES[:4]:
        if name in failed:
            continue
        markers = cases[name]["markers"]
        expected = [0, 300, 600] if name.endswith(".mp3") else [0, 3, 6]
        sources.require([m["start"] for m in markers] == expected, "missing marker")
        for point, hz in zip(markers, [431, 997, 1723], strict=True):
            sources.require(
                point["ok"] is True
                and point["match"] is True
                and point["rms"] > 0.06
                and abs(point["peakHz"] - hz) < 20,
                "marker",
            )
    return failed


def execute(scratch, chromium):
    report = {"phase": "D5.19", "deliverable": False, "status": "error"}
    report["target"] = "chromium-headless" if chromium else "electron"
    step = "scratch"
    try:
        with temporary(scratch) as (root, env):
            step = "sources"
            report["sources"] = sources.stage(root, env, chromium)
            if chromium:
                report["chromiumSha256"] = sources.browser_env(env)
            step = "fixtures"
            report["fixtures"] = fixtures.synthesize(root / "page", env)
            step = "window"
            report["observation"] = launch(root, env, chromium)
            step = "verify"
            failed = verify(report["sources"]["host"], report["observation"], chromium)
            step = "cleanup"
        report.update(failed=failed, status="failed" if failed else "passed")
        return report, int(bool(failed))
    except (Exception, KeyboardInterrupt) as exc:
        report.update(step=step, error=type(exc).__name__)
        return report, 2


def interrupt(*_args):
    raise KeyboardInterrupt


if __name__ == "__main__":
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    args = arguments()
    if not args.chromium and not args.electron:
        outcome, code = {"status": "held", "reason": "electron-on-hold", "deliverable": False}, 2
    else:
        outcome, code = execute(args.scratch, args.chromium)
    print(json.dumps(outcome, indent=2, allow_nan=False))
    sys.exit(code)
