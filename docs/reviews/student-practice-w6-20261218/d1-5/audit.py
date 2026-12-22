"""Read the stopped private server's SQLite database. No IDs in output."""

import json


def audit(conn, report, task, user):
    student = user["id"]
    linked = task if report["online"] else None
    rows = conn.execute(
        "SELECT f.task_id,f.student_id,f.status,t.status,t.practice_student_id,t.accuracy,t.completion_rate,"
        "t.actual_seconds,s.result_json,s.queue_token=f.queue_token,t.listening_resource_type "
        "FROM vocabulary_learning_flow f JOIN task t ON t.id=f.task_id JOIN vocabulary_task_settlement s "
        "ON s.task_id=t.id AND s.student_id=f.student_id"
    ).fetchall()
    assert len(rows) == 1
    row = rows[0]
    assert row[:7] == (task, student, "completed", "done", user["profile"], 50, 100)
    assert row[7] >= 0 and row[9:] == (1, "intensive")
    score = json.loads(row[8])
    assert score["server_scored"] and [
        score[k] for k in ("correct_count", "total_count", "retry_count")
    ] == [1, 2, 1]
    assert conn.execute(
        "SELECT count(*),sum(first_is_correct),sum(correction_is_correct),sum(retry_is_correct) "
        "FROM vocabulary_learning_question WHERE student_id=? AND task_id=? AND score_eligible=1",
        (student, task),
    ).fetchone() == (2, 1, 1, 1)
    rows = conn.execute(
        "SELECT s.student_id,s.status,s.origin_task_id,i.first_is_correct,i.correction_is_correct,"
        "s.duration_seconds,r.result_json FROM vocabulary_review_session s JOIN vocabulary_review_item i "
        "ON s.id=i.session_id JOIN vocabulary_review_settlement r ON r.session_id=s.id AND r.student_id=s.student_id"
    ).fetchall()
    assert len(rows) == 1 and rows[0][:5] == (student, "settled", linked, 0, 1)
    assert rows[0][5] >= 0
    result = json.loads(rows[0][6])
    assert [result[k] for k in ("correct_count", "total_count")] == [0, 1]
    for table, count in {
        "learning_flow": 1,
        "task_settlement": 1,
        "review_settlement": 1,
        "review_session": 1,
        "review_item": 1,
        "review_attempt": 2,
    }.items():
        assert conn.execute(f"SELECT count(*) FROM vocabulary_{table}").fetchone() == (count,)
    report["words"] = dict(
        first=2,
        correct=1,
        accuracy=50,
        corrections=1,
        retries=1,
        settlements=1,
        defaultTaskFields=True,
    )
    report["review"] = dict(
        origin="task" if linked else "desk",
        first=1,
        correct=0,
        corrections=1,
        settlements=1,
        sessions=1,
    )
