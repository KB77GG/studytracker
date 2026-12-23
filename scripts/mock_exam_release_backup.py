#!/usr/bin/env python3
"""The backup before a release of the web mock exams, and what became of the scores since.

    .venv/bin/python scripts/mock_exam_release_backup.py make --database app.db --to FOLDER
    .venv/bin/python scripts/mock_exam_release_backup.py compare --database app.db --with FOLDER/app.db

``make`` copies the database as it is at one moment, while the site runs. It then reads the copy,
and fails unless SQLite finds it whole. ``compare`` names the sittings whose scores are no longer
those of the backup. Both open the database of the site read only. Standard library only. Prints
ids, numbers and scores: no names or answers. Exit status 1 means: stop and look.
"""

import argparse
import hashlib
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

SECTIONS = {"listening": "听力", "reading": "阅读"}
SCORES = ("correct", "total", "ielts_score")


def connect(path, still=False):
    """Read only. ``still``: a copy which nobody writes to, so SQLite puts no files beside it."""
    address = f"{path.resolve().as_uri()}?mode=ro{'&immutable=1' if still else ''}"
    return closing(sqlite3.connect(address, uri=True, timeout=30))


def tables(connection):
    found = connection.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'")
    return dict(found.fetchall())


def make(database, folder):
    """The lines to print, and whether the copy can be relied on."""
    folder.mkdir(mode=0o700, parents=True)
    copy = folder / "app.db"
    copy.touch(mode=0o600)
    try:
        with connect(database) as source, closing(sqlite3.connect(copy)) as target:
            source.backup(target)
            wanted = tables(source)
        with connect(copy, still=True) as connection:
            [found] = connection.execute("PRAGMA quick_check(1)").fetchone()
            whole = found == "ok" and tables(connection) == wanted
            sittings = "SELECT count(*) FROM mock_exam_session"
            [count] = connection.execute(sittings).fetchone()
    except sqlite3.DatabaseError as error:
        found, whole, count = str(error), False, 0
    if not whole:
        return [f"备份不可用，停下：{found}"], False
    digest = hashlib.sha256()
    with copy.open("rb") as file:
        while part := file.read(1 << 20):
            digest.update(part)
    return [
        f"ok  {copy}",
        f"{copy.stat().st_size / 1e6:.0f} MB，{len(wanted)} 张表，模考场次 {count} 场",
        f"sha256 {digest.hexdigest()}",
    ], True


def scores(database, still=False):
    """{sitting: (exam, {section: its score})} of every section which had one."""
    names = [f"{section}_{score}" for section in SECTIONS for score in SCORES]
    with connect(database, still) as connection:
        rows = connection.execute(f"SELECT id, exam_id, {', '.join(names)} FROM mock_exam_session")
        found = {}
        for sitting, exam, *values in rows:
            parts = zip(SECTIONS, (values[:3], values[3:]), strict=True)
            found[sitting] = exam, {k: tuple(v) for k, v in parts if v[1] is not None}
    return found


def compare(database, backup):
    now, lines = scores(database), []
    before = scores(backup, still=True)
    for sitting, (exam, sections) in before.items():
        _exam, current = now.get(sitting, (exam, {}))
        for section, old in sections.items():
            if (new := current.get(section)) != old:
                shown = "没有了" if new is None else "{}/{}，{} 分".format(*new)
                was = "{}/{}，{} 分".format(*old)
                where = f"考试 {exam} 场次 {sitting} {SECTIONS[section]}"
                lines.append(f"{where}：备份时 {was}，现在 {shown}")
    count = sum(len(sections) for _exam, sections in before.values())
    if not lines:
        return [f"备份里的 {count} 个成绩都没有变。"], True
    return [f"备份里有 {count} 个成绩，{len(lines)} 个变了：", *lines], False


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, option, note in (
        ("make", "--to", "a new folder for the copy"),
        ("compare", "--with", "the copy which was made then"),
    ):
        command = commands.add_parser(name)
        command.add_argument("--database", required=True, type=Path)
        command.add_argument(option, required=True, type=Path, dest="copy", help=note)
    args = parser.parse_args(arguments)
    if not args.database.is_file() or args.copy.exists() == (args.command == "make"):
        parser.error("no such database, or the folder for the copy is there already")
    lines, fine = (make if args.command == "make" else compare)(args.database, args.copy)
    print("\n".join(lines))
    return 0 if fine else 1


if __name__ == "__main__":
    sys.exit(main())
