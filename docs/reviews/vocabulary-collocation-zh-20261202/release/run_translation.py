"""Local checkpoint controller; sends vocabulary to a narrow SSH cloud worker."""

import argparse
import collections
import hashlib
import json
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--only-failed", action="store_true")
    args = parser.parse_args()
    directory = ROOT / "tmp/collocation-release-20261203"
    checkpoints = directory / "batches"
    checkpoints.mkdir(exist_ok=True)
    rows = json.loads((directory / "source.json").read_text())
    unique = {}
    for row in rows:
        unique.setdefault(row["source_sha256"], row)
    ordered = list(unique.values())
    jobs = []
    for i in range(0, len(ordered), 20):
        group = ordered[i : i + 20]
        batch = f"{i//20:04d}"
        path = checkpoints / (batch + ".json")
        digest = hashlib.sha256(json.dumps(group, sort_keys=True).encode()).hexdigest()
        old = json.loads(path.read_text()) if path.exists() else {}
        if old and old.get("source_digest") != digest:
            raise ValueError("Checkpoint source changed: " + batch)
        if old.get("review"):
            continue
        if args.only_failed and not old.get("error"):
            continue
        jobs.append(
            {
                "batch": batch,
                "sources": [{"id": r["id"], **r["source"]} for r in group],
                "draft": old.get("draft"),
                "source_digest": digest,
            }
        )
    if args.limit:
        jobs = jobs[: args.limit]
    if not jobs:
        print("All batches already complete", flush=True)
        return
    digests = {job["batch"]: job["source_digest"] for job in jobs}
    print(
        json.dumps(
            {
                "todo_batches": len(jobs),
                "words": sum(len(j["sources"]) for j in jobs),
                "workers": args.workers,
            }
        ),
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
        json.dump({"jobs": jobs, "workers": args.workers}, process.stdin, ensure_ascii=False)
        process.stdin.close()

    writer = threading.Thread(target=send)
    writer.start()
    done, statuses = 0, collections.Counter()
    for line in process.stdout:
        result = json.loads(line)
        result["source_digest"] = digests[result["batch"]]
        path = checkpoints / (result["batch"] + ".json")
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        temp.replace(path)
        done += 1
        statuses.update(row["status"] for row in result.get("review", []))
        if result.get("error"):
            statuses.update({"batch_errors": 1})
        print(
            json.dumps(
                {
                    "finished": done,
                    "total": len(jobs),
                    "batch": result["batch"],
                    "counts": dict(statuses),
                }
            ),
            flush=True,
        )
    writer.join()
    process.wait()
    if process.returncode:
        # stderr intentionally not printed: unexpected dependency messages may include configuration.
        raise SystemExit("Remote worker failed; completed checkpoints are retained")


if __name__ == "__main__":
    main()
