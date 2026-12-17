"""Black-box loopback contracts on W0 synthetic rows, including a W2-shaped migration."""

import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch

import roles
from contracts import PAPERS, post, simultaneous


def migration(site, db):
    with site.app.app_context():
        site.db.engine.dispose()
    before = db.execute("SELECT key,attempt_id FROM practice_round ORDER BY key").fetchall()
    assert before
    with db:
        db.execute("ALTER TABLE practice_round DROP COLUMN material_version")
    for _ in range(2):
        with site.app.app_context():
            site.ensure_legacy_schema()
        assert (
            before
            == db.execute("SELECT key,attempt_id FROM practice_round ORDER BY key").fetchall()
        )
        assert db.execute("SELECT count(material_version) FROM practice_round").fetchone() == (0,)
    return {"runs": 2, "retained": len(before), "invented_versions": 0}


def check_trial(site, a, b, t, pw):
    config = site.app.config
    endpoints = [
        "/api/practice/" + p
        for p in ("recent", "library/reading", "library/listening", "saved-words")
    ]
    room, parent, anon = [
        roles.session(site, pw, key)[0] for key in ("classroom", "p", "anonymous")
    ]
    for enabled, ids, expect in (
        (False, "1", False),
        (True, "", False),
        (True, "1,*", False),
        (True, "1, 3,4", True),
        (False, "1", False),
    ):
        with patch.dict(config, PRACTICE_DESK_ENABLED=enabled, PRACTICE_DESK_USER_IDS=ids):
            for client in (a, b, t, room, parent, anon):
                allowed = expect and client is a
                for url in endpoints:
                    r = client.get(url + "?layout=desk&user_id=1")
                    assert r.status_code == (200 if allowed else 403), (url, r.status_code)
                    assert "no-store" in r.cache_control
                for path in (
                    "/practice",
                    "/reading/tests",
                    "/listening/tests",
                    roles.R[4:],
                    roles.L[4:],
                ):
                    r = client.get(path + "?layout=desk&user_id=1")
                    assert (b"js/desk.js" in r.data or b"js/paper.js" in r.data) == allowed, path
                assert b"js/desk.js" not in client.get("/practice?layout=classic").data
            for c in (anon, parent):
                for path in (roles.R, roles.L, roles.SAMPLES["mp3"], roles.SAMPLES["imageControl"]):
                    assert c.get(path, headers={"Range": "bytes=5-15"}).status_code == 403
            for c in (a, b):
                assert c.get(roles.SAMPLES["readingStatic"]).status_code == 403
                with c.get(roles.SAMPLES["mp3"], headers={"Range": "bytes=5-15"}) as response:
                    assert response.status_code == 206 and len(response.data) == 11
                    assert "no-store" in response.cache_control
    return "off, empty, malformed, selected, off; six identities; four private APIs; 200/206 and denial"


def check_case(site, db, clients, links, spec, free):
    kind, material, tid, q, part, total = spec
    a, b, teacher, assistant = clients
    n = 2 if free else 1
    path = f"/api/{kind}/test/{material}"
    target = {} if free else {"task_id": tid, "token": links[tid]["token"]}
    args = {**target, part: n}
    raw_loader = getattr(site, "_load_" + kind + "_test_payload")
    payload, source, safe = raw_loader(material)
    units = payload[part + "s"]
    questions = [q for g in units[n - 1]["groups"] for q in g["questions"]]
    total = len(questions)
    chosen = questions[-1] if kind == "listening" and free else questions[0]
    q = str(chosen["id"])
    right = chosen["answer"].split(" / ")[0]
    ver = a.get(path, query_string=args).json["material_version"]
    assert len(ver) == 64
    rid = f"round_{tid}_{n}"
    body = {
        **target,
        part + "_number": n,
        "round_id": rid,
        "material_version": ver,
        "answers": {q: "wrong-w3"},
        "duration_seconds": 5,
    }

    def get(client=a, code=200, **overrides):
        r = client.get(path + "/submission", query_string={**args, "round_id": rid, **overrides})
        assert r.status_code == code, (r.status_code, code)
        return r.json

    def count():
        return [
            db.execute("SELECT count(*) FROM " + table).fetchone()[0]
            for table in ("practice_round", "practice_submission_attempt", "score_record", "task")
        ]

    def substitute(data):
        def fake(_):
            return deepcopy(data), source, safe

        return patch.object(site, "_load_" + kind + "_test_payload", fake), patch.dict(
            site.app.extensions["practice_loaders"], {kind: fake}
        )

    before = count()
    assert get()["received"] is False
    for defect in ("order", "missing", "duplicate-unit", "duplicate-qid"):
        data = deepcopy(payload)
        rows = data[part + "s"]
        if defect == "order":
            rows[0], rows[1] = rows[1], rows[0]
        elif defect == "missing":
            del rows[0][part]
        elif defect == "duplicate-unit":
            rows[1][part] = rows[0][part]
        else:
            allq = [q for row in rows for g in row["groups"] for q in g["questions"]]
            allq[-1]["id"] = allq[0]["id"]
        p1, p2 = substitute(data)
        with p1, p2:
            assert post(a, path, body, 409)["error"] in (
                "invalid_material_order",
                "ambiguous_question",
            )
        assert before == count()
    assert simultaneous(site, 1, path, [body] * 4) == [(200, False)] + [(200, True)] * 3
    first = get()
    task = first["task"]["id"]
    assert first["received"] and first["scope_number"] == n and first["review"]
    assert first["submission"]["correct_count"] == 0
    assert first["submission"]["total_count"] == total
    assert get(round_id="missing")["received"] is False
    get(owner_key="different", code=403)
    get(teacher, 403)
    if free:
        assert get(b)["received"] is False
        assert get(**{part: 1})["received"] is False
    else:
        get(b, 403)
        get(code=403, token="invalid")
        get(code=409, **{part: 2})
    audit = "/api/practice/history/attempt/" + str(first["attempt_id"])
    assert b.get(audit).status_code == 404
    assert post(a, path, dict(body, answers={}), 409)["error"] == "round_conflict"
    redo = dict(
        body, round_id=rid + "b", redo=True, base_task_id=task, base_attempt=1, answers={q: right}
    )
    altered = deepcopy(payload)
    changed = altered[part + "s"][n - 1]["groups"][0]["questions"][0]
    changed.update(answer="wrong-w3", analysis="W3-private-new-analysis")
    snap = count()
    p1, p2 = substitute(altered)
    with p1, p2:
        assert a.get(path, query_string=args).json["material_version"] != ver
        for r in (
            get(),
            post(a, path, body),
            a.get(audit).json,
            a.get(path + "/submission", query_string=args).json,
        ):
            assert r["attempt_id"] == first["attempt_id"]
            assert (
                r["submission"]["answers"] == body["answers"]
                and r["submission"]["correct_count"] == 0
            )
            assert not r["review"] and r["review_unavailable"] == "material_changed"
            assert "W3-private-new-analysis" not in json.dumps(r)
        assert post(a, path, redo, 409)["error"] == "material_changed"
    assert count() == snap
    with patch.dict(site.app.config, PRACTICE_DESK_ENABLED=False):
        assert a.get(audit).json["review"]
        second = post(a, path, redo)
        assert second["submission"]["correct_count"] == 1, (kind, n)
        assert get()["attempt_id"] == first["attempt_id"]
        assert get(round_id=redo["round_id"])["attempt_id"] == second["attempt_id"]
    third = post(a, path, dict(redo, round_id=rid + "c", base_attempt=2))
    assert third["submission"]["attempt_count"] == 3
    assert post(a, path, body)["attempt_id"] == first["attempt_id"]
    assert get()["submission"] == first["submission"]
    assert get(round_id=redo["round_id"])["submission"]["attempt_count"] == 2
    assert a.get(path + "/submission", query_string=args).json["attempt_id"] == third["attempt_id"]
    staff_path = f"/api/staff/tasks/{task}/attempt-history"
    assert a.get(staff_path).status_code == 403
    if free:
        assert teacher.get(staff_path).status_code == 403
    staff = (assistant if free else teacher).get(staff_path).json
    assert staff["task"]["source"] == ("self" if free else "assigned")
    assert staff["task"]["scope_number"] == n
    trace = staff["attempt_overview"]
    assert trace["attempt_count"] == 3
    assert (
        trace["first_attempt"]["correct_count"] == 0
        and trace["latest_attempt"]["correct_count"] == 1
    )
    marks = [
        [it["correct_count"], it["wrong_count"], it["blank_count"]] for it in trace["attempts"]
    ]
    assert marks == [[0, 1, total - 1], [1, 0, total - 1], [1, 0, total - 1]]
    rows = db.execute(
        """SELECT a.attempt_number,a.scope_number,a.correct_count,a.total_count,
        r.material_version FROM practice_submission_attempt a JOIN practice_round r ON r.attempt_id=a.id
        WHERE a.task_id=? ORDER BY a.attempt_number""",
        (task,),
    ).fetchall()
    assert rows == [(i, n, int(i != 1), total, ver) for i in (1, 2, 3)]
    assert db.execute(
        "SELECT count(*) FROM score_record WHERE assessment_name LIKE ?", (f"%（任务 #{task}）",)
    ).fetchone() == (1,)
    return dict(
        kind=kind,
        scope=staff["task"]["scope_label"],
        source=staff["task"]["source"],
        total=total,
        marks=marks,
        first_wave=4,
        attempts=3,
        scores=1,
        rejected_documents=4,
        version_guard_paths=4,
        late_retry="first receipt",
    )


def check(site, pw, tmp):
    from models import User, db

    a, b, t = [roles.session(site, pw, k)[0] for k in ("a", "b", "t")]
    with site.app.app_context():
        staff = User(username="w3staff", role="assistant", display_name="合成助教")
        staff.set_password(pw)
        db.session.add(staff)
        db.session.commit()
        staff_id = staff.id
    assistant = site.app.test_client()
    with assistant.session_transaction() as auth:
        auth["_user_id"] = str(staff_id)
    _, links = roles.tasks(a)
    with closing(sqlite3.connect(tmp / "w0.sqlite")) as conn:
        upgrade = migration(site, conn)
        old = a.get("/api/practice/history/attempt/1").json
        assert (
            old["submission"]
            and old["review_unavailable"] == "version_unverified"
            and not old["review"]
        )
        policy = check_trial(site, a, b, t, pw)
        rows = [
            check_case(site, conn, (a, b, t, assistant), links, spec, free)
            for spec in PAPERS
            for free in (False, True)
        ]
    return dict(migration=upgrade, policy=policy, checks=rows)
