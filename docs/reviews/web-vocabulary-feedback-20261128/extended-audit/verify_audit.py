import hashlib
import json
import os
import subprocess
from pathlib import Path

root = Path('/private/tmp/studytracker-web-vocabulary-feedback-20261128')
out = root / 'docs/reviews/web-vocabulary-feedback-20261128/extended-audit'
python = '/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python'
env = dict(os.environ, PYTHONPATH=str(root))
commands = [
    [python, str(out / 'grading/reproduce.py')],
    [python, str(out / 'free_text_http.py')],
    [python, str(out / 'flow/http_contract.py')],
    [python, str(out / 'display/audit_render.py')],
    ['node', str(out / 'flow/reproduce.js')],
    ['node', '--test', "--test-name-pattern=IME|keyboard|composition|native button|incorrect first|exhausted|recovery|six modes|in-flight", 'tests/test_practice_vocabulary_core.js'],
]
results = []
for i, argv in enumerate(commands, 1):
    p = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True)
    stdout = out / f'independent-{i}.stdout.log'
    stderr = out / f'independent-{i}.stderr.log'
    stdout.write_text(p.stdout)
    stderr.write_text(p.stderr)
    results.append({'argv': argv, 'cwd': str(root), 'env_override': {'PYTHONPATH': str(root)}, 'exit_code': p.returncode, 'stdout': stdout.name, 'stderr': stderr.name})
    print(i, p.returncode, flush=True)
manifest = json.loads((out.parent / 'manifest.json').read_text())
unchanged = {name: hashlib.sha256((root/name).read_bytes()).hexdigest() == sha for name, sha in manifest['files'].items()}
summary = {'commands': results, 'prior_code_test_manifest_unchanged': unchanged, 'assertion_meaning': 'reproduction exits confirm bugs remain; not repaired acceptance'}
(out / 'independent-verification.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
assert all(p['exit_code'] == 0 for p in results)
assert all(unchanged.values())
