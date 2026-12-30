"""Fresh synthetic fixtures plus read-only, windowless D5.11 integration checks."""

import io
import json
import os
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import materials as m
import native
import origin
import policy
import signatures
import trust

SAMPLE = [
    ("Root/", stat.S_IFDIR | 0o755, b""),
    ("Root/Empty/", stat.S_IFDIR | 0o755, b""),
    ("Root/tool", stat.S_IFREG | 0o755, b"arm64"),
    ("Root/current", stat.S_IFLNK | 0o755, b"tool"),
    ("LICENSE", stat.S_IFREG | 0o644, b"abc" * 25000),
]
RECORDS = {
    "Root": ["dir", 0o755],
    "Root/Empty": ["dir", 0o755],
    "Root/tool": ["file", 0o755, m.sha(b"arm64")],
    "Root/current": ["link", 0o755, "tool"],
    "LICENSE": ["file", 0o644, m.sha(b"abc" * 25000)],
}
SIZES = {"LICENSE": 75000, "Root/tool": 5}
SECRET = "private-name-3127"
OFFICIAL_ZIP = None
RELEASE_PAIR = (
    bytes.fromhex("ffff0500ffffffffffffff0b00ffffffffffffffffffffff"),
    bytes.fromhex("ffff0900ffffffffffffffffffffff0b00ffffffffffffffffffffff"),
)


def fixture(items=SAMPLE, method=zipfile.ZIP_DEFLATED, extra=b"", streaming=False, pairs=None):
    class Pipe(io.BytesIO):
        def seek(self, *args):
            raise io.UnsupportedOperation

    output = Pipe() if streaming else io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for index, (name, mode, raw) in enumerate(items):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = mode << 16
            central, info.extra = pairs[index] if pairs is not None else (extra, extra)
            archive.writestr(info, raw, compress_type=method)
            info.extra = central  # zipfile writes the central directory on close.
    return output.getvalue()


class Archive(unittest.TestCase):
    def reject(self, raw):
        with self.assertRaises((ValueError, struct.error, zipfile.BadZipFile, zlib.error)):
            origin._compare(raw, RECORDS, SIZES)

    def test_store_deflate_and_empty_directory(self):
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            result = origin._compare(fixture(method=method), RECORDS, SIZES)
            self.assertEqual(result, dict(entries=5, bytesIncludingLinkTargets=75009))

    def test_paired_release_and_infozip_fields(self):
        owner = b"ux\x0b\x00" + bytes.fromhex("0104f50100000414000000")
        infozip = (b"UT\x05\x00\x03" + bytes(4) + owner, b"UT\x09\x00\x03" + bytes(8) + owner)
        for pair in (RELEASE_PAIR, infozip):
            raw = fixture(pairs=[pair] * len(SAMPLE))
            self.assertEqual(origin._compare(raw, RECORDS, SIZES)["entries"], 5)

    def test_release_fields_must_be_exact_and_uniform(self):
        with self.assertRaisesRegex(ValueError, "extra"):
            origin._compare(fixture(), RECORDS, SIZES, require_release=True)
        central, local = RELEASE_PAIR
        for pair in (
            (local, central),
            (central, central),
            (local, local),
            (central, b""),
            (b"", local),
            (central[:-1] + b"\x00", local),
            (central, local[:4] + b"\x00" + local[5:]),
            (central[:9], local[:13]),
            (central[9:] + central[:9], local[13:] + local[:13]),
            (central + b"ux\x00\x00", local),
            (central, local + local[13:]),
        ):
            with self.subTest(pair=pair):
                self.reject(fixture(pairs=[pair] * len(SAMPLE)))
        for index in (0, 2, 4):
            pairs = [RELEASE_PAIR] * len(SAMPLE)
            pairs[index] = (b"", b"")
            self.reject(fixture(pairs=pairs))

    def test_descriptor_and_nonterminal_deflate(self):
        raw = fixture(streaming=True)
        self.assertEqual(origin._compare(raw, RECORDS, SIZES)["entries"], 5)
        self.reject(raw.replace(b"PK\x07\x08", b"PKxx", 1))
        info = zipfile.ZipInfo("payload")
        info.compress_type = zipfile.ZIP_DEFLATED
        info.file_size = 5
        info.CRC = zlib.crc32(b"arm64")
        packed = zlib.compress(b"arm64", wbits=-15)
        for data in (packed + packed, packed[:-1], zlib.compress(b"arm64x", wbits=-15)):
            with self.assertRaises(ValueError):
                origin._payload(data, info, 0, len(data))

    def test_damaged_and_ambiguous_containers(self):
        raw = fixture(method=zipfile.ZIP_STORED)
        for value in (
            raw[:-1],
            raw + b"extra",
            b"extra" + raw,
            b"",
            raw.replace(b"arm64", b"ARM64"),
            raw.replace(b"Root/tool", b"Root/TOOL", 1),
            raw.replace(b"Root/tool", b"Root/\0ool"),
            fixture(extra=b"up\x00\x00"),
            fixture(method=zipfile.ZIP_BZIP2),
        ):
            self.reject(value)
        for field in (6, 18, 22, 26):
            bad = bytearray(raw)
            bad[field] ^= 1
            self.reject(bad)

    def test_missing_duplicate_extra_and_unsafe_names(self):
        self.reject(fixture(SAMPLE[:1] + SAMPLE[2:]))
        self.reject(fixture(SAMPLE + [("extra", stat.S_IFDIR | 0o755, b"")]))
        for key in (
            "Root/current",
            "ROOT/tool",
            "Root/../tool",
            "/Root/tool",
            "Root//tool",
            "Root/./tool",
            "Root\\tool",
            "C:/Root/tool",
            "Root/tool/",
        ):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                self.reject(fixture(SAMPLE[:2] + [(key, *SAMPLE[2][1:])] + SAMPLE[3:]))

    def test_permission_changes_and_wrong_types(self):
        for i, mode in (
            (0, stat.S_IFDIR | 0o777),
            (2, stat.S_IFREG | 0o644),
            (3, stat.S_IFLNK | 0o777),
            (4, stat.S_IFREG | 0o664),
            (4, stat.S_IFREG | 0o4644),
            (2, stat.S_IFIFO | 0o755),
            (3, stat.S_IFREG | 0o755),
        ):
            rows = list(SAMPLE)
            rows[i] = (rows[i][0], mode, rows[i][2])
            self.reject(fixture(rows))

    def test_content_links_and_declared_expansion(self):
        for i, data in (
            (2, b"arm65"),
            (3, b"/tmp"),
            (3, b"../x"),
            (3, b"self"),
            (4, b"x" * 75000),
            (4, b"y" * 75001),
            (0, b"payload"),
        ):
            rows = list(SAMPLE)
            rows[i] = (*rows[i][:2], data)
            self.reject(fixture(rows))
        bad = bytearray(fixture())
        central = bad.index(b"PK\x01\x02")
        struct.pack_into("<I", bad, central + 24, 0x7FFFFFFF)
        self.reject(bad)


class Private(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ["TMPDIR"])
        m.audit.workspace(base)
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=base)))
        self.path = self.temp / (SECRET + ".app")

    def test_no_test_pin_or_repacked_archive(self):
        path = self.temp / m.ZIP_NAME
        path.write_bytes(fixture())
        result = {}
        with (
            patch.object(origin, "_compare", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            origin.inspect(path, RECORDS, SIZES, result)
        self.assertEqual(result["status"], "digest-mismatch")
        self.assertEqual(result["sha256"], m.sha(fixture()))
        self.assertEqual(list(self.temp.iterdir()), [path])
        path.write_bytes(fixture(pairs=[RELEASE_PAIR] * len(SAMPLE)))
        with (
            patch.object(origin, "_compare", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "zip-pin"),
        ):
            origin.inspect(path, RECORDS, SIZES, result)
        self.assertEqual(result["status"], "digest-mismatch")
        for extra in (
            ["--sha256", result["sha256"]],
            ["--approve"],
            ["--report", SECRET],
            ["--inventory", "--inventory"],
            ["--zip", str(path), "--zip", str(path)],
            ["--zip"],
        ):
            code, data = trust.evaluate([str(self.path), *extra])
            self.assertEqual((code, data["step"]), (1, "arguments"))
            self.assertNotIn(SECRET, json.dumps(data))
            self.assertFalse(data["deliverable"])

    def test_bad_zip_paths_and_modes(self):
        path = self.temp / "fake.zip"
        path.write_bytes(b"not-a-zip")
        alias = self.temp / "alias.zip"
        alias.symlink_to(path)
        directory = self.temp / "dir.zip"
        directory.mkdir()
        fifo = self.temp / "pipe.zip"
        os.mkfifo(fifo)
        for item in (alias, directory, fifo, Path("relative.zip"), self.temp / "missing.zip"):
            with self.assertRaises((ValueError, FileNotFoundError)):
                origin.inspect(item, RECORDS, SIZES, {})
        for mode in (0o666, 0o700):
            path.chmod(mode)
            with self.assertRaisesRegex(ValueError, "zip-file"):
                origin.inspect(path, RECORDS, SIZES, {})
        path.chmod(0o600)
        os.link(path, self.temp / "hard")
        with self.assertRaisesRegex(ValueError, "regular"):
            origin.inspect(path, RECORDS, SIZES, {})

    def test_alias_fifo_hardlink_and_permission(self):
        self.path.mkdir()
        alias = self.temp / "alias.app"
        alias.symlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "alias"):
            m.snapshot(alias)
        item = self.path / "entry"
        os.mkfifo(item)
        with self.assertRaisesRegex(ValueError, "regular"):
            m.snapshot(self.path)
        item.unlink()
        item.write_bytes(b"x")
        os.link(item, self.temp / "hard")
        with self.assertRaisesRegex(ValueError, "regular"):
            m.snapshot(self.path)
        item.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "file-mode"):
            m.snapshot(self.path)

    def test_missing_and_forged_candidate(self):
        with patch.object(signatures, "invoke", side_effect=AssertionError):
            code, data = trust.evaluate([str(self.path)])
            self.assertEqual((code, data["step"]), (1, "bundle"))
            self.path.mkdir()
            (self.path / "report.json").write_text('{"deliverable":true,"status":"passed"}')
            code, data = trust.evaluate([str(self.path), "--inventory"])
            self.assertEqual((code, data["status"]), (1, "invalid"))
            self.assertNotIn("inventory", data)
            self.assertNotIn(SECRET, json.dumps(data))
            self.assertFalse(data["deliverable"])

    def test_spoofed_host_and_external_reference(self):
        self.path.mkdir()
        self.path.chmod(0o755)
        label = self.path / "version"
        label.write_bytes(b"45.8.2")
        label.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "tree"):
            m.snapshot(self.path, host=True)
        alias = self.path / "Electron.app"
        alias.symlink_to(self.temp)
        with self.assertRaisesRegex(ValueError, "link"):
            m.snapshot(self.path, host=True)

    def test_changed_input_during_read(self):
        self.path.write_bytes(b"0")
        with (
            self.assertRaisesRegex(ValueError, "changed"),
            m.regular(self.path, self.path.lstat(), 1),
        ):
            self.path.rename(self.temp / "first")
            self.path.write_bytes(b"0")

    def test_restamped_asar_rejected(self):
        dest = self.path / m.archive.ARCHIVE_PATH
        dest.parent.mkdir(parents=True)
        source = m.read(APP / m.archive.ARCHIVE_PATH, m.audit.ASAR_PIN)
        files = m.archive.unpack(source)
        manifest = json.loads(files["manifest.json"])
        old = m.sha(files["manifest.json"])
        files["guide.html"] += b" "
        manifest["files"]["guide.html"] = m.sha(files["guide.html"])
        files["manifest.json"] = m.lab.blob(manifest)
        files["main.cjs"] = files["main.cjs"].replace(
            old.encode(), m.sha(files["manifest.json"]).encode()
        )
        dest.write_bytes(m.archive.pack(files)[0])
        with self.assertRaisesRegex(ValueError, "digest"):
            m.client(self.path)

    def test_cache_fixture_and_links(self):
        self.path.mkdir()
        for name in policy.PROFILE:
            (self.path / name).mkdir()
        file = self.path / "logs" / "x"
        file.write_bytes(b"x")
        self.assertEqual(policy.cache_policy(self.path), 8)
        for item, mode in ((file, 0o644), (file.parent, 0o755), (self.path, 0o755)):
            saved = stat.S_IMODE(item.stat().st_mode)
            item.chmod(mode)
            with self.assertRaises(ValueError):
                policy.cache_policy(self.path)
            item.chmod(saved)
        link = file.parent / "link"
        os.link(file, link)
        with self.assertRaises(ValueError):
            policy.cache_policy(self.path)
        link.unlink()
        link.symlink_to(self.temp)
        with self.assertRaises(ValueError):
            policy.cache_policy(self.path)
        link.unlink()
        (self.path / "logs").rename(self.path / "surprise")
        with self.assertRaises(ValueError):
            policy.cache_policy(self.path)


class Controls(unittest.TestCase):
    def test_classify_redacts_everything(self):
        warning = (
            b"sandbox_extension_issue_file /Users/"
            + SECRET.encode()
            + b"/Sage Path Helper (Renderer).app/Contents/Resources: Operation not permitted"
        )
        self.assertEqual(
            policy.classify(
                [
                    warning,
                    warning.replace(b"Resources", b"Resources2"),
                    SECRET.encode(),
                    warning.replace(b"Operation", b"Other"),
                ]
            ),
            dict(helperResourcesDenied=1, otherSandbox=2, other=1),
        )

    def test_invalid_fuses(self):
        good = native.SENTINEL + b"\x01\x09101100011"
        self.assertFalse(native.fuses(good)["settings"]["OnlyLoadAppFromAsar"])
        for bad in (
            b"missing",
            good + good,
            good[:-1],
            good[:-1] + b"0",
            good.replace(b"\x01", b"\x02"),
        ):
            with self.assertRaises(ValueError):
                native.fuses(bad)

    def test_invalid_load_graph_and_binary(self):
        raw = (m.APP / "Contents/MacOS/Electron").read_bytes()
        self.assertEqual(native.parse(raw)["codeIdentifier"], "Electron")
        for bad in (
            raw[:-2],
            bytes(32),
            raw.replace(b"@rpath/", b"/other/"),
            raw.replace(b"@rpath/", b"@rpath/../"),
        ):
            with self.assertRaises((ValueError, struct.error)):
                native.parse(bad)
        with self.assertRaises(ValueError):
            native.graph(
                {
                    "Contents/MacOS/Example": dict(
                        executable=True, rpaths=["@executable_path/../../.."], loads=[]
                    )
                },
                {},
            )

    def test_inconsistent_tool_responses(self):
        for code, stderr in ((0, b""), (1, b"unknown"), (-9, b""), (2, b"failure")):
            with (
                patch.object(signatures, "invoke", return_value=(code, stderr)),
                self.assertRaises(RuntimeError),
            ):
                signatures.strict(APP, True)
        with (
            patch.object(signatures, "strict", return_value={"strictExit": 0}),
            patch.object(
                signatures,
                "invoke",
                return_value=(0, b"Authority=Developer ID Application: " + SECRET.encode()),
            ),
            self.assertRaises(RuntimeError),
        ):
            signatures.top(APP)

    def test_operational_errors_private_and_blocked(self):
        for failure in (FileNotFoundError(SECRET), subprocess.TimeoutExpired(SECRET, 1)):
            with patch.object(signatures.subprocess, "run", side_effect=failure):
                code, data = trust.evaluate([str(APP), "--inventory"])
            self.assertEqual((code, data["status"], data["step"]), (3, "error", "signatures"))
            self.assertFalse(data["deliverable"])
            self.assertNotIn("inventory", data)
            self.assertNotIn(SECRET, json.dumps(data))
            self.assertNotIn("/Users/", json.dumps(data))


class Integration(unittest.TestCase):
    def cli(self, expected, *args):
        proc = subprocess.run(
            [sys.executable, "-IB", HERE / "trust.py", APP, *args], capture_output=True, timeout=40
        )
        self.assertEqual(proc.returncode, expected)
        self.assertFalse(proc.stderr)
        for token in (
            b"/Users/",
            os.fsencode(APP),
            os.fsencode(os.environ["TMPDIR"]),
            SECRET.encode(),
        ):
            self.assertNotIn(token, proc.stdout)
        data = json.loads(proc.stdout)
        self.assertFalse(data["deliverable"])
        self.assertEqual(len(set(data["blocked"])), 12)
        return data

    def test_real_host_bundle_repeat_and_receipts(self):
        one = self.cli(2)
        two = self.cli(2, "--inventory")
        inventory = two.pop("inventory")
        self.assertEqual(one, two)
        self.assertEqual(one["status"], "blocked")
        self.assertEqual(one["upstream"]["status"], "not-provided")
        self.assertEqual(one["host"]["digest"], m.audit.HOST_PIN)
        self.assertEqual(one["bundle"]["digest"], m.audit.TREE_PIN)
        self.assertEqual(one["asar"]["sha256"], m.audit.ASAR_PIN)
        self.assertEqual(one["identifiers"]["uniqueBundleIdentifiers"], 9)
        self.assertEqual(one["correspondence"]["matched"], dict(file=252, dir=310, link=14))
        self.assertEqual(one["native"]["count"], 14)
        self.assertEqual(len(one["native"]["loadEdges"]), 13)
        for kind in ("host", "bundle"):
            self.assertEqual(one[kind]["strictExit"], 1)
            self.assertEqual(one[kind]["identity"], "adhoc")
            self.assertEqual(one[kind]["strictFailuresIncludingMain"], 9)
        self.assertFalse(one["licenses"]["clearance"])
        self.assertEqual(one["sandbox"]["status"], "unresolved")
        self.assertEqual(
            {k: len(v) for k, v in inventory.items()},
            {"host": 584, "bundle": 588, "notices": 501, "asar": 12},
        )
        for name, item in one["native"]["components"].items():
            self.assertEqual(
                inventory["host"]["Electron.app/" + item["hostPath"]]["sha256"],
                inventory["bundle"][name]["sha256"],
            )

    def test_cli_optional_zip(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as private:
            path = Path(private) / (SECRET + ".zip")
            self.assertEqual(self.cli(1, "--zip", path)["upstream"]["status"], "invalid-input")
            path.write_bytes(fixture())
            result = self.cli(1, "--zip", path, "--inventory")
            self.assertNotIn("inventory", result)
            self.assertEqual(result["upstream"]["status"], "digest-mismatch")
            self.assertFalse(result["upstream"]["treeMatched"])
            self.assertEqual(path.read_bytes(), fixture())

    def test_official_zip_read_only(self):
        if OFFICIAL_ZIP is None:
            self.skipTest("未指定 --zip 原件")
        before = m.stamp(OFFICIAL_ZIP.lstat())
        result = self.cli(2, "--zip", OFFICIAL_ZIP, "--inventory")
        self.assertEqual(m.stamp(OFFICIAL_ZIP.lstat()), before)
        self.assertEqual((result["step"], result["status"]), ("complete", "blocked"))
        self.assertEqual(result["blocked"], list(trust.BLOCKED))
        self.assertEqual(len(result["inventory"]["host"]), 584)
        self.assertEqual(
            result["upstream"],
            dict(
                status="matched",
                expectedSha256=m.ZIP_PIN,
                sha256=m.ZIP_PIN,
                supplied=True,
                digestMatched=True,
                treeMatched=True,
                entries=584,
                bytesIncludingLinkTargets=270664264,
            ),
        )


if __name__ == "__main__":
    os.umask(0o077)
    m.stage.environment()
    m.audit.workspace(Path(os.environ["TMPDIR"]))
    if len(sys.argv) == 4 and sys.argv[2] == "--zip":
        OFFICIAL_ZIP = Path(sys.argv.pop())
        sys.argv.pop()
    if len(sys.argv) != 2:
        sys.exit("用法为 test_trust.py 应用绝对路径 [--zip 原件绝对路径]。")
    APP = Path(sys.argv.pop())
    m.snapshot(APP)
    unittest.main(verbosity=2)
