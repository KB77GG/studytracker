"""Black-box checks against a disposable application and independent SQL reads."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from fixture import LISTEN, READ
from roles import session, tasks

PAPERS = (
    ("reading", READ, 1, "1268", "passage", 13),
    ("listening", LISTEN, 2, "1072", "section", 10),
)


def migration(site, conn):
    """Recreate the pre-change task DDL in this temporary fixture, retain real synthetic rows."""
    with site.app.app_context():
        site.db.engine.dispose()
    before = conn.execute(
        "SELECT id,student_name,date,plan_item_id FROM task ORDER BY id"
    ).fetchall()
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='task'").fetchone()[0]
    assert "practice_student_id" in sql
    ddl = "\n".join(line for line in sql.splitlines() if "practice_student_id" not in line)
    columns = ",".join(
        r[1] for r in conn.execute("PRAGMA table_info(task)") if r[1] != "practice_student_id"
    )
    with conn:
        conn.execute("DROP TABLE practice_round")
        conn.execute("DROP TABLE classroom_grant")
        conn.execute(ddl.replace("CREATE TABLE task", "CREATE TABLE old_task"))
        conn.execute(f"INSERT INTO old_task ({columns}) SELECT {columns} FROM task")
        conn.execute("DROP TABLE task")
        conn.execute("ALTER TABLE old_task RENAME TO task")
    for _ in range(2):
        with site.app.app_context():
            site.ensure_legacy_schema()
        assert (
            before
            == conn.execute(
                "SELECT id,student_name,date,plan_item_id FROM task ORDER BY id"
            ).fetchall()
        )
        assert conn.execute("SELECT count(practice_student_id) FROM task").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM classroom_grant").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM practice_round").fetchone() == (0,)
    return dict(runs=2, retainedTasks=len(before), guessedBindings=0)


def post(client, url, body, code=200, **kw):
    response = client.post(url + "/submit", json=body, **kw)
    assert response.status_code == code, (
        code,
        response.status_code,
        (response.json or {}).get("error"),
    )
    if code == 200:
        assert response.json["synced"]
    return response.json


def simultaneous(site, student, url, bodies):
    barrier = Barrier(len(bodies))

    def send(body):
        client = site.app.test_client()
        with client.session_transaction() as state:
            state["_user_id"] = str(student)
        barrier.wait(timeout=12)
        response = client.post(url + "/submit", json=body)
        return response.status_code, (response.get_json(silent=True) or {}).get("replayed", False)

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        return sorted(pool.map(send, bodies))


def rounds(site, conn, client, other, student, links):
    out = {}
    for kind, material, tid, q, part, total in PAPERS:
        url = f"/api/{kind}/test/{material}"
        fields = {part + "_number": 1}
        params = dict(task_id=tid, token=links[tid]["token"])
        body = dict(
            **fields, **params, answers={q: "attempt-a"}, round_id="one", duration_seconds=5
        )
        post(other, url, body, 403)
        post(
            other,
            url,
            dict(**fields, owner_key=client.get("/api/practice/identity").json["owner_key"]),
            409,
        )
        post(client, url, dict(body, **{part + "_number": 2}), 409)
        post(client, url, {part + "_number": 99}, 400)
        post(client, url, dict(body, history_attempt=1), 403)
        replies = simultaneous(site, student, url, [body] * 4)
        assert replies == [(200, False)] + [(200, True)] * 3, replies
        first = post(client, url, dict(body, duration_seconds=9))
        assert first["replayed"] and first["submission"]["duration_seconds"] == 5
        free = {k: v for k, v in body.items() if k not in params}
        assert post(client, url, free)["attempt_id"] == first["attempt_id"]
        assert (
            post(client, url, {k: v for k, v in free.items() if k != "round_id"})["attempt_id"]
            == first["attempt_id"]
        )
        assert (
            post(client, url, dict(free, round_id="different-tab"), 409)["error"] == "stale_round"
        )
        assert (
            post(client, url, dict(body, answers={q: "conflict"}), 409)["error"] == "round_conflict"
        )
        assert (
            post(client, url, dict(body, round_id="another-window"), 409)["error"] == "stale_round"
        )
        redo = dict(
            body, round_id="two", base_attempt=1, base_task_id=tid, redo=True, duration_seconds=4
        )
        new = post(client, url, redo)
        assert new["attempt_id"] != first["attempt_id"] and new["submission"]["attempt_count"] == 2
        post(client, url, dict(redo, round_id="late-window"), 409)
        third = dict(
            redo, round_id="three", base_attempt=2, answers={q: "attempt-b"}, duration_seconds=3
        )
        assert post(client, url, third)["submission"]["attempt_count"] == 3
        late = post(client, url, body)
        assert (
            late["attempt_id"] == first["attempt_id"]
            and late["submission"]["answers"] == body["answers"]
        )
        view = client.get(url + "/submission", query_string=params).json["submission"]
        assert view["answers"] == third["answers"] and view["duration_seconds"] == 3
        records = conn.execute(
            """SELECT attempt_number,answers_json,duration_seconds,total_count
          FROM practice_submission_attempt WHERE task_id=? ORDER BY id""",
            (tid,),
        ).fetchall()
        assert [(n, json.loads(a)[q], t, d) for n, a, t, d in records] == [
            (1, "attempt-a", 5, total),
            (2, "attempt-a", 4, total),
            (3, "attempt-b", 3, total),
        ]
        assert conn.execute(
            "SELECT count(*) FROM score_record WHERE assessment_name LIKE ?", (f"%（任务 #{tid}）",)
        ).fetchone() == (1,)
        for record in (first, new):
            history = client.get(f"/api/practice/history/attempt/{record['attempt_id']}")
            assert history.json["submission"]["answers"] == body["answers"]
        out[kind] = dict(
            simultaneousCopies=len(replies),
            replayed=sum(r[1] for r in replies),
            versionConflict=409,
            routeReplay=True,
            attempts=3,
            scoreRows=1,
            durations=[5, 4, 3],
            denominator=total,
            lateReceipt=1,
            latest=3,
        )
    return out


def names(site, conn, left, right):
    out = []
    for key, client in (("d1", left), ("d2", right)):
        uid, profile = conn.execute(
            """SELECT u.id,p.id FROM user u JOIN student_profile p ON p.user_id=u.id
                                      WHERE u.username=?""",
            ("w0_" + key,),
        ).fetchone()
        mine = []
        assert 7 not in tasks(client)[1]
        for kind, material, _, q, part, _ in PAPERS:
            url = f"/api/{kind}/test/{material}"
            assert (
                client.get(url + "/submission", query_string={part: 1}).json["submission"] is None
            )
            body = {part + "_number": 1, "answers": {q: key}, "round_id": "shared-id"}
            if key == "d1":
                results = simultaneous(site, uid, url, [body, dict(body, round_id="independent")])
                assert results == [(200, False), (409, False)], results
            else:
                post(client, url, body)
            sub = client.get(url + "/submission", query_string={part: 1}).json["submission"]
            assert sub["answers"] == body["answers"]
            tid = sub["task_id"]
            assert tid not in [1, 2, 5, 6, 7]
            mine.append(tid)
            assert (
                conn.execute(
                    """SELECT t.practice_student_id,p.student_id,r.student_id
                FROM task t JOIN plan_item i ON i.id=t.plan_item_id JOIN study_plan p ON p.id=i.plan_id
                JOIN score_record r ON r.assessment_name LIKE ? WHERE t.id=?""",
                    (f"%（任务 #{tid}）", tid),
                ).fetchall()
                == [(profile,) * 3]
            )
            with site.app.app_context():
                person = site.db.session.get(site.StudentProfile, profile)
                statuses = getattr(site, f"_{kind}_practice_status_map")(person)
                assert material in statuses
                if key == "d1":
                    other_id = conn.execute(
                        "SELECT id FROM student_profile WHERE user_id=(SELECT id FROM user WHERE username='w0_d2')"
                    ).fetchone()[0]
                    other = site.db.session.get(site.StudentProfile, other_id)
                    assert material not in getattr(site, f"_{kind}_practice_status_map")(other)
        out.append(dict(profile=profile, tasks=mine, matchingScores=2, matchingPlans=2))
    assert not set(out[0]["tasks"]) & set(out[1]["tasks"])
    for i, client in enumerate((left, right)):
        own, other = out[i]["tasks"], out[1 - i]["tasks"]
        assert set(own).issubset(tasks(client)[1])
        assert not set(other) & set(tasks(client)[1])
        for tid in own + other:
            attempt = conn.execute(
                "SELECT id FROM practice_submission_attempt WHERE task_id=?", (tid,)
            ).fetchone()[0]
            assert client.get(f"/api/practice/history/attempt/{attempt}").status_code == (
                200 if tid in own else 404
            )
    # Task 11 now only has a plan; task 7 has no reliable owner.
    assert left.get("/api/practice/history/attempt/3").status_code == 200
    assert right.get("/api/practice/history/attempt/3").status_code == 404
    params = dict(
        task_id=7,
        token=conn.execute("SELECT reading_access_token FROM task WHERE id=7").fetchone()[0],
    )
    for client in (left, right):
        post(client, "/api/reading/test/" + READ, params, 403)
    with conn:
        conn.execute("UPDATE task SET plan_item_id=NULL WHERE id=11")
    for client in (left, right):
        assert client.get("/api/practice/history/attempt/3").status_code == 404
    return out


def native_and_legacy(site, conn, client, other):
    from api.auth_utils import issue_token
    from models import User

    with site.app.app_context():
        student = User.query.filter_by(username="w0_b").one()
        _, jwt = issue_token(student)
    headers = {"Authorization": "Bearer " + jwt}
    native = site.app.test_client()
    links = tasks(other)[1]
    for kind, material, tid, q, _part, _ in PAPERS:
        url = f"/api/{kind}/test/{material}"
        task = tid + 4
        params = dict(task_id=task, token=links[task]["token"])
        body = dict(**params, answers={q: "native"}, duration_seconds=5)
        assert (
            native.get(
                f"/api/miniprogram/student/{kind}/cambridge/{task}",
                query_string=params,
                headers=headers,
            ).status_code
            == 200
        )
        post(native, url, body, headers=headers)
        retry = post(native, url, dict(body, duration_seconds=8), headers=headers)
        assert retry["replayed"] and retry["submission"]["duration_seconds"] == 5
        assert client.get(url + "/submission", query_string=params).status_code == 403
        post(
            native,
            url,
            dict(body, round_id="new-native", redo=True, base_task_id=task, base_attempt=1),
            headers=headers,
        )
    url = "/api/listening/test/" + LISTEN
    payload = dict(section_number=2, answers={}, duration_seconds=5)
    first = post(client, url, payload)
    tomorrow = site.beijing_today() + timedelta(days=1)
    with (
        patch.object(site, "beijing_today", return_value=tomorrow),
        patch("services.practice_rounds.beijing_today", return_value=tomorrow),
    ):
        next_day = post(client, url, payload)
    assert first["task"]["id"] != next_day["task"]["id"]
    assert conn.execute(
        "SELECT count(*) FROM practice_round WHERE attempt_id IS NULL"
    ).fetchone() == (0,)
    return dict(
        nativeDetails=2, legacyRetries=2, explicitRedos=2, independentDays=2, incompleteClaims=0
    )


def reassignment(site, conn, teacher, a, b, left, right):
    import secrets

    from fixture import NAMES

    from models import Task, User

    with site.app.app_context():
        source = User.query.filter_by(username="w0_a").one().student_profile
        target = User.query.filter_by(username="w0_b").one().student_profile
        teacher_id = User.query.filter_by(username="w0_t").one().id
        old = secrets.token_urlsafe(16)
        row = Task(
            student_name=source.full_name,
            date=site.beijing_today().isoformat(),
            category="阅读",
            created_by=teacher_id,
            detail="合成改派",
            reading_test_id=READ,
            reading_passage_number=2,
            reading_access_token=old,
            practice_student_id=source.id,
        )
        site.db.session.add(row)
        site.db.session.flush()
        site._sync_plan_item_from_task(row)
        site.db.session.commit()
        tid, new_id, item = row.id, target.id, row.plan_item_id

    def edit(tid, key, code):
        r = teacher.post(f"/api/tasks/{tid}/edit", json={"student_name": NAMES[key]})
        assert r.status_code == code, (r.status_code, code)
        if code == 409:
            assert r.json["message"]

    edit(1, "b", 409)
    edit(tid, "d1", 409)
    edit(tid, "b", 200)
    data = conn.execute(
        """SELECT t.student_name,t.practice_student_id,p.student_id,t.reading_access_token
                        FROM task t JOIN plan_item i ON t.plan_item_id=i.id JOIN study_plan p ON p.id=i.plan_id
                        WHERE t.id=?""",
        (tid,),
    ).fetchone()
    assert data[:3] == (NAMES["b"], new_id, new_id) and data[3] != old
    url = "/api/reading/test/" + READ
    post(a, url, dict(task_id=tid, token=old), 403)
    post(b, url, dict(task_id=tid, token=old), 403)
    assert a.post("/api/session/start", json={"task_id": tid}).status_code == 403
    assert a.post(f"/api/student/plan-items/{item}/timer/start").status_code == 403
    for student in (left, right):
        assert student.post("/api/session/start", json={"task_id": 7}).status_code == 403
    started = b.post("/api/session/start", json={"task_id": tid})
    assert started.status_code == 200
    sid = started.json["session_id"]
    edit(tid, "a", 409)
    with conn:
        conn.execute("UPDATE task SET practice_student_id=1 WHERE id=?", (tid,))
    assert b.post(f"/api/session/stop/{sid}").status_code == 403
    assert b.post(f"/api/student/plan-items/{item}/timer/start").status_code == 403
    with conn:
        conn.execute("UPDATE task SET practice_student_id=? WHERE id=?", (new_id, tid))
    assert b.post(f"/api/session/stop/{sid}").status_code == 200
    post(b, url, dict(task_id=tid, token=data[3], answers={"1268": "x"}, round_id="moved"))
    assert conn.execute(
        "SELECT student_id FROM score_record WHERE assessment_name LIKE ?", (f"%（任务 #{tid}）",)
    ).fetchall() == [(new_id,)]
    return dict(
        pendingMoved=True,
        planMatches=True,
        scoreMatches=True,
        oldLinkDenied=True,
        rejected=["submitted", "ambiguous", "timer"],
        conflictingTimerDenied=True,
    )


def check(site, password, tmp):
    with closing(sqlite3.connect(tmp / "w0.sqlite")) as conn:
        result = {"migration": migration(site, conn)}
        a, b, left, right = (session(site, password, k)[0] for k in ("a", "b", "d1", "d2"))
        uid = conn.execute("SELECT id FROM user WHERE username='w0_a'").fetchone()[0]
        for page in (
            "/practice",
            "/practices",
            "/student/today",
            "/reading/tests",
            "/listening/tests",
        ):
            response = a.get(page)
            assert response.status_code == 200 and b"js/practice_account.js" in response.data
        result["guardedPages"] = 5
        result["rounds"] = rounds(site, conn, a, b, uid, tasks(a)[1])
        result["namesakes"] = names(site, conn, left, right)
        result["native"] = native_and_legacy(site, conn, a, b)
        result["reassignment"] = reassignment(
            site, conn, session(site, password, "t")[0], a, b, left, right
        )
        assert conn.execute(
            "SELECT count(*) FROM practice_submission_attempt WHERE total_count=0"
        ).fetchone() == (0,)
        assert conn.execute(
            "SELECT count(*) FROM practice_submission_attempt WHERE task_id in (3,4,7)"
        ).fetchone() == (0,)
        return result
