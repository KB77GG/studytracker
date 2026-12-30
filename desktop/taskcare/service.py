"""No new data routes. The optional host classifies storage failures at their source."""

import sqlite3
from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from reader.progress import Conflict, Invalid
from reader.service import read_event
from reader.source import Unavailable
from resume.progress import WriteRejected
from shelf.catalog import Listing, Review
from taskdesk.library import Menu
from taskresume import service
from taskresume.library import Home

from .library import RecordsChanged, session_probe

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/taskcare.css">'),
        ('<div id="gate"', (WEB / "care.html").read_text()),
        ('<script src="/resume.js">', '<script src="/taskcare.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible study template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def _interrupted(library, language):
    # bind() can fail before dispatch. Only a well-formed, authenticated
    # check for this exact listing can retire its choices. Preserve receipts.
    event = read_event()
    if request.path == "/check" and session_probe(event):
        return  # No listing or reading ticket to retire on a storage failure.
    active = library._active(language, event.get("ticket"))
    scope = event.get("scope")
    if isinstance(active, Review):
        if scope != active.grant.scope:
            raise Invalid
        library._resolve(language, scope, event["ticket"])
        return
    if request.path == "/study" and isinstance(active, Home) and scope == "task":
        if set(event) == {"scope", "ticket", "choice"}:
            library.tickets.pop(language, None)
        return
    if isinstance(active, (Listing, Menu)) and active.scope == scope:
        plain = set(event) == {"scope", "ticket"}
        indexed = (
            isinstance(active, Listing) and active.saved is None and event.get("index") is True
        )
        if request.path == "/study":
            key = "choice" if isinstance(active, Menu) else "passage"
            if set(event) == {"scope", "ticket", key}:
                library.tickets.pop(language, None)
        elif plain or (indexed and set(event) == {"scope", "ticket", "index"}):
            library.tickets.pop(language, None)


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    app = service.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.get("/taskcare.js")
    @app.get("/taskcare.css")
    def care_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.errorhandler(RecordsChanged)
    def changed(error):
        return {"error": "unavailable", "care": "refresh"}, 409

    @app.errorhandler(sqlite3.Error)
    def unavailable(error):
        if request.path == "/change" and isinstance(error, WriteRejected):
            return {"error": "storage", "rolledBack": True}, 503
        if request.path in ("/check", "/study") and request.method == "POST":
            try:
                _interrupted(host.library, language)
            except (Invalid, Conflict, Unavailable):
                return {"error": "unavailable"}, 403
            except sqlite3.Error:
                pass
        return {"error": "storage", "care": "busy"}, 503

    return app
