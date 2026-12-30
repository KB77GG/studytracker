"""Compose only approved local templates, scripts and styles. No site app import."""

import re
from pathlib import Path

from deskentry import service as entry
from jinja2 import DictLoader, Environment

from .papers import DAY

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEB = HERE / "web"
STYLES = "desk_v2 desktop_theme desktop_gallery desktop_desk desktop_tasks desktop_records desktop_polish".split()
SCRIPTS = """practice_account desk_v2_rail desk_v2 practice_resume desktop_desk desktop_records
desktop_tasks desktop_desk_nav desk desktop_polish""".split()
BOUND = {"practice_account", "desktop_tasks", "desk", "practice_resume", "desktop_polish"}
STATIC = {
    f"/static/{ext}/{name}.{ext}"
    for ext, names in (("css", STYLES), ("js", set(SCRIPTS) - BOUND))
    for name in names
}


def template():
    files = {
        f"practice/{name}.html": (ROOT / "templates/practice" / (name + ".html")).read_text()
        for name in ("desk", "_account", "_desk_v2_rail")
    }
    engine = Environment(loader=DictLoader(files), autoescape=True)
    html = engine.get_template("practice/desk.html").render(
        subject="",
        app_window=True,
        desktop_home="/practice/desktop/",
        desktop_version=("D5.43 · 本机演练", None),
        paper_owner="",
        paper_mode="student",
        paper_name="样例",
        greeting="你好",
        calendar="12月29日",
        today=DAY,
        student_desk=True,
        exam_context=False,
        config={},
        request={"endpoint": "practice_desktop.entry"},
        practice_install_eligible=lambda: False,
        url_for=lambda endpoint, filename: "/static/" + filename,
    )
    if (
        re.findall(r"/static/js/(\w+)\.js", html) != SCRIPTS
        or re.findall(r"/static/css/(\w+)\.css", html) != STYLES
        or "data-library-v2" in html
    ):
        raise RuntimeError("Unexpected desktop dependencies")
    return html


def insert(text, anchor, value):
    if text.count(anchor) != 1:
        raise RuntimeError("Unexpected template: " + anchor)
    return text.replace(anchor, value)


def page():
    original = template()
    body = original[original.index("<body") : original.index("</body>")]
    attrs, desk = body.split(">", 1)
    reader = entry.page()
    start = reader.index('<section id="desk"')
    stop = reader.index('<div id="shield"')
    reader = reader[:start] + reader[stop:]
    reader = insert(
        reader,
        '<body class="signedOut">',
        attrs.replace('class="sp-desk"', 'class="sp-desk signedOut"') + " data-routes>",
    )
    desk = insert(desk, '<main id="desk"', '<main id="desk" lang="zh-CN" hidden')
    desk = insert(
        desk, '<div id="content"', (WEB / "reading.html").read_text() + '<div id="content"'
    )
    desk = insert(
        desk,
        '<button class="desk-jump" type="button" aria-controls="practiceAssignedTasks"',
        '<button class="desk-jump" type="button" aria-controls="deskReading" hidden aria-label="独立精读"><b aria-hidden="true">读</b><span>独立精读</span></button>\n'
        '<button class="desk-jump" type="button" aria-controls="practiceAssignedTasks"',
    )
    styles = "\n".join(f'<link rel="stylesheet" href="/static/css/{name}.css">' for name in STYLES)
    reader = insert(
        reader,
        "</head>",
        '<meta name="desk-styles">\n'
        + styles
        + '\n<meta name="route-styles">\n<link rel="stylesheet" href="/deskroutes.css">\n</head>',
    )
    reader = insert(reader, '<script src="/desktop_tasks.js"></script>', "")
    scripts = [
        f'<script src="/static/js/{name}.js"></script>' for name in SCRIPTS if name not in BOUND
    ]
    extras = [
        desk,
        (WEB / "paper.html").read_text(),
        *scripts,
        '<script src="/host.js"></script>',
        '<script src="/deskroutes.js"></script>',
    ]
    return insert(reader, '<script src="/desktop_desk_nav.js"></script>', "\n".join(extras))


def host_script():
    # Preserve the complete upstream bodies. Inject test-only data, lifecycle
    # and per-window storage at the boundary, never edit a production script.
    text = (WEB / "host.js").read_text()
    for name in (*sorted(BOUND), "desktop_receipt"):
        text = insert(
            text, "/* original " + name + " */", (ROOT / "static/js" / (name + ".js")).read_text()
        )
    return text
