"""An opt-in lab using the same guarded assets, checks and changes as the reader."""

from pathlib import Path

from flask import request, send_from_directory
from reader.service import WEB as READER
from reader.service import read_event, read_scope, test_surface

WEB = Path(__file__).with_name("web")


def page():
    html = (READER / "index.html").read_text()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/shelf.css">'),
        ("</header>", '<button id="toShelf" hidden></button>'),
        ("<main hidden>", (WEB / "shelf.html").read_text()),
        ('<script src="/reader.js">', '<script src="/shelf.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible reader template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(library=None, language=None, *, testing=False, index=page):
    app, enabled = test_surface(library, language, testing)
    if not enabled:
        return app

    app.add_url_rule("/", "shelf_index", index)

    @app.get("/shelf.js")
    @app.get("/shelf.css")
    def asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.get("/catalog")
    def catalog():
        return library.catalog(language, read_scope())

    @app.post("/study")
    def study():
        return library.study(language, read_event())

    @app.post("/saved")
    def saved():
        return library.saved(language, read_event())

    @app.post("/review")
    def review():
        return library.review(language, read_event())

    @app.post("/return")
    def back_to_catalog():
        return library.back(language, read_event())

    return app
