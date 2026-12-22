"""Seed one overdue sense, outside the two assigned words. Isolated child only."""

from datetime import timedelta
from pathlib import Path


def run(app, manifest):
    from models import DictationWord, Task, User, db
    from services.vocabulary_autonomous_review import review_summary, utc_naive
    from services.vocabulary_mastery import ensure_mastery, ensure_word_sense

    with app.app_context():
        path = Path(db.engine.url.database)
        assert path.name == "app.sqlite" and "w6-d0-env-" in str(path)
        account = manifest["pwa1"]["users"]["b"]
        student = db.session.get(User, account["id"])
        task = db.session.get(Task, manifest["pwa1"]["tasks"]["b"]["vocabulary"]["id"])
        assert task.student_name == account["name"] and task.listening_resource_type == "intensive"
        task.dictation_word_end = 2
        task.practice_student_id = account["profile"]
        word = DictationWord.query.filter_by(book_id=task.dictation_book_id, sequence=4).one()
        mastery = ensure_mastery(student, word, ensure_word_sense(word))
        mastery.meaning_recall_stage = 0
        mastery.meaning_recall_last_answered_at = utc_naive() - timedelta(days=3)
        mastery.meaning_recall_next_due_at = utc_naive() - timedelta(days=2)
        db.session.commit()
        return {"due": review_summary(student)["review_due_count"]}
