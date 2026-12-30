"""生成临时合成件，随后调用同一核对入口。绝不覆盖已有目录。"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check
import isolation as fs
import rules

SCENARIOS = ("none", "partial", "full", "denied", "conflict", "missing", "mismatch", "wrong")


def fixtures(scenario):
    fs.require(scenario in SCENARIOS)
    rows, payloads = {}, {}
    for i, (group, roles) in enumerate(rules.ROLES.items(), 1):
        row = rows[group] = dict(answer="none", transfer="unknown", files=[])
        if scenario == "none" or (scenario == "partial" and i > 2):
            continue
        selected = list(roles)
        row.update(answer="offered", transfer="allowed")
        if scenario == "partial" and group == "sources":
            selected = selected[:2]
            row.update(answer="partial", transfer="unknown")
        name = f"f{i:03}.bin"
        data = payloads[name] = fs.synthetic_bytes(group, name, selected)
        row["files"].append(
            dict(
                name=name,
                roles=selected,
                bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                basis="reported" if i != 2 else "local",
            )
        )
    target = rules.TARGET.copy()
    if scenario == "partial":
        rows["recipe"].update(answer="offered", transfer="conditional")
        rows["relinkKit"].update(answer="partial", transfer="unknown")
    elif scenario == "denied":
        rows["relinkKit"]["transfer"] = "denied"
        rows["sources"] = dict(answer="unavailable", transfer="unknown", files=[])
        del payloads["f002.bin"]
    elif scenario == "conflict":
        rows["sources"]["answer"] = "conflict"
    elif scenario == "missing":
        del payloads["f004.bin"]
    elif scenario == "mismatch":
        payloads["f003.bin"] = payloads["f003.bin"][:-1] + b"!"
    elif scenario == "wrong":
        target["platform"] = "darwin-x64"
    doc = dict(schema=rules.SCHEMA, mode="synthetic", target=target, builderRequests=rows)
    return doc, payloads


def write_case(scenario, path):
    doc, payloads = fixtures(scenario)
    payloads["index.json"] = (json.dumps(doc, indent=2) + "\n").encode()
    fs.components(path)
    parent, tail = path.rsplit("/", 1)
    with fs.directory(parent) as fd:
        os.mkdir(tail, 0o700, dir_fd=fd)
        out = os.open(tail, fs.DIRECTORY, dir_fd=fd)
        try:
            for name, data in payloads.items():
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                with os.fdopen(os.open(name, flags, 0o600, dir_fd=out), "wb") as stream:
                    stream.write(data)
        finally:
            os.close(out)


def run(scenario, path):
    write_case(scenario, path)
    return check.main(["--synthetic", path])


def main(args):
    try:
        fs.require(len(args) in (1, 2) and args[0] in SCENARIOS)
        if len(args) == 2:
            return run(*args)
        parent = os.environ["TMPDIR"]
        with fs.directory(parent):
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                return run(args[0], str(Path(tmp) / "case"))
    except (KeyError, OSError, ValueError):
        return 1, dict(
            check.base("synthetic"),
            failedAt="generation",
            action="核对场景名和 TMPDIR。保留演练时请给出不存在的目录及已隔离的父目录。",
        )


if __name__ == "__main__":
    sys.exit(check.emit(main(sys.argv[1:])))
