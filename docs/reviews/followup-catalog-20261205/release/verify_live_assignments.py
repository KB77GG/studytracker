#!/usr/bin/env python3
"""Production-loopback assignment smoke test, opt-in and synthetic identities only.

Default: read-only checks. --apply: private backup, five isolated synthetic
students, real HTTP catalog/preview/commit/student-page requests, exact cleanup.
--cleanup-only reuses the private journal if an interrupted run needs cleanup.
Never imports app.py, submits answers, sends notifications, or prints credentials.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

APP = Path("/root/apps/studytracker")
BACKUPS = Path("/root/backups/studytracker")
BASE_URL = "http://127.0.0.1:5002"
CASES = (
    ("jfdr_whole", "listening_test", {"query": "九分达人", "scope": "test"}),
    ("jfdr_section", "listening_test", {"query": "九分达人", "scope": "section"}),
    ("jfdr_intensive", "intensive", {"query": "九分达人"}),
    ("sprint_reading", "exam_sprint_reading", {}),
    ("sprint_listening", "exam_sprint_listening", {}),
)


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def private_json(path, payload):
    temporary = path.with_suffix(path.suffix + ".new")
    with temporary.open("w", encoding="utf-8") as stream:
        os.chmod(temporary, 0o600)
        json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    temporary.replace(path)


def connect(path, readonly=False):
    if readonly:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        connection.execute("PRAGMA query_only=ON")
    else:
        connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


def quote(value):
    return '"' + value.replace('"', '""') + '"'


def file_sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def names(nonce):
    require(bool(re.fullmatch(r"[a-f0-9]{24}", nonce)), "invalid_journal_nonce")
    return [f"codex_smoke_{nonce}_staff"] + [f"codex_smoke_{nonce}_student{i}" for i in range(5)]


def foreign_key_edges(connection, tables):
    """Use physical and declared FK edges; old production tables can lack FK DDL."""
    sys.path.insert(0, str(APP))
    import models_followup  # noqa: F401
    from models import db

    columns = {
        table: {row["name"] for row in connection.execute(f"PRAGMA table_info({quote(table)})")}
        for table in tables
    }
    edges = {
        table: [dict(row) for row in connection.execute(f"PRAGMA foreign_key_list({quote(table)})")]
        for table in tables
    }
    for table in tables:
        model_table = db.metadata.tables.get(table)
        if model_table is None:
            continue
        for foreign_key in model_table.foreign_keys:
            target = foreign_key.column
            if (
                target.table.name in columns
                and foreign_key.parent.name in columns[table]
                and target.name in columns[target.table.name]
            ):
                edge = {
                    "table": target.table.name,
                    "from": foreign_key.parent.name,
                    "to": target.name,
                    "seq": 0,
                }
                if not any(
                    all(existing[key] == value for key, value in edge.items())
                    for existing in edges[table]
                ):
                    edges[table].append(edge)
    return edges


def cleanup(database, journal, backup_path):
    """Delete only exact nonce identities and rows joined by their recorded PKs."""
    expected_names = names(journal["nonce"])
    with contextlib.closing(connect(database)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        try:
            users = connection.execute(
                "SELECT id,username,role FROM user WHERE username IN (?,?,?,?,?,?)", expected_names
            ).fetchall()
            for row in users:
                require(
                    row["role"]
                    == ("assistant" if row["username"] == expected_names[0] else "student"),
                    "synthetic_identity_role_changed",
                )
                recorded = journal.get("users", {}).get(row["username"])
                require(recorded is None or recorded == row["id"], "synthetic_identity_id_changed")
            user_ids = {row["id"] for row in users} | set(journal.get("users", {}).values())
            profiles = connection.execute(
                "SELECT id,user_id,full_name FROM student_profile WHERE full_name IN (?,?,?,?,?)",
                expected_names[1:],
            ).fetchall()
            for row in profiles:
                require(row["user_id"] in user_ids, "synthetic_profile_owner_changed")
                recorded = journal.get("profiles", {}).get(row["full_name"])
                require(recorded is None or recorded == row["id"], "synthetic_profile_id_changed")
            staff_id = next(
                (row["id"] for row in users if row["username"] == expected_names[0]),
                journal.get("users", {}).get(expected_names[0]),
            )
            tasks = connection.execute(
                "SELECT id,created_by,student_name FROM task WHERE student_name IN (?,?,?,?,?)",
                expected_names[1:],
            ).fetchall()
            require(
                all(row["created_by"] == staff_id for row in tasks),
                "unexpected_task_owner_on_synthetic_profile",
            )
            selected = {
                "user": {row["id"] for row in users},
                "student_profile": {row["id"] for row in profiles},
                "task": {row["id"] for row in tasks},
            }
            roots = {table: set(ids) for table, ids in selected.items()}
            tables = [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            ]
            foreign_keys = foreign_key_edges(connection, tables)
            # Include only exact descendants; no broad time/name-prefix deletion.
            changed = True
            while changed:
                changed = False
                for table, keys in foreign_keys.items():
                    for fk in keys:
                        parent, parent_ids = fk["table"], selected.get(fk["table"], set())
                        if not parent_ids:
                            continue
                        require(fk["seq"] == 0, "composite_fk_requires_review")
                        placeholders = ",".join("?" for _ in parent_ids)
                        parent_column = fk["to"] or "id"
                        sql = f"SELECT rowid FROM {quote(table)} WHERE {quote(fk['from'])} IN (SELECT {quote(parent_column)} FROM {quote(parent)} WHERE rowid IN ({placeholders}))"
                        new_ids = {
                            row[0] for row in connection.execute(sql, sorted(parent_ids))
                        } - selected.get(table, set())
                        if new_ids:
                            selected.setdefault(table, set()).update(new_ids)
                            changed = True
            require(sum(map(len, selected.values())) <= 500, "cleanup_scope_exceeds_smoke_limit")
            require(
                all(selected.get(table, set()) == ids for table, ids in roots.items()),
                "cleanup_expanded_beyond_verified_roots",
            )
            # Old dangling foreign keys can accidentally match a new identity ID.
            # A candidate present before this run is never ours to delete.
            with contextlib.closing(connect(backup_path, readonly=True)) as baseline:
                for table, identifiers in selected.items():
                    if not identifiers:
                        continue
                    placeholders = ",".join("?" for _ in identifiers)
                    existing = baseline.execute(
                        f"SELECT COUNT(*) FROM {quote(table)} WHERE rowid IN ({placeholders})",
                        sorted(identifiers),
                    ).fetchone()[0]
                    require(existing == 0, "cleanup_candidate_existed_before_run")
            # Audit entity_id is not an FK; actor_id is, so this run's entries are covered.
            descendant_checks = []
            for table, keys in foreign_keys.items():
                for fk in keys:
                    parent_ids = selected.get(fk["table"], set())
                    if parent_ids:
                        placeholders = ",".join("?" for _ in parent_ids)
                        parent_column = fk["to"] or "id"
                        values = [
                            row[0]
                            for row in connection.execute(
                                f"SELECT {quote(parent_column)} FROM {quote(fk['table'])} WHERE rowid IN ({placeholders})",
                                sorted(parent_ids),
                            )
                        ]
                        descendant_checks.append((table, fk["from"], values))
            pending = {table for table, ids in selected.items() if ids}
            deleted = {}
            while pending:
                leaves = [
                    parent
                    for parent in pending
                    if not any(
                        child in pending
                        and child != parent
                        and any(fk["table"] == parent for fk in foreign_keys.get(child, []))
                        for child in pending
                    )
                ]
                require(bool(leaves), "cleanup_fk_cycle_requires_review")
                for table in leaves:
                    identifiers = selected[table]
                    placeholders = ",".join("?" for _ in identifiers)
                    cursor = connection.execute(
                        f"DELETE FROM {quote(table)} WHERE rowid IN ({placeholders})",
                        sorted(identifiers),
                    )
                    deleted[table] = cursor.rowcount
                    pending.remove(table)
            for table, column, values in descendant_checks:
                placeholders = ",".join("?" for _ in values)
                count = connection.execute(
                    f"SELECT COUNT(*) FROM {quote(table)} WHERE {quote(column)} IN ({placeholders})",
                    values,
                ).fetchone()[0]
                require(count == 0, "synthetic_descendants_remain_after_cleanup")
            connection.commit()
            remaining = connection.execute(
                "SELECT COUNT(*) FROM user WHERE username IN (?,?,?,?,?,?)", expected_names
            ).fetchone()[0]
            remaining += connection.execute(
                "SELECT COUNT(*) FROM student_profile WHERE full_name IN (?,?,?,?,?)",
                expected_names[1:],
            ).fetchone()[0]
            remaining += connection.execute(
                "SELECT COUNT(*) FROM task WHERE student_name IN (?,?,?,?,?)", expected_names[1:]
            ).fetchone()[0]
            require(remaining == 0, "synthetic_rows_remain_after_cleanup")
            return {"ok": True, "deleted_by_table": deleted, "remaining_roots": remaining}
        except Exception:
            connection.rollback()
            raise


def lightweight_app():
    sys.path.insert(0, str(APP))
    from flask import Flask

    from config import Config
    from models import db

    app = Flask("followup_catalog_live_smoke", root_path=str(APP))
    app.config.from_object(Config)
    require(
        app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///" + str(APP / "app.db"),
        "unexpected_database_configuration",
    )
    db.init_app(app)
    return app, db


def request(session, method, path, **kwargs):
    require(path.startswith("/") and not urlsplit(path).netloc, "nonlocal_request_refused")
    response = session.request(
        method, BASE_URL + path, timeout=120, allow_redirects=False, **kwargs
    )
    require(response.status_code == 200, f"http_{response.status_code}")
    return response


def signed_session(app, user_id, csrf):
    import requests

    serializer = app.session_interface.get_signing_serializer(app)
    require(serializer is not None, "session_serializer_unavailable")
    cookie = serializer.dumps({"_user_id": str(user_id), "_fresh": True, "task_planner_csrf": csrf})
    session = requests.Session()
    session.trust_env = False
    session.headers.update(
        {
            "Cookie": f"{app.config.get('SESSION_COOKIE_NAME', 'session')}={cookie}",
            "X-CSRF-Token": csrf,
            "Origin": BASE_URL,
        }
    )
    return session


def form_for(kind, item):
    selection = item["selection"]
    if "form" in selection:
        return dict(selection["form"])
    if kind == "listening_test":
        return {
            "source": "listening",
            "listening_resource_type": "cambridge_test",
            "listening_exercise_id": selection["test_id"],
            "listening_section_number": selection["section_number"],
        }
    return {
        "source": "listening",
        "listening_resource_type": "intensive",
        "listening_exercise_id": selection["exercise_id"],
        "listening_training_mode": "system",
    }


def verify_task(db, task_id, profile, actor_id, form, catalog_item):
    from models import PlanItem, Task
    from services import task_daily_resources as adapters
    from services import task_planner_resources as resources
    from services.exam_sprint_student import load_student_ninefen_listening

    db.session.expire_all()
    task = db.session.get(Task, task_id)
    require(
        task is not None and task.created_by == actor_id and task.student_name == profile.full_name,
        "created_task_ownership_mismatch",
    )
    item = db.session.get(PlanItem, task.plan_item_id)
    require(item is not None and item.plan.student_id == profile.id, "plan_item_ownership_mismatch")
    token = task.reading_access_token if task.reading_test_id else task.listening_access_token
    require(bool(token) and item.access_token == token, "task_plan_token_mismatch")
    expected = adapters.prepare_form(form)
    if expected["kind"] == "daily_generic":
        resource_type, resource_id, _metadata = expected["binding"]
        require(
            (item.resource_type, item.resource_id) == (resource_type, resource_id),
            "generic_binding_mismatch",
        )
        for key, value in expected["fields"].items():
            if key != "category":
                require(getattr(task, key) == value, "task_resource_fields_mismatch")
        if task.reading_test_id:
            payload = resources._reading_payload(task.reading_test_id)
            passage = next(
                row
                for row in payload["passages"]
                if int(row["passage"]) == task.reading_passage_number
            )
            quantity = sum(len(group.get("questions", [])) for group in passage["groups"])
        else:
            payload = load_student_ninefen_listening(APP, task.listening_exercise_id)
            quantity = sum(len(group.get("items", [])) for group in payload["groups"])
    elif expected["kind"] == "reading_passage":
        selection = expected["selection"]
        require(
            item.resource_type == "cambridge_reading_test"
            and item.resource_id == task.reading_test_id == selection["test_id"],
            "reading_binding_mismatch",
        )
        require(
            task.reading_passage_number == selection["passage_number"], "reading_scope_mismatch"
        )
        payload = resources._reading_payload(task.reading_test_id)
        passage = next(
            row for row in payload["passages"] if int(row["passage"]) == task.reading_passage_number
        )
        quantity = sum(len(group.get("questions", [])) for group in passage["groups"])
    elif expected["kind"] == "listening_test":
        require(
            item.resource_type == "cambridge_listening_test"
            and item.resource_id == task.listening_exercise_id == expected["selection"]["test_id"],
            "listening_binding_mismatch",
        )
        metadata = json.loads(item.resource_metadata)
        require(
            metadata["listening_section_number"] == expected["selection"]["section_number"],
            "section_scope_mismatch",
        )
        quantity = metadata["question_count"]
    else:
        require(
            item.resource_type == "intensive_listening"
            and item.resource_id
            == task.listening_exercise_id
            == expected["selection"]["exercise_id"],
            "intensive_binding_mismatch",
        )
        quantity = expected["metadata"]["segment_count"]
    expected_quantity = catalog_item.get("question_count", catalog_item.get("segment_count"))
    require(quantity == expected_quantity and quantity > 0, "assigned_quantity_mismatch")
    db.session.rollback()
    canonical = task.reading_test_id or task.listening_exercise_id
    require(
        (
            canonical.startswith("jfdr")
            if expected["kind"] in {"listening_test", "intensive"}
            else canonical.startswith("ninefen_")
        ),
        "unexpected_resource_family",
    )
    return {
        "binding": True,
        "token": True,
        "quantity": quantity,
        "canonical_resource": canonical,
        "section": (
            json.loads(task.question_ids).get("listening_section_number")
            if task.question_ids
            else None
        ),
    }


def main():
    global BASE_URL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--cleanup-only", action="store_true")
    parser.add_argument("--base-url", choices=("http://127.0.0.1:5002", "https://studytracker.xin"))
    args = parser.parse_args()
    if args.base_url:
        BASE_URL = args.base_url
    require(
        Path.cwd().resolve() == APP and bool(re.fullmatch(r"[a-f0-9]{40}", args.expected_head)),
        "wrong_worktree_or_head_format",
    )
    directory = args.backup_dir
    require(
        directory.is_absolute() and BACKUPS.resolve() in directory.resolve().parents,
        "invalid_private_backup_directory",
    )
    if args.cleanup_only:
        require(not args.apply, "conflicting_modes")
        journal = json.loads((directory / "journal.json").read_text())
        result = cleanup(APP / "app.db", journal, directory / "before.db")
        private_json(directory / "cleanup.json", result)
        print(json.dumps(result, sort_keys=True))
        return 0
    require(not directory.exists(), "backup_directory_already_exists")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=APP, text=True).strip()
    require(head == args.expected_head, "deployed_head_mismatch")
    require(
        subprocess.run(["git", "diff", "--quiet"], cwd=APP).returncode == 0
        and subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=APP).returncode == 0,
        "tracked_production_changes",
    )
    app, db = lightweight_app()
    import requests

    from models import StudentProfile, User
    from models_followup import FollowupStudent
    from services import task_planner_resources as resources
    from services.task_date_gate import beijing_today

    public = {"head": head, "applied": False, "catalogs": {}, "cases": []}
    with app.app_context():
        for label, kind, filters in CASES:
            result = resources.catalog(kind, {**filters, "limit": 1})
            public["catalogs"][label] = result["total"]
            require(result["total"] > 0, "catalog_empty_" + label)
        db.session.remove()
        db.engine.dispose()
    with requests.Session() as health:
        health.trust_env = False
        request(health, "GET", "/login")
    if not args.apply:
        public["ok"] = True
        print(json.dumps(public, sort_keys=True))
        return 0

    os.umask(0o077)
    directory.mkdir(mode=0o700)
    backup_path = directory / "before.db"
    with (
        contextlib.closing(connect(APP / "app.db", readonly=True)) as source,
        contextlib.closing(sqlite3.connect(backup_path)) as backup,
    ):
        source.backup(backup)
        require(
            backup.execute("PRAGMA quick_check").fetchone()[0] == "ok", "backup_integrity_failure"
        )
    os.chmod(backup_path, 0o600)
    public["backup_sha256"] = file_sha(backup_path)
    public["backup_dir"] = str(directory)
    journal = {
        "nonce": secrets.token_hex(12),
        "head": head,
        "users": {},
        "profiles": {},
        "task_ids": [],
    }
    private_json(directory / "journal.json", journal)
    sessions = []
    failure = None
    try:
        with app.app_context():
            identifiers = names(journal["nonce"])
            actors = [
                User(
                    username=value,
                    display_name="临时验收账号",
                    password_hash="!" + secrets.token_urlsafe(32),
                    role="assistant" if index == 0 else "student",
                    is_active=True,
                )
                for index, value in enumerate(identifiers)
            ]
            db.session.add_all(actors)
            db.session.flush()
            profiles = [
                StudentProfile(
                    user_id=user.id, full_name=user.username, primary_teacher_id=actors[0].id
                )
                for user in actors[1:]
            ]
            db.session.add_all(profiles)
            db.session.flush()
            db.session.add_all(
                [
                    FollowupStudent(student_id=profile.id, updated_by=actors[0].id)
                    for profile in profiles
                ]
            )
            journal["users"] = {user.username: user.id for user in actors}
            journal["profiles"] = {profile.full_name: profile.id for profile in profiles}
            private_json(directory / "journal.json", journal)
            db.session.commit()
            actor_id = actors[0].id
            profile_ids = [profile.id for profile in profiles]
            student_ids = [user.id for user in actors[1:]]
            today = beijing_today().isoformat()
            db.session.remove()
        staff = signed_session(app, actor_id, secrets.token_urlsafe(24))
        sessions.append(staff)
        for index, (label, kind, filters) in enumerate(CASES):
            catalog = request(
                staff,
                "GET",
                "/api/task-planner/catalog",
                params={"kind": kind, "limit": 1, **filters},
            ).json()
            require(catalog.get("ok") and catalog.get("items"), "live_catalog_empty_" + label)
            choice = catalog["items"][0]
            if label.startswith("jfdr"):
                require(choice["id"].startswith("jfdr"), "jfdr_catalog_returned_wrong_family")
            form = form_for(kind, choice)
            row = {
                "id": "smoke_" + journal["nonce"] + "_" + str(index),
                "action": "new",
                "student_id": profile_ids[index],
                "date": today,
                "minutes": choice.get("planned_minutes", 20),
                "note": "临时生产验收；完成后删除",
                "form": form,
            }
            preview = request(
                staff, "POST", "/api/followup/assign/preview", json={"rows": [row]}
            ).json()
            private_json(directory / f"{label}-preview.json", preview)
            require(
                preview.get("ok")
                and len(preview.get("rows", [])) == 1
                and preview["rows"][0]["status"] == "ok",
                "preview_refused_" + label,
            )
            committed = request(
                staff,
                "POST",
                "/api/followup/assign/commit",
                json={
                    "rows": [row],
                    "fingerprints": {row["id"]: preview["rows"][0]["fingerprint"]},
                },
            ).json()
            private_json(directory / f"{label}-commit.json", committed)
            require(
                committed.get("ok")
                and len(committed.get("results", [])) == 1
                and committed["results"][0]["status"] == "published",
                "commit_refused_" + label,
            )
            task_id = committed["results"][0]["task_id"]
            journal["task_ids"].append(task_id)
            private_json(directory / "journal.json", journal)
            with app.app_context():
                profile = db.session.get(StudentProfile, profile_ids[index])
                verified = verify_task(db, task_id, profile, actor_id, form, choice)
                db.session.remove()
            student = signed_session(app, student_ids[index], secrets.token_urlsafe(24))
            sessions.append(student)
            tasks = request(student, "GET", "/api/practice/tasks").json()
            require(tasks.get("ok") and tasks.get("verified"), "student_not_verified")
            rows = [item for group in tasks["groups"].values() for item in group]
            require(
                len(rows) == 1 and rows[0]["id"] == task_id and rows[0].get("can_write"),
                "student_task_visibility_mismatch",
            )
            page = request(student, "GET", rows[0]["url"])
            require(
                "text/html" in page.headers.get("Content-Type", "") and len(page.content) > 500,
                "student_page_invalid",
            )
            public["cases"].append(
                {
                    "case": label,
                    "catalog_choice": choice["id"],
                    "catalog_total": catalog["total"],
                    "published": True,
                    "student_page_http": 200,
                    **verified,
                }
            )
        public["applied"] = True
    except Exception as error:
        failure = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        public["error"] = failure
    finally:
        for session in sessions:
            session.close()
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
        try:
            public["cleanup"] = cleanup(APP / "app.db", journal, backup_path)
            private_json(directory / "cleanup.json", public["cleanup"])
        except Exception as error:
            public["cleanup"] = {
                "ok": False,
                "error": str(error) if isinstance(error, RuntimeError) else type(error).__name__,
            }
            failure = failure or "cleanup_requires_private_journal_recovery"
        public["ok"] = failure is None and len(public["cases"]) == 5 and public["cleanup"]["ok"]
        private_json(directory / "summary.json", public)
    print(json.dumps(public, indent=2, sort_keys=True))
    return 0 if public["ok"] else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": (
                        str(error) if isinstance(error, RuntimeError) else type(error).__name__
                    ),
                }
            )
        )
        raise SystemExit(2) from None
