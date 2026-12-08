"""Fetch only dictionary review rows and aggregate protection hashes over read-only SSH."""

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
REVIEW = ROOT / "docs/reviews/vocabulary-collocation-zh-20261202/repair-20261208/final-review.json"
REMOTE = r"""
import hashlib,json,sqlite3,subprocess
from pathlib import Path
root=Path('/root/apps/studytracker')
ids=__IDS__
selected=__SELECTED__
def run(*args):
 return subprocess.check_output(args,cwd=root,text=True).strip()
def digest(rows):
 h=hashlib.sha256()
 for row in rows:
  h.update(json.dumps(tuple(row),ensure_ascii=False,separators=(',',':')).encode())
  h.update(b'\n')
 return h.hexdigest()
with sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro',uri=True) as conn:
 conn.row_factory=sqlite3.Row
 conn.execute('PRAGMA query_only=ON')
 conn.execute('BEGIN')
 cols=[r['name'] for r in conn.execute('PRAGMA table_info(dictation_word)')]
 assert 'usage_pattern_glosses_json' in cols
 protected=[x for x in cols if x not in ('usage_pattern','usage_pattern_glosses_json')]
 quoted=','.join('"'+x.replace('"','""')+'"' for x in protected)
 protected_sha=digest(conn.execute('SELECT '+quoted+' FROM dictation_word ORDER BY id'))
 other_sha=digest(r for r in conn.execute('SELECT id,usage_pattern,usage_pattern_glosses_json FROM dictation_word ORDER BY id') if r['id'] not in selected)
 marks=','.join('?' for _ in ids)
 rows=[dict(r) for r in conn.execute('SELECT id,book_id,word,accepted_answers,translation,core_meaning_zh,usage_pattern,usage_pattern_glosses_json FROM dictation_word WHERE id IN ('+marks+') ORDER BY id',ids)]
 count=conn.execute('SELECT count(*) FROM dictation_word').fetchone()[0]
 translated=conn.execute('SELECT count(*) FROM dictation_word WHERE usage_pattern_glosses_json IS NOT NULL').fetchone()[0]
result={'rows':rows,'dictionary_count':count,'translated_count':translated,'protected_columns':protected,'protected_columns_sha256':protected_sha,'unselected_usage_and_gloss_sha256':other_sha,
 'runtime':{'head':run('git','rev-parse','HEAD'),'tracked_status':run('git','status','--porcelain','--untracked-files=no'),
 'active':run('systemctl','show','studytracker','-p','ActiveState','--value'),'substate':run('systemctl','show','studytracker','-p','SubState','--value'),
 'restarts':run('systemctl','show','studytracker','-p','NRestarts','--value'),'started_at':run('systemctl','show','studytracker','-p','ExecMainStartTimestamp','--value')},
 'read_only':True}
print(json.dumps(result,ensure_ascii=False,indent=2))
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Output exists")
    rows = json.loads(REVIEW.read_text())["rows"]
    ids = sorted(row["word_id"] for row in rows)
    selected = sorted(
        row["word_id"] for row in rows if row["processing_group"] != "pending_confirmation"
    )
    assert len(ids) == 353 and len(selected) == 315
    result = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "aliyun-server",
            "/root/apps/studytracker/.venv/bin/python3 -",
        ],
        input=REMOTE.replace("__IDS__", repr(ids)).replace("__SELECTED__", repr(selected)),
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    assert [row["id"] for row in data["rows"]] == ids
    assert data["runtime"]["active"] == "active"
    assert data["runtime"]["substate"] == "running"
    assert data["runtime"]["tracked_status"] == ""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    args.output.chmod(0o600)
    print(
        json.dumps(
            {k: v for k, v in data.items() if k not in ("rows", "protected_columns")},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
