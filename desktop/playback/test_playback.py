"""Static and synthetic checks only. Never launches Electron or a browser."""

import argparse
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures
import run
import sources

SCRATCH = None


def simulated_result():
    sample = dict(
        headless=True,
        chromiumSandbox=True,
        switchesChecked=True,
        executableMapped=True,
        sockets=0,
        muted=True,
    )
    cases = {name: {"ok": True} for name in run.CASES}
    for name in run.CASES[:4]:
        starts = (0, 300, 600) if name.endswith(".mp3") else (0, 3, 6)
        cases[name]["markers"] = [
            dict(start=t, peakHz=f, rms=0.2, ok=True, match=True)
            for t, f in zip(starts, (431, 997, 1723), strict=True)
        ]
    return dict(
        exit=0,
        runtime=dict(
            platform="darwin",
            arch="arm64",
            chromium="149.0.7827.55",
            offline=True,
            playwright="1.62.1",
        ),
        diagnostics={"resourceDenied": False},
        before=sample.copy(),
        after=sample.copy(),
        requests=["index.html", "probe.js", *sources.SCRIPTS, *fixtures.TRACKS, "bad.mp3"],
        cases=cases,
    )


class Playback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.env = cls.enterClassContext(run.temporary(SCRATCH))
        cls.ref = sources.stage(cls.root, cls.env, True)

    def test_original_static_only(self):
        self.assertTrue(self.ref["electronStaticOnly"])
        self.assertEqual(self.ref["host"]["zipMatchedEntries"], 584)
        self.assertEqual(self.ref["host"]["electron"], "45.8.2")
        self.assertFalse((self.root / "dist").exists())
        for name, sha in sources.SCRIPTS.items():
            self.assertEqual(sources.digest(self.root / "page" / name), sha)

    def test_isolated_environment(self):
        self.assertEqual(set(self.env), {"HOME", "TMPDIR", "CFFIXED_USER_HOME", "LANG", "PATH"})
        for name in ("HOME", "TMPDIR", "CFFIXED_USER_HOME"):
            p = Path(self.env[name])
            self.assertTrue(p.is_relative_to(self.root))
            run.private(p)
        with patch.dict(os.environ, {"GALLERY_CHROMIUM": "fake"}):
            with self.assertRaises(ValueError):
                sources.browser_env(self.env.copy())

    def test_architecture(self):
        with patch("platform.machine", return_value="x86_64"), self.assertRaises(ValueError):
            sources.baseline()

    def test_wrong_digest_or_symlink(self):
        file = self.root / "changed"
        file.write_bytes(b"test")
        link = self.root / "link"
        link.symlink_to(file)
        with self.assertRaises(ValueError):
            sources.checked(link, sources.digest(file))
        with self.assertRaises(ValueError):
            sources.checked(file, sources.SCRIPTS["simulation_audio.js"])

    def test_scratch_and_cleanup(self):
        with patch.object(run, "Q", self.root):
            base = self.root / "work"
            base.mkdir()
            child = base / "scratch"
            child.mkdir()
            link = base / "link"
            link.symlink_to(child)
            for bad in (link, self.root, base):
                with self.assertRaises(ValueError), run.temporary(bad):
                    self.fail("unexpected scratch")
            child.chmod(0o755)
            with self.assertRaises(ValueError), run.temporary(child):
                self.fail("public scratch")
            child.chmod(0o700)
            with self.assertRaises(InterruptedError), run.temporary(child):
                raise InterruptedError
            self.assertEqual(list(child.iterdir()), [])
            (child / "occupied").touch()
            with self.assertRaises(ValueError), run.temporary(child):
                self.fail("occupied scratch")
            self.assertTrue((child / "occupied").exists())

    def test_synthetic_fixtures(self):
        page = self.root / "page"
        tracks = fixtures.synthesize(page, self.env)["tracks"]
        self.assertEqual(len(tracks), 6)
        self.assertEqual(tracks["control.mp3"]["frameBytes"], [384])
        self.assertGreater(len(tracks["seek.mp3"]["frameBytes"]), 2)
        for name in ("control.mp3", "seek.mp3"):
            self.assertEqual(tracks[name]["duration"], 603)
            self.assertEqual(tracks[name]["linearHz"], [430, 995, 1725])
        self.assertEqual((page / "bad.mp3").stat().st_size, 12)
        self.assertEqual({p.name for p in page.iterdir()}, set(simulated_result()["requests"]))

    def test_diagnostic_stop_and_redaction(self):
        # A synthetic stderr line only. Never request a protected resource.
        code = """import sys,time
print('test sandbox_extension_issue_file /dummy/private-warning: Operation not permitted',file=sys.stderr)
time.sleep(10)"""
        start = time.monotonic()
        result = run.monitored([sys.executable, "-IB", "-c", code], self.root, self.env)
        self.assertLess(time.monotonic() - start, 4)
        self.assertEqual(result["error"], "resource-denied")
        self.assertEqual(result["diagnostics"]["sandboxWarnings"], 1)
        self.assertNotIn("dummy", json.dumps(result))

    def test_abnormal_host_exit(self):
        result = run.monitored(
            [sys.executable, "-IB", "-c", "raise SystemExit(7)"], self.root, self.env
        )
        self.assertEqual(result["error"], "host-report")
        self.assertEqual(result["exit"], 7)

    def test_wrong_engine_or_version(self):
        for key, value in (
            ("electron", "45.8.2"),
            ("platform", "linux"),
            ("arch", "x64"),
            ("chromium", "other"),
            ("offline", False),
        ):
            result = simulated_result()
            result["runtime"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.verify({}, result, True)

    def test_guard_evidence(self):
        for side in ("before", "after"):
            for key in simulated_result()[side]:
                result = simulated_result()
                result[side][key] = 1 if key == "sockets" else False
                with self.subTest(side=side, key=key), self.assertRaises(ValueError):
                    run.verify({}, result, True)
        result = simulated_result()
        result["diagnostics"]["resourceDenied"] = True
        with self.assertRaises(ValueError):
            run.verify({}, result, True)

    def test_incomplete_results(self):
        for key in ("requests", "cases", "markers"):
            result = simulated_result()
            if key == "requests":
                result[key].append("unlisted")
            elif key == "cases":
                del result[key]["expired"]
            else:
                result["cases"]["seek.mp3"][key].pop()
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.verify({}, result, True)

    def test_wrong_signal_cannot_pass(self):
        result = simulated_result()
        self.assertEqual(run.verify({}, result, True), [])
        row = result["cases"]["seek.mp3"]
        row["markers"][1]["peakHz"] = 234.375
        with self.assertRaises(ValueError):
            run.verify({}, result, True)
        row["ok"] = False
        self.assertEqual(run.verify({}, result, True), ["seek.mp3"])


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--scratch", type=Path)
    SCRATCH = parser.parse_args().scratch
    unittest.main(argv=[sys.argv[0]], verbosity=2)
