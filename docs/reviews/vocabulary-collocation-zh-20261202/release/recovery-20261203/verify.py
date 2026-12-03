"""Read-only cumulative check of both fixed import journals and live display data."""

import subprocess

REMOTE = r"""
import hashlib,json,sqlite3,sys
from pathlib import Path
from contextlib import closing
sys.path.insert(0,'/root/apps/studytracker')
from services.vocabulary_collocation_glosses import FIELD,display_items,source_hash
base=Path('/root/backups/collocation-zh-20261203')
expected={};journals=[]
for path in (base/'reviewed-import.json',base/'recovery-20261203/reviewed-import.json'):
 raw=path.read_bytes();values=json.loads(raw)
 assert not (set(expected)&{r['id'] for r in values})
 expected.update({r['id']:r for r in values})
 journals.append({'file':path.name,'folder':path.parent.name,'count':len(values),'sha256':hashlib.sha256(raw).hexdigest()})
seen=set();mismatches=[];outside=[];books=set()
with closing(sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro',uri=True)) as conn:
 conn.row_factory=sqlite3.Row
 for item in conn.execute('SELECT id,book_id,word,accepted_answers,translation,core_meaning_zh,usage_pattern,'+FIELD+' FROM dictation_word ORDER BY id'):
  row=dict(item);key=row['id']
  if key in expected:
   seen.add(key);books.add(row['book_id']);value=expected[key]
   if row[FIELD]!=value['after'] or source_hash(row)!=value['source_sha256'] or not display_items(row):mismatches.append(key)
  elif row[FIELD] is not None:outside.append(key)
result={'ok':seen==set(expected) and not mismatches and not outside,'journals':journals,'expected_words':len(expected),'display_valid_words':len(seen)-len(mismatches),'books':len(books),'missing':sorted(set(expected)-seen),'mismatches':mismatches,'unexpected_newfield_rows':outside,'read_only':True}
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(0 if result['ok'] else 1)
"""


if __name__ == "__main__":
    result = subprocess.run(
        ["ssh", "aliyun-server", "/root/apps/studytracker/.venv/bin/python3 -"],
        input=REMOTE,
        text=True,
        capture_output=True,
    )
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr)
    raise SystemExit(result.returncode)
