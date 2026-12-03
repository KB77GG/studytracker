"""Retry completed English-only structural exceptions in small fixed batches."""

import json
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
directory = ROOT / "tmp/collocation-release-20261203"
checkpoints = directory / "rechecks"
checkpoints.mkdir(exist_ok=True)
sources = json.loads((directory / "source.json").read_text())
unique = {}
for row in sources:
    unique.setdefault(row["source_sha256"], row)
job_path = checkpoints / "jobs.json"
if job_path.exists():
    jobs = json.loads(job_path.read_text())
else:
    wanted = {
        row["source_sha256"]
        for row in json.loads((directory / "exceptions.json").read_text())
        if row["status"] == "uncertain"
    }
    rows = [row for key, row in unique.items() if key in wanted]
    jobs = [
        {
            "batch": f"recheck-{i//5:04d}",
            "sources": [{"id": r["id"], **r["source"]} for r in rows[i : i + 5]],
        }
        for i in range(0, len(rows), 5)
    ]
    job_path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2) + "\n")
pending = []
for job in jobs:
    path = checkpoints / (job["batch"] + ".json")
    if not path.exists() or not json.loads(path.read_text()).get("review"):
        pending.append(job)
by_id = {row["id"]: key for key, row in unique.items()}


def publish_overrides():
    overrides = []
    for path in sorted(checkpoints.glob("recheck-*.json")):
        for review in json.loads(path.read_text()).get("review", []):
            overrides.append({"source_sha256": by_id[review["id"]], "review": review})
    destination = directory / "english-recheck.json"
    temp = destination.with_suffix(".tmp")
    temp.write_text(json.dumps(overrides, ensure_ascii=False, indent=2) + "\n")
    temp.replace(destination)


if pending:
    print(
        json.dumps({"batches": len(pending), "words": sum(len(j["sources"]) for j in pending)}),
        flush=True,
    )
    process = subprocess.Popen(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "aliyun-server",
            "/root/apps/studytracker/.venv/bin/python3 /tmp/studytracker-collocation-20261203/translate_remote.py",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    def send():
        json.dump({"jobs": pending, "workers": 12}, process.stdin, ensure_ascii=False)
        process.stdin.close()

    writer = threading.Thread(target=send)
    writer.start()
    for index, line in enumerate(process.stdout, 1):
        result = json.loads(line)
        (checkpoints / (result["batch"] + ".json")).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        )
        publish_overrides()
        print(
            json.dumps(
                {
                    "completed": index,
                    "total": len(pending),
                    "batch": result["batch"],
                    "approved": sum(r["status"] == "approved" for r in result.get("review", [])),
                }
            ),
            flush=True,
        )
    writer.join()
    process.wait()
    if process.returncode:
        raise SystemExit("Worker failed; checkpoints retained")
publish_overrides()
