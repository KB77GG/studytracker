"""Full-app tests using the isolated W2 fixture. Do not log passwords, grants, URLs or papers."""

import secrets
from datetime import datetime, timedelta
from unittest.mock import patch

import fixture
import roles


def expect(response, code=200):
    assert response.status_code == code, (
        response.status_code,
        code,
        (response.json or {}).get("error") if response.is_json else response.mimetype,
    )
    return response


def clean(node):
    from services.ielts_exam_payload import _FORBIDDEN_KEYS

    if isinstance(node, dict):
        assert not _FORBIDDEN_KEYS.intersection(node)
        for value in node.values():
            clean(value)
    if isinstance(node, list):
        for value in node:
            clean(value)


def media(c, url):
    with c.get(url) as r:
        expect(r)
        assert r.headers["Accept-Ranges"] == "bytes" and "no-store" in r.cache_control
    with c.get(url, headers={"Range": "bytes=100-299"}) as r:
        expect(r, 206)
        assert r.headers["Content-Range"].startswith("bytes 100-299/") and len(r.data) == 200


def native(site, links):
    from api.auth_utils import issue_token
    from models import User

    with site.app.app_context():
        user = User.query.filter_by(username="w0_a").one()
        _, token = issue_token(user)
    client = site.app.test_client()
    headers = {"Authorization": "Bearer " + token}
    for i, url in (
        (1, "/api/miniprogram/student/reading/cambridge/1"),
        (2, "/api/miniprogram/student/listening/cambridge/2"),
        (4, "/api/student/listening/task/4"),
    ):
        params = {"token": links[i]["token"], "render": "rich_v2"}
        expect(client.get(url, query_string=params), 403)
        expect(
            client.get(url, headers={"Authorization": "Bearer invalid"}, query_string=params), 401
        )
        data = expect(client.get(url, headers=headers, query_string=params)).json
        if i != 4:
            clean(data["test"])
            assert len(data["test"]["passages" if i == 1 else "sections"]) == 1
        if i == 1:
            continue
        track = (data["exercise"] if i == 4 else data["test"]["sections"][0])["audio"]
        assert "?play=" in track
        path = "/static/listening/" + track
        media(client, path)
        expect(client.get(roles.SAMPLES["imageControl"] + "?" + track.split("?")[1]), 403)
        with patch("services.practice_materials.MEDIA_LIFETIME", -1):
            expect(client.get(path), 403)
        expect(client.get(url, headers=headers, query_string=params))
    with site.app.app_context():
        issue_token(User.query.filter_by(username="w0_a").one())
    expect(client.get(path), 403)


def exams(site):
    from models import MockExam, MockExamSession, db

    c = site.app.test_client()
    token = secrets.token_hex(12)
    with site.app.app_context():
        exam = MockExam(
            name="合成三科",
            listening_test_id=fixture.LISTEN,
            reading_test_id="ielts10_test3_reading",
            writing_test_id="ielts10_test1_writing",
            pincode=secrets.token_hex(4),
        )
        db.session.add(exam)
        db.session.flush()
        run = MockExamSession(exam_id=exam.id, student_name="合成模考", access_token=token)
        db.session.add(run)
        db.session.commit()
        sid = run.id
        base = f"/exam/{exam.id}/session/{token}/"
    audio = roles.SAMPLES["mp3"]
    picture = roles.SAMPLES["imageControl"]
    writing = "/static/writing_tests/images/ielts10_test1_writing_task1_C10-T1-T1.png"
    expect(c.get(audio), 403)
    expect(c.get(base + "listening"))
    media(c, audio)
    expect(c.get(picture), 403)
    for subject, previous, file in (
        ("reading", "listening", picture),
        ("writing", "reading", writing),
    ):
        with site.app.app_context():
            setattr(
                db.session.get(MockExamSession, sid), previous + "_submitted_at", datetime.utcnow()
            )
            db.session.commit()
        expect(c.get(file), 403)
        expect(c.get(base + subject))
        with c.get(file) as r:
            assert expect(r).mimetype.startswith("image/")
    with c.get(picture) as r:
        expect(r)
    media(c, audio)
    expect(c.get(roles.R), 403)
    other = site.app.test_client()
    expect(other.get(base + "result"))
    with other.get(writing) as r:
        expect(r)
    expect(other.get(audio), 403)
    with site.app.app_context():
        run = db.session.get(MockExamSession, sid)
        run.status = "submitted"
        run.writing_submitted_at = datetime.utcnow()
        run.current_section = "finished"
        db.session.commit()
    review = site.app.test_client()
    expect(review.get(base + "review"))
    expect(review.get(base + "review/reading"))
    expect(review.get(base + "review/listening"))
    for url in [picture, writing, audio]:
        with review.get(url) as r:
            expect(r)
    with site.app.app_context():
        db.session.get(MockExamSession, sid).access_token = secrets.token_hex(12)
        db.session.commit()
    expect(c.get(audio), 403)


def specialty(site, a, b, teacher):
    from models import Task, db

    selection = dict(
        student_names=[fixture.NAMES["a"]],
        subject="reading",
        standard_type="judgment",
        scope="all",
        count=1,
        pace="training",
        planned_minutes=12,
        due_date=site.beijing_today().isoformat(),
    )
    preview = expect(teacher.post("/api/question-type-practice/preview", json=selection)).json
    selection["group_ids"] = [row["question_group_id"] for row in preview["groups"]]
    tid = expect(teacher.post("/api/question-type-practice/assign", json=selection)).json["tasks"][
        0
    ]["id"]
    result = f"/tasks/question-types/{tid}/result"
    base = f"/api/question-type-practice/task/{tid}/"
    with site.app.app_context():
        params = {"token": db.session.get(Task, tid).reading_access_token}
    expect(teacher.get(result))
    expect(b.get(f"/practice/question-types/task/{tid}", query_string=params), 403)
    page = expect(a.get(f"/practice/question-types/task/{tid}", query_string=params))
    assert b'"analysis":' not in page.data
    payload = {"answers": {"1": "FALSE"}, "duration_seconds": 42}
    expect(a.put(base + "draft", query_string=params, json=payload))
    expect(teacher.get(result))
    expect(a.post(base + "submit", query_string=params, json=payload))
    expect(teacher.get(result))
    expect(b.post(base + "repush", json={}), 403)
    again = expect(
        teacher.post(
            base + "repush",
            json={"mode": "wrong", "due_date": selection["due_date"], "planned_minutes": 10},
        )
    )
    assert len(again.json["tasks"]) == 1


def grading(site, a, teacher, links, answers):
    from models import PracticeSubmissionAttempt, ScoreRecord, Task, db

    for n, blank in ((0, 13), (1, 12), (13, 0)):
        body = dict(
            task_id=1,
            token=links[1]["token"],
            passage_number=1,
            answers=dict(list(answers.items())[:n]),
            duration_seconds=40,
            round_id=secrets.token_hex(10),
        )
        if n:
            body.update(redo=True, base_task_id=1, base_attempt=1 if n == 1 else 2)
        data = expect(a.post(roles.R + "/submit", json=body)).json
        result = data["result"]
        # Unanswered questions stay in wrong_numbers for released clients, marked as blank.
        assert (
            data["synced"]
            and result["correct"] == n
            and result["wrong_numbers"] == result["blank_numbers"]
            and bool(result["blank_numbers"]) == bool(blank)
        )
        assert len(data["review"]["passages"]) == 1
        report = expect(teacher.get("/api/staff/tasks/1/attempt-history")).json["attempt_overview"][
            "attempts"
        ][-1]
        assert (report["wrong_count"], report["blank_count"], report["correct_count"]) == (
            0,
            blank,
            n,
        )
        assert not report["wrong_details"] and len(report["blank_details"]) == blank
    with site.app.app_context():
        assert PracticeSubmissionAttempt.query.filter_by(task_id=1).count() == 3
        score = ScoreRecord.query.filter(ScoreRecord.assessment_name.endswith("（任务 #1）")).one()
        assert score.component_scores["raw_score"] == 13
        assert db.session.get(Task, 1).reading_test_submission.correct_count == 13


def check(site, password, answers):
    from models import ClassroomGrant, PracticeSubmissionAttempt, db

    def client(role):
        return roles.session(site, password, role)[0]

    student, other, teacher = client("a"), client("b"), client("t")
    room = client("classroom")
    anon = client("anonymous")
    old = client("nameB")
    old.set_cookie("classroom_unlocked", "1")
    with old.session_transaction() as session:
        session["classroom_unlocked"] = True
    paths = [
        *roles.SAMPLES.values(),
        "/reading/tests",
        "/listening/tests",
        "/practices",
        "/listening",
        "/reading/jijing",
        "/listening/jijing",
        "/practice/sprint/listening",
        "/practice/sprint/reading",
        "/practice/sprint/assets/none.png",
        "/api/practice/library/reading",
        "/api/practice/recent",
        "/listening/jijing/jijing_10_test_22_part_1_1663",
        "/reading/jijing/reading_jijing_10_test_78",
        "/practice/question-types",
        "/writing/",
        "/api/reading-study/catalog",
        "/static/writing_tests/catalog.json",
    ]
    for denied in (anon, old, client("parentName"), client("logout"), client("off")):
        for url in paths:
            r = expect(denied.get(url), 403)
            if url.startswith(("/api/", "/static/")):
                assert r.is_json
            elif "/assets/" not in url:
                assert r.mimetype == "text/html" and b"/classroom" in r.data and b"/login" in r.data
        expect(denied.get("/api/practice/tasks"), 401)
        expect(denied.get("/api/practice/saved-words"), 403)
        expect(denied.get("/api/student/practices/today"), 401)
        expect(denied.get("/api/practice/mock-exams"), 401)
    for c in (student, room, teacher):
        for k in ("readingStatic", "listeningStatic", "segmentStatic"):
            expect(c.get(roles.SAMPLES[k]), 403)
        for path in (
            "/reading/tests",
            "/listening/tests",
            "/reading/jijing",
            "/listening/jijing",
            "/practice/sprint/listening",
            "/practice/sprint/reading",
            "/writing/",
            "/api/reading-study/catalog",
            roles.SAMPLES["segmentJson"],
            roles.SAMPLES["imageControl"],
        ):
            with c.get(path) as r:
                expect(r)
                assert "no-store" in r.cache_control
        media(c, roles.SAMPLES["mp3"])
    for c in (teacher, room):
        expect(c.get("/api/practice/history"), 401)
        assert not expect(c.get("/api/practice/tasks")).json["verified"]
        assert expect(c.get(roles.R)).json["passages"][0]["groups"][0]["questions"][0]["answer"]
    assert b'href="/logout" data-practice-module-exit' in room.get("/reading/tests").data
    with patch.dict(site.app.config, PRACTICE_DESK_ENABLED=False):
        assert b"practice_workspace.js" in expect(student.get("/reading/tests")).data
        expect(anon.get("/reading/tests"), 403)
        clean(expect(student.get(roles.L)).json)
        expect(anon.get(roles.SAMPLES["mp3"]), 403)
    with room.session_transaction() as session:
        grant = session["practice_room"]
    expect(room.get("/logout"), 302)
    with room.session_transaction() as session:
        session["practice_room"] = grant
    expect(room.get(roles.L), 403)
    expired = client("classroom")
    with site.app.app_context():
        ClassroomGrant.query.update({"expires": 0})
        db.session.commit()
    expect(expired.get(roles.R), 403)
    assert expect(expired.get("/api/practice/identity")).json.get("mode") is None
    print(
        "匿名、家长、残留姓名/课堂标记、退出、停用、有效课堂/过期/回放、教师和学生，保护路径",
        len(paths),
    )
    _, links = roles.tasks(student)
    for i, url, key, scope in (
        (1, roles.R, "passages", "passage"),
        (2, roles.L, "sections", "section"),
    ):
        for params in (links[i], {scope: 1}):
            data = expect(student.get(url, query_string=params)).json
            clean(data)
            assert len(data[key]) == 1
            html = expect(student.get(url[4:], query_string=params))
            assert b'"answer":' not in html.data and b'"analysis":' not in html.data
        expect(other.get(url, query_string=links[i]), 403)
        expect(other.get(url[4:], query_string=links[i]), 403)
        expect(student.get(url, query_string={**links[i], scope: 2}), 409)
        expect(student.get(url, query_string={scope: 0}), 400)
    attempt = "/api/practice/history/attempt/1"
    assert expect(student.get(attempt)).json["review"]
    expect(other.get(attempt), 404)
    with site.app.app_context():
        db.session.get(PracticeSubmissionAttempt, 1).submitted_at = datetime.utcnow() - timedelta(
            days=50
        )
        db.session.commit()
    expect(student.get(attempt))
    with patch.dict(site.app.config, PRACTICE_REVIEW_DAYS=30):
        expect(student.get(attempt), 404)
    print("分篇分节、交卷前裁剪、任务归属与历史默认及配置期限通过")
    native(site, links)
    print("微信阅读、普通听力与精听、独立取流、200/206、错文件和签名失效通过")
    exams(site)
    print("模考听力、阅读图、写作图、结果页取图与会话撤销通过")
    specialty(site, student, other, teacher)
    print("教师题型专项分配、草稿、交卷、看结果与重推通过")
    grading(site, student, teacher, links, answers)
    print("全空、少答全对、全对三个轮次和教师明细、成绩核对通过")
