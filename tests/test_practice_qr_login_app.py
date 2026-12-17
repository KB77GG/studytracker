"""Mini-program QR login for the practice website; run only with the private-config runner.

Every account here is synthetic, the database is the runner's temporary SQLite file and no
WeChat service is called: the "phone" is a test client holding a Bearer token for a student
whose WeChat binding is a made-up value.
"""

import secrets
import sys
import threading
import unittest
import uuid
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import event

from models import PracticeQrLogin, StudentProfile, User, db, utcnow_naive

PATCH_NONCE = "services.practice_qr_login._new_nonce"
ORIGIN = {"Origin": "http://localhost"}


class PracticeQrLoginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app
        from services import practice_qr_login

        cls.qr = practice_qr_login

    def setUp(self):
        self.suffix = uuid.uuid4().hex[:10]
        self.user_ids, self.profile_ids = [], []
        with self.app.app_context():
            self.a = self._account("a", User.ROLE_STUDENT, bound=True, profile=True)
            self.b = self._account("b", User.ROLE_STUDENT, bound=True, profile=True)
            self.unbound = self._account("unbound", User.ROLE_STUDENT, bound=False, profile=True)
            self.unlisted = self._account("unlisted", User.ROLE_STUDENT, bound=True, profile=True)
            self.no_profile = self._account("noprof", User.ROLE_STUDENT, bound=True, profile=False)
            self.others = {
                role: self._account(role, role, bound=True, profile=False)
                for role in (
                    User.ROLE_TEACHER,
                    User.ROLE_ASSISTANT,
                    User.ROLE_ADMIN,
                    User.ROLE_PARENT,
                    "guest",
                )
            }
            db.session.commit()
        listed = [self.a, self.b, self.unbound, self.no_profile, *self.others.values()]
        self.saved = {
            key: self.app.config.get(key)
            for key in (
                "PRACTICE_QR_LOGIN_ENABLED",
                "PRACTICE_DESK_ENABLED",
                "PRACTICE_DESK_USER_IDS",
            )
        }
        self.app.config.update(
            PRACTICE_QR_LOGIN_ENABLED=True,
            PRACTICE_DESK_ENABLED=True,
            PRACTICE_DESK_USER_IDS=",".join(str(uid) for uid in listed),
        )
        self.qr.reset_limits()
        self.addCleanup(self._cleanup)

    def _account(self, name, role, *, bound, profile):
        user = User(
            username=f"qr_{name}_{self.suffix}",
            password_hash="synthetic-unused",
            role=role,
            is_active=True,
            wechat_openid=f"synthetic-openid-{name}-{self.suffix}" if bound else None,
        )
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        if profile:
            row = StudentProfile(full_name="扫码合成" + name, user_id=user.id)
            db.session.add(row)
            db.session.flush()
            self.profile_ids.append(row.id)
        return user.id

    def _cleanup(self):
        self.app.config.update(self.saved)
        self.qr.reset_limits()
        with self.app.app_context():
            PracticeQrLogin.query.delete()
            StudentProfile.query.filter(StudentProfile.id.in_(self.profile_ids)).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    # ---- helpers ----

    def browser(self, next_url="/practice"):
        client = self.app.test_client()
        page = client.get(f"/login?next={next_url}&entry=qr")
        self.assertEqual(page.status_code, 200)
        with client.session_transaction() as session:
            csrf = session.get(self.qr.CSRF_KEY)
        client.csrf = csrf
        return client

    def post(self, client, path, body=None, headers=None):
        return client.post(
            "/api/practice/qr-login" + path,
            json=body or {},
            headers={"X-CSRF-Token": client.csrf or "", **ORIGIN, **(headers or {})},
        )

    def create(self, client, next_url="/practice"):
        nonce = secrets.token_urlsafe(24)
        with patch(PATCH_NONCE, return_value=nonce):
            response = self.post(client, "/create", {"next": next_url})
        return response, self.qr.PREFIX + nonce

    def status(self, client, ticket):
        return client.get("/api/practice/qr-login/status", query_string={"ticket": ticket})

    def phone(self, user_id):
        from api.auth_utils import issue_token

        with self.app.app_context():
            _, token = issue_token(db.session.get(User, user_id))
        client = self.app.test_client()
        client.auth = {"Authorization": "Bearer " + token}
        return client

    def phone_post(self, phone, action, code):
        return phone.post(
            f"/api/practice/qr-login/{action}", json={"code": code}, headers=phone.auth
        )

    def signed_in(self, client):
        with client.session_transaction() as session:
            return session.get("_user_id")

    def ready(self, client=None, user_id=None):
        """A browser whose request the phone has scanned and confirmed."""
        client = client or self.browser()
        created, code = self.create(client)
        self.assertEqual(created.status_code, 200, created.json)
        phone = self.phone(user_id or self.a)
        self.assertEqual(self.phone_post(phone, "scan", code).status_code, 200)
        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 200)
        return client, created.json["ticket"], code, phone

    def row(self, ticket):
        with self.app.app_context():
            row = db.session.get(PracticeQrLogin, ticket)
            db.session.expunge(row)
            return row

    def set_user(self, user_id, **fields):
        with self.app.app_context():
            user = db.session.get(User, user_id)
            for key, value in fields.items():
                setattr(user, key, value)
            db.session.commit()

    # ---- tests ----

    def test_flag_off_or_bad_pilot_list_hides_entry_and_creates_nothing(self):
        cases = (
            {"PRACTICE_QR_LOGIN_ENABLED": False},
            {"PRACTICE_DESK_ENABLED": False},
            {"PRACTICE_DESK_USER_IDS": ""},
            {"PRACTICE_DESK_USER_IDS": f"{self.a},abc"},
            {"PRACTICE_DESK_USER_IDS": f"0{self.a}"},
            {"PRACTICE_QR_LOGIN_ENABLED": "1"},  # only the boolean True switches it on
        )
        on = dict(self.app.config)
        for case in cases:
            self.app.config.update({k: on[k] for k in self.saved}, **case)
            client = self.app.test_client()
            page = client.get("/login?next=/practice&entry=qr").get_data(as_text=True)
            self.assertNotIn("qrLogin", page, case)
            self.assertNotIn("小程序扫码登录", page, case)
            self.assertIn('name="password"', page)
            with client.session_transaction() as session:
                self.assertNotIn(self.qr.CSRF_KEY, session)
                session[self.qr.CSRF_KEY] = "synthetic-csrf"
            client.csrf = "synthetic-csrf"
            self.assertEqual(self.create(client)[0].status_code, 404, case)
            self.assertEqual(self.status(client, 1).json["state"], "disabled")
            today = self.phone(self.a).get(
                "/api/miniprogram/student/tasks/today", headers=self.phone(self.a).auth
            )
            self.assertIs(today.json.get("practice_qr_login"), False, case)
        with self.app.app_context():
            self.assertEqual(PracticeQrLogin.query.count(), 0)
        # The ordinary login page and password login are unchanged.
        self.app.config.update({k: on[k] for k in self.saved})
        plain = self.app.test_client().get("/login?next=/practice").get_data(as_text=True)
        self.assertNotIn("qrLogin", plain)
        password = secrets.token_urlsafe(12)
        with self.app.app_context():
            user = db.session.get(User, self.b)
            user.set_password(password)
            username = user.username
            db.session.commit()
        login = self.app.test_client().post(
            "/login?next=/practice", data={"username": username, "password": password}
        )
        self.assertEqual(login.status_code, 302)
        self.assertTrue(login.headers["Location"].endswith("/practice"))

    def test_entry_only_on_the_pilot_address(self):
        plain = self.app.test_client().get("/login?next=/practice").get_data(as_text=True)
        self.assertNotIn("qrLogin", plain)
        page = self.app.test_client().get("/login?next=/practice&entry=qr")
        body = page.get_data(as_text=True)
        self.assertIn('id="qrLogin"', body)
        self.assertIn("小程序扫码登录", body)
        self.assertIn("js/practice_qr_login.js", body)
        self.assertIn('name="password"', body)  # password login stays on the page
        self.assertIn('href="/classroom"', body)
        self.assertIn("js/login-atlas.js", body)

    def test_full_flow_signs_in_only_the_confirming_student(self):
        client = self.browser()
        created, code = self.create(client)
        self.assertEqual(created.status_code, 200, created.json)
        data = created.json
        nonce = code.split(":")[-1]
        self.assertNotIn(nonce, created.get_data(as_text=True))
        self.assertIn("no-store", created.headers["Cache-Control"])
        self.assertEqual(len(data["qr"]), len(data["qr"][0]))
        self.assertEqual(data["expires_in"], 120)
        self.assertEqual(self.status(client, data["ticket"]).json["state"], "waiting")

        phone = self.phone(self.a)
        scanned = self.phone_post(phone, "scan", code)
        self.assertEqual(scanned.status_code, 200, scanned.json)
        self.assertEqual(scanned.json["short_code"], data["short_code"])
        self.assertEqual(scanned.json["account"], "扫***a")
        self.assertNotIn("openid", scanned.get_data(as_text=True))
        self.assertEqual(self.status(client, data["ticket"]).json["state"], "scanned")
        early = self.post(client, "/consume", {"ticket": data["ticket"]})
        self.assertEqual(early.status_code, 409)
        self.assertIsNone(self.signed_in(client))

        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 200)
        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 200)  # repeat
        self.assertEqual(self.status(client, data["ticket"]).json["state"], "confirmed")
        done = self.post(client, "/consume", {"ticket": data["ticket"]})
        self.assertEqual(done.status_code, 200, done.json)
        self.assertEqual(done.json["redirect"], "/practice")
        self.assertEqual(self.signed_in(client), str(self.a))
        self.assertTrue(self.status(client, data["ticket"]).json["signed_in"])

        again = self.post(client, "/consume", {"ticket": data["ticket"]})
        self.assertNotEqual(again.status_code, 200)
        self.assertEqual(self.phone_post(phone, "scan", code).status_code, 410)
        row = self.row(data["ticket"])
        self.assertEqual(row.status, "consumed")
        stored = " ".join(str(v) for v in vars(row).values())
        self.assertNotIn(nonce, stored)
        self.assertNotIn(f"synthetic-openid-a-{self.suffix}", stored)
        self.assertNotIn(client.csrf, stored)

    def test_teacher_parent_admin_guest_and_ineligible_students_cannot_approve(self):
        client = self.browser()
        _, code = self.create(client)
        refusers = [
            *self.others.values(),
            self.unbound,
            self.unlisted,
            self.no_profile,
        ]
        for user_id in refusers:
            response = self.phone_post(self.phone(user_id), "scan", code)
            self.assertIn(response.status_code, (403,), (user_id, response.json))
            self.assertEqual(self.phone_post(self.phone(user_id), "confirm", code).status_code, 403)
        self.assertEqual(self.phone_post(self.phone(self.a), "scan", code).status_code, 200)
        no_token = self.app.test_client().post("/api/practice/qr-login/scan", json={"code": code})
        self.assertEqual(no_token.status_code, 401)
        self.set_user(self.b, is_active=False)
        self.assertEqual(self.phone_post(self.phone(self.b), "scan", code).status_code, 403)

    def test_two_phones_race_and_the_short_code_alone_logs_nobody_in(self):
        client = self.browser()
        created, code = self.create(client)
        phone_a, phone_b = self.phone(self.a), self.phone(self.b)
        self.assertEqual(self.phone_post(phone_a, "scan", code).status_code, 200)
        for action in ("scan", "confirm", "cancel"):
            self.assertEqual(self.phone_post(phone_b, action, code).status_code, 409, action)
        guess = self.qr.PREFIX + created.json["short_code"]
        self.assertEqual(self.phone_post(phone_b, "scan", guess).status_code, 400)
        self.assertEqual(self.phone_post(phone_a, "confirm", code).status_code, 200)
        self.assertEqual(
            self.post(client, "/consume", {"ticket": created.json["ticket"]}).status_code, 200
        )
        self.assertEqual(self.signed_in(client), str(self.a))

    def test_bad_formats_are_refused_without_following_them(self):
        phone = self.phone(self.a)
        for code in (
            None,
            123,
            "",
            "https://evil.example/login",
            "sp-qr-login:1:short",
            "sp-qr-login:2:" + "a" * 32,
            "sp-qr-login:1:" + "a" * 32 + "\n",
            "sp-qr-login:1:" + "a" * 31 + "/",
            "x" * 5000,
        ):
            response = self.phone_post(phone, "scan", code)
            self.assertEqual(response.status_code, 400, code)
            self.assertEqual(response.json["error"], "invalid_code")
        unknown = self.phone_post(phone, "scan", self.qr.PREFIX + "b" * 32)
        self.assertEqual(unknown.status_code, 404)

    def test_phone_cancel_browser_cancel_and_timeout(self):
        client = self.browser()
        created, code = self.create(client)
        phone = self.phone(self.a)
        self.phone_post(phone, "scan", code)
        cancelled = self.phone_post(phone, "cancel", code)
        self.assertEqual(cancelled.json["state"], "cancelled")
        self.assertEqual(self.status(client, created.json["ticket"]).json["state"], "cancelled")
        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 410)
        self.assertEqual(
            self.post(client, "/consume", {"ticket": created.json["ticket"]}).status_code, 410
        )

        created, code = self.create(client)
        self.assertEqual(
            self.post(client, "/browser/cancel", {"ticket": created.json["ticket"]}).status_code,
            200,
        )
        self.assertEqual(self.phone_post(phone, "scan", code).status_code, 410)

        created, code = self.create(client)
        self.phone_post(phone, "scan", code)
        self.phone_post(phone, "confirm", code)
        with self.app.app_context():
            row = db.session.get(PracticeQrLogin, created.json["ticket"])
            row.expires_at = utcnow_naive() - timedelta(seconds=1)
            db.session.commit()
        self.assertEqual(self.status(client, created.json["ticket"]).json["state"], "expired")
        self.assertEqual(
            self.post(client, "/consume", {"ticket": created.json["ticket"]}).status_code, 410
        )
        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 410)
        self.assertIsNone(self.signed_in(client))

    def test_refresh_voids_the_old_code_and_old_tabs_are_told(self):
        client = self.browser()
        first, old_code = self.create(client)
        second, new_code = self.create(client)
        phone = self.phone(self.a)
        self.assertEqual(self.phone_post(phone, "scan", old_code).status_code, 410)
        self.assertEqual(self.status(client, first.json["ticket"]).json["state"], "replaced")
        self.phone_post(phone, "scan", new_code)
        self.phone_post(phone, "confirm", new_code)
        stale_tab = self.post(client, "/consume", {"ticket": first.json["ticket"]})
        self.assertEqual(stale_tab.status_code, 409)
        self.assertIsNone(self.signed_in(client))
        self.assertEqual(
            self.post(client, "/consume", {"ticket": second.json["ticket"]}).status_code, 200
        )

    def test_another_browser_cannot_consume(self):
        client, ticket, code, _ = self.ready()
        other = self.browser()
        response = self.post(other, "/consume", {"ticket": ticket})
        self.assertEqual(response.status_code, 410)
        self.assertIsNone(self.signed_in(other))
        # The QR picture alone is no help either: the other browser has no proof.
        self.assertEqual(self.status(other, ticket).json["state"], "expired")
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 200)

    def test_concurrent_consume_signs_in_once(self):
        client, ticket, _, _ = self.ready()
        cookie = client.get_cookie("session")
        results, barrier = [], threading.Barrier(6)

        def attempt():
            tab = self.app.test_client()
            tab.set_cookie(cookie.key, cookie.value)
            barrier.wait()
            with self.app.app_context():
                response = tab.post(
                    "/api/practice/qr-login/consume",
                    json={"ticket": ticket},
                    headers={"X-CSRF-Token": client.csrf, **ORIGIN},
                )
                results.append(response.status_code)

        threads = [threading.Thread(target=attempt) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results.count(200), 1, results)
        self.assertTrue(all(code in (200, 409, 410) for code in results), results)
        self.assertEqual(self.row(ticket).status, "consumed")

    def test_binding_pilot_profile_and_flag_changes_invalidate_requests(self):
        changes = (
            ("unbind", lambda: self.set_user(self.a, wechat_openid=None)),
            ("rebind", lambda: self.set_user(self.a, wechat_openid="synthetic-openid-new")),
            ("disable", lambda: self.set_user(self.a, is_active=False)),
            ("unlist", lambda: self.app.config.update(PRACTICE_DESK_USER_IDS=str(self.b))),
            ("desk off", lambda: self.app.config.update(PRACTICE_DESK_ENABLED=False)),
            ("flag off", lambda: self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=False)),
            ("profile", self._delete_profile_a),
        )
        on = {k: self.app.config[k] for k in self.saved}
        openid = f"synthetic-openid-a-{self.suffix}"
        for name, change in changes:
            client, ticket, _, _ = self.ready()
            change()
            response = self.post(client, "/consume", {"ticket": ticket})
            self.assertIn(response.status_code, (403, 404), name)
            self.assertIsNone(self.signed_in(client), name)
            self.app.config.update(on)
            self.set_user(self.a, wechat_openid=openid, is_active=True)
            self._restore_profile_a()
            self.assertEqual(
                self.post(client, "/consume", {"ticket": ticket}).status_code, 410, name
            )

        # A rebind between scan and confirm is refused at the phone as well.
        client = self.browser()
        _, code = self.create(client)
        phone = self.phone(self.a)
        self.phone_post(phone, "scan", code)
        self.set_user(self.a, wechat_openid="synthetic-openid-other")
        self.assertEqual(self.phone_post(self.phone(self.a), "confirm", code).status_code, 403)

    def _delete_profile_a(self):
        with self.app.app_context():
            StudentProfile.query.filter_by(user_id=self.a).update({"is_deleted": True})
            db.session.commit()

    def _restore_profile_a(self):
        with self.app.app_context():
            StudentProfile.query.filter_by(user_id=self.a).update({"is_deleted": False})
            db.session.commit()

    def test_an_existing_session_is_never_replaced_silently(self):
        signed = self.browser()
        with signed.session_transaction() as session:
            session["_user_id"] = str(self.b)
            session["_fresh"] = True
        self.assertEqual(self.create(signed)[0].json["error"], "signed_in")

        exam = self.browser()
        with exam.session_transaction() as session:
            session["mock_exam_session_id"] = 7
        self.assertEqual(self.create(exam)[0].json["error"], "exam")

        with patch("services.practice_materials.room_active", return_value=True):
            self.assertEqual(self.create(self.browser())[0].json["error"], "classroom")

        # Signed in as B in another tab after the code was shown: A must not replace B.
        client, ticket, _, _ = self.ready()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.b)
            session["_fresh"] = True
        response = self.post(client, "/consume", {"ticket": ticket})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.signed_in(client), str(self.b))
        with self.app.app_context():
            # The three refused browsers created nothing; only the confirmed request exists.
            self.assertEqual(PracticeQrLogin.query.count(), 1)

    def password_login(self, client, user_id):
        password = secrets.token_urlsafe(20)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            user.set_password(password)
            name = user.username
            db.session.commit()
        response = client.post("/login", data={"username": name, "password": password})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.signed_in(client), str(user_id))

    def test_identity_changes_in_the_browser_void_its_unfinished_request(self):
        """W4.1-2: password sign-in, sign-out and classroom entry end the QR request this
        browser started, in the database too, so no later step can bring it back."""
        # A only scanned: B signs in with a password in the same browser.
        client = self.browser()
        created, code = self.create(client)
        phone = self.phone(self.a)
        self.assertEqual(self.phone_post(phone, "scan", code).status_code, 200)
        self.password_login(client, self.b)
        self.assertEqual(self.row(created.json["ticket"]).status, "cancelled")
        self.assertEqual(self.phone_post(phone, "confirm", code).status_code, 410)
        self.assertEqual(self.signed_in(client), str(self.b))

        # A confirmed, the browser never finished. B signs in, then signs out; an old copy
        # of the session cookie (an old tab, a back-up of the profile) is replayed too.
        client, ticket, _, _ = self.ready()
        before = client.get_cookie("session").value
        self.password_login(client, self.b)
        self.assertEqual(self.row(ticket).status, "cancelled")
        # The request is gone from this browser, so the old ticket finds nothing; B stays.
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
        self.assertEqual(self.signed_in(client), str(self.b))
        self.assertEqual(client.get("/logout").status_code, 302)
        self.assertIsNone(self.signed_in(client))
        self.assertEqual(self.status(client, ticket).json["state"], "expired")
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
        self.assertIsNone(self.signed_in(client))
        client.set_cookie("session", before)
        self.assertEqual(self.status(client, ticket).json["state"], "cancelled")
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
        self.assertIsNone(self.signed_in(client))

        # Signing out alone ends it as well, and so does a teacher opening a classroom room.
        client, ticket, _, _ = self.ready()
        self.assertEqual(client.get("/logout").status_code, 302)
        self.assertEqual(self.row(ticket).status, "cancelled")
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)

        passcode = secrets.token_urlsafe(12)
        saved = self.app.config.get("CLASSROOM_PASSCODE")
        self.app.config["CLASSROOM_PASSCODE"] = passcode
        self.addCleanup(self.app.config.update, {"CLASSROOM_PASSCODE": saved})
        client, ticket, _, _ = self.ready()
        opened = client.post("/classroom", data={"passcode": passcode, "next": "/practice"})
        self.assertEqual(opened.status_code, 302)
        self.assertEqual(self.row(ticket).status, "cancelled")
        self.assertIsNone(self.signed_in(client))

        # Password sign-in and the session it makes are unchanged; a request made after the
        # change still works from scratch.
        client = self.browser()
        self.password_login(client, self.b)
        self.assertEqual(client.get("/logout").status_code, 302)
        client = self.browser()
        client, ticket, _, _ = self.ready(client)
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 200)
        self.assertEqual(self.signed_in(client), str(self.a))

    def restart(self, **config):
        """What a deploy does: new configuration, then the startup schema step."""
        self.app.config.update(config)
        with self.app.app_context():
            self.qr.ensure_schema(db.engine)

    def test_turning_the_feature_off_and_on_never_revives_old_requests(self):
        """W4.1-4: the flag and pilot list change only with a restart, and every start ends
        the requests the previous run left unfinished."""
        signed = self.browser()
        _, ticket, _, _ = self.ready(signed, user_id=self.b)
        self.assertEqual(self.post(signed, "/consume", {"ticket": ticket}).status_code, 200)

        # Confirmed before the switch-off; only the read-only poll runs while it is off.
        client, ticket, _, _ = self.ready()
        self.restart(PRACTICE_QR_LOGIN_ENABLED=False)
        self.assertEqual(self.status(client, ticket).json["state"], "disabled")
        self.restart(PRACTICE_QR_LOGIN_ENABLED=True)
        self.assertEqual(self.status(client, ticket).json["state"], "cancelled")
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
        self.assertIsNone(self.signed_in(client))

        # Nobody touches it at all while it is off, and the pilot list change works the same.
        for off in ({"PRACTICE_QR_LOGIN_ENABLED": False}, {"PRACTICE_DESK_ENABLED": False}):
            client, ticket, _, _ = self.ready()
            waiting = self.browser()
            created, code = self.create(waiting)
            self.restart(**off)
            self.restart(PRACTICE_QR_LOGIN_ENABLED=True, PRACTICE_DESK_ENABLED=True)
            self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
            self.assertIsNone(self.signed_in(client))
            self.assertEqual(self.phone_post(self.phone(self.a), "scan", code).status_code, 410)

        # The account that signed in before the restarts stays signed in.
        self.assertEqual(self.signed_in(signed), str(self.b))
        self.assertEqual(signed.get("/practice").status_code, 200)
        # A fresh request after the restarts works.
        client, ticket, _, _ = self.ready()
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 200)

    def test_a_restart_ends_requests_without_saying_the_phone_cancelled(self):
        """W4.2-7: a request ended by the server reads as expired-and-refresh on both screens;
        only the phone's own cancel is reported as the phone cancelling."""
        signed = self.browser()
        _, ticket, _, _ = self.ready(signed, user_id=self.b)
        self.assertEqual(self.post(signed, "/consume", {"ticket": ticket}).status_code, 200)
        phone = self.phone(self.a)
        waiting = self.browser()
        created, waiting_code = self.create(waiting)
        scanned = self.browser()
        seen, scanned_code = self.create(scanned)
        self.assertEqual(self.phone_post(phone, "scan", scanned_code).status_code, 200)
        confirmed, confirmed_ticket, _, _ = self.ready()
        self.restart()

        for client, ticket in (
            (waiting, created.json["ticket"]),
            (scanned, seen.json["ticket"]),
            (confirmed, confirmed_ticket),
        ):
            reply = self.status(client, ticket).json
            self.assertEqual((reply["state"], reply["ended_by"]), ("cancelled", "server"))
            self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 410)
            self.assertIsNone(self.signed_in(client))
        for action, code in (("scan", waiting_code), ("confirm", scanned_code)):
            refused = self.phone_post(phone, action, code)
            self.assertEqual(refused.status_code, 410)
            self.assertNotIn("取消", refused.json["message"])
        self.assertEqual(self.signed_in(signed), str(self.b))

        # A new code works, and a real cancel on the phone is still reported as one.
        fresh, code = self.create(waiting)
        self.assertEqual(self.phone_post(phone, "scan", code).status_code, 200)
        self.assertEqual(self.phone_post(phone, "cancel", code).status_code, 200)
        reply = self.status(waiting, fresh.json["ticket"]).json
        self.assertEqual((reply["state"], reply["ended_by"]), ("cancelled", "phone"))
        self.assertIn("取消", self.phone_post(phone, "confirm", code).json["message"])

    def test_startup_upgrades_a_table_from_before_the_reason_column(self):
        from sqlalchemy import create_engine, inspect, text

        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE practice_qr_login (id INTEGER PRIMARY KEY, scan_digest"
                    " VARCHAR(64) NOT NULL UNIQUE, browser_digest VARCHAR(64) NOT NULL, status"
                    " VARCHAR(16) NOT NULL, expires_at DATETIME NOT NULL, user_id INTEGER,"
                    " binding_digest VARCHAR(64), created_at DATETIME NOT NULL, scanned_at"
                    " DATETIME, confirmed_at DATETIME, finished_at DATETIME)"
                )
            )
            for index, status in enumerate(("scanned", "consumed", "cancelled")):
                connection.execute(
                    text(
                        "INSERT INTO practice_qr_login (scan_digest, browser_digest, status,"
                        " expires_at, created_at) VALUES (:s, :b, :status, :t, :t)"
                    ),
                    {"s": f"s{index}", "b": "b", "status": status, "t": utcnow_naive()},
                )
        self.qr.ensure_schema(engine)
        self.qr.ensure_schema(engine)  # repeatable
        with engine.connect() as connection:
            columns = {c["name"] for c in inspect(connection).get_columns("practice_qr_login")}
            rows = connection.execute(
                text("SELECT status, ended_by FROM practice_qr_login ORDER BY id")
            ).all()
        self.assertIn("ended_by", columns)
        self.assertEqual(
            [tuple(row) for row in rows],
            [("cancelled", "server"), ("consumed", None), ("cancelled", None)],
        )

    def test_students_take_turns_on_one_computer(self):
        client, ticket, code_a, _ = self.ready(user_id=self.a)
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 200)
        self.assertEqual(self.signed_in(client), str(self.a))
        client.get("/logout")
        self.assertIsNone(self.signed_in(client))
        # A's used code cannot serve B.
        self.assertEqual(self.phone_post(self.phone(self.b), "scan", code_a).status_code, 410)
        client = self.browser()
        _, ticket, _, _ = self.ready(client, user_id=self.b)
        self.assertEqual(self.post(client, "/consume", {"ticket": ticket}).status_code, 200)
        self.assertEqual(self.signed_in(client), str(self.b))

    def test_landing_page_is_a_validated_student_path(self):
        with self.app.test_request_context():
            for value, expected in (
                ("/practice", "/practice"),
                ("/student/today", "/student/today"),
                (
                    "/listening/jijing/x_1?task_id=3&token=t",
                    "/listening/jijing/x_1?task_id=3&token=t",
                ),
                ("https://evil.example/", "/practice"),
                ("//evil.example/x", "/practice"),
                ("/\\evil.example", "/practice"),
                ("/admin", "/practice"),
                ("/tasks", "/practice"),
                ("/practice/../admin", "/practice"),
                ("/practice/%2e%2e/admin", "/practice"),
                ("/login?next=//evil.example", "/practice"),
                ("javascript:alert(1)", "/practice"),
                ("", "/practice"),
            ):
                self.assertEqual(self.qr.safe_target(value), expected, value)
        client = self.browser(next_url="//evil.example")
        _, ticket, _, _ = self.ready(client)
        self.assertEqual(
            self.post(client, "/consume", {"ticket": ticket}).json["redirect"], "/practice"
        )

    def test_browser_writes_need_csrf_same_origin_and_json(self):
        client = self.browser()
        self.assertEqual(
            self.post(client, "/create", headers={"X-CSRF-Token": "wrong"}).status_code, 403
        )
        self.assertEqual(
            self.post(client, "/create", headers={"Origin": "https://evil.example"}).status_code,
            403,
        )
        self.assertEqual(
            self.post(client, "/create", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403
        )
        form = client.post(
            "/api/practice/qr-login/create",
            data={"next": "/practice"},
            headers={"X-CSRF-Token": client.csrf, **ORIGIN},
        )
        self.assertEqual(form.status_code, 400)
        self.assertEqual(client.get("/api/practice/qr-login/create").status_code, 405)
        with self.app.app_context():
            self.assertEqual(PracticeQrLogin.query.count(), 0)

    def test_status_poll_never_writes_and_is_rate_limited(self):
        client = self.browser()
        created, _ = self.create(client)
        writes = []

        def record(conn, cursor, statement, *args):
            if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
                writes.append(statement)

        with self.app.app_context():
            engine = db.engine
        event.listen(engine, "before_cursor_execute", record)
        try:
            for _ in range(10):
                response = self.status(client, created.json["ticket"])
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["Cache-Control"])
        finally:
            event.remove(engine, "before_cursor_execute", record)
        self.assertEqual(writes, [])
        codes = [self.status(client, created.json["ticket"]).status_code for _ in range(60)]
        self.assertIn(429, codes)
        creates = [self.create(client)[0].status_code for _ in range(8)]
        self.assertIn(429, creates)

    def test_capability_flag_in_the_existing_home_response(self):
        for user_id, expected in ((self.a, True), (self.unlisted, False), (self.unbound, False)):
            phone = self.phone(user_id)
            response = phone.get("/api/miniprogram/student/tasks/today", headers=phone.auth)
            self.assertEqual(response.status_code, 200)
            self.assertIs(response.json["practice_qr_login"], expected, user_id)

    def test_cleanup_removes_long_expired_requests(self):
        client = self.browser()
        created, _ = self.create(client)
        with self.app.app_context():
            row = db.session.get(PracticeQrLogin, created.json["ticket"])
            row.expires_at = utcnow_naive() - timedelta(hours=1)
            db.session.commit()
            self.assertEqual(self.qr.cleanup(), 1)
            self.assertEqual(PracticeQrLogin.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
