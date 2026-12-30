"""Local state only. A compare-and-swap covers the cursor and every sentence."""

import json
import sqlite3
from contextlib import closing


class Conflict(Exception):
    pass


class Invalid(Exception):
    pass


def blank():
    return {"saved": False, "marks": [], "analysis": True, "translation": False}


def apply(state, rows, event):
    action = event.get("action")
    target = event.get("id")
    keys = {"scope", "ticket", "revision", "id", "action"}
    if action == "mark":
        keys.add("word")
    if set(event) != keys or not isinstance(target, str) or target not in state["pages"]:
        raise Invalid
    if action == "select":
        state["current"] = target
        return
    if target != state["current"]:
        raise Conflict
    page = state["pages"][target]
    if action in ("saved", "translation", "analysis"):
        page[action] = not page[action]
    elif action == "clear":
        page["marks"] = []
    elif action == "mark":
        word = event["word"]
        sentence = next(row["sentence"] for row in rows if row["id"] == target)
        if type(word) is not int or not 0 <= word < len(sentence.split()):
            raise Invalid
        page["marks"] = sorted(set(page["marks"]) ^ {word})
    else:
        raise Invalid


class Progress:
    def connection(self, timeout=5):
        return closing(sqlite3.connect(self.path, timeout=timeout))

    def __init__(self, path):
        self.path = path
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reading(
                    id INTEGER PRIMARY KEY, account TEXT NOT NULL, client TEXT NOT NULL,
                    language TEXT NOT NULL, scope TEXT NOT NULL, passage TEXT NOT NULL,
                    version TEXT NOT NULL, current TEXT NOT NULL, revision INTEGER NOT NULL,
                    UNIQUE(account,client,language,scope,passage,version));
                CREATE TABLE IF NOT EXISTS page(
                    reading_id INTEGER REFERENCES reading(id), sentence TEXT NOT NULL,
                    saved INTEGER NOT NULL, analysis INTEGER NOT NULL,
                    translation INTEGER NOT NULL, marks TEXT NOT NULL,
                    PRIMARY KEY(reading_id,sentence));
            """)

    @staticmethod
    def _load(db, key, rows):
        stored = db.execute(
            """SELECT id,current,revision FROM reading WHERE account=? AND client=?
                AND language=? AND scope=? AND passage=? AND version=?""",
            key,
        ).fetchone()
        pages = {row["id"]: blank() for row in rows}
        if not stored:
            return None, 0, {"current": rows[0]["id"], "pages": pages}
        rid, current, revision = stored
        for sid, saved, analysis, translation, marks in db.execute(
            "SELECT sentence,saved,analysis,translation,marks FROM page WHERE reading_id=?", (rid,)
        ):
            pages[sid] = {
                "saved": bool(saved),
                "analysis": bool(analysis),
                "translation": bool(translation),
                "marks": json.loads(marks),
            }
        return rid, revision, {"current": current, "pages": pages}

    def read(self, key, rows):
        with self.connection() as db, db:
            db.execute("BEGIN")
            _, revision, state = self._load(db, key, rows)
            return {"revision": revision, "state": state}

    @staticmethod
    def _next_id(db):
        # NULL preserves SQLite's original automatic allocation.
        return None

    def change(self, key, rows, event, recheck, *, focus=None, prepare=None):
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rid, revision, state = self._load(db, key, rows)
            if type(event.get("revision")) is not int or revision != event["revision"]:
                raise Conflict
            # A review opens without writing. Only the issuing host may supply
            # its temporary cursor. Test the actual bookmark or word in this
            # same write transaction, before applying even a select action.
            if focus is not None:
                if revision != focus.revision or not focus.present(state["pages"][focus.sid]):
                    raise Conflict
                state["current"] = focus.sid
            apply(state, rows, event)
            if rid is None:
                rid = db.execute(
                    """INSERT INTO reading(id,account,client,language,scope,passage,version,current,revision)
                        VALUES(?,?,?,?,?,?,?,?,1)""",
                    (self._next_id(db), *key, state["current"]),
                ).lastrowid
            else:
                db.execute(
                    "UPDATE reading SET current=?,revision=revision+1 WHERE id=?",
                    (state["current"], rid),
                )
            if event["action"] != "select":
                page = state["pages"][event["id"]]
                db.execute(
                    "INSERT OR REPLACE INTO page VALUES(?,?,?,?,?,?)",
                    (
                        rid,
                        event["id"],
                        page["saved"],
                        page["analysis"],
                        page["translation"],
                        json.dumps(page["marks"]),
                    ),
                )
            # An optional review projection must see this transaction's own
            # writes. Any error (including the final grant check) rolls it back.
            if prepare is not None:
                prepare(db, revision + 1, state)
            # If the session expired while SQLite waited, roll the whole edit back.
            recheck()
            return {"revision": revision + 1, "state": state}
