"""Mutate only in-memory copies, including attempts to count D5.15 as evidence."""

import copy
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = json.loads((check.HERE / "inventory.json").read_bytes())
        cls.ref = check.expected()

    def reject(self, *path, value=None):
        obj = copy.deepcopy(self.base)
        parent = obj
        for key in path[:-1]:
            parent = parent[key]
        with self.subTest(path=path, value=value):
            self.assertIn(path[-1], parent if isinstance(parent, dict) else range(len(parent)))
            if value is None:
                del parent[path[-1]]
            else:
                parent[path[-1]] = value
            with self.assertRaises(ValueError):
                check.compare(json.dumps(obj), self.ref)

    def test_frozen(self):
        code, report = check.main([])
        self.assertEqual((code, report["status"], report["deliverable"]), (2, "blocked", False))
        self.assertEqual((report["builderMissing"], report["recipientMissing"]), (5, 8))
        self.assertEqual(len(set(report["blocked"])), 12)
        for group in ("builderRequests", "recipientDraft"):
            self.assertTrue(all(x is None for x in self.base[group].values()))

    def test_target_and_bytes(self):
        self.reject("priorStatic", "host", "electron", value="45.8.1")
        self.reject("priorStatic", "preflight", "architecture", value="x64")
        self.reject("priorStatic", "host", "zipSha256", value="0" * 64)
        self.reject("priorStatic", "nativeSha256", "Electron Framework")
        self.reject("priorStatic", "ffmpeg", "sha256", value=self.base["priorStatic"]["asarSha256"])
        self.reject("priorStatic", "notices", "extraSourceCues", "460")

    def test_branch_and_scope(self):
        ff = ("upstreamOnly", "ffmpeg")
        self.reject(*ff, "revision", value="git-2026-08-25-e5441fe421")
        items = self.base["upstreamOnly"]["ffmpeg"]["patches"]
        self.assertEqual(len(items), 9)
        self.reject(*ff, "patches", value=items[::-1])
        for i in range(9):
            self.reject(*ff, "patches", i)
            self.reject(*ff, "patches", i, "applied", value=True)
        for n in range(398, 410):
            row = ("upstreamOnly", "symphonia", "packages", str(n))
            self.reject(*row)
            self.reject(*row, "version", value="0.6.0")

    def test_false_approval(self):
        for group in ("builderRequests", "recipientDraft"):
            for name in self.base[group]:
                self.reject(group, name)
                self.reject(group, name, value="approved")
        for i in range(12):
            self.reject("blocked", i)
        for value in (True, 0):
            self.reject("deliverable", value=value)
        with self.assertRaises(ValueError):
            check.compare('{"deliverable":true,' + json.dumps(self.base)[1:], self.ref)

    def test_surrogates(self):
        self.reject(
            "builderRequests", "relinkKit", value=self.base["priorStatic"]["ffmpeg"]["sha256"]
        )
        self.reject(
            "builderRequests", "sources", value=self.base["upstreamOnly"]["ffmpeg"]["config"]
        )
        self.reject("recipientDraft", "sourceArchive", value="demo-list.txt")
        self.reject("recipientDraft", "accessTest", value="SIM-A / TRY-07 / PAPER")
        self.reject("recipientDraft", "relinkTest", value="demo-guide.txt")

    def test_wrong_receipt_and_demo_as_real(self):
        original = Path.read_bytes
        for target, data in (
            (Path(os.environ["C"]) / "qa/upstream14.json", b'{"rev":"unverified"}'),
            (check.HERE / "inventory.json", json.dumps({**self.base, "approved": True}).encode()),
            (check.HERE / "inventory.json", b"SIM-A / TRY-07 / PAPER"),
        ):
            with patch.object(
                Path,
                "read_bytes",
                lambda path, f=target, raw=data: raw if path == f else original(path),
            ):
                code, report = check.main([])
                self.assertEqual((code, report["status"]), (1, "invalid"))
                self.assertIs(report["deliverable"], False)
                self.assertEqual(report["blocked"], self.base["blocked"])

    def test_missing_evidence_or_option(self):
        with patch.dict(os.environ):
            del os.environ["C"]
            missing = check.main([])
        for code, report in (missing, check.main(["--approve"])):
            self.assertEqual((code, report["status"]), (1, "invalid"))
            self.assertIs(report["deliverable"], False)
            self.assertEqual(report["blocked"], self.base["blocked"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
