"""One temporary database and loopback server per run. No application debug endpoints."""

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Thread

from flask import render_template_string
from werkzeug.serving import make_server

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "student-practice-w0-20261216"))
import fixture
from run import Quiet


def answers(site, subject, test, wrong):
    data = getattr(site, "_load_" + subject + "_test_payload")(test)[0]
    groups = data["passages" if subject == "reading" else "sections"][0]["groups"]
    return {
        str(q["id"]): (
            ("T" if q.get("options") else "pillars")
            if int(q["number"]) in wrong
            else q["answer"].split(" / ")[0]
        )
        for group in groups
        for q in group["questions"]
    }


def configure(site, password):
    from flask_login import login_user

    from models import User

    fixture.NAMES["a"] = "林同学"
    app = site.app

    @app.get("/w0")
    def demo():
        return render_template_string("""
<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>本机合成体验 · Sage Path</title><link rel="stylesheet" href="/static/css/desk.css">
<body class="sp-access"><main><img width="60" alt="Sage Path" src="/static/brand/sagepath-mark.png">
<h1>听读练习</h1><p>仅本机合成账号。进入后可从首页续做第 6 题，切换题库，打开听力或查看已有复盘。</p>
<form action="/w0/start" method="post"><button class="sp-btn primary">进入林同学的练习</button></form>
<p>只在首次进入时预置进度。重置请重启演示并使用新的隐私窗口。</p></main></body></html>""")

    @app.post("/w0/start")
    def start():
        from flask import session

        session.clear()
        login_user(site.db.session.get(User, uid))
        return render_template_string(
            """
<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>进入练习</title>
<script>
const key='paper-v2:'+{{ owner|tojson }}+':reading:ielts10_test1_reading:1:1';
try{
 if(!localStorage.getItem(key)){
   const id=crypto.randomUUID();
   localStorage.setItem(key,JSON.stringify({id,version:{{ version|tojson }}}));
   localStorage.setItem(key+':'+id+':answers',JSON.stringify({{ partial|tojson }}));
   localStorage.setItem(key+':'+id+':progress',JSON.stringify({question:'1268',number:6,title:'Stepwells',
     updated:Date.now(),total:13,ms:510000,pane:'questions',firstVisit:true}));
 }
}finally{location.replace('/practice');}
</script></html>""",
            owner=site.practice_access.owner_key(),
            partial=dict(list(sample.items())[:5]),
            version=version,
        )

    fixture.configure(site, password, False)
    app = site.app
    with app.app_context():
        uid = User.query.filter_by(username="w0_a").one().id
        sample = answers(site, "reading", fixture.READ, {3, 6, 11})
    c = app.test_client()
    with c.session_transaction() as state:
        state["_user_id"] = str(uid)
    version = c.get(f"/api/reading/test/{fixture.READ}?passage=1").json["material_version"]
    for kind, test, wrong in [
        ("reading", "ielts10_test3_reading", {3, 6, 11}),
        ("listening", "ielts10_test2", {1, 2}),
    ]:
        with app.app_context():
            body = dict(
                answers=answers(site, kind, test, wrong),
                duration_seconds=538,
                round_id=secrets.token_hex(8),
            )
        body["passage_number" if kind == "reading" else "section_number"] = 1
        response = c.post(f"/api/{kind}/test/{test}/submit", json=body)
        assert response.status_code == 200 and response.json["synced"]

    return sample


def run(args, tmp):
    site = fixture.isolate(tmp, False)
    password = secrets.token_urlsafe(8)
    from scripts.practice_waveform import generate

    generate(fixture.AUDIO, tmp / "static" / "listening" / "waveforms")
    answers_ = configure(site, password)
    if args.mode == "access":
        from access import check

        with site.app.app_context():
            full = answers(site, "reading", fixture.READ, set())
        return check(site, password, full)
    if args.mode == "screens":
        from models import Task, db

        with site.app.app_context():
            old = db.session.get(Task, 9)
            # A new assignment of a completed passage must start from its own blank state.
            db.session.add(
                Task(
                    student_name=old.student_name,
                    category="阅读",
                    detail="再次布置",
                    date=site.beijing_today().isoformat(),
                    created_by=old.created_by,
                    reading_test_id=old.reading_test_id,
                    reading_passage_number=1,
                    reading_access_token=secrets.token_hex(16),
                )
            )
            db.session.commit()
    with make_server(
        "127.0.0.1", args.port, site.app, threaded=True, request_handler=Quiet
    ) as server:
        host = "127.0.0.1:" + str(server.server_port)
        site.app.config["W0_HOST"] = host
        origin = "http://" + host
        if args.mode == "serve":
            print(origin + "/w0", flush=True)
            try:
                return server.serve_forever()
            except KeyboardInterrupt:
                return
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            out = HERE / "screens" if args.record else Path(tempfile.mkdtemp(prefix="sage-screen-"))
            out.mkdir(exist_ok=True)
            print(out, flush=True)
            data = dict(
                origin=origin,
                out=str(out),
                answers=answers_,
                viewport=args.viewport,
                password=password,
            )
            subprocess.run(
                ["node", HERE / ("login.cjs" if args.mode == "login" else "browser.cjs")],
                input=json.dumps(data),
                text=True,
                check=True,
                timeout=140,
                env=dict(os.environ, TMPDIR=str(tmp)),
            )
            if args.mode == "login":
                return
            from models import PracticeSubmissionAttempt, StudentSavedWord, User

            with site.app.app_context():
                owner = User.query.filter_by(username="w0_a").one()
                assert StudentSavedWord.query.filter_by(student_id=owner.id).count() == 1
                scores = []
                for tid in [1, 2]:
                    row = PracticeSubmissionAttempt.query.filter_by(task_id=tid).one()
                    scores.append([row.correct_count, row.total_count])
                assert scores == [[10, 13], [1, 10]], scores
            logpath = out / args.viewport / "checks.json"
            log = json.loads(logpath.read_bytes())
            log.update(persisted=scores, words=1)
            logpath.write_text(json.dumps(log, indent=2) + "\n")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["serve", "screens", "access", "login"])
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--viewport", default="1585x992")
    opts = parser.parse_args()
    assert opts.port not in (5275, 5296)
    with tempfile.TemporaryDirectory(prefix="sage-w2-") as name:
        run(opts, Path(name).resolve())
