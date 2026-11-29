"""Collect the live 80 sprint listening practice docs, audio and public exams (read-only GETs)."""

import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(sys.argv[1])
URLS = Path(sys.argv[2]).read_text().split()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
for d in ("parts", "audio", "exams"):
    (OUT / d).mkdir(parents=True, exist_ok=True)


def get(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


mappings = {
    m["target_id"]: m for m in json.load(open("data/exam_sprint/mappings.json"))["mappings"]
}
index = []
for url in URLS:
    pid = url.rsplit("/", 1)[1]
    pf = OUT / "parts" / f"{pid}.json"
    if not pf.exists():
        html = get("https://studytracker.xin" + url).decode("utf-8")
        m = re.search(r"^const part = (.*);$", html, re.M)
        pf.write_text(m.group(1))
        time.sleep(0.2)
    part = json.loads(pf.read_text())
    lp = part["audio"]["local_path"]
    audio_url = (
        lp if lp.startswith("/practice/sprint/assets/") else "/static/listening_jijing/" + lp
    )
    af = OUT / "audio" / (pid + ".mp3")
    if not af.exists():
        af.write_bytes(get("https://studytracker.xin" + audio_url, timeout=180))
        time.sleep(0.2)
    if pid.startswith("ninefen_"):
        source_id = pid.split("_")[1]
        source_sha = part["source_content_sha256"]
    else:
        source_id = mappings[pid]["source_id"]
        source_sha = mappings[pid]["source_content_sha256"]
    ef = OUT / "exams" / f"{source_id}.json"
    if not ef.exists():
        ef.write_bytes(get(f"https://www.9fnnn.com/api/practice/v1/units/{source_id}/exam"))
        time.sleep(0.5)
    index.append(
        {
            "target_id": pid,
            "audio_url": audio_url,
            "source_id": source_id,
            "expected_source_sha256": source_sha,
            "audio_sha256": hashlib.sha256(af.read_bytes()).hexdigest(),
            "audio_bytes": af.stat().st_size,
        }
    )
    print(pid, file=sys.stderr)
(OUT / "index.json").write_text(json.dumps(index, indent=1))
print(len(index))
