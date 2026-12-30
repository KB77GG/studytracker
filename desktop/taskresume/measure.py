"""Time Flask requests on a private retained device, counting SQL in a separate pass."""

import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)]
from resume.progress import fingerprint

from taskresume.test_taskresume import ShortcutTest, pick


def history(db, template, count, marks):
    """Synthetic past assignments. One edit and trigger per annotated sentence."""
    for i in range(count):
        key = (*template[:3], f"task:{1000 + i}", *template[4:])
        rid = db.execute("INSERT INTO reading VALUES(NULL,?,?,?,?,?,?,'s01',1)", key).lastrowid
        for n in range(1, marks + 1):
            sid = f"s{n:02d}"
            if n > 1:
                db.execute(
                    "UPDATE reading SET current=?,revision=revision+1 WHERE id=?", (sid, rid)
                )
            db.execute("INSERT INTO page VALUES(?,?,0,1,0,'[1]')", (rid, sid))
        db.execute("INSERT INTO integrity VALUES(?,?)", fingerprint(db, key))


def prepare(case, size, lang="zh", marks=2):
    case.login(lang=lang)
    case.choose("keep")
    grant, _ = case.lib.roster["a", lang][0]
    with closing(sqlite3.connect(case.lib.progress.path)) as db, db:
        history(db, grant.key, size - 2, marks)
    case.example()
    free = case.study()
    case.write(free, "select", id="s07")
    case.write(free, "select", id="s11")


def sample(case, collect):
    home = collect("home", case.catalog)
    case.assertEqual(home["taskResume"]["position"], 21)
    checked = collect("idle", lambda: case.post("/check", home))
    case.assertEqual(checked["taskResume"], home["taskResume"])
    book = collect("click", lambda: case.ok(case.client.post("/study", json=pick(home))))
    case.assertEqual(book["state"]["current"], "s21")


def measure(size, lang, marks):
    case = ShortcutTest()
    case.setUp()
    try:
        prepare(case, size, lang, marks)
        times = {name: [] for name in ("cold", "home", "idle", "click")}

        def timed(name, request):
            start = perf_counter_ns()
            result = request()
            times[name].append((perf_counter_ns() - start) / 1e6)
            return result

        for _ in range(3):
            case.restart()
            case.login(lang=lang)
            case.assertEqual(timed("cold", case.catalog)["taskResume"]["position"], 21)
        for _ in range(9):
            sample(case, timed)

        counts, sql = {}, Counter()
        connect = sqlite3.connect

        def traced(*args, **kwargs):
            db = connect(*args, **kwargs)
            db.set_trace_callback(lambda statement: sql.update([statement.split()[0].upper()]))
            return db

        def counted(name, request):
            sql.clear()
            result = request()
            counts[name] = sql["SELECT"], sql["PRAGMA"]
            return result

        case.restart()
        case.login(lang=lang)
        with patch.object(sqlite3, "connect", traced):
            case.assertEqual(counted("cold", case.catalog)["taskResume"]["position"], 21)
            sample(case, counted)
        for name, observations in times.items():
            print(
                lang,
                size,
                marks,
                name,
                *counts[name],
                len(observations),
                f"{median(observations):.3f}",
            )
    finally:
        case.tearDown()
        case.doCleanups()


if __name__ == "__main__":
    print("language records marks_per_archive action SELECT PRAGMA samples median_ms")
    for records in (10, 500, 5000):
        measure(records, "zh", 2)
    measure(1000, "en", 16)
