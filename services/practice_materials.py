"""Material gates for Flask pages, legacy APIs, static files and native playback."""

from __future__ import annotations

import hashlib
import posixpath
import secrets
import time
from urllib.parse import urlsplit

from flask import abort, current_app, g, has_request_context, render_template, request, session
from flask_login import current_user
from itsdangerous import BadData, URLSafeTimedSerializer

from models import ClassroomGrant, Task, User, db
from services import practice_access as access
from services.task_date_gate import task_date_access

STAFF = (User.ROLE_ADMIN, User.ROLE_ASSISTANT, User.ROLE_TEACHER)
ROOM_LIFETIME = 8 * 3600
MEDIA_LIFETIME = 2 * 3600
DIRS = frozenset(
    (
        "listening",
        "listening_tests",
        "reading_tests",
        "reading_jijing",
        "listening_jijing",
        "writing_library",
        "writing_tests",
    )
)
MEDIA = (".mp3", ".m4a", ".wav", ".ogg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif")
PAGES = {
    "listening_index",
    "reading_test_index",
    "listening_test_index",
    "reading_jijing_index",
    "listening_jijing_index",
    "reading_test_practice",
    "reading_jijing_practice",
    "listening_test_practice",
    "listening_jijing_part",
    "listening_player",
    "api_listening_data",
    "miniprogram.get_practice_catalog",
    "miniprogram.get_student_cambridge_reading_task",
    "miniprogram.get_student_cambridge_listening_task",
    "api_student_listening_task",
    "api_student_listening_submit_segment",
    "api_listening_jijing_submission",
    "api_listening_jijing_submit",
}
MODULES = (
    "exam_sprint",
    "question_type_practice",
    "reading_study",
    "writing_library",
    "study_desk",
)
# Staff pages and APIs keep their own @login_required and role checks, so an anonymous
# visit still redirects to /login and the APIs still answer 401/403. The glossary only
# holds the grammar-term explanations shared by every Reading Study page.
SELF_CHECKED = frozenset(
    (
        "reading_study_practice.review_page",
        "reading_study_practice.review_students",
        "reading_study_practice.review_student",
        "reading_study_practice.review_student_task",
        "reading_study_practice.review_student_passage",
        "question_type_practice.teacher_index",
        "question_type_practice.teacher_result",
        "question_type_practice.assign_api",
        "question_type_practice.repush_api",
        "reading_study.reading_study_glossary_view",
    )
)
# A mini-program web-view opens a task link without any browser session. Reading Study
# routes validate that link in reading_study_tasks.load_context() whenever task_id is sent.
STUDY_LINK_ROUTES = frozenset(
    (
        "reading_study.reading_study_page",
        "reading_study.reading_study_passage",
        "reading_study.list_expressions",
        "reading_study.save_expression",
        "reading_study.delete_expression",
        "reading_study_practice.list_attempts",
        "reading_study_practice.submit_attempt",
    )
)
JIJING_LINK_ROUTES = frozenset(
    ("listening_jijing_part", "api_listening_jijing_submission", "api_listening_jijing_submit")
)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def clear_exam_scope():
    from services import mock_exam_review_workflow as workflow

    for key in (
        "paper_media",
        workflow.EXAM_SESSION_KEY,
        workflow.EXAM_SESSION_AUTH_AT_KEY,
        workflow.EXAM_SESSION_PROOF_KEY,
    ):
        session.pop(key, None)


def close_room():
    session.pop("classroom_unlocked", None)
    key = session.pop("practice_room", None)
    if key:
        ClassroomGrant.query.filter_by(key=_digest(key)).delete()
        db.session.commit()


def open_room():
    close_room()
    now = int(time.time())
    ClassroomGrant.query.filter(ClassroomGrant.expires <= now).delete()
    key = secrets.token_urlsafe()
    db.session.add(ClassroomGrant(key=_digest(key), expires=now + ROOM_LIFETIME))
    db.session.commit()
    session["practice_room"] = key


def room_active():
    if not has_request_context() or session.get("_user_id"):
        return False
    key = session.get("practice_room")
    if not key:
        return False
    grant = db.session.get(ClassroomGrant, _digest(key))
    return bool(grant and grant.expires > time.time())


def staff():
    user = getattr(request, "current_api_user", current_user)
    return bool(getattr(user, "is_active", False) and getattr(user, "role", "") in STAFF)


def _signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="practice-media-v1")


def _stamp(user, task):
    # Rotate media links when a user signs in again, a task changes or a binding is revoked.
    return _digest(
        str(
            (
                user.auth_token_hash,
                task.reading_access_token,
                task.listening_access_token,
                task.reading_test_id,
                task.listening_exercise_id,
                task.reading_passage_number,
                task.question_ids,
            )
        )
    )


def _sign(user, task, path):
    return _signer().dumps([user.id, task.id, _stamp(user, task), _digest(path)])


def native_media(payload, task):
    """WeChat InnerAudioContext and image elements cannot supply bearer headers."""
    user = getattr(request, "current_api_user", None)
    if not user:
        return payload

    def link(value, prefix=""):
        path = urlsplit(value).path
        if not path.startswith("/"):
            path = prefix + path
        if not path.startswith(("/static/", "/practice/sprint/assets/")):
            return ""
        return value + "?play=" + _sign(user, task, path)

    for part in payload.get("sections") or payload.get("passages") or [payload]:
        if part.get("audio"):
            part["audio"] = link(part["audio"], "/static/listening/")
        for group in part.get("groups", []):
            if group.get("image_url"):
                group["image_url"] = link(group["image_url"])
    return payload


def _native_playback():
    try:
        uid, tid, stamp, file_hash = _signer().loads(request.args["play"], max_age=MEDIA_LIFETIME)
    except (BadData, ValueError, TypeError):
        return False
    if _digest(request.path) != file_hash:
        return False
    user, task = db.session.get(User, uid), db.session.get(Task, tid)
    if not user or not user.is_active or user.role != User.ROLE_STUDENT or not task:
        return False
    return bool(
        _stamp(user, task) == stamp
        and access.owns(task, user.student_profile)
        and task_date_access(task).state not in ("future", "expired")
    )


def _asset():
    if request.endpoint == "exam_sprint.asset":
        return request.path
    if request.endpoint != "static":
        return None
    path = (
        posixpath.normpath("/" + request.view_args["filename"].replace("\\", "/"))
        .lower()
        .lstrip("/")
    )
    if path.split("/")[0] in DIRS:
        return path
    return None


def _link_token(task, fields):
    """The listening token of a jijing task link, as sent in the query or the JSON body."""
    token = fields.get("token", request.args.get("token"))
    if "token" in fields and str(fields["token"]) != request.args.get("token", fields["token"]):
        return False
    expected = task.listening_access_token
    return bool(
        task.listening_resource_type == "jijing"
        and isinstance(token, str)
        and token
        and expected
        and secrets.compare_digest(expected.encode(), token.encode())
        and access.consistent_jijing_link(task)
    )


def _bound_task(profile, *, link=False):
    args = request.view_args or {}
    fields = request.get_json(silent=True) or {} if request.is_json else {}
    if not isinstance(fields, dict):
        return access.deny("invalid_body", 400)
    identifiers = {str(row["task_id"]) for row in (args, fields, request.args) if "task_id" in row}
    if len(identifiers) > 1:
        return access.deny("task_mismatch", 409)
    tid = args.get("task_id", fields.get("task_id", request.args.get("task_id")))
    if tid is None:
        return access.deny("material_access_required") if link else None
    try:
        task = db.session.get(Task, int(tid))
    except (ValueError, TypeError):
        return access.deny("invalid_task", 400)
    if not task or not (access.owns(task, profile) or (link and _link_token(task, fields))):
        if request.blueprint == "miniprogram":
            return access.deny("task_not_found", 404)
        return access.deny()
    if task_date_access(task).state in ("future", "expired"):
        return access.deny("task_unavailable")
    if args.get("part_id") and (
        task.listening_resource_type != "jijing" or task.listening_exercise_id != args["part_id"]
    ):
        return access.deny()
    if args.get("exercise_id") and task.listening_exercise_id != args["exercise_id"]:
        return access.deny()
    if link:
        g.task_link = task
    return None


def _task_link():
    """Without an account, staff or classroom session only a valid task link may pass."""
    if "Authorization" not in request.headers:
        if request.endpoint in STUDY_LINK_ROUTES:
            from services.reading_study_tasks import requested_task

            if requested_task(request.get_json(silent=True) if request.is_json else None):
                return None
        elif request.endpoint in JIJING_LINK_ROUTES:
            return _bound_task(None, link=True)
    return access.deny("material_access_required")


def _authorize():
    profile = access.account_profile()
    if not (profile or staff() or (not hasattr(request, "current_api_user") and room_active())):
        return _task_link()
    if (
        (request.endpoint in PAGES and request.endpoint not in access.PAPER_ENDPOINTS)
        or request.endpoint.startswith("api_student_listening_")
        or (
            request.blueprint == "question_type_practice"
            and "task_id" in request.view_args
            and request.endpoint
            not in {"question_type_practice.teacher_result", "question_type_practice.repush_api"}
        )
    ):
        from services.task_link_recovery import stale_link_page

        # An owner holding an old jijing link is told before answering, not after.
        return _bound_task(profile) or stale_link_page(profile)
    return None


def protect():
    endpoint = request.endpoint or ""
    if endpoint in SELF_CHECKED:
        return None
    asset = _asset()
    if asset:
        g.protected_material = True
        if not asset.lower().endswith(MEDIA):
            return access.deny("raw_material")
        if "play" in request.args:
            return None if _native_playback() else access.deny("invalid_media")
        if _mock_asset():
            return None
    elif not (
        endpoint in PAGES
        or endpoint.startswith(
            (
                "api_reading_test_",
                "api_listening_test_",
                "api_student_listening_",
                "reading_study_practice.",
            )
        )
        or request.blueprint in MODULES
    ):
        return None
    g.protected_material = True
    if "Authorization" in request.headers:
        from api.auth_utils import require_api_user

        return require_api_user()(_authorize)()
    return _authorize()


def private(response):
    if getattr(g, "protected_material", False) or request.endpoint in (
        "practice_library",
        "api_practice_tasks",
        "practice_history.practice_history_attempt",
        "practice_history.practice_history",
        "api_practice_identity",
        "api_student_practices_today",
        "mock_exam_review.student_mock_exams",
    ):
        if (
            response.status_code in (400, 401, 403, 404, 409)
            and request.method in ("GET", "HEAD")
            and (request.endpoint in PAGES or request.blueprint in MODULES)
            and not (_asset() or "/api/" in request.path or request.endpoint.startswith("api_"))
        ):
            response.set_data(render_template("practice/access.html", denied=True))
            response.mimetype = "text/html"
        response.headers["Cache-Control"] = "private, no-store, max-age=0"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.vary.update(("Cookie", "Authorization"))
        if _asset() and response.status_code in (200, 206):
            response.headers["Accept-Ranges"] = "bytes"
    return response


def mock_assets(payload, exam_session):
    """A valid exam session gets only media explicitly present on its open paper."""
    paths = set()

    def collect(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if (
                    key
                    in {
                        "audio",
                        "img_url",
                        "img_local",
                        "local_path",
                        "image",
                        "image_src",
                        "url",
                        "group_image_src",
                    }
                    and isinstance(value, str)
                    and value
                ):
                    path = urlsplit(value).path
                    if not path.startswith("/"):
                        if key == "audio":
                            path = "/static/listening/" + path
                        elif key == "image" and path.startswith("images/"):
                            path = "/static/writing_tests/" + path
                        else:
                            path = "/static/" + path
                    if path.lower().endswith(MEDIA):
                        paths.add(_digest(path)[:32])
                else:
                    collect(value)
        elif isinstance(node, list):
            for child in node:
                collect(child)

    collect(payload)
    previous = session.get("paper_media")
    if (
        previous
        and previous[0] == exam_session.id
        and previous[1] == _digest(exam_session.access_token)
    ):
        paths.update(previous[3])
    session["paper_media"] = [
        exam_session.id,
        _digest(exam_session.access_token),
        int(time.time()) + MEDIA_LIFETIME,
        sorted(paths),
    ]
    return payload


def _mock_asset():
    grant = session.get("paper_media")
    if not grant or time.time() >= grant[2] or _digest(request.path)[:32] not in grant[3]:
        return False
    from models import MockExamSession

    exam = db.session.get(MockExamSession, grant[0])
    if not exam or exam.status == MockExamSession.STATUS_REPLACED:
        return False
    return bool(exam.access_token and _digest(exam.access_token) == grant[1])


def paper(payload, kind, *, review=False, scope=None):
    from services.ielts_exam_payload import build_review_payload, build_simulation_payload

    units, number = ("passages", "passage") if kind == "reading" else ("sections", "section")
    scope = getattr(g, "paper_scope", None) if scope is None else scope
    selected = payload.get(units, [])
    if scope:
        selected = [item for item in selected if str(item.get(number)) == str(scope)]
        if not selected:
            abort(404)
    data = {**payload, units: selected}
    if review or staff() or room_active():
        return build_review_payload(data, kind)
    safe = build_simulation_payload(data, kind)
    from services.practice_versions import version

    safe.pop("simulation_payload", None)
    safe["material_version"] = version(data, kind, scope)
    for item in safe[units]:
        for group in item.get("groups", []):
            for question in group.get("questions", []):
                question.pop("start", None)
                question.pop("end", None)
    if kind == "listening":
        for section in safe["sections"]:
            _attach_waveform(section)
    return safe


def _attach_waveform(section):
    import json
    from pathlib import Path

    name = section.get("audio")
    if not name or Path(name).name != name:
        return
    root = Path(current_app.static_folder) / "listening"
    try:
        data = json.loads((root / "waveforms" / (name + ".json")).read_bytes())
        heights = data["heights"]
        if (
            data["size"] == (root / name).stat().st_size
            and 10 <= len(heights) <= 512
            and all(type(value) is int and 1 <= value <= 40 for value in heights)
        ):
            section["waveform"] = heights
    except (OSError, KeyError, ValueError, TypeError):
        return


def jijing(payload):
    if staff() or room_active():
        return payload
    from copy import deepcopy

    from services.ielts_exam_payload import _strip_forbidden

    safe = deepcopy(payload)
    for group in safe.get("groups", []):
        items = group.get("items") or []
        for item in items:
            item["max_selections"] = len(str(item.get("answer") or "").split(","))
        if (
            items
            and items[0]["max_selections"] > 1
            and all(item.get("answer") == items[0].get("answer") for item in items)
        ):
            group["response_layout"] = "combined_multi"
    _strip_forbidden(safe)
    if g.get("task_link") is not None:
        _link_media(safe, g.task_link)
    return safe


def _link_media(payload, task):
    """A task-link page has no session, so its audio and images play through signed URLs."""
    owner = access.score_owner(task)
    user = owner.user if owner else None
    if not user:
        return

    def signed(value, prefix):
        if not isinstance(value, str) or not value or value.startswith(("http:", "https:")):
            return value
        path = value if value.startswith("/") else prefix + value
        if not path.startswith(("/static/", "/practice/sprint/assets/")):
            return value
        return value + "?play=" + _sign(user, task, path)

    audio = payload.get("audio")
    if isinstance(audio, dict):
        audio["local_path"] = signed(audio.get("local_path"), "/static/listening_jijing/")
    for group in payload.get("groups") or []:
        if group.get("img_url"):
            group["img_url"] = signed(group["img_url"], "/static/listening_jijing/")
