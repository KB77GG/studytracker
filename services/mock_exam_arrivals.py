"""Answers count in the order in which they reached the server, not as the database serves them.

SQLite gives its writer slot to whichever request happens to ask when it is free, so the hand-in
after the deadline could overtake answers which had arrived in time. Every request which sends
something for a sitting therefore stands in line from its first moment on, before anything is
read for it, and changes the sitting once all earlier ones are done. A page which only shows
the sitting keeps nobody waiting. It joins the line when it has to start or collect a section,
or to read the answers from which the student goes on. So does a teacher who makes it void.

On their way here, what one browser sends can overtake each other as well. Its pages number what
they send, and nothing older replaces what the browser sent later.

This is memory of one process. Production runs exactly one, see CLAUDE.md.
"""

import re
import threading
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from operator import attrgetter
from typing import Any, NamedTuple

from flask import has_request_context, request

from services import mock_exam_runtime as runtime
from services import mock_exam_saves as saves
from services import mock_exam_writing as writing

# What may change a sitting. The web names it by token, the desktop by number.
ADDRESS = re.compile(
    r"/exam/\d+/session/([^/]+)/(?:listening|reading|writing)"
    r"|/api/exam/\d+/session/([^/]+)/(?:draft|start|complete|submit|save)[-/\w]*"
    r"|/practice/desktop/exams/(\d+)/\w+/(?:save|submit|complete|expire|resume|event)"
)
SPECIALTY = re.compile(r"/api/question-type-practice/task/(\d+)/(?:draft|submit)")
PLACE = "mock_exam.place"
WAIT = 7  # seconds, longer than one request waits for a busy database
LARGEST = 1_000_000  # bytes. A larger request is in line once the application has read it.
MOST = 200  # sections which are remembered at once
FEW = 8  # answers of one section, in case the newest ones do not count

_line = threading.Condition()
_places = []
_unsaved = {}  # (token, section): [Waiting], the newest last
_newest = {}  # (token, section): {browser: number of the latest save which is not lost}


class Place:
    def __init__(self, *names):
        self.names, self.at = set(names), None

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
        path = environ.get("PATH_INFO", "")
        if found := ADDRESS.fullmatch(path):
            name = found[1] or found[2] or found[3]
        elif found := SPECIALTY.fullmatch(path):
            name = ("specialty", found[1].lstrip("0") or "0")  # separate from mock sitting IDs
        else:
            return self.application(environ, start_response)
        place = environ[PLACE] = Place(name)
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


@contextmanager
def specialty_turn(task_id):
    """One queue for drafts and hand-ins, including collection at the deadline."""
    request.get_data()  # even for a long or streamed body, start only once all of it is here
    place = _place() or Place(("specialty", str(task_id)))
    try:
        with _line:
            place.take()
            first = _line.wait_for(place.first, WAIT)
        yield place.at if first else None
    finally:
        place.leave()


@contextmanager
def line_up(rows):
    """For a teacher who decides about these sittings: what their students sent before that is done
    first, and what they send from now on waits. Yields False when it takes too long.
    """
    place = Place(*(name for row in rows for name in (row.access_token, str(row.id))))
    place.take()
    try:
        with _line:
            first = _line.wait_for(place.first, WAIT)
        yield first
    finally:
        place.leave()


def _put(found, key, value, most):
    """At the end, where the newest are. The oldest make room."""
    found.pop(key, None)
    found[key] = value
    while len(found) > most:
        found.pop(next(iter(found)))


def number(data):
    """(browser, number) of a save. None when the page did not say, then it counts as it comes."""
    browser, save = data.get("browser"), data.get("save")
    if isinstance(browser, str) and 0 < len(browser) <= 40 and type(save) is int and save > 0:
        return browser, save
    return None


def overtaken(token, section, sent):
    """Whether the same browser has sent something later, which is written or remembered."""
    browser, save = sent or (None, 0)
    return _newest.get((token, section), {}).get(browser, 0) > save


def _count(token, section, sent):
    if sent and not overtaken(token, section, sent):
        browsers = _newest.get((token, section), {})
        _put(browsers, *sent, 8)
        _put(_newest, (token, section), browsers, MOST)


class Waiting(NamedTuple):
    """Answers which could not be written."""

    at: datetime  # their arrival
    answers: Any
    allowed: Any = None  # (row, answers) -> whether they may count, where only the database knows
    edited: datetime = datetime.min  # until when others, which are not kept, read differently

    def counts(self, row):
        return not self.allowed or self.allowed(row, self.answers)


def remember(token, section, answers, at, sent=None, allowed=None):
    """Answers which could not be written. The newest ones in time count at the deadline.

    As long as the database cannot be asked whether they are allowed to, the older ones are kept
    as well. Of those which make room, only stays that the student had written something else.
    """
    key, new = (token, section), Waiting(at, answers, allowed)
    with _line:
        kept, gone = _unsaved.get(key, []), [new]
        if not overtaken(token, section, sent):
            found = sorted([*kept, new], key=attrgetter("at"))
            first = max(0, len(found) - FEW) if allowed else found.index(new)
            kept, gone = found[first:], found[:first]
            _count(token, section, sent)
        if kept:
            first = kept[0]
            # One which was overtaken on its way arrives later, but was written before.
            edits = [min(one.at, first.at) for one in gone if one.answers != first.answers]
            kept[0] = first._replace(edited=max([*edits, *(one.edited for one in (first, *gone))]))
            _put(_unsaved, key, kept, MOST)


def written(token, section, at, sent=None):
    """The database has everything which arrived up to this moment, as far as it counts."""
    with _line:
        later = [one for one in _unsaved.pop((token, section), ()) if one.at > at]
        if later:
            _unsaved[token, section] = later
        _count(token, section, sent)


def forget(token, section):
    """The section is over."""
    with _line:
        _unsaved.pop((token, section), None)
        _newest.pop((token, section), None)


def _newest_in_time(row, section):
    """The newest which count, or None when the database has them."""
    waiting = reversed(_unsaved.get((row.access_token, section), ()))
    return next((one for one in waiting if one.counts(row)), None)


def unsaved(row, section):
    """The newest answers which arrived in time, unless the database has them. Else None."""
    found = _newest_in_time(row, section)
    return found and found.answers


def _edited(row, section, newest):
    """Whether they read differently for a while, although the newest are what the draft says.

    What was counted before, see ``mock_exam_saves``, is not counted again.
    """
    since = saves.of(row)[1] or datetime.min
    return any(
        one.edited > since or (one.at > since and one.answers != newest.answers and one.counts(row))
        for one in _unsaved.get((row.access_token, section), ())
    )


def _store(row, section, answers, at):
    """False when the draft reads like this already."""
    if section in runtime.OBJECTIVE_SECTIONS:
        same = getattr(row, f"{section}_answers_json") == runtime.draft_payload(answers)
        return not same and runtime.save_draft(row, section, answers, at)
    before = row.writing_essay_task1 or "", row.writing_essay_task2 or ""
    writing.apply_writing_draft(row, *answers)
    return before != (row.writing_essay_task1, row.writing_essay_task2)


def catch_up(row, section):
    """Before the draft counts: is it the newest which arrived in time? True when it was not, or
    when the student has changed it since, and changed it back.
    """
    found = _newest_in_time(row, section)
    if not found or getattr(row, f"{section}_submitted_at"):
        return False
    if not _store(row, section, found.answers, found.at) and not _edited(row, section, found):
        return False
    saves.add(row, found.at)
    return True


def complete(row):
    """Before the whole sitting becomes void: the same for each section, the essays included."""
    return any([catch_up(row, section) for section in (*runtime.OBJECTIVE_SECTIONS, "writing")])
