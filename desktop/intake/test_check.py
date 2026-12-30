"""仅在临时目录和内存使用合成数据，人工模式也只投入测试字节。"""

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check
import demo
import isolation as fs
import rules

INVENTORY = json.loads((HERE.parent / "sourcing/inventory.json").read_bytes())
PRIVATE = "INTAKE-TEST-PRIVATE"


class IntakeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.case = self.root / PRIVATE
        demo.write_case("full", str(self.case))
        self.index = self.case / "index.json"
        self.full = json.loads(self.index.read_bytes())
        self.args = ["--synthetic", str(self.case)]

    def blocked(self, result, reason=None):
        code, report = result
        self.assertIs(report["deliverable"], False)
        for key in ("blocked", "builderRequests", "recipientDraft"):
            self.assertEqual(report[key], INVENTORY[key])
        self.assertEqual((report["builderMissing"], report["recipientMissing"]), (5, 8))
        self.assertEqual(len(set(report["blocked"])), 12)
        rendered = json.dumps(report)
        for forbidden in (PRIVATE, str(self.root), "f001.bin", "index.json/"):
            self.assertNotIn(forbidden, rendered)
        if reason:
            self.assertEqual((code, report["status"]), (1, "invalid"))
            if reason != "*":
                self.assertEqual(report["failedAt"], reason)
            self.assertNotIn("groups", report)
            self.assertNotIn("filesChecked", report)
        else:
            self.assertEqual((code, report["status"]), (2, "blocked"))
            self.assertEqual(report["internalRecord"]["target"], rules.TARGET)
            self.assertEqual(report["groups"].keys(), INVENTORY["builderRequests"].keys())
            for key, value in report["independentReview"].items():
                if key != "scope":
                    self.assertIs(value, False)
        return report

    def save(self, doc):
        self.index.write_text(json.dumps(doc), encoding="utf-8")

    def mutate(self, keys, value, reason="*"):
        with self.subTest(keys=keys, value=value):
            changed = copy.deepcopy(self.full)
            obj = changed
            for k in keys[:-1]:
                obj = obj[k]
            obj[keys[-1]] = value
            self.save(changed)
            self.blocked(check.main(self.args), reason)

    def test_readme_template_and_identity(self):
        howto = (HERE / "README.md").read_text()
        template = howto.split("```json\n", 1)[1].split("```", 1)[0]
        folder = self.root / "template"
        folder.mkdir()
        (folder / "index.json").write_text(template)
        report = self.blocked(check.main([str(folder)]))
        self.assertEqual(report["mode"], "manual")
        self.assertEqual(report["filesChecked"], 0)
        self.assertTrue(all(row["state"] == "unanswered" for row in report["groups"].values()))
        history = (
            rules.ROOT / "docs/reviews/student-practice-w6-20261218/d5-17/README.md"
        ).read_text()
        target = rules.TARGET
        for key in ("zipName", "zipSha256", "commit", "platform", "electron"):
            self.assertIn(target[key], history)
        self.assertIn(f"/runs/{target['runId']}/attempts/{target['attempt']}", history)
        self.assertIn(f"/attestations/{target['attestationId']}", history)

    def test_scenarios(self):
        states = {
            "none": ["unanswered"] * 5,
            "partial": ["review", "partial", "partial", "unanswered", "partial"],
            "full": ["review"] * 5,
            "denied": ["review", "stop", "review", "review", "stop"],
            "conflict": ["review", "conflict", "review", "review", "review"],
        }
        errors = {"missing": "missing", "mismatch": "digest", "wrong": "target"}
        for case in demo.SCENARIOS:
            with self.subTest(case=case):
                result = self.blocked(demo.main([case]), errors.get(case))
                self.assertEqual(result["mode"], "synthetic")
                if case in states:
                    groups = result["groups"]
                    self.assertEqual([r["state"] for r in groups.values()], states[case])
                    self.assertTrue(all(r["followUp"] and r["action"] for r in groups.values()))
                if case == "partial":
                    self.assertEqual(len(groups["sources"]["missingInIndex"]), 2)
                    self.assertEqual(groups["sources"]["byteChecks"]["localMatched"], 1)
                    self.assertEqual(groups["buildReceipt"]["byteChecks"]["reportedMatched"], 1)
                if case == "missing":
                    self.assertEqual((result["group"], result["position"]), ("componentMap", 1))

    def test_manual_multiple_fresh_files_and_rewritten_index(self):
        doc, _ = demo.fixtures("none")
        doc["mode"] = "manual"
        row = doc["builderRequests"]["buildReceipt"]
        row.update(answer="offered", transfer="conditional")
        for path in self.case.glob("*.bin"):
            path.unlink()
        for n, roles in enumerate((["issuer"], ["job", "outputs"]), 1):
            data = b"#!/bin/sh\n" + PRIVATE.encode() + bytes(n * 1024 * 1024)
            path = self.case / f"f{n:03}.bin"
            path.write_bytes(data)
            row["files"].append(
                dict(
                    name=path.name,
                    roles=roles,
                    basis="local",
                    bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                )
            )
        self.save(doc)
        args = [str(self.case)]
        before = self.blocked(check.main(args))
        self.assertEqual(before["groups"]["buildReceipt"]["state"], "terms")
        self.assertEqual(before["filesChecked"], 2)
        row.update(transfer="allowed")
        data = b"arbitrary opaque test object"
        path.write_bytes(data)
        row["files"][-1].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        self.save(doc)
        after = self.blocked(check.main(args))
        self.assertEqual(after["groups"]["buildReceipt"]["state"], "review")
        self.assertNotEqual(before["indexSha256"], after["indexSha256"])

    def test_group_outcomes(self):
        for group in rules.ROLES:
            for transfer, state in (
                ("reviewOnly", "stop"),
                ("denied", "stop"),
                ("unknown", "terms"),
                ("conditional", "terms"),
                ("allowed", "review"),
            ):
                with self.subTest(group=group, transfer=transfer):
                    doc = copy.deepcopy(self.full)
                    doc["builderRequests"][group]["transfer"] = transfer
                    self.save(doc)
                    report = self.blocked(check.main(self.args))
                    self.assertEqual(report["groups"][group]["state"], state)
                    if state == "stop":
                        self.assertIn("停止沿用", report["nextStep"])

    def test_target_is_closed_and_typed(self):
        for key, value in rules.TARGET.items():
            self.mutate(("target", key), value + "x", "target")
        self.mutate(("target", "attempt"), True, "target")
        self.mutate(("target", "attempt"), 1, "target")
        self.mutate(("target", "zipName"), "ffmpeg-v45.8.2-darwin-arm64.zip", "target")
        self.mutate(("target", "alias"), PRIVATE, "target")

    def test_no_self_approval_or_implicit_reply(self):
        for key in ("deliverable", "approval", "blocked", "recipientDraft", "independentReview"):
            self.mutate((key,), True, "schema")
        for group in rules.ROLES:
            doc = copy.deepcopy(self.full)
            del doc["builderRequests"][group]
            self.save(doc)
            self.blocked(check.main(self.args), "schema")
            for key, value in (
                ("answer", "none"),
                ("answer", "unavailable"),
                ("transfer", True),
                ("verified", True),
                ("files", {}),
            ):
                self.mutate(("builderRequests", group, key), value, "schema")

    def test_malformed_or_ambiguous_json(self):
        original = self.index.read_bytes()
        for raw in (
            b"\xef\xbb\xbf" + original,
            b"\xff",
            b"[]",
            b"null",
            b"{}{}",
            b"[" * 2000,
            original.decode().encode("utf-16"),
            b" " * (fs.MAX_INDEX + 1),
            b'{"n":' + b"1" * 5000 + b"}",
        ):
            self.index.write_bytes(raw)
            self.blocked(check.main(self.args), "*")
        for key in ("target", "answer", "bytes", "roles", "name", "sources"):
            tag = f'"{key}":'.encode()
            self.index.write_bytes(original.replace(tag, tag + b"null," + tag, 1))
            self.blocked(check.main(self.args), "duplicate")
        for value in (None, True, [], -1, 0, 1.0, float("inf"), float("nan"), fs.MAX_FILE + 1):
            self.mutate(("builderRequests", "sources", "files", 0, "bytes"), value)

    def test_file_contract(self):
        keys = ("builderRequests", "sources", "files", 0)
        for value in (
            "",
            "f001.bin\n",
            "F003.bin",
            "f１２３.bin",
            "/f003.bin",
            "file:///a",
            "../f003.bin",
            "a\\b",
            "https://example.invalid/" + PRIVATE,
            "f002.bin\x00",
            "f002.bin/..",
            "f002.bin:fork",
            [],
            None,
        ):
            self.mutate((*keys, "name"), value, "name")
        for key, value in (
            ("basis", "verified"),
            ("roles", []),
            ("roles", ["issuer"]),
            ("roles", ["locks", "locks"]),
            ("roles", [{}]),
            ("roles", "tree"),
            ("url", PRIVATE),
            ("bytes", "123"),
            ("sha256", "A" * 64),
            ("sha256", "a" * 63),
            ("sha256", None),
        ):
            self.mutate((*keys, key), value)
        for digest in check.SURROGATES:
            self.mutate((*keys, "sha256"), digest, "surrogate")
        for key in ("name", "sha256"):
            self.mutate(
                (*keys, key),
                self.full["builderRequests"]["buildReceipt"]["files"][0][key],
                "duplicate",
            )

    def test_wrong_mode_and_old_or_relabelled_drill(self):
        self.mutate(("builderRequests", "sources", "files", 0, "roles"), ["tree"], "drill")
        self.save(self.full)
        args = [str(self.case)]
        self.blocked(check.main(args), "mode")
        doc, _ = demo.fixtures("none")
        doc["builderRequests"]["buildReceipt"] = copy.deepcopy(
            self.full["builderRequests"]["buildReceipt"]
        )
        for i in range(2, 6):
            (self.case / f"f{i:03}.bin").unlink()
        doc["mode"] = "manual"
        self.save(doc)
        self.blocked(check.main(args), "drill")
        for data in (
            b"SIM-A / TRY-07 / PAPER",
            bytes(1024 * 1024 - 5) + fs.DRILL,
            fs.OLD + b"\nversion=SIM-A\nbuild=TRY-07\narch=PAPER\n",
        ):
            (self.case / "f001.bin").write_bytes(data)
            doc["builderRequests"]["buildReceipt"]["files"][0].update(
                bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
            )
            self.save(doc)
            self.blocked(check.main(args), "drill")
        self.index.write_text(json.dumps(check.base("synthetic")))
        self.blocked(check.main(self.args), "schema")

    def test_no_extra_objects(self):
        extra = self.case / ".hidden"
        extra.write_bytes(PRIVATE.encode())
        self.blocked(check.main(self.args), "extra")
        extra.unlink()
        extra.mkdir()
        self.blocked(check.main(self.args), "file")
        extra.rmdir()
        for name in ("index.json", "f001.bin"):
            path = self.case / name
            data = path.read_bytes()
            path.write_bytes(b"")
            self.blocked(check.main(self.args), "size")
            path.write_bytes(data)

    def test_links_and_fifo_for_index_and_payload(self):
        for name in ("index.json", "f001.bin"):
            file = self.case / name
            other = self.root / name
            file.rename(other)
            file.symlink_to(other)
            self.blocked(check.main(self.args), "file")
            file.unlink()
            os.link(other, file)
            self.blocked(check.main(self.args), "file")
            file.unlink()
            os.mkfifo(file)
            self.blocked(check.main(self.args), "file")
            file.unlink()
            other.rename(file)

    def test_unsafe_roots_and_options(self):
        direct, parent = self.root / "direct", self.root / "parent"
        direct.symlink_to(self.case)
        parent.symlink_to(self.root)
        for bad in (
            str(direct),
            str(parent / PRIVATE),
            ".",
            "..",
            "",
            str(self.case) + "/.",
            str(self.case) + "/../" + PRIVATE,
            "/" + str(self.case),
            "file:///tmp",
            "/",
        ):
            self.blocked(check.main(["--synthetic", bad]), "directory")
        for args in ([], ["--synthetic"], ["--approve"], [*self.args, "extra"]):
            self.blocked(check.main(args), "arguments")
        self.blocked(demo.main(["full", str(parent / "other")]), "generation")
        self.assertFalse((self.root / "other").exists())

    def test_mutations_during_read(self):
        original = fs.verify_bytes

        def replace(*args):
            original(*args)
            self.index.write_bytes(self.index.read_bytes() + b" ")

        with patch.object(fs, "verify_bytes", replace):
            self.blocked(check.main(self.args), "changed")

    def test_frozen_records_and_limits(self):
        for key in rules.PINS:
            with patch.dict(rules.PINS, {key: "0" * 64}):
                self.blocked(check.main(self.args), "baseline")
        with patch.object(fs, "MAX_TOTAL", 1):
            self.blocked(check.main(self.args), "size")
        with patch.object(fs, "MAX_FILES", 1):
            self.blocked(check.main(self.args), "extra")

    def test_cli_repeatable_redacted_no_overwrite(self):
        def cli(script, *args):
            result = subprocess.run(
                [sys.executable, "-IB", str(HERE / script), *args],
                capture_output=True,
                cwd=self.root,
                timeout=10,
            )
            self.assertFalse(result.stderr)
            return result.returncode, json.loads(result.stdout)

        path = str(self.root / "kept")
        report = self.blocked(cli("demo.py", "full", path))
        self.blocked(cli("demo.py", "none", path), "generation")
        self.assertEqual(report, self.blocked(cli("check.py", "--synthetic", path)))
        self.blocked(cli("check.py", "--synthetic", path, PRIVATE), "arguments")
        self.index.write_bytes(b'{"' + PRIVATE.encode() + b'":false}')
        self.blocked(cli("check.py", *self.args), "schema")


if __name__ == "__main__":
    unittest.main(verbosity=2)
