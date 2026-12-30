"""D5.9 build and relocation regressions. Only touch our own temporary copies."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_runtime as build
import runtime_inputs as inputs


@contextmanager
def replace_temporarily(path, outside):
    backup = outside / "preserved"
    path.rename(backup)
    try:
        yield backup
    finally:
        path.unlink(missing_ok=True)
        backup.rename(path)


class Portable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old = os.umask(0o077)
        cls.addClassCleanup(os.umask, old)
        base = Path(tempfile.gettempdir()).resolve()
        cls.base = Path(cls.enterClassContext(tempfile.TemporaryDirectory(dir=base)))
        cls.root = cls.base / "移动后的 学习桌"
        original = cls.base / "original"
        cls.digest = build.build(original)
        original.rename(cls.root)
        cls.command = cls.root / inputs.COMMAND
        cls.manifest = json.loads((cls.root / "manifest.json").read_bytes())

    def reject(self):
        result = subprocess.run(
            [self.command, "--check"],
            stdin=subprocess.DEVNULL,
            cwd="/",
            text=True,
            timeout=30,
            capture_output=True,
            env=dict(
                PATH="/usr/bin:/bin",
                PYTHONHOME="/nonexistent",
                PERL5OPT="-Mmissing",
                LC_ALL="en_US.UTF-8",
                LANG="en_US.UTF-8",
            ),
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertRegex(result.stdout, "^LAB_ERROR .*校验失败")
        self.assertNotIn("LAB_START", result.stdout)
        self.assertEqual(result.stderr, "")

    def test_identical_fresh_output(self):
        out = self.base / "复建 路径"
        self.assertEqual(build.build(out), self.digest)
        self.assertEqual((out / inputs.COMMAND).read_bytes(), self.command.read_bytes())
        self.assertFalse((self.base / "original").exists())
        self.assertEqual(
            self.digest, hashlib.sha256((self.root / "manifest.json").read_bytes()).hexdigest()
        )

    def test_new_path_exclusive_even_for_empty_directory_and_link(self):
        empty = self.base / "already"
        empty.mkdir()
        ident = empty.stat()
        link = self.base / "alias"
        link.symlink_to(empty)
        for target in (empty, self.root, link, link / "nested", Path("relative")):
            with self.subTest(target=target.name), self.assertRaises(ValueError):
                build.destination(target)
        source = self.base / "race"
        source.mkdir()
        with self.assertRaises(OSError):
            build.rename_new(source, empty)
        self.assertTrue(os.path.samestat(ident, empty.stat()))
        self.assertFalse(list(empty.iterdir()))
        self.assertTrue(source.exists())

    def test_failed_build_does_not_publish_or_leave_staging(self):
        before = set(self.base.iterdir())
        with (
            patch.object(inputs, "desktop", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            build.build(self.base / "failure")
        self.assertEqual(before, set(self.base.iterdir()))

    def test_reject_critical_corruption_without_loading_it(self):
        for name in (
            "desktop/dist/main/index.js",
            "electron/version",
            "python/bin/python3.12",
            "python/lib/python3.12/site-packages/flask/__init__.py",
            "export/static/js/desktop_desk.js",
            "manifest.json",
        ):
            path = self.root / name
            with self.subTest(name=name), replace_temporarily(path, self.base) as original:
                data = original.read_bytes()
                path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                path.chmod(original.stat().st_mode)
                self.reject()

    def test_missing_executable_and_unauthorized_site_hook(self):
        for name in (
            "electron/Electron.app/Contents/MacOS/Electron",
            "python/bin/python3.12",
            "desktop/lab/guard.py",
            "python/lib/python3.12/os.py",
        ):
            with self.subTest(name=name), replace_temporarily(self.root / name, self.base):
                self.reject()
        hook = self.root / "python/lib/python3.12/site-packages/extra.pth"
        hook.write_text("import sys; sys.exit(9)\n")
        try:
            self.reject()
        finally:
            hook.unlink()

    def test_relative_and_absolute_escapes_including_framework_links(self):
        framework = "electron/Electron.app/Contents/Frameworks/Mantle.framework/Versions/Current"
        for name in ("desktop/lab", "python/bin/python3.12", "manifest.json", framework):
            path = self.root / name
            with self.subTest(name=name), replace_temporarily(path, self.base) as original:
                for target in (original, os.path.relpath(original, path.parent)):
                    path.symlink_to(target)
                    self.reject()
                    path.unlink()

    def test_manifest_and_private_data_boundary(self):
        entries = self.manifest["entries"]
        links = set()
        secret_block = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[a-zA-Z0-9+/=]{40,}")
        for name, row in entries.items():
            path = self.root / name
            if row["type"] == "link":
                links.add(name)
                self.assertTrue(name.startswith("electron/Electron.app/"))
                self.assertTrue(
                    path.resolve(strict=True).is_relative_to(self.root / "electron/Electron.app")
                )
                self.assertFalse(Path(os.readlink(path)).is_absolute())
            if row["type"] != "file":
                continue
            self.assertFalse(
                set(Path(name).parts)
                & {".env", ".git", ".venv", "__pycache__", "node_modules", "instance", "pip"}
            )
            self.assertNotRegex(name, r"[.](?:pyc|key|p12|pfx|db|sqlite\d*|log|pth|wav|mp3)$")
            data = path.read_bytes()
            self.assertFalse(os.fsencode(inputs.HOME) in data, name)
            self.assertFalse(secret_block.search(data), name)
            self.assertFalse(data.startswith(b"SQLite format 3"), name)
        self.assertTrue(links)
        exported = {
            k[7:] for k, row in entries.items() if k.startswith("export/") and row["type"] == "file"
        }
        self.assertEqual(
            exported,
            {line[66:] for line in (inputs.LAB / "export.sha256").read_text().splitlines()},
        )
        self.assertFalse(
            {"config.py", "api/tts.py", "api/azure_tts.py", "templates/base.html"} & exported
        )
        self.assertEqual(self.manifest["packages"], inputs.PURE | inputs.ARM)
        for file in (
            "bodonimoda-OFL.txt",
            "manrope-OFL.txt",
            "lucide/LICENSE",
            "MOTION-LICENSE.md",
            "FRAMER-MOTION-LICENSE.md",
            "electron/LICENSES.chromium.html",
            "python3.12/LICENSE.txt",
        ):
            self.assertTrue(any(name.endswith(file) for name in self.manifest["licenses"]), file)

    def test_moved_real_check_is_read_only_and_local(self):
        before = build.inventory(self.root)
        result = subprocess.run(
            [self.command, "--check"],
            cwd="/",
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
            text=True,
            env={
                "PATH": "/nonexistent",
                "HOME": "/nonexistent",
                "TMPDIR": "/nonexistent",
                "PYTHONPATH": "/nonexistent",
                "PYTHONHOME": "/nonexistent",
                "PERL5OPT": "-Mmissing",
                "NODE_OPTIONS": "--invalid",
                "PYTHONTZPATH": "/nonexistent",
            },
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            [row.split()[0] for row in result.stdout.splitlines()],
            [
                "LAB_START",
                "LAB_BUILD",
                "LAB_SEED",
                "LAB_SERVICE_READY",
                "LAB_CHECK_OK",
                "LAB_STOPPED",
            ],
        )
        self.assertEqual(before, build.inventory(self.root))


if __name__ == "__main__":
    unittest.main(verbosity=2)
