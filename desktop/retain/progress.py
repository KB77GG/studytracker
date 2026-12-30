"""One partition per sample and edition, with a volatile default work area."""

import sqlite3
from contextlib import closing, nullcontext

from reader.progress import Conflict
from resume.progress import Progress, intact

TABLES = ("page", "integrity", "recent", "reading", "sqlite_sequence")


def initialize(path):
    # Only a newly allocated device gets DDL. Never "repair" an existing file.
    Progress(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE preference (kept INTEGER PRIMARY KEY CHECK (kept=1))")


def preference(db):
    rows = db.execute("SELECT kept FROM preference").fetchall()
    if rows == [(1,)]:
        return True
    if rows or any(db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in TABLES):
        raise sqlite3.DatabaseError("Unconfirmed storage preference")
    return False


class Volatile(Progress):
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        try:
            super().__init__(None)
        except BaseException:
            self.db.close()
            raise

    def connection(self, timeout=5):
        return nullcontext(self.db)


def copy_study(source, target):
    # The reading insert trigger creates new ordering rows. Replace those
    # with the actual order (including revisits) before committing.
    for table in ("reading", "recent", "sqlite_sequence", "page", "integrity"):
        if table in ("recent", "sqlite_sequence"):
            target.execute(f"DELETE FROM {table}")
        rows = source.execute(f"SELECT * FROM {table}")
        params = ",".join("?" for _ in rows.description)
        target.executemany(f"INSERT INTO {table} VALUES({params})", rows)
        if (
            target.execute(f"SELECT count(*) FROM {table}").fetchone()
            != source.execute(f"SELECT count(*) FROM {table}").fetchone()
        ):
            raise sqlite3.DatabaseError("Incomplete copy")


class Partition(Progress):
    """All access is serialized by the host lock. No cached, durable login."""

    def __init__(self, path, failures, verify):
        self.path = path
        self.verify = verify
        self.failures = failures
        self.memory = None
        self.retained = None
        self.damaged = False

    def close(self):
        if self.memory is not None:
            self.memory.db.close()
            self.memory = None

    def check_device(self):
        try:
            self.verify()
        except (ValueError, OSError) as error:
            raise sqlite3.OperationalError("Device no longer available") from error

    def disk(self):
        self.check_device()
        return closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=1))

    def bind(self):
        with self.disk() as db, db:
            db.execute("BEGIN")
            retained = preference(db)
        if self.retained is not None and self.retained != retained:
            raise sqlite3.DatabaseError("Unexpected preference change")
        if not retained and self.memory is None:
            self.memory = Volatile()
        self.retained = retained
        self.damaged = False

    def connection(self, timeout=5):
        return self.disk() if self.retained else self.memory.connection()

    def usable(self, entries):
        # A word-context edit rechecks its listing inside change(). Read
        # that same uncommitted memory snapshot without a nested transaction.
        if self.memory and self.memory.db.in_transaction:
            valid = [(g, m) for g, m in entries if intact(self.memory.db, g.key)]
        else:
            valid = super().usable(entries)
        self.damaged |= len(valid) != len(entries)
        return valid

    def change(self, key, rows, event, recheck, **kwargs):
        def confirm():
            self.check_device()
            return recheck()

        return super().change(key, rows, event, confirm, **kwargs)

    def decide(self, lang, keep, recheck):
        if keep and self.retained:
            raise Conflict
        with self.disk() as db, db:
            db.execute("BEGIN IMMEDIATE")
            if preference(db) != self.retained:
                raise Conflict
            if keep:
                copy_study(self.memory.db, db)
                db.execute("INSERT INTO preference VALUES(1)")
            else:
                # This file belongs solely to this student and language. No
                # joins to reading, current permissions or the active edition.
                for name in (*TABLES, "preference"):
                    db.execute(f"DELETE FROM {name}")
            if preference(db) != keep or lang in self.failures:
                raise sqlite3.OperationalError("Storage change failed")
            self.check_device()
            recheck()
        # The transaction has committed. A fresh volatile workspace is created
        # lazily on the next request. No command can race this switch.
        self.retained = keep
        self.close()
