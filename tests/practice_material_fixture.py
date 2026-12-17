"""Account sessions for positive tests of the original practice layout."""

from unittest.mock import patch
from uuid import uuid4

from app import app
from models import StudentProfile, User, db


def linked_student(case):
    name = "目录测试" + uuid4().hex[:12]
    with app.app_context():
        user = User(
            username=name,
            display_name=name,
            role=User.ROLE_STUDENT,
            password_hash="disabled",
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        profile = StudentProfile(user_id=user.id, full_name=name)
        db.session.add(profile)
        db.session.commit()
        uid, pid = user.id, profile.id

    def cleanup():
        with app.app_context():
            StudentProfile.query.filter_by(id=pid).delete()
            User.query.filter_by(id=uid).delete()
            db.session.commit()

    case.addCleanup(cleanup)
    with case.client.session_transaction() as session:
        session["_user_id"] = str(uid)
    classic(case)


def classic(case):
    setting = patch.dict(app.config, PRACTICE_DESK_ENABLED=False)
    setting.start()
    case.addCleanup(setting.stop)


def classroom(case):
    code = uuid4().hex
    with patch.dict(app.config, CLASSROOM_PASSCODE=code):
        case.assertEqual(case.client.post("/classroom", data={"passcode": code}).status_code, 302)
    case.addCleanup(case.client.get, "/logout")
