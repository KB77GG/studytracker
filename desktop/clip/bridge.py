"""Line-oriented pipe for the offline Chromium test. No socket or HTTP listener."""

import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clip_lab import PAGE, RECEIPT, Bench, lab

from models import PracticeSubmissionAttempt

ALLOWED = {
    "content-type",
    "content-range",
    "accept-ranges",
    "content-length",
    "cache-control",
    "x-studytracker-desktop",
    "x-studytracker-audio",
    "content-security-policy",
    "etag",
}


def reply(desk, packet):
    url = packet["url"]
    target = url.partition("?")[0]
    assert target in (
        PAGE,
        RECEIPT,
        PAGE + "/submit",
        "/api/practice/identity",
    ) or target.startswith(PAGE + "/audio/")
    headers = {
        k: v
        for k, v in packet["headers"].items()
        if k in ("range", "x-practice-owner", "x-practice-receipt", "content-type")
    }
    assert packet["method"] == ("POST" if target == PAGE + "/submit" else "GET")
    with desk.client.open(
        url,
        base_url=lab.BASE,
        method=packet["method"],
        headers={**headers, **lab.CLIENT},
        data=packet["body"],
    ) as result:
        assert result.cache_control.private and result.cache_control.no_store
        assert result.headers["X-StudyTracker-Desktop"] == "1"
        return dict(
            status=result.status_code,
            headers={k.lower(): v for k, v in result.headers if k.lower() in ALLOWED},
            body=base64.b64encode(result.data).decode(),
        )


def run():
    with tempfile.TemporaryDirectory(dir=lab.WORK) as directory:
        desk = Bench(Path(directory), long="long" in sys.argv, approved="manual" not in sys.argv)
        for line in sys.stdin:
            item = json.loads(line)
            if item == "count":
                with desk.app.app_context():
                    result = PracticeSubmissionAttempt.query.count()
            else:
                result = reply(desk, item)
            print(json.dumps(result), flush=True)
    assert sys.modules["app"] is None


if __name__ == "__main__":
    run()
