"""Disposable full-app vocabulary web journey and loopback browser fixture."""

import argparse
import json
import re
from datetime import datetime, timezone
from unittest.mock import patch

from models import (
    DictationBook,
    DictationRecord,
    DictationWord,
    ScoreRecord,
    Task,
    User,
    VocabularyLearningQuestion,
    VocabularyTaskReview,
    VocabularyTaskSettlement,
    db,
)
from services.vocabulary_mastery import ensure_mastery, ensure_word_sense
from tests.recovery_e2e_support import RecoverySandbox


class VocabularyReviewWebSandbox(RecoverySandbox):
    def __init__(self):
        super().__init__()
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
        self.set_time("2026-11-01T22:30:00+08:00")
        sandbox = self

        class Clock(datetime):
            @classmethod
            def utcnow(cls):
                return sandbox.now.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: UP017

        self.stack.enter_context(patch("services.vocabulary_mastery.datetime", Clock))
        with self.app.app_context():
            book = DictationBook(
                title="合成网页复习验收词表",
                word_count=1,
                created_by=self.users["assistant"],
                is_active=True,
            )
            db.session.add(book)
            db.session.flush()
            word = DictationWord(
                book_id=book.id,
                sequence=1,
                word="focus",
                translation="集中",
                core_meaning_zh="集中",
                usage_pattern="focus on",
                example_en="Students focus on the main idea.",
            )
            db.session.add(word)
            task = Task(
                date=self.now.date().isoformat(),
                student_name="合成验收学生",
                category="词汇",
                detail="合成网页背词任务",
                created_by=self.users["assistant"],
                dictation_book_id=book.id,
                vocabulary_goal="writing",
                dictation_mode="zh_to_en",
                dictation_word_start=1,
                dictation_word_end=1,
            )
            db.session.add(task)
            db.session.commit()
            self.task_id, self.word_id, self.book_id = task.id, word.id, book.id
        self.client = self.clients["student"]
        self.task_boot = self.boot(f"/practice/vocabulary/tasks/{self.task_id}")
        self.headers = {
            "X-CSRF-Token": self.task_boot["csrf_token"],
            "X-Practice-Identity": self.task_boot["identity_key"],
        }

    def boot(self, url):
        response = self.client.get(url)
        assert response.status_code == 200, (url, response.status_code)
        match = re.search(
            r'<script id="pv-boot" type="application/json">(.*?)</script>',
            response.get_data(as_text=True),
            re.S,
        )
        assert match, response.get_data(as_text=True)[:200]
        return json.loads(match.group(1))

    def post(self, url, payload=None):
        response = self.client.post(url, json=payload or {}, headers=self.headers)
        assert response.status_code == 200, (url, response.status_code, response.get_json())
        return response.get_json()

    def task_post(self, action, payload=None):
        return self.post(f"/api/practice/vocabulary/tasks/{self.task_id}/{action}", payload)

    def complete_normal_task_with_one_error(self):
        """Use real HTTP learning/correction/settlement; inspect only synthetic keys."""
        wrong_sent = False
        for index in range(40):
            flow = self.task_post("sync")["flow"]
            if flow["completed"]:
                assert wrong_sent
                return self.task_post(
                    "settle", {"queue_token": flow["queue_token"], "duration_seconds": 75}
                )
            if flow["phase"] == "familiarity":
                word = next(row for row in flow["familiarity"] if not row["viewed"])
                self.task_post(
                    "familiarity", {"queue_token": flow["queue_token"], "word_id": word["word_id"]}
                )
                continue
            question = flow["current_question"]
            if flow["correction_required"]:
                self.task_post(
                    "corrections",
                    {
                        "queue_token": flow["queue_token"],
                        "learning_question_id": question["learning_question_id"],
                        "answer": question["revealed_answer"],
                        "attempt_id": f"e2e-correct-{index}",
                    },
                )
                continue
            with self.app.app_context():
                stored = db.session.get(
                    VocabularyLearningQuestion, question["learning_question_id"]
                )
                answer = json.loads(stored.answer_payload_json)
            mistake = not wrong_sent and question["dimension"] == "form_recall"
            wrong_sent = wrong_sent or mistake
            self.task_post(
                "answers",
                {
                    **{
                        key: question[key]
                        for key in (
                            "learning_question_id",
                            "queue_item_id",
                            "question_id",
                            "word_id",
                            "sense_id",
                            "dimension",
                        )
                    },
                    "queue_token": flow["queue_token"],
                    "attempt_id": f"e2e-answer-{index}",
                    "retry": bool(flow.get("retry")),
                    "answer": (
                        "wrong" if mistake else answer.get("answer_option_id") or answer["answer"]
                    ),
                    "response_kind": "answer",
                },
            )
        raise AssertionError("Synthetic normal learning did not finish")

    def seed_old_backlog(self, count=24):
        """Enough old due senses to bury yesterday's mistake under the old order."""
        with self.app.app_context():
            user = db.session.get(User, self.users["student"])
            for index in range(count):
                word = DictationWord(
                    book_id=self.book_id,
                    sequence=index + 2,
                    word=f"syntheticword{index}",
                    translation=f"合成旧词{index}",
                    core_meaning_zh=f"合成旧词{index}",
                )
                db.session.add(word)
                db.session.flush()
                mastery = ensure_mastery(user, word, ensure_word_sense(word))
                mastery.form_recall_stage = 0
                mastery.form_recall_last_answered_at = datetime(2026, 10, 20, 12)
                mastery.form_recall_next_due_at = datetime(2026, 10, 21, 12)
            db.session.commit()

    def prepare_review_day(self):
        self.complete_normal_task_with_one_error()
        self.seed_old_backlog()
        self.set_time("2026-11-02T08:00:00+08:00")

    def original_vocabulary_snapshot(self):
        """Task, original learning evidence, records and scores remain immutable."""
        with self.app.app_context():
            result = {}
            for model in (
                Task,
                VocabularyLearningQuestion,
                VocabularyTaskReview,
                VocabularyTaskSettlement,
                DictationRecord,
                ScoreRecord,
            ):
                rows = model.query.order_by(model.id).all()
                result[model.__tablename__] = [
                    tuple(str(getattr(row, column.name)) for column in model.__table__.columns)
                    for row in rows
                ]
            return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    sandbox = VocabularyReviewWebSandbox()
    try:
        sandbox.prepare_review_day()
        print(
            json.dumps(
                {
                    "url": "http://127.0.0.1:5099/__e2e",
                    "task_id": sandbox.task_id,
                    "synthetic_only": True,
                }
            ),
            flush=True,
        )
        if args.serve:
            sandbox.app.run(host="127.0.0.1", port=5099, use_reloader=False, threaded=False)
    finally:
        sandbox.close()


if __name__ == "__main__":
    main()
