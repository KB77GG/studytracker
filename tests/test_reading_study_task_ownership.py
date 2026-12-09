"""Same-name profiles must never receive one another's Reading Study capability."""

import time
import unittest
import uuid
from types import SimpleNamespace

import jwt

from models import StudentProfile, User, db
from services.reading_study_task_views import belongs_to_profile
from tests import test_reading_study_tasks_app as integration


class ReadingStudyOwnershipHelperTest(unittest.TestCase):
    def test_identity_uses_profile_id_for_tasks_and_plan_items(self):
        profile = SimpleNamespace(id=7, full_name="Same Name", is_deleted=False)
        other = SimpleNamespace(id=8, full_name="Same Name", is_deleted=False)
        item = SimpleNamespace(
            resource_type="reading_study",
            is_deleted=False,
            plan=SimpleNamespace(student_id=7, is_deleted=False),
        )
        task = SimpleNamespace(grading_mode="reading_study", plan_item=item)
        for target in (task, item):
            self.assertTrue(belongs_to_profile(target, profile))
            self.assertFalse(belongs_to_profile(target, other))
            self.assertFalse(belongs_to_profile(target, None))
        item.plan.is_deleted = True
        self.assertFalse(belongs_to_profile(task, profile))
        task.plan_item = None
        self.assertFalse(belongs_to_profile(task, profile))
        self.assertTrue(belongs_to_profile(SimpleNamespace(grading_mode="manual"), other))


class ReadingStudyOwnershipAppTest(unittest.TestCase):
    # Reuse only fixture helpers; do not duplicate the existing route tests.
    setUpClass = classmethod(integration.ReadingStudyTasksAppTest.setUpClass.__func__)
    publish = integration.ReadingStudyTasksAppTest.publish

    def setUp(self):
        integration.ReadingStudyTasksAppTest.setUp(self)
        self.publish()
        with self.app.app_context():
            account = User(
                username="homonym_" + uuid.uuid4().hex[:12],
                password_hash="synthetic-unused",
                role=User.ROLE_STUDENT,
                is_active=True,
            )
            db.session.add(account)
            db.session.flush()
            profile = StudentProfile(full_name=self.student_name, user_id=account.id)
            db.session.add(profile)
            db.session.commit()
            self.other_id, self.other_account_id = profile.id, account.id
        self.other = self.app.test_client()
        with self.other.session_transaction() as session:
            session["_user_id"] = str(self.other_account_id)
            session["_fresh"] = True
        stamp = int(time.time())
        bearer = jwt.encode(
            {"sub": str(self.other_account_id), "iat": stamp, "exp": stamp + 3600},
            self.app.config["SECRET_KEY"],
            algorithm="HS256",
        )
        self.headers = {"Authorization": f"Bearer {bearer}"}

    def tearDown(self):
        with self.app.app_context():
            StudentProfile.query.filter_by(id=self.other_id).delete()
            User.query.filter_by(id=self.other_account_id).delete()
            db.session.commit()
        integration.ReadingStudyTasksAppTest.tearDown(self)

    def test_mini_list_detail_and_generic_writes_never_reveal_another_token(self):
        home = self.other.get("/api/miniprogram/student/tasks/today", headers=self.headers)
        self.assertEqual(home.status_code, 200, home.json)
        self.assertNotIn(self.task_id, [item["id"] for item in home.json["tasks"]])
        self.assertNotIn(self.token, home.get_data(as_text=True))
        base = f"/api/miniprogram/student/tasks/{self.task_id}"
        denied = [self.other.get(base, headers=self.headers)]
        denied.extend(
            self.other.post(base + suffix, json={}, headers=self.headers)
            for suffix in ("/submit", "/timer/start", f"/timer/{self.task_id}/stop")
        )
        for response in denied:
            self.assertEqual(response.status_code, 403, response.json)
            self.assertNotIn(self.token, response.get_data(as_text=True))
            self.assertNotIn("web_practice", response.json)

    def test_api_v1_plan_routes_already_reject_same_name_foreign_profile(self):
        response = self.other.get(
            f"/api/v1/students/{self.student_id}/plans/today",
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 403, response.json)
        base = f"/api/v1/students/plan-items/{self.item_id}"
        for suffix in ("/submit", "/reset", "/evidence", "/timer/start"):
            response = self.other.post(base + suffix, json={}, headers=self.headers)
            self.assertEqual(response.status_code, 403, response.json)
            self.assertNotIn(self.token, response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
