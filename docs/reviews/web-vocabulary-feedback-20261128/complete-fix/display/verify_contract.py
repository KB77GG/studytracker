"""Generated choices -> actual browser correction conversion -> domain grader."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from services.practice_vocabulary_web import sanitize_question
from services.vocabulary_context import build_context_question, grade_context_answer

words = []
for index, (lemma, meaning, usage) in enumerate((
    ('intensive', '密集的；集中的', 'intensive training/care/study'),
    ('portrait', '肖像', 'paint/draw a portrait'),
    ('removal', '清除', 'the removal of waste'),
    ('penalty', '惩罚', 'impose a penalty'),
), 1):
    words.append(SimpleNamespace(
        id=index, word=lemma, sense=None, accepted_answers=None,
        translation=meaning, core_meaning_zh=meaning, usage_pattern=usage,
        example_en=f'This example clearly concerns {lemma}.', example_zh='测试例句',
    ))

cases = []
for kind, inputs in (
    ('meaning_choice', [('密集的;集中的', True), ('不密集的;集中的', False), ('集中的', False)]),
    ('collocation_choice', [('intensive', True), ('intensive training', True),
                            ('intensive care', True), ('intensive study', True),
                            ('intensive treatment', False), ('very intensive care', False)]),
):
    public, answer = build_context_question(words[0], words, seed='fixed-display', allowed_kinds={kind})
    revealed = next(option['label'] for option in public['options'] if option['id'] == answer['answer_option_id'])
    q = sanitize_question({'mode': public['mode'], 'question': public,
                           'revealed_answer': revealed, 'correction_required': True}, reveal=True)
    for text, expected in inputs:
        cases.append({'kind': kind, 'q': q, 'text': text, 'expected': expected,
                      'snapshot': public, 'private_answer': answer})

script = """const C=require('./static/js/practice_vocabulary_core.js');
let s='';process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>
 console.log(JSON.stringify(JSON.parse(s).map(x=>C.correctionValue(x.q,x.text)))));"""
wire = json.loads(subprocess.check_output(['node', '-e', script], cwd=ROOT,
    input=json.dumps(cases).encode()))
result = []
for item, value in zip(cases, wire, strict=True):
    actual = grade_context_answer(item['snapshot'], item['private_answer'], value)
    assert actual is item['expected'], item['text']
    result.append({'kind': item['kind'], 'input': item['text'], 'expected_correct': item['expected'],
                   'actual_correct': actual})
print(json.dumps({'scope': 'synthetic real generator, sanitizer, JS and grader', 'cases': result}, ensure_ascii=False, indent=2))
