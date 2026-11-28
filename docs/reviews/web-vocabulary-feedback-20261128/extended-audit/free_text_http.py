"""Confirm the Chinese substring defect through a real synthetic reading task."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from models import DictationRecord, DictationWord, VocabularyLearningQuestion, db
from tests.test_practice_vocabulary_routes import VocabularyWebRoutesTest

fixture = VocabularyWebRoutesTest()
fixture.setUp()
try:
    with fixture.app.app_context():
        word = DictationWord.query.order_by(DictationWord.sequence).first()
        word.word = 'reasonable'
        word.translation = word.core_meaning_zh = '合理'
        db.session.commit()
    task_id = fixture._task('reading', start=1, end=1)
    flow = fixture._view(task_id)
    question = flow['current_question']
    assert question['mode'] == 'en_to_zh'
    payload = fixture._question_payload(flow, task_id)
    assert payload['answer'] == '合理'
    payload['answer'] = '不合理'
    response = fixture._post('answers', payload, task_id)['feedback']
    with fixture.app.app_context():
        row = db.session.get(VocabularyLearningQuestion, question['learning_question_id'])
        record = DictationRecord.query.filter_by(attempt_id=payload['attempt_id']).one()
        result = {'scope': 'synthetic Flask route and SQLite, no production',
                  'mode': question['mode'], 'expected': '合理', 'typed': '不合理',
                  'response_is_correct': response['is_correct'],
                  'stored_first_is_correct': row.first_is_correct,
                  'record_is_correct': record.is_correct}
        assert all(result[key] is True for key in ('response_is_correct', 'stored_first_is_correct', 'record_is_correct'))
    print(json.dumps(result, ensure_ascii=False, indent=2))
finally:
    fixture.tearDown()
