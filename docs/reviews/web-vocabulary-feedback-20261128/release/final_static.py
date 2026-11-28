"""Record final source hashes and non-mutating compile/style/merge checks."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
PY310 = '/Users/zhouxin/Desktop/studytracker/tmp/web-vocab-py310-20261126/bin/python'
VENV = '/Users/zhouxin/Desktop/studytracker/.venv/bin'
BASE = '9c211ee807fa1084017cbf8e8a05c1c9fe95de77'
PRODUCT = [
    'api/practice_vocabulary.py', 'dictation_answers.py',
    'services/practice_vocabulary_web.py', 'services/practice_vocabulary_recovery.py',
    'services/vocabulary_group_learning.py', 'services/vocabulary_autonomous_review.py',
    'services/vocabulary_mastery.py',
    *['static/js/practice_vocabulary_' + name + '.js'
      for name in ['core', 'page', 'recovery', 'render', 'render_details', 'transport']],
]
TESTS = [
    'tests/test_practice_vocabulary_core.js',
    'tests/test_practice_vocabulary_answer_contracts.js',
    'tests/test_practice_vocabulary_feedback.py',
    'tests/test_practice_vocabulary_recovery.py',
    'tests/test_vocabulary_answer_contracts.py',
]
FILES = PRODUCT + TESTS + ['.github/workflows/ci.yml']
rows = []


def run(argv, **kwargs):
    result = subprocess.run(argv, cwd=ROOT, text=True, capture_output=True, **kwargs)
    rows.append({'argv': argv, 'cwd': str(ROOT), 'returncode': result.returncode,
                 'stdout': result.stdout, 'stderr': result.stderr})
    return result


run([PY310, '-c', 'import pathlib,sys; '
     '[compile(pathlib.Path(p).read_bytes(),p,"exec") for p in sys.argv[1:]]; '
     'print("native Python 3.10 compile passed")',
     *[p for p in FILES if p.endswith('.py')]])
for path in FILES:
    if path.endswith('.js'):
        run(['node', '--check', path])
run([VENV + '/ruff', 'check', 'api/practice_vocabulary.py', 'dictation_answers.py',
     'services/practice_vocabulary_recovery.py', 'services/practice_vocabulary_web.py',
     *[p for p in TESTS if p.endswith('.py')]])
run(['/usr/bin/ruby', '-e',
     'require "yaml"; YAML.load_file(".github/workflows/ci.yml"); puts "YAML parsed"'])
run(['git', 'diff', 'origin/main', '--check', '--', *FILES, 'docs/CODEX_HANDOFF.md', 'docs/WORKLOG.md'])
origin = subprocess.check_output(['git', 'rev-parse', 'origin/main'], cwd=ROOT, text=True).strip()
changed = subprocess.check_output(['git', 'diff', '--name-only', BASE + '..origin/main'], cwd=ROOT, text=True).splitlines()
with tempfile.TemporaryDirectory(prefix='vocab-ci-merge-') as temp:
    paths = [Path(temp) / name for name in ['ours', 'base', 'theirs']]
    paths[0].write_bytes((ROOT / '.github/workflows/ci.yml').read_bytes())
    for path, revision in zip(paths[1:], [BASE, origin]):
        path.write_bytes(subprocess.check_output(['git', 'show', revision + ':.github/workflows/ci.yml'], cwd=ROOT))
    merge = subprocess.run(['git', 'merge-file', '-p', *map(str, paths)], cwd=ROOT, text=True, capture_output=True)
    (OUT / 'ci-merged-preview.yml').write_text(merge.stdout)
    merge_info = {'returncode': merge.returncode, 'stderr': merge.stderr,
                  'meaning': 'temporary CI three-way preview only; not applied to a worktree'}
manifest = {'root': str(ROOT), 'branch': subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip(),
            'base': BASE, 'origin_main': origin, 'product_count': len(PRODUCT), 'test_count': len(TESTS),
            'files': [{'path': p, 'sha256': hashlib.sha256((ROOT / p).read_bytes()).hexdigest(),
                       'kind': 'product' if p in PRODUCT else 'test' if p in TESTS else 'ci'} for p in FILES]}
(OUT / 'source-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
result = {'commands': rows, 'main_overlap_product': sorted(set(changed) & set(PRODUCT)),
          'main_overlap_all_source': sorted(set(changed) & set(FILES)), 'ci_merge_preview': merge_info,
          'success': all(r['returncode'] == 0 for r in rows) and merge.returncode == 0}
(OUT / 'static-checks.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'success': result['success'], 'checks': len(rows), 'files': len(FILES),
                  'origin_main': origin, 'product_overlap': result['main_overlap_product'],
                  'ci_preview_returncode': merge.returncode}))
raise SystemExit(0 if result['success'] else 1)
