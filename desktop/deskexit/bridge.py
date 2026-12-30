"""Single isolated test parent. No socket, page-operated control or real login."""

import json
import re
import secrets
import sys
from pathlib import Path

from flask_login import current_user, user_logged_in

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from deskroutes.bridge import handle
from deskroutes.lab import Lab
from deskroutes.render import insert, page
from desksession import channel as c
from retain import device

HOME = c.HOME
OUT = HOME + "logout"
USERS = {"a": "1", "b": "2"}
READ = {"/catalog?scope=free", "/catalog?scope=task", "/routes/snapshot"}
POST = {
    "/" + p
    for p in "check study change return review retain marks saved locate context routes/check routes/paper".split()
}


def denied(state, status=403):
    return dict(state=state, status=status, body="{}", headers={})


def reader(login):
    """Bind a single D43 bootstrap without exposing another choice or login endpoint."""
    html = insert(page(), "</head>", '<link rel="stylesheet" href="/exit.css"></head>')
    html = insert(html, '<a href="/">', f'<a href="{HOME}">')
    html = insert(html, '<section id="signIn"', '<div hidden><section id="signIn"')
    html = insert(html, '<dialog id="clearDialog"', '</div><dialog id="clearDialog"')
    data = json.dumps(login, separators=(",", ":"))
    label = "退出账号" if login["lang"] == "zh" else "Sign out"
    return insert(
        html,
        '<script src="/reader.js">',
        f'<aside id="bootExit"><a href="{OUT}">{label}</a></aside>'
        '<section id="exitGate" hidden role="status" tabindex="-1"><div>'
        '<p id="exitMessage"></p><button id="exitRetry" hidden></button></div></section>'
        f'<script src="/exit.js" data-start=\'{data}\'></script>\n<script src="/reader.js">',
    )


class Desk:
    def __init__(self, lab, lang, *, testing=False):
        if testing is not True or lang not in ("zh", "en") or not isinstance(lab, Lab):
            raise ValueError("Explicit offline fixture required")
        self.lab, self.lang = lab, lang
        self.app = c.make_app()
        self.client = self.app.test_client()
        self.round = self.bound = self.choice = self.document = None
        self.user = None
        self.assets = set(re.findall(r'(?:href|src)="(/[^"]+\.(?:css|js))"', page()))
        # Unlike an owner or Flask-Login user id, this rotates on *every* login.
        user_logged_in.connect(self.rotated, self.app, weak=False)

        @self.app.after_request
        def witness(response):
            self.user = current_user.get_id() if current_user.is_authenticated else None
            return response

    def rotated(self, sender, user, **extra):
        self.round = (user.get_id(), secrets.token_hex(16))

    def revoke(self):
        self.document = self.choice = None
        self.lab.login(self.lang, None)

    def get(self, path, headers=None):
        return self.client.get(
            path, base_url=c.ORIGIN, headers=c.CLIENT if headers is None else headers
        )

    def access(self, headers=None):
        home = self.get(HOME, headers)
        uid = self.user
        status = home.status_code
        if status == 302 and home.location == c.EXAM:
            return dict(state="exam", status=status, headers={"Location": [home.location]})
        if status != 200:
            return denied("closed", status)
        identity = self.get(c.IDENTITY)
        if (
            uid is None
            and self.user is None
            and 'name="password"' in home.text
            and (identity.status_code == 401 and identity.json["error"] == "login_required")
        ):
            return dict(state="guest", status=200, headers={})
        if not self.bound or self.bound != self.round or uid != self.bound[0] or uid != self.user:
            return denied("changed")
        if identity.status_code != 200 or not identity.json.get("ok"):
            return denied("closed")
        owner = identity.json["owner_key"]
        if not owner or f'data-owner="{owner}"' not in home.text or "data-desk-v2" not in home.text:
            return denied("changed")
        return dict(state="desk", status=200, headers={})

    def login(self, sample, headers):
        return self.client.post(
            "/login",
            data={"username": "sample" + USERS[sample]},
            base_url=c.ORIGIN,
            headers=headers,
        )

    def main(self, path, headers, form=None, *, acknowledge=False):
        """Forward only exact desktop navigations. The Node parent owns the exit fence."""
        with self.lab.library.lock:
            if path == HOME:
                return self.access(headers)
            if path == "/login":
                choice, self.choice = self.choice, None
                if (
                    not choice
                    or self.bound
                    or not isinstance(form, dict)
                    or set(form) != {"choice", "sample"}
                    or form["choice"] != choice
                    or form["sample"] not in USERS
                    or self.access()["state"] != "guest"
                ):
                    return denied("changed")
                reply = self.login(form["sample"], headers)
                if reply.status_code == 302 and reply.location == HOME:
                    self.bound = self.round
            elif path == OUT:
                # Test parent serializes this final admission read and dispatch.
                # The real route alone would also log out a student in an exam.
                access = self.access()
                if access["state"] == "exam" or (access["state"] == "changed" and not acknowledge):
                    return access
                self.revoke()
                reply = self.get(OUT, headers)
            else:
                return denied("blocked")
            return dict(
                state="redirect",
                status=reply.status_code,
                headers={"Location": reply.headers.getlist("Location")},
            )

    def mount(self, expected, *, confirmed=False):
        with self.lab.library.lock:
            view = self.access()["state"]
            if view != expected:
                return denied(view)
            self.revoke()
            if view == "guest" and (not self.bound or confirmed):
                self.bound = None
                self.choice = secrets.token_hex(16)
                return dict(state=view, choice=self.choice)
            if view != "desk":
                return denied("expired" if view == "guest" else view)
            sample = next(s for s, i in USERS.items() if i == self.bound[0])
            # Invoke the inherited host directly. No D43 login route reaches the browser.
            challenge = self.lab.client(self.lang).get("/entry").json["challenge"]
            record = self.lab.enter(self.lang, sample, challenge)
            self.document = record["session"]
            return dict(state=view, body=reader(record))

    def check(self, token):
        if not token or token != self.document:
            return "stale"
        state = self.access()["state"]
        if state != "desk":
            self.revoke()
            return "expired" if state == "guest" else state
        return state

    def mock(self, path, method, token=None, body=None):
        with self.lab.library.lock:
            asset = method == "GET" and path in self.assets
            if not asset:
                if not (method == "GET" and path in READ or method == "POST" and path in POST):
                    return denied("blocked")
                state = self.check(token)
                if state != "desk":
                    return denied(state)
            result = handle(
                self.lab,
                dict(
                    lang=self.lang,
                    path=path,
                    method=method,
                    body=body,
                    headers={"X-Rehearsal": token} if token else {},
                ),
            )
            if result["status"] == 401:
                self.revoke()
                return denied("expired", 401)
            return dict(state="mock", **result)

    def control(self, name, args):
        if name == "run":
            c.running(self.app)
        elif name == "replace":
            c.replace_sitting(self.app)
        elif name == "relogin":
            self.login(args[0], c.CLIENT)
        elif name == "expire":
            self.client = self.app.test_client()
        elif name == "pause":
            self.app.config["PRACTICE_DESKTOP_ADMISSION_PAUSED"] = args[0]
        elif name == "upgrade":
            self.app.config["PRACTICE_DESKTOP_MIN_VERSION"] = "9.0.0" if args[0] else ""
        elif name == "channel":
            self.app.config["PRACTICE_DESKTOP_ENABLED"] = args[0]
        elif name in ("fail", "paper", "assignment", "fault"):
            return handle(self.lab, dict(control=name, args=args))
        elif name == "readerExpired":
            self.lab.expire(self.lang)
        else:
            raise ValueError("Unknown test event")
        return {"ok": True}

    def packet(self, op, **data):
        calls = dict(
            main=self.main,
            mount=self.mount,
            mock=self.mock,
            check=self.check,
            access=self.access,
            control=self.control,
        )
        return calls[op](**data)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--offline-fixture":
        raise SystemExit(2)
    key = device.create()
    try:
        with Lab(key) as lab:
            desk = Desk(lab, sys.argv[2], testing=True)
            for line in sys.stdin:
                print(json.dumps(desk.packet(**json.loads(line))), flush=True)
            for db, before in lab.images:
                assert db.total_changes == 0 and db.serialize() == before
    finally:
        device.destroy(key)
    assert sys.modules["app"] is sys.modules["config"] is None
