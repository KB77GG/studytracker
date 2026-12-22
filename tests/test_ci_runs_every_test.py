"""A test which the CI workflow does not name can fail for months and nobody notices."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


class CiRunsEveryTest(unittest.TestCase):
    def test_every_python_module_is_named(self):
        named = set(re.findall(r"\btests[./](test_\w+)(?!\w|\.js)", WORKFLOW))
        there = {path.stem for path in (ROOT / "tests").glob("test_*.py")}
        self.assertEqual(sorted(there - named), [], "add these to .github/workflows/ci.yml")
        self.assertEqual(sorted(named - there), [], "these no longer exist")

    def test_plain_functions_run_under_pytest(self):
        """unittest finds nothing in such a module and reports success."""
        pytest = set(re.findall(r"tests/(test_\w+)\.py", WORKFLOW))
        plain = {
            path.stem
            for path in (ROOT / "tests").glob("test_*.py")
            if re.search(r"^def test_", path.read_text(encoding="utf-8"), re.MULTILINE)
        }
        self.assertEqual(sorted(plain - pytest), [])

    def test_every_client_side_test_runs(self):
        self.assertIn("run: node --test tests/test_*.js\n", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
