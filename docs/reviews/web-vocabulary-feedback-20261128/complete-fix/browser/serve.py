"""Disposable local browser fixture. Synthetic SQLite only; never deploy."""
import json
import socket
import sys
from pathlib import Path

from flask import jsonify, redirect, request, session
from jinja2 import FileSystemLoader

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from api.practice_vocabulary import practice_vocabulary_bp
from models import DictationRecord, DictationWord, User, VocabularyLearningQuestion, db
from services import vocabulary_group_learning as learning
from tests.test_vocabulary_group_learning_api import VocabularyGroupLearningApiTest

fixture = VocabularyGroupLearningApiTest()
fixture.setUp()
app = fixture.app
app.config['PRACTICE_VOCABULARY_WEB_ENABLED'] = True
app.jinja_loader = FileSystemLoader(str(ROOT / 'templates'))
app.static_folder = str(ROOT / 'static')
app.register_blueprint(practice_vocabulary_bp)
with app.app_context():
    words = DictationWord.query.order_by(DictationWord.sequence).all()
    data = [('intensive', '密集的', 'intensive training/care/study'),
            ('portrait', '肖像', 'paint/draw a portrait'),
            ('removal', '清除', 'the removal of waste'),
            ('penalty', '惩罚；处罚', 'impose a penalty')]
    for row, (word, meaning, pattern) in zip(words, data):
        row.word, row.translation, row.core_meaning_zh = word, meaning, meaning
        row.usage_pattern, row.example_en, row.example_zh = pattern, None, None
    book_id = words[0].book_id
    for i, (word, meaning) in enumerate([('visible','可见'), ('invisible','不可见'), ('reasonable','合理'), ('empty','空的')],5):
        db.session.add(DictationWord(book_id=book_id, sequence=i, word=word, translation=meaning, core_meaning_zh=meaning))
    db.session.commit()
tasks = {'collocation': fixture._task('comprehensive', start=1, end=1),
         'drop': fixture._task('comprehensive', start=1, end=1),
         'audio': fixture._task('listening', start=5, end=5),
         'chinese': fixture._task('reading', start=7, end=7)}


def prepare(task_id, desired):
    user = db.session.get(User, fixture.student_id)
    for _ in range(15):
        flow = learning.get_vocabulary_group_queue(user, task_id, supports_correction=True)
        if flow['phase'] == 'familiarity':
            for item in flow['familiarity']:
                if not item['viewed']:
                    learning.mark_familiarity_viewed(user,task_id,{'queue_token':flow['queue_token'],'word_id':item['word_id']})
        else:
            q = flow.get('current_question')
            if not q or q['mode'] == desired:
                break
            row = db.session.get(VocabularyLearningQuestion, q['learning_question_id'])
            expected = json.loads(row.answer_payload_json)
            learning.submit_vocabulary_group_answer(user,{
                'task_id':task_id,'queue_token':flow['queue_token'],
                **{k:q[k] for k in ['learning_question_id','queue_item_id','question_id','word_id','sense_id','dimension']},
                'attempt_id':f'fixture-prepare:{task_id}:{row.id}',
                'answer':expected.get('answer_option_id') or expected['answer'],
                'input_mode':'native','supports_correction':True,'retry':bool(flow.get('retry'))})
        db.session.commit()
    db.session.commit()


@app.get('/__qa/start/<case>')
def start(case):
    if case not in tasks:
        return 'unknown case', 404
    session.clear()
    session['practice_student_name'] = 'HTTP 小组学生'
    session['drop_exhausted'] = case == 'drop'
    prepare(tasks[case], {'collocation':'context_choice','drop':'context_choice','audio':'audio_to_zh','chinese':'en_to_zh'}[case])
    return redirect(f'/practice/vocabulary/tasks/{tasks[case]}')


@app.get('/__qa/stats')
def stats():
    return jsonify(synthetic_only=True, tasks=tasks, rows=[{
        'task':q.task_id,'question':q.id,'first_answer':q.first_answer,
        'first_correct':q.first_is_correct,'correction_count':q.correction_count,
        'correction_correct':q.correction_is_correct
    } for q in VocabularyLearningQuestion.query.all()], records=DictationRecord.query.count())


@app.after_request
def drop_exhausted(response):
    if (session.get('drop_exhausted') and request.path.endswith('/corrections')
            and response.status_code == 200 and (response.get_json() or {}).get('feedback',{}).get('correction_exhausted')):
        sock = request.environ.get('werkzeug.socket')
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
                sock.close()
            except OSError:
                pass
    return response


if __name__ == '__main__':
    assert app.config['SQLALCHEMY_DATABASE_URI'] == 'sqlite:///:memory:'
    app.run(host='127.0.0.1', port=5117, threaded=False, use_reloader=False)
