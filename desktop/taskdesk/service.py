"""Serve only the optional desk assets inside the guarded D5.35 surface."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from retain import service

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/taskdesk.css">'),
        ("<main hidden>", (WEB / "desk.html").read_text()),
        ('<script src="/reader.js">', '<script src="/taskdesk.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible retention template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    app = service.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.get("/taskdesk.js")
    @app.get("/taskdesk.css")
    def desk_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    return app
