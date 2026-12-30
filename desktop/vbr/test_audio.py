"""Exercise the real desktop blueprint without loading app.py or opening any socket."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lab import WORK, Desk, ffmpeg, noise, synthetic

from services import desktop_listening_audio as media
from services import desktop_mp3 as mp3


class Audio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=WORK)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.tracks = synthetic(cls.folder)
        cls.source = noise(cls.folder, 44100, 44100 * 4 + 197, "variable.mp3", channels=2)
        cls.original = cls.source.read_bytes()
        cls.desk = Desk(cls.folder)

    def setUp(self):
        self.url = self.desk.load(self.source)
        self.v = self.url.rsplit("/", 1)[1]

    def read(self, status=200, url=None, headers=None, **opts):
        with self.desk.get(url or self.url, headers, **opts) as r:
            self.assertEqual(r.status_code, status)
            self.assertTrue(r.cache_control.no_store and r.cache_control.private)
            if opts.get("marker", True):
                self.assertEqual(r.headers.getlist("X-StudyTracker-Desktop"), ["1"])
            if status in (200, 206):
                self.assertEqual(r.headers["Accept-Ranges"], "bytes")
                self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
            else:
                self.assertNotIn("X-StudyTracker-Audio", r.headers)
                self.assertNotIn(b"ftyp", r.data)
            return r.data, r.headers

    def test_versioned_bytes_and_head(self):
        body, h = self.read()
        self.assertEqual(h["X-StudyTracker-Audio"], "indexed-mp4")
        self.assertEqual(h["Content-Type"], "audio/mp4")
        self.assertNotIn("Last-Modified", h)
        self.assertRegex(h["ETag"], '^"[a-f0-9]{64}"$')
        self.assertNotEqual(h["ETag"], f'"{self.v}"')
        self.assertEqual(self.desk.source.read_bytes(), self.original)
        self.assertEqual(self.desk.load(self.source), self.url)
        data, head = self.read(method="HEAD")
        self.assertEqual(data, b"")
        self.assertEqual(int(head["Content-Length"]), len(body))
        self.assertEqual(head["ETag"], h["ETag"])

    def test_range_and_conditional(self):
        body, h = self.read()
        tag = h["ETag"]
        for span, start, end in [
            ("0-0", 0, 1),
            ("17-95", 17, 96),
            ("512-", 512, len(body)),
            ("-13", len(body) - 13, len(body)),
            ("0-999999", 0, len(body)),
        ]:
            data, result = self.read(206, headers={"Range": "bytes=" + span, "If-Range": tag})
            self.assertEqual(data, body[start:end])
            self.assertEqual(result["Content-Range"], f"bytes {start}-{end - 1}/{len(body)}")
            self.assertEqual(int(result["Content-Length"]), len(data))
            self.assertEqual(result["ETag"], tag)
        for span in ("99999999-", "-0", "3-2", "5-7,8-9", "a-b", "-", "0-" + "9" * 5000):
            _, result = self.read(416, headers={"Range": "bytes=" + span})
            self.assertEqual(result["Content-Range"], f"bytes */{len(body)}")
        date = "Thu, 31 Dec 2099 23:59:59 GMT"
        for other in [f'"{self.v}"', "W/" + tag, tag.strip('"'), "*", "", date]:
            data, h = self.read(headers={"Range": "bytes=20-25", "If-Range": other})
            self.assertEqual(body, data)
            self.assertNotIn("Content-Range", h)
        for headers in [{"If-None-Match": tag}, {"If-Modified-Since": date}, {"If-Match": tag}]:
            self.assertEqual(self.read(headers=headers)[0], body)
        self.read(412, headers={"If-Match": "W/" + tag, "Range": "bytes=1-3"})

    def test_admission_and_scope_before_representation(self):
        with patch.object(mp3, "representation", side_effect=AssertionError("unauthorized read")):
            for url in (
                self.url + "?download=1",
                self.url[:-64] + "0" * 64,
                self.url.replace("/2/audio/", "/1/audio/"),
                self.url.replace("/8/", "/08/"),
                self.url.replace("test3", "test1"),
                self.url.replace("/2/audio/", "/%32/audio/"),
            ):
                self.read(403, url, headers={"Range": "bytes=0-39"})
            self.read(403, client=self.desk.login(2), headers={"If-None-Match": "*"})
            self.read(403, headers={"X-Practice-Owner": "another"})
            self.read(401, client=self.desk.app.test_client())
            self.read(404, marker=False)
            self.read(405, method="OPTIONS")
            with patch("api.practice_desktop.running", return_value=123):
                self.read(409)
            self.read(403, client=self.desk.login(2), method="HEAD")

    def test_same_stat_replacement_and_stale_version(self):
        src = self.desk.source
        st = src.stat()
        changed = bytearray(self.original)
        changed[-4] ^= 2
        src.write_bytes(changed)
        os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.read(403, headers={"Range": "bytes=0-9"})
        src.write_bytes(self.original[:-100])
        self.read(403)
        src.unlink()
        self.read(403)

    def test_paths_and_platform(self):
        src = self.desk.source
        with patch.object(os, "supports_dir_fd", set()):
            self.read(403)
        src.unlink()
        try:
            src.symlink_to(self.source)
            self.read(403)
            src.unlink()
            os.link(self.source, src)
            self.read(403)
            src.unlink()
            os.mkfifo(src)
            self.read(403)
        finally:
            src.unlink(missing_ok=True)
        for name in ("../variable.mp3", "/variable.mp3", "variable.mp3/..", "file.json"):
            self.desk.section["audio"] = name
            self.read(403)

    def test_limits_and_invalid_tracks(self):
        with patch.object(media, "MAX_ORIGINAL", len(self.original) - 1):
            self.read(403)
        for limit in ("MAX_BYTES", "MAX_FRAMES"):
            with patch.object(mp3, limit, 5):
                data, h = self.read()
                self.assertEqual(h["X-StudyTracker-Audio"], "original-unindexed")
                self.assertEqual(data, self.original)
        self.read(403, self.desk.load(self.tracks / "bad.mp3"))
        self.assertRaises(ValueError, mp3.representation, b"")
        start = self.original.index(b"Xing")
        for bad in (
            b"ID3\x04\x00\x00\xff\x00\x00\x00",
            self.original[:-1],
            self.original + b"abc",
            b"\xff\xfb\x0c\0" * 500,
        ):
            self.assertRaises(ValueError, mp3.representation, bad)
        for pos in (start + 11, start + 14, start + 141, start + 155):
            bad = bytearray(self.original)
            bad[pos] ^= 8
            self.assertRaises(ValueError, mp3.representation, bytes(bad))

    def test_unindexed_metadata_and_reservoir(self):
        start = self.original.index(b"Xing")
        audio = self.original.index(b"\xff\xfb", start + 156)
        for offset, replacement in [
            (start, b"VBRI"),
            (start + 7, b"\x03"),
            (start + 120, b"test"),
            (audio + 4, b"\x01"),
        ]:
            data = self.original[:offset] + replacement + self.original[offset + len(replacement) :]
            self.assertEqual(mp3.representation(data), (data, "original-unindexed"))

    def test_compatibility(self):
        tracks = self.tracks
        ogg = tracks / "pulse.ogg"
        ffmpeg(
            self.folder,
            "-protocol_whitelist",
            "file",
            "-i",
            str(tracks / "pulse.wav"),
            "-c:a",
            "libopus",
            str(ogg),
        )
        padded = noise(self.folder, 44100, 44100, "padded.mp3", cbr=True)
        low = noise(self.folder, 11025, 11025, "mpeg25.mp3")
        for file, mode in [
            (tracks / "pulse.wav", "original"),
            (tracks / "pulse.m4a", "original"),
            (ogg, "original"),
            (tracks / "control.mp3", "original-cbr"),
            (padded, "original-cbr"),
            (low, "original-unindexed"),
        ]:
            url = self.desk.load(file)
            body, h = self.read(url=url)
            self.assertEqual(body, file.read_bytes())
            self.assertEqual(h["X-StudyTracker-Audio"], mode)
            self.assertEqual(self.read(206, url, {"Range": "bytes=9-25"})[0], body[9:26])
            self.assertEqual(self.read(url=url, headers={"If-None-Match": h["ETag"]})[0], body)

    def test_unchanged_compressed_samples(self):
        # Independent demux of the synthetic source packets; the MP4 body after mdat
        # must contain exactly those bytes, with no generation loss or Xing packet.
        for file in (
            self.tracks / "seek.mp3",
            self.source,
            noise(self.folder, 32000, 64000, "plain.mp3", xing=False),
            noise(self.folder, 48000, 3173, "short.mp3"),
            *(
                noise(self.folder, rate, rate * 2 + 197, f"low-{rate}-{n}.mp3", channels=n)
                for rate in (16000, 22050, 24000)
                for n in (1, 2)
            ),
        ):
            url = self.desk.load(file)
            body, h = self.read(url=url)
            self.assertEqual(h["X-StudyTracker-Audio"], "indexed-mp4")
            frames = ffmpeg(
                self.folder,
                "-protocol_whitelist",
                "file",
                "-i",
                str(file),
                "-c:a",
                "copy",
                "-map",
                "0:a:0",
                "-f",
                "data",
                "pipe:1",
            )
            self.assertEqual(len(body.split(b"mdat", 1)[1]), len(frames))
            self.assertEqual(body.split(b"mdat", 1)[1], frames)


if __name__ == "__main__":
    unittest.main(verbosity=2)
