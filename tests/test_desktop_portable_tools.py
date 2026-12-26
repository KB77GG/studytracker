"""The portable check of the desktop app names the hashes of its tools, and refuses others.

It runs by hand, on a Mac. Here it is noticed when somebody changes one of these files.
"""

import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "docs/reviews/student-practice-w6-20261218/d1-12/portable/isolated.py"


class PortableToolsTest(unittest.TestCase):
    def test_the_hashes_are_those_of_the_files(self):
        runpy.run_path(str(CHECK))["check_tools"](ROOT)


if __name__ == "__main__":
    unittest.main()
