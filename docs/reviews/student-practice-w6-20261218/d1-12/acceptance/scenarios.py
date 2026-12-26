"""Synthetic rows and read-only database checks for each Electron scenario."""

import json
from pathlib import Path


def events(con):
    return [
        (r["section"], r["type"], r["duration_seconds"])
        for r in con.execute(
            "SELECT section,type,duration_seconds FROM exam_integrity_event ORDER BY id"
        )
    ]


def exam_seed(con, case, root):
    con.execute("UPDATE mock_exam SET reading_minutes=5")
    sid = con.execute("SELECT id FROM mock_exam_session").fetchone()["id"]
    return {"exam": sid}


def edited_seed(con, case, root):
    test = con.execute("SELECT reading_test_id FROM mock_exam").fetchone()[0]
    paper = case.tree / "static/reading_tests" / (test + ".json")
    return dict(exam_seed(con, case, root), paper=str(paper))


def edited_check(con, extra):
    row = con.execute(
        "SELECT status,reading_correct,reading_answers_json FROM mock_exam_session"
    ).fetchone()
    print("SESSION", tuple(row))
    assert tuple(row)[:2] == ("submitted", 2)


def exam_check(con, extra):
    state = con.execute(
        "SELECT leave_count,hidden_seconds,is_locked FROM exam_integrity_state"
    ).fetchone()
    print("INTEGRITY", dict(state))
    print("EVENTS", json.dumps(events(con)))


def clock_check(con, extra):
    exam_check(con, extra)
    count, seconds = con.execute(
        "SELECT leave_count,hidden_seconds FROM exam_integrity_state"
    ).fetchone()
    assert count == 2 and 12 <= seconds <= 16, (count, seconds)


SPARE = {"listening": "ielts18_test4", "reading": "ielts10_test2_reading"}


def replaced_seed(con, case, root):
    """Two more papers for the teacher to choose from: the same questions under other names."""
    extra = exam_seed(con, case, root)
    exam = con.execute(
        "SELECT * FROM mock_exam WHERE id=(SELECT exam_id FROM mock_exam_session)"
    ).fetchone()
    for kind, ref in SPARE.items():
        folder = case.tree / f"static/{kind}_tests"
        paper = json.loads((folder / (exam[kind + "_test_id"] + ".json")).read_text())
        (folder / (ref + ".json")).write_text(json.dumps(dict(paper, id=ref)))
    old = {kind: exam[kind + "_test_id"] for kind in SPARE}
    return dict(extra, shared=exam["id"], spare=SPARE, old=old)


def lost_seed(con, case, root):
    extra = replaced_seed(con, case, root)
    paper = json.loads(
        (case.tree / f"static/listening_tests/{SPARE['listening']}.json").read_text()
    )
    return dict(
        extra, recording=str(case.tree / "static/listening" / paper["sections"][0]["audio"])
    )


def lost_check(con, extra):
    rows = con.execute(
        "SELECT status,listening_started_at IS NOT NULL FROM mock_exam_session ORDER BY id"
    ).fetchall()
    print("SITTINGS", json.dumps([tuple(r) for r in rows]))
    assert [tuple(r) for r in rows] == [("replaced", 0), ("in_progress", 1)]


def replaced_check(con, extra):
    rows = con.execute(
        "SELECT id,exam_id,status,current_section,listening_started_at IS NOT NULL started,"
        "listening_submitted_at IS NOT NULL handed FROM mock_exam_session ORDER BY id"
    ).fetchall()
    links = con.execute(
        "SELECT old_session_id,new_session_id,received_at IS NOT NULL,sent_count"
        " FROM mock_exam_replacement ORDER BY id"
    ).fetchall()
    print("SITTINGS", json.dumps([tuple(r) for r in rows]))
    print("LINKS", json.dumps([tuple(r) for r in links]))
    print("EVENTS", json.dumps(events(con)))
    assert [r["status"] for r in rows] == ["replaced", "replaced", "in_progress"]
    assert [tuple(r) for r in links] == [
        (rows[0]["id"], rows[1]["id"], 1, 1),
        (rows[1]["id"], rows[2]["id"], 1, 1),
    ]
    assert [(e[0], e[1]) for e in events(con)].count(("listening", "replaced")) == 2


def stopped_seed(con, case, root):
    extra = exam_seed(con, case, root)
    return dict(extra, shared=con.execute("SELECT exam_id FROM mock_exam_session").fetchone()[0])


def stopped_check(con, extra):
    rows = con.execute(
        "SELECT s.status,s.listening_auto_submitted,s.reading_auto_submitted,e.is_active"
        " FROM mock_exam_session s JOIN mock_exam e ON e.id=s.exam_id"
    ).fetchall()
    print("SITTINGS", json.dumps([tuple(r) for r in rows]))
    assert [tuple(r) for r in rows] == [("submitted", 0, 0, 0)]


PLANS = {
    "stopped": dict(mode="exam", seed=stopped_seed, check=stopped_check, track=6),
    "replaced": dict(
        mode="exam",
        seed=replaced_seed,
        check=replaced_check,
        track=20,
        flags=["MOCK_EXAM_REPLACEMENT_ENABLED=1"],
    ),
    "lost": dict(
        mode="exam",
        seed=lost_seed,
        check=lost_check,
        flags=["MOCK_EXAM_REPLACEMENT_ENABLED=1"],
    ),
    "clock": dict(mode="exam", seed=exam_seed, check=clock_check),
    "close": dict(mode="exam", seed=exam_seed, check=exam_check),
    "edited": dict(mode="exam", seed=edited_seed, check=edited_check),
    "hide": dict(mode="exam", seed=exam_seed, check=exam_check),
    # The student is back about 8 seconds after the start, which must not be the end of a part.
    "pausedexam": dict(
        mode="exam", seed=exam_seed, check=exam_check, then="pausedexamagain", track=6
    ),
}


# --- learning desk -------------------------------------------------------------------------

READING, LISTENING = "ielts11_test1_reading", "ielts17_test1"


def day(offset):
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone(timedelta(hours=8))) + timedelta(days=offset)).date().isoformat()


def papers(case, root):
    """The two existing practice fixtures under ids which the exam pair does not use."""
    import runpy

    for kind, ref, book in (("reading", READING, 11), ("listening", LISTENING, 17)):
        fixture = runpy.run_path(str(root / f"tests/desktop_{kind}_fixture.py"))
        paper = dict(fixture["paper"](), id=ref, book=book, test=1)
        (case.tree / f"static/{kind}_tests" / (ref + ".json")).write_text(json.dumps(paper))
        if kind == "listening":
            (case.tree / "static/listening" / fixture["AUDIO"]).write_bytes(fixture["tone"]())


def add(con, base, **fields):
    row = dict(base, **fields)
    row.pop("id")
    row["assignment_idempotency_key"] = None
    keys = ",".join(row)
    return con.execute(
        f"INSERT INTO task ({keys}) VALUES ({','.join('?' * len(row))})", list(row.values())
    ).lastrowid


def desk_seed(count):
    def seed(con, case, root):
        papers(case, root)
        tasks = case.seed_manifest["pwa1"]["tasks"]["b"]
        source = dict(
            con.execute("SELECT * FROM task WHERE id=?", (tasks["reading"]["id"],)).fetchone()
        )
        con.execute("DELETE FROM task WHERE student_name=?", (source["student_name"],))
        blank = dict(
            source,
            note="",
            status="pending",
            date=day(0),
            reading_access_token=None,
            listening_access_token=None,
            grading_mode="reading_test",
            started_at=None,
        )
        read = dict(
            blank,
            category="雅思-阅读-整套",
            reading_test_id=READING,
            reading_passage_number=2,
            detail="剑雅 11 Test 1 阅读",
        )
        hear = dict(
            blank,
            category="雅思-听力-整套",
            reading_test_id=None,
            reading_passage_number=None,
            grading_mode="listening_test",
            listening_resource_type="cambridge_test",
            listening_exercise_id=LISTENING,
            detail="剑雅 17 Test 1 听力",
            question_ids=json.dumps({"listening_section_number": 2}),
        )
        ids = {
            "twinA": add(con, read, note="先读一遍再作答"),
            "twinB": add(con, read, note="限时完成"),
            "listen": add(con, hear, note="注意同义替换"),
            "listen2": add(con, hear, date=day(-1), homework_role="teacher"),
            "old": add(
                con,
                read,
                date=day(-1),
                homework_role="teacher",
                reading_passage_number=1,
                detail="昨日未完成的阅读",
            ),
            "tomorrow": add(con, read, date=day(1), reading_passage_number=3, detail="明天的阅读"),
            "waiting": add(con, read, status="submitted", detail="等老师看的练习"),
            "unsupported": add(
                con, read, reading_test_id="ielts12_test1_reading", detail="材料缺失的阅读"
            ),
        }
        for i in range(count - len(ids)):
            long = (
                " Weather Stations and the Surrounding Landscape 山间气象站与周边地貌" * 2
                if i % 9 == 0
                else ""
            )
            add(
                con,
                hear if i % 3 == 0 else read,
                date=day(-(i % 6)),
                homework_role="teacher" if i % 2 else None,
                detail=f"第 {i + 1} 份{'听力' if i % 3 == 0 else '阅读'}作业{long}",
                note=f"第 {i % 5 + 1} 周",
            )
        con.execute(
            "DELETE FROM task WHERE id NOT IN (SELECT id FROM task ORDER BY id LIMIT ?) AND student_name=?",
            (10**6 if count >= len(ids) else 0, source["student_name"]),
        )
        if count == 1:
            ids = {"only": add(con, read)}
        elif count:
            old = add(
                con, read, status="done", reading_test_id="ielts12_test1_reading", detail="旧记录"
            )
            con.execute(
                "INSERT INTO practice_submission_attempt (task_id,student_name,kind,test_id,test_title,"
                "scope_number,attempt_number,correct_count,total_count,accuracy,completion_rate,"
                "duration_seconds,answers_json,results_json,wrong_numbers_json,submitted_at,created_at)"
                " VALUES (?,?,'reading','ielts12_test1_reading','旧记录',2,1,1,2,50,100,60,'{}',?,'[4]',?,?)",
                (
                    old,
                    source["student_name"],
                    json.dumps(
                        [dict(q=3, value="x", correct=True), dict(q=4, value="y", correct=False)]
                    ),
                    day(0) + " 01:00:00",
                    day(0) + " 01:00:00",
                ),
            )
        all_ids = [
            r[0]
            for r in con.execute(
                "SELECT id FROM task WHERE student_name=?", (source["student_name"],)
            )
        ]
        return dict(ids, all=all_ids, tree=str(case.tree), db=str(case.data / "app.sqlite"))

    return seed


def desk_check(con, extra):
    rows = con.execute(
        "SELECT task_id,kind,attempt_number,correct_count,total_count "
        "FROM practice_submission_attempt ORDER BY id"
    ).fetchall()
    print("ATTEMPTS", json.dumps([tuple(r) for r in rows]))
    print("ROUNDS", con.execute("SELECT count(*) FROM practice_round").fetchone()[0])


def phone_seed(con, case, root, seed=desk_seed(8)):
    """Before the first change to the database, which the other process could not write to."""
    out = case.data / "phones.json"
    probe = str(Path(__file__).with_name("phones.py"))
    case.run("probe", "--probe", probe, "--out", str(out), timeout=60)
    return dict(seed(con, case, root), **json.loads(out.read_bytes()))


PLANS["baseline"] = dict(mode="exam", seed=desk_seed(30), check=desk_check)
PLANS["baseline100"] = dict(mode="exam", seed=desk_seed(100), check=desk_check)
PLANS["crossed"] = dict(mode="exam", seed=phone_seed, check=desk_check)
PLANS["qr"] = dict(
    mode="exam",
    seed=phone_seed,
    check=desk_check,
    flags=[
        "PRACTICE_QR_LOGIN_ENABLED=1",
        "PRACTICE_DESKTOP_QR_ENABLED=1",
        "PRACTICE_DESKTOP_LATEST_VERSION=9.0.0",
    ],
)
PLANS["twins"] = dict(mode="exam", seed=desk_seed(8), check=desk_check)
for name, count in dict(
    empty=0, single=1, list=30, list100=100, resume=30, reviews=8, withdrawn=8, bound=30, paused=8
).items():
    PLANS[name] = dict(mode="exam", seed=desk_seed(count), check=desk_check)


def insert(con, table, **fields):
    """Fill required columns whose defaults live in the models."""
    for c in con.execute(f"PRAGMA table_info({table})").fetchall():
        if c["notnull"] and not c["pk"] and c["dflt_value"] is None and c["name"] not in fields:
            kind = c["type"].upper()
            fields[c["name"]] = (
                day(0) + " 00:00:00" if "DATE" in kind else "dictation" if "CHAR" in kind else 0
            )
    keys = ",".join(fields)
    return con.execute(
        f"INSERT INTO {table} ({keys}) VALUES ({','.join('?' * len(fields))})",
        list(fields.values()),
    ).lastrowid


def words_seed(con, case, root):
    ids = desk_seed(8)(con, case, root)
    teacher = case.seed_manifest["users"]["teacher"]["id"]
    book = insert(
        con, "dictation_book", title="合成词汇", word_count=2, created_by=teacher, is_active=1
    )
    for i, (word, meaning) in enumerate((("lunar", "月球的"), ("sunny", "晴朗的")), 1):
        insert(con, "dictation_word", book_id=book, sequence=i, word=word, translation=meaning)
    base = dict(con.execute("SELECT * FROM task WHERE id=?", (ids["twinA"],)).fetchone())
    ids["words"] = add(
        con,
        base,
        category="词汇",
        detail="第 1 单元单词",
        note="",
        reading_test_id=None,
        reading_passage_number=None,
        grading_mode="image",
        listening_resource_type="intensive",
        dictation_book_id=book,
        vocabulary_goal="reading",
        dictation_word_start=1,
        dictation_word_end=2,
    )
    return ids


PLANS["words"] = dict(mode="exam", seed=words_seed, check=desk_check)
PLANS["crossedwords"] = dict(
    mode="exam",
    seed=lambda con, case, root: phone_seed(con, case, root, words_seed),
    check=desk_check,
)
