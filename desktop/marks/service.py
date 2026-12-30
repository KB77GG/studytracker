"""Enable only on the in-process marks test host."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from reader.service import read_event
from shelf import service

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/marks.css">'),
        ('<script src="/shelf.js">', '<script src="/marks.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible shelf template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(library=None, language=None, *, testing=False, index=page):
    app = service.create_app(library, language, testing=testing, index=index)
    if not app.testing or library is None or language not in CLIENTS:
        return app

    @app.get("/marks.js")
    @app.get("/marks.css")
    def marks_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.post("/marks")
    def marks():
        return library.marks(language, read_event())

    @app.post("/locate")
    def locate():
        return library.locate(language, read_event())

    return app
