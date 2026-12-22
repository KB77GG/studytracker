"""Read the stopped private server's SQLite database. No IDs in output."""

import json


def audit(conn, report, task, user):
    student = user["id"]
    correct, total, accuracy = (2, 3, 66.7) if report["sound"] else (1, 2, 50)
    correction_count = int(not report["sound"] or not report["online"])
    linked = task if report["online"] else None
    rows = conn.execute(
        "SELECT f.task_id,f.student_id,f.status,t.status,t.practice_student_id,t.accuracy,t.completion_rate,"
        "t.actual_seconds,s.result_json,s.queue_token=f.queue_token,t.listening_resource_type "
        "FROM vocabulary_learning_flow f JOIN task t ON t.id=f.task_id JOIN vocabulary_task_settlement s "
        "ON s.task_id=t.id AND s.student_id=f.student_id"
    ).fetchall()
    assert len(rows) == 1
    row = rows[0]
    assert row[:7] == (task, student, "completed", "done", user["profile"], accuracy, 100)
    assert row[7] >= 0 and row[9:] == (1, "intensive")
    score = json.loads(row[8])
    assert score["server_scored"] and [
        score[k] for k in ("correct_count", "total_count", "retry_count")
    ] == [correct, total, 1]
    assert conn.execute(
        "SELECT count(*),sum(first_is_correct),coalesce(sum(correction_is_correct),0),sum(retry_is_correct) "
        "FROM vocabulary_learning_question WHERE student_id=? AND task_id=? AND score_eligible=1",
        (student, task),
    ).fetchone() == (total, correct, correction_count, 1)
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
    if report["sound"]:
        assert score["vocabulary_goal"] == "listening" and score["accuracy"] == accuracy
        questions = conn.execute(
            "SELECT question_snapshot_json,answer_payload_json,first_answer,first_is_correct,correction_answer,retry_answer "
            "FROM vocabulary_learning_question WHERE task_id=? AND student_id=?",
            (task, student),
        ).fetchall()
        assert len(questions) == 3
        attempts = {}
        for snapshot, private, answer, ok, fixed, retry in questions:
            frozen = json.loads(private)
            mode = json.loads(snapshot)["mode"]
            attempts[(mode, frozen["answer"])] = answer, ok, fixed, retry
        assert attempts[("audio_to_en", "£12.50")] == ("£12.50", 1, None, None)
        spell = attempts[("audio_to_en", "abandon")]
        choice = attempts[("audio_to_zh", "放弃")]
        if report["online"]:
            assert spell == ("abandn", 0, None, "abandon") and choice == ("放弃", 1, None, None)
        else:
            assert spell == ("abandon", 1, None, None)
            assert choice[0] and choice[0] != "放弃" and choice[1:] == (0, "放弃", "放弃")
        due = conn.execute(
            "SELECT question_snapshot_json,answer_payload_json,first_answer,correction_answer FROM vocabulary_review_item"
        ).fetchone()
        assert json.loads(due[0])["mode"] == "audio_to_en"
        assert json.loads(due[1])["answer"] == "derive" and due[2:] == ("derivee", "derive")
        assert conn.execute(
            "SELECT count(*),count(distinct attempt_id) FROM dictation_record WHERE task_id=? AND student_id=?",
            (task, student),
        ).fetchone() == (4, 4)
        report["verified"] = [
            "spelling error and retry"
            if report["online"]
            else "meaning error, correction and retry",
            "correct currency",
            "overdue wrong and corrected",
            "unique attempts",
        ]
    report["words"] = dict(
        first=total,
        correct=correct,
        accuracy=accuracy,
        corrections=correction_count,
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
