"""WeChat out of reach: its address, which holds the app secret, stays inside the server."""

import logging
import time
import unittest
from unittest.mock import patch

import jwt
import requests
from flask import Flask

from api import wechat
from api.miniprogram import mp_bp
from models import StudentProfile, Task, User, db
from services.task_date_gate import beijing_today

SECRET = "synthetic-app-secret"
TOKEN = "synthetic-access-token"


def out_of_reach(url, params=None, **_):
    # The library repeats the whole address in the text of the failure.
    address = requests.Request("GET", url, params=params).prepare().url
    raise requests.ConnectionError(f"Max retries exceeded with url: {address}")


class Answer:
    def __init__(self, data):
        self.data = data

    def json(self):
        if self.data is None:
            raise requests.exceptions.JSONDecodeError("no JSON", f"secret={SECRET}", 0)
        return self.data


class WeChatOutOfReach(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY="synthetic-signing-key-with-enough-bytes",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            WECHAT_APPID="synthetic-app",
            WECHAT_SECRET=SECRET,
            WECHAT_TASK_TEMPLATE_ID="synthetic-template",
        )
        db.init_app(self.app)
        self.app.register_blueprint(wechat.wechat_bp, url_prefix="/api/wechat")
        self.app.register_blueprint(mp_bp)
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        self.addCleanup(db.session.remove)
        self.teacher = User(
            username="synthetic-teacher", password_hash="x", role=User.ROLE_TEACHER, is_active=True
        )
        student = User(
            username="synthetic-student",
            password_hash="x",
            role=User.ROLE_STUDENT,
            wechat_openid="synthetic-openid",
            is_active=True,
        )
        db.session.add_all([self.teacher, student])
        db.session.flush()
        db.session.add(StudentProfile(full_name="合成学生", user_id=student.id))
        db.session.commit()
        cache = patch.dict(wechat._token_cache, {"value": None, "expires_at": 0})
        cache.start()
        self.addCleanup(cache.stop)
        self.client = self.app.test_client()

    def post(self, path, data, *, token=False):
        now = int(time.time())
        claims = {"sub": str(self.teacher.id), "role": "teacher", "iat": now, "exp": now + 600}
        signed = jwt.encode(claims, self.app.config["SECRET_KEY"], algorithm="HS256")
        headers = {"Authorization": f"Bearer {signed}"} if token else {}
        with self.assertLogs(level=logging.WARNING) as logs:
            response = self.client.post(path, json=data, headers=headers)
        said = response.get_data(as_text=True) + "\n".join(logs.output)
        self.assertNotIn(SECRET, said)
        self.assertNotIn(TOKEN, said)
        return response

    def homework(self):
        reply = self.post(
            "/api/miniprogram/teacher/homework",
            {
                "date": beijing_today().isoformat(),
                "student_name": "合成学生",
                "detail": "合成作业",
                "category": "雅思-听力",
            },
            token=True,
        )
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:300])
        self.assertEqual(Task.query.count(), 1)
        return reply.get_json()

    def test_signing_in_fails_without_showing_the_address(self):
        for failure in (out_of_reach, lambda *a, **k: Answer(None)):
            with patch.object(wechat.requests, "get", side_effect=failure) as asked:
                reply = self.post("/api/wechat/login", {"code": "synthetic-code"})
            self.assertGreaterEqual(reply.status_code, 400)
            self.assertIs(reply.get_json()["ok"], False)
            # Without a limit one silent answer keeps a thread of the site for ever.
            self.assertTrue(asked.call_args.kwargs.get("timeout"))
        self.assertEqual(User.query.count(), 2)

    def test_homework_is_assigned_when_no_token_can_be_had(self):
        with patch.object(wechat.requests, "get", side_effect=out_of_reach):
            reply = self.homework()
        self.assertEqual((reply["push_sent"], reply["push_error"]), (0, "missing_access_token"))

    def test_homework_is_assigned_when_the_message_cannot_be_sent(self):
        given = Answer({"access_token": TOKEN, "expires_in": 7200})
        with patch.object(wechat.requests, "get", return_value=given):
            with patch.object(wechat.requests, "post", side_effect=out_of_reach):
                reply = self.homework()
        self.assertEqual((reply["push_sent"], reply["push_error"]), (0, "send_failed"))

    def test_messages_are_still_sent(self):
        given = Answer({"access_token": TOKEN, "expires_in": 7200})
        with patch.object(wechat.requests, "get", return_value=given) as asked:
            with patch.object(wechat.requests, "post", return_value=Answer({"errcode": 0})) as sent:
                for _ in range(2):
                    self.assertTrue(wechat.send_subscribe_message("open", "template", {"a": 1}))
        self.assertEqual((asked.call_count, sent.call_count), (1, 2))
        self.assertEqual(sent.call_args.kwargs["json"]["touser"], "open")


if __name__ == "__main__":
    unittest.main()
