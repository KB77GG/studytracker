"""Mutation (must FAIL): a naive D1 that merges the desktop list into the W5 desk list.

Run: PYTHONPATH=docs/reviews/student-practice-w6-20261218/d0/mutations \
  .venv/bin/python -B docs/reviews/practice-web-batch1-20261126/run_tests.py mut_channel_naive
Expected: FAILED, in test_desktop_admission_never_changes_ordinary_web_or_mini_program.
"""
from unittest.mock import patch

from flask import current_app

import services.practice_access as access
from tests.test_practice_channel_isolation_app import ChannelInvarianceTest as Base

real = access.desk_user_ids
def merged():
    extra = str(current_app.config.get("PRACTICE_DESKTOP_USER_IDS") or "")
    ids = set(real())
    if current_app.config.get("PRACTICE_DESKTOP_ENABLED"):
        ids |= {p for p in extra.split(",") if p.isdigit()}
    return frozenset(ids)

class NaiveDesktopMutation(Base):
    def setUp(self):
        super().setUp()
        mutation = patch.object(access, "desk_user_ids", merged)
        mutation.start()
        self.addCleanup(mutation.stop)


del Base
