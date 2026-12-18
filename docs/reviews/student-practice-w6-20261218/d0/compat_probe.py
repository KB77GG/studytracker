"""Scenario probe for the W6 D0 compatibility baseline (runs inside isolated_env's child).

Every scenario is an ordinary request a browser, the teacher back office, the classroom
screen or the published mini program already makes against ``main``. The same list runs, in
the same order, against each tree, on byte-identical copies of one database seeded by
``main``. A response is reduced to a shape: status, mimetype, redirect path (query keys
only), no-store, and for JSON the key/type tree with a few literal fields (ok, error, code,
status, stage...), for HTML the title, form actions and a hash of the tag sequence. Values
such as ids, tokens, dates and scores never enter the shape, so the output holds no
credential. After the writes, a DB digest records what the submissions changed.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

LITERAL = {
    "ok",
    "error",
    "code",
    "status",
    "stage",
    "replayed",
    "role",
    "reason",
    "success",
    "is_new_user",
    "need_bind",
    "mode",
    "kind",
    "readonly",
}
R, L = "ielts10_test1_reading", "ielts10_test1"
PART = "jijing_10_test_22_part_1_1663"

# C1 matrix input, keyed like the published pages key it: by question id (the grader reads
# answers[str(question id)], services/ielts_practice_scoring._answer_for_unit). Ids and keys
# copied from main's static papers (reading passage 2 = Q14-26 = ids 1276-1288, listening
# section 2 = Q11-20 = ids 1081-1090) and hard-coded, so every tree grades the same input.
READING_IDS = {n: str(1262 + n) for n in range(14, 27)}
LISTENING_IDS = {n: str(1070 + n) for n in range(11, 21)}
_KEY = {14: "viii", 15: "iii", 16: "xi", 17: "i", 18: "v", 19: "x", 20: "ii", 21: "iv",
        22: "T", 23: "F", 24: "NG", 25: "NG", 26: "F"}  # fmt: skip
_WRONG = {14: "i", 15: "i", 16: "i", 17: "ii", 18: "i", 19: "i", 20: "i", 21: "i",
          22: "F", 23: "T", 24: "T", 25: "F", 26: "T"}  # fmt: skip
READING_KEY = {READING_IDS[n]: v for n, v in _KEY.items()}
READING_WRONG = {READING_IDS[n]: v for n, v in _WRONG.items()}
# Q14-18 right, Q19-22 answered wrong, Q23 sent as "" (blank), Q24-26 not sent (blank).
READING_MIXED = {
    **{READING_IDS[n]: _KEY[n] for n in (14, 15, 16, 17, 18)},
    **{READING_IDS[n]: _WRONG[n] for n in (19, 20, 21, 22)},
    READING_IDS[23]: "",
}
# Q13-15 right, Q16-17 answered wrong, Q11-12 (choose two) and Q18-20 blank.
LISTENING_MIXED = {
    LISTENING_IDS[13]: "health problems",
    LISTENING_IDS[14]: "safety rules",
    LISTENING_IDS[15]: "plan",
    LISTENING_IDS[16]: "x",
    LISTENING_IDS[17]: "y",
}
C1_CASES = {
    "blank": ("reading", [{}]),
    "mixed": ("reading", [READING_MIXED]),
    "correct": ("reading", [READING_KEY]),
    "wrong": ("reading", [READING_WRONG]),
    "redo": ("reading", [{}, READING_MIXED]),
    "listening_mixed": ("listening", [LISTENING_MIXED]),
}
VOLATILE_URL = re.compile(r"token=|sig=|signature=|expires=")


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.forms, self.title, self._in_title = [], [], "", False

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "form":
            attrs = dict(attrs)
            action = urlsplit(attrs.get("action") or "").path
            self.forms.append(f"{(attrs.get('method') or 'get').lower()} {action}")
        self._in_title = tag == "title"

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data.strip()


def structure(value, depth=0):
    if depth > 4:
        return "…"
    if isinstance(value, dict):
        return {
            str(k): (v if k in LITERAL and not isinstance(v, (dict, list)) else structure(v, depth + 1))
            for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))
            if not re.fullmatch(r"\d+", str(k))  # id-keyed maps: keep only their element shape
        } or ({"<id>": structure(next(iter(value.values())), depth + 1)} if value else {})
    if isinstance(value, list):
        return [structure(value[0], depth + 1)] if value else []
    return type(value).__name__


def shape(response) -> dict:
    out = {"status": response.status_code, "type": response.mimetype}
    location = response.headers.get("Location")
    if location:
        parts = urlsplit(location)
        out["location"] = parts.path + (
            "?" + ",".join(sorted(parse_qs(parts.query))) if parts.query else ""
        )
    out["no_store"] = "no-store" in (response.headers.get("Cache-Control") or "")
    if response.mimetype == "application/json":
        out["json"] = structure(response.get_json(silent=True))
    elif response.mimetype == "text/html" and response.status_code < 300:
        parser = _Tags()
        parser.feed(response.get_data(as_text=True))
        out["title"] = parser.title
        out["forms"] = parser.forms
        out["tags"] = hashlib.sha256(" ".join(parser.tags).encode()).hexdigest()[:12]
    return out


def values(value):
    """Exact JSON values minus what differs between two runs by construction: timestamps
    (``*_at``) and signed/credential URLs. Ids are kept: both trees open copies of one DB."""
    if isinstance(value, dict):
        return {str(k): values(v) for k, v in value.items() if not str(k).endswith("_at")}
    if isinstance(value, list):
        return [values(v) for v in value]
    if isinstance(value, str) and VOLATILE_URL.search(value):
        return "<signed-or-credential-url>"
    return value


def _json_cell(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return {"unparseable": True}


def per_question(raw):
    """Per-question result rows reduced to what grading decides."""
    rows = _json_cell(raw)
    if not isinstance(rows, list):
        return rows
    keep = ("numbers", "q", "value", "answer", "correct", "status", "awarded", "marks")
    return [{k: row.get(k) for k in keep if k in row} if isinstance(row, dict) else row for row in rows]


class Probe:
    def __init__(self, app, manifest):
        self.app, self.m, self.results = app, manifest, {}
        self.tokens = {}

    def record(self, name, client, method, path, **kwargs):
        try:
            response = getattr(client, method.lower())(path, **kwargs)
            self.results[name] = shape(response)
            return response
        except Exception as error:  # noqa: BLE001 - the shape is the evidence
            self.results[name] = {"exception": type(error).__name__}
            return None

    def web(self, key):
        client = self.app.test_client()
        response = client.post(
            "/login",
            data={"username": self.m["users"][key]["username"], "password": self.m["password"]},
        )
        self.results[f"{key}.web.login_post"] = shape(response)
        return client

    def bearer(self, key):
        client = self.app.test_client()
        response = self.record(
            f"{key}.mp.wechat_login",
            client,
            "POST",
            "/api/wechat/login",
            json={"code": f"synthetic-{key}"},
        )
        payload = response.get_json(silent=True) if response is not None else {}
        token = (payload or {}).get("token") or ((payload or {}).get("data") or {}).get("token")
        return client, {"Authorization": f"Bearer {token}"}

    def task(self, key, name):
        return self.m["tasks"][key][name]

    def link(self, key, name):
        task = self.task(key, name)
        token = next(v for k, v in task.items() if k.endswith("access_token"))
        return f"task_id={task['id']}&token={token}"

    # ------------------------------------------------------------------ groups

    def anonymous(self):
        for name, path in (
            ("login_page", "/login"),
            ("root", "/"),
            ("practice", "/practice"),
            ("reading_tests", "/reading/tests"),
            ("listening_tests", "/listening/tests"),
            ("reading_paper", f"/reading/test/{R}"),
            ("reading_paper_api", f"/api/reading/test/{R}"),
            ("listening_paper_api", f"/api/listening/test/{L}"),
            ("static_reading_json", f"/static/reading_tests/{R}.json"),
            ("static_listening_json", f"/static/listening_tests/{L}.json"),
            ("legacy_reading_link", f"/reading/test/{R}?{self.link('plain', 'reading')}&passage=2"),
            ("legacy_listening_link", f"/listening/test/{L}?{self.link('plain', 'listening')}&section=2"),
            ("legacy_jijing_link", f"/listening/jijing/{PART}?{self.link('plain', 'jijing')}"),
            ("legacy_reading_link_api", f"/api/reading/test/{R}?{self.link('plain', 'reading')}"),
            ("bad_token_link", f"/reading/test/{R}?task_id={self.task('plain', 'reading')['id']}&token=wrong"),
            ("mock_exam_entry", f"/exam/{self.m['mock_exam']['id']}"),
            ("practice_install_manifest", "/practice/app/manifest.webmanifest"),
        ):
            self.record(f"anon.{name}", self.app.test_client(), "GET", path)
        self.record(
            "anon.login_wrong_password",
            self.app.test_client(),
            "POST",
            "/login",
            data={"username": "w6d0_plain", "password": "wrong-" + secrets.token_hex(4)},
        )

    def classroom(self):
        client = self.app.test_client()
        self.record("classroom.gate", client, "GET", "/classroom")
        self.record("classroom.wrong_code", client, "POST", "/classroom", data={"passcode": "0000"})
        self.record(
            "classroom.right_code",
            client,
            "POST",
            "/classroom",
            data={"passcode": self.m["classroom_passcode"], "next": "/reading/tests"},
        )
        for name, path in (
            ("reading_tests", "/reading/tests"),
            ("reading_paper", f"/reading/test/{R}"),
            ("reading_paper_api", f"/api/reading/test/{R}"),
            ("listening_paper_api", f"/api/listening/test/{L}"),
            ("practice", "/practice"),
        ):
            self.record(f"classroom.in.{name}", client, "GET", path)
        legacy = self.app.test_client()
        legacy.set_cookie("classroom_unlocked", "1")
        for name, path in (
            ("reading_paper", f"/reading/test/{R}"),
            ("reading_paper_api", f"/api/reading/test/{R}"),
        ):
            self.record(f"classroom.legacy_cookie.{name}", legacy, "GET", path)

    def student_web_reads(self, key, client):
        reading, listening = self.task(key, "reading"), self.task(key, "listening")
        vocabulary = self.task(key, "vocabulary")["id"]
        for name, path in (
            ("root", "/"),
            ("today", "/student/today"),
            ("practice", "/practice"),
            ("practices", "/practices"),
            ("reading_tests", "/reading/tests"),
            ("listening_tests", "/listening/tests"),
            ("listening_jijing", "/listening/jijing"),
            ("reading_jijing", "/reading/jijing"),
            ("reading_paper", f"/reading/test/{R}"),
            ("reading_paper_api", f"/api/reading/test/{R}"),
            ("listening_paper", f"/listening/test/{L}"),
            ("listening_paper_api", f"/api/listening/test/{L}"),
            ("jijing_part", f"/listening/jijing/{PART}"),
            ("legacy_reading_link", f"/reading/test/{R}?{self.link(key, 'reading')}&passage=2"),
            ("legacy_listening_link", f"/listening/test/{L}?{self.link(key, 'listening')}&section=2"),
            ("legacy_jijing_link", f"/listening/jijing/{PART}?{self.link(key, 'jijing')}"),
            ("reading_submission", f"/api/reading/test/{R}/submission?{self.link(key, 'reading')}"),
            ("listening_submission", f"/api/listening/test/{L}/submission?{self.link(key, 'listening')}"),
            ("jijing_submission", f"/api/listening/jijing/{PART}/submission?{self.link(key, 'jijing')}"),
            ("practice_identity", "/api/practice/identity"),
            ("practice_me", "/api/practice/me"),
            ("practice_tasks", "/api/practice/tasks"),
            ("practices_today", "/api/student/practices/today"),
            ("history", "/api/practice/history"),
            ("mock_exams", "/api/practice/mock-exams"),
            ("vocab_page", f"/practice/vocabulary/tasks/{vocabulary}"),
            ("vocab_state", f"/api/practice/vocabulary/tasks/{vocabulary}/state"),
            ("vocab_review_page", "/practice/vocabulary/review"),
            ("static_reading_json", f"/static/reading_tests/{R}.json"),
            ("desk_library", "/api/practice/library"),
            ("desk_recent", "/api/practice/recent"),
            ("install_manifest", "/practice/app/manifest.webmanifest"),
            ("install_launch", "/practice/app/"),
        ):
            self.record(f"{key}.web.{name}", client, "GET", path)
        del reading, listening

    def student_web_writes(self, key, client):
        reading, jijing = self.task(key, "reading"), self.task(key, "jijing")
        self.record(
            f"{key}.web.submit_reading_assignment_legacy_page",
            client,
            "POST",
            f"/api/reading/test/{R}/submit",
            json={
                "answers": {"14": "A"},
                "duration_seconds": 31,
                "passage_number": 2,
                "task_id": reading["id"],
                "token": reading["reading_access_token"],
            },
        )
        self.record(
            f"{key}.web.submit_listening_free",
            client,
            "POST",
            f"/api/listening/test/{L}/submit",
            json={"answers": {"1": "x"}, "duration_seconds": 31},
        )
        self.record(
            f"{key}.web.submit_jijing_assignment",
            client,
            "POST",
            f"/api/listening/jijing/{PART}/submit",
            json={
                "answers": {"1": "x"},
                "duration_seconds": 31,
                "task_id": jijing["id"],
                "token": jijing["listening_access_token"],
            },
        )
        for name, path in (
            ("after.reading_submission", f"/api/reading/test/{R}/submission?{self.link(key, 'reading')}"),
            ("after.history", "/api/practice/history"),
            ("after.today", "/student/today"),
            ("after.practice_tasks", "/api/practice/tasks"),
        ):
            self.record(f"{key}.web.{name}", client, "GET", path)
        self.record(f"{key}.web.logout", client, "GET", "/logout")
        self.record(f"{key}.web.after_logout_today", client, "GET", "/student/today")

    def student_mp(self, key):
        client, auth = self.bearer(key)
        tasks = self.m["tasks"][key]
        for name, path in (
            ("tasks_today", "/api/miniprogram/student/tasks/today"),
            *[(f"task_{n}", f"/api/miniprogram/student/tasks/{t['id']}") for n, t in tasks.items()],
            ("reading_cambridge", f"/api/miniprogram/student/reading/cambridge/{tasks['reading']['id']}"),
            ("listening_cambridge", f"/api/miniprogram/student/listening/cambridge/{tasks['listening']['id']}"),
            ("stats", "/api/miniprogram/student/stats"),
            ("task_history", "/api/miniprogram/student/task-history"),
            ("saved_words", "/api/miniprogram/student/saved-words"),
            ("vocab_review_today", "/api/miniprogram/student/vocabulary-review/today"),
            ("vocab_preflight", f"/api/miniprogram/student/tasks/{tasks['vocabulary']['id']}/vocabulary-review/preflight"),
            ("bearer_reading_paper_api", f"/api/reading/test/{R}"),
            ("bearer_static_reading_json", f"/static/reading_tests/{R}.json"),
            ("practice_catalog", "/api/miniprogram/practice/catalog"),
        ):
            self.record(f"{key}.mp.{name}", client, "GET", path, headers=auth)
        plain = tasks["plain"]["id"]
        response = self.record(
            f"{key}.mp.timer_start", client, "POST", f"/api/miniprogram/student/tasks/{plain}/timer/start", headers=auth
        )
        session_id = ((response.get_json(silent=True) or {}) if response is not None else {}).get("session_id")
        if session_id:
            self.record(
                f"{key}.mp.timer_stop",
                client,
                "POST",
                f"/api/miniprogram/student/tasks/{plain}/timer/{session_id}/stop",
                headers=auth,
                json={},
            )
        self.record(
            f"{key}.mp.submit_plain",
            client,
            "POST",
            f"/api/miniprogram/student/tasks/{plain}/submit",
            headers=auth,
            json={"student_note": "W6 合成提交"},
        )
        # The published mini program's own Cambridge submit: Bearer, no round id (main code).
        listening, reading = tasks["listening"], tasks["reading"]
        self.record(
            f"{key}.mp.submit_listening_first",
            client,
            "POST",
            f"/api/listening/test/{L}/submit",
            headers=auth,
            json={
                "task_id": listening["id"],
                "token": listening["listening_access_token"],
                "answers": {"11": "x"},
                "duration_seconds": 40,
                "section_number": 2,
            },
        )
        self.record(
            f"{key}.mp.resubmit_reading_after_web",
            client,
            "POST",
            f"/api/reading/test/{R}/submit",
            headers=auth,
            json={
                "task_id": reading["id"],
                "token": reading["reading_access_token"],
                "answers": {"14": "B"},
                "duration_seconds": 40,
                "passage_number": 2,
            },
        )
        self.record(f"{key}.mp.after.tasks_today", client, "GET", "/api/miniprogram/student/tasks/today", headers=auth)

    def teacher(self):
        client = self.web("teacher")
        plain = self.m["tasks"]["plain"]
        for name, path in (
            ("tasks", "/tasks"),
            ("task_review", f"/tasks/{plain['reading']['id']}/review"),
            ("task_listening_detail", f"/tasks/{plain['listening']['id']}/listening"),
            ("task_jijing_detail", f"/tasks/{plain['jijing']['id']}/listening"),
            ("catalog_tasks", "/api/catalog/tasks"),
            ("attempt_history", f"/api/staff/tasks/{plain['reading']['id']}/attempt-history"),
            ("student_report", f"/api/report/student/{self.m['users']['plain']['name']}"),
            ("opens_student_reading_link", f"/reading/test/{R}?{self.link('plain', 'reading')}&passage=2"),
            ("opens_student_jijing_link", f"/listening/jijing/{PART}?{self.link('plain', 'jijing')}"),
            ("reading_tests", "/reading/tests"),
            ("reading_paper_api", f"/api/reading/test/{R}"),
        ):
            self.record(f"teacher.web.{name}", client, "GET", path)
        admin = self.web("admin")
        self.record("admin.web.mock_exams", admin, "GET", "/admin/mock-exams")
        mp, auth = self.bearer("teacher")
        for name, path in (
            ("homework", "/api/miniprogram/teacher/homework"),
            ("homework_result", f"/api/miniprogram/teacher/homework/{plain['reading']['id']}/result"),
            ("grading", "/api/miniprogram/teacher/grading"),
            ("practice_catalog", "/api/miniprogram/practice/catalog"),
        ):
            self.record(f"teacher.mp.{name}", mp, "GET", path, headers=auth)

    def mock_exam(self, key):
        exam = self.m["mock_exam"]
        client = self.app.test_client()
        response = self.record(
            f"{key}.exam.start",
            client,
            "POST",
            f"/api/exam/{exam['id']}/start",
            json={"name": self.m["users"][key]["name"], "pincode": exam["pincode"]},
        )
        payload = (response.get_json(silent=True) or {}) if response is not None else {}
        token = payload.get("token") or payload.get("access_token") or (payload.get("data") or {}).get("token")
        if not token:
            redirect = payload.get("redirect") or payload.get("url") or ""
            found = re.search(r"/session/([^/?#]+)", redirect)
            token = found.group(1) if found else None
        if not token:
            self.results[f"{key}.exam.token_found"] = {"found": False}
            return
        base = f"/exam/{exam['id']}/session/{token}"
        self.record(f"{key}.exam.session", client, "GET", base)
        self.record(f"{key}.exam.listening", client, "GET", base + "/listening")
        self.record(
            f"{key}.exam.submit_listening",
            client,
            "POST",
            f"/api/exam/{exam['id']}/session/{token}/submit-listening",
            json={"answers": {"1": "x"}},
        )
        self.record(f"{key}.exam.reading", client, "GET", base + "/reading")
        self.record(f"{key}.exam.result", client, "GET", base + "/result")

    def semantic(self):
        """Values (not types) that old mini program / web pages render as numbers or states."""
        values = {}
        reading = self.task("plain", "reading")["id"]

        def pick(row, *keys):
            row = row if isinstance(row, dict) else {}
            return {k: row.get(k) for k in keys if k in row}

        staff = self.web("teacher")
        data = staff.get(f"/api/staff/tasks/{reading}/attempt-history").get_json(silent=True) or {}
        overview = data.get("attempt_overview") or {}
        values["teacher.web.attempt_history.first_attempt"] = pick(
            overview.get("first_attempt"), "correct_count", "total_count", "wrong_count", "accuracy"
        )
        mp, auth = self.bearer("teacher")
        data = (
            mp.get(f"/api/miniprogram/teacher/homework/{reading}/result", headers=auth).get_json(silent=True)
            or {}
        )
        values["teacher.mp.homework_result.practice_result"] = pick(
            data.get("practice_result"), "correct_count", "total_count", "wrong_count", "accuracy"
        )
        values["teacher.mp.homework_result.attempt_history.first_attempt"] = pick(
            (data.get("attempt_history") or {}).get("first_attempt"),
            "correct_count",
            "total_count",
            "wrong_count",
        )
        values["teacher.mp.homework_result.wrong_details_len"] = len(
            (data.get("practice_result") or {}).get("wrong_details") or []
        )
        listing = (
            mp.get(
                "/api/miniprogram/teacher/homework",
                headers=auth,
                query_string={"student_name": self.m["users"]["plain"]["name"], "date": self.m["date"]},
            ).get_json(silent=True)
            or {}
        )
        rows = listing.get("tasks") or listing.get("items") or listing.get("homework") or []
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("id") == reading:
                values["teacher.mp.homework_list.practice_result"] = pick(
                    row.get("practice_result"), "correct_count", "total_count", "wrong_count"
                )
        for key in ("plain", "w5", "desktop"):
            student, auth = self.bearer(key)
            data = student.get("/api/miniprogram/student/tasks/today", headers=auth).get_json(silent=True) or {}
            values[f"{key}.mp.tasks_today.states"] = sorted(
                f"{t.get('category')}:{t.get('status')}:{bool(t.get('student_submitted'))}"
                for t in data.get("tasks") or []
            )
            own = self.task(key, "reading")["id"]
            detail = (
                student.get(f"/api/miniprogram/student/tasks/{own}", headers=auth).get_json(silent=True)
                or {}
            )
            task = detail.get("task") if isinstance(detail.get("task"), dict) else detail
            values[f"{key}.mp.reading_task_detail"] = pick(task, "status", "accuracy", "student_submitted")
        return values

    def c1_matrix(self):
        """Published teacher / parent mini program contract for blank answers (C1).

        Each case submits through the published mini program's own path (Bearer, task_id +
        token, no round id) as student c1, then records exact values from the three endpoints
        the published pages render: teacher homework result, teacher homework list, parent
        task detail."""
        out = {}
        tasks, users = self.m["tasks"]["c1"], self.m["users"]
        student, s_auth = self.bearer("c1")
        teacher, t_auth = self.bearer("teacher")
        parent, p_auth = self.bearer("parent")
        for case, (kind, rounds) in C1_CASES.items():
            task = tasks[case if kind == "reading" else f"listening_{case.split('_', 1)[1]}"]
            paper, scope = (R, {"passage_number": 2}) if kind == "reading" else (L, {"section_number": 2})
            submits = []
            for answers in rounds:
                response = student.post(
                    f"/api/{kind}/test/{paper}/submit",
                    headers=s_auth,
                    json={
                        "task_id": task["id"],
                        "token": task[f"{kind}_access_token"],
                        "answers": answers,
                        "duration_seconds": 60,
                        **scope,
                    },
                )
                body = response.get_json(silent=True) or {}
                submits.append(
                    {
                        "status": response.status_code,
                        **{
                            k: values(body.get(k))
                            for k in (
                                "ok", "error", "correct_count", "total_count", "accuracy",
                                "ielts_score", "wrong_numbers", "attempt_count",
                            )
                            if k in body
                        },
                    }
                )  # fmt: skip
            result = teacher.get(f"/api/miniprogram/teacher/homework/{task['id']}/result", headers=t_auth)
            listing = teacher.get(
                "/api/miniprogram/teacher/homework",
                headers=t_auth,
                query_string={"student_name": users["c1"]["name"], "date": self.m["date"], "scope": "date"},
            )
            rows = (listing.get_json(silent=True) or {}).get("tasks") or []
            row = next((r for r in rows if isinstance(r, dict) and r.get("id") == task["id"]), None)
            detail = parent.get(f"/api/miniprogram/parent/tasks/{task['id']}", headers=p_auth)
            out[case] = {
                "submits": submits,
                "teacher_result": [result.status_code, values(result.get_json(silent=True))],
                "teacher_list": [listing.status_code, values(row)],
                "parent_detail": [detail.status_code, values(detail.get_json(silent=True))],
            }
        return out

    def db_digest(self):
        """Exact database state after the run, read with main's columns only (raw SQL), so
        main and candidate are compared on the same terms. Ids of seeded tasks are mapped
        to their manifest names; rows created during the run are named by content."""
        from sqlalchemy import inspect, text

        from models import db

        names = {info["id"]: f"{key}.{name}" for key, tasks in self.m["tasks"].items() for name, info in tasks.items()}
        digest = {}
        with self.app.app_context():
            run = db.session.execute
            labels, seen = {}, {}
            for row in run(
                text(
                    "SELECT id, student_name, category, detail, status, student_submitted, accuracy, "
                    "completion_rate, actual_seconds FROM task ORDER BY id"
                )
            ).mappings():
                label = names.get(row["id"])
                if label is None:
                    base = f"created:{row['student_name']}:{row['category']}:{row['detail']}"
                    seen[base] = seen.get(base, 0) + 1
                    label = f"{base}#{seen[base]}"
                labels[row["id"]] = label
                digest[f"task:{label}"] = {
                    "status": row["status"],
                    "student_submitted": bool(row["student_submitted"]),
                    "accuracy": row["accuracy"],
                    "completion_rate": row["completion_rate"],
                    "actual_seconds": row["actual_seconds"],
                }
            graded = (
                "test_id, correct_count, total_count, accuracy, ielts_score, completion_rate, "
                "duration_seconds, answers_json, results_json, wrong_numbers_json"
            )
            for table, prefix in (("reading_test_submission", "reading"), ("listening_test_submission", "listening")):
                for row in run(text(f"SELECT task_id, attempt_count, {graded} FROM {table} ORDER BY id")).mappings():
                    digest[f"{prefix}:{labels.get(row['task_id'], row['task_id'])}"] = self._graded(row)
            for row in run(
                text(f"SELECT task_id, kind, attempt_number, scope_number, {graded} FROM practice_submission_attempt ORDER BY id")
            ).mappings():
                key = f"attempt:{labels.get(row['task_id'], row['task_id'])}:{row['kind']}:{row['attempt_number']}"
                digest[key] = {"scope_number": row["scope_number"], **self._graded(row)}
            for table in sorted(inspect(db.engine).get_table_names()):
                digest[f"count:{table}"] = run(text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
        return digest

    @staticmethod
    def _graded(row):
        out = {
            k: row[k]
            for k in (
                "test_id", "correct_count", "total_count", "accuracy", "ielts_score",
                "completion_rate", "duration_seconds",
            )
        }  # fmt: skip
        if "attempt_count" in row:
            out["attempt_count"] = row["attempt_count"]
        out["answers"] = _json_cell(row["answers_json"])
        out["wrong_numbers"] = _json_cell(row["wrong_numbers_json"])
        out["per_question"] = per_question(row["results_json"])
        return out

    def run(self):
        self.anonymous()
        self.classroom()
        for key in ("plain", "w5", "desktop"):
            client = self.web(key)
            self.student_web_reads(key, client)
            self.student_web_writes(key, client)
            self.student_mp(key)
        self.teacher()
        self.mock_exam("plain")
        c1 = self.c1_matrix()
        return {"responses": self.results, "db": self.db_digest(), "semantic": self.semantic(), "c1": c1}


def run(app, manifest):
    return Probe(app, manifest).run()
