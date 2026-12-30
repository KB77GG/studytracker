"""Exercise real offline gh, then test the policy on in-memory copies of its result."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify


class ProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        artifact, bundle, root, release = map(Path, cls.args)
        cls.artifact = verify.check_binary(artifact, verify.ZIP_SHA)
        cls.bundle = verify.pinned(bundle, verify.BUNDLE_SHA)
        cls.root = verify.pinned(root, verify.ROOT_SHA)
        cls.release = verify.parse(verify.pinned(release, verify.RELEASE_SHA))
        cls.inventory = verify.parse(verify.pinned(verify.INVENTORY, verify.INVENTORY_SHA))
        verify.check_binary(verify.GH, verify.GH_SHA)
        cls.output = verify.invoke(cls.artifact, cls.bundle, cls.root)
        verify.check_verified(cls.output, cls.bundle, cls.release["provenance"])

    def assert_blocked(self, result, verified=False):
        code, report = result
        self.assertEqual(code, 2 if verified else 1)
        self.assertEqual(report["status"], "blocked" if verified else "invalid")
        self.assertIs(report["zipProvenanceVerified"], verified)
        self.assertIs(report["deliverable"], False)
        self.assertEqual(report["blocked"], self.inventory["blocked"])
        self.assertEqual(len(set(report["blocked"])), 12)
        self.assertEqual((report["builderMissing"], report["recipientMissing"]), (5, 8))

    def test_real_zip(self):
        result = verify.main(self.args)
        self.assert_blocked(result, verified=True)
        self.assertEqual((result[1]["artifactsChecked"], result[1]["matchedSubjects"]), (1, 8))

    def test_real_gh_rejects_other_policies(self):
        for key, wrong in (
            ("REPO", "electron/other"),
            ("REF", "refs/tags/v45.8.1"),
            ("COMMIT", "0" * 40),
            ("SIGNER", verify.SIGNER + ".other"),
            ("PREDICATE", "https://slsa.dev/provenance/v0.2"),
        ):
            with self.subTest(key=key), patch.object(verify, key, wrong):
                with self.assertRaises(subprocess.CalledProcessError) as exc:
                    verify.invoke(self.artifact, self.bundle, self.root)
                self.assertEqual(exc.exception.returncode, 1)
                self.assertFalse(exc.exception.stdout)

    def test_missing_swapped_or_untrusted_input(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as tmp:
            fake = Path(tmp) / verify.ZIP_NAME
            with patch.object(verify, "invoke", side_effect=AssertionError("ran before checks")):
                for i in range(4):
                    args = self.args.copy()
                    args[i] = str(fake)
                    self.assert_blocked(verify.main(args))
                fake.write_bytes(self.output)
                for i in range(4):
                    args = self.args.copy()
                    args[i] = str(fake)
                    self.assert_blocked(verify.main(args))
                swapped = self.args.copy()
                swapped[1], swapped[2] = swapped[2], swapped[1]
                self.assert_blocked(verify.main(swapped))
                self.assert_blocked(verify.main(self.args + ["--approve"]))
                self.assert_blocked(verify.main([]))
                with patch.object(verify, "GH", fake):
                    self.assert_blocked(verify.main(self.args))
                with patch.object(verify, "INVENTORY", fake):
                    self.assert_blocked(verify.main(self.args))

    def test_nonzero_even_with_success_json_and_no_verifier(self):
        bad = subprocess.CompletedProcess([], 1, stdout=self.output)
        with patch.object(subprocess, "run", return_value=bad):
            self.assert_blocked(verify.main(self.args))
        for exc in (FileNotFoundError(), subprocess.TimeoutExpired([], 30)):
            with patch.object(subprocess, "run", side_effect=exc):
                self.assert_blocked(verify.main(self.args))

    def test_zero_without_verified_claims(self):
        for data in (self.bundle, b"[]", b"null", b"not JSON"):
            with patch.object(verify, "invoke", return_value=data):
                self.assert_blocked(verify.main(self.args))

    def reject_output(self, data):
        with self.assertRaises((ValueError, KeyError, TypeError)):
            verify.check_verified(data, self.bundle, self.release["provenance"])

    def test_attestation_alone_ambiguity_and_invalid_json(self):
        rows = json.loads(self.output)
        for data in (
            b"",
            b"[]",
            self.bundle,
            json.dumps(rows * 2),
            json.dumps([{"attestation": rows[0]["attestation"]}]),
            self.output.replace(
                b'"verificationResult":', b'"verificationResult":{},"verificationResult":', 1
            ),
        ):
            self.reject_output(data)

    def test_signed_fields_and_log(self):
        for key in verify.certificate():
            with self.subTest(key=key):
                rows = json.loads(self.output)
                rows[0]["verificationResult"]["signature"]["certificate"][key] += ".other"
                self.reject_output(json.dumps(rows))
        for field in ("timestamp", "uri", "type", None):
            rows = json.loads(self.output)
            stamps = rows[0]["verificationResult"]["verifiedTimestamps"]
            if field:
                stamps[0][field] += ".other"
            else:
                stamps.clear()
            self.reject_output(json.dumps(rows))

    def test_statement_and_subjects(self):
        build = ("predicate", "buildDefinition")
        run = ("predicate", "runDetails")
        paths = [
            ("_type",),
            ("predicateType",),
            ("subject",),
            (*build, "buildType"),
            (*build, "externalParameters", "workflow", "path"),
            (*build, "resolvedDependencies", 0, "digest", "gitCommit"),
            (*build, "internalParameters", "github", "repository_id"),
            (*run, "builder", "id"),
            (*run, "metadata", "invocationId"),
        ]
        for i in range(8):
            paths.extend([("subject", i, "name"), ("subject", i, "digest", "sha256")])
        for path in paths:
            with self.subTest(field=path):
                rows = json.loads(self.output)
                obj = rows[0]["verificationResult"]["statement"]
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = "wrong"
                self.reject_output(json.dumps(rows))
        rows = json.loads(self.output)
        subjects = rows[0]["verificationResult"]["statement"]["subject"]
        subjects[1] = subjects[0]
        self.reject_output(json.dumps(rows))

    def test_prior_release_and_empty_receipts(self):
        for name in self.release["provenance"]["subjects"]:
            changed = copy.deepcopy(self.release)
            changed["assets"][name] = "wrong"
            with self.assertRaises(ValueError):
                verify.reconcile(self.inventory, changed)
        for group in ("builderRequests", "recipientDraft"):
            for key in self.inventory[group]:
                changed = copy.deepcopy(self.inventory)
                changed[group][key] = "verified"
                with self.assertRaises(ValueError):
                    verify.reconcile(changed, self.release)


if __name__ == "__main__":
    ProvenanceTests.args = sys.argv[1:]
    unittest.main(argv=sys.argv[:1], verbosity=2)
