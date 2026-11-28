"""Independent regression probes for canonical displayed choices and nested meanings."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from dictation_answers import is_chinese_answer_correct
from services.vocabulary_group_learning import _grade_question
from services.vocabulary_mastery import _question_for

results = []
for separator in ('\n', '\r\n', '\t', '  ', '；'):
    word = SimpleNamespace(id=1, sense_id=1, word='visible',
        core_meaning_zh=f'可见{separator}看得见', translation='', sense=None,
        accepted_answers='', phonetic='', book_id=1)
    public, private = _question_for(word, 'meaning_recall', 'listening', 0, [word])
    label = public['options'][0]['label']
    for legacy in (False, True):
        snapshot = dict(public)
        if legacy:
            snapshot.pop('options')
        row = SimpleNamespace(dimension='meaning_recall',
            question_snapshot_json=json.dumps(snapshot), answer_payload_json=json.dumps(private))
        actual = _grade_question(row, label)
        results.append({'kind': 'displayed-correct-label', 'separator': repr(separator),
                        'legacy_without_options': legacy, 'actual': actual, 'expected': True})

for typed, expected, accepted in (
    ('玻璃', '光滑的（如丝绸、玻璃）', False),
    ('光滑的', '光滑的（如丝绸、玻璃）', True),
    ('光滑的（如丝绸、玻璃）', '光滑的（如丝绸、玻璃）', True),
    ('光滑的（如砖头）', '光滑的（如丝绸、玻璃）', False),
    ('合理', '（不）合理', False),
    ('不合理', '合理', False),
    ('不可见', '可见', False),
    ('自行车', '自行车；脚踏车', True),
    ('自行车；汽车', '自行车；脚踏车', False),
):
    actual = is_chinese_answer_correct(typed, expected)
    results.append({'kind': 'meaning', 'typed': typed, 'reference': expected,
                    'actual': actual, 'expected': accepted})

print(json.dumps({'scope': 'synthetic real builder and grader; no database or production',
                  'all_passed': all(r['actual'] is r['expected'] for r in results),
                  'cases': results}, ensure_ascii=False, indent=2))
assert all(r['actual'] is r['expected'] for r in results)
