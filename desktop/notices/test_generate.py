"""Offline tests against the two fixed originals. Run with python -IB."""

import hashlib
import html.parser
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate


class Originals(html.parser.HTMLParser):
    """Read decoded text via a parser independent of the generator's extraction."""

    def __init__(self):
        super().__init__()
        self.titles = []
        self.bodies = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "pre" or (tag == "span" and dict(attrs).get("class") == "title"):
            self.current = self.bodies if tag == "pre" else self.titles
            self.current.append("")

    def handle_endtag(self, tag):
        if tag in ("span", "pre"):
            self.current = None

    def handle_data(self, data):
        if self.current is not None:
            self.current[-1] += data


class Generator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = generate.render()
        (data,) = re.findall(
            rb'<script type="application/json" id="data">([^<]+)</script>', cls.page
        )
        cls.data = json.loads(data)

    def test_order_text_and_duplicates(self):
        original = Originals()
        original.feed((generate.INPUTS / "LICENSES.chromium.html").read_bytes().decode())
        original.close()
        rows = self.data["rows"]
        self.assertEqual(len(rows), 501)
        self.assertEqual(len(set(original.titles)), 490)
        self.assertEqual([r["no"] for r in rows], list(range(1, 502)))
        self.assertEqual([r["title"] for r in rows], original.titles)
        self.assertEqual([r["text"] for r in rows], original.bodies)
        self.assertEqual(self.data["mit"].encode(), (generate.INPUTS / "LICENSE").read_bytes())
        self.assertEqual(
            hashlib.sha256(rows[107]["text"].encode()).hexdigest(),
            "903a6faa336b60d419bc6eb2bcffe4ca8bd9446735e5de4fcc901c80e9f22327",
        )
        for r in rows[397:409]:
            self.assertTrue(r["title"].startswith("symphonia"))
            self.assertIn("Mozilla Public License Version 2.0", " ".join(r["text"].split()))

    def test_no_gate(self):
        base = json.loads(generate.BASE.read_bytes())
        self.assertEqual(self.data["status"], "blocked")
        self.assertIs(self.data["deliverable"], False)
        self.assertEqual(len(self.data["blockers"]), 12)
        self.assertEqual(
            self.data["blockers"], [{"id": b["id"], "gap": b["gap"]} for b in base["blockers"]]
        )

    def test_single_file_and_inert_data(self):
        sample = "</script><script>alert(1)</script>&lt;\u2028"
        encoded = generate.json_text(sample)
        self.assertNotRegex(encoded, "[<>&]")
        self.assertEqual(json.loads(encoded), sample)
        self.assertNotRegex(self.page, rb"(?i)<(?:a |iframe|object|form|embed|link|img|base)\b")
        self.assertNotRegex(self.page, rb"(?i)\b(?:src|href)\s*=\s*[\"']")
        self.assertNotIn(b"/Users/", self.page)
        self.assertEqual(self.page.count(b"</script>"), 2)
        self.assertIn(b"default-src 'none'", self.page)

    def test_pin_before_parsing(self):
        read = Path.read_bytes
        for file in (
            generate.BASE,
            generate.CATALOG,
            generate.INPUTS / "LICENSE",
            generate.INPUTS / "LICENSES.chromium.html",
        ):
            with self.subTest(name=file.name):
                original = read(file)
                changed = bytes([original[0] ^ 1]) + original[1:]

                def altered(path, target=file, value=changed):
                    return value if path == target else read(path)

                with patch.object(Path, "read_bytes", altered):
                    with self.assertRaises(ValueError):
                        generate.render()

    def test_reject_short_missing_link(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(generate, "INPUTS", root):
                for action in ("missing", "short", "link"):
                    if action == "short":
                        (root / "LICENSE").write_bytes(b"test")
                    if action == "link":
                        (root / "LICENSE").unlink()
                        (root / "LICENSE").symlink_to(
                            generate.PRIVATE / "sage-notices-20261227/inputs/LICENSE"
                        )
                    with self.assertRaises(ValueError):
                        generate.render()

    def test_deterministic_and_no_user_paths(self):
        for args in ([], ["other"]):
            run = subprocess.run(
                [sys.executable, "-IB", HERE / "generate.py", *args],
                cwd=HERE,
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, int(bool(args)))
            self.assertEqual(run.stdout, b"" if args else self.page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
