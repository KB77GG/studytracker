"""One optional composition of the sample reader. No new data or identity API."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from taskcare import service

HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
DESK = HERE.parents[1] / "static/js"


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/deskentry.css">'),
        ('<div id="account"', '<button id="toDesk" hidden></button>'),
        ('<div id="gate"', (WEB / "deskentry.html").read_text()),
        (
            '<script src="/reader.js">',
            '<script src="/desktop_desk_nav.js"></script>\n'
            '<script src="/desktop_tasks.js"></script>\n'
            '<script src="/deskentry.js"></script>',
        ),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible taskcare template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    app = service.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.get("/deskentry.js")
    @app.get("/deskentry.css")
    @app.get("/desktop_desk_nav.js")
    @app.get("/desktop_tasks.js")
    def entry_asset():
        folder = DESK if request.path.startswith("/desktop_") else WEB
        return send_from_directory(folder, request.path[1:], conditional=False, etag=False)

    return app
