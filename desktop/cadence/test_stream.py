"""Exercise authorization, pre-roll selection and streaming with synthetic fixtures."""

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import FIX, TREE, desktop_mp3_versions, lab

from api import desktop_listening as route
from services import desktop_listening_audio as media
from services import desktop_mp3 as mp3

assert TREE == HERE.parents[1]


class Stream(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=lab.WORK)
        self.addCleanup(folder.cleanup)
        self.desk = lab.Desk(Path(folder.name))
        media._INDEXES.clear()
        self.base = self.desk.load(FIX / "tracks/seek.mp3")
        self.urls = [self.base[:-64] + v for v in desktop_mp3_versions(self.base[-64:])]

    def test_prefixes_and_index_reuse(self):
        plan, _ = next(iter(media._INDEXES.values()))
        tags = []
        source = self.desk.source.read_bytes()[plan.start : plan.end]
        with patch.object(mp3, "layout", side_effect=AssertionError("unexpected rescan")):
            for i, url in enumerate(self.urls):
                with self.desk.get(url) as r:
                    self.assertEqual(r.status_code, 200)
                    self.assertTrue(r.cache_control.private and r.cache_control.no_store)
                    body, tag = r.data, r.headers["ETag"]
                    tags.append(tag)
                self.assertEqual(body, plan.prefixes[i] + source)
                if not i:
                    digest = hashlib.sha256(body).hexdigest()
                    old = hashlib.sha256(
                        f"desktop-mp4:{self.base[-64:]}:{digest}".encode()
                    ).hexdigest()
                    self.assertEqual(tag, f'"{old}"')
                start = len(plan.prefixes[i]) - 3
                end = start + media.CHUNK + 11
                header = {"Range": f"bytes={start}-{end}", "If-Range": tag}
                with self.desk.get(url, header) as r:
                    self.assertEqual((r.status_code, r.data), (206, body[start : end + 1]))
                with self.desk.get(url, method="HEAD") as r:
                    self.assertEqual((r.data, r.headers["ETag"]), (b"", tag))
                if i:
                    with self.desk.get(url, dict(header, **{"If-Range": tags[0]})) as r:
                        self.assertEqual((r.status_code, r.data), (200, body))
        self.assertEqual(len(set(tags)), 3)

    def test_receipt_check_and_no_unauthorized_snapshot(self):
        real = route._resolve
        for url in self.urls[1:]:
            with patch.object(media, "_snapshot", side_effect=AssertionError("media access")):
                for address, user, status in [
                    (url, self.desk.login(2), 403),
                    (url, self.desk.app.test_client(), 401),
                    (url + "?x=1", None, 403),
                    (url[:-64] + "0" * 64, None, 403),
                ]:
                    with self.desk.get(address, client=user, method="HEAD") as r:
                        self.assertEqual(r.status_code, status)
                with patch("api.practice_desktop.running", return_value=1):
                    with self.desk.get(url) as r:
                        self.assertEqual(r.status_code, 409)
            for original, status in [(self.base, 206), (url, 403)]:

                def resolved(*args, version=original[-64:]):
                    assignment = real(*args)
                    return SimpleNamespace(
                        scope=assignment.scope,
                        payload=assignment.payload,
                        receipt=SimpleNamespace(material_version=version),
                    )

                with patch.object(route, "_resolve", resolved):
                    with self.desk.get(url, {"Range": "bytes=-10"}) as r:
                        self.assertEqual(r.status_code, status)

    def test_digest_even_on_hit(self):
        src = self.desk.source
        info = src.stat()
        with src.open("r+b") as f:
            f.seek(4009)
            f.write(b"alter")
        os.utime(src, ns=(info.st_atime_ns, info.st_mtime_ns))
        for url in self.urls:
            with self.desk.get(url, {"Range": "bytes=1-2"}) as r:
                self.assertEqual(r.status_code, 403)

    def test_abort_and_mid_stream_change(self):
        for action in ("cancel", "replace", "truncate", "416", "412", "HEAD"):
            url = self.desk.load(FIX / "tracks/seek.mp3")
            src = self.desk.source
            opened = []
            real = media._open

            def record(path, opened=opened, real=real):
                opened.append(real(path))
                return opened[-1]

            with patch.object(media, "_open", record):
                headers = {"416": {"Range": "bytes=-0"}, "412": {"If-Match": '"bad"'}}.get(action)
                with self.desk.get(url, headers, method="HEAD" if action == "HEAD" else "GET") as r:
                    if action in ("416", "412", "HEAD"):
                        self.assertEqual(r.status_code, 200 if action == "HEAD" else int(action))
                    else:
                        chunks = iter(r.response)
                        self.assertEqual(len(next(chunks)), media.CHUNK)
                        if action == "cancel":
                            self.assertFalse(opened[-1].closed)
                        else:
                            if action == "truncate":
                                src.write_bytes(b"")
                            else:
                                src.rename(src.with_suffix(".previous"))
                                src.write_bytes(b"replacement")
                            with self.assertRaises((ValueError, OSError)):
                                next(chunks)
                self.assertTrue(opened and all(f.closed for f in opened))

    def test_budgets_and_fallback(self):
        for _ in range(6):
            self.desk.load(FIX / "tracks/seek.mp3")
        self.assertLessEqual(len(media._INDEXES), 4)
        for plan, _ in media._INDEXES.values():
            self.assertEqual(len(plan.prefixes), 3)
            self.assertTrue(all(len(p) < 404000 and p.endswith(b"mdat") for p in plan.prefixes))
        for limit in ["MAX_BYTES", "MAX_FRAMES"]:
            with patch.object(mp3, limit, 1):
                with self.desk.get(self.urls[1]) as r:
                    self.assertEqual(r.status_code, 403)
        url = self.desk.load(FIX / "tracks/control.mp3")
        with self.desk.get(url[:-64] + desktop_mp3_versions(url[-64:])[1]) as r:
            self.assertEqual(r.status_code, 403)

    def test_unavailable_reservoir(self):
        raw = bytearray(b"\xff\xfb\x14\xc0" + bytes(92))
        raw.extend((FIX / "long.mp3").read_bytes())
        first = mp3._frame(raw, 0, len(raw))
        self.assertLess(first.size - first.xing_offset, 511)
        raw[first.size + 4 : first.size + 6] = b"\xff\x80"
        plan = mp3.layout(raw)
        self.assertEqual((plan.mode, len(plan.prefixes)), ("indexed-mp4", 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
