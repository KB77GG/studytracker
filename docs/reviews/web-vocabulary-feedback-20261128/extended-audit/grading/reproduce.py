"""Synthetic-only expanded grading audit. No production or network access."""
import json
import subprocess
from pathlib import Path
from datetime import datetime, timedelta

from dictation_answers import is_chinese_answer_correct, is_english_answer_correct
from models import DictationBook, DictationWord, User, VocabularyLearningQuestion, VocabularyReviewItem, db
from services.vocabulary_context import build_context_question, grade_context_answer
from services.vocabulary_group_learning import _grade_question
from services.vocabulary_mastery import _question_for, ensure_mastery, ensure_word_sense
from tests.test_practice_vocabulary_routes import VocabularyWebRoutesTest

ROOT = Path.cwd()


def js_convert(question, value, *, correction=False, selected=-1):
    script = """const C=require('./static/js/practice_vocabulary_core.js');
let s='';process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>{
 const x=JSON.parse(s); console.log(JSON.stringify(x.correction?
 C.correctionValue(x.q,x.value):C.answerValue(x.q,x.value,x.selected)));});"""
    return json.loads(subprocess.check_output(
        ['node', '-e', script], input=json.dumps({
            'q': question, 'value': value, 'correction': correction, 'selected': selected,
        }).encode(), cwd=ROOT,
    ))


def main():
    result = {'synthetic_only': True, 'new_findings': {}, 'canonical_modes': []}
    test = VocabularyWebRoutesTest()
    test.setUp()
    try:
        with test.app.app_context():
            words = DictationWord.query.order_by(DictationWord.sequence).all()
            for row, name, meaning in zip(
                words, ('visible', 'invisible', 'bright', 'empty'),
                ('可见', '不可见', '明亮', '空的'), strict=True,
            ):
                row.word = name
                row.translation = row.core_meaning_zh = meaning
                row.example_en = f'The {name} objects were examined closely.'
                row.usage_pattern = dict(visible='visible objects', invisible='invisible to others', bright='bright future', empty='empty space')[name]
            db.session.commit()
        flow = test._view()
        for _ in range(10):
            q = flow['current_question']
            if q['mode'] == 'audio_to_zh':
                break
            test._post('answers', test._question_payload(flow))
            flow = test._post('sync')['flow']
        else:
            raise AssertionError('audio_to_zh not reached')
        options = q['question']['options']
        selected = next(i for i, opt in enumerate(options) if opt['label'] == '不可见')
        payload = test._question_payload(flow)
        payload['answer'] = js_convert(q, '', selected=selected)
        reply = test._post('answers', payload)['feedback']
        with test.app.app_context():
            stored = db.session.get(VocabularyLearningQuestion, q['learning_question_id'])
            result['new_findings']['wrong_audio_choice_marked_correct'] = {
                'mode': q['mode'], 'option_labels': [opt['label'] for opt in options],
                'correct_label': '可见', 'selected_label': '不可见',
                'wire_value': payload['answer'], 'is_correct': reply['is_correct'],
                'stored_first_is_correct': stored.first_is_correct,
                'stored_first_answer': stored.first_answer,
            }
            assert reply['is_correct'] is True
            assert stored.first_is_correct is True

        with test.app.app_context():
            words = DictationWord.query.order_by(DictationWord.sequence).all()
            target = words[0]
            target.translation = target.core_meaning_zh = '可见；看得见'
            context, expected = build_context_question(
                target, words, seed='audit-punctuation', allowed_kinds={'meaning_choice'},
            )
            correct = next(opt for opt in context['options'] if opt['id'] == expected['answer_option_id'])
            q = {'mode': 'context_choice', 'question': context,
                 'revealed_answer': correct['label'], 'correction_required': True}
            typed = correct['label'].replace('；', ';')
            exact_wire = js_convert(q, correct['label'], correction=True)
            typed_wire = js_convert(q, typed, correction=True)
            result['new_findings']['meaning_correction_punctuation'] = {
                'revealed': correct['label'], 'typed': typed,
                'exact_display_passes': grade_context_answer(context, expected, exact_wire),
                'equivalent_punctuation_passes': grade_context_answer(context, expected, typed_wire),
            }
            assert grade_context_answer(context, expected, exact_wire)
            assert not grade_context_answer(context, expected, typed_wire)

            for dimension, goal in (
                ('meaning_recall', 'reading'), ('form_recall', 'writing'),
                ('listening_form', 'listening'), ('meaning_recall', 'listening'),
            ):
                public, expected = _question_for(target, dimension, goal, 0, words)
                mode = public['mode']
                q = {'mode': mode, 'question': public}
                selected = next((i for i, opt in enumerate(public.get('options', []))
                                 if opt['label'] == expected['answer']), -1)
                wire = js_convert(q, expected['answer'], selected=selected)
                row = VocabularyLearningQuestion(
                    dimension=dimension, question_snapshot_json=json.dumps(public),
                    answer_payload_json=json.dumps(expected),
                )
                passed = _grade_question(row, wire)
                result['canonical_modes'].append({'mode': mode, 'correct_passes': passed})
                assert passed
            for kind in ('meaning_choice', 'collocation_choice', 'example_fill', 'collocation_fill'):
                public, expected = build_context_question(target, words, seed='audit-'+kind, allowed_kinds={kind})
                value = expected.get('answer_option_id') or expected.get('answer')
                passed = grade_context_answer(public, expected, value)
                result['canonical_modes'].append({'mode': public['mode'], 'kind': kind, 'correct_passes': passed})
                assert passed
    finally:
        test.tearDown()
    review_test = VocabularyWebRoutesTest()
    review_test.setUp()
    try:
        with review_test.app.app_context():
            user = db.session.get(User, review_test.student_id)
            words = DictationWord.query.order_by(DictationWord.sequence).all()
            db.session.query(DictationBook).one().default_vocabulary_goal = 'listening'
            for row, name, meaning in zip(words, ('visible', 'invisible', 'bright', 'empty'),
                                           ('可见', '不可见', '明亮', '空的'), strict=True):
                row.word = name
                row.translation = row.core_meaning_zh = meaning
            mastery = ensure_mastery(user, words[0], ensure_word_sense(words[0]))
            mastery.meaning_recall_stage = 1
            mastery.meaning_recall_next_due_at = datetime.utcnow() - timedelta(days=1)
            db.session.commit()
        review = review_test._post('review/claim')['review']
        item = next(row for row in review['items'] if row['mode'] == 'audio_to_zh')
        selected = next(i for i, opt in enumerate(item['question']['options'])
                        if opt['label'] == '不可见')
        answer = js_convert(item, '', selected=selected)
        payload = {key: item[key] for key in ('review_item_id', 'question_id', 'word_id', 'sense_id', 'dimension')}
        payload.update(session_id=review['session_id'], session_token=review['session_token'],
                       queue_token=review['queue_token'], answer=answer, attempt_id='audit-review-wrong-choice')
        feedback = review_test._post('review/answers', payload)['feedback']
        with review_test.app.app_context():
            stored = db.session.get(VocabularyReviewItem, item['review_item_id'])
            result['new_findings']['wrong_audio_review_choice_marked_correct'] = {
                'correct_label': '可见', 'selected_label': answer,
                'is_correct': feedback['is_correct'], 'stored_first_is_correct': stored.first_is_correct,
            }
            assert feedback['is_correct'] is True and stored.first_is_correct is True
    finally:
        review_test.tearDown()
    result['free_text_existing_policy_examples'] = [
        {'answer': answer, 'expected': expected, 'accepted': is_chinese_answer_correct(answer, expected)}
        for answer, expected in [('不合理', '合理'), ('不可见', '可见'), ('不知道', '知道')]
    ]
    result['english_baseline'] = {
        'wrong_word_rejected': not is_english_answer_correct('effect', 'affect'),
        'capitalization_accepted': is_english_answer_correct('FOCUS', 'focus'),
        'teacher_variant_accepted': is_english_answer_correct('behaviour', 'behavior', ['behaviour']),
        'unapproved_variant_rejected': not is_english_answer_correct('behaviour', 'behavior'),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
