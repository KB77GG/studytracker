"""Sign a bound student into the practice website by approving a QR code in the mini program.

A cross-device approval in the style of RFC 8628, ending in this site's own web session:

    browser create -> phone scan -> phone confirm -> browser status (poll) -> browser consume

- The QR code carries only a fixed purpose marker and a one-time scan nonce. The browser that
  created it also holds a separate private proof in its signed session. Both are stored only
  as SHA-256 digests, and nothing here puts either one in a URL or a log line.
- Scanning locks the request to one student. Only that student can confirm it, and only the
  creating browser can consume it, once, through an atomic database update.
- Every action rechecks the flag, the study desk pilot list, the student role, a live profile
  and the WeChat binding seen at scan time, so disabling, unbinding, rebinding, deleting the
  profile or leaving the pilot invalidates requests still in flight. Each start of the app
  also ends unfinished requests, so switching the feature off and on cannot revive one.
- A cancelled request records who ended it. Only the phone's own cancel is reported as one;
  an end by the server (a restart, the feature off, an account change) reads as expired.
- Any identity change in the browser (password sign-in, sign-out, classroom room) ends the
  request it started, so an approval cannot sign a browser back in after someone else used it.
- An existing account, classroom room or mock-exam scope in the browser is never replaced
  silently: the browser is asked to sign out first.
- A request belongs to the channel which started it, the website or the desktop app. Each has
  its own switch and list of students, and only the channel itself can finish the request.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from urllib.parse import urlsplit

from flask import current_app, request, session
from flask_login import current_user
from sqlalchemy import inspect, text, update

from models import PracticeQrLogin, StudentProfile, User, db, utcnow_naive
from services import practice_access, practice_channel, practice_materials, web_session
from services.classroom_passcode import client_key
from services.mock_exam_review_workflow import EXAM_SESSION_KEY
from services.practice_channel import DESKTOP, WEB
from services.practice_navigation import safe_local_target
from services.vendor.qrcodegen import QrCode

LIFETIME = timedelta(seconds=120)
KEEP_AFTER_EXPIRY = timedelta(minutes=10)
PREFIX = "sp-qr-login:1:"
CODE = re.compile(r"sp-qr-login:1:([A-Za-z0-9_-]{32})")
SESSION_KEY = "practice_qr_login"
CSRF_KEY = "practice_qr_login_csrf"
DEFAULT_TARGET = "/practice"
# Student pages only; no dots or escapes, so the browser cannot normalise it anywhere else.
TARGET_PATH = re.compile(r"/(?:practice|student|listening|reading)(?:/[A-Za-z0-9_\-/]*)?")
SHORT_ALPHABET = "ACEFHJKMNPRTUVWXY3479"

WAITING = PracticeQrLogin.STATUS_WAITING
SCANNED = PracticeQrLogin.STATUS_SCANNED
CONFIRMED = PracticeQrLogin.STATUS_CONFIRMED
CANCELLED = PracticeQrLogin.STATUS_CANCELLED
CONSUMED = PracticeQrLogin.STATUS_CONSUMED
OPEN = (WAITING, SCANNED, CONFIRMED)
# The desktop app takes no sign-in by QR code for now.
CLOSED = {
    "desktop_paused": ("桌面端暂停使用，请用浏览器登录网页版", 403),
    "client_upgrade_required": ("请先更新桌面端，再扫码登录", 426),
}
# Who ended a cancelled request. Only PHONE may be reported as "cancelled on the phone".
PHONE, BROWSER, SERVER = "phone", "browser", "server"

# (allowed calls, window seconds) per key. One gunicorn worker, so counted in-process.
LIMITS = {
    "create": (6, 60),
    "status": (45, 60),
    "consume": (10, 60),
    "cancel": (10, 60),
    "scan": (20, 60),
    "confirm": (20, 60),
}
# A school shares one address, so the per-source budget is much wider than per session/user.
SOURCE_LIMITS = {
    "create": 60,
    "status": 1200,
    "consume": 60,
    "cancel": 60,
    "scan": 300,
    "confirm": 300,
}
_PRUNE_AT = 10_000
_lock = threading.Lock()
_hits: dict[tuple[str, str], deque] = defaultdict(deque)


class QrLoginError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(code)
        self.code, self.message, self.status = code, message, status


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _same(stored: str | None, value: str | None) -> bool:
    return bool(stored and value) and hmac.compare_digest(stored, _digest(value))


def _new_nonce() -> str:
    return secrets.token_urlsafe(24)


# ---- who may use it -------------------------------------------------------------------------


def enabled(channel: str = WEB) -> bool:
    """The QR flag and a valid study desk pilot list are both required; anything else is off.
    The desktop app has its own list, and a flag of its own on top."""
    if current_app.config.get("PRACTICE_QR_LOGIN_ENABLED") is not True:
        return False
    if channel == DESKTOP:
        return practice_channel.qr_offered()
    return bool(practice_access.desk_user_ids())


def _admits(channel: str, user) -> bool:
    """Whether this account may sign in through this channel just now."""
    if not enabled(channel):
        return False
    if channel == DESKTOP:
        return not practice_channel.closed() and practice_channel.admits(user.id)
    return str(user.id) in practice_access.desk_user_ids()


def eligible(user, channel: str | None = None) -> StudentProfile | None:
    """An active, WeChat-bound student with a live profile whom this channel admits, or any of
    them if none is named; else None."""
    if user is None or not user.is_active or user.role != User.ROLE_STUDENT:
        return None
    channels = (channel,) if channel else (WEB, DESKTOP)
    if not user.wechat_openid or not any(_admits(each, user) for each in channels):
        return None
    return StudentProfile.query.filter_by(user_id=user.id, is_deleted=False).one_or_none()


def _check_open(channel: str, row=None, message="扫码登录暂未开放，请使用账号密码登录") -> None:
    """Refuse while the channel takes no sign-in. That also ends any request it meets, so
    opening the channel again within the two minutes cannot revive one."""
    if not enabled(channel):
        error = QrLoginError("disabled", message, 404)
    elif channel == DESKTOP and (reason := practice_channel.closed()):
        error = QrLoginError(reason, *CLOSED[reason])
    else:
        return
    if row is not None:
        _cancel(row.id, SERVER)
    raise error


def limited(action: str, *keys: str) -> bool:
    """Count one call against every key; refuse once any key is over its window."""
    count, window = LIMITS[action]
    now = time.monotonic()
    with _lock:
        if len(_hits) >= _PRUNE_AT:
            for key in [k for k, bucket in _hits.items() if not bucket or bucket[-1] <= now - 600]:
                del _hits[key]
        buckets = []
        for key in keys:
            bucket = _hits[(action, key)]
            while bucket and bucket[0] <= now - window:
                bucket.popleft()
            limit = SOURCE_LIMITS.get(action, count) if key.startswith("ip:") else count
            if len(bucket) >= limit:
                return True
            buckets.append(bucket)
        for bucket in buckets:
            bucket.append(now)
    return False


def reset_limits() -> None:
    with _lock:
        _hits.clear()


# ---- shared pieces --------------------------------------------------------------------------


def short_code(nonce: str) -> str:
    """Four characters both screens show for a visual match; they cannot sign anyone in."""
    raw = hashlib.sha256(("short:" + nonce).encode()).digest()
    return "".join(SHORT_ALPHABET[byte % len(SHORT_ALPHABET)] for byte in raw[:4])


def matrix(text: str) -> list[str]:
    qr = QrCode.encode_text(text, QrCode.Ecc.MEDIUM)
    return [
        "".join("1" if qr.get_module(x, y) else "0" for x in range(qr.get_size()))
        for y in range(qr.get_size())
    ]


def masked_name(profile: StudentProfile) -> str:
    name = (profile.full_name or "").strip()
    if len(name) <= 1:
        return "*"
    if len(name) == 2:
        return name[0] + "*"
    return name[0] + "*" * (len(name) - 2) + name[-1]


def safe_target(value) -> str:
    target = safe_local_target(value, DEFAULT_TARGET)
    path = urlsplit(target).path
    return target if TARGET_PATH.fullmatch(path) else DEFAULT_TARGET


def _remaining(row: PracticeQrLogin, now) -> int:
    return max(0, int((row.expires_at - now).total_seconds()))


def _visible(row: PracticeQrLogin, now) -> str:
    if row.status == CONSUMED:
        return "used"
    if row.status in OPEN and now >= row.expires_at:
        return "expired"
    return row.status


def _refuse(state: str, row: PracticeQrLogin | None = None) -> QrLoginError:
    if state == CANCELLED and (row is None or row.ended_by != PHONE):
        return QrLoginError("cancelled", "二维码已失效，请在电脑上刷新二维码", 410)
    return {
        "expired": QrLoginError("expired", "二维码已过期，请在电脑上刷新二维码", 410),
        CANCELLED: QrLoginError("cancelled", "这次扫码登录已取消，请在电脑上刷新二维码", 410),
        "used": QrLoginError("used", "这个二维码已经用过了，请在电脑上刷新二维码", 410),
        WAITING: QrLoginError("not_confirmed", "请先在小程序里确认登录", 409),
        SCANNED: QrLoginError("not_confirmed", "请先在小程序里确认登录", 409),
    }.get(state, QrLoginError("invalid_state", "二维码状态异常，请刷新后重试", 409))


def cleanup(now=None) -> int:
    """Delete requests that expired a while ago; nothing about them is kept."""
    now = now or utcnow_naive()
    removed = PracticeQrLogin.query.filter(
        PracticeQrLogin.expires_at < now - KEEP_AFTER_EXPIRY
    ).delete(synchronize_session=False)
    db.session.commit()
    return removed


def ensure_schema(engine, logger=None) -> None:
    """Create the request table on existing databases, then end every request the previous
    run left unfinished; repeatable.

    The flag and the pilot list are read from the environment, so changing either takes a
    restart. Ending open requests here means no approval given before a switch-off, or
    before someone left the pilot, can be finished after the next start.
    """
    try:
        PracticeQrLogin.__table__.create(bind=engine, checkfirst=True)
        with engine.begin() as connection:
            columns = {
                column["name"] for column in inspect(connection).get_columns("practice_qr_login")
            }
            for name, kind in (
                ("ended_by", "VARCHAR(16)"),  # tables created before W4.2
                ("channel", "VARCHAR(16) NOT NULL DEFAULT 'web'"),  # before W6 D2
            ):
                if name not in columns:
                    connection.execute(
                        text(f"ALTER TABLE practice_qr_login ADD COLUMN {name} {kind}")
                    )
            connection.execute(
                update(PracticeQrLogin)
                .where(PracticeQrLogin.status.in_(OPEN))
                .values(status=CANCELLED, finished_at=utcnow_naive(), ended_by=SERVER)
            )
    except Exception as exc:  # pragma: no cover - best-effort, like the other startup tables
        if logger:
            logger.warning("Failed to prepare practice_qr_login table: %s", exc)


def _transition(row_id: int, *, where: dict, values: dict, live: bool = True) -> bool:
    """Move one request between states atomically; False if another call got there first.

    Without an explicit status any open request may move (used to cancel). ``live`` also
    requires the request to be unexpired at the moment of the write.
    """
    statement = (
        update(PracticeQrLogin)
        .where(PracticeQrLogin.id == row_id)
        .where(*(getattr(PracticeQrLogin, key) == value for key, value in where.items()))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if "status" not in where:
        statement = statement.where(PracticeQrLogin.status.in_(OPEN))
    if live:
        statement = statement.where(PracticeQrLogin.expires_at > utcnow_naive())
    changed = db.session.execute(statement).rowcount == 1
    db.session.commit()
    return changed


# ---- browser side ---------------------------------------------------------------------------


def entry() -> dict | None:
    """The QR option on the pilot login address (``entry=qr``) while it is enabled, and on the
    entrance of the desktop app."""
    channel = practice_channel.current()
    if channel == WEB and request.args.get("entry") != "qr" or not enabled(channel):
        return None
    if channel == DESKTOP and practice_channel.closed():
        return None
    return {"csrf": session.setdefault(CSRF_KEY, secrets.token_urlsafe(32))}


def check_browser_write() -> None:
    expected = session.get(CSRF_KEY)
    actual = request.headers.get("X-CSRF-Token", "")
    if not expected or not hmac.compare_digest(str(expected), actual):
        raise QrLoginError("csrf", "页面已过期，请刷新后重试", 403)
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        raise QrLoginError("csrf", "请求来源无效", 403)
    if request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
        raise QrLoginError("csrf", "请求来源无效", 403)
    if not request.is_json:
        raise QrLoginError("json_required", "请使用 JSON 请求", 400)


def browser_keys() -> tuple[str, str]:
    return "ip:" + client_key(), "session:" + _digest(str(session.get(CSRF_KEY, "")))


def _busy() -> QrLoginError | None:
    if getattr(current_user, "is_authenticated", False):
        return QrLoginError("signed_in", "这台电脑已登录账号。请先退出登录，再扫码登录。", 409)
    if practice_materials.room_active():
        return QrLoginError("classroom", "这台电脑正在课堂模式中。请先退出课堂，再扫码登录。", 409)
    if session.get(EXAM_SESSION_KEY):
        return QrLoginError("exam", "这台电脑有进行中的模考。请先结束模考并退出，再扫码登录。", 409)
    return None


def _cancel(row_id: int, by: str) -> None:
    _transition(
        row_id,
        where={},
        values={"status": CANCELLED, "finished_at": utcnow_naive(), "ended_by": by},
        live=False,
    )


def _browser_row(ticket=None) -> PracticeQrLogin | None:
    """The request this browser session created; a page holding an older ticket gets
    ``replaced`` instead of reading a newer tab's request."""
    state = session.get(SESSION_KEY)
    if not isinstance(state, dict):
        return None
    if ticket is not None and str(ticket) != str(state.get("id")):
        raise QrLoginError("replaced", "这个二维码已在其他标签页刷新，请使用最新的二维码", 409)
    row = db.session.get(PracticeQrLogin, state.get("id"))
    if row is None or not _same(row.browser_digest, state.get("proof")):
        return None
    return row


def create(next_value) -> dict:
    channel = practice_channel.current()
    _check_open(channel)
    busy = _busy()
    if busy:
        raise busy
    now = utcnow_naive()
    cleanup(now)
    previous = _browser_row()
    if previous is not None:  # A refreshed code voids the old one.
        _cancel(previous.id, BROWSER)
    nonce, proof = _new_nonce(), secrets.token_urlsafe(32)
    row = PracticeQrLogin(
        scan_digest=_digest(nonce),
        browser_digest=_digest(proof),
        channel=channel,
        status=WAITING,
        expires_at=now + LIFETIME,
        created_at=now,
    )
    db.session.add(row)
    db.session.commit()
    target = practice_channel.HOME if channel == DESKTOP else safe_target(next_value)
    session[SESSION_KEY] = {"id": row.id, "proof": proof, "next": target}
    return {
        "ticket": row.id,
        "next": target,
        "state": WAITING,
        "qr": matrix(PREFIX + nonce),
        "short_code": short_code(nonce),
        "expires_in": int(LIFETIME.total_seconds()),
    }


def status(ticket) -> dict:
    """Read-only: the poll never writes to the database."""
    signed_in = bool(
        getattr(current_user, "is_authenticated", False) and current_user.role == User.ROLE_STUDENT
    )
    try:
        _check_open(practice_channel.current())
    except QrLoginError as error:
        return {"state": error.code, "expires_in": 0, "signed_in": signed_in}
    try:
        row = _browser_row(ticket)
    except QrLoginError:
        return {"state": "replaced", "expires_in": 0, "signed_in": signed_in}
    if row is None:
        return {"state": "expired", "expires_in": 0, "signed_in": signed_in}
    now = utcnow_naive()
    state = _visible(row, now)
    reply = {"state": state, "expires_in": _remaining(row, now), "signed_in": signed_in}
    if state == CANCELLED:
        reply["ended_by"] = row.ended_by  # None for rows from before it was recorded
    return reply


def cancel_browser(ticket) -> dict:
    row = _browser_row(ticket)
    session.pop(SESSION_KEY, None)
    if row is not None:
        _cancel(row.id, BROWSER)
    return {"state": CANCELLED}


def abandon() -> None:
    """This browser is changing identity (password sign-in, sign-out, classroom room): end the
    request it started, in the database as well as the session, so neither a phone approval
    nor an old copy of the session cookie can finish it later. Touches the database only
    when the session holds a request."""
    state = session.pop(SESSION_KEY, None)
    if not isinstance(state, dict) or not state.get("id"):
        return
    row = db.session.get(PracticeQrLogin, state.get("id"))
    if row is not None and _same(row.browser_digest, state.get("proof")):
        _cancel(row.id, BROWSER)


def consume(ticket) -> str:
    """Sign the browser in once; returns the validated landing page."""
    channel = practice_channel.current()
    row = _browser_row(ticket)
    if row is not None and row.channel != channel:
        raise QrLoginError("channel_mismatch", "请回到显示二维码的窗口完成登录", 409)
    _check_open(channel, row)
    if row is None:
        raise QrLoginError("missing", "二维码已失效，请刷新后重新扫码", 410)
    busy = _busy()
    if busy:
        raise busy
    now = utcnow_naive()
    state = _visible(row, now)
    if state != CONFIRMED:
        raise _refuse(state, row)
    user = db.session.get(User, row.user_id)
    if eligible(user, channel) is None or not _same(row.binding_digest, user.wechat_openid):
        _cancel(row.id, SERVER)
        raise QrLoginError("not_allowed", "这个账号暂时不能扫码登录，请使用账号密码登录", 403)
    if not _transition(
        row.id,
        where={
            "status": CONFIRMED,
            "user_id": user.id,
            "browser_digest": row.browser_digest,
        },
        values={"status": CONSUMED, "finished_at": now},
    ):
        raise _refuse("used")
    target = session.pop(SESSION_KEY, {}).get("next") or DEFAULT_TARGET  # done: not abandoned
    if not web_session.start(user):
        raise QrLoginError("not_allowed", "账号状态已变化，请重新登录。", 403)
    return practice_channel.HOME if channel == DESKTOP else safe_target(target)


# ---- mini program side ----------------------------------------------------------------------


def _phone_row(code) -> tuple[PracticeQrLogin, str]:
    match = CODE.fullmatch(code) if isinstance(code, str) and len(code) <= 64 else None
    if match is None:
        raise QrLoginError("invalid_code", "这不是刷题网页的登录二维码", 400)
    nonce = match.group(1)
    row = PracticeQrLogin.query.filter_by(scan_digest=_digest(nonce)).one_or_none()
    if row is None:
        raise QrLoginError("not_found", "二维码已失效，请在电脑上刷新二维码", 404)
    return row, nonce


def _phone(code) -> tuple[User, StudentProfile, PracticeQrLogin, str]:
    """The Bearer student and the request the code names, by the rules of its channel. Strictly
    a student: require_api_user also lets admins through."""
    user = getattr(request, "current_api_user", None)
    try:
        row, nonce = _phone_row(code)
    except QrLoginError:
        if eligible(user) is not None:
            raise
        row = nonce = None  # nobody else is told more about a code than about their account
    channel = row.channel if row else WEB
    _check_open(channel, row, "扫码登录暂未开放")
    profile = eligible(user, channel)
    if profile is None and channel == DESKTOP:
        raise QrLoginError("desktop_not_enabled", "这个账号还没有开通桌面端扫码登录", 403)
    if profile is None:
        raise QrLoginError("not_allowed", "当前账号不能用于扫码登录网页", 403)
    return user, profile, row, nonce


def _owned(row: PracticeQrLogin, user) -> None:
    if row.user_id != user.id:
        raise QrLoginError("taken", "这个二维码已被其他手机扫描，请在电脑上刷新二维码", 409)


def scan(code) -> dict:
    user, profile, row, nonce = _phone(code)
    now = utcnow_naive()
    state = _visible(row, now)
    if state == WAITING:
        _transition(
            row.id,
            where={"status": WAITING},
            values={
                "status": SCANNED,
                "user_id": user.id,
                "binding_digest": _digest(user.wechat_openid),
                "scanned_at": now,
            },
        )
        db.session.refresh(row)
        state = _visible(row, now)
    if state not in (SCANNED, CONFIRMED):
        raise _refuse(state, row)
    _owned(row, user)
    reply = {
        "state": state,
        "short_code": short_code(nonce),
        "account": masked_name(profile),
        "expires_in": _remaining(row, now),
    }
    return {**reply, "client": DESKTOP} if row.channel == DESKTOP else reply


def confirm(code) -> dict:
    user, _, row, _ = _phone(code)
    now = utcnow_naive()
    state = _visible(row, now)
    if state not in (SCANNED, CONFIRMED):
        raise _refuse(state, row)
    _owned(row, user)
    if not _same(row.binding_digest, user.wechat_openid):
        _cancel(row.id, SERVER)
        raise QrLoginError("not_allowed", "微信绑定已变化，请重新扫码", 403)
    if state == SCANNED and not _transition(
        row.id,
        where={"status": SCANNED, "user_id": user.id},
        values={"status": CONFIRMED, "confirmed_at": now},
    ):
        db.session.refresh(row)
        state = _visible(row, now)
        if state != CONFIRMED:
            raise _refuse(state, row)
    return {"state": CONFIRMED}


def cancel_phone(code) -> dict:
    """Any student may end a request they scanned, even after leaving the pilot."""
    user = getattr(request, "current_api_user", None)
    if user is None or user.role != User.ROLE_STUDENT:
        raise QrLoginError("not_allowed", "当前账号不能用于扫码登录网页", 403)
    row, _ = _phone_row(code)
    _owned(row, user)
    _transition(
        row.id,
        where={"user_id": user.id},
        values={"status": CANCELLED, "finished_at": utcnow_naive(), "ended_by": PHONE},
        live=False,
    )
    db.session.refresh(row)
    return {"state": _visible(row, utcnow_naive())}
