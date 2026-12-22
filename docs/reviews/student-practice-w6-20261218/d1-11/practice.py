"""Read actual desktop pages in a new, synthetic practice-only case."""

import fcntl
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check import HOME, LAB, TICKET, process  # noqa: E402
from lab import BASE, candidate  # noqa: E402


def main():
    assert sys.flags.isolated and __debug__ and sys.dont_write_bytecode
    assert re.fullmatch(r"/private/tmp/spd17\.[a-zA-Z0-9]+", str(LAB))
    assert (
        LAB.resolve() == LAB and HOME == LAB / "home" and Path(os.environ["TMPDIR"]) == LAB / "temp"
    )
    assert not os.path.lexists(TICKET)
    assert set(sys.argv[2:]) <= {"--visual", "--reduced", "--correct"}
    mode = sys.argv[1][2:]
    assert mode in ("reading", "listening", "words", "desk")
    assert mode == "words" or "--correct" not in sys.argv
    report = dict(
        base=BASE,
        cleanup={},
        mode=mode,
        unlocks=0,
        outages=[],
        trackSeconds=4,
        serviceLimit=150,
        events={},
    )
    with (HERE / "check.py").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with candidate(report) as (case, server, env):
            print("D111_PRIVATE_DB", case.data / "app.sqlite")
            TICKET.write_text(json.dumps({"parent": os.getpid(), "origin": server.origin}))
            seed = case.seed_manifest
            data = dict(
                origin=server.origin,
                mode=mode,
                username=seed["pwa1"]["users"]["b"]["username"],
                password=seed["password"],
                visual="--visual" in sys.argv,
                correct="--correct" in sys.argv,
                reduced="--reduced" in sys.argv,
            )
            with process(HERE / "driver.cjs", data["reduced"]) as child:
                out, _ = child.communicate(json.dumps(data), timeout=90)
                if child.returncode != 0 or "D111_CLIENT_PASS" not in out.splitlines():
                    for line in out.splitlines():
                        if re.fullmatch(r"CHECK [a-zA-Z0-9_-]+", line):
                            print(line)
                    raise AssertionError("practice client")
            r = report["client"] = json.loads((LAB / "result").read_bytes())
            assert r["windows"] == 1 and not r["focus"] and not r["errors"]
            assert r["manualRequests"] == int(mode in ("reading", "listening")) and r["checks"]
            assert not any(v in json.dumps(report) for v in case.secrets())
            assert server.stop() == 0 and not case.stops[-1]["forced"]
            assert env.wait_port_closed(server.port)
            assert not env.leftover(str(HOME / "profile")) and not any(
                (HOME / "downloads").iterdir()
            )
            report["wallSeconds"] = r["elapsed"]
    if data["visual"]:
        folder = HERE / "screens" / mode
        assert folder.resolve() == folder
        folder.mkdir(parents=True, exist_ok=True)
        for pic in LAB.glob("*.png"):
            assert re.fullmatch(r"([a-z-]+)-(1024|1280)\.png", pic.name)
            dest = folder / pic.name
            assert dest.resolve() == dest and pic.resolve() == pic
            dest.write_bytes(pic.read_bytes())
    print("D111_PASS", json.dumps(report))


if __name__ == "__main__":
    main()
