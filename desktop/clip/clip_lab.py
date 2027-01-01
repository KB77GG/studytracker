"""Synthetic in-process desktop routes. No listener, application import or external effects."""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from flask import current_app, g, jsonify, request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "desktop/vbr"))
import lab

from api.practice_attempts import append_submission_attempt
from api.practice_history import _serialize_attempt_submission
from models import ListeningTestSubmission
from services import practice_access, practice_feedback, practice_rounds, practice_versions
from services.desktop_listening_clips import Approval
from services.ielts_practice_scoring import grade_listening_test_answers

assert sys.modules["app"] is None and lab.ROOT == ROOT
PAGE = lab.PAGE
RECEIPT = PAGE + "/submission"
RECORDS = "desktop_listening_approvals"
MISSES = {"q11": "Tuesday", "q12": "pier", "q13,q14": "A,B"}


@practice_rounds.submission("listening")
def submit(test_id):
    """Replace app.py's reporting handler, keep reservation, grading, attempt and commit."""
    # The real handler reloads the original, before bind_task aligns the section.
    task, scope = g.paper_task, g.paper_scope
    paper = current_app.extensions["practice_loaders"]["listening"](test_id)[0]
    refusal = practice_rounds.bind_task(task, "listening", paper, scope)
    if refusal:
        return refusal
    body = request.get_json()
    grade = grade_listening_test_answers(paper, body["answers"], section_number=scope)
    stamp = datetime.now(UTC).replace(tzinfo=None)
    sub = ListeningTestSubmission(
        task_id=task.id,
        student_name=task.student_name,
        test_id=test_id,
        test_title=paper["title"],
        attempt_count=1,
        submitted_at=stamp,
        duration_seconds=body["duration_seconds"],
        correct_count=grade["correct"],
        total_count=grade["total"],
        accuracy=grade["accuracy"],
        completion_rate=100,
        answers_json=json.dumps(body["answers"]),
        results_json=json.dumps(grade["results"]),
        wrong_numbers_json=json.dumps(grade["wrong_numbers"]),
    )
    lab.db.session.add(sub)
    attempt = append_submission_attempt(sub, kind="listening", scope_number=scope)
    task.status, task.student_submitted, task.submitted_at = "done", True, stamp
    practice_rounds.commit_submission(attempt)
    return jsonify(
        ok=True,
        synced=True,
        attempt_id=attempt.id,
        submission=_serialize_attempt_submission(attempt),
        result=grade,
        task=dict(id=task.id, status=task.status),
    )


def identity():
    return jsonify(ok=True, owner_key=practice_access.owner_key())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Bench(lab.Desk):
    def __init__(self, folder, *, long=False, approved=True, original=False):
        super().__init__(folder)
        self.app.config["PRACTICE_REVIEW_DAYS"] = 5
        self.app.after_request(practice_feedback.receipt)
        self.app.view_functions["api_listening_test_submit"] = submit
        self.app.add_url_rule("/api/practice/identity", "api_practice_identity", identity)
        self.app.context_processor(
            lambda: dict(paper_owner=practice_access.owner_key(), paper_scope=g.get("paper_scope"))
        )
        # Fully synthetic, pre-frozen answers. Never read the library's corrections.
        self.paper["answer_rules"] = "fixture"
        self.owner = self.get("/api/practice/identity").json["owner_key"]
        if long:
            track = lab.noise(folder, 48000, 48 * 48000, "fixture.mp3")
            spans, duration = [(15.1, 15.9), (30.1, 31.3), (39, 40)], 48
        else:
            track = folder / "fixture.wav"
            track.write_bytes(lab.FIXTURE["tone"]())
            spans, duration = [(0, 2), (6, 9), (11, 14)], 18
        segments = []
        for i, line in enumerate(self.section["transcript"]):
            a, b = spans[i]
            start = a if original else a + 50
            line.update(order=i, start=start, end=start + (b - a))
            segments.append(
                dict(
                    text=line["en"],
                    translation=line["cn"],
                    start=a,
                    end=b,
                    original_start=line["start"],
                    original_end=line["end"],
                )
            )
        for i, q in enumerate(q for group in self.section["groups"] for q in group["questions"]):
            line = self.section["transcript"][min(i, 2)]
            q.update(start=line["start"], end=line["end"], answer_sentences={"fixture": "redact"})
        meta = dict(id=track.stem, audio=track.name, parts=[dict(segments=segments)])
        if original:
            meta.update(audio="cut.wav", source=dict(original_audio=track.name))
        self.side = self.audio / "fixture.json"
        self.side.write_text(json.dumps(meta))
        self.url = self.load(track)
        with self.app.app_context():
            document = practice_versions.prepared(self.paper, "listening")
            self.version = practice_versions.version(document, "listening", 2)
        assert self.url == PAGE + "/audio/" + self.version
        self.records = tuple(
            Approval(
                self.paper["id"],
                2,
                self.version,
                track.name,
                sha(track),
                duration,
                "source_original" if original else "sidecar_current",
                sha(self.side),
                qid,
                i,
                i,
                *spans[i],
            )
            for i, qid in enumerate(("q11", "q12"))
        )
        if approved:
            self.app.extensions[RECORDS] = self.records

    def post(self, **changes):
        body = dict(
            task_id=8,
            owner_key=self.owner,
            section_number=2,
            round_id="r1",
            material_version=self.version,
            answers=MISSES,
            duration_seconds=20,
            redo=False,
        )
        body.update(changes)
        return self.client.post(PAGE + "/submit", base_url=lab.BASE, headers=lab.CLIENT, json=body)
