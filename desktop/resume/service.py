"""Session check and route dispatch share the same lock, including ticket rotation."""

import secrets
import sqlite3
from pathlib import Path

from flask import g, request, send_from_directory
from notes import service
from reader.library import CLIENTS
from reader.progress import Invalid
from reader.service import read_event
from reader.source import Unavailable

WEB = Path(__file__).with_name("web")
HEADER = "X-Rehearsal"


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/resume.css">'),
        ("</header>", (WEB / "account.html").read_text()),
        ('<div id="gate"', (WEB / "login.html").read_text()),
        ('<button id="resume"', '<button id="startReading" hidden></button>'),
        ('<script src="/reader.js">', '<script src="/resume.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible notes template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html.replace("<body>", '<body class="signedOut">')


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    library = host.library
    app = service.create_app(library, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.before_request
    def authorize():
        if request.path == "/" or request.path.endswith((".js", ".css")):
            return
        library.lock.acquire()
        g.locked = True
        if request.path in ("/entry", "/login"):
            return
        token, identity = host.sessions.get(language, (None, None))
        if not token or token != request.headers.get(HEADER):
            return {"error": "sign_in"}, 401
        if request.path == "/logout":
            return
        try:
            if library._login(language, "free", library.now()) is not identity:
                raise Unavailable
        except Unavailable:
            host.login(language, None)
            return {"error": "sign_in"}, 401
        try:
            host.verify_files()
        except (ValueError, OSError) as error:
            raise Unavailable from error

    @app.teardown_request
    def unlock(error):
        if g.pop("locked", False):
            library.lock.release()

    @app.errorhandler(sqlite3.Error)
    def storage_error(error):
        return {"error": "storage"}, 503

    @app.get("/resume.js")
    @app.get("/resume.css")
    def resume_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.get("/entry")
    def entry():
        if request.method != "GET" or request.args or request.get_data():
            raise Invalid
        host.challenges[language] = challenge = secrets.token_urlsafe(24)
        return dict(lang=language, challenge=challenge, receipts=True)

    @app.post("/login")
    def login():
        event = read_event()
        if set(event) != {"sample", "challenge"}:
            raise Invalid
        return host.enter(language, **event)

    @app.post("/logout")
    def logout():
        if read_event():
            raise Invalid
        host.login(language, None)
        return {"ok": True}

    return app
