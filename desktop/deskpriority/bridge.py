"""D46 private pipe. Only the test parent can arrange sittings. No new Flask routes."""

import json
import re
import secrets
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deskexit.bridge import HOME, OUT, Desk, Lab, c, denied, device, insert

SEAT = HOME + r"exams/[1-9][0-9]{0,14}"
ACTION = SEAT + r"/(reading/(prepare|resume|event|save)|listening/event)"
# A presentation projection only. No media, library or production marking.
UNIT = dict(
    title="Practice room",
    paragraphs=[dict(label="A", text="A quiet room overlooks a garden.")],
    figures=[],
    groups=[
        dict(
            title="One word",
            bank=[],
            questions=[dict(id="1", number=1, title="A quiet ____.", options=[])],
        )
    ],
)


def activate(row):
    now = c.utcnow_naive()
    row.current_section = "reading"
    row.listening_started_at = now - timedelta(minutes=40)
    row.listening_deadline_at = now - timedelta(minutes=8)
    row.listening_submitted_at = now - timedelta(minutes=9)
    row.reading_started_at = now - timedelta(minutes=2)
    row.reading_deadline_at = now + timedelta(minutes=58)


def arrange(app, name, old, new=None):
    with app.app_context():
        db = c.db.session
        if name == "run":
            row = c.sitting(old)
            row.exam_id = 7
            activate(row)
            db.add(row)
        else:
            row = db.get(c.MockExamSession, old)
            if name == "activate":
                activate(row)
            elif name == "replace":
                row.status = "replaced"
                next_row = c.sitting(new)
                next_row.exam_id = 8
                db.add(next_row)
                db.add(
                    c.MockExamReplacement(
                        old_session_id=old,
                        new_session_id=new,
                        student_profile_id=11,
                        request_id=secrets.token_hex(12),
                    )
                )
                db.add(
                    c.ExamIntegrityPolicy(
                        exam_kind=c.exam_integrity.KIND, exam_ref="8", mode="enforce"
                    )
                )
        db.commit()


def envelope(reply, state):
    fields = ("Location", "X-Desktop-Exam", "X-Desktop-Exam-Scope")
    return dict(
        state=state,
        status=reply.status_code,
        body=reply.text,
        headers={k: reply.headers.getlist(k) for k in fields if k in reply.headers},
    )


class Priority(Desk):
    def access(self, headers=None):
        # The original entry, even when identity is 200. Never choose a seat from identity.
        reply = self.get(HOME, headers)
        uid = self.user
        if reply.status_code == 302 and re.fullmatch(SEAT, reply.location or ""):
            if not self.bound or self.bound != self.round or self.bound[0] != uid:
                return denied("changed")
            return envelope(reply, "exam")
        if reply.status_code != 200:
            return denied("closed", reply.status_code)
        identity = self.get(c.IDENTITY)
        if (
            uid is None
            and self.user is None
            and 'name="password"' in reply.text
            and identity.status_code == 401
            and identity.json.get("error") == "login_required"
        ):
            return dict(state="guest", status=200, headers={})
        if not self.bound or self.bound != self.round or self.bound[0] != uid or uid != self.user:
            return denied("changed")
        if identity.status_code != 200 or not identity.json.get("ok"):
            return denied("closed")
        owner = identity.json["owner_key"]
        if (
            not owner
            or f'data-owner="{owner}"' not in reply.text
            or "data-desk-v2" not in reply.text
        ):
            return denied("changed")
        return dict(state="desk", status=200, headers={})

    def check(self, token):
        if not token or token != self.document:
            return "stale"
        state = self.access()["state"]
        if state not in ("desk", "closed"):
            self.revoke()
        return "expired" if state == "guest" else state

    def mount(self, expected, *, confirmed=False):
        result = super().mount(expected, confirmed=confirmed)
        if "body" in result and result["state"] == "desk" and "status" not in result:
            html = insert(
                result["body"], "</head>", '<link rel="stylesheet" href="/priority.css"></head>'
            )
            anchor = '<script src="/exit.js"'
            result["body"] = insert(
                html,
                anchor,
                '<dialog id="priorityGate" aria-labelledby="priorityTitle"><div>'
                '<h2 id="priorityTitle"></h2><p role="status" id="priorityMessage"></p>'
                '<p id="priorityChanges"></p><button id="priorityRetry" hidden></button>'
                '</div></dialog><script src="/priority.js" '
                f'data-lang="{self.lang}" data-probe="{self.document}"></script>' + anchor,
            )
            result["token"] = self.document
        return result

    def main(self, path, headers, form=None, *, acknowledge=False):
        with self.lab.library.lock:
            if path == OUT:
                # Even a late explicit retry cannot force a logout over an unknown
                # admission, an exam, or a different login.
                result = self.access()
                if result["state"] not in ("desk", "guest"):
                    return result
            return super().main(path, headers, form, acknowledge=acknowledge)

    def exam(self, path, headers, method="GET", body=None):
        if not (
            method == "GET"
            and re.fullmatch(SEAT, path)
            or method == "POST"
            and re.fullmatch(ACTION, path)
        ):
            return denied("blocked")
        if not self.bound or self.bound != self.round:
            return denied("changed")
        with (
            self.lab.library.lock,
            patch.object(
                c.desktop_exam_paper,
                "load",
                return_value=SimpleNamespace(units=[UNIT], durations=[], keys={"1"}),
            ),
        ):
            # This fixture never starts, submits, expires or scores a paper.
            opts = {"json": body} if method == "POST" else {}
            reply = self.client.open(
                path, method=method, base_url=c.ORIGIN, headers=headers, **opts
            )
            return envelope(reply, "seat" if method == "GET" else "report")

    def control(self, name, args):
        if name in ("run", "replace", "activate"):
            arrange(self.app, name, *(args or ([831, 947] if name == "replace" else [831])))
            return {"ok": True}
        return super().control(name, args)

    def packet(self, op, **data):
        if op == "exam":
            return self.exam(**data)
        if op == "counts":
            return c.exchange(self.app, self.client, "counts")
        if op == "identity":
            response = self.get(c.IDENTITY)
            return [response.status_code, response.json.get("error")]
        if op == "probe":
            with self.lab.library.lock:
                state = self.check(data["token"])
                return dict(
                    state=state, status=200 if state == "desk" else 403, headers={}, body="{}"
                )
        return super().packet(op, **data)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--offline-fixture":
        raise SystemExit(2)
    key = device.create()
    try:
        with Lab(key) as lab:
            desk = Priority(lab, sys.argv[2], testing=True)
            for line in sys.stdin:
                print(json.dumps(desk.packet(**json.loads(line))), flush=True)
            for db, before in lab.images:
                assert db.total_changes == 0 and db.serialize() == before
    finally:
        device.destroy(key)
    assert sys.modules["app"] is sys.modules["config"] is None
