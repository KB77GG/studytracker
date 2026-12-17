"""Slow down guessing of the classroom passcode.

Production runs a single gunicorn worker, so failures are counted in this process.
A restart forgets them, which only resets a window; it never opens a room.
"""

from __future__ import annotations

import hmac
import threading
import time
from collections import defaultdict, deque

from flask import current_app, request

FAILURE_LIMIT = 10  # per client address; a school behind one NAT shares an address
WINDOW_SECONDS = 10 * 60
LOCKED_MESSAGE = "尝试次数过多，请 10 分钟后再试"
UNSET_MESSAGE = "课堂模式未开启：服务器还没有设置课堂口令，请联系管理员"
MIN_LENGTH = 8
_LOOPBACK = {"127.0.0.1", "::1"}
_PRUNE_AT = 10_000

_lock = threading.Lock()
_failures: dict[str, deque] = defaultdict(deque)


def client_key() -> str:
    """nginx appends the peer it saw; earlier X-Forwarded-For entries are the client's own."""
    peer = request.remote_addr or "unknown"
    if peer in _LOOPBACK:
        forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        if forwarded:
            return forwarded
    return peer


def _recent(key: str, now: float) -> deque:
    bucket = _failures[key]
    while bucket and bucket[0] <= now - WINDOW_SECONDS:
        bucket.popleft()
    return bucket


def locked(now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    key = client_key()
    with _lock:
        blocked = len(_recent(key, now)) >= FAILURE_LIMIT
        if not _failures[key]:
            del _failures[key]
    return blocked


def record_failure(now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    key = client_key()
    with _lock:
        if len(_failures) >= _PRUNE_AT:
            for stale in [k for k in _failures if not _recent(k, now)]:
                del _failures[stale]
        _recent(key, now).append(now)
    current_app.logger.warning("Classroom passcode rejected for %s", key)


def forget() -> None:
    with _lock:
        _failures.pop(client_key(), None)


def matches(code: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(code.encode(), expected.encode())


def weak(expected: str) -> bool:
    return len(expected) < MIN_LENGTH


def warn_if_weak(app) -> None:
    """Startup notice. A missing code keeps rooms closed; a short one is only reported."""
    expected = (app.config.get("CLASSROOM_PASSCODE") or "").strip()
    if not expected:
        app.logger.warning(
            "CLASSROOM_PASSCODE is not set; classroom mode stays closed until the server "
            "environment sets one."
        )
    elif weak(expected):
        app.logger.warning(
            "CLASSROOM_PASSCODE is shorter than %d characters; set a longer one in the "
            "server environment.",
            MIN_LENGTH,
        )


def reset() -> None:
    with _lock:
        _failures.clear()
