"""Attach the notes UI only to the enabled D5.33 test surface."""

from pathlib import Path

from contexts import service
from flask import request, send_from_directory
from reader.library import CLIENTS

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/notes.css">'),
        ('<script src="/shelf.js">', '<script src="/notes.js"></script>'),
        ('<div id="detail">', '<p id="missingNotes" role="status" hidden></p>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible contexts template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(library=None, language=None, *, testing=False):
    app = service.create_app(library, language, testing=testing, index=page)
    if not app.testing or library is None or language not in CLIENTS:
        return app

    @app.get("/notes.js")
    @app.get("/notes.css")
    def notes_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    return app
