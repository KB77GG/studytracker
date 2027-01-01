"""Real existing exam routes must remain usable with absent or locked integrity."""

import hashlib
import unittest
from datetime import datetime

from flask import template_rendered

from models import ExamIntegrityState, MockExamSession, db
from services import exam_integrity
from tests.approved_exam_scripts import APPROVED, PLACES
from tests.exam_integrity_e2e_support import ROOT, IntegritySandbox

BASELINE_SHA = {
    "exam/process.html": "d403c724ce8fd41d0b094aaae344865a00acc657e9465b7584c57bf52687e0d5",
    "listening/test_practice.html": "3d1fb785b94416e507a776c3c8573e42f92d53d78ace289b68f36076695a5fae",
    "reading/test_practice.html": "d683f500c5f405052874813d8a65bd960055ca2d3dfc3f6fd1f230e3f134c64a",
    "exam/writing.html": "2da9eedc76cd1d4cfa024480ff888fbbe45ffe78d113bd4148c344b564edd91d",
}


def _staff_record(name: str, quote: str) -> list[tuple[str, str]]:
    """The W4.2-3 lines in loadExistingSubmission and the approved text they replace."""
    exam_return = "  if (examContext) return;\n  try {\n    const params = new URLSearchParams();\n"
    task_id, token = f"{name}TaskId", f"{name}TaskToken"
    reviewed = (
        exam_return
        + "    // Staff open an assignment by its number alone and read the student's record with it.\n"
        + f"    if ({task_id} && ({token} || practiceContext?.staff_view)) {{\n"
        + f"      params.set({quote}task_id{quote}, {task_id});\n"
        + f"      if ({token}) params.set({quote}token{quote}, {token});\n"
        + "    }\n"
    )
    approved = (
        exam_return
        + f"    if ({task_id} && {token}) {{\n"
        + f"      params.set({quote}task_id{quote}, {task_id});\n"
        + f"      params.set({quote}token{quote}, {token});\n"
        + "    }\n"
    )
    return [(reviewed, approved)]


W4_2_STAFF_RECORD = {
    "listening/test_practice.html": _staff_record("listening", "'"),
    "reading/test_practice.html": _staff_record("reading", '"'),
}


def _staff_preview_tags(subject):
    """Undo only the web staff preview tags in the source, never in the exam response."""
    tags = [
        (
            "{% set staff_preview = not exam_context and practice_context and practice_context.staff_view -%}\n",
            "",
        ),
        ("{% if staff_preview %}\n  noSaveNotice: '只读预览',{% endif %}", ""),
        ("{% if staff_preview %}  return new Set();\n{% endif %}", ""),
        (
            '{% if staff_preview %}hidden disabled{% else %}data-capability="canSubmitForScoring"{% endif %}',
            'data-capability="canSubmitForScoring"',
        ),
    ]
    if subject == "reading":
        return tags + [
            (
                "{% if not staff_preview %}{% if not exam_context and test.source != 'ninefen' %}",
                "{% if not exam_context and test.source != 'ninefen' %}",
            ),
            (
                'id="timerValue">00:00</div>\n      </div>{% endif %}',
                'id="timerValue">00:00</div>\n      </div>',
            ),
            ("{% if not staff_preview %}function updateTimer()", "function updateTimer()"),
            ("setInterval(updateTimer, 1000);{% endif %}", "setInterval(updateTimer, 1000);"),
            ('{% if staff_preview %}setSyncStatus("只读预览");\n{% endif %}', ""),
        ]
    return tags + [
        (
            '{% if not exam_context and not staff_preview %}<span class="practice-shell__fact" id="timerValue">',
            '{% if not exam_context %}<span class="practice-shell__fact" id="timerValue">',
        ),
        (
            "{% if staff_preview %}document.getElementById('resultBox').textContent = '只读预览';\n"
            "{% else %}if (paperResume) {",
            "if (paperResume) {",
        ),
        ("setInterval(updateTimer, 1000);\n}{% endif %}", "setInterval(updateTimer, 1000);\n}"),
        ("{% if staff_preview %}  return {};\n{% endif %}", ""),
        (
            "{% if not staff_preview %}    if (!historyAttemptId && !practiceRedo.resume) "
            "localStorage.setItem(storageKey, JSON.stringify(answerSnapshot()));{% endif %}",
            "    if (!historyAttemptId && !practiceRedo.resume) "
            "localStorage.setItem(storageKey, JSON.stringify(answerSnapshot()));",
        ),
    ]


def _web_history_tags(subject):
    """Only restore the exact non-exam source edits. Do not normalize the served HTML."""
    web = "{% if not exam_context %}"
    end = "{% endif %}"
    history = (
        "{%- set summary_requested = 'history_summary' in request.args or 'history_number' in request.args %}\n"
        "{%- set history_key = 'history_summary' if summary_requested else 'history_attempt' %}\n"
        "{%- set history_id = request.args.get(history_key, '') %}\n"
        "{%- set history_number = request.args.get('history_number', '') %}\n"
        "{%- set review_history = review_flag and request.args.getlist(history_key)|length == 1\n"
        "    and (not summary_requested or ('history_attempt' not in request.args\n"
        "      and request.args.getlist('history_number')|length == 1 and history_number.isascii()\n"
        "      and history_number.isdecimal() and not history_number.startswith('0')))"
    )
    previous = (
        "{%- set history_id = request.args.get('history_attempt', '') %}\n"
        "{%- set review_history = review_flag and request.args.getlist('history_attempt')|length == 1"
    )
    quote = "'" if subject == "listening" else '"'
    attempt = f"pageParams.get({quote}history_attempt{quote}) || {quote}{quote}"
    tags = [
        (history, previous),
        (" and not summary_requested", ""),
        ("{% set summary_view = 'history_summary' in request.args or 'history_number' in request.args %}", ""),
        ("(summary_view or 'history_attempt' in request.args)", "'history_attempt' in request.args"),
        ("{% if history_view and summary_view %}'summary'{% else %}" + attempt + end, attempt),
        (
            web + "    if (historyAttemptId) {\n"
            "      recovered = await practiceRedo.resume?.delivery?.readHistory?.();\n"
            "      if (!recovered) return;\n"
            "    }\n" + end,
            "",
        ),
    ]
    if subject == "reading":
        return tags + [
            (web + 'historyAttemptId || data.current_review_version ? "已加载本次作答记录" : ' + end, "")
        ]
    return tags + [
        ("{% if listening_v2 or review_v2 or not exam_context %}", "{% if listening_v2 or review_v2 %}"),
        ("{% if not listening_v2 and not review_v2 %} && test.legacyReview" + end, ""),
        (web + "    if (data.current_review_version && data.review) test.legacyReview = true;\n" + end, ""),
        (web + "    if (test.legacyReview) renderTranscript(test.sections[activeSectionIndex]);\n" + end, ""),
    ]


# D1.12 paper record: wording only, no request, timer or monitoring line. A section handed in
# without a proven paper has no score yet, and a failed audio check after the start must not
# say that the exam has not begun.
# The check of the recordings before listening: as reviewed now, and as approved before.
RECORDING_MAY_COME_BACK = r"""let simulationAudioCheck = 0;
let simulationAudioRetry = 0;

function simulationAudioLater() {
  clearTimeout(simulationAudioRetry);
  simulationAudioRetry = setTimeout(() => initializeSimulationAudio(true), 10000);
}

/* A recording which is missing may come back. The page then goes on by itself, up to the button. */
async function initializeSimulationAudio(quiet) {
  if (!examContext) return;
  const gate = document.getElementById('simulationAudioGate');
  const gateState = document.getElementById('simulationAudioGateState');
  const startButton = document.getElementById('simulationAudioStart');
  const check = ++simulationAudioCheck;
  clearTimeout(simulationAudioRetry);
  if (quiet !== true) {
    gate.hidden = false;
    gateState.textContent = `正在检查 ${simulationResourceRows().length} 个 Part 的音频资源…`;
    startButton.disabled = true;
    startButton.textContent = '请稍候';
  }
  try {
    const resources = await SimulationAudio.preflightResources(simulationResourceRows());
    if (check !== simulationAudioCheck) return;
    simulationAudioResources = resources;
    const seconds = simulationAudioResources.reduce((sum, row) => sum + row.duration, 0);
    gateState.textContent = `音频已准备：${simulationAudioResources.length} 个 Part，共 ${formatClock(seconds)}。`;
    startButton.disabled = false;
    startButton.textContent = examContext.started_at ? '恢复 Listening' : '开始 Listening';
    startButton.onclick = beginSimulationPlayback;
  } catch (error) {
    if (check !== simulationAudioCheck) return;
    console.warn('Listening recording is not available', error);
    gateState.textContent = `录音暂时不能播放，正在自动重试。${examContext.started_at ? '计时照常，已保存的答案不会丢，请马上告诉老师。' : '还没有开始计时，请告诉老师。'}`;
    startButton.disabled = false;
    startButton.textContent = '重新检查';
    startButton.onclick = initializeSimulationAudio;
    simulationAudioLater();
  }
}"""
RECORDING_CHECKED_ONCE = r"""async function initializeSimulationAudio() {
  if (!examContext) return;
  const gate = document.getElementById('simulationAudioGate');
  const gateState = document.getElementById('simulationAudioGateState');
  const startButton = document.getElementById('simulationAudioStart');
  gate.hidden = false;
  gateState.textContent = `正在检查 ${simulationResourceRows().length} 个 Part 的音频资源…`;
  startButton.disabled = true;
  startButton.textContent = '请稍候';
  try {
    simulationAudioResources = await SimulationAudio.preflightResources(simulationResourceRows());
    const seconds = simulationAudioResources.reduce((sum, row) => sum + row.duration, 0);
    gateState.textContent = `音频已准备：${simulationAudioResources.length} 个 Part，共 ${formatClock(seconds)}。`;
    startButton.disabled = false;
    startButton.textContent = examContext.started_at ? '恢复 Listening' : '开始 Listening';
    startButton.onclick = beginSimulationPlayback;
  } catch (error) {
    gateState.textContent = `音频检查失败：${error.message || error}。正式模拟尚未开始。`;
    startButton.disabled = false;
    startButton.textContent = '重新检查';
    startButton.onclick = initializeSimulationAudio;
  }
}"""
# The receipt of a submission confirms what was submitted, not what was written since then.
SUBMITTED = "  const sent = practiceShellController?.version?.();\n"
LEAVES = "      practiceShellController?.markSaved(sent);\n      window.location"
STARTED = "      Date.parse(examContext.started_at),\n"
# The same characters are replaced. replaceAll is a year newer than some browsers in use.
ESCAPED = "function escapeHtml(value) {\n  return String(value ?? '')\n"
ESCAPES = [("/&/g", "'&'", "'&amp;'"), ("/</g", "'<'", "'&lt;'"), ("/>/g", "'>'", "'&gt;'")]
ESCAPES += [('/"/g', "'\"'", "'&quot;'"), ("/'/g", '"\'"', "'&#039;'")]
NO_SUBMIT = "body.exam-mode .submit-btn { display: none; }\n"
# The page reads the draft on the server before it sends one, which would replace it.
READ_FIRST = """  restoreAnswers();
  serverDraft?.read().then(read => { if (!read && examContext) practiceShellController.markDirty(); });
"""
APPROVED_READ = "  restoreAnswers();\n  restoreServerAnswers();\n"
READ_AGAIN = "    if (serverDraft && !await serverDraft.refresh()) throw new Error({});\n"
FORGET_CHOICE = (
    """    if (data.synced || data.next_url) {
      practiceRedo.submitted(data.submission, data.attempt_id);
      serverDraft?.forget();
    }""",
    "    if (data.synced || data.next_url) "
    "practiceRedo.submitted(data.submission, data.attempt_id);",
)
D1_12_PAPER_RECORD = {
    "exam/process.html": [
        (
            "return section.submitted_at ? '已交卷，成绩待老师核对' : '';",
            "return '';",
        )
    ],
    "listening/test_practice.html": [
        FORGET_CHOICE,
        (RECORDING_MAY_COME_BACK, RECORDING_CHECKED_ONCE),
        ("    simulationAudioLater();\n  }\n}\n", "  }\n}\n"),
        (SUBMITTED, ""),
        (LEAVES, LEAVES.replace("sent", "")),
        ("markSaved(sent);\n  } catch (err)", "markSaved();\n  } catch (err)"),
        # The button to hand in stands in the bar at the bottom now, which kept a place free for it.
        (NO_SUBMIT, NO_SUBMIT + "body.exam-mode .bottom-nav { padding-right: 220px; }\n"),
        # The recording starts by the server's time, not by the clock of the student's computer.
        (STARTED + "      examNow()\n", STARTED + "      Date.now()\n"),
        (READ_FIRST, APPROVED_READ),
        (READ_AGAIN.format("'draft_not_read'"), ""),
        (
            ESCAPED + "\n".join(f"    .replace({now}, {to})" for now, _, to in ESCAPES),
            ESCAPED + "\n".join(f"    .replaceAll({was}, {to})" for _, was, to in ESCAPES),
        ),
    ],
    "reading/test_practice.html": [
        FORGET_CHOICE,
        (SUBMITTED, ""),
        (LEAVES, LEAVES.replace("sent", "")),
        ("markSaved(sent);\n    syncQuestionNav();", "markSaved();\n    syncQuestionNav();"),
        (READ_AGAIN.format('"草稿读取失败"'), ""),
    ],
}


# Tags which leave no trace in the page of an ordinary paper. Both render the same bytes there.
D1_12_TAGS = {
    "exam/writing.html": [
        ("{% for task in tasks %}", "{% for task in test.tasks %}"),
        ("{% if task.image_src %}", "{% if task.image %}"),
        # One address for the exam, the review and the check, see services/mock_exam_sources.py.
        (
            "{{ task.image_src }}",
            "{{ url_for('static', filename='writing_tests/' + task.image) }}",
        ),
    ],
    # Nobody who is signed in is told to sign in. An exam says what it said before.
    "reading/test_practice.html": [
        (
            "{% if paper_owner and not paper_mode %}提交后{% else %}登录学生账号后，提交{% endif %}会",
            "登录学生账号后，提交会",
        ),
    ],
}


# The script behind the hand-in button of each paper: an attempt which failed can be repeated,
# and newer text is not taken for saved. And the draft of a listening or reading paper: what another
# computer saved is not replaced, and only what the server has confirmed looks saved. The tests in
# test_exam_hand_in.js, test_exam_last_seconds.js, test_listening_draft_restore.js and
# test_exam_reading_restore.js run them. Here the approved ones take their place again, so that
# every byte around still meets the SHA.
HAND_IN = '{% include "exam/_hand_in.html" %}\n'
# In the address of each file which has changed since, see test_practice_script_versions.js.
VERSION = "20261226-3"
SHELL_VERSION = "20261231-1"
SHELL = "url_for('static', filename='js/practice_shell.js')"
VERSIONED_SHELL = f"url_for('static', filename='js/practice_shell.js', v='{SHELL_VERSION}')"


def put_back(name, approved, text):
    """(the present script, the page with the approved one)."""
    [(first, after)] = [place for place in PLACES[name] if all(part in text for part in place)]
    start = text.index(first)
    end = text.index(after, start)
    return text[start:end], text[:start] + approved + text[end:]


class ExamIntegrityRealFlowTest(unittest.TestCase):
    def make_sandbox(self, tables=True):
        sandbox = IntegritySandbox(create_integrity=tables)
        self.addCleanup(sandbox.close)
        sandbox.login()
        return sandbox

    def assert_page(self, s, path, guard=False):
        response = s.client.get(path)
        self.assertEqual(response.status_code, 200, response.data[:500])
        self.assertEqual(b"exam_guard.js" in response.data, guard)
        return response

    def objective(self, s, section, locked=False, expired=False):
        self.assert_page(s, s.process_url + "/" + section, guard=locked)
        if section == "listening":
            response = s.start_listening()
            self.assertTrue(response.get_json()["ok"])
        if locked:
            with s.app.app_context():
                row = (
                    db.session.query(ExamIntegrityState)
                    .filter_by(session_ref=str(s.session_id))
                    .one()
                )
                row.is_locked = True
                row.locked_at = datetime.utcnow()
                row.locked_section = section
                db.session.commit()
        response = s.client.put(s.api_url + "/draft/" + section, json={"answers": {"1": "TRUE"}})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.get_json()["ok"])
        if expired:
            s.expire(section)
        response = s.client.post(
            s.api_url + "/submit-" + section,
            json={"answers": {"1": "FALSE" if expired else "TRUE"}},
        )
        self.assertEqual(response.status_code, 200, response.data)
        body = response.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["result"]["correct"], 1)
        self.assertEqual(body["auto_submitted"], expired)

    def writing(self, s, locked=False, expired=False):
        self.assert_page(s, s.process_url + "/writing", guard=locked)
        draft = {
            "essay_task1": "My original first essay.",
            "essay_task2": "My original second essay.",
        }
        response = s.client.post(s.api_url + "/save-writing-draft", json=draft)
        self.assertTrue(response.get_json()["ok"])
        if expired:
            s.expire("writing", seconds=-6)
        response = s.client.post(s.api_url + "/submit-writing", json=draft)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.get_json()["auto_submitted"], expired)
        self.assert_page(s, s.process_url + "/result")
        self.assert_page(s, s.process_url + "/review")
        with s.app.app_context():
            row = db.session.get(MockExamSession, s.session_id)
            self.assertEqual(row.status, "submitted")
            self.assertEqual(row.writing_essay_task1, draft["essay_task1"])

    def test_missing_tables_full_exam_and_review_still_work(self):
        s = self.make_sandbox(tables=False)
        self.assert_page(s, s.process_url)
        self.objective(s, "listening")
        self.objective(s, "reading")
        self.writing(s)
        with s.app.app_context():
            from sqlalchemy import inspect

            self.assertFalse(
                any(
                    name.startswith("exam_integrity_")
                    for name in inspect(db.engine).get_table_names()
                )
            )

    def test_locked_state_drafts_manual_submit_and_review_work(self):
        self.locked_journey(expired=False)

    def test_locked_state_expired_submit_uses_saved_answers_and_returns_score(self):
        self.locked_journey(expired=True)

    def locked_journey(self, expired):
        s = self.make_sandbox()
        with s.app.app_context():
            exam_integrity.set_policy(s.exam_id, "enforce")
            state = exam_integrity.record_event(
                s.exam_id,
                s.session_id,
                {
                    "type": "hello",
                    "section": "process",
                    "page_id": "page-process",
                    "device_id": "synthetic-device",
                },
            )
            self.assertEqual(state["mode"], "enforce")
        self.assert_page(s, s.process_url, guard=True)
        self.objective(s, "listening", locked=True, expired=expired)
        self.objective(s, "reading", locked=True, expired=expired)
        self.writing(s, locked=True, expired=expired)

    def test_drop_tables_during_exam_then_save_and_submit(self):
        s = self.make_sandbox()
        with s.app.app_context():
            exam_integrity.set_policy(s.exam_id, "enforce")
        self.assert_page(s, s.process_url, guard=True)
        with s.app.app_context():
            for name in ("exam_integrity_event", "exam_integrity_state", "exam_integrity_policy"):
                db.metadata.tables[name].drop(db.engine)
        response = s.client.get(s.api_url + "/integrity/state")
        self.assertEqual(response.status_code, 503)
        body = response.get_json()
        self.assertFalse(body["ok"])
        self.assertNotIn("mode", body)
        self.objective(s, "listening")
        self.objective(s, "reading")
        self.writing(s)

    def test_draft_pages_require_the_new_practice_shell(self):
        # The previous URL can still serve code without serverDraft, numbering or version.
        pages = ("reading/test_practice", "listening/test_practice", "listening/player", "exam/writing")
        for name in pages:
            with self.subTest(template=name):
                page = (ROOT / "templates" / (name + ".html")).read_text()
                self.assertEqual(page.count("js/practice_shell.js"), 1)
                self.assertEqual(page.count('<script src="{{ ' + VERSIONED_SHELL + ' }}"></script>'), 1)

    def test_default_off_four_templates_are_byte_identical_to_plan_baseline(self):
        s = self.make_sandbox()
        cases = [
            ("", "exam/process.html"),
            ("/listening", "listening/test_practice.html"),
            ("/reading", "reading/test_practice.html"),
            ("/writing", "exam/writing.html"),
        ]
        for suffix, template_name in cases:
            if suffix in {"/reading", "/writing"}:
                section = "listening" if suffix == "/reading" else "reading"
                with s.app.app_context():
                    row = db.session.get(MockExamSession, s.session_id)
                    setattr(row, section + "_submitted_at", datetime.utcnow())
                    row.current_section = section
                    db.session.commit()
            captured = []

            def capture(_sender, template, context, captured=captured, **_kwargs):
                captured.append(dict(context))

            with template_rendered.connected_to(capture, s.app):
                response = self.assert_page(s, s.process_url + suffix)
            include = '{% include "exam/_integrity_guard.html" %}'
            if suffix:
                include = "{% if exam_context %}" + include + "{% endif %}"
            source = (ROOT / "templates" / template_name).read_text().replace(include, "")
            # Remove only the exact approved homework caption from the reference
            # source. Keep the original SHA and compare the actual exam response,
            # including all whitespace, against the pre-homework template.
            if suffix in {"/listening", "/reading"}:
                # Only the non-exam branch includes the practice receipt helper.
                delivery = (
                    "url_for('static', filename='js/practice_delivery.js', v='20270101-1') }}"
                )
                self.assertEqual(source.count(delivery), 1)
                self.assertNotIn("practice_delivery.js", response.get_data(as_text=True))
                self.assertNotIn("只读预览", response.get_data(as_text=True))
                subject = suffix[1:]
                for reviewed, approved in _staff_preview_tags(subject) + _web_history_tags(subject):
                    self.assertEqual(source.count(reviewed), 1, reviewed)
                    source = source.replace(reviewed, approved)
                for hook in ("readHistory", "legacyReview", "current_review_version", "history_summary"):
                    self.assertNotIn(hook, response.get_data(as_text=True))
                source = source.replace(
                    delivery,
                    "url_for('static', filename='js/practice_delivery.js') }}"
                    "{% if review_v2 %}?v=pwa2e{% endif %}",
                )
                indent = " " * (10 if suffix == "/listening" else 6)
                caption = "".join(indent + line + "\n" for line in (
                    "{%- if not exam_context and practice_context and practice_context.assignment_note %}",
                    '<div class="meta">{{ practice_context.assignment_note }}</div>',
                    "{%- endif %}",
                ))
                self.assertEqual(source.count(caption), 1)
                source = source.replace(caption, "")
            if suffix == "/reading":
                # Strip just the practice-only hooks, leaving the approved SHA unchanged.
                motion_head = (
                    '{% set student_motion = not exam_context and not (practice_context and '
                    '(practice_context.embed_review or practice_context.task_type == "mock_exam_review")) %}'
                    '{% if student_motion %}{% include "practice/_motion.html" %}{% endif %}'
                )
                scroll = '{% if student_motion %}if (!globalThis.PracticeMotion?.locate(id)) {% endif %}'
                award = (
                    '{% if student_motion %}\n'
                    '      if (data.task?.id && data.newly_completed === true && !historyAttemptId)\n'
                    '        window.PracticeMotion?.complete("reading:" + data.task.id, "阅读任务完成");{% endif %}'
                )
                for snippet, count in [(motion_head, 1), (scroll, 2), (award, 1)]:
                    self.assertEqual(source.count(snippet), count)
                    source = source.replace(snippet, "")
            served = response.get_data(as_text=True)
            # The source check in test_exam_sprint_intensive_pipeline cannot follow includes.
            for name in ("listening_intensive", "intensiveData", "exam_sprint_intensive"):
                self.assertNotIn(name, served)
            # Check the exact new URL before comparing the original bytes and SHA.
            self.assertEqual(source.count(VERSIONED_SHELL), 1)
            shell_url = 'src="/static/js/practice_shell.js'
            versioned_url = f'{shell_url}?v={SHELL_VERSION}"'
            self.assertEqual(served.count(versioned_url), 1)
            source = source.replace(VERSIONED_SHELL, SHELL)
            served = served.replace(versioned_url, shell_url + '"')
            source = source.replace(f"', v='{VERSION}')", "')")
            served = served.replace(f'?v={VERSION}"', '"')
            if suffix:
                with s.app.test_request_context(s.process_url + suffix):
                    button_script = s.app.jinja_env.from_string(HAND_IN).render(captured[-1])
                    button_script += "\n"
                self.assertEqual((source.count(HAND_IN), served.count(button_script)), (1, 1))
                source, served = source.replace(HAND_IN, ""), served.replace(button_script, "")
                for name, approved in APPROVED[suffix[1:]].items():
                    with s.app.test_request_context(s.process_url + suffix):
                        page = s.app.jinja_env.from_string
                        script, source = put_back(name, approved, source)
                        rendered = page(approved + "|").render(captured[-1])[:-1]
                        sent, served = put_back(name, rendered, served)
                        self.assertEqual(sent, page(script + "|").render(captured[-1])[:-1])
            for reviewed, approved in D1_12_TAGS.get(template_name, []):
                self.assertEqual(source.count(reviewed), 1)
                source = source.replace(reviewed, approved)
            for reviewed, approved in D1_12_PAPER_RECORD.get(template_name, []):
                self.assertEqual(source.count(reviewed), 1)
                self.assertEqual(served.count(reviewed), 1)
                source = source.replace(reviewed, approved)
                served = served.replace(reviewed, approved)
            if suffix in {"/listening", "/reading"}:
                # W4.2-3: staff read a student's record by the task number alone. These
                # lines follow the exam's early return, so an exam never runs them. Map
                # exactly them back to the approved text, in the source and in the exam
                # response alike: every other byte still meets the approved SHA below.
                for reviewed, approved in W4_2_STAFF_RECORD[template_name]:
                    self.assertEqual(source.count(reviewed), 1)
                    self.assertEqual(served.count(reviewed), 1)
                    source = source.replace(reviewed, approved)
                    served = served.replace(reviewed, approved)
            if suffix == "/listening":
                # Normalize only the V2 draft preference in the *source*. An exam
                # must render neither snippet. Preserve the pinned SHA and full
                # response comparison against the previous template below.
                previous = (
                    "{% if listening_v2 %}playback: {muted: audio.muted, "
                    "rate: audio.defaultPlaybackRate},"
                )
                tablet = previous.replace("audio.muted", "globalThis.SagePaper?.tabletVolume?.muted ?? audio.muted")
                self.assertEqual(source.count(tablet), 1)
                self.assertNotIn("SagePaper?.tabletVolume", served)
                self.assertNotIn("playback: {muted:", served)
                source = source.replace(tablet, previous)
                # The Cambridge review assets moved to their own file, unchanged.
                review = "practice/_cambridge_review.html"
                tag = '{% include "' + review + '" %}'
                self.assertEqual(source.count(tag), 1)
                assets = (ROOT / "templates" / review).read_text().rstrip("\n")
                source = source.replace(tag, assets.replace(f'?v={VERSION}"', '"'))
            # Reviewed upstream sources keep this test usable in shallow CI clones.
            # Full normalized source pins for 2G. The other two pages still
            # use ecc06f23. The independent 2g/exam_render.py check against
            # a7c7c85c requires byte equality outside the reviewed reading
            # JS hunks and guard asset version, under all three monitor modes.
            self.assertEqual(
                hashlib.sha256(source.encode()).hexdigest(), BASELINE_SHA[template_name]
            )
            with s.app.test_request_context(s.process_url + suffix):
                baseline = s.app.jinja_env.from_string(source).render(captured[-1])
            self.assertEqual(served, baseline, template_name)
            if suffix in {"/listening", "/reading"}:
                # Both pages must still display the note on assigned practice.
                note = "老师布置 · 7 天有效 · 12月20日 03:00 截止"
                context = dict(captured[-1], practice_context={"assignment_note": note})
                with s.app.test_request_context(s.process_url + suffix):
                    actual = s.app.jinja_env.get_template(template_name)
                    tag = f'<div class="meta">{note}</div>'
                    self.assertNotIn(tag, actual.render(context))
                    context["exam_context"] = None
                    self.assertIn(tag, actual.render(context))


if __name__ == "__main__":
    unittest.main()
