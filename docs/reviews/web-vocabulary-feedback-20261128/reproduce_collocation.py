"""Read-only synthetic replay using the committed pre-fix browser core."""
import argparse
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from services.vocabulary_context import build_context_question, grade_context_answer
from services.vocabulary_remediation import correction_state

parser = argparse.ArgumentParser()
parser.add_argument('--current', action='store_true')
args = parser.parse_args()
baseline_core = Path('static/js/practice_vocabulary_core.js').read_text() if args.current else subprocess.check_output(
    ['git', 'show', '9c211ee807fa1084017cbf8e8a05c1c9fe95de77:static/js/practice_vocabulary_core.js'], text=True
)
fixtures = [
    ('intensive', 'intensive training/care/study', '密集的'),
    ('portrait', 'paint/draw a portrait', '肖像'),
    ('removal', 'the removal of waste', '清除'),
    ('penalty', 'impose a penalty; penalty for; death penalty', '惩罚'),
]
words = [SimpleNamespace(id=i, word=word, usage_pattern=usage,
                         core_meaning_zh=meaning, accepted_answers='', sense=None)
         for i, (word, usage, meaning) in enumerate(fixtures, 1)]
results = []
for word in words:
    snapshot, answer = build_context_question(
        word, words, seed='feedback-repro', allowed_kinds={'collocation_choice'}
    )
    expected = next(o for o in snapshot['options'] if o['id'] == answer['answer_option_id'])
    q = {'mode': 'context_choice', 'question': snapshot,
         'revealed_answer': expected['label'], 'correction_required': True}
    js = (baseline_core + '\nconst C=module.exports; const q=' + json.dumps(q)
          + ';console.log(JSON.stringify({word:C.correctionValue(q,'
          + json.dumps(word.word)
          + '),label:C.correctionValue(q,q.revealed_answer)}));')
    encoded = json.loads(subprocess.check_output(['node', '-e', js], text=True))
    first = grade_context_answer(snapshot, answer, encoded['word'])
    second = grade_context_answer(snapshot, answer, encoded['word'])
    results.append({
        'word': word.word, 'revealed_answer': expected['label'],
        'wire_value_for_word': encoded['word'],
        'first': correction_state(0, first), 'second': correction_state(1, second),
        'copying_full_masked_label_passes': grade_context_answer(snapshot, answer, encoded['label']),
    })
print(json.dumps({'source': ('current browser core' if args.current else '9c211ee8 browser core') + ' and unchanged shared graders',
                  'synthetic_only': True, 'results': results}, ensure_ascii=False, indent=2))
