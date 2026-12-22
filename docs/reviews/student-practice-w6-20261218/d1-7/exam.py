"""An existing bound session or a teacher action in the isolated fixture."""

import runpy
from pathlib import Path


def run(app, manifest):
    from models import MockExamSession, db
    from services import exam_integrity

    with app.app_context():
        path = Path(db.engine.url.database)
        assert path.name == "app.sqlite" and "w6-d0-env-" in str(path)
        student = manifest["pwa1"]["users"]["b"]
        if not MockExamSession.query.count():
            fixture = runpy.run_path(
                str(Path(__file__).resolve().parents[4] / "tests/desktop_exam_fixture.py")
            )
            fixture["seed"](student["profile"])
            return {"created": True}
        row = MockExamSession.query.one()
        assert row.student_profile_id == student["profile"]
        args = row.exam_id, row.id
        assert exam_integrity.student_state(*args, section="reading")["is_locked"]
        result = exam_integrity.admin_action(*args, "unlock")
        return {"unlocked": result["unlock_count"] == 1 and not result["is_locked"]}
