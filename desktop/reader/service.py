"""A closed-by-default Flask test surface. No blueprint, server or site session."""

import json
import sqlite3
from pathlib import Path

from flask import Flask, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .library import CLIENTS
from .progress import Conflict, Invalid
from .source import Unavailable

WEB = Path(__file__).with_name("web")


def unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise Invalid
    return result


def read_event():
    if request.args or request.mimetype != "application/json":
        raise Invalid
    try:
        event = json.loads(request.get_data(), object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise Invalid from exc
    if not isinstance(event, dict):
        raise Invalid
    return event


def test_surface(library, language, testing):
    app = Flask(__name__, static_folder=None)
    app.config.update(TESTING=testing is True, MAX_CONTENT_LENGTH=2048)

    @app.after_request
    def protect(response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.errorhandler(HTTPException)
    def missing(error):
        return {"error": "unavailable"}, error.code

    if not app.testing or library is None or language not in CLIENTS:
        return app, False

    @app.before_request
    def guard():
        if not app.testing:
            raise Unavailable

    @app.errorhandler(Unavailable)
    @app.errorhandler(Conflict)
    @app.errorhandler(Invalid)
    @app.errorhandler(sqlite3.Error)
    def reject(error):
        status = 400 if isinstance(error, Invalid) else 409 if isinstance(error, Conflict) else 403
        return {"error": "unavailable"}, status

    @app.get("/reader.css")
    @app.get("/reader.js")
    def page():
        return send_from_directory(WEB, request.path[1:], conditional=False, etag=False)

    @app.post("/change")
    @app.post("/check")
    def change():
        return library.update(language, read_event(), check=request.path == "/check")

    return app, True


def read_scope():
    if (
        request.method != "GET"
        or list(request.args) != ["scope"]
        or len(request.args.getlist("scope")) != 1
        or request.get_data()
    ):
        raise Invalid
    return request.args["scope"]


def create_app(library=None, language=None, *, testing=False):
    app, enabled = test_surface(library, language, testing)
    if not enabled:
        return app

    @app.get("/")
    def index():
        return send_from_directory(WEB, "index.html", conditional=False, etag=False)

    @app.get("/study")
    def study():
        return library.study(language, read_scope())

    return app
