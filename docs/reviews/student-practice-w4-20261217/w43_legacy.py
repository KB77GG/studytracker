"""Internal disposable database check for w43_local.py upgrade. No real login or app config."""

import json
import re
import runpy
import secrets
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import inspect


def exercise(stage, temporary):
    sys.path.insert(0, str(Path.cwd()))
    fixture = runpy.run_path("docs/reviews/student-practice-w4-20261217/qr_e2e.py")
    app = fixture["private_app"](temporary)
    part = fixture["PART"]
    if stage == "seed":
        fixture["seed"](app, secrets.token_urlsafe())
    from models import ListeningTestSubmission, PracticeSubmissionAttempt, Task, User, db

    with app.app_context():
        uid = User.query.filter_by(username="w4_a").one().id
        teacher = User.query.filter_by(username="w4_teacher").one()
        assignment = Task.query.filter_by(created_by=teacher.id, listening_exercise_id=part).one()
        link = dict(task_id=assignment.id, token=assignment.listening_access_token)
        tables = sorted(inspect(db.engine).get_table_names())
        baseline = temporary / "tables.json"
        if stage == "seed":
            baseline.write_text(json.dumps(tables))
        assert tables == json.loads(baseline.read_text())

    page = f"/listening/jijing/{part}"
    api = f"/api{page}"
    client = app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(uid)
        session["_fresh"] = True

    def post(answer, **fields):
        response = client.post(f"{api}/submit", json=dict(answers={"1": answer}, **fields))
        assert response.status_code == 200 and response.json["synced"]
        return response.json

    def read(**fields):
        response = client.get(f"{api}/submission", query_string=fields)
        assert response.status_code == 200
        return response.json["submission"]["answers"]["1"]

    if stage == "seed":
        post("OLD-FREE")
        post("OLD-TASK", **link)
    if stage == "upgrade":
        assert read() == "OLD-FREE"
        records = client.get("/api/practice/history?limit=10").json["records"]
        links = [a["url"] for r in records for a in r["attempts"]]
        assert len(links) == 2 and all("history_summary=" in url for url in links)
        (temporary / "history.json").write_text(json.dumps(links))
        html = client.get(page).text
        key = re.search(r'const jijingDraftScope = "([0-9a-f]{32})";', html)[1]
        saved = post("NEW-FREE", round_id=key)
        replay = post("NEW-FREE", round_id=key)
        assert replay["replayed"] and replay["attempt_id"] == saved["attempt_id"]
        post("OLD-CLIENT")
        refused = client.post(f"{api}/submit", json=dict(answers={"1": "repeat"}, **link))
        assert refused.status_code == 403
    if stage in ("upgrade", "restart"):
        links = json.loads((temporary / "history.json").read_text())
        views = [client.get(url) for url in links]
        for response in views:
            assert response.status_code == 200 and "只读" in response.text
            assert "OLD-CLIENT" not in response.text and 'id="submitBtn"' not in response.text
        for answer in ("OLD-FREE", "OLD-TASK"):
            assert sum(answer in response.text for response in views) == 1
    assert read(**link) == "OLD-TASK"
    with app.app_context():
        count = PracticeSubmissionAttempt.query.count()
        summaries = ListeningTestSubmission.query.all()
        counts = sorted(row.attempt_count for row in summaries)
        assert count == (0 if stage == "seed" else 3)
        assert counts == ([1, 1] if stage == "seed" else [1, 3])
    if stage != "seed":
        assert read() == "OLD-CLIENT"
    print(stage, "PASS", len(tables), "tables, attempts", count, "summary counts", counts)


if __name__ == "__main__":
    work = Path.cwd().parent
    if not work.name.startswith("w43-local-") or Path.cwd().name not in ("archive", "old"):
        raise SystemExit("Use w43_local.py upgrade")
    with ExitStack() as stack:
        for target in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo"):
            stack.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
        exercise(sys.argv[1], work)
