"""Answers count in the order in which they reached the server, not as the database serves them.

SQLite gives its writer slot to whichever request happens to ask when it is free, so the hand-in
after the deadline could overtake answers which had arrived in time. Every request which sends
something for a sitting therefore stands in line from its first moment on, before anything is
read for it, and changes the sitting once all earlier ones are done. A page which only shows
the sitting keeps nobody waiting. It joins the line when it has to start or collect a section.

This is memory of one process. Production runs exactly one, see CLAUDE.md.
"""

import re
import threading
from datetime import datetime
from io import BytesIO

from flask import has_request_context, request

from services import mock_exam_runtime as runtime

# What may change a sitting. The web names it by token, the desktop by number.
ADDRESS = re.compile(
    r"/exam/\d+/session/([^/]+)/(?:listening|reading|writing)"
    r"|/api/exam/\d+/session/([^/]+)/(?:draft|start|complete|submit|save)[-/\w]*"
    r"|/practice/desktop/exams/(\d+)/\w+/(?:save|submit|complete|expire|resume|event)"
)
PLACE = "mock_exam.place"
WAIT = 7  # seconds, longer than one request waits for a busy database
LARGEST = 1_000_000  # bytes. A larger request is in line once the application has read it.
MOST = 200  # sections whose newest answers met a busy database

_line = threading.Condition()
_places = []
_unsaved = {}


class Place:
    def __init__(self, name):
        self.names, self.at = {name}, None

    def take(self):
        with _line:
            if not self.at:
                self.at = datetime.utcnow()
                _places.append(self)

    def leave(self):
        with _line:
            if self in _places:
                _places.remove(self)
                _line.notify_all()

    def first(self):
        earlier = _places[: _places.index(self)]
        return not any(place.names & self.names for place in earlier)


class Line:
    """Around the application: ``app.wsgi_app = Line(app.wsgi_app)``."""

    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        found = ADDRESS.fullmatch(environ.get("PATH_INFO", ""))
        if not found:
            return self.application(environ, start_response)
        place = environ[PLACE] = Place(found[1] or found[2] or found[3])
        if environ["REQUEST_METHOD"] in {"POST", "PUT"} and _whole(environ):
            place.take()
        try:
            return self.application(environ, start_response)
        finally:
            place.leave()


def _whole(environ):
    """Whether this sends something and all of it is here. Announcing answers in time and sending
    them later gains nothing."""
    length = environ.get("CONTENT_LENGTH") or ""
    if not length.isdecimal() or int(length) > LARGEST:
        return False
    environ["wsgi.input"] = BytesIO(environ["wsgi.input"].read(int(length)))
    return True


def _place():
    return request.environ.get(PLACE) if has_request_context() else None


def arrived():
    """When all of this request was here. From now on, at the latest, it stands in line."""
    if not (place := _place()):
        return datetime.utcnow()
    place.take()
    return place.at


def turn(row):
    """Wait until all earlier requests for this sitting are done. False when that takes too long."""
    if not (place := _place()):
        return True
    with _line:
        place.take()
        place.names |= {row.access_token, str(row.id)}
        return _line.wait_for(place.first, WAIT)


def remember(token, section, answers, at):
    """Answers which could not be written. The newest ones in time count at the deadline."""
    with _line:
        if (token, section) in _unsaved and _unsaved[token, section][1] > at:
            return
        _unsaved.pop((token, section), None)
        _unsaved[token, section] = answers, at
        while len(_unsaved) > MOST:
            _unsaved.pop(next(iter(_unsaved)))


def forget(token, section, until=None):
    """What arrived up to this moment has been written, or the section is over."""
    with _line:
        found = _unsaved.get((token, section))
        if found and (until is None or found[1] <= until):
            del _unsaved[token, section]


def catch_up(row, section):
    """Before the draft is handed in at the deadline: is it the newest which arrived in time?"""
    if found := _unsaved.get((row.access_token, section)):
        runtime.save_draft(row, section, *found)
