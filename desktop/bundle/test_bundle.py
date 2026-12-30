"""Only fresh private copies. Never execute a modified application."""

import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle
from bundle import EXECUTABLE, archive, audit, stage


class Bundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(os.umask, os.umask(0o077))
        parent = Path(os.environ["TMPDIR"])
        audit.workspace(parent)
        cls.base = Path(cls.enterClassContext(tempfile.TemporaryDirectory(dir=parent)))
        cls.original = cls.base / "Sage Path.app"
        cls.digest = bundle.build(cls.original)
        cls.source = cls.base / "原始预检"
        stage.build(cls.source)

    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.base)))
        self.app = self.temp / "学习桌 ②（测试）.app"
        self.asar = self.app / archive.ARCHIVE_PATH

    def clone(self):
        shutil.copytree(self.original, self.app, symlinks=True)
        self.assertEqual(audit.verify(self.app), self.digest)

    def reject(self):
        with self.assertRaises((ValueError, OSError)):
            audit.verify(self.app)

    def command(self, *args):
        return [stage.VENV / "bin/python", "-IB", bundle.HERE / "bundle.py", *args]

    def test_rebuild_move_and_copy(self):
        initial = self.temp / "另一个.app"
        self.assertEqual(bundle.build(initial), self.digest)
        initial.rename(self.app)
        self.assertEqual(audit.verify(self.app), self.digest)
        self.assertEqual(audit.records(self.app), audit.records(self.original))
        copied = self.temp / "copy.app"
        subprocess.run(["/usr/bin/ditto", self.app, copied], check=True)
        self.assertEqual(audit.verify(copied), self.digest)

    def test_concurrent_publication(self):
        processes = []
        for _ in range(2):
            processes.append(
                self.enterContext(
                    subprocess.Popen(
                        self.command("build", self.app),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                )
            )
        for process in processes:
            process.communicate(timeout=45)
        self.assertEqual(sorted(p.returncode for p in processes), [0, 1])
        self.assertEqual(audit.verify(self.app), self.digest)
        self.assertEqual(list(self.temp.iterdir()), [self.app])

    def test_target_rejections(self):
        alias = self.temp / "alias"
        alias.symlink_to(self.base)
        dangling = self.temp / "dangling.app"
        dangling.symlink_to(self.app)
        shared = self.temp / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        self.app.mkdir()
        for path in [
            self.app,
            self.original,
            alias / "new.app",
            dangling,
            shared / "new.app",
            self.temp / "a",
            self.app / "nested.app",
            self.temp / "." / "x" / ".." / "new.app",
            Path("bad.app"),
        ]:
            with self.subTest(name=path.name), self.assertRaises(ValueError):
                bundle.build(path)
        self.assertFalse(list(self.app.iterdir()))
        self.assertTrue(dangling.is_symlink())

    def test_failure_cleans_stage(self):
        with (
            patch.object(bundle, "copy_runtime", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            bundle.build(self.app)
        with patch.object(audit, "TREE_PIN", "0" * 64), self.assertRaises(ValueError):
            bundle.build(self.app)
        self.assertFalse(list(self.temp.iterdir()))

    def test_package(self):
        root = self.original
        raw = (root / archive.ARCHIVE_PATH).read_bytes()
        self.assertEqual(stage.sha(raw), audit.ASAR_PIN)
        files = archive.unpack(raw)
        self.assertEqual(
            set(files),
            stage.MODULE_FILES | {"main.cjs", "package.json", "guide.html", "manifest.json"},
        )
        for key in stage.MODULE_FILES:
            self.assertEqual(files[key], (self.source / key).read_bytes())
        for key in files:
            for text in (
                b"approved-origin",
                b"/Users/",
                b"executeJavaScript",
                b"process.env",
                b"sourceMappingURL",
                b"D5.10",
                b"lab-hidden",
            ):
                self.assertNotIn(text, files[key])
        package = json.loads(files["package.json"])
        self.assertTrue(package["private"])
        self.assertEqual(package["main"], "main.cjs")
        self.assertNotIn("scripts", package)
        self.assertEqual(package["clientVersion"], stage.VERSION)
        self.assertEqual(json.loads(files["manifest.json"])["phase"], "D5.11")
        self.assertEqual(
            {p.relative_to(root).as_posix() for p in root.rglob("*.asar")}, {archive.ARCHIVE_PATH}
        )
        info = plistlib.loads((root / "Contents/Info.plist").read_bytes())
        self.assertEqual(
            info["ElectronAsarIntegrity"]["Resources/app.asar"]["hash"], archive.pack(files)[1]
        )
        self.assertEqual(info["CFBundleExecutable"], bundle.NAME)
        self.assertEqual(info["CFBundleIdentifier"], bundle.IDENTIFIER)
        self.assertEqual(info["LSMinimumSystemVersion"], "13.0")
        self.assertEqual(info["CFBundleShortVersionString"], package["version"])
        self.assertNotIn("NSAppTransportSecurity", info)
        self.assertFalse(any(key.endswith("UsageDescription") for key in info))
        self.assertEqual(
            (root / bundle.RESOURCES / info["CFBundleIconFile"]).read_bytes()[:4], b"icns"
        )

    def test_native_links_and_licenses(self):
        entries = audit.records(self.original)
        origin = audit.host()
        links = 0
        for key, value in origin.items():
            kind, mode, *details = value
            if kind == "link":
                links += 1
                self.assertTrue(
                    (self.original / key).resolve(strict=True).is_relative_to(self.original)
                )
                self.assertEqual(entries[key][2:], details)
            if kind == "file" and mode & 0o111:
                self.assertEqual(entries[bundle.branded(key)][2:], details)
        self.assertEqual(links, 14)
        self.assertEqual(audit.native(origin), audit.native(entries))
        for name in audit.NOTICES:
            self.assertEqual(
                (self.original / bundle.RESOURCES / "Licenses" / name).read_bytes(),
                (stage.DIST / name).read_bytes(),
            )

    def test_macos_build_versions_and_dependencies(self):
        # Mach-O 64 on arm64. Read only the load commands from the pinned runtime.
        paths = 0
        for name, (kind, mode, *_) in audit.records(self.original).items():
            if kind != "file" or not mode & 0o111:
                continue
            paths += 1
            versions = []
            with (self.original / name).open("rb") as stream:
                commands = struct.unpack("<8I", stream.read(32))[4]
                for _ in range(commands):
                    cmd, size = struct.unpack("<II", stream.read(8))
                    data = stream.read(size - 8)
                    if cmd == 0x32:  # LC_BUILD_VERSION
                        versions.append(struct.unpack_from("<II", data))
                    # Linked dylibs, weak loads, re-exports and rpaths.
                    if cmd in (0xC, 0x80000018, 0x8000001F, 0x8000001C):
                        offset = struct.unpack_from("<I", data)[0] - 8
                        lib = data[offset:].split(b"\0")[0]
                        self.assertTrue(
                            lib.startswith(
                                (
                                    b"/System/Library/",
                                    b"/usr/lib/",
                                    b"@rpath/",
                                    b"@loader_path/",
                                    b"@executable_path/",
                                )
                            )
                        )
            self.assertEqual(versions, [(1, 13 << 16)])
        self.assertEqual(paths, 14)

    def test_missing_or_replaced(self):
        self.clone()
        for name in (
            EXECUTABLE,
            "Contents/Info.plist",
            bundle.RESOURCES + "SagePath.icns",
            bundle.RESOURCES + "Licenses/LICENSE",
            archive.ARCHIVE_PATH,
        ):
            path = self.app / name
            saved = self.temp / "saved"
            path.rename(saved)
            self.reject()
            saved.rename(path)
        files = archive.unpack(self.asar.read_bytes())
        files["guide.html"] += b" "
        manifest = json.loads(files["manifest.json"])
        manifest["files"]["guide.html"] = stage.sha(files["guide.html"])
        old = stage.sha(files["manifest.json"])
        files["manifest.json"] = stage.lab.blob(manifest)
        files["main.cjs"] = files["main.cjs"].replace(
            old.encode(), stage.sha(files["manifest.json"]).encode()
        )
        self.asar.write_bytes(archive.pack(files)[0])
        self.reject()

    def test_aliases_and_modes(self):
        self.clone()
        link = self.app / "Contents/Frameworks/Mantle.framework/Versions/Current"
        link.unlink()
        link.symlink_to(self.temp)
        self.reject()
        link.unlink()
        link.symlink_to("A")
        second = self.temp / "second"
        os.link(self.asar, second)
        self.reject()
        second.unlink()
        self.assertEqual(audit.verify(self.app), self.digest)
        for path in (self.app, self.asar, self.app / EXECUTABLE, link.parent):
            mode = path.stat().st_mode
            path.chmod(0o755)
            self.reject()
            path.chmod(mode)
        alias = self.temp / "alias.app"
        alias.symlink_to(self.app)
        with self.assertRaises(ValueError):
            audit.verify(alias)

    def test_extra_and_special(self):
        self.clone()
        for key in ["Contents/Resources/app", "Contents/Resources/app.asar.unpacked", ".git"]:
            extra = self.app / key
            extra.mkdir()
            self.reject()
            extra.rmdir()
        fifo = self.app / "pipe"
        os.mkfifo(fifo)
        self.reject()
        fifo.unlink()
        subprocess.run(
            ["/usr/bin/xattr", "-w", "local.studytracker.test", "marker", self.asar], check=True
        )
        self.reject()
        self.assertEqual(
            subprocess.check_output(
                ["/usr/bin/xattr", "-p", "local.studytracker.test", self.asar]
            ).strip(),
            b"marker",
        )

    def test_gate(self):
        self.clone()
        for expected in (2, 1):
            result = subprocess.run(self.command("gate", self.app), capture_output=True, timeout=20)
            self.assertEqual(result.returncode, expected)
            self.assertNotIn(b"/Users/", result.stdout + result.stderr)
            data = json.loads(result.stdout)
            self.assertFalse(data["deliverable"])
            if expected == 2:
                for key in ("host", "bundle"):
                    self.assertEqual(data[key]["identity"], "adhoc")
                    self.assertNotEqual(data[key]["strictExit"], 0)
                self.asar.unlink()
            else:
                self.assertIn("unverified-bundle", data["blocked"])

    def test_no_release_switch_or_false_positive(self):
        with patch.object(
            audit, "signing", return_value={"strictExit": 0, "identity": "developer-id-label"}
        ):
            report = audit.gate(self.original)
            self.assertFalse(report["deliverable"])
            self.assertIn("no-notarization-evidence", report["blocked"])
            self.assertIn("no-approved-service", report["blocked"])
        with patch.object(audit, "signing", side_effect=OSError):
            self.assertIn("unverified-bundle", audit.gate(self.original)["blocked"])
        for args in [("release", self.original), ("gate", self.original, "--approve")]:
            self.assertNotEqual(
                subprocess.run(self.command(*args), capture_output=True).returncode, 0
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
