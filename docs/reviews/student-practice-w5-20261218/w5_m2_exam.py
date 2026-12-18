"""Flask-only synthetic two-section IELTS exam in a disposable 5359d306 archive."""

import json
import os
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

REV = "5359d30684f93561e55c3f60358030ee342244c3"


def paper(kind):
    key = "sections" if kind == "listening" else "passages"
    bounds = [0, 10, 20, 30, 40] if kind == "listening" else [0, 13, 26, 40]
    data = {"id": "m2_isolated_" + kind, "title": "M2 synthetic " + kind, key: []}
    for index, (start, end) in enumerate(zip(bounds, bounds[1:], strict=False), 1):
        questions = [
            dict(id=str(i), number=i, question="Synthetic item", answer="island")
            for i in range(start + 1, end + 1)
        ]
        group = dict(type="1", question_title="One word", questions=questions)
        data[key].append(dict(number=index, title="Synthetic", groups=[group]))
    folder = Path("static") / (kind + "_tests")
    folder.mkdir(exist_ok=True)
    with (folder / (data["id"] + ".json")).open("x") as output:
        json.dump(data, output)
    return data["id"]


def run(app, password, ids, auto):
    from models import MockExam, MockExamReview, MockExamSession, db

    pin = secrets.token_hex(3).upper()
    with app.app_context():
        app.config.update(PRACTICE_DESK_USER_IDS=str(ids["a"]), PRACTICE_INSTALL_ENABLED=True)
        exam = MockExam(
            name="M2 simulated",
            listening_test_id="m2_isolated_listening",
            reading_test_id="m2_isolated_reading",
            pincode=pin,
        )
        db.session.add(exam)
        db.session.commit()
        examid = exam.id

    def signed_in():
        c = app.test_client()
        assert (
            c.post(
                "/login", data=dict(username="w4_a", password=password, next="/practice/app/")
            ).status_code
            == 302
        )
        assert c.get("/practice/app/").status_code == 200
        return c

    def summary(client):
        return next(
            item
            for item in client.get("/api/practice/mock-exams").get_json()["sessions"]
            if item["exam_id"] == examid
        )

    c = signed_in()
    info = dict(name="合成学生甲", pincode=pin)
    url = c.post(f"/api/exam/{examid}/start", json=info).get_json()["session_url"].split("?")[0]
    assert summary(c)["continue_url"] == url
    assert "cardPretest" in c.get(url).text
    api = "/api" + url
    for kind, n, score, seconds in (("listening", 30, 7.0, 1640), ("reading", 35, 8.0, 3600)):
        if kind == "listening":
            assert c.get(url + "/listening").status_code == 200
            clock = c.post(
                api + "/start-listening", json={"audio_duration_seconds": 1519.2}
            ).get_json()
            assert clock == c.post(api + "/start-listening", json={}).get_json()
        assert c.get(url + "/" + kind).status_code == 200
        draft = api + "/draft/" + kind
        before = c.get(draft).get_json()
        assert (
            datetime.fromisoformat(before["deadline_at"].rstrip("Z"))
            - datetime.fromisoformat(before["started_at"].rstrip("Z"))
        ).total_seconds() == seconds
        answers = {str(i): "island" if i <= n else "wrong" for i in range(1, 41)}
        assert c.put(draft, json={"answers": answers}).get_json()["ok"]
        c = signed_in()
        assert summary(c)["continue_url"] == url
        assert c.get(url + "/" + kind).status_code == 200
        recovered = c.get(draft).get_json()
        assert recovered["answers"] == answers
        assert all(recovered[k] == before[k] for k in ("started_at", "deadline_at"))
        if kind == "listening":
            done = c.post(api + "/complete-listening-audio", json={}).get_json()
            until = datetime.fromisoformat(done["deadline_at"].rstrip("Z"))
            assert 110 < (until - datetime.utcnow()).total_seconds() <= 120
            assert c.post(api + "/complete-listening-audio", json={}).get_json() == done
        if auto:
            with app.app_context():
                row = MockExamSession.query.filter_by(exam_id=examid).one()
                setattr(row, kind + "_deadline_at", datetime.utcnow() - timedelta(seconds=1))
                db.session.commit()
            assert c.get(url + "/" + kind).status_code == 302
        else:
            res = c.post(api + "/submit-" + kind, json={"answers": answers}).get_json()
            assert res["ok"] and not res["auto_submitted"]
            assert res["result"]["correct"] == n
        assert c.post(api + "/submit-" + kind, json={"answers": answers}).get_json()[
            "already_submitted"
        ]
        with app.app_context():
            row = MockExamSession.query.filter_by(exam_id=examid).one()
            assert getattr(row, kind + "_auto_submitted") == auto
            assert getattr(row, kind + "_correct") == n and getattr(row, kind + "_total") == 40
            assert getattr(row, kind + "_ielts_score") == score
            assert json.loads(getattr(row, kind + "_answers_json")) == answers
        print("checked", "expiry" if auto else "manual", kind, seconds, n, score)
    page = c.get(url, follow_redirects=True)
    assert (
        page.status_code == 200
        and "30/40" in page.text
        and "35/40" in page.text
        and "7.5" in page.text
    )
    result = summary(c)
    assert (
        "continue_url" not in result
        and result["objective_band"] == 7.5
        and result["status"] == "submitted"
    )
    assert c.get(result["detail_url"]).status_code == 200
    for link in ("/review", "/review/listening", "/review/reading"):
        assert c.get(url + link).status_code == 200
    with app.app_context():
        row = MockExamSession.query.filter_by(exam_id=examid).one()
        assert MockExamReview.query.filter_by(session_id=row.id).count() == 1
    print("PASS result, one session and one draft review, per-section review HTTP 200")


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "tree"
        root.mkdir()
        with subprocess.Popen(["git", "archive", REV], stdout=subprocess.PIPE) as git:
            subprocess.run(["tar", "-xf", "-", "-C", str(root)], stdin=git.stdout, check=True)
            assert git.wait() == 0
        assert not (root / ".env").exists() and not (root / "app.db").exists()
        os.chdir(root)
        sys.path.insert(0, str(root))
        fixture = runpy.run_path("docs/reviews/student-practice-w4-20261217/qr_e2e.py")
        with patch.object(
            socket.socket, "connect", fixture["loopback_only"](socket.socket.connect)
        ):
            app = fixture["private_app"](d)
            password = secrets.token_urlsafe(16)
            ids = fixture["seed"](app, password)["ids"]
            paper("listening")
            paper("reading")
            for auto in (False, True):
                run(app, password, ids, auto)


if __name__ == "__main__":
    main()
