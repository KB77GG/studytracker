"""An optional launch address, not a new authentication or content channel."""

from flask import Blueprint, current_app, g, jsonify, redirect, request, url_for
from flask_login import current_user

from api import study_desk
from services import practice_access, web_session

START = "/practice/app/"
practice_install_bp = Blueprint("practice_install", __name__, url_prefix=START)


@practice_install_bp.app_template_global("practice_install_enabled")
def _enabled():
    return current_app.config.get("PRACTICE_INSTALL_ENABLED") is True and bool(
        practice_access.desk_user_ids()
    )


@practice_install_bp.app_template_global("practice_install_eligible")
def eligible():
    return (
        _enabled()
        and current_user.is_authenticated
        and current_user.is_active
        and not hasattr(request, "current_api_user")
        and study_desk.participant()
    )


@practice_install_bp.before_request
def private_entry():
    # Reuse the desk context and private/no-store policy, including on redirects.
    g.protected_material = True


@practice_install_bp.get("/")
def launch():
    if not _enabled() or practice_access.classroom():
        return redirect("/practice")
    if not current_user.is_authenticated or not current_user.is_active:
        return redirect(url_for("login", next=START, entry="qr"))
    if not eligible():
        return redirect("/practice")
    if request.args.get("layout") == "classic":
        return redirect("/practice?layout=classic")
    if request.query_string:
        return redirect(START)
    return study_desk.page(app_window=True)


@practice_install_bp.get("/logout")
def logout():
    # Use the same cleanup as /logout. Never accept a destination from the URL.
    target = url_for("login", next=START, entry="qr") if eligible() else url_for("login")
    web_session.end()
    return web_session.finish(redirect(target))


@practice_install_bp.get("/manifest.webmanifest")
def manifest():
    owner = request.headers.get("X-Practice-Owner")
    if not eligible():
        if request.method == "HEAD" and owner and _enabled() and not current_user.is_authenticated:
            return "", 401
        return "", 404
    # A returning tab may still have an install prompt for a different pilot.
    if request.method == "HEAD" and owner is not None and owner != practice_access.owner_key():
        return "", 409
    response = jsonify(
        id=START,
        start_url=START,
        scope=START,
        display="standalone",
        name="Sage Path 学习桌",
        short_name="Sage Path",
        description="在线刷题、背单词和模考",
        lang="zh-CN",
        theme_color="#006e67",
        background_color="#fffefa",
        icons=[
            {
                "src": f"/static/brand/practice-{size}.png",
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": "any",
            }
            for size in (192, 512)
        ],
        related_applications=[{"platform": "webapp", "url": url_for(".manifest")}],
        prefer_related_applications=False,
    )
    response.mimetype = "application/manifest+json"
    return response
