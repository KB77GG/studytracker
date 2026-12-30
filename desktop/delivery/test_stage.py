"""Rebuild and tamper with our own temporary copies only. No browser or service."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(os.umask, os.umask(0o077))
        parent = Path(tempfile.gettempdir()).resolve()
        cls.base = Path(cls.enterClassContext(tempfile.TemporaryDirectory(dir=parent)))
        cls.original = cls.base / "原始目录"
        cls.digest = stage.build(cls.original)

    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.base)))
        self.root = self.temp / "检查（副本） Mac"
        shutil.copytree(self.original, self.root)
        self.guide = self.root / "先读我.html"

    def reject(self):
        with self.assertRaises((ValueError, OSError)):
            stage.verify(self.root)

    def launch(self, action, *args):
        return subprocess.run(
            [stage.VENV / "bin/python", "-IB", stage.HERE / "stage.py", action, self.root, *args],
            env=dict(PATH="/usr/bin:/bin", TMPDIR=str(self.temp), HOME=str(self.temp)),
            capture_output=True,
            cwd=stage.PROJECT,
            timeout=30,
        )

    def test_reproducible_and_relocated(self):
        new = self.temp / "new"
        self.assertEqual(stage.build(new), self.digest)
        moved = self.temp / "本机 （移动）"
        new.rename(moved)
        self.assertEqual(stage.verify(moved), self.digest)
        for path in self.original.rglob("*"):
            if path.is_file():
                self.assertEqual(
                    path.read_bytes(), (moved / path.relative_to(self.original)).read_bytes()
                )

    def test_only_client_files(self):
        files = {p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()}
        modules = "exam exam-journal offline policy preload secure session window".split()
        expected = {"main.cjs", "package.json", "manifest.json", "先读我.html"}
        self.assertEqual(files, expected | {f"dist/main/{name}.js" for name in modules})
        package = json.loads((self.root / "package.json").read_bytes())
        self.assertEqual(set(package), {"name", "version", "private", "main"})
        self.assertEqual(package["main"], "main.cjs")
        for name in files:
            body = (self.root / name).read_bytes()
            for token in (
                b"approved-origin",
                b"lab-hidden",
                b"process.env",
                b"/Users/",
                b"sourceMappingURL",
                b"executeJavaScript",
            ):
                self.assertNotIn(token, body)

    def test_bad_destination(self):
        alias = self.temp / "alias"
        alias.symlink_to(self.root)
        shared = self.temp / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        empty = self.temp / "empty"
        empty.mkdir()
        for dest in (
            alias,
            alias / "new",
            shared / "new",
            empty,
            self.root,
            self.temp / "test.app",
            Path("relative"),
        ):
            with self.subTest(name=dest.name), self.assertRaises(ValueError):
                stage.build(dest)
        self.assertEqual(stage.verify(self.root), self.digest)
        self.assertEqual(list(empty.iterdir()), [])

    def test_exclusive_rename_and_cleanup(self):
        other = self.temp / "other"
        other.mkdir()
        with self.assertRaises(OSError):
            stage.lab.rename_new(other, self.root)
        self.assertTrue(other.exists())
        self.assertEqual(stage.verify(self.root), self.digest)
        before = set(self.temp.iterdir())
        with (
            patch.object(stage, "assemble", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            stage.build(self.temp / "interrupted")
        self.assertEqual(set(self.temp.iterdir()), before)

    def test_pin_drift_fails_before_publication(self):
        target = self.temp / "drift"
        with patch.object(stage, "SOURCE_PIN", "0" * 64), self.assertRaises(ValueError):
            stage.build(target)
        self.assertFalse(target.exists())
        with patch.object(stage, "PIN", "0" * 64), self.assertRaises(ValueError):
            stage.build(target)
        self.assertEqual(set(self.temp.iterdir()), {self.root})

    def test_all_files_checked_including_entry_and_manifest(self):
        for path in self.root.rglob("*"):
            if path.is_file():
                with self.subTest(name=path.name):
                    data = path.read_bytes()
                    path.write_bytes(data + b" ")
                    self.reject()
                    path.write_bytes(data)
        self.assertEqual(stage.verify(self.root), self.digest)

    def test_removal_and_resealed_manifest(self):
        self.guide.unlink()
        self.reject()
        self.guide.write_text("changed")
        current = stage.stamped(stage.PIN)
        forged = stage.manifest(self.root, current)
        (self.root / "manifest.json").write_bytes(forged)
        entry = self.root / "main.cjs"
        entry.write_bytes(entry.read_bytes().replace(current, stage.stamped(stage.sha(forged))))
        self.reject()

    def test_no_hidden_extras_or_empty_directories(self):
        for rel in (".DS_Store", "approved-origin", "dist/main/index.js", ".env", "dist/extra.map"):
            path = self.root / rel
            path.write_bytes(b"extra")
            with self.subTest(name=rel):
                self.reject()
            path.unlink()
        (self.root / "node_modules").mkdir()
        self.reject()

    def test_symlink_hardlink_and_fifo(self):
        other = self.temp / "saved"
        self.guide.rename(other)
        self.guide.symlink_to(other)
        self.reject()
        self.guide.unlink()
        os.link(other, self.guide)
        self.reject()
        self.guide.unlink()
        os.mkfifo(self.guide)
        self.reject()
        self.assertEqual(other.read_bytes(), (self.original / self.guide.name).read_bytes())

    def test_directory_link_and_root_alias(self):
        outside = self.temp / "saved"
        folder = self.root / "dist"
        folder.rename(outside)
        folder.symlink_to(outside)
        self.reject()
        alias = self.temp / "alias"
        alias.symlink_to(self.original)
        with self.assertRaises(ValueError):
            stage.verify(alias)

    def test_permissions(self):
        for path, mode in (
            (self.root, 0o755),
            (self.root / "dist", 0o777),
            (self.guide, 0o644),
            (self.guide, 0o700),
        ):
            old = path.stat().st_mode
            path.chmod(mode)
            with self.subTest(mode=mode):
                self.reject()
            path.chmod(old)

    def test_unexpected_metadata_and_quarantine_never_cleared(self):
        for label in (b"com.apple.quarantine", b"com.apple.ResourceFork"):
            with patch.object(
                stage.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, stdout=label),
            ) as run:
                self.reject()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0], ["/usr/bin/xattr", "-r", self.root])

    def test_gate_always_blocked_with_real_host(self):
        result = self.launch("gate")
        self.assertEqual(result.returncode, 2)
        report = json.loads(result.stdout)
        self.assertFalse(report["deliverable"])
        self.assertEqual(report["stage"], "verified")
        self.assertEqual(report["hostIdentity"], "adhoc")
        self.assertNotEqual(report["strictExit"], 0)
        self.assertIn("host-strict-signature-failed", report["blocked"])
        self.assertNotIn(b"/Users/", result.stdout + result.stderr)

    def test_unsigned_stage_stays_blocked_even_with_hypothetical_host(self):
        with patch.object(
            stage, "signing", return_value=dict(strictExit=0, hostIdentity="developer-id-label")
        ):
            report = stage.gate(self.root)
        self.assertFalse(report["deliverable"])
        self.assertEqual(len(report["blocked"]), 6)
        self.assertIn("no-second-mac-acceptance", report["blocked"])
        self.assertIn("no-approved-service", report["blocked"])
        self.assertIn("redistribution-review-pending", report["blocked"])
        self.assertIn("no-notarization-evidence", report["blocked"])

    def test_unknown_host_and_invalid_manifest(self):
        with patch.object(stage, "host", side_effect=OSError):
            self.assertIn("unverified-host", stage.gate(self.root)["blocked"])
        self.guide.write_bytes(b"not the trusted guide")
        result = self.launch("gate")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid-stage", json.loads(result.stdout)["blocked"])
        self.assertEqual(self.launch("verify").returncode, 1)
        self.assertNotIn(str(self.root).encode(), result.stdout + result.stderr)

    def test_no_release_override(self):
        self.assertEqual(self.launch("verify").returncode, 0)
        self.assertNotEqual(self.launch("gate", "--approve").returncode, 0)
        self.assertNotEqual(self.launch("release").returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
