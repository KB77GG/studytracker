"""Order successful edits, including edits to older rows, in the reader's transaction."""

from reader.progress import Conflict, Progress

from .collection import Mark, paginate

SAVED = """SELECT p.sentence, r.revision FROM reading r JOIN page p ON r.id=p.reading_id
           WHERE r.account=? AND r.client=? AND r.language=? AND r.scope=?
             AND r.passage=? AND r.version=? AND r.revision>0 AND p.saved=1"""


class ShelfProgress(Progress):
    def __init__(self, path):
        super().__init__(path)
        with self.connection() as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS recent(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    reading_id INTEGER UNIQUE NOT NULL REFERENCES reading(id));
                CREATE TRIGGER IF NOT EXISTS start_reading AFTER INSERT ON reading
                BEGIN
                    INSERT OR REPLACE INTO recent(reading_id) VALUES(NEW.id);
                END;
                CREATE TRIGGER IF NOT EXISTS revisit AFTER UPDATE OF revision ON reading
                BEGIN
                    INSERT OR REPLACE INTO recent(reading_id) VALUES(NEW.id);
                END;
            """)

    def positions(self, entries):
        # Only probe validated keys. No other user's rows, hidden resources or stale
        # editions compete for resume. No page annotations are needed for a shelf.
        positions = {}
        latest = 0
        resume = None
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            for grant, view in entries:
                record = db.execute(
                    """SELECT current, seq FROM reading LEFT JOIN recent ON reading_id=reading.id
                       WHERE account=? AND client=? AND language=? AND scope=?
                           AND passage=? AND version=? AND revision>0""",
                    grant.key,
                ).fetchone()
                if not record:
                    continue
                current, seq = record
                for i, sid in enumerate(view.ids, 1):
                    if sid == current:
                        positions[grant.passage] = i
                        if seq and seq > latest:
                            latest, resume = seq, grant.passage
                        break
        return positions, resume

    def saved_page(self, entries, number):
        def ordered(db):
            for grant, meta in entries:
                saved = dict(db.execute(SAVED, grant.key))
                if saved:
                    for position, sid in enumerate(meta.ids, 1):
                        if sid in saved:
                            yield Mark(grant, sid, position, saved[sid])

        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            return paginate(ordered(db), number)

    def confirm(self, marks):
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            for mark in marks:
                where = SAVED + " AND p.sentence=? AND r.revision=?"
                if not db.execute(where, (*mark.grant.key, mark.sid, mark.revision)).fetchone():
                    raise Conflict
