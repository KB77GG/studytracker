"""Shared cookie-identity and write guards for vocabulary web endpoints."""

import secrets
from urllib.parse import urlsplit

from flask import current_app, g, request, session
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from services.practice_student_identity import resolve_practice_student
from services.practice_vocabulary_web import PracticeVocabularyError

MAX_JSON_BODY_BYTES = 16_384


def enabled():
    if not current_app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED", False):
        raise PracticeVocabularyError("feature_disabled", 403)


def read_json_payload():
    if (request.content_length or 0) > MAX_JSON_BODY_BYTES:
        raise PracticeVocabularyError("request_too_large", 413)
    if not request.is_json:
        raise PracticeVocabularyError("json_required", 415)
    body = bytearray()
    try:
        # Read Werkzeug's bounded stream, including its safe missing-length fallback.
        while len(body) <= MAX_JSON_BODY_BYTES:
            chunk = request.stream.read(MAX_JSON_BODY_BYTES + 1 - len(body))
            if not chunk:
                break
            body.extend(chunk)
    except RequestEntityTooLarge:
        raise PracticeVocabularyError("request_too_large", 413) from None
    except BadRequest:
        raise PracticeVocabularyError("invalid_json", 400) from None
    if len(body) > MAX_JSON_BODY_BYTES:
        raise PracticeVocabularyError("request_too_large", 413)
    try:
        payload = current_app.json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        raise PracticeVocabularyError("invalid_json", 400) from None
    if not isinstance(payload, dict):
        raise PracticeVocabularyError("invalid_json", 400)
    return payload


def valid_origin(origin):
    if origin is None:
        return True
    if (
        not origin
        or any(char in origin for char in "\\?#")
        or any(ord(char) <= 32 or ord(char) >= 127 for char in origin)
    ):
        return False
    try:
        parsed = urlsplit(origin)
        _ = parsed.port
        return (
            parsed.scheme in {"http", "https"}
            and parsed.netloc == request.host
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not (parsed.path or parsed.query or parsed.fragment)
        )
    except ValueError:
        return False


def prepare_request():
    enabled()
    g.practice_student = resolve_practice_student()
    identity = request.headers.get("X-Practice-Identity", "")
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        # A page may outlive a student switch in another tab. Bind explicit
        # read requests too, while preserving ordinary header-free navigation.
        if identity and not secrets.compare_digest(
            g.practice_student.identity_key.encode(), identity.encode()
        ):
            raise PracticeVocabularyError("identity_changed", 409)
        return
    payload = read_json_payload()
    expected = str(session.get("practice_vocabulary_csrf") or "")
    actual = request.headers.get("X-CSRF-Token", "")
    if not expected or not secrets.compare_digest(expected.encode(), actual.encode()):
        raise PracticeVocabularyError("csrf", 403)
    if not valid_origin(request.headers.get("Origin")):
        raise PracticeVocabularyError("csrf", 403)
    if not secrets.compare_digest(g.practice_student.identity_key.encode(), identity.encode()):
        raise PracticeVocabularyError("identity_changed", 409)
    g.practice_payload = payload


def payload_fields(payload, *fields):
    result = {key: payload[key] for key in fields if key in payload}
    for key in ("attempt_id", "queue_token", "session_token"):
        if key in result and not isinstance(result[key], str):
            raise PracticeVocabularyError("invalid_" + key, 400)
    if len(result.get("attempt_id", "")) > 96:
        raise PracticeVocabularyError("attempt_id_too_long", 400, max_length=96)
    result.update(input_mode="native", supports_correction=True, supports_forgot_correction=True)
    return result
