#!/usr/bin/env python3
"""Back up the confirmed production SQLite file, then add only the attempt table.

Requires --apply. Uses SSH and Python standard library; no application import.
The backup stays private on the server. Output contains only release metadata.
"""

import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / "scripts/create_reading_study_attempt_table.py"

REMOTE = r"""
import base64, hashlib, json, os, sqlite3, subprocess
from datetime import datetime, timezone
from pathlib import Path
root = Path('/root/apps/studytracker')
db = root / 'app.db'
assert db.is_file()
assert sqlite3.sqlite_version_info >= (3, 24)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
assert not subprocess.check_output(['git', 'status', '--short', '--untracked-files=no'], cwd=root, text=True).strip()
os.umask(0o077)
archive = Path('/root/backups') / ('reading-study-20261209-' + datetime.now(timezone.utc).strftime('%H%M%S'))
archive.mkdir(mode=0o700)
source = sqlite3.connect('file:' + str(db) + '?mode=ro', uri=True, timeout=10)
backup_path = archive / 'app.db'
with sqlite3.connect(backup_path) as backup:
    source.backup(backup, pages=512, sleep=0.05)
    assert backup.execute('PRAGMA quick_check').fetchone() == ('ok',)
source.close()
os.chmod(backup_path, 0o600)
payload = base64.b64decode(PAYLOAD)
assert hashlib.sha256(payload).hexdigest() == EXPECTED_SHA
script = archive / 'create_reading_study_attempt_table.py'
script.write_bytes(payload)
os.chmod(script, 0o600)
subprocess.run(['python3', str(script), '--database', str(db), '--dry-run'], check=True, capture_output=True)
with sqlite3.connect(db) as conn:
    before = conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name='reading_study_sentence_attempt'").fetchall()
    assert not before, 'Attempt table already exists; inspect rather than guessing schema'
    phase1_before = conn.execute('SELECT COUNT(*) FROM reading_passage_analysis').fetchone()[0]
subprocess.run(['python3', str(script), '--database', str(db)], check=True, capture_output=True)
subprocess.run(['python3', str(script), '--database', str(db)], check=True, capture_output=True)
with sqlite3.connect('file:' + str(db) + '?mode=ro', uri=True) as conn, sqlite3.connect(':memory:') as expected:
    ns = {'__name__': 'migration_schema_verification'}
    exec(compile(payload, str(script), 'exec'), ns)
    for sql in ns['STATEMENTS']:
        expected.execute(sql)
    for query in ["PRAGMA table_info(reading_study_sentence_attempt)", "PRAGMA index_list(reading_study_sentence_attempt)", "PRAGMA foreign_key_list(reading_study_sentence_attempt)"]:
        assert conn.execute(query).fetchall() == expected.execute(query).fetchall(), query
    indexes = [row[1] for row in conn.execute('PRAGMA index_list(reading_study_sentence_attempt)')]
    for name in indexes:
        assert conn.execute('PRAGMA index_info(' + name + ')').fetchall() == expected.execute('PRAGMA index_info(' + name + ')').fetchall()
    rows = conn.execute('SELECT COUNT(*) FROM reading_study_sentence_attempt').fetchone()[0]
    assert rows == 0
    phase1_after = conn.execute('SELECT COUNT(*) FROM reading_passage_analysis').fetchone()[0]
    assert phase1_before == phase1_after
    assert conn.execute('PRAGMA quick_check').fetchone() == ('ok',)
result = dict(status='passed', production_head_before=head, database=str(db), backup=str(backup_path), backup_bytes=backup_path.stat().st_size, backup_permissions=oct(backup_path.stat().st_mode & 0o777), migration_sha256=EXPECTED_SHA, sqlite_version=sqlite3.sqlite_version, table='reading_study_sentence_attempt', attempt_rows=rows, phase1_rows_before=phase1_before, phase1_rows_after=phase1_after, indexes=indexes, schema_matches=True, dry_run=True, applied=True, repeat=True, quick_check='ok', completed_at_utc=datetime.now(timezone.utc).isoformat())
(archive / 'schema-result.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.apply:
        parser.error("--apply is required; this operation creates a private backup and a new table")
    payload = MIGRATION.read_bytes()
    script = (
        "PAYLOAD = " + repr(base64.b64encode(payload).decode()) + "\n"
        "EXPECTED_SHA = " + repr(hashlib.sha256(payload).hexdigest()) + "\n" + REMOTE
    )
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "aliyun-server", "python3 -"],
        input=script,
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(result.stdout)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
