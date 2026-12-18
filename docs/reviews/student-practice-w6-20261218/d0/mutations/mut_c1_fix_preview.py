"""Run the C1 contract tests against the proposed fix (c1_fix_preview.apply()).

Expected: the four expectedFailure tests become unexpected successes (the run fails, as it
must, until the markers are removed with the real fix); every other C1 test passes.

    PYTHONPATH=docs/reviews/student-practice-w6-20261218/d0/mutations \\
        .venv/bin/python -B docs/reviews/practice-web-batch1-20261126/run_tests.py mut_c1_fix_preview
"""

import c1_fix_preview

c1_fix_preview.apply()

from tests.test_practice_c1_legacy_contract_app import C1LegacyContractTest, OracleTest  # noqa: E402,F401
