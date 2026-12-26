"""Isolation required. Exercise the production check's actual main() via its synthetic server."""

import secrets

from tests import test_check_practice_release as cases


class Window(cases.PracticeReleaseTest):
    def setUp(self):
        super().setUp()
        self.sql("UPDATE mock_exam SET is_active=0")

    def test_two_sections(self):
        # The reference fixture has a single user agent. These are two separate drafts.
        self.seen(
            (0.75, "GET /listening/test/example?section=1", "-", cases.IPAD),
            (0.5, "GET /listening/test/example?section=2", "-", cases.IPAD),
            (
                0.2,
                "POST /api/listening/test/example/submit",
                "https://example.invalid/listening/test/example?section=2",
                cases.IPAD,
            ),
        )
        self.look(1, "--window")

    def test_no_recent_log(self):
        self.seen()  # only the fixture's one 400-hour-old record
        self.look(1, "--window")

    def test_no_log(self):
        self.look(1, "--window", log=False)

    def test_no_referrer(self):
        name = "Synthetic Student example"
        self.student(name, password="N/A")
        grant = secrets.token_urlsafe()
        number = self.task(
            name, reading_test_id="example", grading_mode="reading_test", reading_access_token=grant
        )
        self.seen(
            (4, f"GET /reading/test/example?task_id={number}&token={grant}", "-", cases.IPAD),
            (3, "POST /api/reading/test/example/submit", "-", cases.IPAD),
        )
        self.look(1, "--window")

    def test_other_paper_control(self):
        self.seen(
            (0.75, "GET /listening/test/other?section=1", "-", cases.IPAD),
            (0.5, "GET /listening/test/example?section=2", "-", cases.IPAD),
            (
                0.2,
                "POST /api/listening/test/example/submit",
                "https://example.invalid/listening/test/example?section=2",
                cases.IPAD,
            ),
        )
        self.look(1, "--window")
