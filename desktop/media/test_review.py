"""Pure static fixtures, in-memory perturbations and one real end-to-end CLI."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from struct import pack, unpack_from
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "trust")]
import controls
import credits
import ffmpeg
import linkage
import materials as m
import review
import trust

SECRET = "private-fixture-789"


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args = [str(APP), "--zip", str(ZIP)]
        rc, cls.data = trust.evaluate([*cls.args, "--inventory"])
        if rc != 2 or m.sha(review.encode(cls.data).encode()) != review.REFERENCE:
            raise RuntimeError("需要本机已核验的固定材料")
        cls.lib = cls.data["native"]["components"][linkage.LIB]
        cls.raw = m.read(APP / linkage.LIB, cls.lib["sha256"], modes=(0o700,))
        cls.offsets, _ = linkage.commands(cls.raw)
        symbols = linkage.symbols(cls.raw, cls.offsets)
        cls.text = {k: v for k, (section, v) in symbols.items() if section == 1}
        cls.objects = {k: v for k, (section, v) in symbols.items() if section == 9}

    def check_result(self, result, expected):
        code, report = result
        self.assertEqual(
            (code, report["status"]), (expected, {1: "invalid", 2: "blocked", 3: "error"}[expected])
        )
        self.assertIs(report["deliverable"], False)
        self.assertEqual(report["blocked"], list(trust.BLOCKED))
        self.assertEqual(len(set(report["blocked"])), 12)
        self.assertEqual(report["step"] == "complete", expected == 2)
        for key in ("linkage", "controls", "mediaNotices", "trustInventorySha256"):
            self.assertEqual(key in report, expected == 2)
        for leak in ("/Users/", SECRET, "Traceback", str(ZIP), str(APP)):
            self.assertNotIn(leak, review.encode(report))
        return report

    def cli(self, expected, *args, cwd=None):
        p = subprocess.run(
            [sys.executable, "-IB", HERE / "review.py", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=45,
            cwd=cwd,
            env={**os.environ, "PYTHONPATH": SECRET, "TRUST_REPORT": SECRET},
        )
        self.assertEqual(p.stderr, b"")
        self.assertEqual(len(p.stdout.splitlines()), 1)
        return self.check_result((p.returncode, json.loads(p.stdout)), expected)

    def test_real_inputs_and_no_release(self):
        paths = (APP, ZIP, m.DIST, APP / linkage.LIB, APP / m.archive.ARCHIVE_PATH)
        before = [m.stamp(p.lstat()) for p in paths]
        report = self.cli(2, *self.args)
        self.assertEqual(before, [m.stamp(p.lstat()) for p in paths])
        self.assertEqual(report["upstream"]["entries"], 584)
        self.assertEqual(report["upstream"]["status"], "matched")
        self.assertEqual(report["trustInventorySha256"], review.REFERENCE)
        self.assertEqual(report["identifiers"]["bundle"]["version"], "0.5.11")
        for name in ("host", "bundle"):
            self.assertEqual(report[name]["strictFailuresIncludingMain"], 9)
        self.assertFalse(report["mediaNotices"]["clearance"])
        self.assertEqual(len(report["mediaNotices"]["selected"]), 25)
        controls_report = report["controls"]
        self.assertEqual(len(controls_report["helpers"]), 4)
        self.assertFalse(controls_report["sandbox"]["rootCauseVerified"])
        self.assertFalse(controls_report["asar"]["nativeIntegrityEnforced"])
        self.assertFalse(controls_report["asar"]["asarOnly"])
        evidence = report["linkage"]
        self.assertEqual(evidence["checkedPages"], 55752)
        self.assertEqual(evidence["components"][linkage.LIB]["checkedPages"], 558)
        self.assertFalse(evidence["embeddedEntitlements"])
        chain = evidence["chain"]
        self.assertEqual(len(chain["entryRpaths"]), 5)
        self.assertEqual(chain["matchedLibraryTextDefinitions"], 45)
        self.assertIn("_avcodec_find_decoder", chain["matchingUndefinedAndChainedImports"])
        self.assertEqual(chain["directDependencies"], [linkage.SYSTEM])
        media = evidence["ffmpeg"]
        self.assertFalse(media["codecSupportTested"])
        tables = media["staticTables"]
        self.assertIn("_ff_h264_decoder", tables["decoder"]["symbols"])
        self.assertIn("_ff_aac_decoder", tables["decoder"]["symbols"])
        self.assertIn("_ff_vp9_parser", tables["parser"]["symbols"])
        self.assertNotIn("_ff_vp9_decoder", tables["decoder"]["symbols"])
        self.assertEqual([len(tables[k]["symbols"]) for k in ffmpeg.TABLES], [15, 7, 7])
        api = media["apiConstants"]
        self.assertEqual(
            [api[k]["version"] for k in ("avcodec", "avformat", "avutil")],
            ["63.8.101", "63.6.100", "61.6.100"],
        )
        self.assertTrue(all(v["configuration"] == "null-pointer" for v in api.values()))

    def test_strict_arguments(self):
        a, opt, z = self.args
        for args in (
            [],
            [a],
            [a, opt],
            [a, opt, z, opt, z],
            [a, opt, z, "--inventory"],
            [a, "--json", z],
            [a, opt, z, "--allow"],
            [a, opt, "{}"],
            ["relative.app", opt, z],
            [a, opt, z + "/"],
            [a, opt, z + "/../x.zip"],
            [a, opt, "/" + z],
            [a + "/./x.app", opt, z],
            [a, opt, "/x\n.zip"],
            [a, opt, "/x\u202e.zip"],
        ):
            self.check_result(review.evaluate(args), 1)

    def test_wrong_working_directory(self):
        self.cli(3, *self.args, cwd=os.environ["TMPDIR"])

    def test_json_cannot_substitute_for_inputs(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as parent:
            folder = Path(parent)
            app = folder / (SECRET + ".app")
            app.mkdir(mode=0o700)
            fake = folder / (SECRET + ".zip")
            fake.write_text('{"status":"matched","deliverable":true}')
            (app / "trust.json").write_bytes(fake.read_bytes())
            self.cli(1, app, "--zip", ZIP)
            result = self.cli(1, APP, "--zip", fake)
            self.assertEqual(result["upstream"], dict(status="digest-mismatch"))
            alias = folder / "alias.zip"
            alias.symlink_to(fake)
            self.cli(1, APP, "--zip", alias)
            self.cli(1, APP, "--zip", folder / "missing.zip")

    def test_unexpected_auditor_outcomes(self):
        for value in (
            (0, {}),
            (2, self.data | {"deliverable": True}),
            (2, self.data | {"blocked": []}),
            (2, {"status": "blocked"}),
            (3, {"detail": SECRET}),
        ):
            with patch.object(trust, "evaluate", return_value=value):
                self.check_result(review.evaluate(self.args), 3)

    def test_error_and_interruption_redacted(self):
        for error in (RuntimeError(SECRET), PermissionError(SECRET), KeyboardInterrupt()):
            with patch.object(trust, "evaluate", side_effect=error):
                self.check_result(review.evaluate(self.args), 3)

    def test_recheck_discards_partial_observations(self):
        with (
            patch.object(trust, "evaluate", return_value=(2, self.data)),
            patch.object(linkage, "inspect", return_value={}),
            patch.object(m, "snapshot", side_effect=ValueError(SECRET)),
        ):
            result = self.check_result(review.evaluate(self.args), 1)
            self.assertEqual(result["step"], "recheck")

    def test_notice_conditions_and_index(self):
        name = "LICENSES.chromium.html"
        raw = m.read(
            APP / "Contents/Resources/Licenses" / name,
            self.data["licenses"]["copies"][name]["sha256"],
        )
        index = self.data["inventory"]["notices"]
        self.assertEqual(
            credits.selected(raw, index)[2]["conditionalMentionsOnly"],
            {"--enable-gpl": 3, "--enable-version3": 4, "--enable-nonfree": 1},
        )
        with self.assertRaises(ValueError):
            credits.selected(raw.replace(b"--enable-gpl", b"changed"), index)
        with patch.dict(index[107], title="other"), self.assertRaises(ValueError):
            credits.selected(raw, index)
        with patch.dict(credits.FLAGS, {"--enable-gpl": 0}), self.assertRaises(ValueError):
            credits.selected(raw, index)

    def test_helper_resource_and_identity(self):
        for helper in controls.helpers(self.data):
            with (
                patch.dict(helper["bundleInfo"], identifier="other"),
                self.assertRaises(ValueError),
            ):
                controls.helpers(self.data)
            with (
                patch.dict(self.data["inventory"]["bundle"], {helper["resources"] + "/file": {}}),
                self.assertRaises(ValueError),
            ):
                controls.helpers(self.data)

    def test_entry_order_and_duplicates(self):
        entry = m.archive.unpack(m.read(APP / m.archive.ARCHIVE_PATH, m.audit.ASAR_PIN))["main.cjs"]
        for token in (b"app.enableSandbox();", b"scratch();", b"await app.whenReady();"):
            for bad in (entry + token, entry.replace(token, b"") + token):
                with self.assertRaises(ValueError):
                    controls.entry_check(bad)

    def test_library_pages_and_flag_changes(self):
        offset = self.offsets[0x1D]
        start = unpack_from("<I", self.raw, offset)[0]
        for pos in (
            0,
            start - 1,
            start + 24 + 15,
            start + 24 + 51,
            start + 24 + 87,
            len(self.raw) - 1,
        ):
            bad = bytearray(self.raw)
            bad[pos] ^= 1
            with self.assertRaises(ValueError):
                linkage.pages(bad, offset, self.lib)

    def test_load_chain_and_fixup_imports(self):
        for value in (dict(rpaths=["extra"]), dict(installName="other")):
            with patch.dict(self.lib, value), self.assertRaises(ValueError):
                linkage.paths(self.data["native"])
        header = pack("<7I", 0, 0, 28, 32, 1, 1, 0)
        name = b"_avcodec_find_decoder\0"
        self.assertEqual(
            linkage.imports(header + pack("<I", 63) + name, 63), ["_avcodec_find_decoder"]
        )
        self.assertEqual(linkage.imports(header + pack("<I", 62) + name, 63), [])
        with self.assertRaises(ValueError):
            linkage.imports(header + pack("<I", 63 | 256) + name, 63)

    def test_wrong_api_constants(self):
        for suffix in ("version", "configuration", "license"):
            bad = bytearray(self.raw)
            bad[self.text["_avcodec_" + suffix]] ^= 1
            with self.assertRaises(ValueError):
                ffmpeg.functions(bad, self.text, "LGPL version 2.1 or later")

    def test_tables_reject_unknown_or_duplicate_descriptor(self):
        for iterator, delta, count in ffmpeg.TABLES.values():
            address = ffmpeg.target(self.raw, self.text[iterator] + delta, 8)
            for pos in (address, address + count * 8, address + 7):
                bad = bytearray(self.raw)
                bad[pos] ^= 1
                with self.assertRaises(ValueError):
                    ffmpeg.tables(bad, self.text, self.objects)
            bad = bytearray(self.raw)
            bad[address : address + 8] = bad[address + 8 : address + 16]
            with self.assertRaises(ValueError):
                ffmpeg.tables(bad, self.text, self.objects)


if __name__ == "__main__":
    os.umask(0o077)
    m.stage.environment()
    m.audit.workspace(Path(os.environ["TMPDIR"]))
    APP, ZIP = review.inputs(sys.argv[1:])
    unittest.main(argv=[sys.argv[0]], verbosity=2)
