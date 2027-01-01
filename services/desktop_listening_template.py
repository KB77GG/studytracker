"""Derive the listening desktop view before rendering any student or paper data."""

from flask import current_app

from services.desktop_reading_template import _once, _replace


def _layout(source):
    source = _once(
        source,
        "</head>",
        '<link rel="stylesheet" href="/static/css/desktop_theme.css">'
        '<link rel="stylesheet" href="/static/css/desktop_review.css">'
        '<link rel="stylesheet" href="/static/css/desktop_gallery.css">'
        '<link rel="stylesheet" href="/static/css/desktop_listening.css">'
        '<link rel="stylesheet" href="/static/css/desktop_listening_review.css">'
        '<link rel="stylesheet" href="/static/css/desktop_polish.css?v=polish1">'
        '<script defer src="/static/js/desktop_review.js"></script>'
        '<script defer src="/static/js/listening_intensive.js"></script>'
        '<script defer src="/static/js/desktop_listening_study.js"></script>'
        '<script defer src="/static/js/desktop_listening_gallery.js"></script></head>',
    )
    source = _replace(
        source,
        "{%- set destination =",
        "{%- endif %}{% if not exam_context and (not practice_context",
        "{% set listening_v2 = true %}{% set review_v2 = true %}{% set pairs_only = true %}",
    )
    source = _replace(
        source,
        '<link rel="stylesheet" href="/static/css/review_words.css',
        '<link rel="stylesheet" href="/static/css/review_pairs.css',
        "",
    )
    source = _once(
        source,
        " data-listening-v2{% endif %}",
        " data-listening-v2 data-desktop-listening{% endif %}",
    )
    source = _replace(
        source,
        '<div class="crumb">',
        '<span id="practiceCrumbTail">',
        '<div class="crumb">剑桥雅思听力 / ',
    )
    source = _once(
        source,
        '<button class="practice-shell__back" type="button" id="resetBtn" hidden>重做</button>',
        "",
    )
    return _replace(
        source,
        "<script>\nif (window.location.protocol",
        "<script src=\"{{ url_for('static', filename='js/practice_table.js')",
        "",
    )


def _script(source):
    source = _replace(
        source,
        '{% include "practice/_navigation_defaults.html" %}',
        "const pageParams =",
        """<script src="/static/js/practice_shell.js"></script>
<script src="/static/js/practice_redo.js"></script>
<script src="/static/js/desktop_receipt.js"></script>
<script src="/static/js/desktop_listening_clips.js"></script>
<script src="/static/js/desktop_listening.js"></script>
{% if g.desktop_cadence %}<script src="/static/js/desktop_listening_cadence.js"></script>{% endif %}
<script nonce="{{ desktop_nonce }}">
window.PRACTICE_NAVIGATION_DEFAULTS = {{ practice_navigation|tojson }};
""",
    )
    source = _replace(
        source,
        "const listeningTaskId =",
        "const historyAttemptId =",
        "const listeningTaskId = String(practiceContext.task_id);\n",
    )
    source = _replace(
        source,
        "const audioBase =",
        "const storageScope =",
        """const deskTrack = window.DesktopListeningCadence?.attach(audio, test.sections[0],
          {{ g.desktop_cadence|default(none)|tojson }});
const sectionAudioUrl = section => deskTrack?.url() || section.audio;
""",
    )
    source = _once(
        source,
        "!audio.src.endsWith(section.audio)",
        "!(deskTrack?.owns() || audio.src.endsWith(section.audio))",
    )
    source = _once(
        source,
        "  }, audio);",
        "  }, deskTrack?.resume || audio);",
    )
    source = _replace(
        source,
        "function usableImage(",
        "function normalizeText(",
        r"""function imageSrc(group) {
  const url = group?.img_local;
  return typeof url === 'string' && /^data:image\/(?:png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/.test(url) ? url : '';
}
""",
    )
    source = _replace(
        source, "function getNotes()", "function reviewCard(", "const answerTools = () => '';\n"
    )
    source = _replace(source, "function markUnit(", "function applyUnitFeedback(", "")
    source = _replace(
        source,
        "      const feedback = row.status",
        "  syncQuestionNav(rows);",
        "      applyUnitFeedback(unit, row);\n    }\n  });\n",
    )
    source = _replace(
        source, "async function syncListeningTestSubmission(", "function refreshAnsweredCount(", ""
    )
    source = _replace(
        source,
        "function submitListeningPaper() {% else %}",
        "audio.addEventListener('timeupdate', syncTranscriptFromAudio);",
        """{% endif %}
window.addEventListener('pagehide', () => audio.pause());
""",
    )
    # paper.js owns the flag SVG. Replacing it on every save used to
    # issue another sprite request even during offline submission.
    source = _once(
        source,
        "flagButton.textContent = active ? '取消待回看' : '待回看';",
        "flagButton.setAttribute('aria-label', active ? '取消待回看' : '待回看');",
    )
    source = _once(
        source,
        "finally { button.disabled = false; }",
        "finally { button.disabled = practiceContext.read_only; }",
    )
    source = _replace(
        source,
        "  fallbackUrl: persistenceContext?",
        "  confirmExit: ({ dirty, saving })",
        '  fallbackUrl: practiceContext.exit_url, fallbackMode: "practice_library",\n',
    )
    return _replace(
        source,
        '{% if exam_context %}\n<button type="button" class="exam-finish-btn"',
        "</body>",
        "",
    )


def template():
    env = current_app.jinja_env
    source, _, _ = env.loader.get_source(env, "listening/test_practice.html")
    source = _script(_layout(source))
    return env.from_string(
        _once(
            source,
            "</body>",
            '<script defer src="/static/js/desktop_polish.js?v=polish1"></script></body>',
        )
    )
