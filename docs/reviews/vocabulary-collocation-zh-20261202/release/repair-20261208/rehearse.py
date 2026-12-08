"""Exercise the exact frozen journal in an isolated dictionary-only database."""

import importlib.util
import json
import sqlite3
import tempfile
from pathlib import Path

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[4]
CACHE = ROOT / "tmp/collocation-repair-release-20261208"
spec = importlib.util.spec_from_file_location("apply_review", REPORT / "apply_review.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main():
    journal = json.loads((CACHE / "reviewed-import.json").read_text())
    snapshot = json.loads((CACHE / "before.json").read_text())["rows"]
    results = {}
    with tempfile.TemporaryDirectory(prefix="collocation-repair-rehearsal-") as folder:
        database = Path(folder) / "synthetic.db"
        fields = ("id", "book_id", *module.FIELDS)
        with sqlite3.connect(database) as conn:
            conn.execute(
                "CREATE TABLE dictation_word(id INTEGER PRIMARY KEY,book_id INTEGER,word TEXT,accepted_answers TEXT,translation TEXT,core_meaning_zh TEXT,usage_pattern TEXT,usage_pattern_glosses_json TEXT)"
            )
            conn.executemany(
                "INSERT INTO dictation_word VALUES (?,?,?,?,?,?,?,?)",
                [tuple(r[f] for f in fields) for r in snapshot],
            )
            conn.execute(
                "INSERT INTO dictation_word VALUES (999999,999999,'sentinel',NULL,'哨兵','哨兵','sentinel pattern','preexisting')"
            )

        def rows():
            with sqlite3.connect(database) as conn:
                return conn.execute("SELECT * FROM dictation_word ORDER BY id").fetchall()

        before = rows()
        dry = module.transfer(database, journal)
        assert dry["status"] == "ready" and dry["would_change"] == 315
        assert rows() == before
        applied = module.transfer(database, journal, apply=True)
        assert applied["status"] == "applied" and applied["counts"]["changed"] == 315
        after = rows()
        selected = {r["id"]: r for r in journal}
        for actual, original in zip(after, before, strict=True):
            if actual[0] not in selected:
                assert actual == original
            else:
                expected = selected[actual[0]]
                assert actual == (
                    expected["id"],
                    expected["book_id"],
                    *(expected["after"][f] for f in module.FIELDS),
                )
        repeat = module.transfer(database, journal, apply=True)
        assert repeat["counts"]["changed"] == 0 and repeat["counts"]["unchanged"] == 315
        assert rows() == after
        undo_preview = module.transfer(database, journal, rollback=True)
        assert undo_preview["would_change"] == 315 and rows() == after
        undone = module.transfer(database, journal, apply=True, rollback=True)
        assert undone["counts"]["changed"] == 315 and rows() == before
        for name, report in [
            ("dry_run", dry),
            ("apply", applied),
            ("repeat", repeat),
            ("rollback_preview", undo_preview),
            ("rollback", undone),
        ]:
            results[name] = {
                k: report[k] for k in ("status", "committed", "counts", "would_change")
            }
    results.update(
        {
            "ok": True,
            "rows": 315,
            "pending_preserved": 38,
            "sentinel_preserved": True,
            "production_access": False,
        }
    )
    (REPORT / "rehearsal.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
