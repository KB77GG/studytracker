#!/usr/bin/env python3
"""Weekly intensive drill on real data with separate "Mac" and "server" trees.

The publisher's real command list is executed by an in-process emulator: rsync
steps copy exactly the allowlisted files (never overwriting), ssh steps run the
real activation script against the server tree. No network, no production.

  .venv/bin/python -B docs/reviews/exam-sprint-intensive-20261129/drill_weekly_intensive.py \
      --fixture-state <mirrored state> --exam-source <dir of public exam JSON> --work <empty dir> \
      --output drill.json
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import io
import json
import shlex
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from scripts import activate_exam_sprint_intensive as activate_script  # noqa: E402
from scripts import publish_exam_sprint_intensive as publisher  # noqa: E402
from services.exam_sprint_intensive import read_manifest  # noqa: E402
from services.exam_sprint_intensive_pipeline import build_candidate  # noqa: E402

REMOTE = publisher.ALLOWED_REMOTE_ROOT


def tree_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(
            str(path.relative_to(folder)).encode() + hashlib.sha256(path.read_bytes()).digest()
        )
    return digest.hexdigest()


class ServerEmulator:
    def __init__(self, server_root: Path, *, fail_upload=False):
        self.server = server_root
        self.fail_upload = fail_upload
        self.uploaded = []

    def remote(self, value: str) -> Path:
        host, _, path = value.partition(":")
        assert host == publisher.ALLOWED_HOST and path.startswith(REMOTE)
        return Path(str(self.server) + path[len(REMOTE) :])

    def activate(self, argv):
        argv = [a.replace(REMOTE, str(self.server)) for a in argv[2:]]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            code = activate_script.main(argv)
        if code:
            raise RuntimeError("activation failed")
        return output.getvalue().encode()

    def __call__(self, command, input=b"", check=True, capture_output=False):
        if command[0] == "ssh":
            return SimpleNamespace(stdout=self.activate(shlex.split(command[-1])), returncode=0)
        if self.fail_upload:
            raise RuntimeError("rsync: connection unexpectedly closed")
        destination = self.remote(command[-1])
        if "--files-from=-" in command:
            source = Path(command[-2])
            for name in filter(None, input.decode().split("\0")):
                target = destination / name
                if not target.exists():
                    shutil.copyfile(source / name, target)
                    self.uploaded.append(name)
        else:
            if not destination.exists():
                shutil.copyfile(command[-2], destination)
        return SimpleNamespace(stdout=b"", returncode=0)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture-state", type=Path, required=True)
    parser.add_argument("--exam-source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    work = args.work
    local = work / "mac" / "instance" / "exam_sprint"
    server = work / "server"
    legacy = ROOT / "static" / "listening_jijing"
    for name in ("assets", "content", "exams"):
        shutil.copytree(args.fixture_state / name, local / name)
    shutil.copy(args.fixture_state / "current.json", local / "current.json")
    sstate = server / "instance" / "exam_sprint"
    for name in ("assets", "content"):
        shutil.copytree(args.fixture_state / name, sstate / name)
    shutil.copy(args.fixture_state / "current.json", sstate / "current.json")
    shutil.copytree(legacy, server / "static" / "listening_jijing")
    snapshot = json.loads((local / "current.json").read_text())
    report = {"steps": []}
    question_tree_before = tree_digest(sstate / "content") + tree_digest(sstate / "assets")
    snapshot_before = hashlib.sha256((sstate / "current.json").read_bytes()).hexdigest()

    def fetch(unit):
        return json.loads((args.exam_source / f"{unit}.json").read_text())

    def build(snap, **kwargs):
        return build_candidate(ROOT, local, snap, legacy_root=legacy, fetch=fetch, **kwargs)

    def publish(runner):
        return publisher.publish(local, publisher.ALLOWED_HOST, REMOTE, root=ROOT, runner=runner)

    def active():
        return read_manifest(sstate / "intensive" / "current.json") or {"items": {}}

    def step(name, **values):
        report["steps"].append({"step": name, **values})
        print(name, json.dumps(values, ensure_ascii=False)[:300])

    # A. The Mac lacks two native raw caches; one listening item is "new next week".
    natives = [
        r
        for g in snapshot["subjects"]["listening"]
        for r in g["items"]
        if r["mapping"].get("target_kind") == "ninefen"
    ]
    for row in natives[:2]:
        (local / "exams" / f"{row['source_id']}.json").unlink()
    first_week = copy.deepcopy(snapshot)
    held_back = first_week["subjects"]["listening"][3]["items"].pop(5)
    summary = build(first_week)
    result = publish(ServerEmulator(server))
    step(
        "A_initial_backfill_with_two_missing_raw_caches",
        built=summary["built"],
        failed=summary["failed"],
        fetched_versions=len(list((local / "exams" / "versions").glob("*.json"))),
        active=len(active()["items"]),
        rejected=result["rejected"],
    )

    # B. Same input again: nothing rebuilt, identical candidate.
    before = (local / "intensive" / "candidate.json").read_bytes()
    summary = build(first_week)
    step(
        "B_same_input_rerun",
        reused=summary["reused"],
        built=summary["built"],
        candidate_unchanged=before == (local / "intensive" / "candidate.json").read_bytes(),
    )

    # C. Next week adds one item: only it is built; old entries stay active.
    emulator = ServerEmulator(server)
    summary = build(snapshot)
    publish(emulator)
    step(
        "C_new_item_next_week",
        new_target=held_back["mapping"]["target_id"],
        reused=summary["reused"],
        built=summary["built"],
        uploaded_documents=len(emulator.uploaded),
        active=len(active()["items"]),
    )

    # D. Partial failure: one audio missing locally -> recorded, others unaffected; then retried.
    victim = natives[3]["mapping"]
    asset = local / "assets" / victim["assets"][0]["filename"]
    parked = asset.with_suffix(".parked")
    asset.rename(parked)
    summary_fail = build(snapshot)
    asset_bytes_missing = not asset.exists()
    parked.rename(asset)
    summary_retry = build(snapshot)
    step(
        "D_partial_failure_then_retry",
        failed=summary_fail["failed"],
        ready_during_failure=summary_fail["ready"],
        asset_missing=asset_bytes_missing,
        retry_failed=summary_retry["failed"],
        retry_ready=summary_retry["ready"],
    )

    # E. Interrupted build: resumes from saved immutable documents.
    shutil.rmtree(local / "intensive")
    from services import exam_sprint_intensive_pipeline as pipeline

    calls = {"n": 0}
    original = pipeline.save_document

    def interrupt(*a, **k):
        calls["n"] += 1
        if calls["n"] == 30:
            raise KeyboardInterrupt
        return original(*a, **k)

    pipeline.save_document = interrupt
    try:
        build(snapshot)
    except KeyboardInterrupt:
        pass
    finally:
        pipeline.save_document = original
    saved = len(list((local / "intensive" / "listening").glob("*.json")))
    resumed = build(snapshot)
    step(
        "E_interrupted_then_resumed",
        documents_before_interrupt=saved,
        resumed_ready=resumed["ready"],
        resumed_built=resumed["built"],
    )

    # F. Upload failure leaves the server's active manifest untouched.
    active_before = (sstate / "intensive" / "current.json").read_bytes()
    try:
        publish(ServerEmulator(server, fail_upload=True))
        upload_failed = False
    except RuntimeError:
        upload_failed = True
    step(
        "F_upload_failure_keeps_server",
        upload_failed=upload_failed,
        server_unchanged=active_before == (sstate / "intensive" / "current.json").read_bytes(),
    )

    # G. Server-side legacy audio differs: only that entry is rejected, old stays.
    legacy_row = next(
        r
        for g in snapshot["subjects"]["listening"]
        for r in g["items"]
        if r["mapping"].get("target_kind") != "ninefen"
    )
    legacy_id = legacy_row["mapping"]["target_id"]
    server_audio = server / "static" / "listening_jijing" / "audio" / f"{legacy_id}.mp3"
    original_audio = server_audio.read_bytes()
    old_entry = active()["items"][legacy_id]
    server_audio.write_bytes(original_audio[:-4] + b"\0\0\0\0")
    # Force a fresh candidate SHA by publishing the current candidate again.
    result = publish(ServerEmulator(server))
    withdrawn = legacy_id not in active()["items"]
    count_during = len(active()["items"])
    server_audio.write_bytes(original_audio)
    again = publish(ServerEmulator(server))
    step(
        "G_server_audio_mismatch_withdraws_only_that_entry_then_recovers",
        rejected=result["rejected"],
        withdrawn_while_mismatched=withdrawn,
        active_during=count_during,
        restored_after_republish=active()["items"].get(legacy_id) == old_entry,
        rejected_after=again["rejected"],
        active_after=len(active()["items"]),
    )

    # H. Rollback to the first activation exactly.
    first = sorted((sstate / "intensive" / "history").glob("*.json"))[0].name
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = activate_script.main(["--root", str(server), "--rollback-to", first])
    step(
        "H_rollback_to_first_activation",
        exit_code=code,
        result=json.loads(output.getvalue()),
        active=len(active()["items"]),
    )

    report["questions_and_snapshot_untouched"] = (
        tree_digest(sstate / "content") + tree_digest(sstate / "assets") == question_tree_before
        and hashlib.sha256((sstate / "current.json").read_bytes()).hexdigest() == snapshot_before
    )
    report["history_entries"] = len(list((sstate / "intensive" / "history").glob("*.json")))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print("questions_and_snapshot_untouched", report["questions_and_snapshot_untouched"])


if __name__ == "__main__":
    main()
