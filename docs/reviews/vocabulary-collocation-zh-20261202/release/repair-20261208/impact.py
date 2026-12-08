"""Read-only production planner impact inventory; no application imports or PII.

Run with the project Python. Only the local impact.json is written. The remote
process opens SQLite with mode=ro and query_only, reads material coordinates and
prepared resources, and emits aggregate counts plus material ranges/word IDs.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_REVIEW = (
    Path("/Users/zhouxin/.codex/worktrees/vocabulary-collocation-zh-20261202/studytracker")
    / "docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/final-review.json"
)

REMOTE = r"""
import json, sqlite3, hashlib
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone

targets = {r['word_id']: r for r in TARGETS}
active_states = {'draft', 'ready', 'blocked', 'failed'}
terminal_states = {'published', 'cancelled'}
invalid_active = 0
invalid_cancelled = 0
unexpected_status = 0
ranges = {}
intersections = Counter()
dictation_counts = Counter()
all_unpublished_counts = Counter()
with closing(sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro', uri=True)) as conn:
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA query_only=ON')
    assert conn.execute('PRAGMA query_only').fetchone()[0] == 1
    # This read transaction provides a coherent inventory, not a write lock.
    conn.execute('BEGIN')
    prepared_tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND sql LIKE '%prepared_json%'"
    )]
    assert prepared_tables == ['task_planner_entry'], 'unexpected_prepared_resource_table'
    status_counts = {r[0]: r[1] for r in conn.execute(
        'SELECT status,count(*) FROM task_planner_entry GROUP BY status'
    )}
    placeholders = ','.join('?' for _ in targets)
    words = {r['id']: dict(r) for r in conn.execute(
        'SELECT id,book_id,sequence,usage_pattern FROM dictation_word WHERE id IN ('
        + placeholders + ')', tuple(targets)
    )}
    missing = sorted(set(targets) - set(words))
    changed_sources = sorted(k for k, w in words.items() if (
        w['book_id'] != targets[k]['book_id']
        or w['usage_pattern'] != targets[k]['usage_pattern_original']
    ))
    # No names, user/student IDs, planner IDs, notes, or dates are selected.
    rows = conn.execute(
        "SELECT status,kind,prepared_json,published_task_id IS NOT NULL AS linked "
        "FROM task_planner_entry WHERE status <> 'published'"
    )
    linked_unpublished = 0
    for row in rows:
        state = row['status']
        all_unpublished_counts[state] += 1
        linked_unpublished += int(row['linked'])
        if state not in active_states | terminal_states:
            unexpected_status += 1
        try:
            prepared = json.loads(row['prepared_json'])
            assert isinstance(prepared, dict)
            if row['kind'] != 'dictation' and prepared.get('kind') != 'dictation':
                continue
            dictation_counts[state] += 1
            selection = prepared['selection']
            book_id, start, end = (
                int(selection['book_id']), int(selection['word_start']), int(selection['word_end'])
            )
            assert 0 < start <= end and book_id > 0
        except (ValueError, TypeError, KeyError, AssertionError):
            if state in active_states:
                invalid_active += 1
            else:
                invalid_cancelled += 1
            continue
        matches = sorted(k for k, w in words.items() if (
            w['book_id'] == book_id and start <= w['sequence'] <= end
        ))
        if not matches:
            continue
        intersections[state] += 1
        key = (book_id, start, end)
        if key not in ranges:
            ranges[key] = {
                'book_id': book_id, 'word_start': start, 'word_end': end,
                'matching_word_ids': matches, 'entry_counts_by_status': Counter(),
            }
        ranges[key]['entry_counts_by_status'][state] += 1
    active_count = sum(status_counts.get(s, 0) for s in active_states)
    active_affected = sum(intersections.get(s, 0) for s in active_states)
    no_action = not (active_affected or invalid_active or unexpected_status or missing or changed_sources)
    output = {
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'read_only': True, 'sqlite_mode': 'ro', 'query_only': True,
        'application_imported': False, 'production_write_performed': False,
        'reviewed_english_revisions': len(targets), 'target_words_found': len(words),
        'missing_word_ids': missing, 'source_changed_word_ids': changed_sources,
        'prepared_resource_tables': prepared_tables,
        'planner_status_counts': status_counts,
        'unpublished_counts_by_status': dict(all_unpublished_counts),
        'unpublished_with_linked_task_count': linked_unpublished,
        'unpublished_dictation_counts_by_status': dict(dictation_counts),
        'active_unpublished_count': active_count,
        'intersections_by_status': dict(intersections),
        'active_affected_entry_count': active_affected,
        'invalid_active_prepared_count': invalid_active,
        'invalid_cancelled_prepared_count': invalid_cancelled,
        'unexpected_status_count': unexpected_status,
        'affected_material_ranges': [ranges[k] for k in sorted(ranges)],
        'requires_active_arrangement_refresh': not no_action,
        'conclusion': (
            'No active unpublished planner arrangement intersects this release; '
            'leave cancelled entries and published tasks unchanged.'
            if no_action else 'Review affected active arrangements or inventory conflicts before release.'
        ),
        'scope_note': (
            'Inventory at the read transaction time. Cancelled intersections are historical '
            'and do not require rewriting. No student identities or task details are emitted.'
        ),
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW)
    parser.add_argument("--output", type=Path, default=HERE / "impact.json")
    args = parser.parse_args()
    raw = args.review.read_bytes()
    review = json.loads(raw)
    rows = review["rows"] if isinstance(review, dict) else review
    targets = [
        {k: row[k] for k in ("word_id", "book_id", "usage_pattern_original")}
        for row in rows
        if row["processing_group"] == "english_revision"
    ]
    assert len(targets) == len({r["word_id"] for r in targets}) == 173
    program = "TARGETS = " + repr(targets) + "\n" + REMOTE
    process = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "aliyun-server",
            "/root/apps/studytracker/.venv/bin/python3 -",
        ],
        input=program,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if process.returncode:
        raise SystemExit("Read-only impact inventory failed; no report accepted.")
    result = json.loads(process.stdout)
    result["review_sha256"] = hashlib.sha256(raw).hexdigest()
    result["script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result["local_review_source"] = str(args.review.resolve())
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
