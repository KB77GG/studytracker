"""Read-only deployed code, runtime, public assets, schema and sample check."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REMOTE = r"""
import ast,hashlib,json,sqlite3,subprocess,sys,urllib.request,urllib.error
from pathlib import Path
from contextlib import closing
root=Path('/root/apps/studytracker')
sys.path.insert(0,str(root))
from services.vocabulary_collocation_glosses import display_items,FIELD
expected=__EXPECTED__
checks=[]
def check(name,actual,wanted=True):
 checks.append({'name':name,'ok':actual==wanted,'actual':actual,'expected':wanted})
def cmd(*args):return subprocess.check_output(args,cwd=root,text=True).strip()
check('head',cmd('git','rev-parse','HEAD'),expected['head'])
check('tracked_clean',cmd('git','status','--porcelain','--untracked-files=no'),'')
for name,digest in expected['files'].items():
 check('sha:'+name,hashlib.sha256((root/name).read_bytes()).hexdigest(),digest)
for prop,wanted in [('ActiveState','active'),('SubState','running'),('NRestarts','0')]:
 check(prop,cmd('systemctl','show','studytracker','-p',prop,'--value'),wanted)
pid=cmd('systemctl','show','studytracker','-p','MainPID','--value')
check('gunicorn_workers',sum('gunicorn' in line for line in cmd('ps','--ppid',pid,'-o','args=').splitlines()),1)
settings={}
for node in ast.parse((root/'gunicorn.conf.py').read_text()).body:
 if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
  try:settings[node.targets[0].id]=ast.literal_eval(node.value)
  except (ValueError,TypeError):pass
for key,wanted in [('workers',1),('threads',6),('worker_class','gthread')]:check(key,settings.get(key),wanted)
check('port_5002','5002' in str(settings.get('bind')))
for host in ['http://127.0.0.1:5002','https://studytracker.xin']:
 for path,wanted in [('/login',200),('/practice',200),('/api/practice/vocabulary/tasks/0/state',401)]+[(p,200) for p in expected['assets']]:
  try:r=urllib.request.urlopen(host+path,timeout=20)
  except urllib.error.HTTPError as error:r=error
  body=r.read()
  check(host+path+':status',r.status,wanted)
  if path in expected['assets']:check(host+path+':sha',hashlib.sha256(body).hexdigest(),expected['files'][path[1:]])
  if path.startswith('/api/'):check(host+path+':no_store','no-store' in r.headers.get('Cache-Control',''))
with closing(sqlite3.connect('file:/root/apps/studytracker/app.db?mode=ro',uri=True)) as conn:
 conn.row_factory=sqlite3.Row
 check('schema_column',FIELD in {row['name'] for row in conn.execute('PRAGMA table_info(dictation_word)')})
 if expected['samples']:
  for key in [1388,2755,11224,14079]:
   row=dict(conn.execute('SELECT * FROM dictation_word WHERE id=?',(key,)).fetchone())
   check('reserve_display_'+str(key),len(display_items(row)),3)
result={'ok':all(c['ok'] for c in checks),'checks':checks,'started_at':cmd('systemctl','show','studytracker','-p','ExecMainStartTimestamp','--value')}
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(0 if result['ok'] else 1)
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", required=True)
    parser.add_argument("--samples", action="store_true")
    args = parser.parse_args()
    files = [
        item["path"]
        for item in json.loads(
            (
                ROOT / "docs/reviews/vocabulary-collocation-zh-20261202/product-manifest.json"
            ).read_text()
        )["products"]
    ]
    files.append("config.py")
    expected = {
        "head": args.head,
        "samples": args.samples,
        "files": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files},
        "assets": [
            "/static/js/practice_vocabulary_render_details.js",
            "/static/css/practice_vocabulary.css",
            "/static/js/vocabulary_collocation_editor.js",
            "/static/css/vocabulary_collocation_editor.css",
        ],
    }
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "aliyun-server", "python3 -"],
        input=REMOTE.replace("__EXPECTED__", repr(expected)),
        text=True,
        capture_output=True,
    )
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr)
    raise SystemExit(result.returncode)
