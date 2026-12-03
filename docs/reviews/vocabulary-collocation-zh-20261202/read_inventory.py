"""Read only vocabulary counts and the reported headword; no application import."""
import json
import subprocess
from pathlib import Path

REMOTE = r'''
import json, sqlite3
from contextlib import closing
from pathlib import Path
path=Path('/root/apps/studytracker/app.db')
with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as c:
 c.row_factory=sqlite3.Row
 columns=[r['name'] for r in c.execute('PRAGMA table_info(dictation_word)')]
 counts=c.execute("SELECT COUNT(*),SUM(CASE WHEN trim(coalesce(w.usage_pattern,''))<>'' THEN 1 ELSE 0 END) FROM dictation_word w JOIN dictation_book b ON w.book_id=b.id WHERE b.is_deleted=0").fetchone()
 rows=c.execute("SELECT w.id,w.book_id,w.word,w.accepted_answers,w.translation,w.core_meaning_zh,w.usage_pattern FROM dictation_word w JOIN dictation_book b ON w.book_id=b.id WHERE b.is_deleted=0 AND lower(w.word) IN ('reserve','v. reserve','n. reserve')").fetchall()
 print(json.dumps({'database':str(path),'active_words':counts[0],'with_usage_pattern':counts[1],'has_glosses_column':'usage_pattern_glosses_json' in columns,'reserve_rows':[dict(r) for r in rows]},ensure_ascii=False))
'''
if __name__ == '__main__':
    result = subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','aliyun-server','python3 -'],input=REMOTE,text=True,capture_output=True,check=True)
    data = json.loads(result.stdout)
    (Path(__file__).parent / 'production-word-inventory.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print({key:value for key,value in data.items() if key!='reserve_rows'})
