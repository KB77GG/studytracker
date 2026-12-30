"""Add a shelf button and its assets only to the explicit test surface."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from taskreview import service

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/taskresume.css">'),
        ('<button id="startReading"', '<button id="taskResume" hidden></button>'),
        ('<script src="/reader.js">', '<script src="/taskresume.js"></script>'),
    ):
        if html.count(anchor) != 1:
            raise RuntimeError("Incompatible study template")
        html = html.replace(anchor, extra + "\n" + anchor)
    return html


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return service.create_app()
    app = service.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.after_request
    def release_partition(response):
        # After a successful keep/clear, drop the previous connection while
        # the session guard still holds the host lock.
        if request.path == "/retain" and response.status_code == 200:
            host.library.forget_history(language)
        return response

    @app.get("/taskresume.js")
    @app.get("/taskresume.css")
    def task_resume_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    return app
