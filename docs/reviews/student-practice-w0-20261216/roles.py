"""Authorization regression cases. Only Flask test clients and this process's synthetic rows."""

import sqlite3
from contextlib import closing
from urllib.parse import parse_qsl, urlsplit

from fixture import LISTEN, NAMES, READ

R = "/api/reading/test/" + READ
L = "/api/listening/test/" + LISTEN
SAMPLES = {
    "readingPage": R[4:],
    "listeningPage": L[4:],
    "readingJson": R,
    "listeningJson": L,
    "readingStatic": f"/static/reading_tests/{READ}.json",
    "listeningStatic": f"/static/listening_tests/{LISTEN}.json",
    "imageControl": "/static/reading_tests/images/ielts10_test3_p3_essay_10_3_3.jpg",
    "mp3": "/static/listening/ielts10_test1_s1.mp3",
    "segmentStatic": "/static/listening/ielts10_test1_s1.json",
    "segmentJson": "/api/listening/ielts10_test1_s1",
}
LABELS = {"合成甲": "A", "合成乙": "B", "合成同名": "D", "合成停用": "off"}
CASES = (
    "a",
    "b",
    "anonymous",
    "nameB",
    "mixed",
    "logout",
    "p",
    "t",
    "classroom",
    "duplicateName",
    "d1",
    "d2",
    "off",
    "revoked",
    "deleted",
    "revokedName",
    "parentName",
)


def session(site, password, case):
    from models import StudentProfile, User, db

    c = site.app.test_client()
    status = {}
    if case in ("nameB", "mixed", "duplicateName", "logout", "revokedName", "parentName"):
        name = "d1" if case == "duplicateName" else "b"
        verify = c.post("/api/listening/verify", json={"name": NAMES[name]})
        status["verify"] = verify.status_code
    if case == "classroom":
        response = c.post("/classroom", data={"passcode": site.app.config["CLASSROOM_PASSCODE"]})
        assert response.status_code == 302
    key = "a" if case in ("mixed", "revoked", "deleted", "logout") else case
    key = {"parentName": "p", "revokedName": "a"}.get(key, key)
    if key in NAMES:
        login = c.post(
            "/login", data=dict(username="w0_" + key, password=password, next="/practices")
        )
        status["loggedIn"] = login.status_code == 302 and login.location == "/practices"
        assert status["loggedIn"] == (case != "off")
    if case in ("mixed", "revokedName", "parentName", "logout"):
        with c.session_transaction() as state:
            assert "practice_student_name" not in state
            state["practice_student_name"] = NAMES["b"]  # legacy mixed cookie
    if case == "logout":
        assert c.get("/logout").status_code == 302
    if case in ("revoked", "deleted", "revokedName"):
        with site.app.app_context():
            user = User.query.filter_by(username="w0_a").one()
            if case in ("revoked", "revokedName"):
                user.is_active = False
            else:
                StudentProfile.query.filter_by(user_id=user.id).one().is_deleted = True
            db.session.commit()
    if key in NAMES:
        with site.app.app_context():
            account = User.query.filter_by(username="w0_" + key).one()
            profile = StudentProfile.query.filter_by(user_id=account.id).first()
            status["profile"] = profile.id if profile else None
    return c, status


def tasks(c):
    response = c.get("/api/practice/tasks")
    rows = [task for group in response.json.get("groups", {}).values() for task in group]
    return response, {
        t["id"]: dict(parse_qsl(urlsplit(t["url"]).query)) for t in rows if t.get("url")
    }


def inventory(c):
    codes = {}
    for key, url in SAMPLES.items():
        with c.get(url) as response:
            codes[key] = response.status_code
            if response.status_code == 200 and key in ("readingJson", "listeningJson", "readingStatic", "listeningStatic"):
                parts = response.json.get("passages") or response.json.get("sections")
                questions = [q for part in parts for g in part["groups"] for q in g["questions"]]
                codes[key] = [
                    response.status_code,
                    len(parts),
                    len(questions),
                    sum(bool(q.get("answer")) for q in questions),
                    sum(bool(q.get("analysis")) for q in questions),
                ]
    return codes


def submit(c, prefix, params):
    import secrets

    body = dict(
        params,
        round_id=secrets.token_hex(12),
        answers={"1268" if prefix == R else "1072": "w0role"},
    )
    query = {k: v for k, v in params.items() if k in ("task_id", "token")}
    if not query:
        query = {"passage" if prefix == R else "section": 1}
    view_data = c.get(prefix + "/submission", query_string=query).get_json(silent=True) or {}
    current = view_data.get("submission")
    if current:
        body.update(
            redo=True, base_task_id=current["task_id"], base_attempt=current["attempt_count"]
        )
    response = c.post(prefix + "/submit", json=body)
    data = response.get_json(silent=True) or {}
    return [response.status_code, data["task"]["id"] if data.get("synced") else None]


def view(c, prefix, params):
    r = c.get(prefix + "/submission", query_string=params)
    data = r.get_json(silent=True) or {}
    sub = data.get("submission") or {}
    return [r.status_code, LABELS.get(sub.get("student_name"), "-") if sub else None]


def run_case(c, status, links, conn):
    identity = c.get("/api/practice/identity").json
    response, rows = tasks(c)
    history = c.get("/api/practice/history")
    status.update(
        student=c.get("/api/practice/me").json["is_student"],
        identity=identity.get("mode") or LABELS.get(identity.get("name")),
        tasks=[response.status_code, LABELS.get(response.json.get("name")), sorted(rows)],
        history=[
            history.status_code,
            LABELS.get(history.json.get("name")),
            [r["url"].split("?")[0].split("/")[-1] for r in history.json.get("records", [])],
        ],
        attempts=[c.get(f"/api/practice/history/attempt/{i}").status_code for i in (1, 2, 3)],
        staff=c.get("/api/staff/tasks/1/attempt-history").status_code,
        resources=inventory(c),
        intensive=[
            c.get("/api/student/listening/task/4", query_string=q).status_code
            for q in ({}, links[4])
        ],
    )
    matrix = {}
    for task, prefix in ((1, R), (2, L), (5, R), (6, L)):
        params = links[task]
        no_link = {k: v for k, v in params.items() if k != "token"}
        matrix[task] = dict(
            idRead=view(c, prefix, no_link),
            linkRead=view(c, prefix, params),
            idWrite=submit(c, prefix, no_link),
            linkWrite=submit(c, prefix, params),
        )
    status["assigned"] = matrix
    status["freeRead"] = [view(c, R, {"passage": 1}), view(c, L, {"section": 1})]
    status["freeWrite"] = [submit(c, R, {"passage_number": 1}), submit(c, L, {"section_number": 1})]
    status["writes"] = [
        row[0]
        for row in conn.execute(
            "SELECT task_id FROM practice_submission_attempt WHERE id>7 ORDER BY id"
        )
    ]
    status["scoreProfiles"] = [
        list(r)
        for r in conn.execute("SELECT id,student_id FROM score_record WHERE id>7 ORDER BY id")
    ]
    reported = [
        pair[1] for check in matrix.values() for pair in (check["idWrite"], check["linkWrite"])
    ]
    reported += [pair[1] for pair in status["freeWrite"]]
    assert status["writes"] == [i for i in reported if i is not None]
    return status


def check(site, password, tmp):
    from models import db

    links = {}
    for key, pair in (("a", (1, 2)), ("b", (5, 6))):
        c, _ = session(site, password, key)
        _, rows = tasks(c)
        links.update(rows)
        for task, prefix in zip(pair, (R, L), strict=True):
            assert submit(c, prefix, links[task]) == [200, task]
    owner, _ = session(site, password, "a")
    blocked = submit(owner, R, links[3])
    assert blocked[0] in (403, 409) and not blocked[1], blocked
    results = {"tomorrow": blocked, "cases": {}}
    with (
        closing(sqlite3.connect(tmp / "w0.sqlite")) as conn,
        closing(sqlite3.connect(":memory:")) as clean,
    ):
        conn.backup(clean)
        for case in CASES:
            with site.app.app_context():
                db.engine.dispose()
            clean.backup(conn)
            client, status = session(site, password, case)
            results["cases"][case] = run_case(client, status, links, conn)
    return results
