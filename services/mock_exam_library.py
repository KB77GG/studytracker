"""The library's current IELTS papers, for mock exams only."""

from flask import current_app


def load(section, test_id):
    loaders = current_app.extensions.get("mock_exam_library") or {}
    return loaders[section](test_id)[0] if test_id and section in loaders else None
