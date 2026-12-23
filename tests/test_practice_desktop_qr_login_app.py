"""The QR sign-in started in the desktop app: which student it takes, and where it ends.

The phone is a test client with a Bearer token of a synthetic student. No WeChat is called.
"""

import secrets
import tempfile
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, text

from models import PracticeQrLogin, StudentProfile, User, db
from services import practice_qr_login as qr
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB, OLD_CLIENT, _DesktopCase

HOME = "/practice/desktop/"
API = "/api/practice/qr-login"
WEB = "http://localhost"


class DesktopQrLoginTest(_DesktopCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(self.app.config, self.config("desktop_keys")))
        self.app.config["PRACTICE_DESKTOP_QR_ENABLED"] = True
        qr.reset_limits()
        self.addCleanup(qr.reset_limits)
        self.addCleanup(self.forget)

    def forget(self):
        with self.app.app_context():
            PracticeQrLogin.query.delete()
            db.session.commit()

    # ---- the computer and the phone ----

    def window(self, base=LAB):
        client = self.app.test_client()
        client.base = base
        path = HOME if base == LAB else "/login?next=/practice&entry=qr"
        page = client.get(path, base_url=base, headers=DESKTOP_MARKERS)
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="qrLogin"', page.get_data(as_text=True))
        with client.session_transaction(base_url=base) as session:
            client.csrf = session[qr.CSRF_KEY]
        return client

    def send(self, client, path, body=None, markers=DESKTOP_MARKERS, base=None):
        base = base or client.base
        headers = {"X-CSRF-Token": client.csrf, "Origin": base, **markers}
        return client.post(API + path, base_url=base, json=body or {}, headers=headers)

    def create(self, client):
        nonce = secrets.token_urlsafe(24)
        with patch("services.practice_qr_login._new_nonce", return_value=nonce):
            reply = self.send(client, "/create", {"next": "/student/today"})
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:200])
        return reply.json["ticket"], qr.PREFIX + nonce

    def phone(self, key, action, code):
        return self.app.test_client().post(
            f"{API}/{action}", json={"code": code}, headers=self.bearer(key)
        )

    def approve(self, key, code):
        for action in ("scan", "confirm"):
            reply = self.phone(key, action, code)
            self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True))

    def state(self, client, ticket, markers=DESKTOP_MARKERS):
        path = f"{API}/status?ticket={ticket}"
        return client.get(path, base_url=client.base, headers=markers)

    def refused(self, reply, status, error):
        self.assertEqual((reply.status_code, (reply.json or {}).get("error")), (status, error))

    def consume(self, client, ticket, **options):
        return self.send(client, "/consume", {"ticket": ticket}, **options)

    def owner(self, client):
        return self.read(client, "/api/practice/identity").json["owner_key"]

    # ---- tests ----

    def test_sign_in_change_of_student_and_sign_out(self):
        window, owners = self.window(), []
        for key in ("desktop", "both"):
            ticket, code = self.create(window)
            self.approve(key, code)
            self.assertEqual(self.state(window, ticket).json["state"], "confirmed")
            done = self.consume(window, ticket)
            self.assertEqual((done.status_code, done.json), (200, {"ok": True, "redirect": HOME}))
            page = self.read(window, HOME).get_data(as_text=True)
            self.assertIn(f"渠道合成学生{key}", page)
            owners.append(self.owner(window))
            self.refused(self.consume(window, ticket), 410, "missing")
            self.logout(window)
            self.refused(self.consume(window, ticket), 410, "missing")
            with window.session_transaction(base_url=LAB) as session:
                window.csrf = session[qr.CSRF_KEY]
        self.assertNotEqual(*owners)

    def test_only_with_its_own_switch(self):
        """Offering the QR sign-in on the website changes nothing in the app, and vice versa."""
        window = self.window()
        ticket, code = self.create(window)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_QR_ENABLED=False):
            page = self.read(self.app.test_client(), HOME).get_data(as_text=True)
            self.assertNotIn("qrLogin", page)
            self.assertEqual(self.send(window, "/create").status_code, 404)
            self.refused(self.phone("desktop", "scan", code), 404, "disabled")
        self.refused(self.phone("desktop", "scan", code), 410, "cancelled")  # it is not revived
        self.assertEqual(self.state(window, ticket).json["state"], "cancelled")
        for value in (None, 1, "1", "true"):
            with patch.dict(self.app.config, PRACTICE_DESKTOP_QR_ENABLED=value):
                self.assertEqual(self.send(window, "/create").status_code, 404, value)
        with patch.dict(self.app.config, PRACTICE_QR_LOGIN_ENABLED=False):
            self.assertEqual(self.send(window, "/create").status_code, 404)
            self.assertNotIn(b"qrLogin", self.read(self.app.test_client(), HOME).data)
        web = self.window(WEB)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_QR_ENABLED=False):
            ticket, code = self.create(web)
            self.approve("both", code)
            done = self.consume(web, ticket)
            self.assertEqual(done.json, {"ok": True, "redirect": "/student/today"})

    def test_each_code_belongs_to_the_channel_which_made_it(self):
        desktop, web = self.window(), self.window(WEB)
        ticket, code = self.create(desktop)
        for key in ("plain", "w5"):
            self.refused(self.phone(key, "scan", code), 403, "desktop_not_enabled")
            self.refused(self.phone(key, "confirm", code), 403, "desktop_not_enabled")
        self.approve("desktop", code)  # nobody took the code from the student
        _, code = self.create(web)
        for key in ("plain", "desktop"):
            self.refused(self.phone(key, "scan", code), 403, "not_allowed")
        self.approve("w5", code)

        # The cookies of one window in the other channel sign nobody in, and end nothing.
        for markers, base in (({}, LAB), (DESKTOP_MARKERS, WEB), ({}, WEB)):
            with self.subTest(markers=bool(markers), base=base):
                other = self.app.test_client()
                with desktop.session_transaction(base_url=LAB) as session:
                    copy = dict(session)
                with other.session_transaction(base_url=base) as session:
                    session.update(copy)
                other.base, other.csrf = base, desktop.csrf
                self.refused(self.consume(other, ticket, markers=markers), 409, "channel_mismatch")
                with other.session_transaction(base_url=base) as session:
                    self.assertNotIn("_user_id", session)
        self.assertEqual(self.consume(desktop, ticket).json["redirect"], HOME)

    def test_only_the_app_starts_or_asks_on_its_host(self):
        window = self.window()
        ticket, _ = self.create(window)
        with self.app.app_context():
            before = PracticeQrLogin.query.count()
        for markers in ({}, {"X-StudyTracker-Client": "Desktop/1.0.0"}):
            for path in ("/create", "/consume", "/browser/cancel"):
                reply = self.send(window, path, {"ticket": ticket}, markers=markers)
                self.refused(reply, 409, "channel_mismatch")
            self.refused(self.state(window, ticket, markers), 409, "channel_mismatch")
        with self.app.app_context():
            self.assertEqual(PracticeQrLogin.query.count(), before)
        self.assertEqual(self.state(window, ticket).json["state"], "waiting")

    def test_a_pause_ends_every_request_which_is_not_finished(self):
        for reason, setting, markers in (
            ("desktop_paused", {"PRACTICE_DESKTOP_ADMISSION_PAUSED": True}, DESKTOP_MARKERS),
            ("client_upgrade_required", {"PRACTICE_DESKTOP_MIN_VERSION": "0.1.0"}, OLD_CLIENT),
        ):
            for confirmed in (False, True):
                with self.subTest(reason, confirmed=confirmed):
                    qr.reset_limits()
                    window = self.window()
                    ticket, code = self.create(window)
                    if confirmed:
                        self.approve("desktop", code)
                    with patch.dict(self.app.config, setting):
                        status = 403 if reason == "desktop_paused" else 426
                        self.assertEqual(self.state(window, ticket, markers).json["state"], reason)
                        create = self.send(window, "/create", markers=markers)
                        self.refused(create, status, reason)
                        if confirmed:
                            again = self.consume(window, ticket, markers=markers)
                            self.refused(again, status, reason)
                        elif reason == "desktop_paused":
                            self.refused(self.phone("desktop", "scan", code), 403, reason)
                        else:  # the phone cannot tell, the notice ends it
                            entrance = window.get(HOME, base_url=LAB, headers=markers)
                            self.assertEqual(entrance.status_code, 426)
                            self.assertNotIn(b"qrLogin", entrance.data)
                    self.assertIn(
                        self.state(window, ticket).json["state"], ("cancelled", "expired")
                    )
                    self.refused(self.phone("desktop", "scan", code), 410, "cancelled")
                    self.assertNotIn("_user_id", self.cookies(window))

    def cookies(self, client):
        with client.session_transaction(base_url=client.base) as session:
            return dict(session)

    def test_the_notice_of_a_pause_ends_the_request_of_this_window(self):
        window = self.window()
        ticket, code = self.create(window)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True):
            self.assertNotIn(b"qrLogin", self.read(window, HOME, 503).data)
        self.refused(self.phone("desktop", "scan", code), 410, "cancelled")
        self.refused(self.consume(window, ticket), 410, "missing")

    def test_rights_are_checked_again_before_the_sign_in(self):
        def unlist():
            self.app.config["PRACTICE_DESKTOP_USER_IDS"] = str(self.ids["both"])

        def change(model, **values):
            def apply():
                key = "id" if model is User else "user_id"
                row = model.query.filter_by(**{key: self.ids["desktop"]}).one()
                for name, value in values.items():
                    setattr(row, name, value)
                db.session.commit()

            return apply

        listed = self.app.config["PRACTICE_DESKTOP_USER_IDS"]
        with self.app.app_context():
            openid = db.session.get(User, self.ids["desktop"]).wechat_openid
        for name, take, give in (
            ("list", unlist, lambda: self.app.config.update(PRACTICE_DESKTOP_USER_IDS=listed)),
            ("wechat", change(User, wechat_openid="other"), change(User, wechat_openid=openid)),
            ("account", change(User, is_active=False), change(User, is_active=True)),
            (
                "profile",
                change(StudentProfile, is_deleted=True),
                change(StudentProfile, is_deleted=False),
            ),
        ):
            with self.subTest(name), self.app.app_context():
                window = self.window()
                ticket, code = self.create(window)
                self.approve("desktop", code)
                take()
                self.assertEqual(self.consume(window, ticket).status_code, 403)
                give()
                # What was refused stays refused.
                self.refused(self.consume(window, ticket), 410, "cancelled")
                self.assertNotIn("_user_id", self.cookies(window))

    def test_an_approval_does_not_outlive_another_sign_in(self):
        with self.app.app_context():
            user = db.session.get(User, self.ids["both"])
            user.set_password("synthetic-pass")
            name = user.username
            db.session.commit()
        window = self.window()
        ticket, code = self.create(window)
        self.approve("desktop", code)
        signed = window.post(
            "/login",
            base_url=LAB,
            headers=DESKTOP_MARKERS,
            data={"username": name, "password": "synthetic-pass"},
        )
        self.assertEqual(signed.location, HOME)
        self.refused(self.consume(window, ticket), 410, "missing")
        self.assertIn("渠道合成学生both", self.read(window, HOME).get_data(as_text=True))
        busy = self.send(window, "/create")
        self.refused(busy, 409, "signed_in")
        self.logout(window)
        self.refused(self.phone("desktop", "confirm", code), 410, "cancelled")

    def test_codes_which_name_no_request(self):
        """Students of either channel hear that the code is no good, others what they always did."""
        unknown = qr.PREFIX + secrets.token_urlsafe(24)
        for key in ("w5", "desktop", "both"):
            self.refused(self.phone(key, "scan", unknown), 404, "not_found")
            self.refused(self.phone(key, "scan", "x"), 400, "invalid_code")
        self.refused(self.phone("plain", "scan", unknown), 403, "not_allowed")
        with patch.dict(self.app.config, PRACTICE_DESK_USER_IDS=""):
            for key in ("w5", "plain"):
                self.refused(self.phone(key, "scan", unknown), 404, "disabled")

    def test_the_phone_learns_what_it_signs_in(self):
        _, code = self.create(self.window())
        self.assertEqual(self.phone("desktop", "scan", code).json["client"], "desktop")
        _, code = self.create(self.window(WEB))
        self.assertNotIn("client", self.phone("both", "scan", code).json)

    def test_mini_program_offers_the_scan_while_some_channel_takes_it(self):
        def offered(key, **config):
            with patch.dict(self.app.config, config):
                reply = self.app.test_client().get(
                    "/api/miniprogram/student/tasks/today", headers=self.bearer(key)
                )
            return reply.json["practice_qr_login"]

        for key in ("w5", "desktop", "both"):
            self.assertIs(offered(key), True, key)
        self.assertIs(offered("plain"), False)
        for config in (
            {"PRACTICE_DESKTOP_QR_ENABLED": False},
            {"PRACTICE_DESKTOP_ADMISSION_PAUSED": True},
            {"PRACTICE_DESKTOP_ENABLED": False},
        ):
            self.assertIs(offered("desktop", **config), False, config)
            self.assertIs(offered("both", **config), True, config)
            self.assertIs(offered("w5", **config), True, config)

    def test_tables_of_earlier_versions(self):
        """The column comes along, older rows and older code count as the website."""
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "old.db"
        engine = create_engine(f"sqlite:///{path}")
        self.addCleanup(engine.dispose)
        columns = [c for c in PracticeQrLogin.__table__.columns if c.name != "channel"]
        types = ", ".join(f"{c.name} {c.type.compile(engine.dialect)}" for c in columns)
        insert = text(
            "INSERT INTO practice_qr_login (id, scan_digest, browser_digest, status, expires_at)"
            " VALUES (:id, :id, 'b', 'waiting', '2999-01-01 00:00:00.000000')"
        )
        with engine.begin() as con:
            con.execute(text(f"CREATE TABLE practice_qr_login ({types})"))
            con.execute(insert, {"id": 1})
        for _ in range(2):  # repeatable
            qr.ensure_schema(engine)
        with engine.begin() as con:
            con.execute(insert, {"id": 2})  # as code from before this column would
            rows = con.execute(
                text("SELECT id, channel, status FROM practice_qr_login ORDER BY id")
            ).all()
        self.assertEqual([tuple(r) for r in rows], [(1, "web", "cancelled"), (2, "web", "waiting")])
        self.assertIn(
            "channel", {c["name"] for c in inspect(engine).get_columns("practice_qr_login")}
        )
