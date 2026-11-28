"""Synthetic generator -> sanitized web payload -> JS renderer/transport -> domain grader."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from services.practice_vocabulary_web import sanitize_question
from services.vocabulary_context import build_context_question
from services.vocabulary_group_learning import _grade_question
from services.vocabulary_mastery import _question_for
from services.vocabulary_synonyms import synonym_sense_key

OUT = Path(__file__).parent

def word(i, lemma, meaning, pattern, example):
    return NS(id=i, sense_id=i, sense=None, word=lemma, core_meaning_zh=meaning,
              translation=meaning, accepted_answers='', usage_pattern=pattern,
              example_en=example, example_zh='测试例句译文', phonetic='/test/')

words = [word(i, *x) for i,x in enumerate([
    ('intensive','密集的','intensive training/care/study','The course provided intensive training.'),
    ('portrait','肖像','paint a portrait','She painted a portrait of her friend.'),
    ('removal','清除','the removal of waste','The removal of waste requires careful planning.'),
    ('penalty','惩罚；处罚','impose a penalty','The company faced a heavy penalty for violations.'),
], 1)]
cases = []

def add(name, generated, dimension):
    public, expected = generated
    reveal = expected.get('answer')
    if expected.get('answer_type') == 'option_id':
        reveal = next(o['label'] for o in public['options'] if o['id'] == expected['answer_option_id'])
    q = {'mode':public['mode'], 'question':public, 'word_id':1,
         'learning_question_id':len(cases)+1, 'dimension':dimension, 'answer_length':100,
         'revealed_answer':reveal, 'correction_required':True}
    cases.append({'name':name,'q':sanitize_question(q,reveal=True),
                  'hidden':sanitize_question(q,reveal=False), 'expected':expected, 'dimension':dimension})

for dimension, goal in [('meaning_recall','reading'),('form_recall','writing'),
                         ('audio_form_recall','listening'),('meaning_recall','listening')]:
    add(f'{dimension}/{goal}', _question_for(words[0],dimension,goal,0,words),dimension)
for kind in ('meaning_choice','collocation_choice','example_fill','collocation_fill'):
    add(kind, build_context_question(words[0],words,seed='display-audit',allowed_kinds={kind}), 'context_use')
synonym = word(8,'participate','参加','','')
synonym.sense = NS(lemma='participate',definition_en='take part in',part_of_speech='synonym',
                  canonical_key=synonym_sense_key('participate','take part in'))
for dim in ('meaning_recall','form_recall'):
    add(f'synonym/{dim}',_question_for(synonym,dim,'comprehensive',0,words),dim)
for i, raw in enumerate(('25','12:30','15 March','AB12 3CD'),20):
    n = word(i,raw,'测试号码','','')
    generated = _question_for(n,'audio_form_recall','listening',0,words)
    if generated:
        add(f'numeric/{raw}',generated,'audio_form_recall')
missing = word(30,'run','跑','run a race','She ran to the station yesterday.')
add('meaning_choice/inflected-target',build_context_question(missing,words,seed='display-missing',allowed_kinds={'meaning_choice'}),'context_use')
mismatch = word(31,'bank','银行','bank account','She ran to the station yesterday.')
add('meaning_choice/missing-target',build_context_question(mismatch,words,seed='display-mismatch',allowed_kinds={'meaning_choice'}),'context_use')
(OUT/'cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2))
result = json.loads(subprocess.check_output(['node',str(OUT/'audit_render.js')],input=json.dumps(cases).encode(),cwd=ROOT))
for row,case in zip(result['matrix'], cases):
    item = NS(dimension=case['dimension'], question_snapshot_json=json.dumps(case['q']['question']),
              answer_payload_json=json.dumps(case['expected']))
    row['copy_displayed_answer_passes'] = _grade_question(item,row['correction_wire'])
    assert row['copy_displayed_answer_passes'], row
    row['first_correct_transport_passes'] = _grade_question(item,row['first_wire'])
    assert row['first_correct_transport_passes'], row
for row in result['boundary']:
    case=next(x for x in cases if x['name']=='collocation_choice')
    item=NS(dimension='context_use',question_snapshot_json=json.dumps(case['q']['question']),answer_payload_json=json.dumps(case['expected']))
    row['passes'] = _grade_question(item,row['wire'])
result['note']='Synthetic HTML tree and actual domain generator/grader only; no browser/device or production catalog audit.'
(OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
