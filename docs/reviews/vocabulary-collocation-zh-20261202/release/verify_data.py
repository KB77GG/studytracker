"""Read-only verification of every imported translation and excluded row."""

import subprocess

REMOTE = r"""
import json,sqlite3,sys,hashlib
from contextlib import closing
from pathlib import Path
sys.path.insert(0,'/root/apps/studytracker')
from services.vocabulary_collocation_glosses import FIELD,display_items,source_hash
directory=Path('/root/backups/collocation-zh-20261203')
raw=(directory/'reviewed-import.json').read_bytes()
expected={r['id']:r for r in json.loads(raw)}
seen=set();mismatches=[];outside=[];display_count=0;books=set()
with closing(sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro',uri=True)) as conn:
 conn.row_factory=sqlite3.Row
 for item in conn.execute('SELECT id,book_id,word,accepted_answers,translation,core_meaning_zh,usage_pattern,'+FIELD+' FROM dictation_word ORDER BY id'):
  row=dict(item);key=row['id']
  if key in expected:
   seen.add(key);books.add(row['book_id']);value=expected[key]
   if row[FIELD]!=value['after'] or source_hash(row)!=value['source_sha256'] or not display_items(row):mismatches.append(key)
   else:display_count+=1
  elif row[FIELD] is not None:outside.append(key)
result={'ok':seen==set(expected) and not mismatches and not outside,'journal_sha256':hashlib.sha256(raw).hexdigest(),'expected_words':len(expected),'display_valid_words':display_count,'books':len(books),'missing':sorted(set(expected)-seen),'mismatches':mismatches,'unexpected_newfield_rows':outside,'read_only':True}
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(0 if result['ok'] else 1)
"""

if __name__ == "__main__":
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
        input=REMOTE,
        text=True,
        capture_output=True,
    )
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr)
    raise SystemExit(result.returncode)
