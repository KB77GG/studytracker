"""Compare the draft with frozen D5.11–13 text. No imports from the application."""

import ast
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check

DESKTOP = HERE.parent
MANIFEST = HERE / "materials.json"
QA = Path(sys.argv[1]) if __name__ == "__main__" and len(sys.argv) == 2 else None


def literal(source, name):
    for node in ast.parse((DESKTOP / source).read_bytes()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise AssertionError(name)


class Draft(unittest.TestCase):
    def setUp(self):
        raw = MANIFEST.read_bytes()
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(), check.PINS["desktop/compliance/materials.json"]
        )
        self.data = json.loads(raw)
        self.observed = self.data["observed"]
        self.leads = self.data["upstreamLeads"]
        self.blocked = list(literal("trust/trust.py", "BLOCKED"))

    def outcome(self, result, expected):
        code, report = result
        self.assertEqual(code, expected)
        self.assertIs(report["deliverable"], False)
        self.assertEqual(report["blocked"], self.blocked)
        self.assertEqual(report["status"], {1: "invalid", 2: "blocked", 3: "error"}[expected])
        self.assertEqual(report["step"] == "complete", expected == 2)
        self.assertNotIn("private-test", json.dumps(report))

    def test_cli(self):
        for args, code in (([], 2), (["--approve", "private-test"], 1)):
            p = subprocess.run(
                [sys.executable, "-IB", HERE / "check.py", *args],
                cwd=HERE,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(p.stderr, b"")
            self.assertEqual(len(p.stdout.splitlines()), 1)
            self.outcome((p.returncode, json.loads(p.stdout)), code)

    def test_restrictions_and_gaps(self):
        d = self.data
        self.assertIs(d["deliverable"], False)
        self.assertEqual(d["status"], "blocked")
        self.assertEqual(len(set(self.blocked)), 12)
        self.assertEqual([b["id"] for b in d["blockers"]], self.blocked)
        for row in d["blockers"]:
            self.assertIn(row["stage"], ("builder", "professional", "authorized-test"))
            self.assertTrue(all(row[k].strip() for k in ("owner", "gap", "acceptance")))
            self.assertIsNone(row["evidence"])
        for request in d["builderRequests"].values():
            self.assertTrue(request["need"].strip())
            self.assertIsNone(request["evidence"])
        for key, value in d["recipientDraft"].items():
            if key != "document":
                self.assertIsNone(value)
        self.assertEqual(d["recipientDraft"]["document"], "NOTICE.zh-CN.md")
        self.assertIn("不可发布", (HERE / "NOTICE.zh-CN.md").read_text())

    def test_local_baseline(self):
        o = self.observed
        for field, name in (
            (o["application"]["treeSha256"], "TREE_PIN"),
            (o["asar"]["sha256"], "ASAR_PIN"),
            (o["host"]["zipSha256"], "ZIP_DECLARED"),
        ):
            self.assertEqual(field, literal("bundle/audit.py", name))
        self.assertEqual(o["application"]["version"], literal("bundle/archive.py", "APP_VERSION"))
        self.assertEqual(
            o["host"]["lockSha256"],
            hashlib.sha256((DESKTOP / "package-lock.json").read_bytes()).hexdigest(),
        )
        name = "docs/reviews/student-practice-w6-20261218/d5-13/README.md"
        self.assertEqual(name, self.data["basis"]["report"])
        report = (check.ROOT / name).read_text()
        for value in (
            o["ffmpeg"]["sha256"],
            self.leads["ffmpeg"]["revision"],
            self.data["basis"]["receiptsSha256"]["verified.json"],
        ):
            self.assertIn(value, report)

    def test_fuses_and_sources(self):
        rows = self.data["fuses"]
        self.assertEqual(tuple(r["name"] for r in rows), literal("trust/native.py", "FUSES"))
        self.assertEqual("".join(str(int(r["current"])) for r in rows), "101100011")
        self.assertEqual(
            [r["candidate"] for r in rows],
            [False, None, False, False, True, True, None, False, None],
        )
        for row in rows:
            self.assertTrue(row["regression"].strip())
            self.assertIn(row["name"], (HERE / "HARDENING.md").read_text())
        patches = self.leads["ffmpeg"]["patches"]
        self.assertEqual(len({p["file"] for p in patches}), len(patches))
        self.assertEqual(len(patches), 9)
        self.assertTrue(all(p["applied"] is p["sha256"] is None for p in patches))
        packages = self.leads["symphonia"]["packages"]
        self.assertEqual([p["notice"] for p in packages], list(range(398, 410)))
        self.assertEqual(len({p["name"] for p in packages}), 12)
        self.assertTrue(
            all(
                p["version"] == "0.6.1" and p["coveredFiles"] is p["changes"] is None
                for p in packages
            )
        )

    def test_changes_and_self_approval_fail(self):
        raw = MANIFEST.read_bytes()
        read = Path.read_bytes
        for old, new in (
            (b'"deliverable": false', b'"deliverable": true'),
            (b'"status": "blocked"', b'"status": "blocked","status": "approved"'),
            (b'"evidence": null', b'"evidence": "approved"'),
            (b"0.5.11", b"0.5.12"),
            (b"0.6.1", b"0.6.2"),
            (b"101100011", b"101111011"),
            (b"link_with_loader_path.patch", b"other.patch"),
            (b'"applied": null', b'"applied": true'),
            (self.blocked[-1].encode(), self.blocked[0].encode()),
        ):
            self.assertIn(old, raw)
            with patch.object(
                Path,
                "read_bytes",
                lambda path, value=raw.replace(old, new, 1): (
                    value if path == MANIFEST else read(path)
                ),
            ):
                self.outcome(check.evaluate([]), 1)

    def test_removed_rows_fail(self):
        read = Path.read_bytes
        for rows in (
            self.data["blockers"],
            self.data["fuses"],
            self.leads["symphonia"]["packages"],
            self.leads["ffmpeg"]["patches"],
        ):
            item = rows.pop()
            raw = (json.dumps(self.data, ensure_ascii=False, indent=2) + "\n").encode()
            rows.append(item)
            with patch.object(
                Path,
                "read_bytes",
                lambda path, value=raw: value if path == MANIFEST else read(path),
            ):
                self.outcome(check.evaluate([]), 1)

    def test_missing_and_incomplete(self):
        regular = Path.is_file
        for missing in (MANIFEST, *HERE.glob("*.md")):
            with patch.object(
                Path, "is_file", lambda path, skip=missing: path != skip and regular(path)
            ):
                self.outcome(check.evaluate([]), 1)
        for exc in (PermissionError("private-test"), KeyboardInterrupt()):
            with patch.object(Path, "read_bytes", side_effect=exc):
                self.outcome(check.evaluate([]), 3)

    @unittest.skipUnless(QA, "需要另指定 D5.13 既有留证目录")
    def test_d513_receipts(self):
        def receipt(name):
            raw = (QA / name).read_bytes()
            self.assertEqual(
                hashlib.sha256(raw).hexdigest(), self.data["basis"]["receiptsSha256"][name]
            )
            return json.loads(raw)

        v = receipt("verified.json")
        w = receipt("web-index.json")
        refs = receipt("public-references.json")
        self.outcome((2, v), 2)
        self.assertEqual(self.data["basis"]["trustInventorySha256"], v["trustInventorySha256"])
        o = self.observed
        app = o["application"]
        for key, value in v["identifiers"]["bundle"].items():
            self.assertEqual(app[key], value)
        self.assertEqual(app["treeSha256"], v["bundle"]["digest"])
        for k in ("electron", "abiDeclaration", "npmLicense", "lockSha256", "zipName"):
            self.assertEqual(o["host"][k], v["host"]["declarations"][k])
        self.assertEqual(o["host"]["treeWithModesSha256"], v["host"]["modeAwareDigest"])
        self.assertEqual(o["host"]["zipSha256"], v["upstream"]["sha256"])
        self.assertEqual(o["host"]["zipMatchedEntries"], v["upstream"]["entries"])
        ctrl = v["controls"]
        self.assertEqual(
            o["asar"], dict(ctrl["asar"], entry="main.cjs", entrySha256=ctrl["entry"]["sha256"])
        )
        self.assertEqual(o["runtime"]["bits"], ctrl["fuses"]["bits"])
        self.assertEqual(
            {r["name"]: r["current"] for r in self.data["fuses"]}, ctrl["fuses"]["settings"]
        )
        link = v["linkage"]
        plan = (HERE / "HARDENING.md").read_text()
        self.assertEqual(o["runtime"]["nativeFiles"], len(link["components"]))
        for path in link["components"]:
            self.assertIn(Path(path).name, plan)
        self.assertEqual(o["runtime"]["helperWarning"], ctrl["sandbox"]["status"])
        self.assertIs(
            o["runtime"]["cacheLifecycleVerified"], ctrl["sandbox"]["cacheLifecycleVerified"]
        )
        self.assertEqual(o["sections"], v["mediaNotices"]["total"])
        for key in ("embeddedEntitlements", "hardenedRuntime", "libraryValidationEnforcedVerified"):
            self.assertIs(o["runtime"][key], link[key])
        for key in ("host", "bundle"):
            self.assertEqual(
                o["runtime"][key + "StrictFailures"], v[key]["strictFailuresIncludingMain"]
            )
        self.assertEqual(o["copies"], v["mediaNotices"]["copies"])
        selected = {str(r["ordinal"]): r for r in v["mediaNotices"]["selected"]}
        ff = o["ffmpeg"]
        self.assertEqual(ff["preHtmlSha256"], selected.pop(str(ff["notice"]))["preHtmlSha256"])
        self.assertEqual(ff["apiConstants"], link["ffmpeg"]["apiConstants"])
        self.assertEqual(ff["versionMarker"], link["ffmpeg"]["versionInfoConstant"])
        self.assertEqual(ff["path"], link["chain"]["resolved"])
        self.assertEqual(ff["sha256"], link["chain"]["sha256"])
        self.assertEqual(ff["matchedImports"], link["chain"]["matchedLibraryTextDefinitions"])
        self.assertEqual(
            ff["decoderTable"],
            [
                s.lower()
                for s in refs["ff/chromium/config/Chrome/mac/arm64/config_components.h"]["decoders"]
            ],
        )
        source = self.leads["ffmpeg"]
        self.assertEqual([r["file"] for r in source["patches"]], w["patches"])
        for k in ("patchList", "ffmpeg_branding", "proprietary_codecs"):
            self.assertEqual(source[k], w[k])
        for name, key in (
            ("ff/CREDITS.chromium", "credits"),
            ("ff/chromium/config/Chrome/mac/arm64/config.h", "config"),
        ):
            self.assertEqual(source[key], refs[name]["url"])
            self.assertEqual(source[key + "Sha256"], refs[name]["sha256"])
        sym = self.leads["symphonia"]
        self.assertEqual(sym["lockFile"], w["lockFile"])
        self.assertEqual(
            [[r["name"], r["version"], r["lockLine"]] for r in sym["packages"]], w["packages"]
        )
        for r in sym["packages"]:
            self.assertEqual(r["name"], selected.pop(str(r["notice"]))["title"])
        self.assertEqual(o["otherMediaNotices"], {k: r["title"] for k, r in selected.items()})


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("usage: test_check.py [D5.13-QA]")
    unittest.main(argv=sys.argv[:1], verbosity=2)
