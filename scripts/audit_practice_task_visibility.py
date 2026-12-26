"""Read-only audit: which tasks a student sees under the old name rule vs owner_filter.

Before W0-W3 a student saw every task whose student_name equalled their own name. Now a
task belongs to the student of its study plan, else to the bound practice_student_id,
else (legacy) to the only profile with that name. This script counts the differences.

Run it on a copy of the production database. On the server, scripts/check_practice_release.py
shows the same counts for the tasks of the last weeks.

    sqlite3 app.db ".backup /tmp/visibility-audit.db"
    python scripts/audit_practice_task_visibility.py /tmp/visibility-audit.db [--since 2026-09-01]

The file is opened read-only. What the rule reads is copied into memory in a few short reads,
never the answers, so a site at work is not kept waiting. Tables and columns that the deployed
schema adds later are added to the copy only. Output is aggregate counts. --ids N lists up to N
task ids per category for follow-up (no names).

It says whose a task will be, not whose it should be. Where students share a name, the old pages
gave every task to the first profile with that name.
"""

from __future__ import annotations

import argparse
import functools
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flask import Flask  # noqa: E402
from sqlalchemy.dialects import sqlite  # noqa: E402
from sqlalchemy.orm import joinedload, lazyload  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from models import (  # noqa: E402
    ListeningTestSubmission,
    PlanItem,
    PracticeRound,
    PracticeSubmissionAttempt,
    StudentProfile,
    StudyPlan,
    Task,
    db,
)
from services import practice_access  # noqa: E402

SAME = "unchanged: same single student"
NARROWED = "narrowed: shared name, now only the owning student"
MOVED = "moved: owner's name differs from task.student_name"
NOBODY = "nobody before or after"
HIDDEN = "hidden: "
SHARED = HIDDEN + "name shared by profiles in use"

# What practice_access reads of these: whose submission it was. Each is looked up by the first.
EVIDENCE = {
    PracticeSubmissionAttempt: ("task_id", "id"),
    PracticeRound: ("attempt_id", "student_id"),
    ListeningTestSubmission: ("task_id", "student_name"),
}


class Found(NamedTuple):
    """A task of a category, for whoever has to find out whose it should be. Never a name."""

    task: int
    date: str
    creator: int | None  # the account which assigned it
    plan: int | None
    owner: int | None  # the profile which has it by the new rule
    named: list  # the profiles in use which have the name on the task


def _memory_copy(path, days) -> sqlite3.Connection:
    memory = sqlite3.connect(":memory:", uri=True, check_same_thread=False, isolation_level=None)
    memory.execute("ATTACH ? AS site", (f"{Path(path).resolve().as_uri()}?mode=ro",))

    def present(table):
        return {row[1] for row in memory.execute(f"PRAGMA site.table_info({table.name})")}

    wanted = {
        Task: "WHERE (:since IS NULL OR date >= :since) AND (:until IS NULL OR date < :until)",
        PlanItem: "WHERE id IN (SELECT plan_item_id FROM main.task)",
        StudyPlan: "",
        StudentProfile: "",
    }
    for model, where in wanted.items():
        table = model.__table__
        there = present(table)
        if not there:
            raise SystemExit(f"table {table.name} is missing: is this the StudyTracker database?")
        name = table.name
        memory.execute(f"CREATE TABLE {name} AS SELECT * FROM site.{name} {where}", days)
        for column in table.columns:
            if column.name not in there:
                kind = column.type.compile(dialect=sqlite.dialect())
                memory.execute(f"ALTER TABLE {name} ADD COLUMN {column.name} {kind}")
    for model, columns in EVIDENCE.items():
        name, names = model.__table__.name, ", ".join(columns)
        memory.execute(f"CREATE TABLE {name} ({names})")
        if present(model.__table__):  # the practice rounds come with the release
            memory.execute(f"INSERT INTO {name} SELECT {names} FROM site.{name}")
        memory.execute(f"CREATE INDEX of_{name} ON {name} ({columns[0]})")
    memory.execute("DETACH site")
    return memory


def _hidden_reason(task: Task, profiles_by_id, shared) -> str:
    if task.practice_student_id is not None:
        bound = profiles_by_id.get(task.practice_student_id)
        if bound is None or bound.is_deleted:
            return HIDDEN + "bound to a missing or deleted profile"
    if task.plan_item_id is not None:
        item = task.plan_item
        if item is None:
            return HIDDEN + "plan link points to a missing plan item"
        if item.is_deleted:
            return HIDDEN + "plan item deleted"
        if item.plan is None or item.plan.is_deleted:
            return HIDDEN + "study plan missing or deleted"
        return HIDDEN + "study plan belongs to another or deleted student"
    if task.practice_student_id is not None:
        return HIDDEN + "bound to another student"
    return SHARED if shared else HIDDEN + "name shared with a deleted profile"


def audit(path, *, since: str | None = None, until: str | None = None, ids: int = 0) -> dict:
    """The tasks dated from ``since`` until the day before ``until``, both YYYY-MM-DD."""
    memory = _memory_copy(path, {"since": since, "until": until})
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite://",
        SQLALCHEMY_ENGINE_OPTIONS={"creator": lambda: memory, "poolclass": StaticPool},
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(app)
    with app.app_context():
        unique = functools.lru_cache(maxsize=None)(practice_access.unique_profile)
        original = practice_access.unique_profile
        practice_access.unique_profile = unique
        try:
            return _count(ids)
        finally:
            practice_access.unique_profile = original
            db.session.remove()
            memory.close()


def _count(ids):
    profiles = StudentProfile.query.all()
    by_id = {p.id: p for p in profiles}
    live_by_name = defaultdict(list)
    for profile in profiles:
        if not profile.is_deleted:
            live_by_name[profile.full_name].append(profile)
    plans = joinedload(Task.plan_item).joinedload(PlanItem.plan)
    query = Task.query.options(lazyload("*"), plans)
    categories, students, examples = Counter(), defaultdict(set), defaultdict(list)
    for task in query.yield_per(2000):
        before = {p.id for p in live_by_name.get(task.student_name, [])}
        candidates = set(before)
        if task.practice_student_id is not None:
            candidates.add(task.practice_student_id)
        if task.plan_item and task.plan_item.plan:
            candidates.add(task.plan_item.plan.student_id)
        owner = next(
            (pid for pid in sorted(candidates) if practice_access.owns(task, by_id.get(pid))),
            None,
        )
        if owner is not None and owner in before:
            category = SAME if len(before) == 1 else NARROWED
        elif owner is not None:
            category = MOVED
        elif before:
            category = _hidden_reason(task, by_id, len(before) > 1)
        else:
            category = NOBODY
        categories[category] += 1
        students[category].update(before | ({owner} if owner else set()))
        if len(examples[category]) < ids:
            plan = task.plan_item.plan_id if task.plan_item else None
            examples[category].append(
                Found(task.id, task.date, task.created_by, plan, owner, sorted(before))
            )
    return {
        "tasks": sum(categories.values()),
        "categories": dict(categories),
        "students": {key: len(value) for key, value in students.items()},
        "profiles": {key: sorted(value) for key, value in students.items()},
        "examples": dict(examples),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", help="a copy of the production SQLite file")
    parser.add_argument("--since", help="only tasks dated on or after YYYY-MM-DD")
    parser.add_argument("--ids", type=int, default=0, help="task ids to list per category")
    args = parser.parse_args(argv)
    report = audit(args.database, since=args.since, ids=args.ids)
    print(f"tasks checked: {report['tasks']}" + (f" (since {args.since})" if args.since else ""))
    for category, count in sorted(report["categories"].items(), key=lambda row: -row[1]):
        line = f"  {count:7d}  {category}  (students involved: {report['students'][category]})"
        print(line)
        if report["examples"].get(category):
            numbers = ", ".join(str(found.task) for found in report["examples"][category])
            print("           task ids: " + numbers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
