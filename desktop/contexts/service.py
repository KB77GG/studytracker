"""Add one authenticated transition only on the opt-in context host."""

from pathlib import Path

from flask import request, send_from_directory
from marks import service
from reader.library import CLIENTS
from reader.service import read_event

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/contexts.css">'),
        ('<script src="/shelf.js">', '<script src="/contexts.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible marks template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(library=None, language=None, *, testing=False, index=page):
    app = service.create_app(library, language, testing=testing, index=index)
    if not app.testing or library is None or language not in CLIENTS:
        return app

    @app.get("/contexts.js")
    @app.get("/contexts.css")
    def contexts_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.post("/context")
    def context():
        return library.context(language, read_event())

    return app
