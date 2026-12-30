"""Independent file/markup checks and fail-closed input tests. No browser or service."""

import base64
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


class Credits(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles = []
        self.texts = []
        self.dest = None

    def handle_starttag(self, tag, attrs):
        if tag == "pre" or (tag == "span" and dict(attrs).get("class") == "title"):
            self.dest = self.texts if tag == "pre" else self.titles
            self.dest.append("")

    def handle_data(self, data):
        if self.dest is not None:
            self.dest[-1] += data

    def handle_endtag(self, tag):
        if tag in ("pre", "span"):
            self.dest = None


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = generate.render()
        cls.notices = generate.pinned(generate.NOTICES)
        (body,) = re.findall(
            rb'<script type="application/json" id="data">([^<]+)</script>', cls.page
        )
        cls.body = body
        cls.data = json.loads(body)

    def test_complete_notices(self):
        original = Credits()
        original.feed((self.notices.INPUTS / "LICENSES.chromium.html").read_bytes().decode())
        original.close()
        rows = self.data["rows"]
        self.assertEqual(set(self.data), {"mit", "rows"})
        self.assertEqual(self.data["mit"].encode(), (self.notices.INPUTS / "LICENSE").read_bytes())
        self.assertEqual([r["no"] for r in rows], list(range(1, 502)))
        self.assertEqual([r["text"] for r in rows], original.texts)
        self.assertEqual([r["title"] for r in rows], original.titles)
        self.assertEqual(len(set(original.titles)), 490)
        self.assertFalse(re.search(rb"[<>&]", self.body))

    def test_exact_fixtures(self):
        for key, (_, digest) in generate.TRACKS.items():
            pattern = (
                rb'<script type="application/octet-stream" id="'
                + key.lower().encode()
                + rb'-mp3">([^<]+)</script>'
            )
            (data,) = re.findall(pattern, self.page)
            self.assertEqual(
                hashlib.sha256(base64.b64decode(data, validate=True)).hexdigest(), digest
            )
            self.assertEqual(self.page.count(digest.encode()), 1)

    def test_csp_and_isolation(self):
        (csp,) = re.findall(rb'Content-Security-Policy" content="([^"]+)"', self.page)
        self.assertIn(b"default-src 'none'", csp)
        self.assertIn(b"media-src blob:;", csp)
        for tag in (b"style", b"script"):
            (text,) = re.findall(b"<" + tag + b">(.*?)</" + tag + b">", self.page, re.S)
            digest = base64.b64encode(hashlib.sha256(text).digest())
            self.assertIn(tag + b"-src 'sha256-" + digest + b"'", csp)
            if tag == b"script":
                self.assertFalse(
                    re.search(
                        rb"(?i)innerHTML|outerHTML|insertAdjacentHTML|document.write|eval\(|fetch\(|XMLHttpRequest|WebSocket|postMessage|localStorage|sessionStorage|indexedDB|navigator\.|getUserMedia|clipboard|cookie|volume\s*=|window.open",
                        text,
                    )
                )
        self.assertEqual(self.page.count(b"</script>"), 4)
        self.assertNotIn(b"/Users/", self.page)
        self.assertFalse(
            re.search(
                rb"(?i)<(?:a |iframe|object|embed|link|img|form|base)\b|\b(?:src|href)\s*=\s*[\"']",
                self.page,
            )
        )
        self.assertNotIn(b"unsafe-", csp)

    def test_altered_inputs(self):
        read = Path.read_bytes
        for path in (
            *generate.PINS,
            self.notices.BASE,
            self.notices.CATALOG,
            self.notices.INPUTS / "LICENSE",
            self.notices.INPUTS / "LICENSES.chromium.html",
        ):
            with self.subTest(file=path.name):
                original = read(path)

                def altered(p, target=path, src=original):
                    return bytes([src[0] ^ 1]) + src[1:] if p == target else read(p)

                with patch.object(Path, "read_bytes", altered), self.assertRaises(ValueError):
                    if path in generate.PINS:
                        generate.pinned(path)
                    else:
                        self.notices.payload()

    def test_bad_output_and_cleanup(self):
        temporary = []

        def corrupt(page, _env):
            temporary.append(page.parent)
            (page / "seek.mp3").write_bytes(b"bad")

        fixture = generate.pinned(generate.FIXTURES)
        with (
            patch.object(generate, "pinned", return_value=fixture),
            patch.object(fixture, "synthesize", corrupt),
            self.assertRaises(ValueError),
        ):
            generate.samples()
        self.assertEqual(len(temporary), 1)
        self.assertFalse(temporary[0].exists())

    def test_reject_link(self):
        with tempfile.TemporaryDirectory(dir=generate.WORK) as tmp:
            link = Path(tmp) / "fixture"
            link.symlink_to(generate.FIXTURES)
            with self.assertRaises(ValueError):
                generate.checked(link, generate.PINS[generate.FIXTURES])

    def test_cli(self):
        for args in ([], ["--help"]):
            proc = subprocess.run(
                [sys.executable, "-IB", HERE / "generate.py", *args],
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, int(bool(args)))
            self.assertTrue(proc.stdout == (b"" if args else self.page))


if __name__ == "__main__":
    unittest.main(verbosity=2)
