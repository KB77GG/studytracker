"""Only two extra static routes. Review never accepts a task or a cursor."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from taskdesk import service

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/taskreview.css">'),
        ("<main hidden>", (WEB / "review.html").read_text()),
        ('<script src="/reader.js">', '<script src="/taskreview.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible task desk template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    app = service.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.get("/taskreview.js")
    @app.get("/taskreview.css")
    def review_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    return app
