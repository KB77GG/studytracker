import argparse
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread

from checks import review
from database import snapshot, verify
from fixture import configure, isolate
from werkzeug.serving import WSGIRequestHandler, make_server

HERE = Path(__file__).resolve().parent
FIXES = HERE.parent / "student-practice-fixes-20261216"


class Quiet(WSGIRequestHandler):
    def log(self, *args):
        pass


def run(mode, tmp, port, missing):
    site = isolate(tmp, missing or mode == "missing")
    password = secrets.token_urlsafe(8)
    configure(site, password, mode == "serve")
    if mode in ("roles", "contracts"):
        sys.path.insert(0, str(FIXES))
        import contracts
        import roles

        try:
            return (roles if mode == "roles" else contracts).check(site, password, tmp)
        finally:
            with site.app.app_context():
                site.db.engine.dispose()
    server = make_server("127.0.0.1", port, site.app, threaded=True, request_handler=Quiet)
    host = f"127.0.0.1:{server.server_port}"
    site.app.config["W0_HOST"] = host
    origin = "http://" + host
    try:
        if mode == "serve":
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            print(origin + "/w0", flush=True)
            server.serve_forever()
            return
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            options = dict(origin=origin, password=password, mode=mode)
            before = snapshot(tmp)
            child = subprocess.run(
                ["node", HERE / "browser.cjs"],
                input=json.dumps(options),
                env=dict(os.environ, TMPDIR=str(tmp)),
                text=True,
                stdout=subprocess.PIPE,
                check=True,
                timeout=150,
            )
            data = json.loads(child.stdout)
            data["db"] = verify(before, snapshot(tmp), data)
            return data
        finally:
            server.shutdown()
            thread.join()
    finally:
        server.server_close()
        with site.app.app_context():
            site.db.engine.dispose()


SCENARIOS = (
    "desktop",
    "roles",
    "contracts",
    "windows",
    "switch",
    "missing",
    "replay",
    "redo",
    "tablet",
    "portrait",
)


def collect(mode):
    child = subprocess.run(
        [sys.executable, "-B", HERE / "run.py", mode],
        text=True,
        stdout=subprocess.PIPE,
        check=True,
        timeout=180,
    )
    data = json.loads(child.stdout)
    print(
        mode, "已复现问题" if data["issues"] else "本组通过", "、".join(data["issues"]), flush=True
    )
    return mode, data


def smoke():
    """Exercise actual manual startup/stop twice, including the missing-audio switch."""
    import http.cookiejar
    import urllib.error
    import urllib.parse
    import urllib.request

    for extra, expected in [(["--missing"], 404), ([], 200)]:
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        server = subprocess.Popen([HERE / "w0", "serve", *extra], stdout=subprocess.PIPE, text=True)
        try:
            entry = server.stdout.readline().strip()
            assert re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+/w0", entry)
            with local.open(entry, timeout=8) as page:
                html = page.read().decode()
                assert "本机听读演示" in html
            try:
                local.open(entry[:-3] + "/static/listening/ielts10_test1_s1.mp3", timeout=8)
                raise AssertionError("unprotected audio")
            except urllib.error.HTTPError as error:
                assert error.code == 403
                error.close()
            password = re.search(r"临时密码 <code>([^<]+)", html).group(1)
            form = urllib.parse.urlencode(dict(username="w0_a", password=password, next="/practice")).encode()
            with local.open(entry[:-3] + "/login", data=form, timeout=10) as page:
                assert page.status == 200
            try:
                audio = local.open(entry[:-3] + "/static/listening/ielts10_test1_s1.mp3", timeout=8)
            except urllib.error.HTTPError as error:
                audio = error
            with audio:
                assert audio.status == expected
        finally:
            server.send_signal(signal.SIGINT)
            assert server.wait(timeout=8) == 0
    print("手动入口、缺音频、重启与停止检查通过", flush=True)


def suite(record):
    smoke()
    dest = HERE.parent / "student-practice-w2-20261216" / "evidence" if record else Path(tempfile.mkdtemp(prefix="w0-results-"))
    dest.mkdir(exist_ok=True)
    print(f"脱敏取证目录 {dest}", flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        records = dict(pool.map(collect, SCENARIOS))
    for key, data in records.items():
        # Never persist raw requests, task URLs, browser state, SQL rows, or exam content.
        text = json.dumps(data, ensure_ascii=False, indent=2)
        assert not any(
            v in text.lower() for v in ("token", "cookie", "password", "http://", "https://")
        )
        (dest / (key + ".json")).write_text(text + "\n")
    if any(d["issues"] for d in records.values()):
        print("已完成取证，产品阻断，禁止真实试用。")
        return 2
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("serve", "check", *SCENARIOS))
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--missing", action="store_true")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    if args.port == 5275 or not 0 <= args.port <= 65535:
        parser.error("choose a free loopback port, excluding 5275")
    if (args.missing or args.port) and args.mode != "serve":
        parser.error("--port and --missing are for serve only")
    if args.record and args.mode != "check":
        parser.error("--record is for check only")
    if args.mode == "check":
        sys.exit(suite(args.record))
    with tempfile.TemporaryDirectory(prefix="student-w0-") as directory:
        result = run(args.mode, Path(directory).resolve(), args.port, args.missing)
        if result is not None:
            result["issues"] = review(args.mode, result)
            print(json.dumps(result, ensure_ascii=False))
