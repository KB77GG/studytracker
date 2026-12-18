"""Mutation (must FAIL): the desk opens for any student who sends the desktop header.

Run: PYTHONPATH=docs/reviews/student-practice-w6-20261218/d0/mutations \
  .venv/bin/python -B docs/reviews/practice-web-batch1-20261126/run_tests.py mut_channel_marker
Expected: FAILED, in the "outside every list" and "markers change nothing" tests.
"""
from unittest.mock import patch

from flask import request

import api.study_desk as desk
from tests.test_practice_channel_isolation_app import ChannelInvarianceTest as Base

real = desk.participant
def spoofable():
    return real() or request.headers.get("X-StudyTracker-Client", "").startswith("desktop/")

class MarkerMutation(Base):
    def setUp(self):
        super().setUp()
        mutation = patch.object(desk, "participant", spoofable)
        mutation.start()
        self.addCleanup(mutation.stop)


del Base
