"""Direct policy checks. No application import, web server, or external data."""

import secrets
import sys
from pathlib import Path

from flask import Flask, g, session
from flask_login import LoginManager

sys.path.insert(0, str(Path.cwd()))
from models import StudentProfile, Task, User, db
from services import practice_access as access
from services import practice_materials as materials
from services.task_date_gate import beijing_today

app = Flask(__name__)
app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
app.secret_key = secrets.token_bytes(32)
db.init_app(app)
LoginManager(app).user_loader(lambda uid: db.session.get(User, int(uid)))
app.add_url_rule(
    "/synthetic/<test_id>", endpoint="reading_test_practice", view_func=lambda test_id: "ok"
)
app.before_request(materials.protect)
app.before_request(access.check_page)

with app.app_context():
    db.create_all()
    users = {}
    for key, role in [
        ("owner", "student"),
        ("namesake", "student"),
        ("parent", "parent"),
        ("author", "teacher"),
        ("colleague", "teacher"),
        ("admin", "admin"),
        ("assistant", "assistant"),
    ]:
        users[key] = User(username=key, role=role, password_hash=secrets.token_hex(12))
    db.session.add_all(users.values())
    db.session.flush()
    owner, namesake = [
        StudentProfile(full_name="合成同名", user_id=users[k].id) for k in ["owner", "namesake"]
    ]
    db.session.add_all([owner, namesake])
    db.session.flush()
    task = Task(
        student_name=owner.full_name,
        practice_student_id=owner.id,
        created_by=users["author"].id,
        reading_test_id="reading",
        reading_access_token=secrets.token_urlsafe(),
        category="synthetic",
        date=beijing_today().isoformat(),
    )
    db.session.add(task)
    db.session.flush()
    for role in ["guest", *users]:
        fields = {"task_id": task.id, "token": task.reading_access_token}
        with app.test_request_context("/synthetic/reading", query_string=fields):
            g.pop("_login_user", None)
            if role in users:
                session["_user_id"] = str(users[role].id)
            page = app.preprocess_request() is None
            _, denied = access.assigned_task("reading", "reading", fields, write=True)
            assert page == (role in {"owner", "author", "assistant", "admin"}), role
            assert (denied is None) == (role == "owner"), role
            print(role, "read:", page, "write:", denied is None)
