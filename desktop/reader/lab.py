"""Offline host with synthetic grants. Host controls are never exposed as routes."""

import json
import sqlite3
import sys
import tempfile
import time
from contextlib import ExitStack, closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from api.reading_study_glossary import resolve_role
from services.reading_study_task_resources import _encoded, _snapshot

from .library import CLIENTS, Grant, Library, Login
from .progress import Progress
from .service import create_app
from .source import Source, content_hash


def edition(name):
    item = json.loads((HERE / "island.json").read_text())
    return analysis_row(item, name)


def analysis_row(item, name="original"):
    for row in item["sentences"]:
        for part in row["structure"]:
            role = resolve_role(part["role"])
            part.update(concept=role["concept"], label_zh=role["zh"], label_en=role["en"])
    first = item["sentences"][0]
    if name == "translation":
        first["translation"] = "潮水退去，一条窄路把岛上的图书馆与村庄连在一起。"
    elif name == "points":
        first["difficult_points"][0] = "At low tide 是前置的时间状语，表示潮位最低的时候。"
    elif name == "long":
        item["sentences"] = [
            dict(row, id=f"{letter}{i}", paragraph_label=letter, sentence_index=j * 4 + i)
            for j, letter in enumerate("ABCDEFGHIJKLMNOPQRST")
            for i, row in enumerate(item["sentences"], 1)
        ]
    elif name != "original":
        raise ValueError(name)
    fields = {k: v for k, v in item.items() if k != "sentences"}
    return dict(
        fields,
        status="ready",
        content_hash=content_hash(item),
        sentence_count=len(item["sentences"]),
        payload_json=_encoded(item),
    )


def snapshot(row):
    return _snapshot(SimpleNamespace(**row))


def seed(row, tasks):
    return seed_many([row], tasks)


def seed_many(rows, tasks):
    # Build and discard the writer before any client exists.
    with closing(sqlite3.connect(":memory:")) as writer:
        writer.executescript("""
            CREATE TABLE reading_passage_analysis(passage_id PRIMARY KEY, test_id, source_kind,
                passage_title, payload_json, schema_version, generation_standard, difficulty,
                sentence_count, content_hash, status);
            CREATE TABLE task(id INTEGER PRIMARY KEY, owner, status, cancelled_at,
                grading_mode, question_ids, expires, teacher_note);
            CREATE TABLE attempts(answer, skip, completed);
            CREATE TABLE favorites(sentence);
        """)
        writer.executemany(
            """INSERT INTO reading_passage_analysis VALUES(:passage_id,:test_id,:source_kind,
                :passage_title,:payload_json,:schema_version,:generation_standard,:difficulty,
                :sentence_count,:content_hash,:status)""",
            rows,
        )
        writer.executemany(
            """INSERT INTO task VALUES(:id,:owner,:status,:cancelled_at,:grading_mode,
                :question_ids,:expires,'PRIVATE_SENTINEL')""",
            tasks,
        )
        writer.commit()
        return writer.serialize()


def readonly(image, *, excerpts=False):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.deserialize(image)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")

    def authorize(op, table, column, *_):
        if (
            op == sqlite3.SQLITE_SELECT
            or (excerpts and op == sqlite3.SQLITE_FUNCTION and column == "json_extract")
            or (
                op == sqlite3.SQLITE_READ
                and table in {"reading_passage_analysis", "task"}
                and column != "teacher_note"
            )
            or (op == sqlite3.SQLITE_PRAGMA and table == "query_only" and column is None)
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    db.set_authorizer(authorize)
    return db


class Host(ExitStack):
    def client(self, lang):
        return self.apps[lang].test_client(use_cookies=False)

    def login(self, lang, account):
        with self.library.lock:
            self.library.tickets.pop(lang, None)
            self.library.sessions[lang] = (
                Login(account, CLIENTS[lang], lang, self.until) if account is not None else None
            )

    def allow(self, lang, allowed):
        with self.library.lock:
            self.library.tickets.pop(lang, None)
            self.library.enabled[lang] = allowed

    def exam(self, account, running):
        with self.library.lock:
            self.library.availability[account] = "exam" if running else "study"
            for lang, login in self.library.sessions.items():
                if login and login.account == account:
                    self.library.tickets.pop(lang, None)


class Lab(Host):
    """One in-process host with two independent, trusted Flask clients."""

    def __init__(self):
        super().__init__()
        self.path = Path(self.enter_context(tempfile.TemporaryDirectory())) / "desk.sqlite"
        self.library = Library(Progress(self.path))
        self.until = int(time.time()) + 3600
        self.rows = {name: edition(name) for name in ("original", "translation", "points")}
        original = snapshot(self.rows["original"])
        self.tasks = [
            dict(
                id=number,
                owner=owner,
                status="pending",
                cancelled_at=None,
                grading_mode="reading_study",
                question_ids=_encoded(original),
                expires=self.until,
            )
            for number, owner in ((101, "a"), (102, "a"), (201, "b"))
        ]
        for account, number in (("a", 101), ("b", 201)):
            self.library.availability[account] = "study"
            for lang, channel in CLIENTS.items():
                for scope, task in (("free", None), ("task", number)):
                    self.library.grants[account, lang, scope] = Grant(
                        account,
                        channel,
                        lang,
                        scope,
                        original["passage_id"],
                        original["snapshot_hash"],
                        self.until,
                        task,
                    )
        self.images = {name: self.make_source(row, self.tasks) for name, row in self.rows.items()}
        self.publish("original")
        self.apps = {}
        for lang in CLIENTS:
            self.allow(lang, True)
            self.login(lang, "a")
            self.apps[lang] = create_app(self.library, lang, testing=True)

    def make_source(self, row, tasks):
        db = self.enter_context(closing(readonly(seed(row, tasks))))
        return Source(db, json.loads((HERE / "notes.json").read_text()))

    def grant(self, account, lang, scope, **fields):
        with self.library.lock:
            key = (account, lang, scope)
            self.library.grants[key] = replace(self.library.grants[key], **fields)
            ticket = self.library.tickets.get(lang)
            if ticket and ticket[1].account == account and ticket[1].scope == scope:
                self.library.tickets.pop(lang, None)

    def publish(self, name):
        with self.library.lock:
            if name == "long" and name not in self.images:
                self.rows[name] = edition(name)
                self.images[name] = self.make_source(self.rows[name], self.tasks)
            self.library.source = self.images[name]
            self.library.current = snapshot(self.rows[name])["snapshot_hash"]
            for account, lang, scope in self.library.grants:
                if scope == "free":
                    self.grant(account, lang, scope, version=self.library.current)
