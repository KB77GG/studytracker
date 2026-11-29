"""Weekly intensive build, publication allowlist, activation and runner retries."""

import contextlib
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import build_exam_sprint_intensive as build_script
from scripts import install_exam_sprint_launchd as installer
from scripts import publish_exam_sprint_intensive as publisher
from scripts import run_exam_sprint_weekly as runner
from scripts import sync_exam_sprint as sync
from services import exam_sprint_intensive_pipeline as pipeline
from services.exam_sprint_intensive import read_manifest
from services.exam_sprint_intensive_view import (
    available_targets,
    draft_scope,
    page_payload,
    practice_identity,
)
from tests.intensive_fixtures import IntensiveState, synthetic_mp3

ROOT = Path(__file__).resolve().parents[1]


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fx = IntensiveState(Path(self.tmp.name))
        self.addCleanup(self.fx.close)

    def build(self, snapshot=None, **kwargs):
        return pipeline.build_candidate(
            self.fx.root,
            self.fx.state,
            snapshot or self.fx.snapshot(),
            legacy_root=self.fx.legacy_root,
            **kwargs,
        )

    def candidate(self):
        return read_manifest(self.fx.state / "intensive" / "candidate.json")

    def activate(self, manifest_path=None, **kwargs):
        source = manifest_path or self.fx.state / "intensive" / "candidate.json"
        pipeline.prepare_directories(self.fx.state)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        incoming = self.fx.state / "intensive" / "incoming" / f"{digest}.json"
        incoming.write_bytes(source.read_bytes())
        return pipeline.activate_manifest(
            self.fx.root, self.fx.state, incoming, digest, legacy_root=self.fx.legacy_root, **kwargs
        )


class BuildCandidateTests(FixtureCase):
    def test_reused_and_imported_rows_are_both_built_then_reused_without_rewrite(self):
        events = []
        summary = self.build(progress=lambda *args: events.append(args))
        self.assertEqual((summary["targets"], summary["ready"], summary["built"]), (2, 2, 2))
        self.assertEqual([e[2] for e in events], ["built", "built"])
        first = (self.fx.state / "intensive" / "candidate.json").read_bytes()
        again = self.build()
        self.assertEqual(
            (again["reused"], again["built"], again["candidate_changed"]), (2, 0, False)
        )
        self.assertEqual((self.fx.state / "intensive" / "candidate.json").read_bytes(), first)

    def test_only_changed_item_is_rebuilt_and_old_document_is_kept(self):
        self.build()
        old = self.candidate()["items"]["legacy_demo_p1"]["document_sha256"]
        rows = copy.deepcopy(self.fx.legacy_rows)
        rows[1]["en_text"] = "It opens at ten."
        self.fx.write_legacy(rows=rows)
        summary = self.build()
        self.assertEqual((summary["reused"], summary["built"]), (1, 1))
        new = self.candidate()["items"]["legacy_demo_p1"]["document_sha256"]
        self.assertNotEqual(new, old)
        self.assertTrue((self.fx.state / "intensive" / "listening" / f"{old}.json").is_file())

    def test_item_failure_is_isolated_recorded_and_retried_after_fix(self):
        (self.fx.state / "exams" / f"{self.fx.ninefen['source_id']}.json").unlink()
        summary = self.build()
        self.assertEqual(summary["failed"], {self.fx.ninefen["target_id"]: "source_exam_missing"})
        self.assertEqual(summary["ready"], 1)
        self.assertEqual(list(self.candidate()["items"]), ["legacy_demo_p1"])
        state = json.loads((self.fx.state / "intensive" / "build-state.json").read_text())
        self.assertEqual(state["failed"], summary["failed"])
        fetched = []

        def fetch(unit):
            fetched.append(unit)
            return copy.deepcopy(self.fx.exam)

        retry = self.build(fetch=fetch)
        self.assertEqual((retry["failed"], retry["built"], retry["reused"]), ({}, 1, 1))
        self.assertEqual(fetched, [self.fx.ninefen["source_id"]])
        versioned = self.fx.state / "exams" / "versions" / f"{self.fx.digest}.json"
        self.assertTrue(versioned.is_file())

    def test_a_fetched_different_source_version_is_never_used(self):
        (self.fx.state / "exams" / f"{self.fx.ninefen['source_id']}.json").unlink()
        newer = copy.deepcopy(self.fx.exam)
        newer["data"]["title"] = "Newer version"
        summary = self.build(fetch=lambda _unit: newer)
        self.assertEqual(summary["failed"][self.fx.ninefen["target_id"]], "source_exam_missing")

    def test_interrupted_build_resumes_from_saved_immutable_documents(self):
        calls = {"n": 0}
        original = pipeline.save_document

        def crash_after_first(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise KeyboardInterrupt
            return original(*args, **kwargs)

        with patch.object(pipeline, "save_document", side_effect=crash_after_first):
            with self.assertRaises(KeyboardInterrupt):
                self.build()
        self.assertIsNone(self.candidate())
        documents = list((self.fx.state / "intensive" / "listening").glob("*.json"))
        self.assertEqual(len(documents), 1)
        self.assertTrue((self.fx.state / "intensive" / "build-progress.json").is_file())
        summary = self.build()
        self.assertEqual((summary["ready"], summary["reused"], summary["built"]), (2, 1, 1))
        self.assertEqual(len(list((self.fx.state / "intensive" / "listening").glob("*.json"))), 2)
        self.assertFalse((self.fx.state / "intensive" / "build-progress.json").exists())

    def test_dry_run_writes_no_candidate_or_state(self):
        summary = self.build(write=False)
        self.assertEqual(summary["ready"], 2)
        self.assertFalse((self.fx.state / "intensive" / "candidate.json").exists())
        self.assertFalse((self.fx.state / "intensive" / "build-state.json").exists())

    def test_closed_and_unavailable_rows_are_not_targets(self):
        snapshot = self.fx.snapshot()
        rows = snapshot["subjects"]["listening"][0]["items"]
        rows[0]["unavailable_reason"] = "本地题目或音频待补齐"
        rows[1]["source_available"] = False
        self.assertEqual(pipeline.snapshot_targets(snapshot), [])


class ActivationTests(FixtureCase):
    def test_activation_merges_keeps_history_and_rejects_without_losing_old(self):
        self.build()
        first = self.activate()
        self.assertEqual((first["accepted"], first["active_items"], first["rejected"]), (2, 2, {}))
        active = read_manifest(self.fx.state / "intensive" / "current.json")
        old_legacy = active["items"]["legacy_demo_p1"]
        # A corrupted candidate entry for legacy is rejected; the old version stays.
        bad = copy.deepcopy(self.candidate())
        bad["items"]["legacy_demo_p1"]["audio_sha256"] = "b" * 64
        path = Path(self.tmp.name) / "bad.json"
        path.write_text(json.dumps(bad))
        second = self.activate(path)
        self.assertEqual(second["rejected"], {"legacy_demo_p1": "audio_invalid"})
        active = read_manifest(self.fx.state / "intensive" / "current.json")
        self.assertEqual(active["items"]["legacy_demo_p1"], old_legacy)
        self.assertEqual(len(list((self.fx.state / "intensive" / "history").glob("*.json"))), 2)

    def test_dry_run_tampered_fingerprint_and_path_escape_never_activate(self):
        self.build()
        result = self.activate(dry_run=True)
        self.assertFalse(result["activated"])
        self.assertFalse((self.fx.state / "intensive" / "current.json").exists())
        incoming = self.fx.state / "intensive" / "incoming"
        source = self.fx.state / "intensive" / "candidate.json"
        with self.assertRaises(ValueError):
            pipeline.activate_manifest(self.fx.root, self.fx.state, source, "0" * 64)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        (incoming / f"{digest}.json").write_bytes(source.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            pipeline.activate_manifest(
                self.fx.root, self.fx.state, incoming / f"{digest}.json", digest
            )
        self.assertFalse((self.fx.state / "intensive" / "current.json").exists())

    def test_server_with_different_legacy_audio_rejects_only_that_entry(self):
        self.build()
        self.fx.write_legacy(audio=synthetic_mp3(9.0, salt=b"other"))
        result = self.activate()
        self.assertEqual(result["rejected"], {"legacy_demo_p1": "audio_invalid"})
        self.assertEqual(result["active_items"], 1)

    def test_rollback_restores_an_exact_verified_history_version_only(self):
        self.build()
        self.activate()
        first = sorted((self.fx.state / "intensive" / "history").glob("*.json"))[0].name
        before = read_manifest(self.fx.state / "intensive" / "current.json")["items"]
        rows = copy.deepcopy(self.fx.legacy_rows)
        rows[0]["en_text"] = "Welcome back to the museum."
        part = self.fx.write_legacy(rows=rows)
        self.build()
        self.activate()
        changed = read_manifest(self.fx.state / "intensive" / "current.json")["items"]
        self.assertNotEqual(changed["legacy_demo_p1"], before["legacy_demo_p1"])
        # The old legacy version no longer matches the served part: refuse, keep current.
        with self.assertRaises(ValueError):
            pipeline.rollback_manifest(
                self.fx.root, self.fx.state, first, legacy_root=self.fx.legacy_root
            )
        self.assertEqual(
            read_manifest(self.fx.state / "intensive" / "current.json")["items"], changed
        )
        # Restore the original part file: the exact earlier version comes back.
        self.fx.write_legacy(rows=self.fx.legacy_rows)
        self.assertNotEqual(part["content"], self.fx.legacy_rows)
        result = pipeline.rollback_manifest(
            self.fx.root, self.fx.state, first, legacy_root=self.fx.legacy_root
        )
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            read_manifest(self.fx.state / "intensive" / "current.json")["items"], before
        )
        for name in ("../current.json", "missing.json", "x/y.json"):
            with self.subTest(name), self.assertRaises(ValueError):
                pipeline.rollback_manifest(self.fx.root, self.fx.state, name)

    def test_activate_script_reports_only_closed_json(self):
        self.build()
        pipeline.prepare_directories(self.fx.state)
        from scripts import activate_exam_sprint_intensive as activate_script

        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            code = activate_script.main(
                [
                    "--root",
                    str(self.fx.root),
                    "--state-dir",
                    str(self.fx.state),
                    "--manifest",
                    str(self.fx.state / "x.json"),
                    "--expected-sha256",
                    "0" * 64,
                ]
            )
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue(), "")


class ViewTests(FixtureCase):
    def test_page_payload_states_and_list_availability(self):
        target = self.fx.ninefen["target_id"]
        part = (self.fx.state / "content" / "listening" / f"{target}.json").read_bytes()
        self.assertEqual(
            page_payload(self.fx.root, target, part, sprint_target=True)["reason"], "absent"
        )
        self.assertEqual(
            page_payload(self.fx.root, "jijing_x", b"{}", sprint_target=False)["status"],
            "page_content",
        )
        self.build()
        self.activate()
        ready = page_payload(self.fx.root, target, part, sprint_target=True)
        self.assertEqual(ready["status"], "ready")
        self.assertEqual(
            ready["sentences"][0],
            {"text": "Good morning, everyone.", "cn": None, "start": 0.4, "end": 1.6},
        )
        self.assertEqual(len(ready["version"]), 16)
        changed = part.replace(b"Synthetic unit V2", b"Synthetic unit V5")
        stale = page_payload(self.fx.root, target, changed, sprint_target=True)
        self.assertEqual((stale["status"], stale["reason"]), ("unavailable", "target_invalid"))
        self.assertNotIn("sentences", stale)

    def test_available_targets_follow_the_verified_manifest(self):
        with patch(
            "services.exam_sprint_intensive_view._legacy_root", return_value=self.fx.legacy_root
        ):
            self.assertEqual(available_targets(self.fx.root, ["legacy_demo_p1"]), set())
            self.build()
            self.activate()
            self.assertEqual(
                available_targets(self.fx.root, ["legacy_demo_p1", self.fx.ninefen["target_id"]]),
                {"legacy_demo_p1", self.fx.ninefen["target_id"]},
            )
            (self.fx.legacy_root / "audio" / "legacy_demo_p1.mp3").write_bytes(
                synthetic_mp3(4, salt=b"z")
            )
            self.assertEqual(available_targets(self.fx.root, ["legacy_demo_p1"]), set())

    def test_draft_scope_is_opaque_and_identity_specific(self):
        alice = draft_scope(
            "secret", practice_identity(SimpleNamespace(is_authenticated=True, id=7), "", False)
        )
        bob = draft_scope(
            "secret", practice_identity(SimpleNamespace(is_authenticated=False), "张三", False)
        )
        guest = draft_scope(
            "secret", practice_identity(SimpleNamespace(is_authenticated=False), "", False)
        )
        classroom = draft_scope(
            "secret", practice_identity(SimpleNamespace(is_authenticated=False), "", True)
        )
        self.assertEqual(len({alice, bob, guest, classroom}), 4)
        self.assertNotIn("张三", bob)
        self.assertNotEqual(draft_scope("other", "guest"), guest)


class PublishTests(FixtureCase):
    def fake_run(self, outputs):
        calls = []

        def run(command, input=b"", check=True, capture_output=False):
            calls.append((command, input))
            stdout = outputs.pop(0) if capture_output else b""
            return SimpleNamespace(stdout=stdout, returncode=0)

        return calls, run

    def test_allowlist_upload_then_activation_records_server_summary(self):
        self.build()
        digest = hashlib.sha256(
            (self.fx.state / "intensive" / "candidate.json").read_bytes()
        ).hexdigest()
        summary = json.dumps(
            {
                "ok": True,
                "activated": True,
                "accepted": 2,
                "active_items": 2,
                "rejected": {},
                "active_sha256": "c" * 64,
            }
        ).encode()
        calls, run = self.fake_run([summary])
        with patch.object(
            publisher,
            "verify_manifest_locally",
            side_effect=lambda root, state, manifest: pipeline.verify_manifest_locally(
                root, state, manifest, legacy_root=self.fx.legacy_root
            ),
        ):
            report = publisher.publish(
                self.fx.state,
                publisher.ALLOWED_HOST,
                publisher.ALLOWED_REMOTE_ROOT,
                expected_sha256=digest,
                root=self.fx.root,
                runner=run,
            )
        self.assertEqual(report["documents"], 2)
        commands = [c for c, _i in calls]
        self.assertIn("--prepare-directories", commands[0][-1])
        self.assertEqual(commands[1][0], "rsync")
        self.assertIn("--ignore-existing", commands[1])
        names = calls[1][1].decode().strip("\0").split("\0")
        self.assertTrue(all(len(n) == 69 and n.endswith(".json") for n in names))
        self.assertTrue(commands[2][-1].endswith(f"intensive/incoming/{digest}.json"))
        self.assertIn("--expected-sha256", commands[3][-1])
        record = json.loads((self.fx.state / "intensive" / "last-publication.json").read_text())
        self.assertEqual(record["candidate_sha256"], digest)

    def test_changed_pending_candidate_wrong_host_and_unconfirmed_activation_fail(self):
        self.build()
        with self.assertRaises(ValueError):
            publisher.publish(
                self.fx.state,
                publisher.ALLOWED_HOST,
                publisher.ALLOWED_REMOTE_ROOT,
                expected_sha256="0" * 64,
                root=self.fx.root,
            )
        with self.assertRaises(ValueError):
            publisher.publish(self.fx.state, "root@example.com", publisher.ALLOWED_REMOTE_ROOT)
        calls, run = self.fake_run([b'{"ok": true, "activated": false}'])
        with (
            patch.object(
                publisher, "verify_manifest_locally", return_value={"documents": [], "failures": {}}
            ),
            self.assertRaises(ValueError),
        ):
            publisher.publish(
                self.fx.state,
                publisher.ALLOWED_HOST,
                publisher.ALLOWED_REMOTE_ROOT,
                root=self.fx.root,
                runner=run,
            )
        self.assertFalse((self.fx.state / "intensive" / "last-publication.json").exists())

    def test_upload_failure_never_activates(self):
        self.build()

        def run(command, input=b"", check=True, capture_output=False):
            if command[0] == "rsync":
                raise subprocess.CalledProcessError(23, command)
            return SimpleNamespace(stdout=b"", returncode=0)

        with patch.object(
            publisher, "verify_manifest_locally", return_value={"documents": [], "failures": {}}
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                publisher.publish(
                    self.fx.state,
                    publisher.ALLOWED_HOST,
                    publisher.ALLOWED_REMOTE_ROOT,
                    root=self.fx.root,
                    runner=run,
                )
        self.assertFalse((self.fx.state / "intensive" / "last-publication.json").exists())


class DiagnosticTests(unittest.TestCase):
    def line(self, **record):
        return json.dumps({"diagnostic_version": 1, **record}).encode()

    def test_intensive_events_pass_only_their_closed_schema(self):
        good = [
            self.line(
                event="sprint_intensive_progress",
                processed=3,
                action="built",
                target_id="ninefen_1_abcdefabcdef_p2",
            ),
            self.line(
                event="sprint_intensive_built",
                dry_run=False,
                targets=80,
                ready=78,
                reused=60,
                built=18,
                failed=2,
                failure_codes={"source_exam_missing": 2},
                candidate_changed=True,
            ),
            self.line(event="sprint_intensive_failed", stage="sync"),
            self.line(
                event="sprint_intensive_published",
                dry_run=False,
                documents=80,
                accepted=80,
                rejected=0,
                rejected_codes={},
            ),
            self.line(event="sprint_intensive_publish_failed"),
        ]
        for raw in good:
            self.assertIsNotNone(runner._safe_diagnostic(raw), raw)
        bad = [
            self.line(
                event="sprint_intensive_progress", processed=3, action="built", target_id="../x"
            ),
            self.line(
                event="sprint_intensive_built",
                dry_run=False,
                targets=80,
                ready=78,
                reused=60,
                built=18,
                failed=2,
                failure_codes={"token=abc": 2},
                candidate_changed=True,
            ),
            self.line(event="sprint_intensive_failed", stage="boom", detail="secret"),
            self.line(event="sprint_intensive_publish_failed", message="ssh said ..."),
        ]
        for raw in bad:
            self.assertIsNone(runner._safe_diagnostic(raw), raw)

    def test_builder_summary_line_is_accepted_by_the_runner(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            build_script.summary_event(
                {
                    "targets": 2,
                    "ready": 1,
                    "reused": 0,
                    "built": 1,
                    "failed": {"x": "audio_missing"},
                    "candidate_changed": True,
                }
            )
        self.assertIsNotNone(runner._safe_diagnostic(output.getvalue().strip().encode()))


class SyncOrderTests(unittest.TestCase):
    def test_intensive_runs_after_prepare_and_before_snapshot_publication(self):
        order = []
        snapshot = {"subjects": {"listening": []}, "fetched_at": "2026-11-30T06:00:00+08:00"}

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(sync, "fetch_public_hotlist", return_value={}),
            patch.object(sync, "ranked_rows", return_value=[]),
            patch.object(
                sync,
                "prepare_complete_snapshot",
                side_effect=lambda *a, **k: order.append("prepare") or snapshot,
            ),
            patch.object(
                sync,
                "build_intensive",
                side_effect=lambda *a, **k: order.append(("intensive", k["dry_run"])),
            ),
            patch.object(sync, "publish_snapshot", side_effect=lambda *a: order.append("publish")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(sync.main(["--output-dir", tmp]), 0)
        self.assertEqual(order, ["prepare", ("intensive", False), "publish"])

    def test_intensive_failure_never_blocks_ordinary_publication(self):
        snapshot = {"subjects": {}, "fetched_at": "2026-11-30T06:00:00+08:00"}
        errors = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(sync, "fetch_public_hotlist", return_value={}),
            patch.object(sync, "ranked_rows", return_value=[]),
            patch.object(sync, "prepare_complete_snapshot", return_value=snapshot),
            patch.object(sync, "publish_snapshot") as publish,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(errors),
        ):
            self.assertEqual(sync.main(["--output-dir", tmp]), 0)
        publish.assert_called_once()
        record = runner._safe_diagnostic(errors.getvalue().strip().encode())
        self.assertEqual(
            record, {"diagnostic_version": 1, "event": "sprint_intensive_failed", "stage": "sync"}
        )


class RunnerMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.root.chmod(0o700)
        self.state_dir = self.root / "instance" / "exam_sprint"
        (self.state_dir / "intensive").mkdir(parents=True)
        (self.state_dir / "current.json").write_text('{"snapshot": 1}')
        self.config = {
            "schema_version": 1,
            "enabled": True,
            "intensive_enabled": True,
            "python": sys.executable,
            "host": "root@47.110.45.193",
            "remote_root": "/root/apps/studytracker",
        }
        runner.write_private_json(self.root / "weekly-config.json", self.config)
        runner.write_private_json(
            self.root / "weekly-state.json",
            {
                "initialized_after_publish": True,
                "last_success_week": "2026-11-23",
                "attempts": {"2026-11-23": 3},
            },
        )
        self.log = contextlib.redirect_stdout(io.StringIO())
        self.log.__enter__()
        self.addCleanup(self.log.__exit__, None, None, None)
        self.now = datetime.fromisoformat("2026-11-29T10:00:00+08:00")

    def state(self):
        return runner.read_private_json(self.root / "weekly-state.json")

    def fake_build(self, failed=None):
        def stage(command, *_args):
            if "build_exam_sprint_intensive.py" in command[1]:
                (self.state_dir / "intensive" / "candidate.json").write_text(
                    json.dumps({"n": len(failed or {})})
                )
                (self.state_dir / "intensive" / "build-state.json").write_text(
                    json.dumps({"failed": failed or {}})
                )
            return 0

        return stage

    def test_backfill_builds_publishes_and_then_is_idle(self):
        with patch.object(runner, "_stage", side_effect=self.fake_build()) as stage:
            self.assertEqual(runner.run_intensive_maintenance(self.root, now=self.now), 0)
            self.assertEqual(runner.run_intensive_maintenance(self.root, now=self.now), 0)
        scripts = [Path(call.args[0][1]).name for call in stage.call_args_list]
        self.assertEqual(
            scripts, ["build_exam_sprint_intensive.py", "publish_exam_sprint_intensive.py"]
        )
        self.assertIn("--fetch-missing-exams", stage.call_args_list[0].args[0])
        state = self.state()
        self.assertEqual(state["attempts"], {"2026-11-23": 3})
        self.assertEqual(state["last_success_week"], "2026-11-23")
        self.assertIn("last_published_sha256", state["intensive"])
        self.assertNotIn("pending_sha256", state["intensive"])

    def test_failed_items_retry_daily_not_every_tick(self):
        with patch.object(
            runner, "_stage", side_effect=self.fake_build({"x": "audio_missing"})
        ) as stage:
            runner.run_intensive_maintenance(self.root, now=self.now)
            runner.run_intensive_maintenance(self.root, now=self.now)
            self.assertEqual(stage.call_count, 2)
            later = datetime.fromisoformat("2026-11-30T10:30:00+08:00")
            runner.run_intensive_maintenance(self.root, now=later)
            self.assertEqual(stage.call_count, 3)

    def test_publish_failure_is_retried_with_a_daily_cap_and_frozen_sha(self):
        def stage(command, *_args):
            if "build_exam_sprint_intensive.py" in command[1]:
                return self.fake_build()(command)
            return 1

        with patch.object(runner, "_stage", side_effect=stage) as calls:
            for _ in range(runner.INTENSIVE_MAX_PUBLISH_ATTEMPTS + 2):
                runner.run_intensive_maintenance(self.root, now=self.now)
        publishes = [
            c for c in calls.call_args_list if "publish_exam_sprint_intensive.py" in c.args[0][1]
        ]
        self.assertEqual(len(publishes), runner.INTENSIVE_MAX_PUBLISH_ATTEMPTS)
        pending = self.state()["intensive"]["pending_sha256"]
        self.assertTrue(all(c.args[0][-1] == pending for c in publishes))

    def test_disabled_or_pending_week_does_nothing(self):
        runner.write_private_json(
            self.root / "weekly-config.json", {**self.config, "intensive_enabled": False}
        )
        with patch.object(runner, "_stage") as stage:
            runner.run_intensive_maintenance(self.root, now=self.now)
            runner.write_private_json(
                self.root / "weekly-config.json", {**self.config, "enabled": False}
            )
            runner.run_intensive_maintenance(self.root, now=self.now)
            runner.write_private_json(self.root / "weekly-config.json", self.config)
            state = self.state()
            state["pending_publication_week"] = "2026-11-30"
            runner.write_private_json(self.root / "weekly-state.json", state)
            runner.run_intensive_maintenance(self.root, now=self.now)
        stage.assert_not_called()

    def test_sync_freezes_the_intensive_candidate_with_the_snapshot(self):
        (self.root / "scripts").mkdir()
        for name in ("sync_exam_sprint.py", "publish_exam_sprint.py"):
            (self.root / "scripts" / name).write_text("# test only\n")
        session = self.state_dir / "private" / "session.json"
        session.parent.mkdir()
        session.write_text("{}")
        session.chmod(0o600)
        state = self.state()
        state["last_success_week"] = "2026-11-23"
        runner.write_private_json(self.root / "weekly-state.json", state)
        published = []

        def stage(command, *_args):
            if "sync_exam_sprint.py" in command[1]:
                (self.state_dir / "intensive" / "candidate.json").write_text('{"c": 1}')
            else:
                published.append(dict(runner.read_private_json(self.root / "weekly-state.json")))
            return 0

        with (
            patch.object(runner, "system_timezone_is_shanghai", return_value=True),
            patch.object(runner, "_stage", side_effect=stage),
        ):
            runner.run_due(self.root, now=datetime.fromisoformat("2026-11-30T06:01:00+08:00"))
        frozen = published[0]
        self.assertEqual(
            frozen["intensive"]["pending_sha256"], hashlib.sha256(b'{"c": 1}').hexdigest()
        )
        self.assertEqual(
            frozen["intensive"]["built_for_snapshot"], frozen["pending_snapshot_sha256"]
        )

    def test_check_reports_status_without_writes(self):
        before = (self.root / "weekly-state.json").read_bytes()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            runner.intensive_status(self.root)
        self.assertIn('"intensive_status"', output.getvalue())
        self.assertEqual((self.root / "weekly-state.json").read_bytes(), before)


class InstallerTests(unittest.TestCase):
    def test_runtime_code_files_include_the_intensive_pipeline_and_exist(self):
        for relative in (
            "services/exam_sprint_intensive.py",
            "services/exam_sprint_intensive_pipeline.py",
            "scripts/build_exam_sprint_intensive.py",
            "scripts/publish_exam_sprint_intensive.py",
        ):
            self.assertIn(relative, installer.CODE_FILES)
        for relative in installer.CODE_FILES:
            self.assertTrue((ROOT / relative).is_file(), relative)
        source = (ROOT / "scripts" / "install_exam_sprint_launchd.py").read_text()
        self.assertIn('"intensive_enabled": True', source)
        self.assertIn("build_exam_sprint_intensive.py", source)


if __name__ == "__main__":
    unittest.main()


class MockExamIsolationTests(unittest.TestCase):
    """Active mock exams must never receive intensive text, answers or an entry."""

    def test_exam_templates_and_paper_builders_never_reference_intensive_data(self):
        paths = [
            ROOT / "templates" / "listening" / "test_practice.html",
            ROOT / "services" / "exam_sprint_papers.py",
            ROOT / "services" / "exam_sprint_catalog.py",
            ROOT / "services" / "ielts_exam_payload.py",
            *sorted((ROOT / "templates" / "exam").glob("*.html")),
        ]
        for path in paths:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("listening_intensive", text)
                self.assertNotIn("intensiveData", text)
                self.assertNotIn("exam_sprint_intensive", text)

    def test_only_the_practice_page_route_injects_intensive_context(self):
        app_source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertEqual(app_source.count("listening_intensive_context("), 1)
        route = app_source[app_source.index('@app.route("/listening/jijing/<part_id>")') :]
        self.assertLess(route.index("listening_intensive_context("), route.index("@app.get"))
