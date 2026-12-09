#!/usr/bin/env python3
"""Loopback integration harness: real blueprints, scoring, file SQLite and permissions.

Only accounts, passage content and the external dictionary response are fixtures.
Attempt/review/expression endpoints are the real application blueprints. The older
serve_preview.py remains historical frontend-contract evidence, not this test.
Never loads app.py or connects to configured databases; database lives in TemporaryDirectory.
The importer is used only for normalize_payload, not its configured application factory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for directory in (ROOT, ROOT / "scripts"):
    sys.path.insert(0, str(directory))

from flask import Flask, abort, jsonify, redirect, request, session  # noqa: E402
from flask_login import LoginManager, login_user, logout_user  # noqa: E402
from import_reading_study import normalize_payload  # noqa: E402

from api.reading_study import reading_study_bp  # noqa: E402
from api.reading_study_practice import reading_study_practice_bp  # noqa: E402
from models import (  # noqa: E402
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentProfile,
    StudentSavedExpression,
    TeacherStudentLink,
    User,
    db,
)

TEST_ID = "integration_reading"
PASSAGE_ID = f"{TEST_ID}_p1"
STUDENT_NAME = "精读验收学生（合成）"
OTHER_NAME = "未绑定验收学生（合成）"


def sample_passage():
    """Normalize raw role names through the same importer used for real content."""
    examples = [
        (
            "The young researcher who lives nearby studies ancient languages carefully.",
            "住在附近的年轻研究者认真研究古代语言。",
            [
                ("The young researcher who lives nearby", "subject", 1),
                ("who lives nearby", "relative_clause", 2),
                ("studies", "verb_phrase", 1),
                ("ancient languages", "object", 1),
                ("carefully", "adverbial", 1),
            ],
            [{"text": "ancient languages", "meaning_zh": "古代语言"}],
        ),
        (
            "Her notebook contains detailed observations.",
            "她的笔记本中有详尽的观察记录。",
            [
                ("Her notebook", "subject", 1),
                ("contains", "verb_phrase", 1),
                ("detailed observations", "object", 1),
            ],
            [],
        ),
        (
            "Each discovery raises a new question.",
            "每项发现都会带来一个新问题。",
            [("Each discovery raises a new question", "main_clause", 1)],
            [],
        ),
    ]
    return normalize_payload(
        {
            "schema_version": 1,
            "generation_standard": "reading_study_v1",
            "source_kind": "reading_test",
            "test_id": TEST_ID,
            "passage_id": PASSAGE_ID,
            "passage_title": "A Researcher's Notebook",
            "difficulty": "medium",
            "sentences": [
                {
                    "id": f"A-0{index}",
                    "paragraph_label": "A",
                    "sentence_index": index,
                    "sentence": sentence,
                    "translation": translation,
                    "structure": [
                        {"text": text, "role": role, "level": level} for text, role, level in parts
                    ],
                    "difficult_points": [
                        (
                            "who 引导的定语从句修饰 researcher。"
                            if index == 1
                            else "区分句子的主干与修饰，参考译文辅助理解。"
                        )
                    ],
                    "expressions": expressions,
                }
                for index, (sentence, translation, parts, expressions) in enumerate(examples, 1)
            ],
        }
    )


def run_migration(database_path):
    command = [
        sys.executable,
        str(ROOT / "scripts/create_reading_study_attempt_table.py"),
        "--database",
        str(database_path),
    ]
    dry_run = subprocess.run(command + ["--dry-run"], check=True, capture_output=True, text=True)
    first = subprocess.run(command, check=True, capture_output=True, text=True)
    second = subprocess.run(command, check=True, capture_output=True, text=True)
    with closing(sqlite3.connect(database_path)) as connection:
        check = connection.execute("PRAGMA quick_check").fetchone()[0]
        indexes = connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='index' "
            "AND tbl_name='reading_study_sentence_attempt'"
        ).fetchone()[0]
    return {
        "runner": "scripts/create_reading_study_attempt_table.py",
        "dry_run_sql_sha256": hashlib.sha256(dry_run.stdout.encode()).hexdigest(),
        "first": first.stdout.strip(),
        "repeat": second.stdout.strip(),
        "quick_check": check,
        "attempt_index_count": indexes,
    }


def create_integration(database_path):
    if database_path.exists():
        raise ValueError("Harness requires a fresh temporary database; refusing an existing file")
    app = Flask(
        __name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static")
    )
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{database_path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(app)
    manager = LoginManager(app)
    manager.user_loader(lambda user_id: db.session.get(User, int(user_id)))
    with app.app_context():
        db.metadata.create_all(
            bind=db.engine,
            tables=[
                model.__table__
                for model in (
                    User,
                    StudentProfile,
                    TeacherStudentLink,
                    ReadingPassageAnalysis,
                    StudentSavedExpression,
                )
            ],
        )
        migration = run_migration(database_path)
        profiles = [StudentProfile(full_name=STUDENT_NAME), StudentProfile(full_name=OTHER_NAME)]
        users = {
            kind: User(
                username=f"integration_{kind}", password_hash="fixture-not-a-password", role=role
            )
            for kind, role in {
                "teacher": User.ROLE_TEACHER,
                "outsider": User.ROLE_TEACHER,
                "assistant": User.ROLE_ASSISTANT,
                "admin": User.ROLE_ADMIN,
                "student_account": User.ROLE_STUDENT,
            }.items()
        }
        passage = sample_passage()
        db.session.add_all(profiles + list(users.values()))
        db.session.add(
            ReadingPassageAnalysis(
                passage_id=PASSAGE_ID,
                test_id=TEST_ID,
                source_kind="reading_test",
                passage_title=passage["passage_title"],
                difficulty="medium",
                content_hash=hashlib.sha256(json.dumps(passage).encode()).hexdigest(),
                sentence_count=len(passage["sentences"]),
                status="ready",
                payload_json=json.dumps(passage, ensure_ascii=False),
            )
        )
        db.session.flush()
        profiles[0].user_id = users["student_account"].id
        for role in ("teacher", "assistant"):
            db.session.add(TeacherStudentLink(teacher_id=users[role].id, student_id=profiles[0].id))
        db.session.commit()
        user_ids = {kind: user.id for kind, user in users.items()}
        student_ids = {"student": profiles[0].id, "other": profiles[1].id}

    @app.before_request
    def require_loopback():
        if request.remote_addr not in {"127.0.0.1", "::1"}:
            abort(403)

    @app.get("/__integration__/meta")
    def metadata():
        return jsonify(
            {
                "test_id": TEST_ID,
                "passage_id": PASSAGE_ID,
                "student_ids": student_ids,
                "migration": migration,
                "attempt_count": ReadingStudySentenceAttempt.query.count(),
                "scope": "real blueprints/scoring/file SQLite; synthetic accounts and normalized passage",
                "dictionary": "fixed local fixture; external provider not exercised",
            }
        )

    @app.post("/__integration__/reset")
    def reset():
        ReadingStudySentenceAttempt.query.delete()
        StudentSavedExpression.query.delete()
        db.session.commit()
        return jsonify({"reset": True})

    @app.get("/__integration__/identity/<kind>")
    def identity(kind):
        if kind not in {*user_ids, "student", "other", "anonymous"}:
            abort(404)
        logout_user()
        session.clear()
        if kind in user_ids:
            login_user(db.session.get(User, user_ids[kind]))
        elif kind in student_ids:
            session["practice_student_name"] = STUDENT_NAME if kind == "student" else OTHER_NAME
        destination = (
            "/reading/study/review"
            if kind in user_ids and kind != "student_account"
            else f"/reading/study/{TEST_ID}"
        )
        return redirect(destination)

    @app.post("/api/practice/word-lookup")
    def dictionary_fixture():
        word = str((request.get_json() or {}).get("word") or "")
        if word.lower() == "carefully":
            return jsonify({"ok": False, "error": "synthetic_rate_limit"}), 429
        return jsonify(
            {
                "ok": True,
                "found": True,
                "word": word,
                "phonetic": "/rɪˈsɜːtʃə/",
                "translation": "研究者；学者",
                "source": "local-dictionary-fixture",
            }
        )

    app.register_blueprint(reading_study_bp)
    app.register_blueprint(reading_study_practice_bp)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5018)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="reading-study-integration-") as directory:
        print("REAL INTEGRATION: actual scoring, attempt/review APIs and temporary file SQLite.")
        print("Only dictionary provider, identities and passage content are local fixtures.")
        create_integration(Path(directory) / "integration.db").run(
            host="127.0.0.1", port=args.port, debug=False, use_reloader=False
        )
