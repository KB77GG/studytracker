#!/usr/bin/env python3
"""Opt-in, synthetic-only Reading Study HTTP smoke and exact transactional cleanup.

Run on the application host with its venv. Default is read-only. --apply requires
an existing SQLite backup and a NEW private directory. --cleanup-only recovers an
interrupted run using its private journal. Never import app.py/config/models,
create tasks, call a dictionary provider, or output secrets/cookies/identities.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class SmokeError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise SmokeError(code)


def connect(database, readonly=False):
    connection = sqlite3.connect(
        f"file:{quote(str(database), safe='/')}?mode={'ro' if readonly else 'rw'}",
        uri=True,
        timeout=15,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    if readonly:
        connection.execute("PRAGMA query_only=ON")
    return connection


def private_json(path, value):
    temporary = path.with_suffix(".new")
    with temporary.open("w", encoding="utf-8") as stream:
        os.chmod(temporary, 0o600)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)
    descriptor = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def identity_names(nonce):
    require(bool(re.fullmatch(r"[a-f0-9]{24}", nonce)), "invalid_journal_nonce")
    return {key: f"rs_smoke_{nonce}_{key}" for key in ("teacher", "student", "unbound")}


def secret_key(env_file):
    value = os.environ.get("SECRET_KEY")
    if value is None and env_file.is_file():
        # Match config.py's small dotenv reader without importing its application settings.
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, candidate = line.split("=", 1)
                if key.strip() == "SECRET_KEY":
                    value = candidate.strip().strip("'").strip('"')
                    break
    require(bool(value) and value != "dev-key-change-later", "runtime_secret_key_unavailable")
    return value


def serializer(secret):
    from flask import Flask

    app = Flask("reading_study_smoke_signing")
    app.secret_key = secret
    return app.session_interface.get_signing_serializer(app)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base_url, cookie):
        parsed = urlsplit(base_url)
        require(
            parsed.scheme == "http"
            and parsed.hostname == "127.0.0.1"
            and not parsed.username
            and not parsed.password
            and parsed.path in ("", "/")
            and not parsed.query
            and not parsed.fragment,
            "only_explicit_loopback_http_allowed",
        )
        self.base_url = base_url.rstrip("/")
        self.cookie = cookie
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, body=None, expected=200, html=False):
        require(path.startswith("/") and not urlsplit(path).netloc, "nonlocal_path_refused")
        headers = {"Cookie": f"session={self.cookie}", "Origin": self.base_url}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        request = Request(self.base_url + path, data=data, headers=headers)
        try:
            response = self.opener.open(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            require(response.status == expected, f"unexpected_http_status_{response.status}")
            raw = response.read(2_000_000)
        if expected != 200:
            return None
        return raw.decode("utf-8") if html else json.loads(raw)


def choose_sentences(database, app_dir):
    sys.path.insert(0, str(app_dir))
    from api.reading_study_scoring import score_sentence

    with contextlib.closing(connect(database, readonly=True)) as connection:
        rows = connection.execute(
            "SELECT passage_id,test_id,payload_json FROM reading_passage_analysis "
            "WHERE status='ready' ORDER BY CASE WHEN passage_id='ielts16_test2_p1' "
            "THEN 0 ELSE 1 END,passage_id LIMIT 20"
        ).fetchall()
    for row in rows:
        candidates = []
        for sentence in json.loads(row["payload_json"])["sentences"]:
            result = score_sentence(sentence, [])
            references = [item for item in result["reference"] if item["required"]]
            marks = [{key: item[key] for key in ("label", "start", "end")} for item in references]
            if len(marks) < 2:
                continue
            low = marks[:1]
            low_score = score_sentence(sentence, low)["summary"]["score"]
            if low_score is None or low_score >= 100:
                continue
            require(
                score_sentence(sentence, marks)["summary"]["score"] == 100,
                "reference_not_full_score",
            )
            candidates.append(
                {"id": str(sentence["id"]), "marks": marks, "low": low, "low_score": low_score}
            )
            if len(candidates) == 2:
                return {
                    "passage_id": row["passage_id"],
                    "test_id": row["test_id"],
                    "sentences": candidates,
                }
    raise SmokeError("two_scoreable_sentences_unavailable")


def create_identities(database, journal, directory):
    names = identity_names(journal["nonce"])
    stamp = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(" ")  # noqa: UP017
    with contextlib.closing(connect(database)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            require(
                connection.execute(
                    "SELECT count(*) FROM user WHERE username=?", (names["teacher"],)
                ).fetchone()[0]
                == 0,
                "teacher_name_collision",
            )
            require(
                connection.execute(
                    "SELECT count(*) FROM student_profile WHERE full_name IN (?,?)",
                    (names["student"], names["unbound"]),
                ).fetchone()[0]
                == 0,
                "student_name_collision",
            )
            candidate = {
                "attempt_id_floor": connection.execute(
                    "SELECT coalesce(max(id),0) FROM reading_study_sentence_attempt"
                ).fetchone()[0]
            }
            teacher = connection.execute(
                "INSERT INTO user(username,password_hash,role,is_active,created_at,updated_at) VALUES(?,?,'teacher',1,?,?)",
                (names["teacher"], "!" + secrets.token_urlsafe(32), stamp, stamp),
            ).lastrowid
            candidate["teacher"] = {"id": teacher, "name": names["teacher"]}
            for key in ("student", "unbound"):
                sid = connection.execute(
                    "INSERT INTO student_profile(full_name,is_deleted,created_at,updated_at) VALUES(?,0,?,?)",
                    (names[key], stamp, stamp),
                ).lastrowid
                candidate[key] = {"id": sid, "name": names[key]}
            link = connection.execute(
                "INSERT INTO teacher_student_link(teacher_id,student_id,role,is_primary,created_by,created_at,updated_at) VALUES(?,?,'coach',0,?,?,?)",
                (teacher, candidate["student"]["id"], teacher, stamp, stamp),
            ).lastrowid
            journal.update(candidate, link_id=link, created_at=stamp)
            # Durable ownership facts exist before the SQLite commit, including if killed immediately after it.
            private_json(directory / "journal.json", journal)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise


def cleanup(database, journal):
    names = identity_names(journal["nonce"])
    require(journal["database"] == str(database.resolve()), "cleanup_database_mismatch")
    if "teacher" not in journal:
        return {"ok": True, "remaining": 0, "deleted": {}}
    for key in names:
        require(journal[key]["name"] == names[key], "cleanup_name_mismatch")
        require(type(journal[key]["id"]) is int and journal[key]["id"] > 0, "cleanup_id_invalid")
    teacher = journal["teacher"]["id"]
    student_ids = [journal[key]["id"] for key in ("student", "unbound")]
    deleted = {}
    with contextlib.closing(connect(database)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            root_count = 0
            for key, table, name_column in (
                ("teacher", "user", "username"),
                ("student", "student_profile", "full_name"),
                ("unbound", "student_profile", "full_name"),
            ):
                row = connection.execute(
                    f'SELECT * FROM "{table}" WHERE id=?', (journal[key]["id"],)
                ).fetchone()
                if row:
                    root_count += 1
                    require(
                        row[name_column] == names[key]
                        and row["created_at"] == journal["created_at"],
                        "cleanup_root_identity_changed",
                    )
                    require(
                        row["role"] == "teacher" if key == "teacher" else row["user_id"] is None,
                        "cleanup_root_role_changed",
                    )
            attempts = connection.execute(
                "SELECT id,student_id,passage_id,sentence_id,created_at FROM reading_study_sentence_attempt WHERE student_id IN (?,?)",
                student_ids,
            ).fetchall()
            require(
                len(attempts) <= 2
                and all(
                    row["student_id"] == student_ids[0]
                    and row["id"] > journal["attempt_id_floor"]
                    and row["created_at"] >= journal["created_at"]
                    and row["passage_id"] == journal["passage_id"]
                    and row["sentence_id"] in journal["sentence_ids"]
                    for row in attempts
                ),
                "cleanup_unexpected_attempts",
            )
            links = connection.execute(
                "SELECT * FROM teacher_student_link WHERE teacher_id=? OR student_id IN (?,?) OR created_by=?",
                (teacher, *student_ids, teacher),
            ).fetchall()
            require(
                len(links) <= 1
                and all(
                    row["id"] == journal["link_id"]
                    and row["teacher_id"] == teacher
                    and row["student_id"] == student_ids[0]
                    and row["created_by"] == teacher
                    and row["role"] == "coach"
                    and not row["is_primary"]
                    and row["created_at"] == journal["created_at"]
                    for row in links
                ),
                "cleanup_unexpected_links",
            )
            require(
                root_count == 3 or (root_count == 0 and not attempts and not links),
                "cleanup_incomplete_root_identity",
            )
            require(
                connection.execute(
                    "SELECT count(*) FROM student_saved_expression WHERE student_id IN (?,?)",
                    student_ids,
                ).fetchone()[0]
                == 0,
                "cleanup_unexpected_expressions",
            )
            # Refuse unexpected dependent rows rather than cascade outside the smoke's write set.
            for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                if table in {"teacher_student_link", "reading_study_sentence_attempt"}:
                    continue
                quoted = '"' + table.replace('"', '""') + '"'
                for edge in connection.execute(f"PRAGMA foreign_key_list({quoted})").fetchall():
                    target = edge[2]
                    if target not in {"user", "student_profile"}:
                        continue
                    ids = [teacher] if target == "user" else student_ids
                    column = '"' + edge[3].replace('"', '""') + '"'
                    count = connection.execute(
                        f"SELECT count(*) FROM {quoted} WHERE {column} IN ({','.join('?' for _ in ids)})",
                        ids,
                    ).fetchone()[0]
                    require(count == 0, "cleanup_unexpected_dependency")
            for table, ids in (
                ("reading_study_sentence_attempt", [row["id"] for row in attempts]),
                ("teacher_student_link", [row["id"] for row in links]),
                ("student_profile", student_ids),
                ("user", [teacher]),
            ):
                deleted[table] = connection.execute(
                    f'DELETE FROM "{table}" WHERE id IN ({",".join("?" for _ in ids) or "NULL"})',
                    ids,
                ).rowcount
            remaining = sum(
                connection.execute(
                    f'SELECT count(*) FROM "{table}" WHERE id IN ({",".join("?" for _ in ids)})',
                    ids,
                ).fetchone()[0]
                for table, ids in (("student_profile", student_ids), ("user", [teacher]))
            )
            require(remaining == 0, "cleanup_roots_remain")
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
    return {"ok": True, "remaining": remaining, "deleted": deleted}


def exercise(base_url, signer, journal, selection):
    student = Client(base_url, signer.dumps({"practice_student_name": journal["student"]["name"]}))
    teacher = Client(
        base_url, signer.dumps({"_user_id": str(journal["teacher"]["id"]), "_fresh": True})
    )
    pid, sid = selection["passage_id"], journal["student"]["id"]
    query = urlencode({"passage_id": pid})
    initial = student.request("/api/reading-study/attempts?" + query)
    require(
        initial["student"]["id"] == sid and initial["attempts"] == [],
        "synthetic_identity_not_fresh",
    )
    require(
        "Reading Study"
        in student.request("/reading/study/" + quote(selection["test_id"], safe=""), html=True),
        "student_page_missing",
    )

    def post(sentence, action, marks):
        data = student.request(
            "/api/reading-study/attempts",
            {"passage_id": pid, "sentence_id": sentence["id"], "action": action, "marks": marks},
        )
        require(
            data.get("saved") is True and isinstance(data.get("attempt"), dict), "attempt_not_saved"
        )
        return data["attempt"]

    first_sentence, second_sentence = selection["sentences"]
    first = post(first_sentence, "submit", first_sentence["low"])
    require(
        first["score"] == first_sentence["low_score"]
        and first["attempt_count"] == 1
        and not first["skipped_before_submit"],
        "first_submission_invalid",
    )
    redo = post(first_sentence, "submit", first_sentence["marks"])
    require(
        redo["score"] == 100
        and redo["attempt_count"] == 2
        and redo["first_score"] == first["first_score"]
        and redo["first_result"] == first["first_result"],
        "first_result_not_preserved",
    )
    skipped = post(second_sentence, "skip", [])
    require(skipped["status"] == "skipped" and skipped["attempt_count"] == 0, "skip_invalid")
    revealed = post(second_sentence, "submit", second_sentence["marks"])
    require(
        revealed["score"] == 100
        and revealed["skipped_before_submit"]
        and revealed["attempt_count"] == 1,
        "reveal_flag_missing",
    )
    restored = student.request("/api/reading-study/attempts?" + query)
    require(len(restored["attempts"]) == 2, "progress_not_restored")
    require(
        "精读记录" in teacher.request("/reading/study/review", html=True), "teacher_page_missing"
    )
    students = teacher.request("/api/reading-study/review/students")["students"]
    require([row["id"] for row in students] == [sid], "teacher_scope_leaked")
    summary = teacher.request(f"/api/reading-study/review/students/{sid}")
    require(
        len(summary["passages"]) == 1 and summary["passages"][0]["submitted"] == 2,
        "teacher_summary_invalid",
    )
    detail = teacher.request(
        f"/api/reading-study/review/students/{sid}/passages/" + quote(pid, safe="")
    )
    records = {row["id"]: row["attempt"] for row in detail["sentences"] if row["attempt"]}
    require(
        records[first_sentence["id"]]["first_result"] == first["first_result"]
        and records[second_sentence["id"]]["skipped_before_submit"],
        "teacher_first_record_invalid",
    )
    teacher.request(f'/api/reading-study/review/students/{journal["unbound"]["id"]}', expected=403)
    return {
        "saved": True,
        "first_score": first["score"],
        "latest_score": redo["score"],
        "first_preserved": True,
        "skip_before_submit": True,
        "restored_attempts": 2,
        "teacher_page": 200,
        "teacher_bound_detail": True,
        "unbound_status": 403,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, default=Path.cwd())
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:5002")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--cleanup-only", action="store_true")
    args = parser.parse_args(argv)
    database, app_dir, directory = (
        args.database.resolve(),
        args.app_dir.resolve(),
        args.private_dir.resolve(),
    )
    require(database.is_file(), "database_missing")
    require(re.fullmatch(r"[a-f0-9]{40}", args.expected_head), "invalid_expected_head")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=app_dir, text=True).strip()
    require(head == args.expected_head, "deployed_head_mismatch")
    if args.cleanup_only:
        result = cleanup(database, json.loads((directory / "journal.json").read_text()))
        private_json(directory / "cleanup.json", result)
        print(json.dumps(result))
        return 0
    selection = choose_sentences(database, app_dir)
    if not args.apply:
        print(json.dumps({"ok": True, "applied": False, "head": head, "scoreable_sentences": 2}))
        return 0
    require(
        args.backup and args.backup.is_file() and args.backup.resolve() != database,
        "existing_separate_backup_required",
    )
    with contextlib.closing(connect(args.backup.resolve(), readonly=True)) as backup:
        require(
            backup.execute("PRAGMA quick_check").fetchone()[0] == "ok", "backup_integrity_failed"
        )
    signer = serializer(secret_key(args.env_file or app_dir / ".env"))
    Client(args.base_url, "")  # Validate destination before creating any identity.
    require(
        not directory.exists() and args.private_dir.is_absolute(),
        "new_absolute_private_directory_required",
    )
    os.umask(0o077)
    directory.mkdir(mode=0o700)
    journal = {
        "version": 1,
        "nonce": secrets.token_hex(12),
        "database": str(database),
        "head": head,
        "passage_id": selection["passage_id"],
        "sentence_ids": [row["id"] for row in selection["sentences"]],
    }
    private_json(directory / "journal.json", journal)
    report = {"head": head, "applied": True, "ok": False}
    try:
        create_identities(database, journal, directory)
        report["checks"] = exercise(args.base_url, signer, journal, selection)
    except BaseException as error:
        report["error"] = str(error) if isinstance(error, SmokeError) else type(error).__name__
    finally:
        try:
            report["cleanup"] = cleanup(
                database, json.loads((directory / "journal.json").read_text())
            )
            private_json(directory / "cleanup.json", report["cleanup"])
        except BaseException as error:
            report["cleanup"] = {
                "ok": False,
                "error": str(error) if isinstance(error, SmokeError) else type(error).__name__,
            }
        report["ok"] = "error" not in report and report["cleanup"]["ok"]
        private_json(directory / "result.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SmokeError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        raise SystemExit(1) from None
    except Exception as error:
        print(json.dumps({"ok": False, "error": type(error).__name__}))
        raise SystemExit(1) from None
