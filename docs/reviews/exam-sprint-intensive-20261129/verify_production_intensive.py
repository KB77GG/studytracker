#!/usr/bin/env python3
"""Read-only public check of the sprint listening list, jijing pages and media.

GET/Range requests only: no login, no POST, no student data. Reports deployed
static JS SHAs, ordinary vs intensive counts, each page's intensive status and
document version prefix (vs expected-documents.json), and audio reachability.

  python3 verify_production_intensive.py --base https://studytracker.xin --output prod.json
"""

import argparse
import hashlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HEADERS = {"User-Agent": "Mozilla/5.0 (verification)", "Accept": "*/*"}


def get(url, *, range_=None, timeout=60):
    headers = dict(HEADERS)
    if range_:
        headers["Range"] = range_
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://studytracker.xin")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected", type=Path, default=HERE / "expected-documents.json")
    args = parser.parse_args(argv)
    expected = json.loads(args.expected.read_text())
    report = {"static": {}, "pages": []}
    for name in (
        "js/listening_intensive.js",
        "js/listening_clip_player.js",
        "css/listening_intensive.css",
    ):
        status, body = get(f"{args.base}/static/{name}")
        local = hashlib.sha256((REPO / "static" / name).read_bytes()).hexdigest()
        report["static"][name] = {
            "status": status,
            "matches_repo": hashlib.sha256(body).hexdigest() == local,
        }
    _status, html = get(f"{args.base}/practice/sprint/listening")
    text = html.decode("utf-8")
    report["list_counts"] = re.search(r"\d+ / \d+ 篇可练习[^<]*", text).group(0)
    practice = re.findall(
        r'href="(/listening/jijing/[^"?]+)" data-practice-entry aria-label="开始练习', text
    )
    report["list_intensive_links"] = len(re.findall(r"data-intensive-entry", text))
    for url in practice:
        target = url.rsplit("/", 1)[1]
        _s, page = get(args.base + url)
        page = page.decode("utf-8")
        found = re.search(r"^const intensiveData = (.*);$", page, re.M)
        data = json.loads(found.group(1)) if found else {"status": "not_deployed"}
        part = json.loads(re.search(r"^const part = (.*);$", page, re.M).group(1))
        local = part["audio"]["local_path"]
        audio = local if local.startswith("/practice/") else "/static/listening_jijing/" + local
        audio_status, chunk = get(args.base + audio, range_="bytes=0-1023")
        want = expected.get(target, {}).get("document_sha256", "")
        report["pages"].append(
            {
                "target_id": target,
                "intensive_status": data.get("status"),
                "reason": data.get("reason"),
                "version_matches_expected": (
                    data.get("version") == want[:16] if data.get("status") == "ready" else None
                ),
                "uses_new_script": "js/listening_intensive.js" in page,
                "audio_status": audio_status,
                "audio_bytes": len(chunk),
            }
        )
    pages = report["pages"]
    report["summary"] = {
        "pages": len(pages),
        "new_script_on_all_pages": all(p["uses_new_script"] for p in pages),
        "ready": sum(p["intensive_status"] == "ready" for p in pages),
        "unavailable": sum(p["intensive_status"] == "unavailable" for p in pages),
        "ready_versions_match_expected": sum(bool(p["version_matches_expected"]) for p in pages),
        "audio_ok": sum(p["audio_status"] in (200, 206) and p["audio_bytes"] > 0 for p in pages),
        "static_assets_match_repo": all(v["matches_repo"] for v in report["static"].values()),
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(
        json.dumps(
            {
                **report["summary"],
                "list": report["list_counts"],
                "list_intensive_links": report["list_intensive_links"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
