"""Independent synthetic HTTP check of exact recovery privacy and read-only behavior."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from models import StudentProfile, Task, User, db
from sqlalchemy import event
from tests.test_practice_vocabulary_recovery import VocabularyWebCorrectionRecoveryTest


def switch_identity(fixture):
    with fixture.app.app_context():
        user = User(username='audit_other_student', password_hash='synthetic',
                    role=User.ROLE_STUDENT, is_active=True)
        db.session.add(user)
        db.session.flush()
        db.session.add(StudentProfile(user_id=user.id, full_name='Synthetic recovery B'))
        source = db.session.get(Task, fixture.task_id)
        task = Task(date=source.date, student_name='Synthetic recovery B', category='词汇',
                    detail='Synthetic recovery B task', created_by=source.created_by,
                    dictation_book_id=source.dictation_book_id, vocabulary_goal='comprehensive',
                    dictation_mode='audio_to_en', dictation_word_start=1, dictation_word_end=4)
        db.session.add(task)
        db.session.commit()
        task_id = task.id
    with fixture.client.session_transaction() as session:
        session['practice_student_name'] = 'Synthetic recovery B'
    response = fixture.client.get(f'/practice/vocabulary/tasks/{task_id}')
    assert response.status_code == 200
    boot = json.loads(response.data)
    fixture.web_headers = {'X-CSRF-Token': boot['csrf_token'], 'X-Practice-Identity': boot['identity_key']}
    return task_id


def group_case():
    f = VocabularyWebCorrectionRecoveryTest()
    f.setUp()
    try:
        task_id, payload = f._group_wrong()
        good = f._post('recover', dict(payload, kind='corrections'), task_id)
        assert good['recovered'] is True
        other_task = switch_identity(f)
        private = f._post('recover', dict(payload, kind='corrections'), other_task)
        assert private == {'ok': True, 'recovered': False}
        f._post('recover', dict(payload, kind='corrections'), task_id, expected=404)
        return {'same_owner_recovers': True, 'other_identity_own_task_has_no_feedback': True,
                'foreign_task_route_denied': True}
    finally:
        f.tearDown()


def review_case():
    f = VocabularyWebCorrectionRecoveryTest()
    f.setUp()
    try:
        review = f._claim_collocation_review()
        item = review['items'][0]
        payload = f._review_payload(review, item, 'wrong', 'independent-first')
        f._post('review/answers', payload)
        correction = dict(payload, attempt_id='independent-correction')
        f._post('review/corrections', correction)
        payload = dict(correction, kind='review/corrections')
        statements = []
        with f.app.app_context():
            def capture(_conn, _cursor, statement, *_args):
                statements.append(statement)
            event.listen(db.engine, 'before_cursor_execute', capture)
            try:
                result = f._post('recover', payload)
            finally:
                event.remove(db.engine, 'before_cursor_execute', capture)
        assert result['recovered'] is True
        assert not any(s.lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE')) for s in statements)
        # The shared daily review is owned by the student/session, not by a
        # particular entry task; another own task may read the same saved item.
        another_own_task = f._task('comprehensive', start=1, end=4)
        shared = f._post('recover', payload, another_own_task)
        assert shared['recovered'] is True
        other_task = switch_identity(f)
        f._post('recover', payload, other_task, expected=404)
        return {'same_owner_recovers': True, 'zero_dml': True,
                'same_student_shared_review_cross_task': True,
                'other_identity_with_stolen_session_token_denied': True}
    finally:
        f.tearDown()


print(json.dumps({'scope': 'actual routes, isolated synthetic SQLite; no production',
                  'group': group_case(), 'review': review_case()}, indent=2))
