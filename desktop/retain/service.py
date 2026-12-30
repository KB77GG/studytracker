"""Only mount on an explicitly selected test host, behind D5.34 authorization."""

from pathlib import Path

from flask import request, send_from_directory
from reader.library import CLIENTS
from reader.progress import Invalid
from reader.service import read_event
from reader.source import require
from resume import service
from shelf.catalog import Listing

WEB = Path(__file__).with_name("web")


def page():
    html = service.page()
    for anchor, extra in (
        ("</head>", '<link rel="stylesheet" href="/retain.css">'),
        ('<section class="paper" id="matches"', (WEB / "retention.html").read_text()),
        ('<dialog id="failure"', (WEB / "confirm.html").read_text()),
        ('<script src="/resume.js">', '<script src="/retain.js"></script>'),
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
    library = host.library

    @app.get("/retain.js")
    @app.get("/retain.css")
    def retain_asset():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.before_request
    def bind():
        # The session guard runs first, holding library.lock until teardown.
        # Login/logout and public assets must work even if SQLite is unavailable.
        if request.path in ("/", "/entry", "/login", "/logout") or request.path.endswith(
            (".js", ".css")
        ):
            return
        identity = library._login(language, "free", library.now())
        slot = host.stores[identity.account, language]
        slot.bind()
        library.progress = slot

    @app.post("/retain")
    def retain():
        event = read_event()
        if set(event) != {"scope", "ticket", "action"}:
            raise Invalid
        action = event.pop("action")
        if action not in ("keep", "clear"):
            raise Invalid
        listing = library._active(language, event["ticket"])
        require(isinstance(listing, Listing) and listing.saved is None)
        slot = library.progress

        def recheck():
            require(library._active(language, event["ticket"]) is listing)
            require(library.progress is slot)
            library.update(language, event, check=True)
            require(library._login(language, event["scope"], library.now()) is listing.login)

        recheck()
        slot.decide(language, action == "keep", recheck)
        library.tickets.pop(language, None)
        return dict(ok=True, retained=slot.retained)

    return app
