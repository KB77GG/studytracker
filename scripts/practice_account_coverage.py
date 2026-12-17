"""SQLite, aggregate-only student account audit. Default is an in-memory synthetic sample."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def summary(db):
    if db.execute("PRAGMA query_only").fetchone()[0] != 1:
        raise ValueError("a query-only SQLite connection is required")
    rows = db.execute("""
        WITH live AS (
            SELECT user_id, full_name, count(*) OVER (PARTITION BY full_name) names
            FROM student_profile WHERE is_deleted=0
        ), profiles AS (
            SELECT names, CASE
                WHEN l.user_id IS NULL THEN 'unbound'
                WHEN u.id IS NULL THEN 'missing_account'
                WHEN u.role IS NOT 'student' THEN 'wrong_role'
                WHEN u.is_active IS NOT 1 THEN 'inactive'
                WHEN u.password_hash='N/A' THEN 'no_web_password_na'
                WHEN coalesce(trim(u.password_hash),'')='' THEN 'no_web_password_empty'
                ELSE 'web_password_present' END AS state
            FROM live l LEFT JOIN user u ON u.id=l.user_id
        )
        SELECT count(*), count(*) FILTER(WHERE names>1),
            count(*) FILTER(WHERE state='unbound'),
            count(*) FILTER(WHERE state='missing_account'),
            count(*) FILTER(WHERE state='wrong_role'),
            count(*) FILTER(WHERE state='inactive'),
            count(*) FILTER(WHERE state='no_web_password_na'),
            count(*) FILTER(WHERE state='no_web_password_empty'),
            count(*) FILTER(WHERE state='web_password_present'),
            (SELECT count(*) FROM student_profile WHERE is_deleted=1),
            (SELECT count(*) FROM user WHERE role='student' AND is_active=1),
            (SELECT count(*) FROM user WHERE role='student' AND is_active IS NOT 1),
            (SELECT count(*) FROM user u WHERE role='student' AND is_active=1
                AND NOT EXISTS (SELECT 1 FROM live WHERE user_id=u.id))
        FROM profiles
    """).fetchone()
    keys = (
        "live_profiles duplicate_name_profiles unbound missing_account wrong_role inactive "
        "no_web_password_na no_web_password_empty web_password_present deleted_profiles "
        "active_student_accounts inactive_student_accounts active_students_without_live_profile"
    ).split()
    result = dict(zip(keys, rows, strict=True))
    result["active_bindings"] = sum(rows[6:9])
    for key in ("active_bindings", "web_password_present"):
        result[key + "_pct"] = round(result[key] * 100 / rows[0], 2) if rows[0] else None
    return result


def sample(db):
    db.executescript("""
        CREATE TABLE student_profile(user_id INTEGER, full_name TEXT, is_deleted INTEGER);
        CREATE TABLE user(id INTEGER, role TEXT, is_active INTEGER, password_hash TEXT);
        INSERT INTO user VALUES (1,'student',1,'synthetic'),(2,'student',1,'N/A'),
            (3,'student',0,'synthetic'),(4,'teacher',1,'synthetic'),(5,'student',1,'');
        INSERT INTO student_profile VALUES (1,'X',0),(2,'X',0),(3,'Y',0),(4,'Z',0),
            (NULL,'N',0),(99,'M',0),(5,'D',1);
    """)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readonly-copy", type=Path, help="explicitly authorized SQLite copy")
    copy = parser.parse_args().readonly_copy
    uri = copy.resolve(strict=True).as_uri() + "?mode=ro" if copy else ":memory:"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if not copy:
            sample(db)
        db.execute("PRAGMA query_only=ON")
        print(json.dumps(summary(db), indent=2))
