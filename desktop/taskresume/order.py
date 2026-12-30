"""Prove the last local assignment, independently of any login or grant."""

import hashlib
import json
import sqlite3
from contextlib import nullcontext

from resume.progress import intact


class History:
    """One live partition per language. All calls run under the host lock."""

    def __init__(self):
        self.disk = None
        self.version = None
        self.valid = None
        self.epoch = object()

    def close(self):
        if self.disk is not None:
            self.disk.close()
        self.disk = None
        self.version = None
        self.valid = None

    def connection(self, progress):
        if not progress.retained:
            if self.disk is not None:
                self.close()
            return progress.connection(timeout=1)
        progress.check_device()
        if self.disk is None:
            # data_version is comparable only on the SAME connection. Keep
            # no transaction open between requests, including during clear.
            self.disk = sqlite3.connect(
                progress.path.as_uri() + "?mode=ro", uri=True, timeout=1, check_same_thread=False
            )
        return nullcontext(self.disk)

    def observe(self, db):
        # The first SELECT has pinned this snapshot. Compare data_version
        # on the retained reader. In memory, total_changes can retire old
        # choices on edits but cannot prove an unchanged image (deserialize).
        if db is self.disk:
            version = (db, db.execute("PRAGMA data_version").fetchone()[0])
        else:
            version = (db, db.total_changes)
        if version != self.version:
            self.version = version
            self.epoch = object()
            self.valid = None


def _verified(db, seq, newest):
    # A contiguous suffix leaves no slot in which a later task could hide.
    # Repeated edits replace older seqs, so a gap needs the whole partition.
    count = db.execute("SELECT count(*) FROM recent WHERE seq>?", (seq,)).fetchone()[0]
    contiguous = count == newest - seq
    if contiguous:
        records = db.execute(
            """
            SELECT r.id,r.account,r.client,r.language,r.scope,r.passage,r.version,
                   r.current,r.revision,s.seq,i.digest
            FROM recent s LEFT JOIN reading r ON r.id=s.reading_id
            LEFT JOIN integrity i ON i.reading_id=r.id
            WHERE s.seq>? ORDER BY s.seq
            """,
            (seq,),
        )
        pages = db.execute(
            """
            SELECT p.reading_id,p.sentence,p.saved,p.analysis,p.translation,p.marks
            FROM recent s CROSS JOIN page p ON p.reading_id=s.reading_id
            WHERE s.seq>? ORDER BY s.seq,p.sentence
            """,
            (seq,),
        )
    else:
        # Require an exact one-to-one match. Missing children are caught by
        # the LEFT JOIN, surplus rows by comparing the table sizes.
        count, recent, digests = db.execute("""
            SELECT (SELECT count(*) FROM reading), (SELECT count(*) FROM recent),
                   (SELECT count(*) FROM integrity)
        """).fetchone()
        if count != recent or count != digests:
            return False
        records = db.execute("""
            SELECT r.id,r.account,r.client,r.language,r.scope,r.passage,r.version,
                   r.current,r.revision,s.seq,i.digest
            FROM reading r LEFT JOIN recent s ON s.reading_id=r.id
            LEFT JOIN integrity i ON i.reading_id=r.id ORDER BY r.id
        """)
        pages = db.execute("""
            SELECT reading_id,sentence,saved,analysis,translation,marks
            FROM page ORDER BY reading_id,sentence
        """)
    return _matches(records, pages, count, seq, 0 if contiguous else newest)


def _matches(records, pages, count, seq, minimum_edits):
    # Both cursors visit the same reading IDs in the same order. The separate
    # page scan never repeats the whole record for each marked sentence.
    encode = json.JSONEncoder(separators=(",", ":")).encode
    page = next(pages, None)
    edits = 0
    for row in records:
        rid, key = row[0], row[1:7]
        current, revision, number, digest = row[7:]
        if rid is None or number is None or digest is None:
            return False
        if type(revision) is not int or revision < 1 or number < 1:
            return False
        if number > seq and key[3] != "free":
            return False
        annotations = []
        while page is not None and page[0] == rid:
            annotations.append(page[1:])
            page = next(pages, None)
        # Match resume.progress.fingerprint's exact raw values, before any
        # truthiness conversion or JSON decoding of the marks.
        try:
            payload = encode([key, (rid, current, revision, number), annotations]).encode()
        except TypeError:  # a BLOB in a text or numeric field
            return False
        if hashlib.sha256(payload).hexdigest() != digest:
            return False
        count -= 1
        edits += revision
    # An unattached page (including NULL reading_id) cannot be consumed.
    # Each edit advances both revision and recent.seq. On the full scan,
    # too few edits can expose a missing task even if ALL its rows vanished.
    return count == 0 and page is None and edits >= minimum_edits


def latest(progress, history=None, *, on_invalid=None):
    connection = history.connection(progress) if history else progress.connection(timeout=1)
    with connection as db:
        if db.in_transaction:
            raise sqlite3.OperationalError("Cannot inspect uncommitted edits")
        with db:
            db.execute("BEGIN")
            return _latest(db, history, on_invalid)


def _latest(db, history, on_invalid=None):
    # Choose before testing permissions. Never substitute a runner-up.
    row = db.execute("""
        SELECT account,client,language,scope,passage,version,current,revision,seq
        FROM recent JOIN reading ON reading_id=reading.id
        WHERE scope!='free' ORDER BY seq DESC LIMIT 1
    """).fetchone()
    if history:
        history.observe(db)
    if not row:
        # No assignment is normal. A missing order row for an existing
        # assignment is not. The optional diagnostic never selects a grant.
        if on_invalid:
            missing = db.execute("""
                SELECT account,client,language,scope,passage,version
                FROM reading WHERE scope!='free' LIMIT 1
            """).fetchone()
            if missing:
                on_invalid(missing)
        return None
    record = _validated(db, history, row)
    if record is None and on_invalid:
        on_invalid(row[:6])
    return record


def _validated(db, history, row):
    high = db.execute("""
        SELECT seq, (SELECT max(seq) FROM recent) FROM sqlite_sequence WHERE name='recent'
    """).fetchmany(2)
    if len(high) != 1 or type(high[0][0]) is not int or high[0][0] != high[0][1]:
        return None
    newest = high[0][0]
    key, current, revision, seq = row[:6], row[6], row[7], row[8]
    if any(type(value) is not int or value < 1 for value in (revision, seq)):
        return None
    if not intact(db, key):
        return None
    if seq != newest:
        reusable = history is not None and history.disk is db
        valid = history.valid if reusable else None
        if valid is None:
            previous = db.text_factory
            db.text_factory = lambda raw: raw.decode("utf-8", "strict")
            try:
                valid = _verified(db, seq, newest)
            except UnicodeDecodeError:
                valid = False
            finally:
                db.text_factory = previous
            if reusable:
                history.valid = valid
        if not valid:
            return None
    return key, current, revision, seq
