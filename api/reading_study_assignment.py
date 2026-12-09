"""Small staff catalog endpoint for assigning a standalone Reading Study task."""

from flask import Blueprint, jsonify, request

from api.task_planner import invalid_input, staff_guard
from services import task_planner_resources as resources

reading_study_assignment_bp = Blueprint("reading_study_assignment", __name__)
reading_study_assignment_bp.register_error_handler(ValueError, invalid_input)


@reading_study_assignment_bp.before_request
def staff_only():
    return staff_guard("/tasks")


@reading_study_assignment_bp.after_request
def private(response):
    response.headers["Cache-Control"] = "private, no-store"
    return response


@reading_study_assignment_bp.get("/api/reading-study/assignment/catalog")
def catalog():
    return jsonify(ok=True, **resources.catalog("reading_study", request.args.to_dict()))
