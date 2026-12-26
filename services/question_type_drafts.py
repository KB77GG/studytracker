"""Which answers of a question-type task are the newest.

Every save replaces the whole draft. Saves can overtake each other on their way here, also those
of a page which was closed and of the one which followed it, and another device may have saved in
between. So a page says which save of its browser this is (``browser``, ``save``), who it is
(``page``) and which draft it went on from (``base``).

Nothing replaces what the same browser sent later, nor a draft which the page has not seen. The
page gets that one instead and goes on from there. A page from before this rule names no draft.
For that one only the order counts.

A version is made from the answers, so it outlives a restart. The order is memory of one process.
Production runs exactly one, see CLAUDE.md.
"""

import hashlib
import json
import threading

from models import db
from services.mock_exam_arrivals import number

MOST = 500  # tasks which are remembered at once
BROWSERS = 8  # for each of them

# attempt: {"browsers": {browser: its latest save}, "version", "writer", "page"}. The last three
# belong to the draft which was stored last.
_orders = {}
_lock = threading.Lock()


def _version(answers):
    """The same answers are the same draft. An empty one is none."""
    given = sorted((key, json.dumps(value)) for key, value in answers.items() if value)
    return hashlib.sha256(json.dumps(given).encode()).hexdigest()[:16]


def stored(attempt):
    """What counts now. ``writer``: the browser and the number of the save, as far as known."""
    try:
        answers = json.loads(attempt.answers_json or "{}")
    except ValueError:
        answers = {}
    version = _version(answers)
    order = _orders.get(attempt.id) or {}
    writer = order["writer"] if order.get("version") == version else None
    return {"answers": answers, "version": version, "writer": writer}


def named(data):
    """Which page this comes from. None for one from before this rule."""
    page = data.get("page")
    return page if isinstance(page, str) and 0 < len(page) <= 40 else None


def refusal(attempt, data):
    """What counts instead, or None when the answers in ``data`` may replace it.

    To be asked by whoever holds the writer slot of the database.
    """
    with _lock:  # the one before may still have to note what it has just committed
        order, found = _orders.get(attempt.id) or {}, stored(attempt)
    browser, save = number(data) or (None, 0)
    if order.get("browsers", {}).get(browser, 0) > save:
        return {"superseded": True, **found}
    base = data.get("base")
    if not isinstance(base, str) or base == found["version"]:
        return None
    if found["writer"] and order["page"] and order["page"] == named(data):
        return None  # it wrote this itself, the receipt is on its way
    return {"superseded": False, **found}


def commit(attempt, data):
    """Store the draft. Nobody can get the writer slot next and not know whose it is."""
    key, version, sent = attempt.id, stored(attempt)["version"], number(data)
    with _lock:
        db.session.commit()
        browsers = (_orders.pop(key, None) or {"browsers": {}})["browsers"]
        if sent:
            browsers.pop(sent[0], None)
            browsers[sent[0]] = sent[1]
        _orders[key] = {
            "browsers": dict(list(browsers.items())[-BROWSERS:]),
            "version": version,
            "writer": {"browser": sent[0], "save": sent[1]} if sent else None,
            "page": named(data),
        }
        while len(_orders) > MOST:
            _orders.pop(next(iter(_orders)))
    return version
