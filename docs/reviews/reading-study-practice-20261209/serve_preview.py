#!/usr/bin/env python3
"""Loopback-only frontend CONTRACT PREVIEW, not scoring or persistence validation.

The upstream practice/scoring branch was unavailable when this harness was made.
Attempts and teacher APIs below are explicit synthetic fixtures held in memory.
POST never computes a score: /__preview__/result/full|partial selects a literal
result fixture. Real Reading Study page/passage/glossary/expression routes use a
fresh temporary SQLite DB and synthetic identities. No app.py, production DB,
external dictionary, or AI is loaded. Stop this server after visual acceptance.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from flask import Flask, abort, jsonify, redirect, render_template, request, session  # noqa: E402
from flask_login import LoginManager, current_user, login_user, logout_user  # noqa: E402

from api.reading_study import reading_study_bp  # noqa: E402
from api.reading_study_glossary import resolve_role  # noqa: E402
from models import (
    ReadingPassageAnalysis,
    StudentProfile,
    StudentSavedExpression,
    User,
    db,
)  # noqa: E402

TEST_ID = "preview_reading"
PASSAGE_ID = "preview_reading_p1"
STUDENT_NAME = "精读演示学生（合成）"
MARKING = {
    "labels": [
        {"key": "subject", "zh": "主语", "short": "主", "group": "trunk"},
        {"key": "verb", "zh": "谓语", "short": "谓", "group": "trunk"},
        {"key": "object", "zh": "宾语/表语", "short": "宾", "group": "trunk"},
        {"key": "clause", "zh": "从句", "short": "从", "group": "clause"},
        {"key": "modifier", "zh": "修饰成分", "short": "修", "group": "modifier"},
    ],
    "groups": {"trunk": "主干", "clause": "从句", "modifier": "修饰"},
}
SENTENCE = "The young researcher who lives nearby studies ancient languages carefully."
# Word indices are inclusive in this PREVIEW fixture only; upstream is unverified.
MARKS = [
    {"label": "subject", "start": 0, "end": 5},
    {"label": "clause", "start": 3, "end": 5},
    {"label": "verb", "start": 6, "end": 6},
    {"label": "object", "start": 7, "end": 8},
    {"label": "modifier", "start": 9, "end": 9},
]
PARTS = [
    ("The young researcher who lives nearby", "subject", 1),
    ("who lives nearby", "relative_clause", 2),
    ("studies", "verb_phrase", 1),
    ("ancient languages", "object", 1),
    ("carefully", "adverbial", 1),
]


def sample_passage():
    structure = []
    for text, role, level in PARTS:
        concept = resolve_role(role)
        structure.append(
            {
                "text": text,
                "role": role,
                "level": level,
                "concept": concept["concept"],
                "label_zh": concept["zh"],
                "label_en": concept["en"],
            }
        )
    first = {
        "id": "A-01",
        "paragraph_label": "A",
        "sentence_index": 1,
        "sentence": SENTENCE,
        "translation": "住在附近的年轻研究者认真研究古代语言。",
        "structure": structure,
        "difficult_points": ["who 引导的定语从句修饰 researcher。"],
        "expressions": [{"text": "ancient languages", "meaning_zh": "古代语言"}],
    }
    sentences = [first]
    for index, sentence, translation in (
        (2, "Her notebook contains detailed observations.", "她的笔记本中有详尽的观察记录。"),
        (3, "Each discovery raises a new question.", "每项发现都会带来一个新问题。"),
    ):
        sentences.append(
            {
                "id": f"A-0{index}",
                "paragraph_label": "A",
                "sentence_index": index,
                "sentence": sentence,
                "translation": translation,
                "structure": [],
                "difficult_points": ["练习区分句子的主干与修饰。"],
                "expressions": [],
            }
        )
    return {
        "schema_version": 1,
        "generation_standard": "reading_study_v1",
        "source_kind": "reading_test",
        "test_id": TEST_ID,
        "passage_id": PASSAGE_ID,
        "passage_title": "A Researcher's Notebook",
        "difficulty": "medium",
        "sentences": sentences,
    }


def result_fixture(kind):
    """Two literal display examples; this is intentionally NOT a scorer."""
    labels = {row["key"]: row["zh"] for row in MARKING["labels"]}
    references, marks = [], []
    for index, (mark, part) in enumerate(zip(MARKS, PARTS, strict=True)):
        references.append(
            {
                **mark,
                "index": index,
                "text": part[0],
                "concept": part[1],
                "concept_zh": labels[mark["label"]],
                "level": part[2],
                "required": True,
                "status": "matched",
                "mark": index,
            }
        )
        marks.append({**mark, "text": part[0], "status": "matched", "ref": index})
    summary = {
        "required": 5,
        "matched": 5,
        "partial": 0,
        "mislabeled": 0,
        "missed": 0,
        "bonus": 0,
        "extra": 0,
        "unverified": 0,
        "score": 100,
        "trunk_verifiable": True,
        "groups": {
            "trunk": {"required": 3, "matched": 3, "partial": 0},
            "clause": {"required": 1, "matched": 1, "partial": 0},
            "modifier": {"required": 1, "matched": 1, "partial": 0},
        },
    }
    if kind == "partial":
        references[0].update(status="partial", mark=0)
        for reference in references[1:]:
            reference.update(status="missed", mark=None)
        marks = [
            {
                "label": "subject",
                "start": 2,
                "end": 2,
                "text": "researcher",
                "status": "partial",
                "ref": 0,
            }
        ]
        summary.update(matched=0, partial=1, missed=4, score=10)
        summary["groups"] = {
            "trunk": {"required": 3, "matched": 0, "partial": 1},
            "clause": {"required": 1, "matched": 0, "partial": 0},
            "modifier": {"required": 1, "matched": 0, "partial": 0},
        }
    return {
        "version": 1,
        "token_count": 10,
        "reference": references,
        "marks": marks,
        "summary": summary,
    }


def create_preview(database_path):
    app = Flask(
        __name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static")
    )
    app.config.update(
        SECRET_KEY="local-synthetic-contract-preview",
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{database_path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(app)
    manager = LoginManager(app)
    manager.user_loader(lambda user_id: db.session.get(User, int(user_id)))
    passage = sample_passage()
    attempts = {}
    with app.app_context():
        db.create_all()
        student = StudentProfile(full_name=STUDENT_NAME)
        teacher = User(
            username="synthetic_teacher",
            display_name="演示教师（合成）",
            password_hash="unused-preview-only",
            role=User.ROLE_TEACHER,
        )
        db.session.add_all(
            [
                student,
                teacher,
                ReadingPassageAnalysis(
                    passage_id=PASSAGE_ID,
                    test_id=TEST_ID,
                    source_kind="reading_test",
                    passage_title=passage["passage_title"],
                    difficulty="medium",
                    content_hash="synthetic",
                    sentence_count=3,
                    status="ready",
                    payload_json=json.dumps(passage, ensure_ascii=False),
                ),
            ]
        )
        db.session.commit()
        student_id, teacher_id = student.id, teacher.id
    student_meta = {"id": student_id, "name": STUDENT_NAME}
    app.context_processor(lambda: {"marking": MARKING})

    def is_student():
        return session.get("preview_identity") == "student"

    def teacher_only():
        if not current_user.is_authenticated:
            abort(401)
        if current_user.id != teacher_id:
            abort(403)

    def saved_items():
        return [
            {"text": row.text, "meaning_zh": row.meaning_zh, "sentence_id": row.sentence_id}
            for row in StudentSavedExpression.query.filter_by(
                student_id=student_id, passage_id=PASSAGE_ID
            ).all()
        ]

    @app.get("/__preview__/identity/<kind>")
    def identity(kind):
        if kind not in ("student", "teacher", "anonymous"):
            abort(404)
        logout_user()
        session.clear()
        session["preview_identity"] = kind
        if kind == "teacher":
            login_user(db.session.get(User, teacher_id))
        elif kind == "student":
            session["practice_student_name"] = STUDENT_NAME
        return redirect(
            "/reading/study/review" if kind == "teacher" else f"/reading/study/{TEST_ID}"
        )

    @app.get("/__preview__/result/<kind>")
    def fixture_kind(kind):
        if kind not in ("full", "partial"):
            abort(404)
        session["preview_result"] = kind
        return jsonify({"fixture": kind, "real_scoring": False})

    @app.post("/__preview__/reset")
    def reset():
        attempts.clear()
        return jsonify({"reset": True})

    @app.route("/api/reading-study/attempts", methods=["GET", "POST"])
    def attempt_fixture():
        if request.method == "GET":
            return jsonify(
                {
                    "student": student_meta if is_student() else None,
                    "attempts": list(attempts.values()) if is_student() else [],
                }
            )
        body = request.get_json()
        sentence_id = body.get("sentence_id")
        if body.get("passage_id") != PASSAGE_ID or sentence_id not in ("A-01", "A-02", "A-03"):
            abort(404)
        action = body.get("action")
        if action not in ("submit", "skip"):
            abort(400)
        result = None if action == "skip" else result_fixture(session.get("preview_result", "full"))
        if not is_student():
            return jsonify({"saved": False, "result": result, "attempt": None})
        previous = copy.deepcopy(attempts.get(sentence_id, {}))
        attempt = {
            **previous,
            "sentence_id": sentence_id,
            "sentence_index": int(sentence_id[-1]),
            "status": "submitted" if result else "skipped",
            "result": result,
            "score": result["summary"]["score"] if result else None,
            "attempt_count": previous.get("attempt_count", 0) + bool(result),
            "skipped_before_submit": previous.get("skipped_before_submit", False)
            or previous.get("status") == "skipped",
            "updated_at": datetime.now(UTC).isoformat(),
        }
        attempt.setdefault("first_result", result)
        if attempt.get("first_result") is None and result:
            attempt["first_result"] = result
        attempt["first_score"] = ((attempt.get("first_result") or {}).get("summary") or {}).get(
            "score"
        )
        attempts[sentence_id] = attempt
        return jsonify({"saved": True, "result": result, "attempt": attempt})

    @app.post("/api/practice/word-lookup")
    def lookup_fixture():
        word = str((request.get_json() or {}).get("word") or "")
        return jsonify(
            {
                "ok": True,
                "found": True,
                "word": word,
                "phonetic": "/rɪˈsɜːtʃə/",
                "translation": "研究者；学者",
                "source": "synthetic-fixture",
            }
        )

    @app.get("/reading/study/review")
    def review_page_fixture():
        teacher_only()
        return render_template("reading/study_review.html", marking=MARKING)

    @app.get("/api/reading-study/review/students")
    def students_fixture():
        teacher_only()
        return jsonify(
            {
                "students": [
                    {
                        **student_meta,
                        "sentence_count": len(attempts),
                        "passage_count": 1 if attempts else 0,
                        "last_activity": "2026-12-09T10:00:00",
                    }
                ]
            }
        )

    @app.get("/api/reading-study/review/students/<int:sid>")
    def summary_fixture(sid):
        teacher_only()
        if sid != student_id:
            abort(403)
        values = list(attempts.values())
        scores = [a["first_score"] for a in values if a.get("first_score") is not None]
        return jsonify(
            {
                "student": student_meta,
                "passages": [
                    {
                        "passage_id": PASSAGE_ID,
                        "test_id": TEST_ID,
                        "title": passage["passage_title"],
                        "sentence_count": 3,
                        "submitted": sum(a["status"] == "submitted" for a in values),
                        "skipped": sum(a["status"] == "skipped" for a in values),
                        "first_average": round(sum(scores) / len(scores), 1) if scores else None,
                        "groups": {
                            "trunk": {"required": 3, "rate": 100},
                            "clause": {"required": 1, "rate": 100},
                            "modifier": {"required": 1, "rate": 100},
                        },
                        "saved_count": len(saved_items()),
                        "last_activity": "2026-12-09T10:00:00",
                    }
                ],
            }
        )

    @app.get("/api/reading-study/review/students/<int:sid>/passages/<pid>")
    def detail_fixture(sid, pid):
        teacher_only()
        if sid != student_id:
            abort(403)
        if pid != PASSAGE_ID:
            abort(404)
        return jsonify(
            {
                "student": student_meta,
                "passage": passage,
                "sentences": [
                    {**row, "attempt": attempts.get(row["id"])} for row in passage["sentences"]
                ],
                "saved": saved_items(),
            }
        )

    app.register_blueprint(reading_study_bp)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5017)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="reading-study-contract-preview-") as directory:
        print("FRONTEND CONTRACT PREVIEW ONLY: synthetic attempts, no scoring verification.")
        create_preview(Path(directory) / "preview.db").run(
            host="127.0.0.1", port=args.port, debug=False, use_reloader=False
        )
