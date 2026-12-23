"""Serve the synthetic desktop and drive a real Electron window on a virtual X display.

Usage: run.sh desk SCENARIO [WIDTHxHEIGHT] [--reduced]
D112_ELECTRON: absolute path of an Electron 45.8.2 binary (checksum from the npm package).
D112_OUT: optional directory for screenshots and result.json.
"""

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "portable"))
sys.path.insert(1, str(HERE))
import isolated  # noqa: E402

ROOT = isolated.D
TEMP = Path(os.environ["TMPDIR"])
tracked = isolated.inputs


def inputs(root):
    names = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT, text=True
    ).split("\0")
    files = tracked(root)
    files.update(
        (n, isolated.sha(isolated.checked(root / n)))
        for n in names
        if isolated.SOURCES.fullmatch(n)
    )
    return files


isolated.inputs = inputs


def build():
    """Compile the unchanged main process to the private folder."""
    app = TEMP / "app"
    app.mkdir()
    shutil.copyfile(ROOT / "desktop/package.json", app / "package.json")
    subprocess.run(
        [
            "node",
            "desktop/node_modules/typescript/bin/tsc",
            "-p",
            "desktop/tsconfig.json",
            "--outDir",
            str(app / "dist"),
        ],
        cwd=ROOT,
        check=True,
        timeout=60,
    )
    return app


def wait(child, limit, restart):
    """A scenario may ask for a restart of the service with other settings, as an operator does."""
    ask, end = TEMP / "restart.json", time.monotonic() + limit
    while child.poll() is None and time.monotonic() < end:
        if ask.exists():
            restart(json.loads(ask.read_text()))
            ask.unlink()
        time.sleep(0.1)
    if child.poll() is None:
        os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def drive(app, scenario, size, reduced, data, limit, restart):
    home = TEMP / "electron-home"
    (home / "profile").mkdir(parents=True, exist_ok=True)
    out = TEMP / "out"
    out.mkdir(exist_ok=True)
    ticket = TEMP / "input.json"
    ticket.write_text(json.dumps(dict(data, out=str(out), size=size, build=str(app))))
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("D112")},
        "HOME": str(home),
        "D112_INPUT": str(ticket),
        "XDG_RUNTIME_DIR": str(home),
        "TZ": "Asia/Shanghai",
    }
    args = [
        "xvfb-run",
        "-a",
        "-s",
        "-screen 0 1600x1100x24",
        "bash",
        str(HERE / "window.sh"),
        os.environ["D112_ELECTRON"],
        "--no-sandbox",
        "--mute-audio",
        "--disable-gpu",
        f"--user-data-dir={home / 'profile'}",
    ]
    if reduced:
        args.append("--force-prefers-reduced-motion")
    args += [str(HERE / "driver.cjs"), scenario]
    logs = [TEMP / "driver.out", TEMP / "driver.err"]
    with logs[0].open("w") as stdout, logs[1].open("w") as stderr:
        child = subprocess.Popen(
            args,
            cwd=TEMP,
            env=env,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
        )
        wait(child, limit, restart)
    print(logs[0].read_text(errors="replace"), end="")
    if child.returncode:
        print(logs[1].read_text(errors="replace")[-1500:])
    target = os.environ.get("D112_OUT")
    if target:
        Path(target).mkdir(parents=True, exist_ok=True)
        for f in out.iterdir():
            shutil.copyfile(f, Path(target) / f.name)
    return child.returncode


def main():
    import scenarios

    scenario = sys.argv[1]
    size = next((a for a in sys.argv[2:] if "x" in a and a[0].isdigit()), "1280x840")
    plan = scenarios.PLANS[scenario]
    report = dict(
        mode=plan["mode"],
        cleanup={},
        serviceLimit=240,
        outages=[],
        unlocks=0,
        trackSeconds=plan.get("track", 4),
        flags=plan.get("flags", []),
    )
    app = build()
    with isolated.candidate(report) as (case, server, env):
        user = case.seed_manifest["pwa1"]["users"]
        path = case.data / "app.sqlite"
        with closing(sqlite3.connect(path)) as con:
            con.row_factory = sqlite3.Row
            extra = plan["seed"](con, case, ROOT) or {}
            con.commit()

        def restart(flags):
            """Same database, port and secret, other settings."""
            report["flags"] = [*plan.get("flags", []), *flags]
            assert server.stop() == 0
            server.start("F6", duration=report["serviceLimit"])

        # "then": the same app is started a second time, on the same computer.
        for name in filter(None, (scenario, plan.get("then"))):
            code = drive(
                app,
                name,
                size,
                "--reduced" in sys.argv,
                dict(
                    origin=f"http://127.0.0.1:{server.port}",
                    username=user["b"]["username"],
                    password=case.seed_manifest["password"],
                    teacher=case.seed_manifest["users"]["teacher"]["username"],
                    extra=extra,
                ),
                plan.get("limit", 110),
                restart,
            )
            if code:
                break
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            plan["check"](con, extra)
    assert not code, code
    print("LAB_OK", scenario, size, json.dumps(report["cleanup"]["lab"])[:260])


if __name__ == "__main__":
    main()
