"""Read-only task previews for teachers, assistants and admins (see services/staff_task_preview)."""

from flask import Blueprint, abort, render_template
from flask_login import current_user, login_required

from models import Task, User, db
from services import staff_task_preview as preview

staff_task_preview_bp = Blueprint("staff_task_preview", __name__)
STAFF = (User.ROLE_TEACHER, User.ROLE_ASSISTANT, User.ROLE_ADMIN)


@staff_task_preview_bp.get("/tasks/<int:task_id>/preview")
@login_required
def task_preview(task_id: int):
    if current_user.role not in STAFF:
        abort(403)
    task = db.session.get(Task, task_id)
    if task is None:
        abort(404)
    if not preview.allowed(task):
        return render_template("staff/task_preview.html", denied=True), 403
    context = preview.build(task)
    if context is None:
        abort(404)
    response = render_template("staff/task_preview.html", **context)
    return response, 200, {"Cache-Control": "private, no-store", "Referrer-Policy": "same-origin"}
