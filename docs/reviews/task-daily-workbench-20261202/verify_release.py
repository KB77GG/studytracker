"""Read-only release check. Never imports the app, opens DBs or sends POSTs."""

import argparse
import hashlib
import subprocess
from pathlib import Path

FILES = [
    "api/__init__.py",
    "api/task_daily_desk.py",
    "services/task_daily_desk.py",
    "services/task_daily_history.py",
    "services/task_daily_resources.py",
    "services/task_daily_suggestions.py",
    "templates/tasks.html",
    "templates/partials/task_daily_desk.html",
    "static/js/task_daily_desk.js",
    "static/css/task_daily_desk.css",
]
REMOTE = r"""
import ast, hashlib, json, subprocess, urllib.request, urllib.error
from pathlib import Path
EXPECTED = __EXPECTED__
root=Path('/root/apps/studytracker')
checks=[]
def check(name, value, expected=True):
    checks.append({'name':name,'ok':value==expected,'actual':value,'expected':expected})
def cmd(*args):
    return subprocess.check_output(args,cwd=root,text=True).strip()
check('head',cmd('git','rev-parse','HEAD'),EXPECTED['head'])
check('tracked_clean',cmd('git','status','--porcelain','--untracked-files=no'),'')
for name, digest in EXPECTED['files'].items():
    check('file:'+name,hashlib.sha256((root/name).read_bytes()).hexdigest(),digest)
for prop, wanted in [('ActiveState','active'),('SubState','running'),('NRestarts','0')]:
    check(prop,cmd('systemctl','show','studytracker','-p',prop,'--value'),wanted)
pid=cmd('systemctl','show','studytracker','-p','MainPID','--value')
children=cmd('ps','--ppid',pid,'-o','args=')
check('gunicorn_child_count',sum('gunicorn' in x for x in children.splitlines()),1)
settings={}
for node in ast.parse((root/'gunicorn.conf.py').read_text()).body:
    if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
        try: settings[node.targets[0].id]=ast.literal_eval(node.value)
        except (ValueError,TypeError): pass
for prop,value in [('workers',1),('threads',6),('worker_class','gthread')]:
    check(prop,settings.get(prop),value)
check('bind_5002','5002' in str(settings.get('bind')))
for host in ['http://127.0.0.1:5002','https://studytracker.xin']:
    for path in ['/login','/tasks','/api/task-daily/bootstrap','/static/js/task_daily_desk.js','/static/css/task_daily_desk.css']:
        try: response=urllib.request.urlopen(host+path,timeout=20)
        except urllib.error.HTTPError as exc: response=exc
        body=response.read()
        wanted=401 if path.startswith('/api/') else 200
        check(host+path+':status',response.status,wanted)
        if path=='/tasks': check(host+path+':login_gate','/login' in response.url)
        if path.startswith('/api/'):
            check(host+path+':no_store','no-store' in response.headers.get('Cache-Control',''))
        if path.startswith('/static/'):
            check(host+path+':sha',hashlib.sha256(body).hexdigest(),EXPECTED['files'][path[1:]])
result={'ok':all(c['ok'] for c in checks),'checks':checks,'started_at':cmd('systemctl','show','studytracker','-p','ExecMainStartTimestamp','--value')}
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(0 if result['ok'] else 1)
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    expected = {
        "head": args.head,
        "files": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES},
    }
    script = REMOTE.replace("__EXPECTED__", repr(expected))
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "aliyun-server", "python3 -"],
        input=script,
        text=True,
        capture_output=True,
    )
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr)
    raise SystemExit(result.returncode)
