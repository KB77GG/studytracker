"""Synthetic local acceptance server; in-memory DB, never deploy."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from flask import redirect, session, render_template_string
import json
from datetime import datetime, timedelta
from services.vocabulary_mastery import ensure_mastery, ensure_word_sense
from models import VocabularyLearningQuestion
from jinja2 import FileSystemLoader
from models import DictationWord, User, db
from services.vocabulary_collocation_glosses import record
from tests.test_vocabulary_group_learning_api import VocabularyGroupLearningApiTest
from api.practice_vocabulary import practice_vocabulary_bp
from tests.test_vocabulary_collocation_glosses import source_word, PAIRS

fixture = VocabularyGroupLearningApiTest()
fixture.setUp()
app = fixture.app
app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
app.register_blueprint(practice_vocabulary_bp)
app.static_folder = str(ROOT / "static")
app.jinja_loader = FileSystemLoader(str(ROOT / "templates"))
with app.app_context():
    word = DictationWord.query.order_by(DictationWord.id).first()
    for key, value in source_word().items():
        setattr(word, key, value)
    word.phonetic = "/rɪˈzɜːv/"
    word.example_en = "We reserved a room at the hotel near the beach."
    word.example_zh = "我们在海滩附近的酒店预订了一个房间。"
    word.usage_note = None
    word.usage_pattern_glosses_json = record(word, PAIRS, reviewed=True, origin="synthetic-qa")
    second = DictationWord.query.order_by(DictationWord.id).offset(1).first()
    second.usage_pattern_glosses_json = record(second, [{"en": "focus on", "zh": "专注于"}], reviewed=True)
    db.session.commit()
    teacher_id = User.query.filter_by(role=User.ROLE_TEACHER).one().id

tasks = {goal: fixture._task(goal, start=1, end=2) for goal in ("reading", "writing", "comprehensive")}

@app.get("/__qa/start/<goal>")
def start(goal):
    session.clear()
    session["practice_student_name"] = "HTTP 小组学生"
    return redirect(f"/practice/vocabulary/tasks/{tasks[goal]}")

@app.get("/__qa/admin")
def admin():
    session.clear()
    session["_user_id"] = str(teacher_id)
    session["_fresh"] = True
    template = (ROOT / "templates/word_examples.html").read_text().split("{% block content_dashboard %}", 1)[1].rsplit("{% endblock %}", 1)[0]
    return render_template_string('<!doctype html><html lang="zh-CN"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/static/style.css"><body>'+template+'</body></html>')

@app.get("/__qa/review")
def review():
    student = User.query.filter_by(role=User.ROLE_STUDENT).one()
    word = DictationWord.query.filter_by(word="contribute").one()
    word.usage_pattern_glosses_json = record(word, [{"en": "contribute to", "zh": "有助于；为…作贡献"}], reviewed=True)
    mastery = ensure_mastery(student, word, ensure_word_sense(word))
    mastery.meaning_recall_stage = 1
    mastery.meaning_recall_next_due_at = datetime.utcnow() - timedelta(days=1)
    db.session.commit()
    session.clear()
    session["practice_student_name"] = "HTTP 小组学生"
    return redirect(f"/practice/vocabulary/tasks/{tasks['reading']}")

@app.get("/__qa/answers")
def answers():
    return {str(q.id): {**json.loads(q.answer_payload_json), "word": q.word.word} for q in VocabularyLearningQuestion.query.all()}

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5122, debug=False, use_reloader=False)
