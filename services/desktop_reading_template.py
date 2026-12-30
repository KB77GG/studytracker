"""Desktop-only derivation of the source-pinned reading template.

Adapt trusted Jinja source before rendering any task data. Every boundary must be
unique. A changed template cannot silently fall back to a web or free-practice URL.
"""

from flask import current_app


def _once(source, old, new, expected=1):
    if source.count(old) != expected:
        raise RuntimeError("Desktop paper template hook changed")
    return source.replace(old, new)


def _replace(source, start, stop, value):
    if source.count(start) != 1 or source.count(stop) != 1:
        raise RuntimeError("Desktop paper template boundary changed")
    left = source.index(start)
    right = source.index(stop, left + len(start))
    return source[:left] + value + source[right:]


def _layout(source):
    source = _once(
        source,
        "</head>",
        '<link rel="stylesheet" href="/static/css/desktop_theme.css">'
        '<link rel="stylesheet" href="/static/css/desktop_review.css">'
        '<link rel="stylesheet" href="/static/css/desktop_gallery.css">'
        '<link rel="stylesheet" href="/static/css/desktop_reading.css">'
        '<link rel="stylesheet" href="/static/css/desktop_reading_review.css">'
        '<link rel="stylesheet" href="/static/css/desktop_polish.css?v=polish1">'
        '<script defer src="/static/js/desktop_review.js"></script>'
        '<script defer src="/static/js/desktop_reading.js"></script></head>',
    )
    source = _replace(
        source,
        "{%- set destination =",
        "{%- endif %}{% if not exam_context and (not practice_context",
        "{% set reading_v2 = true %}{% set review_v2 = true %}",
    )
    source = _replace(
        source,
        '<link rel="stylesheet" href="/static/css/review_words.css',
        '<link rel="stylesheet" href="/static/css/review_reading.css',
        "",
    )
    source = _replace(
        source,
        '<body class="practice-shell-page',
        ' data-reading-pane="questions">',
        '<body class="practice-shell-page practice-reading-page" data-reading-v2 data-review-v2 data-desktop-reading',
    )
    source = _replace(
        source,
        '<div class="crumb">',
        '<span id="practiceCrumbTail">',
        '<div class="crumb">剑桥雅思阅读 / ',
    )
    source = _replace(
        source,
        "{% if not exam_context and test.source != 'ninefen' %}",
        '<div class="timer" aria-live=',
        "",
    )
    source = _once(
        source, '<button class="btn" type="button" id="resetBtn" hidden>重做</button>', ""
    )
    return source


def _script(source):
    source = _replace(
        source,
        '{% include "practice/_navigation_defaults.html" %}',
        "const pageParams =",
        """<script src="/static/js/practice_shell.js"></script>
<script src="/static/js/practice_redo.js"></script>
<script src="/static/js/desktop_receipt.js"></script>
<script nonce="{{ desktop_nonce }}">
window.PRACTICE_NAVIGATION_DEFAULTS = {{ practice_navigation|tojson }};
""",
    )
    source = _replace(
        source,
        "const readingTaskId =",
        "const historyAttemptId =",
        "const readingTaskId = String(practiceContext.task_id);\n",
    )
    source = _replace(
        source,
        "    const params = new URLSearchParams();",
        "    const response = recovered ||",
        "    const submissionUrl = practiceContext.submission_url;\n",
    )
    source = _once(
        source,
        """recovered || await fetch(submissionUrl, {
      credentials: "same-origin"
    });""",
        "recovered || await DesktopReceipt.load(submissionUrl, practiceContext);",
    )
    source = _replace(
        source,
        "    const submission = data?.submission;",
        "    if (!response.ok || !data.ok || !submission?.answers",
        """    const submission = data?.submission;
    if (!response.ok || !data.ok || (practiceContext.read_only && !submission)) {
      location.replace(practiceContext.exit_url);
      return;
    }
""",
    )
    source = _replace(
        source,
        "    // 历史记录加载失败不影响当前练习。",
        "{% if reading_v2 %}\n// The deferred enhancement",
        "    if (practiceContext.read_only) location.replace(practiceContext.exit_url);\n  }\n}\n",
    )
    source = _replace(
        source,
        "  fallbackUrl: persistenceContext?",
        "  confirmExit: ({ dirty, saving })",
        '  fallbackUrl: practiceContext.exit_url, fallbackMode: "practice_library",\n',
    )
    source = _replace(source, "revealReadingStudyEntry();", "</body>", "</script>\n")
    source = _once(
        source,
        "practiceContext?.submit_url || `/api/reading/test/${encodeURIComponent(testData.id)}/submit`",
        "practiceContext.submit_url",
    )
    source = _once(source, "        token: readingTaskToken || undefined,\n", "")
    source = _once(
        source, "(practiceRedo.resume?.delivery?.send || fetch)", "paperResume.delivery.send"
    )
    return _receipt(source)


def _receipt(source):
    source = _once(
        source,
        "const localResult = PracticeScoring.gradeReadingTestAnswers(testData, answers);",
        "const localResult = serverResult;",
    )
    source = _replace(
        source,
        "if (assignedPassageNumber && !submission.results?.length && data.review)",
        "        correct: submission.correct_count,",
        """if (!submission.results?.length) return location.replace(practiceContext.exit_url);
    {
      serverResult = {
""",
    )
    source = _once(
        source,
        "const source = serverResult || PracticeScoring.gradeReadingTestAnswers(testData, answers);",
        "const source = serverResult;",
    )
    return _once(
        source,
        "    if (data.review) Object.assign(testData, data.review);",
        """    practiceContext.read_only = true;
    practiceContext.can_write = false;
    document.body.dataset.receipt = String(data.attempt_id);
    if (data.review) Object.assign(testData, data.review);""",
        2,
    )


def template():
    env = current_app.jinja_env
    source, _, _ = env.loader.get_source(env, "reading/test_practice.html")
    source = _script(_layout(source))
    return env.from_string(
        _once(
            source,
            "</body>",
            '<script defer src="/static/js/desktop_polish.js?v=polish1"></script></body>',
        )
    )
