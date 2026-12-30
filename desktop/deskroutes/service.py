"""Explicit test-client routes behind the same identity and lock as the reader."""

from deskentry import service as entry
from flask import Response, request, send_from_directory
from reader.library import CLIENTS
from reader.progress import Invalid
from reader.service import read_event

from .render import ROOT, STATIC, WEB, host_script, page


def create_app(host=None, language=None, *, testing=False):
    if testing is not True or language not in CLIENTS or host is None:
        return entry.create_app()
    app = entry.create_app(host, language, testing=True)
    app.view_functions["shelf_index"] = page

    @app.get("/host.js")
    def host_js():
        return Response(host_script(), mimetype="text/javascript")

    @app.get("/deskroutes.css")
    @app.get("/deskroutes.js")
    def routes_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    def original_asset():
        return send_from_directory(ROOT, request.path[1:], conditional=False, etag=False)

    for url in sorted(STATIC):
        app.add_url_rule(url, view_func=original_asset)

    @app.get("/routes/snapshot")
    def snapshot():
        if request.method != "GET" or request.args or request.get_data():
            raise Invalid
        return host.papers.snapshot(*host.binding(language))

    @app.post("/routes/check")
    def check():
        event = read_event()
        account, base = host.binding(language, event)
        if event != base:
            host.papers.resolve(account, base, event)
        return dict(ok=True, **base)

    @app.post("/routes/paper")
    def paper():
        event = read_event()
        return host.papers.paper(*host.binding(language, event), event, host.original)

    return app
