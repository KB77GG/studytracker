"""An optional launch address, not a new authentication or content channel."""

import re
from ipaddress import ip_address

from flask import Blueprint, current_app, g, jsonify, redirect, request, url_for
from flask_login import current_user

from api import study_desk
from services import practice_access, web_session

START = "/practice/app/"
practice_install_bp = Blueprint("practice_install", __name__, url_prefix=START)


@practice_install_bp.app_template_global("practice_install_enabled")
def _enabled():
    return current_app.config.get("PRACTICE_INSTALL_ENABLED") is True and bool(
        practice_access.desk_user_ids() or practice_access.pwa_user_ids()
    )


@practice_install_bp.app_template_global("practice_install_eligible")
def eligible():
    if getattr(request, "desktop_admitted", False):
        return False
    return (
        _enabled()
        and current_user.is_authenticated
        and current_user.is_active
        and not hasattr(request, "current_api_user")
        and (study_desk.participant() or study_desk.pwa_participant())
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


def _standalone_host(host):
    """Accept DNS names or literal IPs, never the shared sites on any port."""
    host = host.lower()
    if host in {"studytracker.xin", "www.studytracker.xin", "9fnnn.com", "www.9fnnn.com"}:
        return False
    if host.startswith("[") or host.rsplit(".", 1)[-1].isdigit():
        try:
            return ip_address(host.strip("[]")).version == (6 if host.startswith("[") else 4)
        except ValueError:
            return False
    return len(host) <= 253 and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")
    )


def _manifest_scope(*, is_w5_member):
    # Only the dedicated site's app factory may opt in. Match the HTTPS authority
    # directly, without accepting URL paths, credentials or proxy overrides.
    origin = current_app.config.get("PRACTICE_STANDALONE_ORIGIN")
    if not isinstance(origin, str) or request.scheme != "https":
        return START
    if origin != f"https://{request.headers.get('Host', '')}":
        return START
    match = re.fullmatch(
        r"https://([a-zA-Z0-9.-]+|\[[0-9a-fA-F:.]+\])(?::([1-9][0-9]{0,4}))?", origin
    )
    if not match or int(match[2] or 443) > 65535 or not _standalone_host(match[1]):
        return START
    # eligible() has already admitted this user. W5 wins on overlap.
    return START if is_w5_member() else "/"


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
        scope=_manifest_scope(is_w5_member=study_desk.participant),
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
